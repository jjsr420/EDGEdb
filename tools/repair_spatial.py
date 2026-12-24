"""Reconcile spatial traffic appendices to independent profile, polygon and GPS fields."""
from collections import Counter,defaultdict
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
from math import floor
from pathlib import Path
import argparse,json,sys,zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.repair_structures import (ROOTS,DEST,HOME,current,open_readonly,Objects,require,Read,STAGE,CACHED)

REPORT=ROOT/'planning/repair-spatial.json'
SPATIAL='worldTrafficPersistentSpatialResource'
PROFILE='worldTrafficPersistentResource'
SPOTS='worldTrafficLanesSpotsResource'


def decode(raw,base=0):
    r=Read(raw,base)
    n=r.get('I')
    require(n<=65536 and 15*n<=len(raw)-4,'Invalid lane count')
    laneAt=r.pos_at()
    entries={}
    signatures=set()
    for _ in range(n):
        at=r.pos_at()
        node,*suffix,index=r.get('Q5BH')
        require(index<n and index not in entries,'Lane index outside permutation')
        signatures.add((node,*suffix))
        entries[index]=dict(at=at,node=str(node),suffix=suffix,index=index)
    require(len(signatures)==n,'Duplicate lane signature')
    listsAt=r.pos_at()
    arrays=[]
    for _ in range(r.vlq()):
        at=r.pos_at()
        m=r.vlq()
        start=r.pos_at()
        lanes=[r.get('H') for _ in range(m)]
        require(len(set(lanes))==m and all(i<n for i in lanes),'Bad lane membership')
        require(r.get('i')==-1,'Unexpected list marker')
        arrays.append(dict(at=at,start=start,lanes=lanes))
    gridAt=r.pos_at()
    grid={}
    seen=set()
    require(r.get('I')==len(arrays),'Grid count mismatch')
    for _ in arrays:
        at=r.pos_at()
        y,x,index=r.get('hhI')
        require(index<len(arrays) and index not in seen and (x,y) not in grid,'Grid permutation mismatch')
        seen.add(index)
        grid[x,y]=dict(x=x,y=y,at=at,index=index,members=arrays[index])
    require(r.get('i')==-1,'Unexpected end marker')
    bitsAt=r.pos_at()
    bits=r.vlq()
    bitField=int.from_bytes(r.take(8*((bits+63)//64)),'little')
    sizeAt=r.pos_at()
    dims=[]
    expected=offset=0
    for _ in range(r.vlq()):
        at=r.pos_at()
        width,start=r.get('II')
        require(width and start==offset and start+width**2<=bits,'Invalid matrix')
        expected|=sum(1<<(start+i*(width+1)) for i in range(width))
        dims.append(dict(at=at,width=width,bit=start))
        offset+=width**2
    require(offset==bits and expected==bitField,'Unexpected bit matrix')
    r.finish()
    sections=dict(lanesAt=laneAt,listsAt=listsAt,gridAt=gridAt,bitsAt=bitsAt,dimensionsAt=sizeAt,end=r.pos_at())
    return entries,grid,sections,dims,bits


def profiles(folder,idx):
    @lru_cache(maxsize=8)
    def get(sha):
        profile=Objects(folder,idx,dict(sha=sha))
        result=[]
        for field,typ,at,_,_,v,_ in profile.fields(0):
            if typ=='worldTrafficLanePersistent':
                require(field==f'data.lanes[{len(result)}]','Persistent lane order')
                result.append(dict(at=at))
            if field.startswith('data.lanes['):
                name=field.partition('].')[2]
                if name in ('neighborGroupIndex','playerGPSInfo.subGraphId','playerGPSInfo.stronglyConnectedComponentId'):
                    result[-1][name.split('.')[-1]]=int(v)
        return result
    return get


def analyze(raw,base,obj,geometry,profile,request):
    lane,grid,sections,dims,bits=decode(raw,base)
    groups={}
    for key,typ,at,_,_,v,_ in obj.fields(0):
        if typ=='Uint16' and key.startswith('neighborGroups['):
            g=int(key.split(']')[0][15:])
            i=int(v)
            require(i not in groups,'Duplicate neighbor')
            groups[i]=(g,at)
    lines=geometry['lanes']
    require(len(groups)==len(lane)==len(lines)==len(profile),'Mismatched lane counts')
    memberships=defaultdict(set)
    for key,cell in grid.items():
        for i in cell['members']['lanes']:
            memberships[i].add(key)
    gps=defaultdict(set)
    byGroup={}
    vertices=direct=0
    for i,v in enumerate(lines):
        group,at=groups[i]
        p=profile[i]
        require(p['neighborGroupIndex']==group and p['at']==v['offset'],'Neighbor profile mismatch')
        node=lane[i]['node']
        require(node==v['nodeRefHash']==byGroup.setdefault(group,node),'Node mismatch')
        if 'subGraphId' in p or 'stronglyConnectedComponentId' in p:
            gps[p['subGraphId']].add(p['stronglyConnectedComponentId'])
        require(i in memberships,'No cell for lane')
        direct+=len({(floor(x/50),floor(y/50)) for x,y,_ in v['line']})
        for x,y,_ in v['line']:
            require((floor(x/50),floor(y/50)) in memberships[i],'Lane point outside cells')
            vertices+=1
    require(len(byGroup)==len(set(byGroup.values())),'Repeated neighbor node')
    require(len(gps)==len(dims),'GPS dimensions mismatch')
    for j,d in enumerate(dims):
        require(gps[j]==set(range(d['width'])),'GPS component mismatch')
    c=dict(lanes=len(lane),vertexLinks=direct,neighborGroups=len(byGroup),cells=len(grid),vertices=vertices,
           memberships=sum(len(m) for m in memberships.values()),subgraphs=len(dims),bits=bits,
           components=sum(d['width'] for d in dims),spatialBytes=len(raw),spatialFiles=1)
    def detail(i):
        if i not in lane:
            raise ValueError('Unknown lane')
        return dict(**lane[i],neighborAt=groups[i][1],profile=profile[i],polygonAt=lines[i]['geometryOffset'],
                    cells=[dict(x=x,y=y,gridAt=grid[x,y]['at'],membershipAt=grid[x,y]['members']['start']+
                        2*grid[x,y]['members']['lanes'].index(i)) for x,y in sorted(memberships[i])])
    selected=None
    if request and request.lane is not None:
        selected=detail(request.lane)
    if request and request.cell is not None:
        key=tuple(request.cell)
        if key not in grid:
            raise ValueError('Unknown cell')
        selected=grid[key]
    return dict(counts=c,sections=sections,dimensions=dims,profile=geometry['profile'],polygon=geometry['polygon'],
                example=detail(0) if lane else None,selection=selected)


def build(query=None):
    with closing(open_readonly(STAGE)) as ranges,closing(open_readonly(CACHED)) as src:
        pins=dict(src.execute('select * from metadata'))
        folder=DEST/pins['generation']
        require(folder.name==dict(ranges.execute('select * from metadata'))['generation'],'Stale traffic spans')
        report=dict(version='repair-spatial-1',generation=folder.name,catalogs={})
        with closing(open_readonly(folder/'index.sqlite')) as idx:
            lookup=profiles(folder,idx)
            for cat in ROOTS:
                if query and query.catalog!=cat:
                    continue
                geo=json.loads(zlib.decompress((DEST/(cat+'-traffic-geometry.cache')).read_bytes()))
                require(geo['generation']==folder.name and geo['snapshot']==pins[cat] and
                        current(HOME,cat).stem==cat+'-'+pins[cat],'Stale geometry')
                c=Counter()
                files=[]
                small=[]
                for t in src.execute("""select * from source where cat=? and root in (?,?,?)
                                       order by sid,ordinal""",(cat,SPATIAL,SPOTS,PROFILE)):
                    sid=t['sid']
                    span,=ranges.execute('select * from span where sha=?',(t['sha'],))
                    raw=zlib.decompress(src.execute('select body from payload where sha=?',(t['sha'],)).fetchone()[0])
                    require(len(raw)==span['size'] and span['owner']==t['root'] and
                            sha256(raw).hexdigest()==span['digest'],'Changed traffic span')
                    origin=dict(sid=sid,ordinal=t['ordinal'],key=t['k'],sha=t['sha'],at=span['at'],
                                bytes=len(raw),digest=span['digest'],kind=t['root'])
                    if t['root']!=SPATIAL:
                        expected=b'\x07\x00'+b'\0'*9+b'\xff'*4+b'\0'*2 if t['root']==PROFILE else b'\0'*4
                        require(raw==expected,'Unknown small traffic appendix')
                        small.append(dict(**origin,hex=raw.hex()))
                        c['smallBytes']+=len(raw)
                        c['smallFiles']+=1
                        continue
                    if query and sid!=query.sid:
                        continue
                    g=geo['groups'][str(sid)]
                    verify=g['profile']
                    require(verify['sid']==g['polygon']['sid']==sid,'Geometry source mismatch')
                    obj=Objects(folder,idx,t)
                    result=analyze(raw,span['at'],obj,g,lookup(verify['sha']),query)
                    if query:
                        return dict(catalog=cat,snapshot=pins[cat],origin=origin,profile=verify,polygon=g['polygon'],
                                    selected=result['selection'])
                    c.update(result['counts'])
                    files.append(dict(**origin,**result))
                if query:
                    raise ValueError('Unknown spatial provider')
                require(len(files)==len(geo['groups']),'Missing traffic archive')
                findings=[
                    dict(title='Grid and lane geometry',detail=f"All {c['vertices']:,} centerline vertices land in cells that list their lane. "
                         f"{c['cells']:,} cells use 50-metre squares. Signed Y precedes X in the file."),
                    dict(title='Neighbor groups',detail=f"Every lane index matches a stored node hash and neighbor group. "
                         f"{c['neighborGroups']:,} groups map to distinct nodes within their own archive. Five signature bytes remain unnamed."),
                    dict(title='GPS structure',detail=f"All {c['subgraphs']} subgraph dimensions agree with {c['components']} distinct component positions. "
                         "Only the diagonal bits are set. The matrix purpose remains open."),
                    dict(title='Short appendices',detail="Five 17-byte tails each contain 07 00 followed by the entire 15-byte empty spatial form. "
                         "Both lane-spots tails contain four zero bytes. These bytes have no confirmed semantics.")]
                summary=(f"All {c['spatialBytes']:,} spatial bytes parsed. {c['lanes']:,} lane rows and "
                         f"{c['memberships']:,} cell links reference valid local lanes. {c['vertexLinks']:,} links contain a centerline vertex.")
                examples=[dict(title=f"Archive {f['sid']} · lane 0",id=f['key'],
                          detail=f"Node {f['example']['node']} appears in {len(f['example']['cells'])} grid cells. "
                          f"Lane signature starts at byte {f['example']['at']}.") for f in files if f['example']]
                report['catalogs'][cat]=dict(snapshot=pins[cat],counts=dict(c),findings=findings,summary=summary,
                                             examples=examples,files=files,small=small)
        return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--catalog',choices=ROOTS,default='stock251')
    parser.add_argument('--sid',type=int,default=5)
    choice=parser.add_mutually_exclusive_group()
    choice.add_argument('--lane',type=int)
    choice.add_argument('--cell',type=int,nargs=2,metavar=('X','Y'))
    args=parser.parse_args()
    if args.lane is not None or args.cell is not None:
        print(json.dumps(build(args),indent=2))
    else:
        result=build()
        if args.check:
            require(json.loads(REPORT.read_bytes())==result,'Spatial report drift')
        else:
            stage=REPORT.with_suffix('.stage.json')
            stage.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
            stage.replace(REPORT)
        for cat,data in result['catalogs'].items():
            print(cat,data['counts'])
