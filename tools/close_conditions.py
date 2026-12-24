"""Revisit every condition repair remainder and every single-name AI cooldown check."""
import argparse
from collections import Counter,defaultdict
from contextlib import closing,ExitStack
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,exclusive,open_readonly
from edgedb.gameplay import identifier
from edgedb.p4_conditions import DB,_source,_visit,search
from edgedb.p4_conditions_spatial import attach,values
from edgedb.p4_conditions_decisions import attach_decisions
from edgedb.p4_conditions_predicates import attach_predicates
from edgedb.p4_conditions_repair import attach_repair
from edgedb.p4_conditions_close import CLOSE,VERSION,search_close
from tools.repair_conditions import REPORT as PRIOR,ROOTS,EQUIPMENT,require,Scripts
from tools.p4_scripts_reader import uint
from tools.p4_loot import record

REPORT=ROOT/'planning/close-conditions.json'
DDL="""
CREATE TABLE source(s integer primary key,cat text,edition text,generation text,snapshot text,
                    sha text,scriptSha text,version text,unique(cat,edition));
CREATE TABLE review(s integer,k integer,finalMode text,state text,inbound integer,payload text,primary key(s,k)) without rowid;
"""
GUARD='HitReactionComponent.StartGuardBreakCooldown'
COVER='AISubActionCover_Record_Implementation.SetDesiredCover'
PARRY='MeleeHitAnimEventExecutor.Process'


