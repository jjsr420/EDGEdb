"""Track exact field symbols, local writes and argument slots behind unresolved virtual calls."""
from collections import Counter,defaultdict
from contextlib import closing
from pathlib import Path
from hashlib import sha256
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_receivers import ROOTS,DEST,Bundle,Resolution,uint,Body,Unknown,classes,DISPATCH,open_readonly
from tools.p4_dispatch import restrict
from tools.resolve_widgets import require
PLAN=ROOT/'planning/resolve-writes.json'


def variable(body,loc,term):
    index=loc[term.at]
    if body.ops[index][0]==41:
        # Resolve the actual member of a scoped expression, never the scope's identifier.
        _,index=body.read(index+1)
    op,at,_=body.ops[index]
    if op in (24,25,26,40):
        key=uint(body.d,at+1)
        require(body.syms[key].name==term.label,'Member name differs')
        return key,at
    return None,None


def narrower(b,res,prior,declared,term):
    types=classes(term,b)
    if not types or not declared or not all(set(declared).intersection(res.ancestors[actual]) for actual in types):
        return []
    # Keep subclasses even for allocations so these input leads stay conservative.
    rule=restrict(prior,types,res)
    return sorted(rule) if rule and set(rule)<set(prior) else []


def collect(cat,rs,dispatch,pins):
    prior=json.loads((ROOT/'planning/resolve-calls.json').read_bytes())['catalogs'][cat]
    widgets=json.loads((ROOT/'planning/resolve-widgets.json').read_bytes())['catalogs'][cat]
    seen={x['at'] for data in (prior,widgets) for x in data['calls']}
    raw=(ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
    meta=dict(rs.execute('select key,value from metadata'))
    require(meta[cat+'Sha256']==sha256(raw).hexdigest() and meta[cat]==prior['snapshot']==widgets['snapshot']==pins['catalogs'][cat]['snapshot'],'Mixed evidence')
    b=Bundle(raw)
    res=Resolution(b)
    virtual=defaultdict(list)
    for at,dst in dispatch.execute("select at,dst from target where cat=? and kind='virtual' order by at,dst",(cat,)):
        virtual[at].append(dst)
    variables=defaultdict(list)
    outstanding={}
    perSource=defaultdict(list)
    for row in rs.execute("""select * from entry where kind='calls' and matches=0 and cat=? order by at""",(cat,)):
        if row['at'] in seen:
            continue
        outstanding[row['at']]=dict(at=row['at'],src=row['src'],owner=row['owner'],method=row['method'],call=row['name'],
                 basis=row['basis'],reason=row['reason'].removeprefix('No narrower supported template example. '),
                 prior=json.loads(row['proof'])['ids'],options=[])
        if row['basis'] in ('parameter','local','scoped field','field'):
            perSource[row['src']].append(row)
    require(len(outstanding)==prior['counts']['remaining'],'Overlapping or missing entries')
    targetFunctions=set()
    for f,ops in b.bodies():
        if f.id not in perSource:
            continue
        body=Body(b,f,ops,virtual)
        loc={a:i for i,(_,a,_) in enumerate(ops)}
        for row in perSource[f.id]:
            term=body.receiver(loc[row['at']])
            key,at=variable(body,loc,term)
            require(key is not None and term.source==row['basis'],'Receiver mismatch')
            obj=outstanding[row['at']]
            obj.update(receiver=term.label,symbol=key,use=at)
            variables[key].append((obj,classes(term,b)))
            if row['basis']=='parameter':
                targetFunctions.add(f.id)
    c=Counter(remaining=len(outstanding),symbols=len(variables),inspected=sum(map(len,variables.values())))
    def offer(key,term,f,at,mode,detail):
        if key not in variables:
            return
        for obj,declared in variables[key]:
            if obj['basis']=='local' and (f.id!=obj['src'] or at>=obj['use']):
                continue
            if mode=='argument' and (detail['callee']!=obj['src'] or b.symbols[key].flags&2):
                continue
            choices=narrower(b,res,obj['prior'],declared,term)
            if not choices:
                continue
            obj['options'].append(dict(src=f.id,owner=b.symbols[f.parent].name if f.parent else None,method=f.name,
                       at=at,mode=mode,value=term.proof(),evidence=detail,targets=choices))
    for f,ops in b.bodies():
        body=Body(b,f,ops,virtual)
        loc=None
        for i,(op,at,pc) in enumerate(ops):
            if op==22:
                try:
                    lhs,after=body.read(i+1)
                    if lhs.source not in ('field','scoped field','local','parameter'):
                        continue
                    if loc is None:
                        loc={a:j for j,(_,a,_) in enumerate(ops)}
                    key,left=variable(body,loc,lhs)
                    if key not in variables:
                        continue
                    # An assignment expression can itself supply the outer value.
                    # Only follow a nested local assignment with the same receiver type.
                    nested=None
                    if after<len(ops) and ops[after][0]==22:
                        inner,start=body.read(after+1)
                        if inner.source!='local' or inner.types!=lhs.types:
                            raise Unknown()
                        nested=ops[after][1]
                        rhs,end=body.read(start)
                        c['nestedAssignments']+=1
                    else:
                        rhs,end=body.read(after)
                    offer(key,rhs,f,at,'assignment',dict(symbol=key,write=left,last=ops[end-1][1],nested=nested))
                except Unknown:
                    c['unsupportedWrites']+=1
            if op not in (36,37):
                continue
            ids=[uint(raw,at+5)] if op==36 else virtual.get(at,())
            methods=[fn for fn in ids if fn in targetFunctions]
            if not methods:
                continue
            try:
                args=body.arguments(i)
            except Unknown:
                # A direct two-parameter call can have a fully decoded first
                # argument followed by an unrelated array operation for a Bool.
                last=body.pos.get(body.end(i)-1)
                if op!=36 or last is None or ops[last][0]!=38:
                    c['unsupportedArgumentLists']+=1
                    continue
                params=b.symbols[ids[0]].parameters
                first,after=body.read(i+1)
                if (len(params)!=2 or b.symbols[b.symbols[params[1]].type].name!='Bool'
                    or after+3!=last or [z[0] for z in ops[after:last]]!=[60,26,24]):
                    raise ValueError('Unverified argument tail')
                array=b.symbols[uint(raw,ops[after][1]+1)].name
                field=b.symbols[uint(raw,ops[after+1][1]+1)]
                local=b.symbols[uint(raw,ops[after+2][1]+1)]
                require(array==b.symbols[field.type].name=='array:'+b.symbols[local.type].name,'Array operand drift')
                args=[first]
                c['verifiedArgumentPrefixes']+=1
            for fn in methods:
                parameters=b.symbols[fn].parameters
                if len(args)>len(parameters):
                    continue
                for slot,(symbol,t) in enumerate(zip(parameters,args)):
                    offer(symbol,t,f,at,'argument',dict(callee=fn,slot=slot,symbol=symbol,virtual=op==37))
    require(not c['unsupportedWrites'] and not c['unsupportedArgumentLists'],'Unhandled symbol input')
    leads=[]
    examples=[]
    residual=[]
    for entry in outstanding.values():
        if not entry['options']:
            residual.append(entry)
            continue
        targets=sorted({k for x in entry['options'] for k in x['targets']})
        entry['targets']=targets
        leads.append(entry)
        c[entry['basis']]+=1
        c['options']+=len(entry['options'])
        c['narrowerUnion']+=set(targets)<set(entry['prior'])
        c['single']+=len(targets)==1
        if len(examples)<5:
            opt=entry['options'][0]
            examples.append(dict(id=str(entry['at']),title=entry['owner']+' · '+entry['call'].split(';')[0],
                 detail=f"Symbol {entry['symbol']} ({entry['receiver']}) links to a typed {opt['mode']} at byte {opt['at']}. That value would admit {len(opt['targets'])} of {len(entry['prior'])} declarations."))
    c.update(leads=len(leads),withoutLead=len(residual))
    print(cat,c,flush=True)
    return dict(snapshot=meta[cat],counts=c,calls=leads,residual=residual,examples=examples,
         summary=f"{c['leads']} of {c['remaining']:,} open calls have a narrower input in a stored assignment or argument. {len(residual):,} have no such lead.",
         findings=[dict(title='Field assignments',detail=f"{c['field']+c['scoped field']} calls have a typed write to the exact field symbol. The object identity and the last write before use are unobserved."),
                   dict(title='Stack and arguments',detail=f"{c['local']} local receivers have an earlier typed assignment. {c['parameter']} parameter receivers have a compatible input. Branches or subsequent writes can change the value."),
                   dict(title='Scope',detail=f"All {c['inspected']} field, local and parameter sites were examined. Combining the observed options gives a smaller set at {c['narrowerUnion']} sites. All original implementations remain in the index.")])


def run(check):
    pins=json.loads((DEST/'current.json').read_bytes())
    result=dict(generation=pins['generation'],catalogs={})
    with closing(open_readonly(DEST/'repair-scripts.sqlite')) as rs,closing(open_readonly(DISPATCH)) as dispatch:
        require(dict(dispatch.execute('SELECT key,value FROM metadata'))['generation']==pins['generation'],'Wrong dispatch generation')
        for cat in ROOTS:
            result['catalogs'][cat]=collect(cat,rs,dispatch,pins)
    if check:
        require(json.loads(json.dumps(result))==json.loads(PLAN.read_bytes()),'Input evidence drift')
    else:
        PLAN.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    run('--check' in sys.argv)
