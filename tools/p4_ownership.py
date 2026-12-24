"""Trace loose TweakDB fields through typed readers, state definitions and sibling caches."""
from collections import Counter,defaultdict
from contextlib import closing,ExitStack
from hashlib import sha256
import argparse,json,sqlite3,sys
from pathlib import Path
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_records import ROOTS,DEST,DB,TARGET,check,open_readonly,exclusive,HOME,current
from tools.p4_fields import DB as AUDIT
from tools.p4_dispatch import Bundle,Body,Unknown,uint,compact
from edgedb.gameplay import identifier

OUT=DEST/'p4-ownership.sqlite'
REPORT=ROOT/'planning/p4-ownership.json'
VERSION='p4-ownership-1'
DDL="""
create table metadata(key text primary key,value text);
create table source(s integer primary key,cat,edition,sha,script,peer,summary);
create table evidence(s,k,label,role,prefix,owner,field,type,at,valueAt,other,profile,readers,primary key(s,k)) without rowid;
create index roles on evidence(s,role,k);
create index prefixes on evidence(s,prefix,k);
"""
def getter_type(name):
    name=name.removeprefix('GetStatic').removeprefix('Get').removesuffix('Default').removesuffix('Parameter')
    root=name.removesuffix('Array')
    return ('array:' if name!=root else '')+{'Int':'Int32','ForeignKey':'TweakDBID','LocKey':'gamedataLocKeyWrapper'}.get(root,root)

def scripts(path,digest):
    raw=path.read_bytes()
    check(sha256(raw).hexdigest()==digest,'Script changed')
    b=Bundle(raw)
    exact,params=defaultdict(list),defaultdict(list)
    classes={t.name:t.id for t in b.symbols if t.tag==1}
    counts=Counter()
    for f,ops in b.bodies():
        body=None
        for i,(op,at,_) in enumerate(ops):
            if op!=36:continue
            z=b.symbols[uint(raw,at+5)]
            cls=b.symbols[z.parent].name
            static=cls=='StateFunctor' and z.name.startswith('GetStatic') and 'Parameter' in z.name
            if not static and not (cls=='TweakDBInterface' and z.name.startswith('Get') and 'Record' not in z.name):continue
            counts['parameterSites' if static else 'getterSites']+=1
            if not body:body=Body(b,f,ops,{})
            try:
                arg,stop=body.read(i+1)
                if stop>body.pos[body.end(i)-1] or arg.source!='literal' or not arg.value:continue
                if static and (arg.types!=('String',) or body.receiver(i).source not in ('self','implicit self')):continue
                if not static and arg.types!=('TweakDBID',):continue
            except Unknown:continue
            call=dict(src=f.id,caller=b.symbols[f.parent].name,method=f.name.split(';')[0],at=at,operandAt=arg.at,
                      reader=z.name,target=z.id,type=getter_type(z.name),term=arg.value)
            if static:
                counts['literalParameterSites']+=1
                params[f.parent].append(call)
            else:
                counts['literalGetterSites']+=1
                exact[identifier(arg.value)].append(call)
    return exact,params,{name:lineage(b.symbols,k) for name,k in classes.items()},counts

def lineage(symbols,k):
    chain=[]
    while k:
        check(k not in chain,'Cyclic class hierarchy')
        chain.append(k)
        k=symbols[k].base
    return chain

def resolve(target,names,aliases):
    exact=[target] if target in names else []
    alias=sorted(set(aliases.get(target,()))-set(exact))
    return exact+alias,('both' if alias and exact else 'name' if exact else 'alias' if alias else 'unresolved')

