"""Build a private index of physical mesh looks, material bindings and appearance choices."""
from collections import defaultdict,Counter
from contextlib import closing
from functools import lru_cache
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from struct import unpack_from as unpack
import json, sqlite3, sys, time, zlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.index_packages import ROOTS, DEST, verified, payload, first_block
from edgedb.headers import parse_header
from edgedb.names import depot_id
from edgedb.storage import HOME,current,open_readonly
from edgedb.stock import stamp
from edgedb.structures import Objects
from edgedb.query import read_info

ROOTS_KEEP={'CMesh','CMaterialInstance','CMaterialTemplate','Multilayer_Setup','Multilayer_LayerTemplate',
            'animRig','entEntityTemplate','appearanceAppearanceResource','worldStreamingSectorInplaceContent',
            'MorphTargetMesh','CMaterialLayerLibrary','CTextureArray','CHairProfile','CSkinProfile'}
FLOW={'CMaterialInstance','CMaterialTemplate','Multilayer_Setup','Multilayer_LayerTemplate','MorphTargetMesh',
      'CMaterialLayerLibrary','CTextureArray','CHairProfile','CSkinProfile'}
DDL="""
CREATE TABLE file(catalog TEXT,sid INTEGER,ordinal INTEGER,k TEXT,root TEXT,bid INTEGER,sha TEXT,PRIMARY KEY(catalog,sid,ordinal)) WITHOUT ROWID;
CREATE TABLE resource(bid INTEGER,obj INTEGER,localKey TEXT,kind TEXT);
CREATE TABLE look(bid INTEGER,mesh INTEGER,obj INTEGER,name TEXT,handleAt INTEGER);
CREATE TABLE part(bid INTEGER,look INTEGER,seq INTEGER,name TEXT,at INTEGER,entry INTEGER,state TEXT);
CREATE TABLE material(bid INTEGER,mesh INTEGER,entry INTEGER,name TEXT,at INTEGER,kind TEXT,slot INTEGER,owner INTEGER,offset INTEGER);
CREATE TABLE flow(bid INTEGER,owner INTEGER,field TEXT,target TEXT,at INTEGER,embedded INTEGER);
CREATE TABLE atom(bid INTEGER,owner INTEGER,name TEXT,at INTEGER);
CREATE TABLE bones(bid INTEGER,obj INTEGER,n INTEGER,names BLOB);
CREATE TABLE choice(bid INTEGER,idx INTEGER,name TEXT,internal TEXT,target TEXT,at INTEGER);
CREATE TABLE definition(bid INTEGER,obj INTEGER,name TEXT);
CREATE TABLE detail(bid INTEGER,obj INTEGER,path TEXT,value TEXT,at INTEGER);
CREATE TABLE audit(bid INTEGER PRIMARY KEY,counts TEXT);
CREATE TABLE problem(bid INTEGER,chunk INTEGER,issue TEXT);
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
"""
KEYS={'resource':'bid,obj','look':'bid,mesh,name','part':'bid,look','material':'bid,mesh,entry',
      'flow':'bid,owner','atom':'bid,owner','bones':'bid,obj','choice':'bid','definition':'bid,name',
      'detail':'bid,obj','problem':'bid'}
def require(ok,msg):
    if not ok:
        raise ValueError(msg)


@lru_cache(262144)
def target(path):
    return 'depot:'+depot_id(path)


