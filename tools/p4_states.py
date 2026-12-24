"""Join every listed player state to lifecycle flags, class hierarchies and compiled animation calls."""
from collections import defaultdict,Counter,deque
from contextlib import closing,ExitStack
from hashlib import sha256
from pathlib import Path
import argparse,json,sqlite3,sys,zlib
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_records import check,ROOTS,DEST,TARGET,DB,HOME,current,exclusive,open_readonly,compact
from tools.p4_ownership import AUDIT,lineage
from tools.p4_dispatch import Bundle,Body,uint,Unknown
from edgedb.gameplay import identifier
OUT=DEST/'p4-states.sqlite'
REPORT=ROOT/'planning/p4-states.json'
LIFECYCLE=('OnEnter','OnExit','OnUpdate','OnTick','EnterCondition','ExitCondition','InternalEnterCondition')
EVENTS={'PushAnimationEvent','SetAnimationParameterFeature','SetAnimationParameterBool','SetAnimationParameterFloat',
        'SetAnimationParameterInt','PushAnimationEventOnOwner','ApplyAnimFeatureToReplicate','SetAnimWrapperWeight',
        'SetAnimWrapperWeightOnOwnerAndItems','ApplyAnimFeature','QueueAnimationEvent','SetAnimationInputFloat'}

def bool_gate(body,i):
    # Positive proof only for a single getter controlling exactly one scoped call.
    if i<7:return None
    ops=body.ops
    if [t[0] for t in ops[i-7:i]]!=[32,36,16,20,38,41,25]:return None
    jump,read,arg=ops[i-7][1],ops[i-6][1],ops[i-5][1]
    sym=body.syms[uint(body.d,read+5)]
    if sym.name!='GetStaticBoolParameterDefault' or body.syms[sym.parent].name!='StateFunctor':return None
    if body.end(i-7)!=body.end(i-2) or body.end(i)!=body.end(i-7) or body.end(i-6)!=ops[i-2][2]:return None
    return dict(field=body.b.strings[uint(body.d,arg+1)],branchAt=jump,getterAt=read,default=False,skipPC=body.end(i))

def motion(raw):
    bundle=Bundle(raw)
    syms=bundle.symbols
    funcs=defaultdict(lambda:defaultdict(list))
    bases={z.id:lineage(syms,z.id) for z in syms if z.tag==1}
    for f in syms:
        if f.tag==5 and f.parent:funcs[f.parent][f.name.split(';')[0]].append(f)
    graph=defaultdict(list)
    effects=defaultdict(list)
    functor=bundle.classes['StateFunctor']
    for f,ops in bundle.bodies():
        if functor not in bases.get(f.parent,[]):continue
        body=Body(bundle,f,ops,{})
        for i,(op,at,pc) in enumerate(ops):
            if op!=36:continue
            z=syms[uint(raw,at+5)]
            name=z.name.split(';')[0]
            if name in EVENTS:
                arg=None
                try:
                    args=body.arguments(i)
                    arg=next((v.value for v in args if v.types==('CName',) and v.source=='literal'),None)
                except Unknown:pass
                effects[f.id].append(dict(src=f.id,caller=syms[f.parent].name+'.'+f.name.split(';')[0],at=at,method=name,
                                          target=z.id,argument=arg,gate=bool_gate(body,i)))
            if functor in bases.get(z.parent,[]):graph[f.id].append((z.id,at))
    return syms,bases,funcs,graph,effects

def resolve(classes,name,bases,functions,syms):
    result=[]
    for c in classes:
        seen=set()
        for depth,k in enumerate(bases[c['id']]):
            for f in functions.get(k,{}).get(name,[]):
                result.append(dict(id=f.id,name=f.name,owner=syms[k].name,depth=depth,via=c['name'],basis=c['basis'],
                                   at=f.at,shadowed=f.name in seen,native=bool(f.flags&16)))
                seen.add(f.name)
    return result

def effect_paths(root,graph,effects):
    # Keep one shortest direct-call path to every instruction within the StateFunctor hierarchy.
    q=deque([(root,[])])
    seen={root}
    while q:
        cur,path=q.popleft()
        for fx in effects.get(cur,()):yield dict(fx,path=path)
        for dst,at in graph.get(cur,()):
            if dst in seen:continue
            seen.add(dst)
            q.append((dst,path+[dict(src=cur,at=at,dst=dst)]))

