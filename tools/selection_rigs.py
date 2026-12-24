"""Trace skin bindings independently in each physical host, including external links and animation rigs."""
from collections import Counter,defaultdict
from contextlib import closing,ExitStack
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sqlite3,sys,json,time,zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p3_contexts import BASE,read_info_for,open_readonly,check_db,require,pack,unpack
from tools.p3_aliases import paths,tokens
from tools.p3_rigs import alias_key,weight_state
from tools.index_packages import inputs,verified,first_block,package_slots,payload,stamp
from tools.impact_components import scalars
from edgedb.storage import HOME,current
from edgedb.structures import Objects
from edgedb.query import lookup_name
from edgedb.hud import stylesheet
CATS=('stock25','stock251')
CACHE=BASE/'selection-rigs-targets.zlib'
OUTPUT=BASE/'selection-rigs.sqlite'

def targets(gen,refresh=False):
    pins={cat:read_info_for(cat) for cat in CATS}
    if CACHE.exists() and not refresh:
        rec=unpack(CACHE.read_bytes())
        if rec['pins']==pins and rec['generation']==gen:
            return rec['rows']
    with closing(open_readonly(BASE/'packages.sqlite')) as p,closing(open_readonly(BASE/'components.sqlite')) as c:
        needed=defaultdict(dict)
        for pid,obj,kind in c.execute("select pid,obj,kind from component where kind in ('entExternalComponent','entInstancedAnimationComponent','entPlaceholderComponent')"):
            needed[pid][obj]=kind
        wanted=defaultdict(list)
        for pid,key,chunk,sha in p.execute('select id,result,chunk,sha from packages'):
            if pid in needed:
                wanted[key].append((pid,chunk,sha))
        snapshots,sources,rows=inputs()
        require(pins==snapshots,'Changed package sources')
        records=[]
        for (cat,sid),(path,src) in sources.items():
            selected=[r for r in rows if r['catalog']==cat and r['sid']==sid and r['result'] in wanted]
            if not selected:
                continue
            archive=verified(path,src['header'],src['idx'],src['total'],tuple(json.loads(src['stamp'])))
            with path.open('rb') as f:
                for r in selected:
                    if r['result'] not in wanted:
                        continue
                    block=first_block(f,archive,r)
                    require(sha256(block).hexdigest()==r['sha'],'Provider changed')
                    slots={s['chunk']:s for s in package_slots(block)}
                    for pid,chunk,sha in wanted.pop(r['result']):
                        raw=payload(f,archive,r,slots[chunk])
                        require(sha256(raw).hexdigest()==sha,'Compiled package changed')
                        data=unpack(p.execute('select payload from packages where id=?',(pid,)).fetchone()[0])
                        info=defaultdict(dict)
                        for i,field,value,at in scalars(raw,data['descriptors']):
                            if i in needed[pid]:
                                info[i][field]=[value,at]
                        for ref in data['references']:
                            if ref['index'] in needed[pid]:
                                info[ref['index']][ref['field']]=[data['imports'][ref['import']]['target'],ref['offset']]
                        for i,kind in needed[pid].items():
                            o=data['objects'][i]
                            require(o['index']==i and o['type']==kind,'Component index drift')
                            records.append([pid,i,kind,o['name'],info[i]])
            require(stamp(path)==json.loads(src['stamp']),'Archive changed')
        require(not wanted and len(records)==sum(map(len,needed.values())),'Missed external component')
        tmp=CACHE.with_suffix('.tmp')
        tmp.write_bytes(pack(dict(generation=gen,pins=pins,rows=records)))
        tmp.replace(CACHE)
        return records

