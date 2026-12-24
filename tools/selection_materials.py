"""Index exact, indirect and contested material bindings across each pinned provider graph."""
from collections import defaultdict,Counter
from contextlib import closing
import sys,json,sqlite3
from pathlib import Path
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p3_contexts import BASE,open_readonly,check_db,require,read_info_for,unpack
from edgedb.storage import HOME,current
from edgedb.query import lookup_name

TEX={'CBitmapTexture','CCubeTexture','CTextureArray','Multilayer_Mask'}
LINK={'CMaterialInstance','Multilayer_Setup','Multilayer_LayerTemplate','CMaterialLayerLibrary','CHairProfile','CSkinProfile','CTextureArray'}
DDL="""
create table metadata(key text primary key,value text);
create table archive(cat text,sid integer,path text,primary key(cat,sid)) without rowid;
create table source(cat text,k text,kind text,copies integer,payloads integer,primary key(cat,k)) without rowid;
create table arc(cat text,b integer,obj integer,parent integer,owner integer,ref integer,ambiguous integer);
create table contained(cat text,bid integer,k text,chunk integer);
create table branch(cat text,k text,bid integer,owner integer,ref integer,names text,covered text,remaining text);
create table sensitivity(cat text,k text,sid integer,ordinal integer,bid integer,owner integer,ref integer,matched integer,remaining integer);
"""
def partition(names,params):
    # Color components and vector sub-fields belong to the containing named value.
    claimed=set(k.split('.',1)[0] for k in params)
    covered=[k for k in names if k.split('.',1)[0] in claimed and k!='baseMaterial']
    return covered,[k for k in names if k not in covered]