class Audit(Scripts):
    def member(self,owner,name,contains=''):
        selected=[x for x in self.methods[(owner,name)] if contains in x.name]
        if not contains and len(selected)>1:selected=[x for x in selected if x.name==name]
        require(len(selected)==1,'Missing method '+owner+'.'+name)
        return selected[0]

    def symbol(self,owner,name,contains=''):
        f=self.member(owner,name,contains)
        return dict(id=f.id,owner=owner,method=f.name,at=f.at,body=f.body,end=f.end,native=bool(f.flags&16),signature=f.signature)

    def operands(self,owner,name,contains=''):
        from struct import unpack_from
        b=self.b
        _,_,ops=self.trace(owner,name,contains)
        symbols=[]
        for op,at,pc in ops:
            step=dict(at=at,pc=pc,op=op)
            if op in (24,25,26,36,15):
                ref=b.symbols[uint(b.data,at+(5 if op in (36,15) else 1))]
                step.update(name=ref.name.split(';')[0],owner=b.symbols[ref.parent].name,symbol=ref.id)
            elif op==14:step['name']=b.names[uint(b.data,at+1)]
            elif op==16:step['name']=b.strings[uint(b.data,at+1)]
            elif op==17:step['name']=b.tweaks[uint(b.data,at+1)]
            elif op==12:step['value']=unpack_from('<f',b.data,at+1)[0]
            elif op==32:step['skip']=pc+3+unpack_from('<h',b.data,at+1)[0]
            else:continue
            symbols.append(step)
        return symbols

    def evidence(self):
        checks=[('VehicleObject','HasNavPathToTarget'),('BreachFinderComponent','CanTrackedBreachBeKilledByDamage'),
                ('AIScriptUtils','CheckCooldownConditions'),('ICooldownSystem','GetCIDByOwnerAndName'),('ICooldownSystem','DoesCooldownExist')]
        watched={self.member(owner,method).id:self.symbol(owner,method) for owner,method in checks}
        for entry in watched.values():
            require(entry['native'] and not entry['body'],'Changed native interface')
            entry.update(directCalls=[],virtualNameHits=[])
        names={v['method']:v for v in watched.values()}
        b=self.b
        self.literalNames=defaultdict(list)
        self.literalRecords=defaultdict(list)
        self.literals=set(b.names)|set(b.strings)|set(b.tweaks)
        for f,ops in b.bodies():
            for op,at,pc in ops:
                if op==36:
                    target=uint(b.data,at+5)
                    if target in watched:watched[target]['directCalls'].append(dict(id=f.id,owner=b.symbols[f.parent].name,method=f.name,at=at))
                if op==37:
                    name=b.names[uint(b.data,at+5)]
                    if name in names:names[name]['virtualNameHits'].append(dict(id=f.id,at=at))
                if op==14:
                    token=b.names[uint(b.data,at+1)]
                    if token in ('ShootingSpotSelection','GuardBreak','DodgeCooldown','ParryStateCooldown','WaitForItemSpawnCooldown'):
                        self.literalNames[token].append(dict(id=f.id,method=f.name,at=at))
                if op==17:self.literalRecords[b.tweaks[uint(b.data,at+1)]].append(dict(id=f.id,method=f.name,at=at))
        require(not names['CheckCooldownConditions']['directCalls'] and not names['CheckCooldownConditions']['virtualNameHits'],'Native selector now has script references')
        for owner,name,overload,target in [('AICondition','Check','AIAssignedVehicleCanReachTargetCond_Record','HasNavPathToTarget'),
                                           ('TargetBreachCanGetKilledByDamagePrereqCondition','Evaluate','','CanTrackedBreachBeKilledByDamage')]:
            require(any(r['id']==self.member(owner,name,overload).id for r in names[target]['directCalls']),'Missing native query caller')
        methods=[]
        for owner,name in [('AIActionHelper','IsCooldownActive'),('GameObject','IsCooldownActive'),('AIActionHelper','StartCooldown'),
                           ('HitReactionComponent','StartGuardBreakCooldown'),('AISubActionCover_Record_Implementation','EvaluateShootingSpot'),
                           ('AITweakParams','GetFloatFromTweak')]:
            overload='GameObjectCNameFloat' if name=='StartCooldown' else ''
            methods.append(dict(self.symbol(owner,name,overload),operands=self.operands(owner,name,overload)))
        results={}
        for path,term,want in [(COVER,'ShootingSpotSelection',600.),(PARRY,'ParryStateCooldown',2.)]:
            owner,name=path.split('.')
            ops=self.operands(owner,name)
            found=[i for i,t in enumerate(ops) if t.get('name')==term and ops[i-2].get('name')=='StartCooldown']
            require(len(found)==1 and ops[found[0]+1].get('value')==want,'Unexpected literal registration')
            i=found[0]
            require(ops[i-2]['symbol']==self.member('AIActionHelper','StartCooldown','GameObjectCNameFloat').id,'Unexpected cooldown overload')
            results[term]=dict(method=path,duration=want,body=self.symbol(owner,name),arguments=ops[i-2:i+2])
        cover=self.operands('AISubActionCover_Record_Implementation','EvaluateShootingSpot')
        require([r['value'] for r in cover if 'value' in r]==[1.5] and 'OperatorLess' in [r.get('name') for r in cover],'Changed vertical threshold')
        guard=self.operands('HitReactionComponent','StartGuardBreakCooldown')
        require([r['name'] for r in guard if r['op']==14]==['GuardBreak','DodgeCooldown','DodgeHitCooldown'] and
                sum(r.get('name')=='Register' for r in guard)==3,'Different guard-break registration')
        ops=self.operands('HitReactionComponent','GetDBParameters')
        fields=[ops[i:i+4] for i,r in enumerate(ops) if r.get('name')=='m_guardBreakImpulseReset']
        require([x[3]['name'] for x in fields]==['blockResetCooldown','tier2BlockCooldownModifier','tier3BlockCooldownModifier','bossBlockCooldownModifier']
                and all(x[1]['name']=='GetFloatFromTweak' and x[2]['name']=='AIGeneralSettings' for x in fields),'Changed guard-break operands')
        self.settings=fields
        self.registrations=results
        return dict(native=list(watched.values()),methods=methods,constants=dict(self.literalNames),
                    guardParameters=dict(self.symbol('HitReactionComponent','GetDBParameters'),operands=[r for r in ops if 3934<=r['pc']<4975]))