def local(raw):
    """Read a nested material CR2W, including typed overrides and unbound imports."""
    refs=parse_header(raw)['imports']
    strings,stringSize=unpack('<II',raw,40)
    names,nc=unpack('<II',raw,52)
    tbl,count=unpack('<II',raw,88)
    def name(i):
        require(i<nc,'invalid name')
        at=strings+unpack('<I',raw,names+8*i)[0]
        return raw[at:raw.index(b'\0',at,strings+stringSize)].decode('utf8')
    require(count>0,'empty material')
    cls,_,_,size,off=unpack('<HHIII',raw,tbl)
    require(name(cls)=='CMaterialInstance' and off+size<=len(raw) and raw[off]==0,'unknown material root')
    end=off+size
    p=off+1
    uses=[]
    atoms=[]
    bound=set()
    def record(field,typ,at,length):
        if typ.startswith(('rRef:','raRef:')) and length==2:
            i=unpack('<H',raw,at)[0]-1
            if i>=0:
                require(i<len(refs),'bad material import')
                uses.append((field,target(refs[i]['path']),at))
                bound.add(i)
    while p+2<=end:
        i=unpack('<H',raw,p)[0]
        if not i:
            p+=2
            break
        t,length=unpack('<HI',raw,p+2)
        require(4<=length<=end-p-4,'bad material field')
        record(name(i),name(t),p+8,length-4)
        p+=length+4
    if p<end:
        n=unpack('<I',raw,p)[0]
        p+=4
        require(n<=(end-p)//8,'bad value count')
        for i in range(n):
            length,k,t=unpack('<IHH',raw,p)
            require(8<=length<=end-p,'bad material value')
            label=name(k)
            atoms.append((label,p+8))
            record('values['+str(i)+'].'+label,name(t),p+8,length-8)
            p+=length
    require(p==end,'trailing material data')
    for ref in refs:
        if ref['ordinal'] not in bound:
            uses.append(('header['+str(ref['ordinal'])+']',target(ref['path']),ref['offset']))
    return uses,atoms


def mesh(d,chunk,fetch,add,imports,embedded):
    entries=defaultdict(dict)
    headers=defaultdict(dict)
    assigned={}
    names=defaultdict(list)
    looks=[]
    bones=[]
    buf=None
    for path,typ,at,n,kind,value,index in d.fields(chunk):
        if path=='localMaterialBuffer.rawData':
            buf=(kind,index,at,n)
        elif path.startswith(('materialEntries[','localMaterialBuffer.rawDataHeaders[')):
            a,_,tail=path.partition('[')
            s,_,key=tail.partition(']')
            group=(entries if a=='materialEntries' else headers)[int(s)]
            if key:
                group[key[1:]]=value
            else:
                group['at']=at
        elif path.startswith('appearances[') and kind=='handle':
            looks.append((index,at))
        elif path.startswith('boneNames['):
            bones.append(value)
        elif path.startswith(('preloadLocalMaterialInstances[','externalMaterials[','preloadExternalMaterials[')):
            slot=int(path.split('[')[1].split(']')[0])
            if kind=='handle':
                assigned[True,slot]=('preload',index,at)
            elif kind=='import':
                assigned[False,slot]=('external',index,at)
    if bones:
        add('bones',chunk,len(bones),pack(bones))
    if headers:
        try:
            raw=fetch(buf,d.buffers)
            cursor=0
            for i,h in sorted(headers.items()):
                lo=int(h.get('offset',0))
                hi=lo+int(h['size'])
                require(cursor==lo and hi<=len(raw),'material header range')
                cursor=hi
                uses,atoms=local(raw[lo:hi])
                owner=-(chunk*1000000+i+1)
                assigned[True,i]=('buffer',owner,lo)
                for field,k,at in uses:
                    add('flow',owner,field,k,lo+at,None)
                for label,at in atoms:
                    add('atom',owner,label,lo+at)
            require(cursor==len(raw),'material header suffix')
        except (ValueError,IndexError,KeyError,TypeError,OverflowError) as exc:
            add('problem',chunk,str(exc))
    for idx,e in entries.items():
        slot=int(e.get('index',0))
        islocal=e.get('isLocalInstance')=='true'
        mode,owner,offset=assigned.get((islocal,slot),('unbound',None,None))
        if mode=='external':
            ref=owner
            owner=-(chunk*1000000+500001+idx)
            add('flow',owner,'externalMaterials['+str(slot)+']',imports[ref],offset,embedded.get(ref))
        add('material',chunk,idx,e.get('name'),e['at'],mode,slot,owner,offset)
        if e.get('name'):
            names[e['name']].append(idx)
    for obj,at in looks:
        add('look',chunk,obj,d.objects[obj][1],at)
        for path,typ,pos,n,kind,value,index in d.fields(obj):
            if path.startswith('chunkMaterials['):
                seq=int(path.split('[')[1].split(']')[0])
                matches=names.get(value,[])
                state='exact' if len(matches)==1 else 'duplicate' if matches else 'unmatched'
                add('part',obj,seq,value,pos,matches[0] if state=='exact' else None,state)


def pack(x):
    return zlib.compress(json.dumps(x,ensure_ascii=False,separators=(',',':')).encode(),1)


@lru_cache(2)
def databases(catalog):
    state=json.loads((DEST/'current.json').read_text('utf8'))
    directory=DEST/state['generation']
    db=open_readonly(current(HOME,catalog))
    require(read_info(db)['snapshot']==state['catalogs'][catalog]['snapshot'],'Stale catalog')
    return db,directory,open_readonly(directory/'index.sqlite')


def batch(job):
    catalog,sid,rows=job
    db,directory,idx=databases(catalog)
    source=db.execute('SELECT * FROM sources WHERE id=?',(sid,)).fetchone()
    path=ROOTS[catalog]/'archive/pc'/source['name']
    a=verified(path,source['header'],source['idx'],source['total'],tuple(json.loads(source['stamp'])))
    out=defaultdict(list)
    with path.open('rb') as f:
        for bid,key,ordinal,sha,first,last in rows:
            d=Objects(directory,idx,dict(sha=sha))
            counts=Counter()
            def add(table,*row, bid=bid, counts=counts):
                out[table].append((bid,*row))
                counts[table]+=1
            imports={i:v for i,v in db.execute("SELECT pos,dst FROM edges INDEXED BY by_source WHERE src=? AND sid=? AND ordinal=? AND label='h'",(key,sid,ordinal))}
            embedded={i:j for i,j,_ in d.embedded}
            localkeys={j:imports[i] for i,j,_ in d.embedded}
            def fetch(buf,buffers, first=first, last=last, ordinal=ordinal, sha=sha):
                kind,i,at,n=buf
                row=dict(segLo=first,segHi=last,ordinal=ordinal)
                if kind=='buffer':
                    return bytes(payload(f,a,row,dict(buffer=i+1,stored=buffers[i][3],size=buffers[i][4])))
                require(kind=='inline','Unknown local buffer')
                block=first_block(f,a,row)
                require(sha256(block).hexdigest()==sha,'Inline mesh changed')
                return bytes(block[at+4:at+n])
            for chunk,o in enumerate(d.objects):
                cls=o[0]
                if chunk==0 or chunk in localkeys or cls in FLOW or cls=='CMesh':
                    add('resource',chunk,localkeys.get(chunk),cls)
                if cls=='CMesh':
                    mesh(d,chunk,fetch,add,imports,embedded)
                elif cls in FLOW:
                    for field,typ,at,_,kind,val,i in d.fields(chunk):
                        if kind=='import':
                            add('flow',chunk,field,imports[i],at,embedded.get(i))
                        if cls=='CMaterialInstance' and field.startswith('values[') and '].' in field:
                            add('atom',chunk,field.split('].',1)[1],at)
                elif cls=='animRig':
                    bones=[r[5] for r in d.fields(chunk) if r[0].startswith('boneNames[')]
                    add('bones',chunk,len(bones),pack(bones))
                elif cls=='appearanceAppearanceDefinition':
                    add('definition',chunk,o[1])
                    for field,typ,at,_,kind,val,i in d.fields(chunk):
                        if kind in ('scalar','import','enum') and not field.startswith('resolvedDependencies['):
                            add('detail',chunk,field,imports[i] if kind=='import' else val,at)
                elif cls=='entEntityTemplate' and not chunk:
                    for j,v in enumerate(d.variants({i:dict(target=k) for i,k in imports.items()})):
                        add('choice',j,v['name'],v['value'],v.get('target'),v['offset'])
            add('audit',json.dumps(counts))
    require(stamp(path)==json.loads(source['stamp']),'Stock changed')
    return out


def prepare(out,state):
    selected={sha:root for sha,root in databases('stock25')[2].execute('SELECT sha,root FROM records')}
    seen={}
    jobs=[]
    for catalog in ROOTS:
        db=databases(catalog)[0]
        physical=[]
        for k,sid,ordinal,sha,digest,first,last,emb,raw,stored in db.execute("""SELECT i.k,i.sid,i.ordinal,i.sha,p.digest,p.segLo,p.segHi,i.embedded,p.rawSize,p.storedSize
            FROM inspections i JOIN providers p INDEXED BY providers_key ON p.k=i.k AND p.sid=i.sid AND p.ordinal=i.ordinal
            WHERE i.status='decoded' ORDER BY i.sid,i.ordinal"""):
            cls=selected[sha]
            if cls not in ROOTS_KEEP and not emb:
                continue
            ident=(sha,digest,raw,stored) if digest and digest.strip('0') else (catalog,sid,ordinal)
            if ident not in seen:
                seen[ident]=len(seen)+1
                if not jobs or jobs[-1][:2]!=(catalog,sid) or len(jobs[-1][2])>=128:
                    jobs.append((catalog,sid,[]))
                jobs[-1][2].append((seen[ident],k,ordinal,sha,first,last))
            physical.append((catalog,sid,ordinal,k,cls,seen[ident],sha))
        out.executemany('INSERT INTO file VALUES(?,?,?,?,?,?,?)',physical)
        print(catalog,len(physical),'physical inputs',len(seen),'distinct so far',flush=True)
    require(len(seen)>100000,'Incomplete stock roots')
    out.executemany('INSERT INTO metadata VALUES(?,?)',[(k,state['catalogs'][k]['snapshot']) for k in ROOTS]+[('generation',state['generation'])])
    out.commit()
    return jobs


def build(db):
    state=json.loads((DEST/'current.json').read_text('utf8'))
    db.executescript(DDL)
    jobs=prepare(db,state)
    start=time.monotonic()
    with ProcessPoolExecutor(max_workers=4) as pool:
        for i,rows in enumerate(pool.map(batch,jobs,buffersize=9),1):
            for name,items in rows.items():
                db.executemany('INSERT INTO '+name+' VALUES('+','.join('?'*len(items[0]))+')',items)
            if i%50==0 or i==len(jobs):
                db.commit()
                print(i,len(jobs),'batches',round(time.monotonic()-start),'seconds',flush=True)
    require(db.execute('SELECT count(*) FROM audit').fetchone()[0]==sum(len(j[2]) for j in jobs),'Missing audit')
    for name,fields in KEYS.items():
        db.execute(f'CREATE INDEX by_{name} ON {name}({fields})')
    db.executescript("""
        CREATE INDEX physical ON file(bid,catalog);
        CREATE INDEX byKey ON file(catalog,k);
        CREATE INDEX localNames ON resource(localKey) WHERE localKey IS NOT NULL;
        CREATE INDEX target ON flow(target,bid);
        CREATE INDEX fromLook ON part(bid,entry);
        CREATE INDEX definitions ON definition(bid,obj);
    """)
    require(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','Material audit failed')
    for issue,n in db.execute('SELECT issue,count(*) FROM problem GROUP BY issue'):
        print('unread buffers',n,issue)
    require(not db.execute('SELECT 1 FROM problem LIMIT 1').fetchone(),'Buffer errors require investigation')
    require(json.loads((DEST/'current.json').read_text('utf8'))['generation']==state['generation'],'Stale generation')


if __name__=='__main__':
    from uuid import uuid4
    stage=DEST/(uuid4().hex+'.materials.stage.sqlite')
    with closing(sqlite3.connect(stage)) as db:
        build(db)
    stage.replace(DEST/'materials.sqlite')
