"""Join actual indexed triangles and their nonzero influences to exact host scopes."""
from collections import Counter,defaultdict
from contextlib import closing
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import sys
import json
import zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import ROOTS,DEST,verified,payload,stamp
from edgedb.storage import HOME,current,open_readonly
from edgedb.structures import Objects
from tools.p3_rigs import weight_state

REPORT=ROOT/'planning/close-rigs.json'
STAGE=DEST/'close-triangles.sqlite'
DB=DEST/'close-rigs.sqlite'


def analyze(data,chunk,desc,indexStart,indexSize,bones):
    import numpy as np
    if chunk['status'] not in ('decoded','out of range'):
        return dict(status=chunk['status'])
    nv=int(chunk['numVertices'])
    ni=int(chunk.get('numIndices',0))
    size={'IBCT_IndexUShort':2,'IBCT_IndexUInt':4}.get(desc.get('pe'))
    start=int(desc.get('teOffset',0))
    if size is None or ni%3 or start+ni*size>indexSize or indexStart+indexSize>len(data):
        return dict(status='unverified index',info=desc)
    ids=np.frombuffer(data,dtype='<u'+str(size),count=ni,offset=indexStart+start)
    if ni and ids.max()>=nv:
        return dict(status='index out of range')
    used=np.unique(ids)
    lanes=chunk['lanes']
    if lanes not in (4,8) or int(chunk['stride'])<8+lanes*2:
        raise ValueError('unsupported skin')
    raw=np.ndarray((nv,2*lanes),dtype=np.uint8,buffer=data,offset=int(chunk['byteOffset'])+8,
                  strides=(int(chunk['stride']),1))
    ix,w=raw[:,:lanes],raw[:,lanes:]
    sums=w.sum(axis=1,dtype=np.int32)
    if (int(sums.min()),int(sums.max()),int((sums==0).sum()))!=(chunk['minSum'],chunk['maxSum'],chunk['zeroWeight']):
        raise ValueError('vertex control mismatch')
    total=np.flatnonzero(np.bincount(ix.ravel(),weights=w.ravel(),minlength=256)).tolist()
    if total!=chunk['positive']:
        raise ValueError('positive index drift')
    active=ix[used]
    strengths=w[used]
    selected=np.flatnonzero(np.bincount(active.ravel(),weights=strengths.ravel(),minlength=256)).tolist()
    bad=[i for i in selected if i>=len(bones)]
    return dict(status='invalid bone' if bad else 'indexed',bad=bad,vertices=nv,used=len(used),
            zero=int((sums[used]==0).sum()),unusual=int((abs(sums[used]-255)>lanes).sum()),
            at=indexStart+start,triangles=ni//3,positive=selected,lod=chunk.get('lodMask'),original=weight_state(chunk))


def group(job):
    cat,sid,entries=job
    pub=json.loads((DEST/'current.json').read_bytes())
    folder=DEST/pub['generation']
    out=[]
    with closing(open_readonly(current(HOME,cat))) as stock,closing(open_readonly(folder/'index.sqlite')) as idx,closing(open_readonly(DEST/'geometry.sqlite')) as geo:
        src=stock.execute('SELECT * FROM sources WHERE id=?',(sid,)).fetchone()
        path=ROOTS[cat]/'archive/pc'/src['name']
        arc=verified(path,src['header'],src['idx'],src['total'],tuple(json.loads(src['stamp'])))
        with path.open('rb') as f:
            for k,n,bid,obj,mid,sha in entries:
                mesh=json.loads(zlib.decompress(geo.execute("SELECT data FROM objects WHERE bid=? AND obj=?",(bid,obj)).fetchone()[0]))
                result=dict(bones=mesh['names'],parts=[])
                if mesh.get('digest') and mesh.get('buffer') is not None and mesh.get('render') is not None:
                    block=Objects(folder,idx,dict(sha=sha))
                    i=mesh['buffer']
                    row=stock.execute('SELECT * FROM providers WHERE k=? AND sid=? AND ordinal=?',(k,sid,n)).fetchone()
                    data=payload(f,arc,row,dict(buffer=i+1,stored=block.buffers[i][3],size=block.buffers[i][4]))
                    if sha256(data).hexdigest()!=mesh['digest']:
                        raise ValueError('stale mesh bytes')
                    fields=defaultdict(dict)
                    start=size=0
                    for field,t,at,length,mode,v,slot in block.fields(mesh['render']):
                        if field=='header.indexBufferOffset':
                            start=int(v)
                        if field=='header.indexBufferSize':
                            size=int(v)
                        if '.chunkIndices.' in field and (m:=re.fullmatch(r'header\.renderChunkInfos\[(\d+)\]\.chunkIndices\.(pe|teOffset)',field)):
                            fields[int(m[1])][m[2]]=v
                    for j,chunk in enumerate(mesh['parts']):
                        result['parts'].append(analyze(data,chunk,fields[j],start,size,mesh['names']))
                out.append((mid,cat,sid,n,bid,obj,sha,zlib.compress(json.dumps(result,separators=(',',':')).encode(),1)))
        if stamp(path)!=json.loads(src['stamp']):
            raise ValueError('source changed during read')
    return out


def scan():
    with closing(sqlite3.connect(STAGE)) as out,closing(open_readonly(DEST/'materials.sqlite')) as m,closing(open_readonly(DEST/'selection-rigs.sqlite')) as rr:
        out.execute('CREATE TABLE IF NOT EXISTS geometry(mid INTEGER PRIMARY KEY,cat TEXT,sid INT,ordinal INT,bid INT,obj INT,sha TEXT,data BLOB)')
        todo={(bid,obj):mid for mid,bid,obj in rr.execute("""SELECT id,bid,obj FROM mesh WHERE id IN
              (SELECT DISTINCT geometry FROM route WHERE status IN ('weighted names missing','unverified weights','some hosts'))""")}
        needed=set(todo.values())
        done={mid for mid, in out.execute('SELECT mid FROM geometry')}
        owners={}
        for cat,sid,n,k,bid,sha in m.execute("SELECT catalog,sid,ordinal,k,bid,sha FROM file ORDER BY catalog,sid,ordinal"):
            if bid not in owners:
                owners[bid]=(cat,sid,n,k,sha)
        chunks=defaultdict(list)
        for (bid,obj),mid in sorted(todo.items()):
            if mid in done:
                continue
            cat,sid,n,k,sha=owners[bid]
            chunks[cat,sid].append((k,n,bid,obj,mid,sha))
        jobs=[(cat,sid,rows[i:i+128]) for (cat,sid),rows in chunks.items() for i in range(0,len(rows),128)]
        print('geometry',len(needed),'remaining batches',len(jobs),flush=True)
        with ProcessPoolExecutor(3) as workers:
            for j,batch in enumerate(workers.map(group,jobs)):
                with out:
                    out.executemany('INSERT INTO geometry VALUES(?,?,?,?,?,?,?,?)',batch)
                if j%10==0:
                    print(j,len(jobs),flush=True)
        if {mid for mid, in out.execute('SELECT mid FROM geometry')}!=needed:
            raise ValueError('missing mesh coverage')


if __name__=='__main__' and '--collect' in sys.argv:
    scan()


def unpack(blob):
    return json.loads(zlib.decompress(blob))


def select(mesh,mask,disabled):
    parts=mesh['parts']
    active=set()
    anomaly=zero=invalid=0
    included=[]
    hidden=[]
    unresolved=[]
    for i,p in enumerate(parts):
        if p['status'] in ('static','empty'):
            continue
        if disabled or (mask is not None and i<64 and not (int(mask)>>i)&1):
            hidden.append(i)
            continue
        if p['status']!='indexed':
            invalid+=1
            continue
        if i>=64:
            unresolved.append(i)
        included.append(i)
        active.update(mesh['bones'][j] for j in p['positive'])
        anomaly+=p['unusual']
        zero+=p['zero']
    return dict(included=included,hidden=hidden,unknown=unresolved,invalid=invalid,zero=zero,
                unusual=anomaly,active=sorted(active))


def cover(hosts,active,rigs):
    results=[]
    for host in hosts:
        gaps=[]
        for b in host['branches']:
            joint=set().union(*(rigs.get(k,set()) for k in b['rigs']))
            gaps.append(sorted(active-joint))
        all_covered=bool(active and gaps and not host['implicit'] and not any(gaps))
        present=set().union(*(rigs.get(k,set()) for _,_,k,_ in host['available']))
        results.append((all_covered,bool(active and active<=present),gaps))
    return results


def routes(cat,m,g,rr,vis,t,out):
    rigdata={bid:set(unpack(data)['names']) for bid,data in g.execute("SELECT bid,data FROM objects WHERE kind='animRig' AND obj=0")}
    rigs={}
    for k,bid in m.execute("SELECT DISTINCT k,bid FROM file WHERE catalog=? AND root='animRig'",(cat,)):
        if bid in rigdata:
            rigs[k]=rigs.get(k,rigdata[bid])&rigdata[bid]
    @lru_cache(8192)
    def scope(index):
        return unpack(rr.execute('SELECT variants FROM scope WHERE id=?',(index,)).fetchone()[0])
    @lru_cache(8192)
    def mesh(mid):
        row=t.execute('SELECT data FROM geometry WHERE mid=?',(mid,)).fetchone()
        return unpack(row[0]) if row else dict(bones=[],parts=[])
    counts=Counter()
    samples={}
    states=defaultdict(Counter)
    distinct=set()
    for rid,k,component,mid,src,status,index,reason in rr.execute("""SELECT rid,k,component,geometry,mesh,status,scope,reason
              FROM route WHERE cat=? AND status IN ('weighted names missing','unverified weights','some hosts') ORDER BY rid""",(cat,)):
        counts['routes']+=1
        mask,enabled=vis.execute('SELECT mask,enabled FROM link WHERE cat=? AND rid=?',(cat,rid)).fetchone()
        obj=mesh(mid)
        if mid not in distinct:
            distinct.add(mid)
            for p in obj['parts']:
                if 'vertices' in p:
                    counts['vertices']+=p['vertices']
                    counts['referenced']+=p['used']
                    counts['triangles']+=p['triangles']
                    counts['zeroVertices']+=p['zero']
                    counts['unusualVertices']+=p['unusual']
        selected=select(obj,mask,enabled in ('false',0))
        active=set(selected['active'])
        if mask is not None:
            counts['explicit']+=1
        outcome=None
        if enabled in ('false',0):
            outcome='explicitly disabled'
        elif not obj['parts']:
            outcome='no weighted payload'
        elif selected['invalid']:
            outcome='invalid bone index'
        elif not active:
            outcome='no selected positive influence'
        elif selected['unknown']:
            outcome='ordinal beyond mask'
        hits=0
        available=0
        hosts=scope(index)
        examples=[]
        if not outcome:
            for i,(confirmed,assembled,gaps) in enumerate(cover(hosts,active,rigs)):
                hits+=int(confirmed)
                available+=int(assembled)
                if len(examples)<3 or (confirmed and hits==1):
                    examples.append(dict(host=i,root=hosts[i]['root'],definition=hosts[i]['definition'],direct=confirmed,
                          coexisting=assembled,missing=gaps,rigs=[b['rigs'] for b in hosts[i]['branches']]))
            if hosts and hits==len(hosts):
                outcome='names on every host'
                counts['boundAll']+=1
                if selected['unusual']:
                    counts['boundAnomaly']+=1
                if status=='weighted names missing':
                    counts['maskRecovery']+=1
                if status=='unverified weights' and not selected['unusual']:
                    counts['maskedWeights']+=1
            elif hits:
                outcome='names on some hosts'
            elif available:
                outcome='other components in same host'
            else:
                outcome='names still missing'
        states[status][outcome]+=1
        counts['excludedRoutes']+=outcome in ('explicitly disabled','no selected positive influence')
        counts['excludedWeighted']+=status=='weighted names missing' and outcome in ('explicitly disabled','no selected positive influence')
        counts['coexistingOnly']+=outcome=='other components in same host'
        note=dict(key=k,mesh=src,component=component,mask=mask,enabled=enabled,geometry=mid,
            earlier=status,reason=reason,hosts=len(hosts),withNames=hits,coexisting=available,
            selected=selected,examples=examples)
        out.execute('INSERT INTO route VALUES(?,?,?,?,?,?,?)',(cat,rid,k,src,status,outcome,json.dumps(note,separators=(',',':'))))
        samples.setdefault((status,outcome),dict(id=src,title=f'{component} · route {rid}',detail=f"{status} → {outcome}. {len(active)} positive bone names. {selected['unusual']} selected vertices outside the sum tolerance."))
    return counts,{k:dict(v) for k,v in states.items()},list(samples.values())


def report(check):
    from contextlib import ExitStack
    pub=json.loads((DEST/'current.json').read_bytes())
    tmp=DB.with_suffix('.building')
    with ExitStack() as stack:
        m,g,rr,v,t=[stack.enter_context(closing(open_readonly(DEST/(name+'.sqlite'))))
             for name in ('materials','geometry','selection-rigs','visibility','close-triangles')]
        out=stack.enter_context(closing(sqlite3.connect(':memory:' if check else tmp)))
        out.executescript('DROP TABLE IF EXISTS route; CREATE TABLE route(cat TEXT,rid INTEGER,k TEXT,mesh TEXT,prior TEXT,state TEXT,detail TEXT,PRIMARY KEY(cat,rid)) WITHOUT ROWID;')
        result=dict(generation=pub['generation'],catalogs={})
        for cat in ROOTS:
            n,states,examples=routes(cat,m,g,rr,v,t,out)
            out.commit()
            print(cat,n,states,flush=True)
            result['catalogs'][cat]=dict(snapshot=pub['catalogs'][cat]['snapshot'],counts=n,states=states,examples=examples,
                summary=f"{n['boundAll']:,} rechecked routes have all selected positive bone names on every explicit host branch. {n['boundAnomaly']:,} of these still have unusual weight sums.",
                findings=[dict(title='Index buffers',detail=f"{n['referenced']:,} of {n['vertices']:,} vertices occur in indexed triangles. {n['zeroVertices']:,} have zero total weight."),
                    dict(title='Stored mask',detail=f"{n['excludedWeighted']:,} previously incomplete routes are disabled or have no selected weighted chunks. {n['maskRecovery']:,} have complete name coverage once the explicit mask is applied."),
                    dict(title='Host scope',detail=f"{n['coexistingOnly']:,} routes can find all names elsewhere on a single recorded host, without a verified rig link for that combination.")])
        if check:
            from itertools import zip_longest
            with closing(open_readonly(DB)) as store:
                for expected,got in zip_longest(out.execute('SELECT * FROM route ORDER BY cat,rid'),store.execute('SELECT * FROM route ORDER BY cat,rid')):
                    if not got or expected!=tuple(got):
                        raise ValueError('route evidence drift')
            if result!=json.loads(REPORT.read_bytes()):
                raise ValueError('rig summary drift')
    if not check:
        tmp.replace(DB)
        REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__' and '--collect' not in sys.argv:
    if '--check' not in sys.argv:
        scan()
    report('--check' in sys.argv)
