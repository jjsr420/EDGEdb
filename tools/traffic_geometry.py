"""Traffic lane profiles and their polygon appendices in pinned stock resources."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import sys,struct,json,math,hashlib,zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,open_readonly,current
from edgedb.structures import Objects
from edgedb.query import Reader
from edgedb.stock import stamp
from tools.index_packages import ROOTS,verified,first_block
BASE=HOME/'structures'
PROFILE='worldTrafficPersistentResource'
POLYGON='worldTrafficPersistentLanePolygonResource'
def check(test,message):
    if not test:
        raise ValueError(message)

def read_block(reader,cat,row):
    src=reader.db.execute('SELECT * FROM sources WHERE id=?',(row['sid'],)).fetchone()
    path=ROOTS[cat]/'archive/pc'/src['name']
    a=verified(path,src['header'],src['idx'],src['total'],tuple(json.loads(src['stamp'])))
    with path.open('rb') as f:
        raw=first_block(f,a,row)
    check(hashlib.sha256(raw).hexdigest()==row['sha'] and stamp(path)==json.loads(src['stamp']),'Changed lane source')
    return raw

def polygons(data,o):
    # RED4 ClassesExt/Appendix/worldTrafficPersistentLanePolygonResource.cs in local WolvenKit.
    start=o[4]+o[5]-o[6]
    end=o[4]+o[5]
    check(0<=start<=end<=len(data),'Polygon bounds')
    cursor=start
    def read(fmt):
        nonlocal cursor
        size=struct.calcsize('<'+fmt)
        check(cursor+size<=end,'Truncated lane')
        result=struct.unpack_from('<'+fmt,data,cursor)
        cursor+=size
        return result
    def count():
        b,=read('B')
        check(b<128,'Negative lane count')
        n=b&63
        more=b&64
        shift=6
        while more:
            check(shift<28,'Oversized length')
            b,=read('B')
            n|=(b&127)<<shift
            shift+=7
            more=b&128
        check(n<=65535,'Invalid lane point count')
        return n
    n,=read('I')
    check(n<=65536,'Invalid lane count')
    seen=set()
    for _ in range(n):
        off=cursor
        i,=read('H')
        check(i<n and i not in seen,'Duplicate or invalid lane index')
        seen.add(i)
        xyz=[read('3f') for _ in range(count())]
        xy=[read('2f') for _ in range(count())]
        check(all(math.isfinite(c) for v in xyz+xy for c in v),'Nonfinite coordinate')
        yield i,dict(line=xyz,pointCount=len(xy),geometryOffset=off)
    check(cursor==end,'Trailing polygon bytes')

def profiles(o,data):
    lanes=[]
    count=0
    for path,kind,at,size,typ,value,index in o.fields(0):
        if path=='data.lanes':
            count=int(value)
        if kind=='worldTrafficLanePersistent':
            check(path==f'data.lanes[{len(lanes)}]','Invalid lane order')
            item=dict(index=len(lanes),offset=at,accum=[],length=0,width=0,nodeRefHash='0')
            lanes.append(item)
        elif path.startswith('data.lanes['):
            key=path.partition('].')[2]
            if key in ('nodeRefHash','flags','maxSpeed','width','length'):
                item[key]=struct.unpack_from('<f',data,at)[0] if kind=='Float' else value
            elif key.startswith('accumulatedLengths['):
                item['accum'].append(struct.unpack_from('<f',data,at)[0])
    check(len(lanes)==count,'Incomplete persistent lane set')
    return lanes

def decode(reader,cat,folder,idx):
    types={sha:t for sha,t in idx.execute('SELECT sha,root FROM records WHERE root IN (?,?)',(PROFILE,POLYGON))}
    selected=[(sid,ordinal,k,sha,types[sha]) for sid,ordinal,k,sha in reader.db.execute('SELECT sid,ordinal,k,sha FROM inspections') if sha in types]
    groups=defaultdict(dict)
    for sid,ordinal,k,sha,kind in selected:
        row=reader.db.execute('SELECT p.*,i.sha FROM providers p JOIN inspections i USING(sid,ordinal) WHERE p.k=? AND p.sid=? AND p.ordinal=?',(k,sid,ordinal)).fetchone()
        block=read_block(reader,cat,row)
        items=groups[sid]
        if kind in items:
            check(items[kind][0]['sha']==sha,'Different profiles within archive')
            items[kind][0]['copies'].append(ordinal)
            continue
        o=Objects(folder,idx,row)
        payload=profiles(o,block) if kind==PROFILE else dict(polygons(block,o.objects[0]))
        items[kind]=(dict(key=k,sid=sid,ordinal=ordinal,copies=[ordinal],sha=sha,name=reader.name(k)),payload)
    answer={}
    for sid,types in groups.items():
        primary,lanes=types[PROFILE]
        companion,geo=types[POLYGON]
        check(len(lanes)==len(geo),'Lane count mismatch')
        for i,v in enumerate(lanes):
            v.update(geo[i])
        answer[str(sid)]=dict(profile=primary,polygon=companion,lanes=lanes)
        print(cat,sid,len(lanes),'loaded',flush=True)
    return answer

def load(cat,reader,generation,refresh=False):
    path=BASE/(cat+'-traffic-geometry.cache')
    if not refresh and path.exists():
        result=json.loads(zlib.decompress(path.read_bytes()))
        if result.get('generation')==generation and result.get('snapshot')==reader.info['snapshot'] and result.get('version')==1:
            return result['groups']
    folder=BASE/generation
    with closing(open_readonly(folder/'index.sqlite')) as idx:
        groups=decode(reader,cat,folder,idx)
    payload=json.dumps(dict(generation=generation,snapshot=reader.info['snapshot'],groups=groups,version=1),allow_nan=False,separators=(',',':')).encode()
    tmp=path.with_suffix('.tmp')
    tmp.write_bytes(zlib.compress(payload,2))
    tmp.replace(path)
    return groups

if __name__=='__main__':
    generation=json.loads((BASE/'current.json').read_text('utf8'))['generation']
    for cat in ('stock251','stock25'):
        with Reader(current(HOME,cat)) as reader:
            result=load(cat,reader,generation,True)