DDL="""
create table metadata(key text primary key,value text);
create table source(cat text,pid integer,files blob,primary key(cat,pid)) without rowid;
create table resource(cat text,k text,path text,primary key(cat,k)) without rowid;
create table animation(cat text,k text,proof blob,primary key(cat,k)) without rowid;
create table scope(id integer primary key,cat text,pid integer,bind text,variants blob,unique(cat,pid,bind));
create table mesh(id integer primary key,bid integer,obj integer,detail blob,unique(bid,obj));
create table route(rid integer primary key,cat text,sid int,ordinal int,k text,chunk int,pid int,obj int,
 component text,mesh text,at int,bindAt int,scope int,geometry int,previous text,prior text,
 status text,reason text,coverage int,hosts int,possibly int,detail blob);
"""

def animation_fields(stock,idx,folder,keys):
    out={}
    for key in sorted(keys):
        found=[]
        for sid,o,sha in stock.execute("select p.sid,p.ordinal,i.sha from providers p left join inspections i using(sid,ordinal) where p.k=?",(key,)):
            require(sha,'Missing animation inspection')
            block=Objects(folder,idx,dict(sha=sha))
            require(block.objects[0][0]=='animAnimSet','Unexpected animation target')
            imports=dict(stock.execute("select pos,dst from edges where src=? and sid=? and ordinal=? and label='h'",(key,sid,o)))
            refs=[dict(rig=imports[i],at=at) for p,t,at,_,kind,v,i in block.fields(0) if p=='rig' and kind=='import']
            found.append(dict(sid=sid,ordinal=o,refs=refs))
        out[key]=found
    return out

def component_graph(pid,bind,variant,nodes,sets):
    packages=list(dict.fromkeys(v for v in [pid,variant['definition'],variant['root']] if v))
    matches=[r for p in packages for r in nodes.get((p,bind),())]
    implicit=[] if matches or bind!='Component' else [r for p in packages for r in nodes.get((p,None),()) if r['kind']=='entExternalComponent']
    available={(p,o):(n,r) for p,n,r,o in variant['available']}
    linked=defaultdict(set)
    collisions=[]
    for a,b,kind in variant['edges']:
        a,b=tuple(a),tuple(b)
        target=available[b][0]
        if sum(len(nodes.get((p,target),())) for p in packages)>1:
            collisions.append([a,b,kind])
            continue
        linked[a].add(b);linked[b].add(a)
    def cluster(loc):
        seen=set()
        todo=[loc]
        while todo:
            loc=todo.pop()
            if loc in seen:
                continue
            seen.add(loc)
            todo.extend(linked.get(loc,()))
        return sorted({available[v][1] for v in seen if v in available})
    branches=[]
    def walk(node,path,mode,seen):
        loc=(node['pid'],node['obj'])
        path=[*path,node]
        def save(method,group=()):
            branches.append(dict(method=method,path=path,rigs=list(group)))
        if loc in seen:
            save('external cycle')
        elif node['rig']:
            save(mode,cluster(loc))
        elif 'animations' in node:
            providers=sets[node['animations'][0]]
            if not providers:
                save('no animation set')
            for p in providers:
                if not p['refs']:
                    save('no animation rig')
                for ref in p['refs']:
                    save('animation set',[ref['rig']])
        elif 'externalComponentName' in node:
            name=node['externalComponentName'][0]
            options=[r for p in packages if p!=loc[0] for r in nodes.get((p,name),())]
            if not options:
                save('external target absent')
            for target in options:
                walk(target,path,'external component',seen|{loc})
        else:
            save(node['kind'])
    for node in matches or implicit:
        walk(node,[],'named rig',set())
    return dict(definition=variant['definition'],root=variant['root'],matches=len(matches),
                implicit=len(implicit),branches=branches,collisions=collisions,
                edges=variant['edges'],available=variant['available'])

def verdict(hosts,verified):
    if not verified:
        return 'unverified weights'
    if all(r['covered'] for r in hosts):
        return 'all hosts'
    if any(r['covered'] for r in hosts):
        return 'some hosts'
    if any(r['possible'] for r in hosts):
        return 'ambiguous only'
    if any(r['supplied'] for r in hosts):
        return 'weighted names missing'
    return 'no rig link'

