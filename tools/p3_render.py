"""Test omitted mesh selections, parent conflicts, technique flags and slot-to-render correspondence."""
from contextlib import closing
from collections import defaultdict,Counter
from functools import lru_cache
import sys,json,sqlite3,re
from pathlib import Path
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p3_contexts import BASE,require,check_db,pack,unpack,read_info_for,open_readonly
from edgedb.structures import Objects
from edgedb.storage import current, HOME
from edgedb.impact import mask_state
from edgedb.query import lookup_name

def classify(options):
    if not options:
        return 'no recorded look'
    if len(options)==1:
        return 'sole unnamed' if not options[0][1] else 'sole named'
    if len({row[2] for row in options})==1:
        return 'same slot sequence'
    if sum(not row[1] for row in options)==1:
        return 'one unnamed among alternatives'
    return 'other alternatives'


def delta(rows):
    keys=set().union(*(set(r) for r in rows))
    return sorted(key for key in keys if any(r.get(key)!=rows[0].get(key) for r in rows[1:]))


def pass_info(rows):
    result=defaultdict(dict)
    for p,v,at in rows:
        hit=re.match(r'techniques\[(\d+)\]\.passes\[(\d+)\]\.(.*)',p)
        if hit:
            t,i,k=hit.groups()
            result[int(t),int(i)][k]=v
    return [dict(technique=t,index=i,values=v) for (t,i),v in result.items()]


def material(cat,m,h,geometry,idx,stock,out,folder):
    copies=defaultdict(list)
    mult=Counter()
    external=defaultdict(set)
    for sid,o,k,kind,bid,sha in m.execute('select sid,ordinal,k,root,bid,sha from file where catalog=?',(cat,)):
        mult[bid]+=1
        if kind=='CMaterialInstance':
            copies[k].append((sid,o,bid,sha))
        if kind in ('CMaterialInstance','CMaterialTemplate'):
            external[k].add((bid,0))
    def params(k,sid,o,sha):
        imports={}
        for i,dst,guard in stock.execute("select pos,dst,guard from edges where src=? and sid=? and ordinal=? and label='h'",(k,sid,o)):
            if dst.startswith('embedded:'):
                dst='local '+json.loads(guard)[0]
            imports[i]=dst
        d=Objects(folder,idx,dict(sha=sha))
        result=defaultdict(list)
        offsets=defaultdict(list)
        for p,t,at,n,kind,v,i in d.fields(0):
            if p=='values' or kind=='object':
                continue
            name=re.sub(r'^values\[\d+\]\.','',p)
            result[name].append([t,kind,imports[i] if kind=='import' else v])
            offsets[name].append(at)
        return dict(sid=sid,ordinal=o,sha=sha,values=result,offsets=offsets)
    conflicts={}
    totals=Counter()
    for k,rows in copies.items():
        if len({r[2] for r in rows})<=1:
            continue
        providers=[params(k,s,o,sha) for s,o,bid,sha in rows]
        keys=delta([v['values'] for v in providers])
        conflicts[k]=dict(key=k,name=lookup_name(stock,k),providers=providers,differences=keys,uses=0,shadowed=0)
        totals['differentInstanceIds']+=1
        totals['sameStoredParameters']+=not keys
    print(cat,'parent IDs',len(conflicts),flush=True)
    templates=set()
    stages=Counter()
    for b,j,data in geometry.execute("select bid,obj,data from objects where kind='CMaterialTemplate'"):
        if not mult[b]:
            continue
        templates.add((b,j))
        techniques=unpack(data)
        passes=pass_info(techniques)
        n=mult[b]
        totals['templateObjects']+=n
        totals['techniques']+=len({r['technique'] for r in passes})*n
        totals['passes']+=len(passes)*n
        for item in passes:
            r=item['values']
            stages[r.get('stagePassNameRegular','omitted')]+=n
            totals['withBlendEnabled']+=n*any(v=='true' and k.endswith('blendEnable') for k,v in r.items())
            totals['withDepthWriteEnabled']+=n*(r.get('depthStencilMode.depthWriteEnable')=='true')
            totals['withDiscardStage']+=n*bool(r.get('stagePassNameDiscarded'))
    @lru_cache(24000)
    def follow(b,j,depth=0):
        if (b,j) in templates:
            return {(b,j)}
        if depth>16:
            return {(-2,-2)}
        found=m.execute("select target,embedded from flow where bid=? and owner=? and field='baseMaterial'",(b,j)).fetchall()
        if not found:
            return {(-1,-1)}
        result=set()
        for key,emb in found:
            for bid,obj in ([(b,emb)] if emb is not None else external.get(key,())):
                result.update(follow(bid,obj,depth+1))
        return result or {(-1,-1)}
    for b,j,k,emb in m.execute("select bid,owner,target,embedded from flow where field='baseMaterial'"):
        if not mult[b]:
            continue
        n=mult[b]
        totals['baseEdges']+=n
        if emb is None and k in conflicts:
            record=conflicts[k]
            record['uses']+=n
            totals['divergentEdges']+=n
            values={r[0] for r in m.execute('select name from atom where bid=? and owner=?',(b,j))}
            keys=record['differences']
            candidate=bool(keys) and all(field.split('.')[0] in values for field in keys)
            if candidate:
                record['shadowed']+=n
                totals['allDifferentNamesReplaced']+=n
            elif not keys:
                totals['storedParentAgreement']+=n
            else:
                totals['differencesRemain']+=n
            out.execute('insert into difference values(?,?,?,?,?)',(cat,k,b,j,int(candidate)))
        ends=set()
        for pair in ([(b,emb)] if emb is not None else external.get(k,())):
            ends.update(follow(*pair))
        if not ends or any(t[0]<0 for t in ends):
            totals['incompleteChains']+=n
        elif len(ends)==1:
            totals['oneTemplateLayout']+=n
        else:
            totals['severalTemplateLayouts']+=n
    print(cat,'base materials',totals,flush=True)
    for k,rec in conflicts.items():
        out.execute('insert into parents values(?,?,?)',(cat,k,pack(rec)))
    return totals,stages,conflicts,mult