def settings(db,rec,s,script):
    data={}
    for args in script.settings:
        suffix=args[3]['name']
        name='AIGeneralSettings.'+suffix
        k=identifier(name)
        field=rec.execute('SELECT at,g,i,field FROM directory WHERE s=? AND k=?',(s,k)).fetchone()
        require(field and field['field']==name,'Unknown guard-break setting')
        value=db.execute('SELECT at,v FROM datum WHERE s=? AND g=? AND i=?',(s,field['g'],field['i'])).fetchone()
        data[suffix]=dict(key=str(k),name=name,at=field['at'],valueAt=value['at'],value=json.loads(value['v']),scriptAt=args[3]['at'])
    return data


def review(r,db,s,script,params,presets,rec):
    h=r['handler']
    f=values(r['fields'])
    ctx=dict(methods=[],literalUses=script.literalRecords.get(r['name'],[]),classDeclared=h in script.b.classes)
    def observe(owner,method,contains=''):
        ctx['methods'].append(script.symbol(owner,method,contains))
    def done(state,mode,reason,required):
        return dict(r,state=state,mode=mode,reason=reason,required=required,inspection=ctx)
    require(len(r['callers'])==r['inbound'],'Incomplete inbound sample')
    for edge in r['callers']:
        parent=record(db,s,int(edge['id']),{edge['field']})
        value=parent['fields'][edge['field']]['value']
        key=value[edge['index']] if isinstance(value,list) else value
        require(key==r['id'],'Broken edge')
        edge.update(name=parent['name'],kind=parent['kind'],flat=parent['fields'][edge['field']]['flat'])
    if h=='AICooldownCond':
        ctx['readers']=['AIActionHelper.IsCooldownActive','GameObject.IsCooldownActive','ICooldownSystem.GetCIDByOwnerAndName','ICooldownSystem.DoesCooldownExist']
        timer=r['timer']
        if timer in ('GuardBreak','DodgeCooldown'):ctx['scriptRegistration']=dict(method=GUARD,settings=params)
        if timer in script.registrations:ctx['scriptRegistration']=script.registrations[timer]
        ctx['positiveDefinitions']=[d['id'] for d in r['evidence']['definitions'] if d['duration']>0]
        return done('timer',r['mode'],'Name lookup and selector polarity have distinct evidence.',
                    'Supply cooldownSystem owner, hasScriptContext, present, byName and exists. The policy for the final selector remains explicit.')
    if h=='AIAssignedVehicleCanReachTargetCond':
        observe('AICondition','Check','AIAssignedVehicleCanReachTargetCond_Record')
        observe('VehicleObject','HasNavPathToTarget')
        return done('native','navigationCall','The script passes duration and inversion to the native query and returns the resulting boolean.',
                    'Supply actors.AssignedVehicle and CombatTarget with present and id, wheeled on the vehicle, plus a matching VehicleObject.HasNavPathToTarget observation.')
    if h=='NPCIsAggressive':
        observe('NPCIsAggressivePrereq','Initialize')
        observe('NPCIsAggressivePrereq','IsFulfilled')
        observe('ScriptedPuppet','IsAggressive')
        observe('ReactionManagerComponent','GetReactionPreset')
        ctx['presets']=presets
        return done('observed','aggressionBinding','The similarly named class calls ScriptedPuppet.IsAggressive. The stock class alias remains unverified.',
                    'Supply binding.NPCIsAggressive=NPCIsAggressivePrereq, actor.puppet, statusEffects, reactionComponent, reactionPreset and subsequent reaction state as needed.')
    if h=='UICondition':
        for owner in ('inkIGameController','WardrobeUIGameController','gameuiInventoryGameController'):observe(owner,'ReadUICondition')
        ctx['conditions']=script.enum('gamedataUICondition')['members']
        require(not f['isCustom'] and f['enumName']=='Visible' and len(set(ctx['conditions'].values()))==len(ctx['conditions']),'Unexpected visible selector')
        return done('observed','visibleCallback','All three compiled callback implementations return false for Visible. No automatic invocation for a non-custom condition is established.',
                    'Supply ui.method=ReadUICondition and ui.controller as an explicit callback invocation only.')
    if h=='StatPoolPrereq':
        for method in ('Initialize','GetObject','GetStatsObjectID','CompareValues','IsFulfilled'):observe(h,method)
        observe('','ProcessCompare')
        observe('RPGManager','CalculateStatModifiers')
        observe('StatPoolsSystem','GetStatPoolValue')
        ctx['operators']=script.enum('EComparisonType')['members']
        require(f['valueToCheck']==[] and f['comparePercentage'] and f['objectToCheck']=='None','Stat pool operands changed')
        return done('observed','emptyPool','The initializer chooses the owner unless the object is Weapon. The empty modifier calculation requires a native input.',
                    'Supply pool.owner, pool.emptyModifiersResult, pool.percent by numeric code, and nameLookup for None on gamedataStatPoolType and EComparisonType.')
    if h=='HitPrereqCondition' and f['type']=='Prereqs.TargetBreachCanGetKilledByDamage':
        observe('TargetBreachCanGetKilledByDamagePrereqCondition','Evaluate')
        observe('BaseHitPrereqCondition','CheckOnlyOncePerShot')
        observe('BreachFinderComponent','CanTrackedBreachBeKilledByDamage')
        require(not f['onlyOncePerShot'] and not f['invert'],'Changed breach flags')
        return done('native','breachCall','The script forwards computed Health damage and remembers a successful target.',
                    'Supply hit.targetPresent, sameAsLastTarget, playerInstigator, breachFinderPresent, breachFinderOwner and computedHealthDamage plus a matching BreachFinderComponent observation.')
    if h in ('HitPrereqCondition','ArmsCWInSlotPrereq'):
        if h=='ArmsCWInSlotPrereq':
            mode,owner,accessor='armSlots',h,'CheckType_Record.Type'
            for method in ('Initialize','EvaluateAll','EvaluateTag','EvaluateType'):observe(owner,method)
            ctx['itemTypes']=script.enum('gamedataItemType')['members']
            observe('ItemType_Record','Type')
            required='validArmItems with tags or itemType. The Type case also requires zeroLookup for ItemType_Record.Type.'
        else:
            t=f['type'].removeprefix('Prereqs.')
            mode,owner,accessor,required={
                'TriggerMode':('triggerType','TriggerModeHitPrereqCondition','TriggerMode_Record.Type','hit.triggerMode.'),
                'StatusEffectPresent':('statusSelector','StatusEffectPresentHitPrereqCondition','CheckType_Record.Type','hit.Target.puppet and statusTags, statusTypeCodes or statusEffectIDs.'),
                'HitIsQuickhackPresentInQueue':('hackQueue','HitIsQuickhackPresentInQueuePrereqCondition','HackCategory_Record.GetID','hit.scriptedPuppet, uploadPresent, queuePresent, uploadActive and queuedHackCategoryIDs including the current action.')
            }[t]
            observe(owner,'SetData')
            require(not f['onlyOncePerShot'] and not f['invert'],'Changed hit filters')
        observe(owner,'Evaluate')
        observe('TweakDBInterface','GetForeignKeyDefault')
        kind=accessor.split('_')[0]
        observe('TweakDBInterface','Get'+kind+'Record')
        if mode!='hackQueue':
            observe(kind+'_Record','Type')
            ctx['members']=script.enum('gamedata'+kind)['members']
        ctx['accessor']=accessor
        return done('observed',mode,'The script reads a zero foreign key. A missing runtime getter result has no assigned default.',
                    'Supply zeroLookup["'+accessor+'"] for the resolved accessor and '+required)
    ctx['bindingNote']='The literal class does not have a declared script implementation. Generic IPrereq execution is insufficient to recover this handler.'
    if r['name']=='BaseStatusEffect.AutoLocomotion_inline3':
        edge,=r['callers']
        observe('ApplyObjectActionEffector','Initialize')
        observe('ApplyObjectActionEffector','ActionOn')
        proof={}
        for prop in ('actionID','probability'):
            flat=identifier(edge['name']+'.'+prop)
            g,i,at=rec.execute('SELECT g,i,at FROM directory WHERE s=? AND k=? AND src=? AND field=?',(s,flat,int(edge['id']),prop)).fetchone()
            raw,where=db.execute('SELECT v,at FROM datum WHERE s=? AND g=? AND i=?',(s,g,i)).fetchone()
            proof[prop]=dict(key=str(flat),at=at,valueAt=where,value=json.loads(raw))
        obj=record(db,s,identifier(proof['actionID']['value']),{'instigatorPrereqs','targetActivePrereqs','costs'})
        require(obj and obj['kind']=='ObjectAction' and obj['name']==proof['actionID']['value'],'Missing effector action')
        proof['action']=obj
        ctx['effector']=proof
    if h=='AIActionTargetPrereq':
        ctx['bindingNote']='ActionTargetPrereq reads an ActionTargetPrereq_Record. The stored IPrereq names AIActionTargetPrereq and supplies no Invert field.'
        observe('ActionTargetPrereq','Initialize')
        observe('ActionTargetPrereq','IsFulfilled')
    return done('open','boundary',r['reason'],r['required'])