def assess(host,test):
    values=[test(tuple(b['rigs'])) for b in host['branches']]
    possible=any(x['full'] for x in values)
    return dict(covered=bool(values and not host['implicit'] and all(x['full'] for x in values)),
                possible=possible,supplied=any(b['rigs'] for b in host['branches']),branches=values)

def build(cat,gen,rows,out,h,m,c,g,x,s,idx):
    snap=read_info_for(cat)
    for db in [h,m,c,g,x,s]:
        check_db(db,cat,snap,gen)
    folder=BASE/gen
    counts=Counter(routes=0,hostChecks=0,contextDependent=0,allHosts=0,someHosts=0,noHost=0,
                   unverifiedWeights=0,instancedMatches=0,externalMatches=0,implicitOnly=0)
    status=Counter()
    prior=defaultdict(Counter)
    trouble=Counter()
    diagnostics=Counter()
    examples={}
    t=time.monotonic()
    pathsWanted=set()
    sources=defaultdict(list)
    for pid,sid,o,k,ch,app in h.execute('select pid,sid,ordinal,k,chunk,appearance from package where catalog=?',(cat,)):
        sources[pid].append([sid,o,k,ch,app])
        pathsWanted.add(k)
    out.executemany('insert into source values(?,?,?)',[(cat,p,pack(rows)) for p,rows in sources.items()])
    aux={(p,i):v for p,i,k,n,v in rows if p in sources}
    keys={d['animations'][0] for d in aux.values() if 'animations' in d}
    with closing(open_readonly(current(HOME,cat))) as stock:
        sets=animation_fields(stock,idx,folder,keys)
    out.executemany('insert into animation values(?,?,?)',[(cat,k,pack(v)) for k,v in sets.items()])
    counts.update(animationSets=len(sets),animationProviders=sum(map(len,sets.values())),
                  animationRigFields=sum(len(f['refs']) for v in sets.values() for f in v),
                  externalNameFields=sum('externalComponentName' in d for d in aux.values()),
                  animationFields=sum('animations' in d for d in aux.values()))
    pathsWanted.update(keys)
    rigs={}
    spelling={}
    for k,b in m.execute("select distinct k,bid from file where catalog=? and root='animRig'",(cat,)):
        r=unpack(g.execute("select data from objects where bid=? and obj=0",(b,)).fetchone()[0])
        require(k not in rigs and len(set(r['names']))==len(r['names']),'Ambiguous rig source')
        rigs[k]=frozenset(r['names'])
        spelling[k]=dict(zip(paths(r['names'],r['parents']),r['names']))
        pathsWanted.add(k)
    names={v[0] for v in c.execute("select distinct bind from binding where field='skinning'")}
    names.update(v['externalComponentName'][0] for v in aux.values() if 'externalComponentName' in v)
    names.update(r[0] for r in c.execute('select distinct name from component where rig is not null'))
    names.discard(None)
    nodes=defaultdict(list)
    for p,o,k,n,i,r,at in c.execute("select pid,obj,kind,name,ident,rig,rigAt from component"):
        if p in sources and (n in names or r or (n is None and (p,o) in aux)):
            nodes[p,n].append(dict(pid=p,obj=o,name=n,kind=k,ident=i,rig=r,rigAt=at,**aux.get((p,o),{})))
    bindpos={(p,o):at for p,o,at in c.execute("select pid,owner,at from binding where field='skinning'") if p in sources}
    scopes={}
    @lru_cache(3000)
    def scope(pid,bind):
        v=x.execute('select variants from scope where cat=? and pid=? and bind=?',(cat,pid,bind)).fetchone()
        require(v,'Missing context')
        variants=[component_graph(pid,bind,u,nodes,sets) for u in unpack(v[0])]
        require(variants,'Empty host scope')
        if (pid,bind) not in scopes:
            scopes[pid,bind]=out.execute("insert into scope(cat,pid,bind,variants) values(?,?,?,?)",
                                         (cat,pid,bind,pack(variants))).lastrowid
            counts['uniqueScopes']+=1
            counts['uniqueHostScopes']+=len(variants)
        return scopes[pid,bind],variants
    @lru_cache(6000)
    def mesh(bid,obj):
        r=s.execute('select positive,checked from mesh where bid=? and obj=?',(bid,obj)).fetchone()
        if not r:
            return None,frozenset(),False,'no mesh payload'
        data=unpack(g.execute('select data from objects where bid=? and obj=?',(bid,obj)).fetchone()[0])
        active=frozenset(data['names'][i] for i in unpack(r[0]))
        checks=Counter(weight_state(v) for v in data['parts'])
        evidence=[dict(index=i,**{k:z for k,z in p.items() if k in ('numVertices','offset','badIndices','minSum','maxSum','zeroWeight','lanes')},
                       result=weight_state(p)) for i,p in enumerate(data['parts']) if weight_state(p) not in ('static','checked','empty')]
        reason='checked' if r[1] else ' + '.join(sorted({v['result'] for v in evidence})) or ('no render chunks' if not data['parts'] else 'no verified positive weights')
        rec=dict(active=sorted(active),counts=checks,chunks=evidence,reason=reason,checked=bool(r[1]))
        out.execute('insert or ignore into mesh(bid,obj,detail) values(?,?,?)',(bid,obj,pack(rec)))
        mid=out.execute('select id from mesh where bid=? and obj=?',(bid,obj)).fetchone()[0]
        return mid,active,bool(r[1]),reason
    @lru_cache(15000)
    def union(group):
        return frozenset().union(*(rigs.get(k,()) for k in group))
    @lru_cache(320)
    def loose(group):
        idx=defaultdict(list)
        for k in group:
            for path,n in spelling.get(k,{}).items():
                idx[('path',path)].append([k,n])
                idx[('tokens',tokens(n))].append([k,n])
                idx[('fold',alias_key(n))].append([k,n])
        return idx
    @lru_cache(18000)
    def test(active,group):
        if not group:
            return dict(full=False,gap=len(active),noRig=True)
        gaps=sorted(active-union(group))
        candidates={}
        if gaps:
            for n in gaps:
                for rule,val in ([('path',n)] if '|' in n else [('tokens',tokens(n)),('fold',alias_key(n))]):
                    hits=loose(group).get((rule,val))
                    if hits:
                        candidates[n]=[rule,hits]
                        break
        return dict(full=bool(active and not gaps),gap=len(gaps),missing=gaps,candidates=candidates)
    @lru_cache(2000)
    def classify(pid,bind,mid,active,checked):
        scopeid,variants=scope(pid,bind)
        hosts=[assess(v,lambda group:test(active,group)) for v in variants]
        state=verdict(hosts,checked)
        summary=Counter()
        reasons=Counter()
        for host,v in zip(hosts,variants):
            summary['multipleNamedHosts']+=v['matches']>1
            summary['multipleBranches']+=len(v['branches'])>1
            summary['implicitHosts']+=bool(v['implicit'])
            summary['ambiguousEdges']+=len(v['collisions'])
            summary['sameIdentityHosts']+=v['matches']>1 and len({b['path'][0]['ident'] for b in v['branches']})==1 and v['branches'][0]['path'][0]['ident'] not in ('0',None)
            summary['candidateHosts']+=bool(checked and host['possible'])
            summary['completeHosts']+=bool(checked and host['covered'])
            if checked and host['covered']:
                summary['animation']+=any(b['method']=='animation set' for b in v['branches'])
                summary['external']+=any(b['method']=='external component' for b in v['branches'])
            methods={b['method'] for b in v['branches']}
            reasons.update(methods or {'no component name'})
        reason='unnamed external lead' if summary['implicitHosts']==len(variants) else reasons.most_common(1)[0][0]
        summary['actualHostChecks']=len(variants)
        return scopeid,state,summary,reason,pack(dict(hosts=hosts,methods=reasons))
    print(cat,'sources ready',round(time.monotonic()-t,1),flush=True)
    routes=h.execute('select rowid,sid,ordinal,k,chunk,pid,obj,component,mesh,at,meshBid,meshObj from route where catalog=? order by rowid',(cat,))
    assignments=s.execute('select rid,pid,obj,bid,meshObj,bind,state,prior,contexts from skin where cat=? order by rid',(cat,))
    for a,b in zip(routes,assignments,strict=True):
        rid,sid,o,k,ch,pid,obj,name,key,at,bid,mo=a
        require((rid,pid,obj,bid,mo)==tuple(b[:5]),'Route drift')
        bind,prev,old,n=b[5:]
        counts['routes']+=1
        counts['hostChecks']+=n
        pathsWanted.add(key)
        mid,active,checked,issue=mesh(bid,mo)
        if bind:
            sc,state,summary,reason,detail=classify(pid,bind,mid,active,checked)
            require(summary['actualHostChecks']==n,'Host scope count drift')
            counts.update(summary)
            counts['implicitOnly']+=reason=='unnamed external lead'
            counts['instancedMatches']+=summary['animation']>0
            counts['externalMatches']+=summary['external']>0
            counts['routesWithMultipleNamedHosts']+=summary['multipleNamedHosts']>0
            counts['routesWithImplicitHosts']+=summary['implicitHosts']>0
            if prev=='unverified weights':
                trouble[issue]+=1
                counts['unverifiedWeights']+=1
                reason=issue
            if prev=='context dependent':
                counts['contextDependent']+=1
                counts['allHosts' if state=='all hosts' else 'someHosts' if state=='some hosts' else 'noHost']+=1
            if prev=='no identified rig':
                diagnostics[reason]+=1
        else:
            sc,state,summary,reason,detail=None,'no skinning',Counter(),'no skinning',None
        status[state]+=1
        prior[prev][state]+=1
        examples.setdefault(prev+'/'+state,rid)
        out.execute('insert into route values('+','.join('?'*22)+')',
            (rid,cat,sid,o,k,ch,pid,obj,name,key,at,bindpos.get((pid,obj)),sc,mid,prev,old,state,reason,
            summary['completeHosts'],n,summary['candidateHosts'],detail))
        if counts['routes']%100000==0:
            print(cat,counts['routes'],round(time.monotonic()-t,1),flush=True)
            out.commit()
    with closing(open_readonly(current(HOME,cat))) as stock:
        out.executemany('insert into resource values(?,?,?)',[(cat,k,lookup_name(stock,k)) for k in sorted(filter(None,pathsWanted))])
    expected=json.loads((ROOT/'planning/rig-evidence.json').read_bytes())['catalogs'][cat]
    require({k:sum(v.values()) for k,v in prior.items()}==expected['status'],'Census drift')
    require(counts['hostChecks']==s.execute('select sum(contexts) from skin where cat=?',(cat,)).fetchone()[0],'Context drift')
    out.commit()
    print(cat,dict(counts),status,prior,trouble,diagnostics,flush=True)
    return dict(snapshot=snap,counts=counts,byState=status,previous=prior,weightReasons=trouble,linkReasons=diagnostics,examples=examples)

