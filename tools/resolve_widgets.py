"""Read both representations of stock Ink library entries, retaining controller witnesses."""
from collections import Counter,defaultdict,deque
from contextlib import closing
from pathlib import Path
from hashlib import sha256
from struct import unpack_from
import sys,json,re,sqlite3
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.packages import WIDGET,read_package
from edgedb.structures import Objects
from tools.index_packages import ROOTS,DEST,verified,stamp,payload,first_block

DB=DEST/'resolve-widgets.sqlite'
PLAN=ROOT/'planning/resolve-widgets.json'
ITEM=re.compile(r'libraryItems\[(\d+)\]\.(name|package|packageData)')
SCHEMA="""
CREATE TABLE hosts(cat TEXT,k TEXT,path TEXT,sid INT,ordinal INT,sha TEXT,
    PRIMARY KEY(cat,sid,ordinal)) WITHOUT ROWID;
CREATE INDEX contents ON hosts(sha);
CREATE TABLE items(sha TEXT,item INT,name TEXT,at INT,buffer INT,authored TEXT,compiled TEXT,
    PRIMARY KEY(sha,item)) WITHOUT ROWID;
CREATE TABLE captures(sha TEXT PRIMARY KEY,form TEXT,bytes INT,objects INT,edges INT,imports INT,
    classes TEXT,issues TEXT,fault TEXT) WITHOUT ROWID;
CREATE TABLE controllers(sha TEXT,owner INT,src TEXT,field TEXT,at INT,dst INT,kind TEXT,start INT,trace TEXT);
CREATE INDEX classes ON controllers(kind,sha);
CREATE INDEX hashes ON controllers(sha);
"""


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def authored(data):
    require(len(data)>=160 and data[:4]==b'CR2W' and 191<=unpack_from('<I',data,4)[0]<=195,'Expected nested CR2W')
    strings,names,imports,chunks=[unpack_from('<II',data,40+12*i) for i in (0,1,2,4)]
    for (pos,n),size in zip((strings,names,imports,chunks),(1,8,8,24)):
        require(not n or 160<=pos<=pos+n*size<=len(data),'Invalid nested directory')
    cache={}
    def name(i):
        if i not in cache:
            require(i<names[1],'Invalid nested string index')
            at=strings[0]+unpack_from('<I',data,names[0]+8*i)[0]
            end=data.find(b'\0',at,sum(strings))
            require(at<=end,'Missing nested string terminator')
            cache[i]=data[at:end].decode('utf8')
        return cache[i]
    objects=[]
    handles=[]
    for ix in range(chunks[1]):
        kind,_,_,size,start=unpack_from('<HHIII',data,chunks[0]+24*ix)
        stop=start+size
        require(size>=3 and 160<=start<stop<=len(data) and not data[start],'Invalid nested object')
        objects.append(dict(type=name(kind),offset=start))
        pos=start+1
        while True:
            require(pos+2<=stop,'Missing field terminator')
            key=unpack_from('<H',data,pos)[0]
            if not key:
                break
            require(pos+8<=stop,'Invalid property header')
            typ,n=unpack_from('<HI',data,pos+2)
            require(4<=n<=stop-pos-4,'Property size outside object')
            t=name(typ)
            at=pos+8
            if t.startswith(('handle:','array:handle:')):
                count=1
                if t.startswith('array:'):
                    require(n>=8,'Missing handle count')
                    count=unpack_from('<I',data,at)[0]
                    at+=4
                require(at+4*count==pos+n+4,'Unexpected handle width')
                for j in range(count):
                    dst=unpack_from('<I',data,at+4*j)[0]
                    if dst:
                        require(dst<=chunks[1],'Invalid nested widget handle')
                        handles.append(dict(index=ix,object=dst-1,offset=at+4*j,type=t,
                             field=name(key)+(f'[{j}]' if t.startswith('array:') else '')))
            pos+=n+4
    require(objects and objects[0]['type']=='inkWidgetLibraryItemInstance','Unexpected nested root')
    return dict(objects=objects,handles=handles,imports=range(imports[1]),issues={})