def analyze(cat,m,h,v,idx,stock,d,snap):
    q=d.execute
    lookup=lambda k:lookup_name(stock,k) or k
    sources=dict(stock.execute('select id,name from sources'))
    d.executemany('insert into archive values(?,?,?)',[(cat,k,v) for k,v in sources.items()])
    classes={sha:kind for sha,kind in idx.execute('select sha,root from records') if kind in TEX|LINK|{'CMaterialTemplate','CMesh'}}
    n=Counter()
    multi=Counter()
    kinds={}
    bundles=defaultdict(list)
    copies=defaultdict(set)
    for bid,k,root,s,o in m.execute('select bid,k,root,sid,ordinal from file where catalog=?',(cat,)):
        multi[bid]+=1
        bundles[bid].append((s,o,k))
        kinds[bid]=root
        if root in LINK|{'CMaterialTemplate','CMesh'}:
            copies[k].add(bid)
    roots={}
    provider=defaultdict(list)
    for key,s,o,sha,digest in stock.execute("""select i.k,i.sid,i.ordinal,i.sha,p.digest
        from inspections i cross join providers p indexed by providers_key
        on i.k=p.k and i.sid=p.sid and i.ordinal=p.ordinal where i.status='decoded'"""):
        if sha not in classes:continue
        roots[key]=classes[sha]
        provider[key].append((s,o,sha,digest))
    ns=defaultdict(Counter)
    payloads={}
    for key,rows in provider.items():
        count=len(set((sha,digest) if digest and digest.strip('0') else (s,o) for s,o,sha,digest in rows))
        payloads[key]=count
        ns[roots[key]]['keys']+=1
        ns[roots[key]]['physical']+=len(rows)
        ns[roots[key]]['different' if count>1 else 'same' if len(rows)>1 else 'single']+=1
    d.executemany('insert into source values(?,?,?,?,?)',[(cat,k,roots[k],len(rows),payloads[k]) for k,rows in provider.items()])
    n['textureKeys']=sum(ns[k]['keys'] for k in TEX)
    n['textureCopies']=sum(ns[k]['physical'] for k in TEX)
    n['divergentTextures']=sum(ns[k]['different'] for k in TEX)
    # The context is the physical enclosing file. Embedded names never become global providers.
    local=defaultdict(set)
    embedded={}
    for bid,obj,k,typ in m.execute("select bid,obj,localKey,kind from resource where localKey is not null"):
        if bid not in bundles:continue
        embedded[bid,obj]=typ
        if typ not in LINK|TEX|{'CMaterialTemplate'}:continue
        slot=int(k.rsplit(':',1)[1])
        for s,o,_ in bundles[bid][:1]:
            ref=h.execute('select target from local where catalog=? and sid=? and ordinal=? and slot=?',(cat,s,o,slot)).fetchone()
            if ref:local[bid,ref[0]].add(obj)
    d.executemany('insert into contained values(?,?,?,?)',((cat,b,k,ch) for (b,k),objs in local.items() for ch in objs))
    n['embeddedNames']=len(local)
    print(cat,'provider census',n,flush=True)
    conflicts={k:unpack(blob) for k,blob in v.execute('select k,data from parents where cat=?',(cat,))}
    totals=defaultdict(Counter)
    origin=defaultdict(Counter)
    examples=defaultdict(dict)
    disagree=Counter()
    for k,item in conflicts.items():
        byArchive=defaultdict(set)
        for p in item['providers']:
            byArchive[p['sid']].add(p['sha'])
        n['withinArchiveConflict']+=any(len(g)>1 for g in byArchive.values())
        n['crossArchiveConflict']+=len(byArchive)>1
        for field in item['differences']:
            disagree[field]+=1
    def branches(k,b,j,ref,field):
        record=conflicts[k]
        names=record['differences']
        params=[p[0] for p in m.execute('select name from atom where bid=? and owner=?',(b,j))]
        covered,remain=partition(names,params) if field=='baseMaterial' else ([],names)
        q('insert into branch values(?,?,?,?,?,?,?,?)',(cat,k,b,j,ref,json.dumps(params),json.dumps(covered),json.dumps(remain)))
        sids={p['sid'] for p in record['providers']}
        for s,o,key in bundles[b]:
            relation='same archive' if s in sids else 'same content family' if any(sources[s].split('/')[0]==sources[p].split('/')[0] for p in sids) else 'other archives'
            origin[k][relation]+=1
            classification='all repeated' if not remain else 'some repeated' if covered else 'none repeated'
            totals[k][classification]+=1
            totals[k]['base' if field=='baseMaterial' else 'other']+=1
            rows=[p for p in record['providers'] if p['sid']==s]
            if len(rows)==1:n['oneColocatedCopy']+=1
            elif not rows:n['noColocatedCopy']+=1
            else:n['severalColocatedCopies']+=1
            q('insert into sensitivity values(?,?,?,?,?,?,?,?,?)',(cat,k,s,o,b,j,ref,len(rows),len(remain)))
            if classification not in examples[k]:
                examples[k][classification]=dict(sid=s,ordinal=o,key=key,source=lookup(key),archive=sources[s],owner=j,ref=ref,field=field,covered=covered,remaining=remain)
    def arcs():
        for ref,b,j,f,t,at,emb in m.execute('select rowid,* from flow'):
            mult=multi.get(b)
            if not mult:continue
            n['fields']+=mult
            if emb is not None:
                kind=embedded.get((b,emb))
                target=[(b,emb)] if kind in LINK else []
                n['scopedFields']+=mult
            else:
                kind=roots.get(t)
                target=[(p,0) for p in copies[t]] if kind in LINK else []
                if (b,t) in local:
                    n['alsoLocal']+=mult
                    target.extend((b,ch) for ch in local[b,t] if embedded.get((b,ch)) in LINK)
                if t in conflicts:
                    branches(t,b,j,ref,f)
                    n['conflictFields']+=mult
                    n['baseConflicts']+=mult*(f=='baseMaterial')
            if kind in TEX:
                n['textureFields']+=mult
                n['embeddedTextureFields']+=mult*(emb is not None)
            if f.startswith('header['):n['headerOnly']+=mult
            if f=='baseMaterial':
                n['baseFields']+=mult
                n['baseEmbedded']+=mult*(emb is not None)
                n['baseNoProvider']+=mult*(kind is None)
                n['baseExternalAgreement']+=mult*(emb is None and kind is not None and payloads.get(t,0)==1)
            if target:
                n['linkedFields']+=mult
                for bid,obj in target:
                    yield cat,bid,obj,b,j,ref,int(len(target)>1 or (emb is None and payloads.get(t,0)>1))
    d.executemany('insert into arc values(?,?,?,?,?,?,?)',arcs())
    d.commit()
    review=[]
    for key,item in conflicts.items():
        providers=[]
        for p in item['providers']:
            values={k:p['values'].get(k) for k in item['differences']}
            offsets={k:p['offsets'].get(k) for k in item['differences']}
            providers.append(dict(sid=p['sid'],ordinal=p['ordinal'],archive=sources[p['sid']],sha=p['sha'],values=values,offsets=offsets))
        review.append(dict(key=key,name=item['name'],differences=item['differences'],providers=providers,counts=totals[key],origins=origin[key],examples=examples[key]))
    n['conflictKeys']=len(review)
    n['fullyRepeated']=sum(v['all repeated'] for v in totals.values())
    n['partlyRepeated']=sum(v['some repeated'] for v in totals.values())
    n['noRepeats']=sum(v['none repeated'] for v in totals.values())
    n['conflictingUsesWithoutBase']=n['conflictFields']-n['baseConflicts']
    prior=json.loads((ROOT/'planning/impact.json').read_bytes())['catalogs'][cat]['counts']
    require(n['fields']==prior['materialFields'] and n['baseFields']==prior['baseMaterialFields'] and n['baseConflicts']==prior['multipleBases'],'Material route census')
    require(n['baseFields']==n['baseEmbedded']+n['baseNoProvider']+n['baseExternalAgreement']+n['baseConflicts'],'Unclassified parent')
    require(n['conflictFields']==n['fullyRepeated']+n['partlyRepeated']+n['noRepeats'],'Conflict loss')
    print(cat,n,flush=True)
    return dict(snapshot=snap,counts=n,byType=ns,fields=disagree,review=review)