def collect():
    gen=json.loads((BASE/'current.json').read_bytes())['generation']
    extra=targets(gen)
    from uuid import uuid4
    stage=OUTPUT.with_suffix('.'+uuid4().hex+'.stage.sqlite')
    require(not stage.exists(),'Staging file already present')
    with ExitStack() as stack:
        out=stack.enter_context(closing(sqlite3.connect(stage)))
        out.executescript(DDL)
        dbs=[stack.enter_context(closing(open_readonly(BASE/(f+'.sqlite')))) for f in ('impact','materials','components','geometry','contexts','skinning')]
        idx=stack.enter_context(closing(open_readonly(BASE/gen/'index.sqlite')))
        summary=dict(generation=gen,version=1,catalogs={})
        out.execute('insert into metadata values(?,?)',('generation',gen))
        for cat in CATS:
            rec=summary['catalogs'][cat]=build(cat,gen,extra,out,*dbs,idx)
            out.execute('insert into metadata values(?,?)',(cat,rec['snapshot']))
        out.execute('insert into metadata values(?,?)',('summary',json.dumps(summary)))
        out.execute('create index states on route(cat,previous,status)')
        out.commit()
        require(out.execute('pragma quick_check').fetchone()[0]=='ok','Invalid selection evidence')
    stage.replace(OUTPUT)
    (ROOT/'planning/selection-rigs.json').write_text(json.dumps(summary,indent=2)+'\n','utf8')