def follow(row):
    """Use only strong handles reached from this item's own root."""
    graph=defaultdict(list)
    for edge in row['handles']:
        if edge['type'].startswith(('handle:','array:handle:')):
            graph[edge['index']].append(edge)
    todo=deque([0])
    seen={0:[]}
    objs=row['objects']
    while todo:
        source=todo.popleft()
        for edge in graph[source]:
            target=edge['object']
            path=seen[source]+[[source,edge['field'],edge['offset'],target]]
            if target not in seen:
                seen[target]=path
                todo.append(target)
            if 'controller' in edge['type'].lower() or 'controller' in edge['field'].lower():
                yield source,objs[source]['type'],edge['field'],edge['offset'],target,objs[target]['type'],objs[target]['offset'],json.dumps(path,separators=(',',':'))


def decode(db,data,form,cache):
    digest=sha256(data).hexdigest()
    if digest in cache:
        return digest
    cache.add(digest)
    try:
        record=authored(data) if form=='authored' else read_package(data,WIDGET)
    except ValueError as e:
        db.execute("INSERT INTO captures VALUES(?,?,?,0,0,0,'{}','{}',?)",(digest,form,len(data),str(e)))
        return digest
    classes=Counter(x['type'] for x in record['objects'])
    db.execute('INSERT INTO captures VALUES(?,?,?,?,?,?,?,?,NULL)',(digest,form,len(data),len(record['objects']),
          len(record['handles']),len(record['imports']),json.dumps(classes),json.dumps(record['issues'])))
    db.executemany('INSERT INTO controllers VALUES(?,?,?,?,?,?,?,?,?)',((digest,*x) for x in follow(record)))
    return digest


def collect():
    pub=json.loads((DEST/'current.json').read_bytes())
    loc=DEST/pub['generation']
    tmp=DB.with_suffix('.next')
    cache=set()
    with closing(sqlite3.connect(tmp)) as db,closing(open_readonly(loc/'index.sqlite')) as idx:
        for table in ('captures','controllers','items','hosts'):
            db.execute('DROP TABLE IF EXISTS '+table)
        db.executescript(SCHEMA)
        shapes={sha for sha, in idx.execute("SELECT sha FROM records WHERE root='inkWidgetLibraryResource'")}
        for cat,root in ROOTS.items():
            with closing(open_readonly(current(HOME,cat))) as stock,db:
                query="""SELECT p.*,i.sha FROM providers p JOIN inspections i USING(sid,ordinal)
                     WHERE p.k IN (SELECT k FROM names WHERE name LIKE '%.inkwidget') ORDER BY p.sid,p.ordinal"""
                entries=defaultdict(list)
                for row in stock.execute(query):
                    require(row['sha'] in shapes,'Unexpected widget class')
                    entries[row['sid']].append(row)
                for sid,group in entries.items():
                    sr=stock.execute('select * from sources where id=?',(sid,)).fetchone()
                    path=root/'archive/pc'/sr['name']
                    expected=tuple(json.loads(sr['stamp']))
                    require(tuple(stamp(path))==expected,'Archive changed')
                    archive=verified(path,sr['header'],sr['idx'],sr['total'],expected)
                    with path.open('rb') as stream:
                        for row in group:
                            key=row['k']
                            filename=stock.execute('SELECT name FROM names WHERE k=? ORDER BY name LIMIT 1',(key,)).fetchone()[0]
                            head=first_block(stream,archive,row)
                            sha=sha256(head).hexdigest()
                            require(sha==row['sha'],'Widget digest changed')
                            db.execute('INSERT INTO hosts VALUES(?,?,?,?,?,?)',(cat,key,filename,sid,row['ordinal'],sha))
                            obj=Objects(loc,idx,row)
                            items=defaultdict(dict)
                            for f,t,at,size,m,v,ix in obj.fields(0):
                                match=ITEM.fullmatch(f)
                                if match:
                                    items[int(match[1])][match[2]]=v,at,size,ix
                            for slot,props in items.items():
                                name=props.get('name',(None,))[0]
                                inline=compiled=pos=buf=None
                                if 'package' in props:
                                    _,pos,size,_=props['package']
                                    length=unpack_from('<I',head,pos)[0]
                                    require(length+4==size,'Invalid inline size')
                                    if length:
                                        inline=decode(db,head[pos+4:pos+size],'authored',cache)
                                if 'packageData' in props:
                                    _,p,size,buf=props['packageData']
                                    if buf>=0:
                                        desc=obj.buffers[buf]
                                        raw=payload(stream,archive,row,dict(buffer=buf+1,stored=desc[3],size=desc[4]))
                                        compiled=decode(db,raw,'compiled',cache)
                                    elif size>4:
                                        require(size==4+unpack_from('<I',head,p)[0],'Inline package changed')
                                        compiled=decode(db,head[p+4:p+size],'compiled',cache)
                                values=sha,slot,name,pos,buf,inline,compiled
                                if not db.execute('INSERT OR IGNORE INTO items VALUES(?,?,?,?,?,?,?)',values).rowcount:
                                    require(db.execute('SELECT * FROM items WHERE sha=? AND item=?',(sha,slot)).fetchone()==values,'Competing buffers')
            print(cat,'widget files',db.execute('SELECT count(*) FROM hosts WHERE cat=?',(cat,)).fetchone(),flush=True)
        require(set(r[0] for r in db.execute('select distinct sha from hosts'))==shapes,'Incomplete widget census')
        print(db.execute('select form,count(*),sum(objects),sum(edges),fault from captures group by form,fault').fetchall())
        db.commit()
    tmp.replace(DB)


