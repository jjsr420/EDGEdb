"""Read all indexed mesh render headers, positive skin weights, rig trees and material techniques."""
from contextlib import closing
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sys,time,sqlite3,json,zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import verified,payload,ROOTS,stamp
from tools.impact_join import BASE,HOME,current,open_readonly,require,read_info_for
from edgedb.structures import Objects

def pack(v):
    return zlib.compress(json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),2)

def unpack(v):
    return json.loads(zlib.decompress(v))

def vec(v):
    return [float(n) for n in v.split(',')]

def skin(data,info,bones):
    import numpy as np
    slots=info.get('layout',{})
    items=[slots[i] for i in sorted(slots) if not int(slots[i].get('streamIndex',0))]
    indices=[e for e in items if e.get('usage')=='PS_SkinIndices']
    weights=[e for e in items if e.get('usage')=='PS_SkinWeights']
    if not indices and not weights:
        return dict(status='static')
    count=len(indices)*4
    kinds=[x.get('type') for x in items[:1+2*len(indices)]]
    if (not count or len(indices)!=len(weights) or items[:1+2*len(indices)]!=[items[0],*indices,*weights]
            or items[0].get('usage')!='PS_Position' or kinds[0]!='PT_Short4N'
            or any(e.get('type')!='PT_UByte4' for e in indices) or any(e.get('type')!='PT_UByte4N' for e in weights)
            or [int(i.get('usageIndex',0)) for i in indices]!=list(range(len(indices)))
            or [int(i.get('usageIndex',0)) for i in weights]!=list(range(len(weights)))):
        return dict(status='unknown layout',kinds=kinds)
    n=int(info.get('numVertices',0))
    stride=int(info.get('stride',0))
    start=int(info.get('byteOffset',0))
    if not n:
        return dict(status='empty')
    if n<0 or stride<8+2*count or start+n*stride>len(data) or start<0:
        return dict(status='invalid span')
    a=np.ndarray((n,2*count),dtype=np.uint8,buffer=data,offset=start+8,strides=(stride,1))
    ids,w=a[:,:count],a[:,count:]
    sums=w.sum(axis=1)
    used=np.flatnonzero(np.bincount(ids.ravel(),weights=w.ravel(),minlength=256)).tolist()
    wrong=sum(i>=bones for i in used)
    return dict(status='out of range' if wrong else 'decoded',positive=used,badIndices=wrong,
                zeroWeight=int((sums==0).sum()),minSum=int(sums.min()),maxSum=int(sums.max()),lanes=count)

def read_rig(d,ch,imports):
    names=[]
    parents=[]
    transforms=defaultdict(dict)
    model=defaultdict(dict)
    retarget=[]
    for p,typ,at,_,kind,val,i in d.fields(ch):
        if p.startswith('boneNames['):
            names.append(val)
        elif p.startswith('boneParentIndexes['):
            parents.append(int(val))
        elif p.startswith('boneTransforms['):
            j,_,key=p[15:].partition('].')
            transforms[int(j)][key]=vec(val)
        elif p.startswith(('aPoseMS[','referencePoseMS[')) and typ=='Float':
            j,_,key=p.split('[',1)[1].partition('].')
            model[int(j)][p.split('[')[0]+'.'+key]=float(val)
        elif 'retarget' in p.lower() and kind=='import':
            retarget.append([p,imports[i],at])
    require(len(names)==len(parents)==len(transforms),'Incomplete pose')
    depths=[]
    for i in range(len(parents)):
        seen=set()
        while i!=-1:
            require(0<=i<len(parents) and i not in seen,'Invalid rig parent')
            seen.add(i)
            i=parents[i]
        depths.append(len(seen)-1)
    return dict(names=names,parents=parents,transforms=[transforms[i] for i in range(len(names))],
                depth=max(depths,default=0),model=model,retarget=retarget)

def render(d,ch,read,bonecount):
    parts=defaultdict(dict)
    pointer=None
    for p,typ,at,_,kind,val,i in d.fields(ch):
        if p=='renderBuffer' and kind=='buffer':
            pointer=i
        if not p.startswith('header.renderChunkInfos['):
            continue
        j,sep,key=p.split('[',1)[1].partition(']')
        part=parts[int(j)]
        if not key:
            part['offset']=at
        elif key in ('.lodMask','.renderMask','.numVertices','.numIndices','.vertexFactory'):
            part[key[1:]]=val
        elif key=='.chunkVertices.byteOffsets[0]':
            part['byteOffset']=val
        elif key=='.chunkVertices.vertexLayout.slotStrides[0]':
            part['stride']=val
        elif '.vertexLayout.elements[' in key and val is not None:
            index,_,field=key.split('elements[')[1].partition('].')
            if field:
                part.setdefault('layout',{}).setdefault(int(index),{})[field]=val
    data=None
    digest=None
    for part in parts.values():
        any_skin=any(e.get('usage') in ('PS_SkinIndices','PS_SkinWeights') for e in part.get('layout',{}).values())
        if any_skin and data is None and pointer is not None:
            data=read(pointer)
            digest=sha256(data).hexdigest()
        if any_skin and data is None:
            part['status']='no buffer'
        else:
            part.update(skin(data,part,bonecount))
        if part['status']!='unknown layout':
            part.pop('layout',None)
    return list(parts.values()),digest,pointer