def state_graph(groups,params,classes,counts,uses):
    def val(p,f,default=None):
        return groups.get(p,{}).get(f,{}).get('value',default)
    root='playerStateMachine'
    definitions=val(root,'stateMachineListDefinitions')
    check(definitions and len(set(definitions))==len(definitions),'Machine definition list')
    schedules={k:val(root,'stateMachineList_'+k,[]) for k in ('prePhysics','postPhysics')}
    machines=[]
    linked=set()
    for label in definitions:
        pkg=val(label,'packageName')
        name=val(label,'name')
        start=val(label,'startingState')
        declared=val(label,'states',[])
        check(len(declared)==len(set(declared)),'Repeated state')
        m=dict(definition=label,name=name,package=pkg,start=start,listedIn=[k for k,v in schedules.items() if name in v],
               states=[],definitionFields=len(groups.get(label,{})))
        machines.append(m)
        counts['machines']+=1
        counts['machineDefinitions']+=int(bool(pkg and declared))
        counts['listedStates']+=len(declared)
        if not pkg:continue
        aliases=defaultdict(list)
        for st in declared:
            for alias in val(pkg+'.'+st,'alias',[]):
                if alias and alias!='None':aliases[alias].append(st)
        for st in declared:
            p=pkg+'.'+st
            cols=groups.get(p,{})
            row=dict(name=st,prefix=p,fields=len(cols),targets=[],readers=[],classes=[],aliases=val(p,'alias',[]))
            m['states'].append(row)
            if not cols:
                counts['statesWithoutFields']+=1
                continue
            linked.add(p)
            t=val(p,'transitionTo',[])
            cond=val(p,'transitionCondition',[])
            aligned=len(cond)==len(t)
            if 'transitionTo' in cols:row['flat']=cols['transitionTo']['flat']
            if not aligned:row['unalignedConditions']=cond
            for i,target in enumerate(t):
                dest,basis=resolve(target,declared,aliases)
                row['targets'].append(dict(index=i,token=target,condition=cond[i] if aligned else None,
                                          states=dest,basis=basis))
                if not dest and pkg+'.'+target in groups:
                    row['targets'][-1]['outsideList']=pkg+'.'+target
                    counts['outsideList']+=1
                counts['transitions']+=1
                counts[basis+'Transitions']+=1
            for role in ('Decisions','Events'):
                field='scripted'+role+'ClassName'
                explicit=val(p,field)
                cname=explicit if explicit is not None else st[0].upper()+st[1:]+role
                if not cname or cname not in classes:continue
                basis='stored class' if explicit else 'name convention'
                row['classes'].append(dict(name=cname,basis=basis,id=classes[cname][0]))
                for depth,cid in enumerate(classes[cname]):
                    for call in params.get(cid,()):
                        hit=cols.get(call['term'])
                        if not hit or hit['type']!=call['type']:continue
                        evidence=dict(call,basis=basis,via=cname,baseDepth=depth)
                        if evidence not in uses[hit['flat']]:
                            uses[hit['flat']].append(evidence)
                        row['readers'].append(dict(evidence,flat=hit['flat'],value=hit['value']))
            counts['statesWithReaders']+=bool(row['readers'])
    counts['distinctStates']=len(linked)
    counts['stateFields']=sum(len(groups[p]) for p in linked)
    counts['stateReads']=len(uses)
    counts['explicitStateReads']=sum(any(t['basis']=='stored class' for t in v) for v in uses.values())
    counts['stateSites']=len({x['at'] for v in uses.values() for x in v})
    check(counts['transitions']==sum(counts[t+'Transitions'] for t in ('name','alias','both','unresolved')),'Transition census')
    return machines,linked

def role(row,reads,linked,other,profile):
    if not row['label']:return 'unlabelled'
    if any(r['basis']=='typed key' for r in reads):return 'literal getter'
    if row['prefix'] in linked:return 'listed state'
    if row['prefix'] in ('playerStateMachine',) or row['prefix'].startswith('playerStateMachineDefinitions.'):return 'machine configuration'
    if row['state']=='record prefix':return 'record prefix'
    if other and other.get('record'):return 'other edition record'
    if profile.get('basis')=='RTDB class':return 'class pattern'
    if profile.get('basis')=='field set':return 'record pattern'
    return 'other flat'