def clips(index,cat,labels):
    hits=defaultdict(list)
    for key,copies in index['catalogs'][cat]['sets'].items():
        for copy in copies:
            for name,chunk,offset,entry,field,root in index['shapes'][copy['sha']][0]:
                if name in labels:
                    hits[name].append(dict(key=key,sid=copy['sid'],ordinal=copy['ordinal'],chunk=chunk,at=offset,entry=entry))
    return hits

def attach(gate,cols):
    if not gate:return None
    field=cols.get(gate['field'])
    if not field or type(field['value']) is not bool:return dict(gate,outcome='unknown')
    return dict(gate,outcome='pass' if field['value'] else 'skip',**field)

def transition_name(t):
    token=t['condition']
    if token=='=':return 'To'+t['token'][:1].upper()+t['token'][1:]
    return token or None

def state_case(m,s,groups,script,clipHits,c,rec,sid,vocab):
    syms,bases,functions,graph,effects=script
    prefix=s['prefix']
    cols=groups.get(prefix,{})
    candidates=s['classes']
    out=dict(machine=m['name'],definition=m['definition'],state=s['name'],prefix=prefix,
             graphName=groups.get(m['definition'],{}).get('animGraphName'),classes=candidates,fields=len(cols),
             lifecycle=[],transitions=[],animation=[],parameterReads=[],namedState=cols.get('animationStateName'))
    def methods(name):return resolve(candidates,name,bases,functions,syms)
    if not cols:
        variants=sorted(k for k in groups if k.startswith(prefix) and len(k)>len(prefix))
        known=[member for member in m['states'] if member['prefix'] in variants]
        exactKeys=[str(identifier(prefix+'.'+term)) for term in vocab if rec.execute(
                   'select 1 from directory where s=? and k=?',(sid,identifier(prefix+'.'+term))).fetchone()]
        incoming=[a['name'] for a in m['states'] if any(s['name'] in t['states'] for t in a['targets'])]
        out['gap']=dict(suffixesTested=len(vocab),keyHits=exactKeys,otherNames=variants,
                        listedSeparately=[v['name'] for v in known],incoming=incoming)
        c['empty']+=1
        c['emptyNoInbound']+=not incoming
        c['emptyWithKey']+=bool(exactKeys)
        c['emptyWithVariant']+=bool(variants)
    c['entries']+=1
    c['classesFound']+=bool(candidates)
    for name in LIFECYCLE:
        flag=cols.get('has'+name)
        choices=methods(name)
        if not choices and not flag:continue
        live=[x for x in choices if not x['shadowed']]
        if flag:
            c['flags']+=1
            c['enabled' if flag['value'] else 'disabled']+=1
            if flag['value'] and live:
                c['enabledWithMethod']+=1
                if all(x['depth'] for x in live):c['inherited']+=1
            if flag['value'] and not live:c['noMethod']+=1
        out['lifecycle'].append(dict(name=name,flag=flag,methods=choices))
        if not flag or flag['value'] is not True:continue
        for fn in live:
            for step in effect_paths(fn['id'],graph,effects):
                out['animation'].append(dict(step,gate=attach(step['gate'],cols),hook=name,methodId=fn['id']))
    c['animationStates']+=bool(out['animation'])
    c['animationCalls']+=len(out['animation'])
    for event in out['animation']:
        if event['gate']:c[event['gate']['outcome']+'Gate']+=1
    for x in s['readers']:
        f=syms[x['src']]
        choices=[t for t in methods(x['method']) if t['via']==x['via'] and t['id']==f.id]
        check(len(choices)==1,'Class parameter provenance')
        c['parameterOccurrences']+=1
        c['shadowedReads']+=choices[0]['shadowed']
        out['parameterReads'].append(dict(src=f.id,at=x['at'],field=x['term'],flat=x['flat'],via=x['via'],
                                          depth=x['baseDepth'],shadowed=choices[0]['shadowed']))
    for t in s['targets']:
        name=transition_name(t)
        matched=methods(name) if name else []
        c['transitions']+=1
        if name:
            c['named']+=1
            c['namedMatched']+=bool(matched)
            c['inferredTo' if t['condition']=='=' else 'explicit']+=1
            if matched:c['matchedTo' if t['condition']=='=' else 'matchedExplicit']+=1
        if not t['states']:c['outside']+=1
        out['transitions'].append(dict(t,candidate=name,methods=matched))
    if out['namedState']:
        label=out['namedState']['value']
        matches=clipHits.get(label,[])
        out['clipNameEvidence']=dict(occurrences=len(matches),distinctSets=len({x['key'] for x in matches}),examples=matches[:4])
        c['animationLabels']+=1
        c['labelClipHit']+=bool(matches)
    return out