def mesh(d,ch,read):
    names=[]
    matrices=defaultdict(dict)
    renderIndex=None
    props={}
    for p,t,at,size,kind,val,i in d.fields(ch):
        if p.startswith('boneNames['):
            names.append(val)
        elif p.startswith('boneRigMatrices[') and t=='Float':
            j,_,key=p.split('[',1)[1].partition('].')
            matrices[int(j)][key]=float(val)
        elif p=='renderResourceBlob' and kind=='handle':
            renderIndex=i
        elif '[' not in p and '.' not in p and (t=='Bool' or 'appearance' in p.lower()):
            props[p]=val
    data=dict(names=names,flags=props,matrices=[],render=renderIndex,parts=[])
    for j in range(len(matrices)):
        row=matrices[j]
        data['matrices'].append([row.get(a+'.'+b) for a in 'XYZW' for b in 'XYZW'])
    if renderIndex is not None and d.objects[renderIndex][0]=='rendRenderMeshBlob':
        data['parts'],data['digest'],data['buffer']=render(d,renderIndex,read,len(names))
    return data

def shader(d,ch):
    rows=[]
    for p,t,at,n,k,v,i in d.fields(ch):
        if (k in ('scalar','enum') and (p.startswith('techniques[') or '[' not in p)):
            rows.append([p,v,at])
    return rows

@lru_cache(2)
def dbs(cat):
    state=json.loads((BASE/'current.json').read_text('utf8'))
    folder=BASE/state['generation']
    return folder,open_readonly(folder/'index.sqlite'),open_readonly(current(HOME,cat))

def group(job):
    cat,sid,entries=job
    folder,idx,stock=dbs(cat)
    src=stock.execute('select * from sources where id=?',(sid,)).fetchone()
    path=ROOTS[cat]/'archive/pc'/src['name']
    archive=verified(path,src['header'],src['idx'],src['total'],tuple(json.loads(src['stamp'])))
    out=[]
    with path.open('rb') as f:
        for ordinal,key,bid,sha in entries:
            d=Objects(folder,idx,dict(sha=sha))
            def fetch(i, d=d, key=key, ordinal=ordinal):
                r=stock.execute('select * from providers where k=? and sid=? and ordinal=?',(key,sid,ordinal)).fetchone()
                return payload(f,archive,r,dict(buffer=i+1,stored=d.buffers[i][3],size=d.buffers[i][4]))
            for ch,o in enumerate(d.objects):
                if o[0]=='CMesh':
                    info=mesh(d,ch,fetch)
                elif o[0]=='animRig':
                    refs=dict(stock.execute("select pos,dst from edges where src=? and sid=? and ordinal=? and label='h'",(key,sid,ordinal)))
                    info=read_rig(d,ch,refs)
                elif o[0]=='CMaterialTemplate':
                    info=shader(d,ch)
                else:
                    continue
                out.append((bid,ch,o[0],pack(info)))
    require(stamp(path)==json.loads(src['stamp']),'Archive changed')
    return out


def run():
    state=json.loads((BASE/'current.json').read_text('utf8'))
    stage=BASE/('geometry-'+state['generation'][:12]+'.stage.sqlite')
    with closing(sqlite3.connect(stage)) as db,closing(open_readonly(BASE/'materials.sqlite')) as m:
        db.executescript("""create table if not exists objects(bid integer,obj integer,kind text,data blob,primary key(bid,obj)) without rowid;
        create table if not exists metadata(key text primary key,value text);""")
        pins=dict(m.execute('select * from metadata'))
        require(pins['generation']==state['generation'] and all(read_info_for(c)==pins[c] for c in ROOTS),'stale material data')
        candidates=set(x[0] for x in m.execute("select bid from resource where kind in ('CMesh','animRig','CMaterialTemplate')"))
        seen=set(x[0] for x in db.execute('select distinct bid from objects'))
        jobs=[]
        for cat,sid,ordinal,k,bid,sha in m.execute("select catalog,sid,ordinal,k,bid,sha from file order by catalog,sid,ordinal"):
            if bid not in candidates or bid in seen:
                continue
            if not jobs or jobs[-1][:2]!=(cat,sid) or len(jobs[-1][2])>=96:
                jobs.append((cat,sid,[]))
            jobs[-1][2].append((ordinal,k,bid,sha))
            seen.add(bid)
        require(seen==candidates,'Unmapped mesh provider')
        start=time.monotonic()
        with ProcessPoolExecutor(max_workers=4) as pool:
            for i,rows in enumerate(pool.map(group,jobs,buffersize=10),1):
                db.executemany('insert into objects values(?,?,?,?)',rows)
                if i%50==0 or i==len(jobs):
                    db.commit()
                    print(i,len(jobs),round(time.monotonic()-start,1),flush=True)
        require(set(x[0] for x in db.execute('select distinct bid from objects'))==candidates,'Incomplete geometry')
        db.executemany('insert or replace into metadata values(?,?)',pins.items())
        db.execute('create index if not exists kind on objects(kind,bid,obj)')
        db.commit()
        require(db.execute('pragma quick_check').fetchone()[0]=='ok','Invalid geometry')
    stage.replace(BASE/'geometry.sqlite')

if __name__=='__main__':
    run()