def profile_for(prefix,fields,signatures,inverted):
    if prefix.startswith('RTDB.') and prefix[5:] in signatures:
        return dict(basis='RTDB class',kinds=[prefix[5:]])
    if len(fields)<5:return {}
    votes=Counter(typ for col in fields for typ in inverted.get(col,()))
    scores={}
    for typ,n in votes.items():
        if n*10<9*len(fields):continue
        for shape,freq in signatures[typ].items():
            matched=len(fields & shape)
            if matched*10<9*max(len(fields),len(shape)):continue
            score=2*matched/(len(fields)+len(shape))
            scores[typ]=max(scores.get(typ,()),(score,freq,matched,len(shape)))
    if not scores:return {}
    best=max(score[0] for score in scores.values())
    leaders=sorted(t for t in scores if scores[t][0]==best)
    return dict(basis='field set',kinds=leaders,size=len(fields),fits=[
        dict(kind=t,examples=scores[t][1],matched=scores[t][2],size=scores[t][3]) for t in leaders])

def source_row(src,s,g,i):
    t=src.execute('select at,v from datum where s=? and g=? and i=?',(s,g,i)).fetchone()
    return t[0],t[1]

def typed_profiles(rec,a,src,s,pools,owners,groups,tails):
    inverted=defaultdict(set)
    frequency=Counter()
    same=Counter()
    stock={}
    for p,cols in groups.items():
        if p.startswith('RTDB.'):
            for f,r in cols.items():stock[p[5:],f,r['type']]=r['raw']
    extras=defaultdict(list)
    for k,f,g,i in a.execute("select src,field,g,i from audit where s=? and state='candidate agreement'",(s,)):
        extras[k].append((f,g,i))
    positions={}
    kinds=Counter(t for t,n in owners.values())
    signs=defaultdict(Counter)
    for key,typ,raw in src.execute('select k,kind,fields from definition where s=?',(s,)):
        shape=set()
        values=extras.get(key,[])
        values.extend((f,g,i) for f,_,_,g,i in json.loads(raw))
        for f,g,i in values:
            field=(f,pools[g])
            ref=(typ,*field)
            frequency[ref]+=1
            shape.add(field)
            inverted[field].add(typ)
            if ref in stock:
                if (g,i) not in positions:positions[g,i]=source_row(src,s,g,i)[1]
                same[ref]+=positions[g,i]==stock[ref]
        signs[typ][frozenset(shape)]+=1
    profiles={}
    for p,cols in groups.items():
        profile=profile_for(p,{(f,r['type']) for f,r in cols.items()},signs,inverted)
        if profile:profiles[p]=profile
    tail=[]
    for t in tails:
        options=[]
        for x in t['candidates']:
            p=x['name'].rpartition('.')[0]
            profile=profiles.get(p,{})
            types=profile.get('kinds',[])
            if int(x['owner']) in owners and owners[int(x['owner'])][1]==p:types=[owners[int(x['owner'])][0]]
            matched=[dict(kind=kind,occurrences=frequency[kind,x['suffix'],t['pool']],records=kinds[kind])
                     for kind in types if frequency[kind,x['suffix'],t['pool']]]
            options.append(dict(x,profile=types,typedSupport=matched))
        tail.append(dict(flat=t['flat'],type=t['pool'],options=options))
    return profiles,frequency,same,tail

