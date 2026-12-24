"""Follow AI wrapper weights, player transition candidates and physical vehicle slot controls."""
import argparse
from collections import Counter,defaultdict
from contextlib import closing,ExitStack
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_states import OUT as STATES,AUDIT,DB,HOME,ROOTS,current,check,exclusive,open_readonly,Bundle,uint,lineage
from tools.p4_loot import record,VEHICLE_TEMPLATE
from tools.p4_scripts_reader import code

REPORT=ROOT/'planning/repair-animation.json'
VERSION='repair-animation-1'
ODA='OdaCybMalfunctionWrapper'


def loaded():
    raw=(ROOT/'artifacts/selection-animation.json').read_bytes()
    meta=json.loads((ROOT/'planning/selection-animation.json').read_bytes())
    check(sha256(raw).hexdigest()==meta['detailsSha256'],'Changed selection detail')
    data=json.loads(raw)
    check(data['generation']==meta['generation'],'Selection generation mismatch')
    return data,meta['detailsSha256']


def ranking(rows):
    """Test the stronger hypothesis that every assignment of one set outranks every rival."""
    if len({None if r[3] is None else tuple(r[3]) for r in rows})!=1:
        return 'differentVariables',None
    if any(r[2] is None for r in rows):
        return 'omitted',None
    by=defaultdict(set)
    for slot,key,p,vs in rows:
        by[key].add(p)
    if len(by)<2:
        return 'singleSet',None
    peak=max(max(v) for v in by.values())
    top=[k for k,v in by.items() if peak in v]
    if len(top)>1:
        return 'tiedPeak',None
    leader=top[0]
    if any(max(v)>=min(by[leader]) for k,v in by.items() if k!=leader):
        return 'overlap',None
    return 'strict',leader


def census(data,cat,lookup=None):
    """Keep every exact-rig and same-tree profile separately. No propagation across rigs."""
    c=data['catalogs'][cat]
    grouped=defaultdict(set)
    for key,entry in c['sets'].items():
        rig=entry['rig']
        first=None
        for provider in entry['providers']:
            names=tuple(r[0] for r in data['shapes'][provider['sha']][0])
            check(first is None or first==names,'Ambiguous physical set contents')
            first=names
        for name in first:
            grouped[rig,name].add(key)
    groups={k:v for k,v in grouped.items() if len(v)>1}
    expected=c['counts']
    check(len(grouped)==expected['rigNameGroups'] and len(groups)==expected['competingGroups'],'Group inventory changed')
    compatible={(x['host'],x['source']) for x in c['rigComparisons'] if x['state']=='ordered'}
    profiles=defaultdict(dict)
    for profile in c['profiles']:
        rig=profile['rig']
        for row in profile['rows']:
            k=row[1]
            if k not in c['sets'] or not rig:continue
            source=c['sets'][k]['rig']
            if source!=rig and (rig,source) not in compatible:continue
            profiles[k].setdefault(profile['profile'],[]).append(row)
    totals=Counter()
    groupsByClass=Counter()
    bysource=defaultdict(Counter)
    examples={}
    entries=[]
    exact={(r,n):set(ids) for r,n,ids in c['choices']}
    treeExamples=[]
    strictGroups=[]
    for (rig,name),keys in sorted(groups.items()):
        if lookup and name!=lookup:continue
        bound=defaultdict(list)
        for key in sorted(keys):
            for pid,rows in profiles[key].items():
                bound[pid].extend(rows)
        exactSeen=set()
        treeSeen=set()
        leaders=set()
        rivals=set()
        full=False
        categories=set()
        review=[]
        for pid,rows in sorted(bound.items()):
            if len({r[1] for r in rows})<2:continue
            p=c['profiles'][pid]
            check(p['profile']==pid,'Profile numbering drift')
            rows.sort(key=lambda x:x[0])
            status,leader=ranking(rows)
            scope='exact' if rig==p['rig'] else 'ordered'
            if scope=='exact':
                exactSeen.add(pid)
                categories.add(status)
                ids={r[1] for r in rows}
                rivals.update(ids)
                full|=ids==keys
                if leader:leaders.add(leader)
            else:treeSeen.add(pid)
            bysource[scope][status]+=1
            totals[scope+'ProfileTests']+=1
            totals[scope+'PhysicalTests']+=p['copies']
            if lookup or status not in examples or (len(treeExamples)<3 and scope=='ordered' and (rig,name) not in exact):
                ref=dict(profile=pid,hostRig=p['rig'],scope=scope,source=p['source'],channel=p['channel'],copies=p['copies'],
                         slots=rows,status=status,higherSet=leader,sourceExample=p['example'])
                if lookup:review.append(ref)
                elif scope=='exact':
                    examples.setdefault(status,dict(rig=rig,motion=name,**ref))
                elif len(treeExamples)<3 and (rig,name) not in exact:treeExamples.append(dict(rig=rig,motion=name,**ref))
        check(exactSeen==exact.get((rig,name),set()),'Prior exact list comparison mismatch')
        if exactSeen:
            totals['sameRigGroups']+=1
            result=('mixed' if len(categories)>1 else 'oppositeRanks' if len(leaders)>1 else next(iter(categories)))
            groupsByClass[result]+=1
            totals['strictAcrossAllExactLists']+=categories=={'strict'} and len(leaders)==1
            if categories=={'strict'} and len(leaders)==1:
                totals['strictAgainstEveryRival']+=rivals==keys
                totals['strictAllInOneList']+=full
                strictGroups.append(dict(rig=rig,motion=name,higherSet=next(iter(leaders)),rivals=sorted(keys),
                                         compared=sorted(rivals),profiles=sorted(exactSeen),allTogether=full))
            totals['contraryStrictRanks']+=len(leaders)>1
        elif treeSeen:totals['extraSameTreeGroups']+=1
        else:totals['withoutComparableList']+=1
        if lookup:
            entries.append(dict(rig=rig,motion=name,sets=[c['sets'][k] for k in sorted(keys)],lists=review))
    if lookup:return entries
    totals['groups']=len(groups)
    check(sum(totals[k] for k in ('sameRigGroups','extraSameTreeGroups','withoutComparableList'))==len(groups),'Incomplete priority partition')
    return dict(counts=dict(totals),byProfile={k:dict(v) for k,v in bysource.items()},byGroup=dict(groupsByClass),
                examples=examples,treeExamples=treeExamples,strictGroups=strictGroups)