def analyze(cat,h,m,geometry,sectors,idx,out,folder):
    gen=folder.name
    snap=read_info_for(cat)
    for db in (h,m,geometry,sectors):
        check_db(db,cat,snap,gen)
    with closing(open_readonly(current(HOME,cat))) as stock:
        n,stages,conflicts,multi=material(cat,m,h,geometry,idx,stock,out,folder)
    if not out.execute('select 1 from layout limit 1').fetchone():
        for b,ch,data in geometry.execute("select bid,obj,data from objects where kind='CMesh'"):
            d=unpack(data)
            parts=d['parts']
            options=[]
            for obj,name in m.execute('select obj,name from look where bid=? and mesh=? order by handleAt',(b,ch)):
                seq=tuple(r[0] for r in m.execute('select name from part where bid=? and look=? order by seq',(b,obj)))
                options.append((obj,name,seq))
            info=[(u.get('renderMask'),u.get('lodMask')) for u in parts]
            out.execute('insert into layout values(?,?,?,?,?,?,?)',(b,ch,classify(options),len(options),len(parts),
                    sum(len(v[2])==len(parts) for v in options),pack(info)))
        out.commit()
    roles=Counter()
    missing=Counter()
    bits=defaultdict(Counter)
    views=Counter()
    layouts={}
    for bid,obj,state,count,chunks,aligned,blob in out.execute('select * from layout'):
        mult=multi[bid]
        if mult:
            layouts[bid,obj]=state
            n['meshes']+=mult
            n['appearances']+=mult*count
            n['alignedLooks']+=mult*aligned
            n['chunks']+=mult*chunks
            views[state]+=mult
            for mask,lod in unpack(blob):
                roles[mask or 'omitted']+=mult
    @lru_cache(22000)
    def rendered(bid,obj,look):
        parts=unpack(out.execute('select info from layout where bid=? and obj=?',(bid,obj)).fetchone()[0])
        seq=[r[0] for r in m.execute('select seq from part where bid=? and look=? order by seq',(bid,look))]
        return parts if seq==list(range(len(parts))) else None
    for b,mo,look,mask,selection,lname in h.execute('select meshBid,meshObj,look,mask,selection,lookName from route where catalog=?',(cat,)):
        if not lname:
            missing[layouts.get((b,mo),'unresolved provider')]+=1
        if selection=='exact':
            detail=rendered(b,mo,look)
            if detail is None:
                n['unalignedRoutes']+=1
                continue
            n['alignedRoutes']+=1
            for index,(render,lod) in enumerate(detail):
                bits[mask_state(mask,index)][render or 'omitted']+=1
    print(cat,'geometry',views,missing,flush=True)
    bykey=defaultdict(set)
    sectorsource={}
    for s,o,k,b,cls in m.execute("select sid,ordinal,k,bid,root from file where catalog=? and root in ('CMesh','worldStreamingSector')",(cat,)):
        if cls=='CMesh':
            bykey[k].add(b)
        else:
            sectorsource[s,o]=b
    undecided=Counter()
    for mesh,count in sectors.execute("select mesh,count(*) from refs where catalog=? and lookState='omitted' and embedded is null group by mesh",(cat,)):
        labels={layouts.get((b,0),'no mesh') for b in bykey.get(mesh,())}
        state='no mesh' if not labels else next(iter(labels)) if len(labels)==1 else 'different candidate classes'
        undecided[state]+=count
        out.execute('insert into omitted values(?,?,?,?)',(cat,mesh,state,count))
    for sid,o,emb in sectors.execute("select sid,ordinal,embedded from refs where catalog=? and lookState='omitted' and embedded is not null",(cat,)):
        undecided[layouts.get((sectorsource.get((sid,o)),emb),'no mesh')]+=1
    baseline=json.loads((ROOT/'planning/impact.json').read_text('utf8'))['catalogs'][cat]['counts']
    sector=json.loads((ROOT/'planning/sector-looks.json').read_text('utf8'))['catalogs'][cat]
    require(n['appearances']==baseline['meshLooks'] and n['baseEdges']==baseline['baseMaterialFields'] and n['divergentEdges']==baseline['multipleBases'],'Material census mismatch')
    require(sum(missing.values())+baseline['namedLooks']==baseline['componentMeshes'],'Missing mesh choices')
    require(sum(undecided.values())==sector['states']['omitted'],'Sector count')
    require(n['alignedRoutes']+n['unalignedRoutes']==baseline['matchedLooks'],'Named route loss')
    n['omittedComponentLooks']=sum(missing.values())
    n['omittedSectorLooks']=sum(undecided.values())
    out.commit()
    print(cat,n,undecided,flush=True)
    return dict(snapshot=snap,counts=dict(n),omittedComponents=missing,omittedSectors=undecided,layouts=views,renderMasks=roles,
                masksByComponentBit=bits,stages=stages,parents=[{k:v for k,v in r.items() if k!='providers'} for r in conflicts.values()])


