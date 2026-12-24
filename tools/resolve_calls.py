"""Narrow previously unwitnessed implicit calls from stock object creation and explicit class fields."""
from collections import Counter,defaultdict
from pathlib import Path
from contextlib import closing
from hashlib import sha256
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.resolve_widgets import nearest,require,ROOTS,DEST,HOME,current,open_readonly,Objects
from tools.p4_receivers import Bundle,Resolution,uint,signature
PLAN=ROOT/'planning/resolve-calls.json'


def sources(cat,b,digest,stock,idx,folder,c):
    for f,ops in b.bodies():
        for op,at,pc in ops:
            if op==48:
                key=uint(b.data,at+1)
                name=b.symbols[key].name
                require(b.classes.get(name)==key,'Unrecognised new operand')
                c['allocations']+=1
                yield name,dict(basis='allocation',method=f.name,owner=b.symbols[f.parent].name if f.parent else None,
                                src=f.id,at=at,pc=pc)
    sql="""SELECT DISTINCT i.k,i.sid,i.ordinal,i.sha FROM inspections i JOIN names n USING(k)
           WHERE n.name LIKE '%.behavior' ORDER BY i.sid,i.ordinal"""
    for k,sid,n,sha in stock.execute(sql):
        obj=Objects(folder,idx,dict(sha=sha))
        require(obj.objects[0][0]=='AIbehaviorResource','Unexpected AI file class')
        c['behaviorFiles']+=1
        for index,x in enumerate(obj.objects):
            if x[0] not in ('AIbehaviorScriptTaskDefinition','AIbehaviorScriptConditionDefinition'):
                continue
            for field,t,at,width,mode,v,target in obj.fields(index):
                if field!='script' or target<0:
                    continue
                require(mode=='handle' and t in ('handle:AIbehaviortaskScript','handle:AIbehaviorconditionScript')
                        and 0<=target<len(obj.objects),'Unexpected behavior handle')
                c['handles']+=1
                yield obj.objects[target][0],dict(basis='AI handle',key=k,sid=sid,ordinal=n,chunk=index,
                                      at=at,field=field,target=target,declared=t)
    with closing(open_readonly(DEST/'p4-states.sqlite')) as st,closing(open_readonly(DEST/'p4-conditions.sqlite')) as cond:
        for s,edition,sha,script in st.execute('SELECT s,edition,sha,script FROM source WHERE cat=? ORDER BY s',(cat,)):
            require(script==digest,'State script has changed')
            for k,data in st.execute('SELECT k,data FROM state WHERE s=? ORDER BY k',(s,)):
                for cls in json.loads(data)['classes']:
                    if cls['basis']=='stored class':
                        c['states']+=1
                        yield cls['name'],dict(basis='state',key=k,edition=edition,scriptId=cls['id'])
            other=cond.execute('SELECT s,scriptSha,sha FROM source WHERE cat=? AND edition=?',(cat,edition)).fetchone()
            require(other[1]==script and other[2]==sha,'Condition source mismatch')
            for k,label,handler,at,fields in cond.execute('SELECT k,name,handler,at,fields FROM node WHERE s=? AND handler IS NOT NULL ORDER BY k',(other[0],)):
                hits=[r for r in json.loads(fields) if isinstance(r,dict) and r.get('field')=='prereqClassName' and r.get('value')==handler]
                if hits:
                    c['prerequisites']+=1
                    yield handler,dict(basis='prerequisite',key=str(k),name=label,edition=edition,at=at,field=hits[0])