class Script:
    def __init__(self,raw):
        self.raw=raw
        self.b=Bundle(raw)
        self.syms=self.b.symbols
        self.methods=defaultdict(list)
        for f in self.syms:
            if f.tag==5:self.methods[self.syms[f.parent].name,f.name.partition(';')[0]].append(f)

    def method(self,owner,method,signature=None):
        found=[f for f in self.methods[owner,method] if signature is None or f.name==method+';'+signature]
        check(len(found)==1,'Method not unique '+owner+'.'+method)
        return found[0]

    def trace(self,owner,method,signature=None):
        f=self.method(owner,method,signature)
        b=self.b
        ops=code(self.raw,f.body,f.end,uint(self.raw,f.body-4))
        out=[]
        for op,at,pc in ops:
            r=dict(op=op,at=at,pc=pc)
            if op in (24,25,26,36,48):
                dest=self.syms[uint(self.raw,at+(5 if op==36 else 1))]
                r.update(symbol=dest.id,name=dest.name.split(';')[0],owner=self.syms[dest.parent].name)
            if op==72:r['name']='index'
            if op==6:r['integer']=unpack_from('<i',self.raw,at+1)[0]
            if op==15:r['enum']=self.syms[uint(self.raw,at+5)].name
            if op==12:r['value']=unpack_from('<f',self.raw,at+1)[0]
            if op==17:r['name']=b.tweaks[uint(self.raw,at+1)]
            if op==16:r['name']=b.strings[uint(self.raw,at+1)]
            if op==14:r['name']=b.names[uint(self.raw,at+1)]
            if op==32:r['skip']=pc+3+unpack_from('<h',self.raw,at+1)[0]
            if len(r)>3:out.append(r)
        return dict(owner=owner,method=f.name,id=f.id,at=f.at,body=f.body,end=f.end,ops=out)

    def wrapper(self):
        owner='TweakAIActionAbstract'
        setter=self.trace(owner,'SetAnimationWrapperOverrides')
        ops=setter['ops']
        index=[[x['name'] for x in ops[i+1:i+3]] for i,r in enumerate(ops) if r['op']==72]
        check(index==[['wrappers','i'],['items','j'],['wrappers','j']],'Wrapper loop changed')
        check(sum(r.get('name')=='SetAnimWrapperWeight' for r in ops)==2,'Wrapper setter calls changed')
        check(any(r.get('owner')=='AIAction_Record' and r['name']=='AnimationWrapperOverrides' for r in ops),'AI action read missing')
        cases=[]
        for stage,weight in [('Activate',1.0),('Deactivate',0.0)]:
            outer=self.trace(owner,stage)
            inner=self.trace(owner,stage+'AnimationWrapperOverrides')
            check(any(x.get('symbol')==inner['id'] for x in outer['ops']),'Lifecycle call changed')
            check(any(x.get('name')=='GetAnimationWrapperOverridesCount' for x in inner['ops']),'Empty guard changed')
            check(any(x.get('symbol')==setter['id'] for x in inner['ops']) and [r['value'] for r in inner['ops'] if r['op']==12]==[weight],'Wrapper weight changed')
            cases.append(dict(weight=weight,caller=outer,callback=inner))
        queue=self.trace('AnimationControllerComponent','SetAnimWrapperWeight')
        slots=self.trace('AIActionHelper','GetItemsFromWeaponSlots')
        check([r['name'] for r in slots['ops'] if r['op']==17]==['AttachmentSlots.WeaponRight','AttachmentSlots.WeaponLeft'],'Weapon slots changed')
        check({'IsNameValid','QueueEvent','AnimWrapperWeightSetter'}<={r.get('name') for r in queue['ops']},'Wrapper event changed')
        return dict(routes=cases,setter=setter,weaponSlots=slots,event=queue,index=index,
                    controls=[item_indices([ODA],n) for n in range(3)])