if __name__=='__main__' and '--collect' in sys.argv:
    collect()


def nearest(bundle,chain,method):
    declarations=defaultdict(list)
    for symbol in bundle.dispatch.get(method,()):
        f=bundle.symbols[symbol]
        if not f.flags&1:
            declarations[f.parent].append(symbol)
    for parent in chain:
        if parent in declarations:
            return sorted(declarations[parent])
    return []


def summarize(cat,snapshot,w,previous):
    from tools.p4_receivers import Bundle,Resolution,signature
    counts=Counter()
    controllers=defaultdict(dict)
    captures={row['sha']:row for row in w.execute('SELECT * FROM captures')}
    for row in w.execute('SELECT * FROM controllers ORDER BY sha,at'):
        if row['field'] in ('gameController','logicController') or row['field'].startswith('secondaryControllers['):
            controllers[row['sha']].setdefault(row['kind'],row)
    require(not any(v['fault'] for v in captures.values()),'Widget decode incomplete')
    known=defaultdict(list)
    classes=Counter()
    copies=Counter()
    different=[]
    counts['files']=w.execute('select count(*) from hosts where cat=?',(cat,)).fetchone()[0]
    rows=w.execute("""SELECT h.*,i.item,i.name,i.at,i.buffer,i.authored,i.compiled
                 FROM hosts h JOIN items i USING(sha) WHERE cat=? ORDER BY sid,ordinal,item""",(cat,))
    for row in rows:
        counts['items']+=1
        inline,packed=row['authored'],row['compiled']
        require(inline and captures[inline]['form']=='authored','Invalid inline package')
        counts['inlineObjects']+=captures[inline]['objects']
        first=set(controllers[inline])
        second=set()
        basis='inline'
        if packed:
            require(captures[packed]['form']=='compiled','Invalid compiled package')
            counts['paired']+=1
            counts['compiledObjects']+=captures[packed]['objects']
            second=set(controllers[packed])
            basis='both'
            if first!=second:
                counts['differentClasses']+=1
                different.append(dict(key=row['k'],item=row['item'],name=row['name'],path=row['path'],
                                      onlyInline=sorted(first-second),onlyCompiled=sorted(second-first)))
            else:
                counts['sameClasses']+=1
            if first and second:
                counts['pairedWithController']+=1
            eligible=first&second
        else:
            counts['inlineOnly']+=1
            eligible=first
        if eligible:
            counts['withControllers']+=1
        for name in sorted(eligible):
            x=dict(row)
            x['basis']=basis
            for field,sha in (('inlineBinding',inline),('packageBinding',packed)):
                if sha:
                    h=controllers[sha][name]
                    x[field]=dict(source=h['src'],object=h['dst'],type=name,at=h['start'],field=h['field'],pointer=h['at'],
                                  steps=json.loads(h['trace']))
            known[name].append(x)
            classes[name]+=1
            copies[basis]+=1
    counts['controllerClasses']=len(known)
    counts['dualClassItems']=copies['both']
    counts['singleClassItems']=copies['inline']
    raw=(ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
    meta=dict(previous.execute('SELECT * FROM metadata'))
    require(meta[cat+'Sha256']==sha256(raw).hexdigest() and meta[cat]==snapshot,'Script evidence mismatch')
    bundle=Bundle(raw)
    ancestors=Resolution(bundle).ancestors
    active=defaultdict(list)
    for name,items in known.items():
        if name not in bundle.classes:
            continue
        counts['scriptClasses']+=1
        cls=bundle.classes[name]
        chain=ancestors[cls]
        best=min(items,key=lambda x:(x['basis']!='both',x['sid'],x['ordinal'],x['item']))
        for a in chain:
            active[a].append((name,chain,best))
    calls=[]
    seen={}
    for row in previous.execute("""SELECT * FROM entry WHERE cat=? AND kind='calls' AND matches=0 ORDER BY at""",(cat,)):
        counts['previous']+=1
        if row['basis']!='implicit self':
            continue
        f=bundle.symbols[row['src']]
        require(signature(bundle,row['src'])==(row['owner'],row['method']),'Wrong entrypoint')
        if f.flags&1:
            continue
        ids=json.loads(row['proof'])['ids']
        options=[]
        for name,chain,example in active[f.parent]:
            if f.id not in nearest(bundle,chain,f.name):
                continue
            targets=nearest(bundle,chain,row['name'])
            if not targets or not set(targets)<set(ids):
                continue
            seen[name]=example
            options.append(dict(controller=name,basis=example['basis'],
                         destinations=[dict(id=k,owner=signature(bundle,k)[0],method=signature(bundle,k)[1]) for k in targets]))
        if not options:
            continue
        narrowed={v['id'] for x in options for v in x['destinations']}
        counts['additional']+=1
        counts['both']+=any(x['basis']=='both' for x in options)
        counts['narrowerUnion']+=narrowed<set(ids)
        counts['allPrior']+=narrowed==set(ids)
        counts['singleTarget']+=len(narrowed)==1
        counts['multipleTargets']+=len(narrowed)>1
        calls.append(dict(at=row['at'],src=f.id,owner=row['owner'],method=f.name,call=row['name'],prior=ids,
                          options=options,targets=sorted(narrowed)))
    counts['remaining']=counts['previous']-counts['additional']
    require(counts['previous']==1438 and counts['items']==counts['paired']+counts['inlineOnly'],'Widget partition')
    examples=[]
    for x in sorted(calls,key=lambda x:-len(x['options']))[:5]:
        option=x['options'][0]
        owner=option['controller']
        example=seen[owner]
        target=option['destinations'][0]
        examples.append(dict(title=owner+' · '+x['call'].split(';')[0],id=example['k'],
          detail=f"{example['path']} stores {owner}. If it receives {x['method'].split(';')[0]}, the call at script byte {x['at']} admits {target['owner']} under nearest-ancestor dispatch."))
    print(cat,dict(counts),flush=True)
    return dict(snapshot=snapshot,counts=counts,classes=dict(classes),different=different,
                witnesses=seen,calls=calls,examples=examples,
        summary=f"{counts['additional']:,} of {counts['previous']:,} remaining script calls have a narrower example from a stored Ink controller. {counts['remaining']:,} still lack a supported example.",
        findings=[dict(title='Widget libraries',detail=f"All {counts['files']:,} files contain {counts['items']:,} library items. The embedded layouts describe {counts['inlineObjects']:,} objects. The compiled copies describe {counts['compiledObjects']:,} objects."),
            dict(title='Two representations',detail=f"{counts['sameClasses']:,} item pairs have the same set of reachable controller classes. {counts['differentClasses']:,} differ. {counts['inlineOnly']:,} items have only the embedded layout."),
            dict(title='Conditional dispatch',detail=f"{counts['both']:,} sites have a witness in both representations. Across all observed options, {counts['narrowerUnion']} have fewer targets and {counts['singleTarget']} have just one. The other {counts['allPrior']} retain all prior options.")])


def publish(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    result=dict(generation=pub['generation'],catalogs={})
    with closing(open_readonly(DB)) as w,closing(open_readonly(DEST/'repair-scripts.sqlite')) as previous:
        for cat in ROOTS:
            result['catalogs'][cat]=summarize(cat,pub['catalogs'][cat]['snapshot'],w,previous)
    if check:
        require(result==json.loads(PLAN.read_bytes()),'Widget publication changed')
    else:
        PLAN.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n','utf8')


if __name__=='__main__' and '--collect' not in sys.argv:
    if '--report' not in sys.argv and '--check' not in sys.argv:
        collect()
    publish('--check' in sys.argv)