def main():
    state=json.loads((BASE/'current.json').read_text('utf8'))
    folder=BASE/state['generation']
    stage=BASE/(uuid4().hex+'.render.stage.sqlite')
    with closing(sqlite3.connect(stage)) as out,closing(open_readonly(BASE/'impact.sqlite')) as h,closing(open_readonly(BASE/'materials.sqlite')) as m,closing(open_readonly(BASE/'geometry.sqlite')) as g,closing(open_readonly(BASE/'sector-looks.sqlite')) as s,closing(open_readonly(folder/'index.sqlite')) as idx:
        out.executescript("""create table metadata(key text primary key,value text);
        create table layout(bid integer,obj integer,state text,looks integer,chunks integer,aligned integer,info blob,primary key(bid,obj)) without rowid;
        create table parents(cat text,k text,data blob,primary key(cat,k)) without rowid;
        create table difference(cat text,k text,bid integer,owner integer,replaced integer);
        create table omitted(cat text,k text,state text,uses integer,primary key(cat,k)) without rowid;""")
        pins=dict(h.execute('select * from metadata'))
        out.executemany('insert into metadata values(?,?)',pins.items())
        summary=dict(generation=state['generation'],version='render-1',catalogs={})
        for cat in ('stock25','stock251'):
            summary['catalogs'][cat]=analyze(cat,h,m,g,s,idx,out,folder)
        out.executescript('create index branches on difference(cat,k);')
        require(out.execute('pragma quick_check').fetchone()[0]=='ok','Invalid material output')
    stage.replace(BASE/'render.sqlite')
    summary['limits']='A layout is a distinct stored template payload. A shared parameter name suggests shadowing. Ordinal mask comparisons require aligned slot and render counts. No gameplay default or live shader state is selected.'
    (ROOT/'planning/render-evidence.json').write_text(json.dumps(summary,indent=2)+'\n','utf8')
if __name__=='__main__':
    main()