def item_indices(names,n):
    """Supplied count of defined weapon slot items. Show the first invalid index only."""
    out=dict(wrappers=names,items=n,owner=[],itemRequests=[],firstMissing=None)
    for i,name in enumerate(names):
        out['owner'].append(name)
        for j in range(n):
            if j>=len(names):
                out['firstMissing']=dict(outer=i,item=j,wrapper=j)
                return out
            out['itemRequests'].append(dict(outer=i,item=j,wrapper=names[j]))
    return out


def wrappers(db,c,s):
    counts=Counter()
    found=[]
    byname=defaultdict(Counter)
    for kind in ('AIAction','GameplayLogicPackage'):
        for k in db.execute('SELECT k FROM definition WHERE s=? AND kind=? ORDER BY k',(s,kind)):
            r=record(db,s,k[0],{'animationWrapperOverrides','activationCondition'})
            values=r['fields']['animationWrapperOverrides']['value']
            counts[kind]+=1
            if not values:continue
            counts[kind+'WithOverrides']+=1
            counts[kind+'Single']+=len(values)==1
            for v in values:byname[v][kind]+=1
            if ODA in values:
                parents=[dict(id=str(src),name=name,kind=typ,field=field,index=i)
                     for src,name,typ,field,i in db.execute("""SELECT r.src,d.name,d.kind,r.field,r.idx FROM reference r INDEXED BY inbound
                     JOIN definition d ON d.s=r.s AND d.k=r.src WHERE r.s=? AND r.dst=? ORDER BY r.src,r.field,r.idx""",(s,k[0]))]
                found.append(dict(r,callers=parents))
    templates={a['origin']['key'].partition(':')[2] for a in c['oda']['actors']}
    actors=[]
    for k,name,at,raw in db.execute("SELECT k,name,at,fields FROM definition WHERE s=? AND kind='Character' ORDER BY k",(s,)):
        r=record(db,s,k,{'entityTemplatePath','actionMap'})
        if r['fields'].get('entityTemplatePath',{}).get('value') not in templates:continue
        if 'actionMap' in r['fields']:
            r['actionMap']=record(db,s,int(r['fields']['actionMap']['value']),{'defaultMap'})
        actors.append(r)
    counts['wrapperNames']=len(byname)
    counts['inSelection']=len(set(byname)&set(c['variables']))
    counts['odaWrapperActions']=sum(r['kind']=='AIAction' for r in found)
    counts['odaNamedActions']=sum(r['name'].startswith('OdaBoss.') for r in found)
    check(counts['odaNamedActions']==3 and all(r['fields']['animationWrapperOverrides']['value']==[ODA] for r in found),'Oda action mismatch')
    check(any((r.get('actionMap') or {}).get('name')=='OdaBoss.Map' for r in actors),'Oda actor mismatch')
    check(all(any(v and ODA in v and key in c['oda']['compiled'] for _,key,p,v in c['profiles'][idx]['rows']) for idx in c['variables'][ODA]),'Oda package binding changed')
    return dict(counts=dict(counts),overrides=[dict(name=v,records=dict(byname[v]),profileCount=len(c['variables'].get(v,[]))) for v in sorted(byname)],
                actions=found,actors=actors,odaProfiles=c['variables'][ODA],compiled=c['oda']['compiled'])