def analyze(out,rec,a,src,info,peer,script,prior,tail):
    s,cat,edition=info['s'],info['cat'],info['edition']
    exact,params,classes,calls=script
    counts=calls.copy()
    owners={k:(kind,name) for k,kind,name in rec.execute('select k,kind,name from owner where s=?',(s,))}
    pools=dict(src.execute('select g,kind from pool where s=?',(s,)))
    peerPools=dict(src.execute('select g,kind from pool where s=?',(peer,)))
    peerNames=dict(rec.execute('select k,name from owner where s=?',(peer,)))
    rows=[]
    groups=defaultdict(dict)
    for r in a.execute('select k,at,g,i,label,prefix,owner,suffix,state from audit where s=? and method=2 order by k',(s,)):
        k,at,g,i,label,p,oid,f,state=r
        pos,raw=source_row(src,s,g,i)
        row=dict(flat=str(k),label=label,at=at,type=pools[g],valueAt=pos,raw=raw,prefix=p,owner=str(oid) if oid else None,field=f,state=state)
        if p:
            check(identifier(label)==k and identifier(p)==oid and f not in groups[p],'Field key')
            if p.startswith('playerStateMachine'):row['value']=json.loads(raw)
            groups[p][f]=row
        rows.append(row)
    check(len(rows)==prior['unassigned'],'Lost unassigned keys')
    profiles,frequency,same,tail=typed_profiles(rec,a,src,s,pools,owners,groups,tail)
    counts['tailUniqueSupport']=sum(sum(bool(y['typedSupport']) for y in x['options'])==1 for x in tail)
    uses=defaultdict(list)
    machines,linked=state_graph(groups,params,classes,counts,uses)
    roles=Counter()
    examples={}
    records=[]
    for row in rows:
        key=row['flat']
        k=int(key)
        p,f,typ=row['prefix'],row['field'],row['type']
        readers=list(uses.get(key,()))
        for call in exact.get(k,()):
            if call['type']==typ and call['term']==row['label']:
                readers.append(dict(call,basis='typed key'))
                counts['getterMatches']+=1
            else:counts['getterDisagreements']+=1
        if p in linked and any(t['basis']=='typed key' for t in readers):counts['directStateKeys']+=1
        other=rec.execute('select src,field,at,g,i,method from directory where s=? and k=?',(peer,k)).fetchone()
        if other:
            pos,raw=source_row(src,peer,other['g'],other['i'])
            name=peerNames.get(other['src'])
            agrees=bool(name and name==p and f==other['field'])
            other=dict(at=other['at'],valueAt=pos,method=['schema','candidate','unassigned'][other['method']],
                       sameValue=(typ==peerPools[other['g']] and row['raw']==raw),
                       record=str(other['src']) if agrees else None)
            counts['peerKeys']+=1
            counts['peerMatches']+=other['sameValue']
            counts['peerRecords']+=agrees
        profile=profiles.get(p,{}).copy()
        if profile.get('basis')=='RTDB class':
            ref=profile['kinds'][0],f,typ
            profile.update(occurrences=frequency[ref],sameValue=same[ref])
            counts['classFields']+=1
            if frequency[ref]:
                counts['typedClassFields']+=1
                counts['sameClassFields']+=same[ref]>0
                counts['constantClassFields']+=same[ref]==frequency[ref]
        bucket=role(row,readers,linked,other,profile)
        roles[bucket]+=1
        counts['inspected']+=1
        if readers:counts['readerFields']+=1
        records.append((s,k,row['label'],bucket,p,row['owner'],f,typ,row['at'],row['valueAt'],
                        compact(other),compact(profile),compact(readers)))
        if row['label'] in ('player.damageThresholds.lowDamageThreshold','playerStateMachineLocomotion.sprint.minStickInputThreshold',
                             'RTDB.NewPerkLevelData.pointsCost','Character.gym_drones_octant.archetypeName','RTDB.Vendor.customerFilterTags'):
            examples[row['label']]=dict({k:v for k,v in row.items() if k!='raw'},value=json.loads(row['raw']),
                                        readers=readers,role=bucket,profile=profile,other=other)
    out.executemany('insert into evidence values(?,?,?,?,?,?,?,?,?,?,?,?,?)',records)
    counts['prefixes']=len(groups)
    counts['tail']=len(tail)
    counts['typedKeys']=roles['literal getter']
    for field in ('getterDisagreements','bothTransitions','aliasTransitions','unresolvedTransitions','statesWithoutFields','peerRecords','directStateKeys'):
        counts[field]+=0
    check(counts['inspected']==sum(roles.values()) and roles['unlabelled']==len(tail) and len(examples)==5,'Field control drift')
    check(counts['getterMatches']>=counts['typedKeys'] and counts['stateFields']==roles['listed state']+counts['directStateKeys'],f'Key accounting {counts} {roles}')
    result=dict(sha=info['sha'],scriptSha=info['script'],counts=dict(counts),roles=dict(roles.most_common()),examples=list(examples.values()),
        summary=f"{counts['typedKeys']:,} previously unassigned fields have direct, type-matched script lookups. {counts['stateFields']:,} fields belong to listed player states.",
        findings=[
            dict(title='State changes',detail=f"{counts['machines']} listed machines contain {counts['listedStates']} state entries and {counts['transitions']:,} stored transition entries. {counts['aliasTransitions']} resolve through an alias alone. A possible transition does not establish its execution."),
            dict(title='Class defaults',detail=f"{counts['typedClassFields']:,} RTDB fields match a class, property name and value type. {counts['sameClassFields']:,} share a value with at least one instance. A shared value cannot identify an authored parent."),
            dict(title='Competing names',detail=f"{counts['tailUniqueSupport']} of {len(tail)} unresolved IDs have a single proposal supported by the prefix profile and type. Every alternative remains available.")
        ],tail=tail,machines=machines)
    out.execute('insert into source values(?,?,?,?,?,?,?)',(s,cat,edition,info['sha'],info['script'],peer,compact(result)))
    out.commit()
    print(cat,edition,dict(counts),roles,flush=True)
    return result