def review(cat,pub,previous,widgets,idx,stock):
    raw=(ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
    digest=sha256(raw).hexdigest()
    meta=dict(previous.execute('SELECT key,value FROM metadata'))
    require(meta[cat+'Sha256']==digest and meta[cat]==pub['catalogs'][cat]['snapshot']==widgets['snapshot'],'Bad source snapshot')
    b=Bundle(raw)
    chains=Resolution(b).ancestors
    c=Counter()
    controllers={x['at'] for x in widgets['calls']}
    seen=defaultdict(dict)
    for name,x in sources(cat,b,digest,stock,idx,DEST/pub['generation'],c):
        if name in b.classes:
            seen[name].setdefault((x['basis'],x.get('edition','')),x)
    c['classes']=len(seen)
    subclasses=defaultdict(list)
    for name in sorted(seen):
        for ident in chains[b.classes[name]]:
            subclasses[ident].append(name)
    calls=[]
    examples=[]
    witnesses={}
    basis=Counter()
    byEdition=Counter()
    for row in previous.execute("SELECT * FROM entry WHERE cat=? AND kind='calls' AND matches=0 ORDER BY at",(cat,)):
        if row['at'] in controllers:
            continue
        c['baseline']+=1
        if row['basis']!='implicit self':
            continue
        c['self']+=1
        f=b.symbols[row['src']]
        if f.flags&1:
            continue
        require(signature(b,row['src'])==(row['owner'],row['method']),'Unpinned entry')
        original=json.loads(row['proof'])['ids']
        options=[]
        modes=set()
        editions=set()
        for name in subclasses[f.parent]:
            chain=chains[b.classes[name]]
            if f.id not in nearest(b,chain,f.name):
                continue
            keep=nearest(b,chain,row['name'])
            if not keep or not set(keep)<set(original):
                continue
            opts=list(seen[name].values())
            witnesses[name]=opts
            modes.update(i['basis'] for i in opts)
            for item in opts:
                editions.update([item['edition']] if 'edition' in item else ['base','ep1'])
            options.append(dict(receiver=name,targets=[dict(id=t,owner=signature(b,t)[0],method=signature(b,t)[1]) for t in keep]))
        if options:
            union=sorted({t['id'] for entry in options for t in entry['targets']})
            calls.append(dict(at=row['at'],src=f.id,owner=row['owner'],method=f.name,call=row['name'],prior=original,
                              options=options,targets=union,bases=sorted(modes),editions=sorted(editions)))
            basis.update(sorted(modes))
            byEdition.update(sorted(editions))
            c['narrowerUnion']+=set(union)<set(original)
            c['allPrior']+=set(union)==set(original)
            c['single']+=len(union)==1
            c['multiple']+=len(union)>1
            c['bothEditions']+=len(editions)==2
    c.update(additional=len(calls),remaining=c['baseline']-len(calls),selfRemaining=c['self']-len(calls))
    require(c['baseline']==widgets['counts']['remaining'],'Script remainder changed')
    for x in sorted(calls,key=lambda x:-len(x['options']))[:6]:
        option=x['options'][0]
        name=option['receiver']
        examples.append(dict(title=x['owner']+' · '+x['method'].split(';')[0],id=str(x['at']),
          detail=f"{name} is present in a stored {witnesses[name][0]['basis']}. If this instance receives the enclosing method, {x['call'].split(';')[0]} admits the declaration on {option['targets'][0]['owner']}."))
    print(cat,c,basis,byEdition,flush=True)
    return dict(snapshot=meta[cat],counts=c,bases=basis,byEdition=byEdition,calls=calls,witnesses=witnesses,examples=examples,
          summary=f"{len(calls)} more implicit calls have a narrower implementation under a recorded class. {c['remaining']:,} of the original 2,160 call sites lack a supported class example.",
          findings=[dict(title='Compiled construction',detail=f"{c['allocations']:,} creation instructions examined. {basis['allocation']} previously open calls can be narrowed under a class named in one of them."),
           dict(title='Stored bindings',detail=f"{c['handles']:,} direct AI task and condition handles examined. Only explicitly recorded state and prerequisite classes qualify. Name patterns are excluded."),
           dict(title='Conditional examples',detail=f"Across the observed examples {c['narrowerUnion']} calls have fewer options, including {c['single']} with one implementation. The other {c['allPrior']} retain every original target. Execution remains unknown.")])


def main(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    folder=DEST/pub['generation']
    widgets=json.loads((ROOT/'planning/resolve-widgets.json').read_bytes())
    result=dict(generation=pub['generation'],catalogs={})
    with closing(open_readonly(folder/'index.sqlite')) as idx,closing(open_readonly(DEST/'repair-scripts.sqlite')) as previous:
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat))) as stock:
                result['catalogs'][cat]=review(cat,pub,previous,widgets['catalogs'][cat],idx,stock)
    if check:
        require(result==json.loads(PLAN.read_bytes()),'Call proof changed')
    else:
        PLAN.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    main('--check' in sys.argv)