def vehicle_slots(db,cat,s):
    """Use other physically present vehicle packages as controls, never transplant a slot."""
    ids=[k for k, in db.execute("SELECT k FROM compiled WHERE cat=? AND provider=? AND role='slot' ORDER BY at",(cat,'depot:'+VEHICLE_TEMPLATE))]
    check(len(set(ids))==len(ids)==9,'Caliburn slot count')
    targets=defaultdict(list)
    counts=Counter()
    for key,provider,sid,ordinal,pid,obj,at,param,name,hits in db.execute("""SELECT c.k,c.provider,c.sid,c.ordinal,c.pid,c.obj,c.at,c.param,h.entitySlotName,h.hits
        FROM compiled c JOIN slotCheck h ON h.s=? AND h.k=c.k AND h.pid=c.pid AND h.obj=c.obj AND h.at=c.at AND h.sid=c.sid AND h.ordinal=c.ordinal
        WHERE c.cat=? AND c.role='slot' ORDER BY c.provider,c.sid,c.ordinal,c.at""",(s,cat)):
        if key not in ids:continue
        check(param=='renderPlane','Unexpected weapon parameter')
        target=provider.partition(':')[2]
        targets[target].append(dict(key=str(key),name=name,sid=sid,ordinal=ordinal,pid=pid,obj=obj,at=at,hits=json.loads(hits)))
    vehicles=defaultdict(list)
    slotCounts=defaultdict(Counter)
    for k, in db.execute("SELECT k FROM definition WHERE s=? AND kind='Vehicle' ORDER BY k",(s,)):
        counts['vehicles']+=1
        v=record(db,s,k,{'entityTemplatePath','weapons'})
        f=v['fields']
        template=f.get('entityTemplatePath',{}).get('value')
        if template not in targets:continue
        slots=[]
        for wid in f.get('weapons',{}).get('value',[]):
            w=record(db,s,int(wid),{'slot'})
            slot=w['fields']['slot']['value']
            slots.append(slot)
            slotCounts[template][slot]+=1
        vehicles[template].append(dict(id=str(k),name=v['name'],slots=slots))
    controls=[]
    for template,rows in targets.items():
        if {int(x['key']) for x in rows}!=set(ids):continue
        counts['fullParameterLists']+=1
        counts['sameSlotOrder']+=[int(x['key']) for x in rows]==ids
        counts['completeLocalSlots']+=all(len(x['hits'])==1 for x in rows)
        used=set(slotCounts[template])
        counts['fullListsWithDeclarations']+=bool(used)
        controls.append(dict(template=template,localHits=sum(bool(x['hits']) for x in rows),sameOrder=[int(x['key']) for x in rows]==ids,
                             records=len(vehicles[template]),uses=dict(slotCounts[template])))
    cal=targets[VEHICLE_TEMPLATE]
    missing=[]
    counts['caliburnRecords']=len(vehicles[VEHICLE_TEMPLATE])
    for row in cal:
        if row['hits']:continue
        key=row['key']
        check(not slotCounts[VEHICLE_TEMPLATE][key],'Unexpected Caliburn use')
        other=[(template,x) for template,rows in targets.items() for x in rows if x['key']==key and x['hits']]
        uses=[dict(template=t,slot=x,record=v) for t,x in other for v in vehicles[t] if key in v['slots']]
        missing.append(dict(parameter=row,physicalSiblings=len(other),siblingUses=len(uses),example=uses[0] if uses else None))
    counts['caliburnMissing']=len(missing)
    counts['missingUsedElsewhere']=sum(x['siblingUses']>0 for x in missing)
    check(len(missing)==7 and all(x['physicalSiblings']>0 for x in missing),'No sibling control')
    return dict(counts=dict(counts),template=VEHICLE_TEMPLATE,vehicles=vehicles[VEHICLE_TEMPLATE],missing=missing,controls=controls)