def result(out,src,a,rec,cat,edition,o,script,hits):
    s,sha,scriptSha=rec.execute('select s,sha,script from source where cat=? and edition=?',(cat,edition)).fetchone()
    check(o['sha']==sha and o['scriptSha']==scriptSha,'Stock state source')
    groups=defaultdict(dict)
    vocab=set()
    for k,p,f,g,i,at in a.execute("select k,prefix,suffix,g,i,at from audit where s=? and method=2 and prefix like 'playerStateMachine%'",(s,)):
        pos,v=src.execute('select at,v from datum where s=? and g=? and i=?',(s,g,i)).fetchone()
        vocab.add(f)
        groups[p][f]=dict(value=json.loads(v),flat=str(k),at=at,valueAt=pos)
    counts=Counter()
    gaps=[]
    outside=[]
    choices={}
    overview=[]
    for m in o['machines']:
        for st in m['states']:
            row=state_case(m,st,groups,script,hits,counts,rec,s,sorted(vocab))
            key=m['definition']+'.'+st['name']
            if 'gap' in row:gaps.append(dict(key=key,prefix=st['prefix'],**row['gap']))
            for t in row['transitions']:
                if not t['states']:outside.append(dict(t,key=key,state=st['name'],machine=m['name'],
                    alsoListed=[a['name'] for a in o['machines'] if a['package']==m['package'] and any(x['name']==t['token'] for x in a['states'])]))
            overview.append(dict(key=key,prefix=st['prefix'],machine=m['name'],state=st['name'],fields=st['fields'],
                                 methods=sum(len(t['methods']) for t in row['lifecycle']),transitions=len(st['targets']),
                                 calls=len(row['animation']),shadowed=sum(x['shadowed'] for x in row['parameterReads'])))
            out.execute('insert into state values(?,?,?,?,?)',(s,key,row['prefix'],compact(overview[-1]),compact(row)))
            if (m['name'],st['name']) in [('Locomotion','slide'),('Locomotion','slideAfterFall'),('HeavyWeapon','noAmmo'),
                                         ('Locomotion','sprint'),('Locomotion','kerenzikovSlide'),('Melee','meleeJump')]:
                choices[st['name']]=dict(row,key=key)
    examples=[]
    for state,title in [('slide','Slide entry'),('slideAfterFall','Slide after a fall'),('noAmmo','Heavy weapon reload'),
                        ('sprint','Sprint handlers'),('kerenzikovSlide','Kerenzikov slide'),('meleeJump','Melee jump')]:
        e=choices[state]
        e['title']=title
        if state.startswith('slide'):
            step=next(v for v in e['animation'] if v['gate'] and v['gate']['field']=='pushAnimEventOnEnter' and v['argument']=='Slide')
            check(step['gate']['outcome']==('pass' if state=='slide' else 'skip'),'Slide control')
            e['detail']=f"SlideEvents.OnEnter reads pushAnimEventOnEnter at byte {step['gate']['getterAt']:,}. The stored flag would {step['gate']['outcome']} the branch that sends the Slide event if this method runs."
        elif state=='noAmmo':
            step=next(t for t in e['transitions'] if t['token']=='reload')
            check(not step['states'] and any(t['owner']=='NoAmmoDecisions' for t in step['methods']),'Heavy weapon control')
            e['detail']='The shared package contains reload fields. The matching ToReload method is a candidate for the equals token. HeavyWeapon still omits reload from its own state list.'
        elif state=='sprint':e['detail']='Compare the stored flags with methods declared on SprintDecisions, SprintEvents and their base classes. The class names follow a convention here.'
        else:e['detail']='The machine lists this state. No matching field group was found. Similar names remain separate.'
        examples.append(e)
    for k in ('emptyWithKey','passGate','skipGate','unknownGate','shadowedReads','labelClipHit','matchedExplicit','matchedTo'):counts[k]+=0
    c=counts
    check(c['entries']==o['counts']['listedStates'] and c['transitions']==o['counts']['transitions'],'Missing states')
    check(c['enabledWithMethod']+c['noMethod']==c['enabled'] and c['enabled']+c['disabled']==c['flags'],'Lifecycle flags')
    return dict(sha=sha,counts=dict(c),examples=examples,gaps=gaps,outside=outside,overview=overview,
      summary=f"{c['entries']} state entries, {c['flags']:,} lifecycle flags and {c['transitions']:,} transitions checked. {c['animationStates']} entries have a candidate route to an animation call.",
      findings=[dict(title='Class hierarchy',detail=f"{c['enabledWithMethod']:,} enabled flags match a compiled method. {c['inherited']:,} match only on a base class. The native engine controls invocation."),
                dict(title='Transition tokens',detail=f"{c['matchedExplicit']} named conditions have matching methods. {c['matchedTo']} equals tokens have a matching To… candidate. The meaning of that shorthand remains provisional."),
                dict(title='Unmatched states',detail=f"{c['emptyNoInbound']} of the {c['empty']} entries with no group have no incoming named or alias transitions within their own lists. An external transition remains possible.")])