def scenarios(row):
    name=row['name']
    mode=row['mode']
    ctx=row['inspection']
    f=values(row['fields'])
    def pair(factory):return [factory(True),factory(False)]
    if mode=='navigationCall':
        def nav(ok):
            return dict(actors=dict(AssignedVehicle=dict(id='42',present=True,wheeled=True),CombatTarget=dict(id='99',present=True)),
                        nativeCalls=[dict(method='VehicleObject.HasNavPathToTarget',receiver='42',
                                          arguments=dict(targetID='99',duration=f['duration'],invert=f['invert']),result=ok)])
        return pair(nav)
    if mode=='breachCall':
        return pair(lambda ok:dict(hit=dict(targetPresent=True,sameAsLastTarget=False,playerInstigator=True,
                                          breachFinderPresent=True,breachFinderOwner='25',computedHealthDamage=54.25),
                            nativeCalls=[dict(method='BreachFinderComponent.CanTrackedBreachBeKilledByDamage',
                                              receiver='25',arguments=dict(damage=54.25),result=ok)]))
    if mode=='aggressionBinding':
        return pair(lambda ok:dict(binding={'NPCIsAggressive':'NPCIsAggressivePrereq'},
                   actor=dict(puppet=True,statusEffects=[],reactionComponent=True,registeredAggressive=False,active=False,
                              reactionPreset='ReactionPresets.Ganger_Passive' if ok else 'ReactionPresets.Civilian_Passive')))
    if mode=='visibleCallback':
        return [dict(ui=dict(controller='WardrobeUIGameController',method='ReadUICondition'))]
    if mode=='emptyPool':
        return pair(lambda ok:dict(nameLookup={'gamedataStatPoolType':{'None':17},'EComparisonType':{'None':0}},
                        pool=dict(owner=True,percent={'17':1 if ok else 0},emptyModifiersResult=0)))
    if mode=='triggerType':
        return pair(lambda ok:dict(zeroLookup={ctx['accessor']:'Burst'},hit=dict(triggerMode='Burst' if ok else 'FullAuto')))
    if mode=='hackQueue':
        return pair(lambda ok:dict(zeroLookup={ctx['accessor']:'100338202321'},hit=dict(scriptedPuppet=True,
                       uploadPresent=True,queuePresent=True,uploadActive=True,
                       queuedHackCategoryIDs=['94182187443','100338202321'] if ok else ['94182187443'])))
    if mode=='statusSelector':
        return pair(lambda ok:dict(zeroLookup={ctx['accessor']:'Type'},nameLookup={'gamedataStatusEffectType':{'None':10}},
                         hit=dict(Target=dict(puppet=True,statusTypeCodes=[10] if ok else []))))
    if mode=='armSlots':
        return pair(lambda ok:dict(zeroLookup={ctx['accessor']:'Type','ItemType_Record.Type':'Cyb_MantisBlades'},
                       validArmItems=[dict(itemType='Cyb_MantisBlades' if ok else 'Cyb_StrongArms')]))
    raise ValueError('Unreviewed scenario '+name)