def reload_gate(sc,threshold):
    """Test only the branches in NoAmmoDecisions.ToReload. Never inserts an unlisted target."""
    steps=[]
    def result(v):return dict(scenario=sc,result=v,checks=steps)
    for key,required in [('weaponPresent',True),('inventoryAmmo',True),('full',False)]:
        steps.append(key)
        if type(sc.get(key))!=bool:return result('unknown')
        if sc[key]!=required:return result('false')
    steps.append('shootState')
    if type(sc.get('shootState'))!=int:return result('unknown')
    if sc['shootState'] in (4,5,6):return result('false')
    for action in ('sprint','vault','slide'):
        permit=sc.get('canReloadDuring'+action.capitalize())
        active=sc.get(action)
        steps.append(action)
        if permit is True or active is False:continue
        if permit is False and active is True:return result('false')
        return result('unknown')
    for key,verdict in [('quickMelee','false'),('rangedAttack','true')]:
        steps.append(key)
        if type(sc.get(key))!=bool:return result('unknown')
        if sc[key]:return result(verdict)
    steps.append('aimedSniper')
    if sc.get('sniper') is not False and sc.get('aiming') is not False:
        return result('false' if sc.get('sniper') is True and sc.get('aiming') is True else 'unknown')
    steps.append('timeToAutoReload')
    t=sc.get('time')
    return result(('true' if t>threshold else 'false') if type(t) in (int,float) and 0<=t<=1e12 else 'unknown')


def state_ledger(st,a,db,s,script):
    rows=[json.loads(raw) for raw, in st.execute('SELECT data FROM state WHERE s=? ORDER BY k',(s,))]
    fields=defaultdict(dict)
    for prefix,suffix,k,at,g,i in a.execute("SELECT prefix,suffix,k,at,g,i FROM audit WHERE s=? AND method=2 AND prefix LIKE 'playerStateMachine%' ORDER BY k",(s,)):
        raw,where=db.execute('SELECT v,at FROM datum WHERE s=? AND g=? AND i=?',(s,g,i)).fetchone()
        fields[prefix][suffix]=dict(key=str(k),at=at,valueAt=where,value=json.loads(raw))
    audit=[]
    gaps=[]
    outside=[]
    totals=Counter()
    for r in rows:
        stname=r['state']
        prefix=r['prefix']
        if 'gap' in r:
            guesses=[stname[:1].upper()+stname[1:]+role for role in ('Events','Decisions')]
            candidates=[name for name in script.b.classes if name.lower() in [t.lower() for t in guesses]]
            gaps.append(dict(machine=r['machine'],prefix=prefix,matchingClasses=candidates,**r['gap']))
        hooks=[(t['name'],'hook',None) for t in r['lifecycle'] if t['flag'] and t['flag']['value'] and not t['methods']]
        for t in r['transitions']:
            if not t['states']:
                others=[dict(machine=v['machine'],index=x['index'],target=x['states'],condition=x['condition'])
                  for v in rows if v['prefix']==prefix for x in v['transitions'] if x['token']==t['token'] and x['states']]
                outside.append(dict(machine=r['machine'],state=stname,transition=t,field=fields[prefix]['transitionTo'],siblings=others))
            if t['candidate'] and not t['methods']:hooks.append((t['candidate'],'transition',t['index']))
        for name,kind,idx in hooks:
            totals[kind+'Gaps']+=1
            role='Events' if name.startswith('On') else 'Decisions'
            classField=fields[prefix].get('scripted'+role+'ClassName')
            names=[x['name'] for x in r['classes']]
            empty=classField is not None and classField['value']==''
            if empty:
                guessed=stname[:1].upper()+stname[1:]+role
                if guessed in script.b.classes:names=[guessed]
            choices=[]
            for cname in names:
                for depth,k in enumerate(lineage(script.syms,script.b.classes[cname])):
                    owner=script.syms[k].name
                    for method in {name,name[:1].upper()+name[1:],name+'Condition','Smart'+name}:
                        for f in script.methods.get((owner,method),[]):
                            if not f.body:continue
                            basis='empty class, matching conventional name' if empty else 'capitalization' if name.lower()==method.lower() else 'different method'
                            choices.append(dict(owner=owner,via=cname,depth=depth,method=f.name,id=f.id,at=f.at,basis=basis))
            choices.sort(key=lambda x:(x['depth'],x['id']))
            totals[kind+'Candidates']+=bool(choices)
            audit.append(dict(machine=r['machine'],state=stname,name=name,kind=kind,index=idx,storedClass=classField,candidates=choices))
    param=fields['playerStateMachineWeapon.noAmmo']['timeToAutoReload']
    delay=param['value']
    branch=script.trace('NoAmmoDecisions','ToReload')
    helper=script.trace('WeaponObject','CanReload')
    check(len(outside)==3 and all(x['machine']=='HeavyWeapon' and x['transition']['token']=='reload' and len(x['siblings'])==2 for x in outside),'Unlisted tokens changed')
    check(all(any(v.get('name')==k for v in branch['ops']) for k in ('CanReload','timeToAutoReload','RangedAttack','QuickMelee','OperatorGreater')),'Reload route drift')
    check(any(v.get('value')==delay for v in branch['ops']),'Reload threshold mismatch')
    check([v['integer'] for v in branch['ops'] if v['op']==6]==[4,5,6,2],'Reload state constants changed')
    check([v['enum'] for v in branch['ops'] if v['op']==15]==['CanWeaponReloadWhileSprinting','CanWeaponReloadWhileVaulting',
          'CanWeaponReloadWhileSliding','Wea_SniperRifle'],'Reload stat or weapon operands changed')
    check(all(any(v.get('name')==k for v in helper['ops']) for k in ('HasAvailableAmmoInInventory','IsMagazineFull')),'Reload prerequisite drift')
    base=dict(weaponPresent=True,inventoryAmmo=True,full=False,shootState=0,sprint=False,vault=False,slide=False,
              quickMelee=False,rangedAttack=False,sniper=False,aiming=False,time=delay)
    cases=[reload_gate(v,delay) for v in (base,dict(base,time=.31),dict(base,rangedAttack=True),dict(base,quickMelee=True,rangedAttack=True),dict(base,shootState=5),{})]
    check([v['result'] for v in cases]==['false','true','true','false','false','unknown'],'Reload controls drift')
    totals.update(unlisted=len(outside),emptyGroups=len(gaps),reloadControls=len(cases))
    return dict(counts=dict(totals),methods=audit,gaps=gaps,outside=outside,
                reload=dict(parameter=param,controls=cases,helper=helper,condition=branch,
                            heavy=fields['playerStateMachineDefinitions.HeavyWeapon']['states']))