def run(verify):
    stage=OUT.with_suffix('.'+uuid4().hex+'.tmp')
    old,gaps=[json.loads((ROOT/'planning'/('p4-'+name+'.json')).read_bytes()) for name in ('fields','gaps')]
    with ExitStack() as stack:
        rec,a,src=[stack.enter_context(closing(open_readonly(p))) for p in (TARGET,AUDIT,DB)]
        meta=dict(a.execute('select * from metadata'))
        check(all(meta[k]==v for d in (rec,src) for k,v in d.execute('select * from metadata')),'Ownership source drift')
        check(meta['generation']==old['generation']==gaps['generation'],'Mixed ownership sources')
        meta['version']=VERSION
        result=dict(version=VERSION,generation=meta['generation'],catalogs={})
        if verify:
            out=stack.enter_context(closing(open_readonly(OUT)))
            check(dict(out.execute('select * from metadata'))==meta,'Ownership pins')
        else:
            out=stack.enter_context(closing(sqlite3.connect(stage)))
            out.executescript('pragma journal_mode=off;pragma synchronous=off;'+DDL)
            out.executemany('insert into metadata values(?,?)',meta.items())
        for cat,root in ROOTS.items():
            stock=old['catalogs'][cat]
            check(meta[cat]==stock['snapshot']==gaps['catalogs'][cat]['snapshot'] and current(HOME,cat).stem==cat+'-'+meta[cat],'Stale catalog')
            ed={}
            info={r['edition']:r for r in rec.execute('select * from source where cat=? order by s',(cat,))}
            digest=info['base']['script']
            path=root/'r6/cache/final.redscripts'
            if verify:check(sha256(path.read_bytes()).hexdigest()==digest,'Script source')
            else:script=scripts(path,digest)
            for edition,r in info.items():
                prior=stock['editions'][edition]
                g=gaps['catalogs'][cat]['editions'][edition]
                peer=info['ep1' if edition=='base' else 'base']['s']
                check(sha256((root/'r6/cache'/r['file']).read_bytes()).hexdigest()==prior['sha']==r['sha']==g['sha'] and digest==r['script'],'Input cache')
                if not verify:analyze(out,rec,a,src,r,peer,script,prior['counts'],g['tail'])
                e=json.loads(out.execute('select summary from source where s=? and sha=? and script=? and peer=?',
                                         (r['s'],r['sha'],digest,peer)).fetchone()[0])
                check(dict(out.execute('select role,count(*) from evidence where s=? group by role',(r['s'],)))==e['roles'] and
                      sum(e['roles'].values())==prior['counts']['unassigned'],'Role totals')
                check(len(e['machines'])==e['counts']['machines'] and sum(len(v['targets']) for m in e['machines'] for v in m['states'])==e['counts']['transitions'],'Graph drift')
                ed[edition]=e
            result['catalogs'][cat]=dict(snapshot=meta[cat],editions=ed)
        check(out.execute('pragma quick_check').fetchone()[0]=='ok','Ownership DB integrity')
    if verify:check(json.loads(REPORT.read_bytes())==result,'Ownership report drift')
    else:
        tmp=REPORT.with_suffix('.stage.json')
        tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')
        stage.replace(OUT)
        tmp.replace(REPORT)
    print('Ownership and player graphs verified.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    with exclusive(DEST,'p4-ownership'):run(parser.parse_args().check)