def run(verify):
    o=json.loads((ROOT/'planning/p4-ownership.json').read_bytes())
    anim=json.loads(zlib.decompress((DEST/'animation-sets.zlib').read_bytes()))
    tmp=OUT.with_suffix('.'+uuid4().hex+'.tmp')
    with ExitStack() as stack:
        src,a,rec=[stack.enter_context(closing(open_readonly(p))) for p in (DB,AUDIT,TARGET)]
        meta=dict(rec.execute('select * from metadata'))
        check(anim['generation']==o['generation']==meta['generation']==dict(a.execute('select * from metadata'))['generation'],'State input mismatch')
        meta['version']='p4-states-1'
        output=dict(version=meta['version'],generation=o['generation'],catalogs={})
        out=stack.enter_context(closing(sqlite3.connect(':memory:' if verify else tmp)))
        out.executescript('create table metadata(key primary key,value);create table source(s primary key,cat,edition,sha,script);create table state(s,k,prefix,summary,data,primary key(s,k)) without rowid;')
        out.executemany('insert into metadata values(?,?)',meta.items())
        out.executemany('insert into source values(?,?,?,?,?)',rec.execute('select s,cat,edition,sha,script from source'))
        for cat,root in ROOTS.items():
            stock=o['catalogs'][cat]
            check(meta[cat]==stock['snapshot']==anim['catalogs'][cat]['snapshot'] and current(HOME,cat).stem==cat+'-'+meta[cat],'State snapshot mismatch')
            raw=(root/'r6/cache/final.redscripts').read_bytes()
            sha=sha256(raw).hexdigest()
            script=motion(raw)
            ed={}
            for edition,prior in stock['editions'].items():
                check(sha==prior['scriptSha'],'Player scripts changed')
                labels={json.loads(v) for g,i in a.execute("select g,i from audit where s=(select s from source where cat=? and edition=?) and prefix like 'playerStateMachine%' and suffix='animationStateName' and method=2",(cat,edition))
                        for v, in src.execute('select v from datum where s=(select s from source where cat=? and edition=?) and g=? and i=?',(cat,edition,g,i))}
                ed[edition]=result(out,src,a,rec,cat,edition,prior,script,clips(anim,cat,labels))
                print(cat,edition,ed[edition]['counts'],flush=True)
            output['catalogs'][cat]=dict(snapshot=meta[cat],scriptSha=sha,editions=ed)
        out.commit()
        if verify:
            with closing(open_readonly(OUT)) as db:
                for tab in ('state','source','metadata'):
                    sql='select * from '+tab+' order by 1,2'
                    check(all(tuple(x)==tuple(y) for x,y in zip(out.execute(sql),db.execute(sql),strict=True)),'State readback '+tab)
            check(json.loads(REPORT.read_bytes())==output,'Stale state report')
    if not verify:
        stage=REPORT.with_suffix('.stage.json')
        stage.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n','utf8')
        tmp.replace(OUT)
        stage.replace(REPORT)
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    with exclusive(DEST,'p4-states'):run(parser.parse_args().check)