def results(priority,wrapper,player,vehicle,script):
    counts=dict(**priority['counts'],**wrapper['counts'],**player['counts'],**vehicle['counts'])
    n=counts
    title=f"{n['groups']:,} rival motion groups checked. {n['strictAcrossAllExactLists']} have a consistent numeric leader across every exact-rig comparison list. {n['odaWrapperActions']} actions assign the Oda wrapper."
    findings=[
      dict(title='One wrapper has an activation route',detail=f"{n['odaNamedActions']} Oda actions name {ODA}. The script requests weight 1 on activation and 0 on deactivation, guarded by a defined action and nonempty overrides. This is a conditional event request. No particular jump or clip is proven."),
      dict(title='Weapon slots use the item index',detail=f"The helper reads WeaponRight then WeaponLeft. In the nested loop the owner uses wrappers[i] and each item uses wrappers[j]. For a one-entry list with two defined items, the second requested index exceeds the list. {n['AIActionSingle']} action records have one override. Native handling remains unverified."),
      dict(title='Same skeleton layout, different IDs',detail=f"{n['extraSameTreeGroups']} additional motion groups have competing assignments on a list whose host has the same ordered bones and parents as the source. These are separate comparison leads. A matching tree does not prove retargeting."),
      dict(title='Two empty class fields per knockdown state',detail='The explicitly empty class names block the normal convention. Testing that convention separately finds methods for nine lifecycle flags and eight transition entries. The game must determine whether it ever uses those classes.'),
      dict(title='Reload logic and membership disagree',detail='The three unlisted HeavyWeapon reload tokens share transition arrays with WeaponLeft and WeaponRight. Those machines list reload. NoAmmoDecisions.ToReload can accept a supplied request, while HeavyWeapon still lacks that destination.'),
      dict(title='Seven real slots on other vehicles',detail=f"{n['fullParameterLists']} vehicle templates carry the same nine slot IDs. {n['completeLocalSlots']} have one physical match per slot. All seven missing Caliburn IDs occur on other templates with actual stock weapon requests. None is selected by its {n['caliburnRecords']} Caliburn records.")]
    oda=next(r for r in wrapper['actions'] if r['name']=='OdaBoss.SprintToTargetLos')
    ex=[dict(title=oda['name'],detail=f"The override is at flat byte {oda['fields']['animationWrapperOverrides']['at']:,}. The script reads the list in function {script['setter']['id']:,}. The main entity pairs the relaxed set with this name.",id=oda['id']),
        dict(title='The reload threshold is strict',detail='Under the supplied observations the exact stored delay fails. At 0.31 seconds it passes. A quick melee request blocks even a simultaneous ranged attack. Missing inputs stay unknown.'),
        dict(title='A physical slot control',detail=f"{vehicle['missing'][0]['example']['record']['name']} selects the left B weapon. Its local package has the matching physical slot. The Caliburn parameter lacks that local match.")]
    return dict(counts=counts,summary=title,findings=findings,examples=ex,wrappers=wrapper,states=player,caliburn=vehicle)