def timer_input(name,active):
    return dict(cooldownSystem=dict(owner='270',hasScriptContext=True,present=True,byName={name:51},exists={'51':active}))


def study(db,s,ledger):
    def run(row,sc):
        return dict(_visit(db,s,row['id'],sc,(),[512],True,True,True,True,True),scenario=sc)
    def slim(out):
        return {k:out[k] for k in ('id','name','scenario','result','reason','timerActivity','shootingSpot',
                                  'scriptWindow','nativeQuery','preset','mode','observations','rememberTarget') if k in out}
    population=Counter(r['state'] for r in ledger)
    cases=[]
    checks=[]
    names=set()
    gaps=[]
    reasons=defaultdict(list)
    metrics=Counter()
    for row in ledger:
        k=row['name']
        empty=run(row,{})
        require(empty['result']=='unknown' and empty['mode']==row['mode'],'Unexpected empty result for '+k)
        state=row['state']
        ctx=row['inspection']
        if state=='open':
            reasons[row['reason']].append(row['id'])
            gaps.append(row)
            if row['inbound'] and row['handler']=='gameHasDialogVisualizerVisiblePrereq':
                parent,=row['callers']
                sc=dict(visionMode='Default',isDeviceControlled=False)
                for tier,want in [(2,'unknown'),(3,'false')]:
                    out=run(parent,dict(sc,gameTier=tier))
                    require(out['result']==want,'Changed visualizer parent')
                    checks.append(slim(out))
                    metrics['callerControls']+=1
            if 'effector' in ctx:
                for paid in (True,False):
                    out=run(row,dict(effectorCallback=dict(called=True,triggered=False,randomUnit=1,canPayCost=paid)))
                    require(out['result']=='unknown' and out['downstream']['processRequest']==str(paid).lower(),'Changed action call')
                    checks.append(dict(slim(out),downstream=out['downstream']))
                    metrics['callerControls']+=1
        elif state=='timer':
            name=row['timer']
            names.add(name)
            metrics['directTimerCallers']+=row['inbound']
            metrics['positiveDefinition']+=bool(ctx['positiveDefinitions'])
            metrics['scriptRegistration']+='scriptRegistration' in ctx
            metrics['withDurationSource']+=bool(ctx['positiveDefinitions'] or 'scriptRegistration' in ctx)
            metrics['timerNoCallers']+=not row['inbound']
            for active in (True,False):
                sc=timer_input(name,active)
                sc['shootingSpot']=dict(coverZ=101.4,targetZ=100.)
                out=run(row,sc)
                require(out['result']=='unknown' and out['timerActivity']['result']==str(active).lower(),'A timer observation inferred a policy')
                metrics['timerControls']+=1
                if name=='ShootingSpotSelection':
                    require(out['shootingSpot']['result']==str(not active).lower(),'Shooting spot comparison changed')
                    checks.append(slim(out))
                for policy in ('active','ready'):
                    case=run(row,dict(sc,cooldowns={name:dict(policy=policy)}))
                    want=(active==(policy=='active'))!=row['inverted']
                    require(case['result']==str(want).lower(),'Policy inversion drift')
                    metrics['timerControls']+=1
                    if k=='Condition.ReloadCooldown' and active:checks.append(slim(case))
            if 'scriptRegistration' in ctx:
                method=ctx['scriptRegistration']['method']
                trials=[(False,False,5),(True,False,4),(True,True,3)] if method==GUARD else [(False,False,600 if method==COVER else 2)]
                for tier,boss,duration in trials:
                    for late in (False,True):
                        event=dict(accepted=True,startedAt=10,now=10+duration-(0 if late else .01),source=method,
                                   tier1=False,tier2=False,tier3=tier,boss=boss,maxTac=False)
                        out=run(row,dict(scriptTimers={name:event}))
                        require(out['result']=='unknown' and out['scriptWindow']['active']==(not late) and
                                out['scriptWindow']['duration']==duration,'Incorrect script window')
                        metrics['windowControls']+=1
                        if name=='GuardBreak' or method!=GUARD:checks.append(slim(out))
        else:
            events=scenarios(row)
            rows=[run(row,x) for x in events]
            answers=['true','false'] if len(rows)==2 else ['false']
            require([x['result'] for x in rows]==answers,'Rule failure '+k+' '+str([slim(x) for x in rows]))
            proof=dict(title=k,detail=rows[0]['reason'],**slim(rows[0]),absent=slim(empty))
            if len(rows)>1:proof['alternative']=slim(rows[1])
            cases.append(proof)
            metrics['controls']+=len(rows)+1
    metrics.update(previousBoundary=len(ledger)-population['timer'],newlyModelled=population['native']+population['observed'],
                   remainingBoundary=len(gaps),linkedResidual=sum(bool(x['inbound']) for x in gaps),
                   noIndexedCaller=sum(not x['inbound'] for x in gaps),native=population['native'],observed=population['observed'],
                   timer=population['timer'],timerNames=len(names),unverifiedSelector=population['timer'],emptyChecks=len(ledger))
    require(metrics['previousBoundary']==metrics['newlyModelled']+len(gaps),'Incomplete closure')
    title=f"{metrics['newlyModelled']} of {metrics['previousBoundary']} previous gaps now have conditional checks. {len(gaps)} remain open, {metrics['linkedResidual']} with direct callers. {metrics['withDurationSource']} of {metrics['timer']} timers have a possible duration source."
    findings=[
      dict(title='Vehicle and breach queries have exact arguments',detail='The vehicle call already includes inversion and the authored duration. The breach caller uses the computed Health damage. Both checks require observations for that precise call in the supplied scenario.'),
      dict(title='A passive label can be aggressive',detail='The Ganger_Passive preset stores isAggressive=true. Civilian_Passive stores false. The two aggression checks require the caller to establish the NPCIsAggressivePrereq binding first.'),
      dict(title='A negative duration does not rule out another registration',detail='The guard-break handler starts GuardBreak and DodgeCooldown. It reads a base of 5 seconds and subtracts a second each for tier 3 and for boss or MaxTac. A separate melee call sets ParryStateCooldown to 2 seconds.'),
      dict(title='Cover height uses a signed difference',detail='SetDesiredCover can start ShootingSpotSelection for 600 seconds. EvaluateShootingSpot rejects an active timer below a 1.5 metre cover minus target height difference. Equality passes.'),
      dict(title='Timer activity is separate from selection',detail=f"All {metrics['timer']} checks now accept owner and name lookups plus existence by returned ID. Their {len(names)} names still lack a verified native selector polarity. WaitForItemSpawnCooldown lacks a positive definition or confirmed literal registration."),
      dict(title='Three linked handlers stay open',detail='Both dialog visibility parent groups fail at tier 3 regardless of the unknown child. AutoLocomotion leads to DeviceAction.ToggleStateClassHack with a probability of 1. Its cost check still gates the downstream action.')]
    return dict(counts=dict(metrics),summary=title,findings=findings,examples=cases,
                timerExamples=[x for x in checks if x['mode']=='AICooldownCond'],callerExamples=[x for x in checks if x['mode']!='AICooldownCond'],residualLedger=gaps,
                remainingIds=dict(reasons),remainingReasons={k:len(v) for k,v in reasons.items()})