def publish():
    import base64
    summary=json.loads((ROOT/'planning/selection-rigs.json').read_bytes())
    generation=summary['generation']
    def encoded(value):
        return base64.b64encode(value).decode()
    folder=ROOT/'artifacts/rig-selection'/generation[:16]
    folder.mkdir(exist_ok=True,parents=True)
    def save(label,data):
        path=folder/(label+'.js')
        part=path.with_suffix('.pending')
        part.write_text('window.acceptRig("'+label+'","'+encoded(zlib.compress(json.dumps(data,separators=(',',':')).encode(),1))+'");','utf8')
        part.replace(path)
    with closing(open_readonly(OUTPUT)) as db:
        require(json.loads(db.execute("select value from metadata where key='summary'").fetchone()[0])==summary,'Reader index mismatch')
        def batches(cat,name,sql):
            rows={}
            last=None
            for key,value in db.execute(sql,(cat,)):
                block=key//1024
                if last is not None and last!=block:
                    save(f'{cat}-{name}-{last}',rows)
                    rows={}
                rows[key]=encoded(value)
                last=block
            if rows:
                save(f'{cat}-{name}-{last}',rows)
        for cat in CATS:
            check_db(db,cat,read_info_for(cat),generation)
            sku={k:path for k,path in db.execute("select k,path from resource where cat=?",(cat,))}
            sources={p:unpack(blob) for p,blob in db.execute("select pid,files from source where cat=?",(cat,))}
            anim={k:unpack(blob) for k,blob in db.execute("select k,proof from animation where cat=?",(cat,))}
            bind=dict(db.execute('select id,bind from scope where cat=?',(cat,)))
            size=0
            batch=[]
            for r in db.execute("""select rid,component,k,mesh,previous,status,reason,coverage,hosts,scope,
                        sid,ordinal,chunk,pid,obj,at,bindAt,geometry,prior,possibly from route where cat=? order by rid""",(cat,)):
                row=list(r)
                row.append(bind.get(row[9]))
                batch.append(row)
                size+=1
                if len(batch)==40000:
                    save(f'{cat}-items-{(size-1)//40000}',batch)
                    batch=[]
            if batch:
                save(f'{cat}-items-{(size-1)//40000}',batch)
            require(size==summary['catalogs'][cat]['counts']['routes'],'Unpublished route')
            save(cat+'-paths',[sku,sources,anim])
            batches(cat,'scope','select id,variants from scope where cat=? order by id')
            batches(cat,'route','select rid,detail from route where cat=? and detail is not null order by rid')
            batches(cat,'mesh','select id,detail from mesh where id in (select distinct geometry from route where cat=?) order by id')
            print('Published',cat,size,flush=True)
    page()

def page():
    summary=json.loads((ROOT/'planning/selection-rigs.json').read_bytes())
    h=(ROOT/'tools/selection-rigs.html').read_text('utf8')
    html=h.replace('/*HUD*/',stylesheet()).replace('/*SUMMARY*/',json.dumps(summary).replace('<','\\u003c'))
    (ROOT/'artifacts/RigSelection.html').write_text(html,'utf8')

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--reader',action='store_true')
    parser.add_argument('--template',action='store_true')
    args=parser.parse_args()
    if args.template:
        page()
    else:
        if not args.reader:
            collect()
        publish()

