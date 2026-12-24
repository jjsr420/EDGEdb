"""Join shadow policy on each world owner to the referenced geometry's shadow request."""
from collections import Counter,defaultdict
from contextlib import closing,ExitStack
from functools import lru_cache
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p3_contexts import BASE,open_readonly,read_info_for,check_db,require,unpack

MODES=['castShadows','castLocalShadows','castRayTracedGlobalShadows','castRayTracedLocalShadows']


def classify(flags,casts,visible):
    if visible=='false':return 'hidden owner'
    if casts=='Never':return 'owner forbids'
    if flags is False:return 'no shadow chunks'
    if flags is None:return 'unknown geometry'
    if casts=='Always':return 'both request'
    return 'owner unspecified'


def analyze(cat,gen,w,m,v,u):
    snap=read_info_for(cat)
    for db in (w,m,v,u):check_db(db,cat,snap,gen)
    external=defaultdict(set)
    files={}
    for k,s,o,b,r in m.execute("select k,sid,ordinal,bid,root from file where catalog=? and root in ('CMesh','worldStreamingSector')",(cat,)):
        if r=='CMesh':external[k].add(b)
        else:files[s,o]=b
    masks={}
    role={i:bool(s) for i,s in u.execute('select id,shadow from flag')}
    for b,j,f in u.execute('select bid,mesh,flag from render'):
        masks[b,j]=masks.get((b,j),False) or role[f]
    @lru_cache(120000)
    def resolve(mesh):
        options={masks.get((b,0)) for b in external.get(mesh,())}
        return next(iter(options)) if len(options)==1 else None
    counts=Counter()
    states=[Counter() for _ in MODES]
    examples=[{} for _ in MODES]
    pairs=Counter()
    w.execute('attach database ? as v',((BASE/'world-visible.sqlite').as_uri()+'?mode=ro&immutable=1',))
    previous=None
    try:
        for s,o,ch,mesh,emb,at,k,uses,props in w.execute("""select r.sid,r.ordinal,r.chunk,r.mesh,r.embedded,r.at,r.k,r.placements,n.props
                from refs r indexed by by_owner cross join v.node n
                on n.cat=r.catalog and n.sid=r.sid and n.ordinal=r.ordinal and n.chunk=r.chunk
                where r.catalog=? order by r.sid,r.ordinal,r.chunk""",(cat,)):
            counts['references']+=1
            counts['placementFieldUses']+=uses
            if (s,o,ch)!=previous:
                previous=(s,o,ch)
                fields={n:v for n,t,v,a in unpack(props)} if props else {}
            flags=resolve(mesh) if emb is None else masks.get((files.get((s,o)),emb))
            counts['shadowChunks' if flags else 'noShadow' if flags is False else 'unknownGeometry']+=1
            for i,mode in enumerate(MODES):
                status=classify(flags,fields.get(mode),fields.get('isVisibleInGame'))
                states[i][status]+=1
                if status not in examples[i]:
                    examples[i][status]=dict(key=k,sid=s,ordinal=o,chunk=ch,mesh=mesh,offset=at,placements=uses,owner=fields,shadowChunks=flags)
            pairs[fields.get('castLocalShadows','omitted')+' / '+fields.get('castRayTracedLocalShadows','omitted')]+=1
    finally:
        w.execute('detach database v')
    prior=json.loads((ROOT/'planning/sector-looks.json').read_bytes())['catalogs'][cat]['counts']
    require(all(counts[k]==prior[k] for k in ('references','placementFieldUses')) and all(sum(r.values())==counts['references'] for r in states),'Shadow coverage')
    print(cat,counts,states,flush=True)
    return dict(snapshot=snap,counts=counts,modes=dict(zip(MODES,states)),examples=dict(zip(MODES,examples)),localCombinations=pairs)


def main():
    gen=json.loads((BASE/'current.json').read_bytes())['generation']
    with ExitStack() as stack:
        dbs=[stack.enter_context(closing(open_readonly(BASE/(k+'.sqlite')))) for k in ('sector-looks','materials','world-visible','visibility')]
        out=dict(version='shadow-1',generation=gen,catalogs={cat:analyze(cat,gen,*dbs) for cat in ('stock25','stock251')},
                 limits='One count per stored sector mesh field. A shadow chunk is any flagged chunk in the referenced mesh. Omitted owner flags have no assumed default. No live renderer, LOD or streaming selection.')
    (ROOT/'planning/selection-shadow.json').write_text(json.dumps(out,indent=2)+'\n','utf8')
if __name__=='__main__':main()