def publish(stage,verify):
    previous=json.loads(PRIOR.read_bytes())
    report=dict(version=VERSION,generation=previous['generation'],catalogs={})
    with ExitStack() as stack:
        idx,src,rec=[stack.enter_context(closing(open_readonly(p))) for p in (DB,EQUIPMENT,HOME/'structures/p4-records.sqlite')]
        out=stack.enter_context(closing(sqlite3.connect(stage)))
        out.executescript(DDL)
        for s,cat,ed,file,sha,ss,_ in idx.execute('SELECT * FROM source ORDER BY s'):
            old=previous['catalogs'][cat]
            prior=old['editions'][ed]
            folder=ROOTS[cat]/'r6/cache'
            require(sha==sha256((folder/file).read_bytes()).hexdigest()==prior['sha'],'Cache changed')
            require(tuple(rec.execute('SELECT cat,edition,sha,script FROM source WHERE s=?',(s,)).fetchone())==(cat,ed,sha,ss),'Record snapshot mismatch')
            with closing(open_readonly(DB)) as db:
                sid,pins=_source(db,cat,ed)
                require(sid==s and pins['generation']==report['generation'] and pins['snapshot']==old['snapshot'] and ss==old['scriptSha'],'Repair changed')
                require(all(func(db,s,pins) for func in (attach,attach_decisions,attach_predicates,attach_repair)),'Missing prior review')
                if cat not in report['catalogs']:
                    raw=(folder/'final.redscripts').read_bytes()
                    require(sha256(raw).hexdigest()==ss,'Changed bundle')
                    script=Audit(raw)
                    report['catalogs'][cat]=dict(snapshot=pins['snapshot'],scriptSha=ss,script=script.evidence(),editions={})
                presets={}
                for k, in src.execute("SELECT k FROM definition WHERE s=? AND kind IN ('ReactionPreset','ReactionPresetCorpo','ReactionPresetCivilian','ReactionPresetGanger','ReactionPresetPolice','ReactionPresetMechanical','ReactionPresetNoReaction') ORDER BY k",(s,)):
                    p=record(src,s,k,{'isAggressive'})
                    presets[p['name']]=dict(id=p['id'],name=p['name'],**p['fields']['isAggressive'])
                params=settings(src,rec,s,script)
                previousRows=[json.loads(t[0]) for t in db.execute("SELECT payload FROM repair.review WHERE s=? AND state IN ('open','timer') ORDER BY k",(s,))]
                require({x['id'] for x in previousRows if x['state']=='open'}=={x['id'] for x in prior['residualLedger']},'Wrong residual set')
                ledger=[review(r,src,s,script,params,presets,rec) for r in previousRows]
                out.execute('INSERT INTO source VALUES(?,?,?,?,?,?,?,?)',(s,cat,ed,pins['generation'],pins['snapshot'],sha,ss,VERSION))
                out.executemany('INSERT INTO review VALUES(?,?,?,?,?,?)',((s,int(r['id']),r['mode'] if r['state'] in ('native','observed') else None,
                                r['state'],r['inbound'],json.dumps(r,ensure_ascii=False)) for r in ledger))
                out.commit()
                db.execute('ATTACH DATABASE ? AS closure',(stage.resolve().as_uri()+'?mode=ro',))
                block=dict(sha=sha,settings=params,**study(db,s,ledger))
                report['catalogs'][cat]['editions'][ed]=block
                print(cat,ed,block['counts'],flush=True)
        require(out.execute('PRAGMA quick_check').fetchone()[0]=='ok','Index integrity failure')
        if verify:
            with closing(open_readonly(CLOSE)) as existing:
                for query in ('SELECT * FROM source ORDER BY s','SELECT * FROM review ORDER BY s,k'):
                    require(list(map(tuple,existing.execute(query)))==list(out.execute(query)),'Closure index drift')
    if not verify:stage.replace(CLOSE)
    for cat,info in report['catalogs'].items():
        for ed,row in info['editions'].items():
            require(search(cat,ed,'boundary')['total']==row['counts']['remainingBoundary'],'Current search mismatch')
            require(search_close(cat,ed,kind='linked')['total']==row['counts']['linkedResidual'],'Linked evidence drift')
        info.update({k:info['editions']['ep1'][k] for k in ('counts','summary','findings','examples')})
    if verify:
        require(json.loads(REPORT.read_bytes())==report,'Closure report drift')
    else:
        temp=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        temp.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
        temp.replace(REPORT)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    stage=CLOSE.with_suffix('.'+uuid4().hex+'.tmp')
    with exclusive(HOME/'structures','close-conditions'):
        try:publish(stage,parser.parse_args().check)
        finally:stage.unlink(missing_ok=True)