def main():
    gen=json.loads((BASE/'current.json').read_bytes())['generation']
    pins={'generation':gen,**{cat:read_info_for(cat) for cat in ('stock25','stock251')}}
    stage=BASE/(uuid4().hex+'.precedence.stage.sqlite')
    result=dict(version='precedence-1',generation=gen,catalogs={})
    with closing(open_readonly(BASE/'materials.sqlite')) as m,closing(open_readonly(BASE/'render.sqlite')) as v,closing(open_readonly(BASE/'impact.sqlite')) as h,closing(open_readonly(BASE/gen/'index.sqlite')) as idx,closing(sqlite3.connect(stage)) as d:
        d.executescript(DDL)
        d.execute('pragma cache_size=-120000')
        d.executemany('insert into metadata values(?,?)',pins.items())
        for cat in ('stock25','stock251'):
            for source in (m,v,h):check_db(source,cat,pins[cat],gen)
            with closing(open_readonly(current(HOME,cat))) as stock:
                result['catalogs'][cat]=analyze(cat,m,h,v,idx,stock,d,pins[cat])
        d.executescript("""create index incoming on arc(cat,b,obj);
        create index byChild on arc(cat,parent,owner);
        create index scoped on contained(cat,bid,k);
        create index sensitive on sensitivity(cat,k);
        create index differences on branch(cat,k,ref);""")
        require(d.execute('pragma quick_check').fetchone()[0]=='ok','Invalid material index')
    stage.replace(BASE/'precedence.sqlite')
    result['limits']='Archive co-location is a comparison only. Child parameter names are a structural override model. Repeated fields and alternate copies do not prove the active provider or draw state.'
    (ROOT/'planning/selection-materials.json').write_text(json.dumps(result,indent=2)+'\n','utf8')
if __name__=='__main__':main()