def build(verify):
    data,digest=loaded()
    output=dict(generation=data['generation'],version=VERSION,selectionSha=digest,catalogs={})
    with ExitStack() as stack:
        db,st,a=[stack.enter_context(closing(open_readonly(p))) for p in (DB,STATES,AUDIT)]
        pins=dict(st.execute('SELECT * FROM metadata'))
        for index in (a,db):
            meta=dict(index.execute('SELECT * FROM metadata'))
            check(pins['generation']==data['generation']==meta['generation'] and all(meta[k]==pins[k] for k in ROOTS),'Input drift')
        for cat,root in ROOTS.items():
            c=data['catalogs'][cat]
            check(pins[cat]==c['snapshot'] and current(HOME,cat).stem==cat+'-'+pins[cat],'Snapshot changed')
            raw=(root/'r6/cache/final.redscripts').read_bytes()
            ss=sha256(raw).hexdigest()
            sc=Script(raw)
            methods=sc.wrapper()
            methods['glpReaders']=[sc.trace('RPGManager','ApplyGLPArray'),sc.trace('ScriptedPuppet','SetAnimWrappersOnItem','ItemObject')]
            priority=census(data,cat)
            editions={}
            for s,ed,file,sha in db.execute('SELECT s,edition,file,sha FROM source WHERE cat=? ORDER BY s',(cat,)):
                check(tuple(st.execute('SELECT cat,edition,sha,script FROM source WHERE s=?',(s,)).fetchone())==(cat,ed,sha,ss),'State source drift')
                check(sha256((root/'r6/cache'/file).read_bytes()).hexdigest()==sha,'Cache changed')
                obj=results(priority,wrappers(db,c,s),state_ledger(st,a,db,s,sc),vehicle_slots(db,cat,s),methods)
                editions[ed]=dict(sha=sha,**obj)
                print(cat,ed,obj['counts'],flush=True)
            output['catalogs'][cat]=dict(snapshot=pins[cat],scriptSha=ss,editions=editions,methods=methods,priority=priority,
                                          **{k:editions['ep1'][k] for k in ('counts','summary','findings','examples')})
    if verify:
        check(json.loads(REPORT.read_bytes())==output,'Animation repair report drift')
    else:
        stage=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        stage.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        stage.replace(REPORT)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--catalog',choices=sorted(ROOTS),default='stock251')
    parser.add_argument('--motion',help='Exact rival motion name on one or more source rigs')
    args=parser.parse_args()
    if args.motion is not None:
        if not args.motion or len(args.motion)>256 or args.check:parser.error('Provide a motion name alone with an optional catalog')
        data,sha=loaded()
        cat=args.catalog
        snapshot=data['catalogs'][cat]['snapshot']
        check(current(HOME,cat).stem==cat+'-'+snapshot,'Stale animation catalog')
        print(json.dumps(dict(catalog=cat,snapshot=snapshot,generation=data['generation'],selectionSha=sha,
                              motion=args.motion,groups=census(data,cat,args.motion)),indent=2))
    else:
        with exclusive(HOME/'structures','repair-animation'):build(args.check)

