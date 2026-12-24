"""Physical visibility fields on every world node with a typed mesh reference."""
import json,re,sqlite3,sys
from concurrent.futures import ProcessPoolExecutor
from collections import Counter,defaultdict
from contextlib import closing
from pathlib import Path
from uuid import uuid4
from functools import lru_cache
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p3_contexts import BASE,open_readonly,check_db,require,read_info_for,pack
from edgedb.structures import Objects

pattern=re.compile(r'visib|hid[de]|shadow|occlu|distance|render|enabled|lod|decal|chunkmask|fade|raytrac|stream|cull|night|daytime',re.I)

@lru_cache(1)
def databases(gen):
    return open_readonly(BASE/'sector-looks.sqlite'),open_readonly(BASE/gen/'index.sqlite')


def read(job):
    generation,scopes=job
    w,idx=databases(generation)
    results=[]
    for cat,sid,o,sha in scopes:
        grouped=defaultdict(list)
        for j,f,at,uses in w.execute('select chunk,field,at,placements from refs indexed by by_owner where catalog=? and sid=? and ordinal=?',(cat,sid,o)):
            grouped[j].append((f,at,uses))
        if not grouped:continue
        d=Objects(BASE/generation,idx,dict(sha=sha))
        for j,refs in grouped.items():
            props=[]
            fields=set()
            for p,t,at,size,kind,v,i in d.fields(j):
                if kind=='import':
                    fields.add((p,at))
                if kind in ('scalar','enum') and pattern.search(p) and v is not None and '[' not in p:
                    props.append((p,t,v,at))
            require(all((p,at) in fields for p,at,_ in refs),'Unbound mesh location')
            results.append((cat,sid,o,j,len(refs),refs[0][2],props))
    return results


def main():
    gen=json.loads((BASE/'current.json').read_bytes())['generation']
    catalogs=('stock25','stock251')
    pins={'generation':gen,**{cat:read_info_for(cat) for cat in catalogs}}
    stage=BASE/(uuid4().hex+'.world-visible.stage.sqlite')
    result=dict(version='world-visible-1',generation=gen,catalogs={})
    with closing(open_readonly(BASE/'nodes.sqlite')) as n,closing(open_readonly(BASE/'sector-looks.sqlite')) as w,closing(sqlite3.connect(stage)) as d,ProcessPoolExecutor(max_workers=3) as pool:
        d.executescript("""create table metadata(key text primary key,value text);
        create table node(cat text,sid int,ordinal int,chunk int,refs int,placements int,props blob,primary key(cat,sid,ordinal,chunk)) without rowid;""")
        d.executemany('insert into metadata values(?,?)',pins.items())
        for cat in catalogs:
            check_db(w,cat,pins[cat],gen)
            require(n.execute('select 1 from info where catalog=? and snapshot=?',(cat,pins[cat])).fetchone(),'Stale nodes')
            sectors=[tuple(r) for r in n.execute('select catalog,sid,ordinal,sha from sectors where catalog=? order by sid,ordinal',(cat,))]
            summary=Counter(sectors=len(sectors))
            props=Counter()
            examples={}
            states=defaultdict(Counter)
            ranges={}
            jobs=((gen,sectors[i:i+70]) for i in range(0,len(sectors),70))
            for i,rows in enumerate(pool.map(read,jobs,buffersize=10)):
                values=[]
                for c,s,o,j,num,uses,flags in rows:
                    summary['owners']+=1
                    summary['placements']+=uses
                    summary['references']+=num
                    summary['ownersWithFields']+=bool(flags)
                    summary['recordedFields']+=len(flags)
                    items={p:v for p,t,v,a in flags}
                    if 'castShadows' in items and 'castRayTracedGlobalShadows' in items:
                        summary['bothGlobal']+=1
                        if items['castShadows']!=items['castRayTracedGlobalShadows']:
                            summary['globalDisagreement']+=1
                            examples.setdefault('differentGlobal',dict(sid=s,ordinal=o,chunk=j,fields=flags))
                    if 'castLocalShadows' in items and 'castRayTracedLocalShadows' in items:
                        summary['bothLocal']+=1
                        summary['localDisagreement']+=items['castLocalShadows']!=items['castRayTracedLocalShadows']
                    for p,t,v,a in flags:
                        props[p]+=1
                        if t in ('Float','Int32','Uint32','Uint16','Uint8','Int16') and re.fullmatch(r'[-+0-9.eE]+',str(v)):
                            value=float(v)
                            low,high=ranges.get(p,(value,value))
                            ranges[p]=(min(low,value),max(high,value))
                        else:
                            states[p][v]+=1
                    values.append((c,s,o,j,num,uses,pack(flags) if flags else None))
                d.executemany('insert into node values(?,?,?,?,?,?,?)',values)
                if i%100==0:
                    d.commit()
                    print(cat,i,summary['owners'],flush=True)
            d.commit()
            baseline=json.loads((ROOT/'planning/sector-looks.json').read_bytes())['catalogs'][cat]['counts']
            require(summary['references']==baseline['references'] and summary['owners']==baseline['owners']
                    and summary['placements']==baseline['ownerPlacements'] and len(sectors)==baseline['sectors'],'Visibility mismatch')
            result['catalogs'][cat]=dict(snapshot=pins[cat],counts=summary,properties=props,ranges=ranges,states={k:dict(v.most_common(20)) for k,v in states.items()},examples=examples)
            print(cat,summary,props.most_common(14),flush=True)
        require(d.execute('pragma quick_check').fetchone()[0]=='ok','World flags integrity')
    stage.replace(BASE/'world-visible.sqlite')
    result['limits']='Stored top-level visibility-related scalar and enum fields of direct mesh owners. State tables show the most common 20 recorded values. Distances and shadow modes do not establish a draw call.'
    (ROOT/'planning/selection-world.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n','utf8')
if __name__=='__main__':main()
