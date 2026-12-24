"""Offline condition follow-up. Compare compiled operands, explicit enum observations and stock fields."""
import argparse
from collections import Counter,defaultdict
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,open_readonly,exclusive
from edgedb.p4_conditions import DB,_source,_visit,search
from edgedb.p4_conditions_spatial import attach,values
from edgedb.p4_conditions_decisions import attach_decisions
from edgedb.p4_conditions_predicates import attach_predicates
from edgedb.p4_conditions_repair import (REPAIR,VERSION,search_repair,ENUM_ACTORS,ENUM_HITS,
                                            SIMPLE_HIT,EMPTY_SWITCH,EMPTY_ACTOR,VEHICLE,RAW_IDS)
from tools.p4_predicates import REPORT as PRIOR,ROOTS,EQUIPMENT,require,record
from tools.p4_scripts_reader import Bundle,code,uint

REPORT=ROOT/'planning/repair-conditions.json'
DDL="""
CREATE TABLE source(s integer primary key,cat text,edition text,generation text,snapshot text,
                    sha text,scriptSha text,version text,unique(cat,edition));
CREATE TABLE review(s integer,k integer,fixMode text,state text,inbound integer,payload text,primary key(s,k)) without rowid;
"""
CALLBACKS={
 'RandomChancePrereq':('OnApplied','randomUnit from 0 through 1. The draw must be strictly above 0.5.'),
 'SetChancePrereq':('OnApplied','randomUnit from 0 through 1. The draw must be strictly below the stored threshold.'),
 'OnOffPrereq':('OnApplied','lifecycleEvent of OnApplied or OnUnregister.'),
 'TemporalPrereq':('Initialize','timer.callbackDelivered=true and timer.lapsedTime at the delivered callback. Delivery is not predicted.'),
 'WeaponShootPrereq':('Evaluate','weaponEvents starting with weaponChanged or reload followed by shoot, stateUpdate or another reset.'),
 'PlayerCombatStateTimePrereq':('Evaluate','combatStateTime as observed on the player perk data blackboard.'),
 'ItemSlotsFilledPrereq':('CheckEquipAreaSlots','isPlayer at the slot check. A valid player contributes zero occupied and zero total slots for this empty list.'),
 'ObjectActionPrereq':('CheckPrereqs','call=RPGManager.CheckPrereqs to test the empty group only. Actual dispatch remains unobserved.')
}
HIT_INIT={'AttackSubType':'AttackSubtype','WeaponHasTag':'WeaponSourceHasTag'}
HIT_ENUMS={'AttackType':'gamedataAttackType','AttackSubType':'gamedataAttackSubtype','WeaponEvolution':'gamedataWeaponEvolution',
           'TargetNPCRarity':'gamedataNPCRarity','TargetNPCType':'gamedataNPCType','WeaponItemType':'gamedataItemType',
           'DamageType':'gamedataDamageType','DamageOverTimeType':'gamedataStatusEffectType','HitFlag':'hitFlag',
           'DistanceCovered':'EComparisonType'}


class Scripts:
    def __init__(self,raw):
        self.b=Bundle(raw)
        self.methods=defaultdict(list)
        self.enums=defaultdict(dict)
        for x in self.b.symbols:
            owner=self.b.symbols[x.parent].name
            if x.tag==2:
                require(x.end-x.at==8,'Unexpected enumerator width')
                self.enums[owner][x.name]=int.from_bytes(raw[x.at:x.end],'little',signed=True)
            if x.tag==5:
                self.methods[(owner,x.name.partition(';')[0])].append(x)

    def trace(self,owner,method,contains=''):
        selected=[x for x in self.methods[(owner,method)] if contains in x.name]
        require(len(selected)==1,f'No unique script method {owner}.{method} {contains}')
        f=selected[0]
        b=self.b
        summary=dict(id=f.id,owner=owner,method=f.name,at=f.at,body=f.body,end=f.end,native=bool(f.flags&16))
        if not f.body:
            return summary,[],[]
        ops=code(b.data,f.body,f.end,uint(b.data,f.body-4))
        strings=[b.strings[uint(b.data,at+1)] for op,at,pc in ops if op==16]
        return summary,strings,ops

    def enum(self,key):
        require(bool(self.enums[key]),'Missing enum '+key)
        return dict(enum=key,members=self.enums[key])

    def ancestor(self,owner,method):
        path=[]
        while owner:
            path.append(owner)
            if self.methods.get((owner,method)):
                return path,self.trace(owner,method)[0]
            owner=self.b.symbols[self.b.symbols[self.b.classes[owner]].base].name
        raise ValueError('Missing method lineage')


def inspect(row,src,s,scripts):
    ctx=dict(symbols=[])
    h=row['handler']
    f=values(row['fields'])
    def trace(owner,name,contains=''):
        method,text,ops=scripts.trace(owner,name,contains)
        ctx['symbols'].append(method)
        return text,ops
    def assign(mode,reason,required,observed=False):
        return dict(mode=mode,state='observed' if observed else 'modelled',reason=reason,required=required,evidence=ctx)
    def conversion(key,path):
        entry=scripts.enum(key)
        ctx['conversion']=entry
        exact='' in entry['members']
        reason='An empty member is declared in the compiled enum.' if exact else 'No named enum member matches the empty string. A conversion observation is required.'
        details=f'Supply {path}.'
        if not exact:
            details+=f' Include the signed integer returned for the empty string in enumConversions.{key}[""].'
        return assign('enumComparison',reason,details,not exact)

    if h in VEHICLE:
        trace(h,'Initialize')
        trace(h,'IsFulfilled')
        require(f['slotname']=='None' and not f['isCheckInverted'],'Unexpected vehicle selector')
        return assign('vehicleSlot','The handler reads the stored None slot. No seat or door is chosen for the caller.',
                      'Supply vehicleSlot.playerPresent, vehicleSlot.vehiclePresent and vehicleSlot.None.'+VEHICLE[h])
    if h in RAW_IDS:
        trace(h,'Initialize')
        trace(h,'IsFulfilled')
        if h=='PlayerDoesntHaveRecipePrereq':
            trace('CraftingSystem','IsRecipeKnown')
        return assign('rawRecord','The script creates an ID from the empty string. Its runtime result must be supplied.',
                      'Supply createdId as a raw decimal string from Create(empty) and '+RAW_IDS[h],True)
    if h in ('NPCRecordHasVisualTag','EntityHasVisualTag'):
        trace(h,'Initialize')
        trace(h,'IsFulfilled')
        return assign('rawVisualTag','The script converts the stored string to CName and compares the tag test to hasTag.',
                      'Supply emptyStringToName and visualTags as resolved names on the selected entity or puppet record.',True)
    if h=='RarityOfEquippedConsumableItemPrereq':
        trace(h,'Initialize')
        trace(h,'IsFulfilled')
        trace('RPGManager','ConvertQualityToCombinedValue')
        ctx['quality']=scripts.enum('gamedataQuality')
        return assign('firstItemQuality','The handler compares the first returned item to CommonPlus after converting quality to combined value.',
                      'Supply consumablesByTag.None as an ordered list of quality names. An empty list leaves the result unknown.')
    if h=='PlayerStateMachinePrereq':
        for method in ('GetStateMachineEnum','Initialize','IsFulfilled','Evaluate','GetCurrentPSMStateIndex'):
            trace(h,method)
        return assign('baseState','The base state reader returns zero. Both enum name and input string are empty.',
                      'Supply blackboardPresent and the actual enumConversions[""][""] value.',True)
    if h=='ChargedItemsPrereq':
        trace(h,'Initialize')
        trace(h,'OnRegister')
        trace(h+'Listener','OnStatPoolValueChanged')
        ctx['item']=scripts.enum('EChargesItem')
        ctx['quantity']=scripts.enum('EChargesAmount')
        return assign('chargePool','The listener compares charges after the selected item cost conversion.',
                      'Supply both empty-string enumConversions, and charges by item with current and maximum in charge units.',True)
    if h=='IsNewPerkBoughtPrereq':
        trace(h,'Initialize')
        trace(h,'IsFulfilled')
        trace('PlayerDevelopmentData','IsNewPerkBought')
        return conversion('gamedataNewPerkType','perkLevels by decimal perk code')
    if h.endswith('PSMPrereq'):
        text,_=trace(h,'GetStateMachineEnum')
        trace('PlayerStateMachinePrereq','Initialize')
        trace('PlayerStateMachinePrereq','Evaluate')
        require(len(text)==1 and f['stateName']=='' and not f['previousState'],'Unexpected PSM registration')
        if h=='UniqueRangedWeaponPSMPrereq':
            trace(h,'GetCorrespondingWeapon')
            ctx['blackboard']='Observed corresponding weapon state'
        else:
            _,ops=trace(h,'GetCurrentPSMStateIndex')
            fields=[scripts.b.symbols[uint(scripts.b.data,at+1)].name for op,at,pc in ops if op==26]
            ctx['blackboard']='.'.join(fields)
        return conversion(text[0],'states.'+h.removesuffix('Prereq'))
    if h.endswith('NPCStatePrereq'):
        text,_=trace(h,'Initialize')
        if h.startswith('Current'):
            trace(h,'IsFulfilled')
        else:
            trace('NPCStatePrereq','Evaluate')
            trace(h,'GetStateToCheck')
        key=next(k for k in text if k.startswith('gamedataNPC'))
        require(f['stateName']=='','Unexpected concrete NPC state')
        return conversion(key,'states.'+h.removesuffix('Prereq'))
    if h in ENUM_ACTORS:
        text,_=trace(h,'Initialize')
        trace(h,'EvaluateCondition' if h in ('NPCHitSourcePrereq','NPCHitReactionTypePrereq') else 'Evaluate' if h=='NPCLocomotionTypePrereq' else 'IsFulfilled')
        key=next(k for k in text if k in scripts.enums)
        return conversion(key,ENUM_ACTORS[h])
    if h=='AIReactionCond':
        _,ops=trace('AICondition','Check','AIReactionCond_Record')
        trace('StimType_Record','Type')
        require(any(op==45 for op,at,pc in ops if 1100<=pc<=1210),'Stimulus mismatch branch changed')
        entry=scripts.enum('gamedataStimType')
        ctx['stimuli']=entry['members']
        ctx['requirements']=[]
        keys=next(p['value'] for p in row['fields'] if p['field']=='stimType')
        for key in keys:
            r=record(src,s,key)
            name=r['enumName']
            require(r['kind']=='StimType' and r['record']=='StimTypes.'+name and name in entry['members'],'Unknown stimulus')
            ctx['requirements'].append(dict(id=key,name=name,ordinal=entry['members'][name],at=r['at']))
        require(len({r['ordinal'] for r in ctx['requirements']})>1,'No conflicting stimulus labels')
        return assign('stimulusLoop','The script rejects a mismatched stimulus inside the loop. Stored names match distinct compiled enum ordinals.',
                      'Supply reaction.stimType from the active or desired reaction. This compares compiled enum values, without running the native accessor.')
    if h=='AIStatusEffectCond':
        trace('AICondition','Check','AIStatusEffectCond_Record')
        require(f['statusEffectType']==f['statusEffect']=='0' and f['gameplayTag']=='None','Unexpected selector')
        return assign('emptySelector','The base cache has no status ID, type or gameplay tag. Each inversion is inside a selector guard.',
                      'Supply actors.Owner.present. No EP1 status is substituted.')
    if h=='AIAssignedVehicleCanReachTargetCond':
        trace('AICondition','Check','AIAssignedVehicleCanReachTargetCond_Record')
        trace('VehicleObject','HasNavPathToTarget')
        ctx['partial']='Missing targets and non-wheeled vehicles have script branches. Wheeled navigation remains native.'
    if h=='UICondition' and f['isCustom']:
        path,method=scripts.ancestor('RipperDocGameController','ReadUICondition')
        _,ops=trace(method['owner'],'ReadUICondition')
        require(method['owner']=='inkIGameController' and [op for op,at,pc in ops][:2]==[39,20],'UI base callback changed')
        ctx['lineage']=path
        return assign('uiOverride','For the supplied Ripperdoc receiver, the inherited compiled ReadUICondition returns false.',
                      'Supply ui.controller=RipperDocGameController and ui.method=ReadUICondition. Actual menu visibility is outside this callback.')
    if h in ('GenericHitPrereq','HitFlagPrereq'):
        text,_=trace('GenericHitPrereq','Initialize')
        trace('GenericHitPrereq','OnRegister')
        require(text==['HitTriggered','gameDamageCallbackType','Process','gameDamagePipelineStage','All','DMGPipelineType'],'Unexpected hit defaults')
        ctx['defaults']=dict(zip(('callbackType','pipelineStage','pipelineType'),text[::2]))
        if h=='HitFlagPrereq':
            trace('HitFlagPrereqState','Evaluate')
            if f['hitFlag']=='':
                trace(h,'Initialize')
                return conversion('hitFlag','hit.flags as integer flag codes and hit.callbackType')
            return assign('registeredHit','The hit flag callback tests the specified flag. The compiled pipeline fallback is All.',
                          'Supply hit.callbackType, hit.pipelineStage and hit.flags.')
        trace('GenericHitPrereqState','Evaluate')
        return assign('registeredHit','Generic evaluation checks nested conditions and the self-inflicted pressure wave exclusion. A standalone attackType is not consumed here.',
                      'Supply hit.callbackType, hit.pipelineStage and hit.selfInflictedPressureWave.')
    if h in ('HitIsMovingPrereq','TargetKilledPrereq','HitStatusEffectPresentPrereq'):
        trace(h,'Initialize')
        trace(h+'State','Evaluate')
        ctx['scope']='callback evaluation only'
        key={'HitIsMovingPrereq':'hit.attackType','TargetKilledPrereq':'hit.Target.kind and hit.Target.wasJustKilledOrDefeated',
             'HitStatusEffectPresentPrereq':'hit.Target.statusTypes for a resolved scripted puppet'}[h]
        if h=='HitIsMovingPrereq':
            trace('GenericHitPrereqState','GetObjectToCheck')
        return assign('callbackOnly','Evaluates an already delivered hit. Registration and delivery are separate.',f'Supply {key}.')
    if h in ('HitAttackSubtypePrereq','AmmoStateHitTriggeredPrereq'):
        text,_=trace(h,'Initialize')
        trace(h+'State','Evaluate')
        key=next(k for k in text if k in scripts.enums)
        return conversion(key,'hit.attackSubtype' if h.startswith('HitAttack') else 'hit.remainingAmmo')
    if h=='HitPrereqCondition':
        t=f['type'].removeprefix('Prereqs.')
        if t=='AmmoState':
            trace('AmmoStateHitPrereqCondition','SetData')
            trace('AmmoStateHitPrereqCondition','Evaluate')
            trace('','ProcessCompare')
            ctx['ammo']=scripts.enum('EMagazineAmmoState')
            require(ctx['ammo']['members'].get('')==0,'Missing ratio selector')
            return conversion('EComparisonType','hit.remainingAmmo and hit.capacity')
        if t=='WeaponSourceHasModWithTag':
            for method in ('SetData','Evaluate','HasRequiredAttachmentMod'):
                trace('weaponSourceHasModWithTagPrereqCondition',method)
            return assign('emptyModTag','An empty required CName returns success before the parts loop.',
                          'Supply hit.attackType to identify a delivered event.')
        owner='WeaponSourceHasTagPrereqCondition' if t=='WeaponHasTag' else HIT_INIT.get(t,t)+'HitPrereqCondition'
        if t in EMPTY_ACTOR|EMPTY_SWITCH|set(SIMPLE_HIT)|set(HIT_ENUMS):
            text,_=trace(owner,'SetData')
            trace(owner,'Evaluate')
            if t in EMPTY_ACTOR|EMPTY_SWITCH:
                if t in EMPTY_ACTOR:
                    trace('BaseHitPrereqCondition','GetObjectToCheck')
                return assign('emptyHitSelector','The stored selector has no matching script case. The handler fails on a delivered hit.',
                              'Supply hit.attackType to identify the delivered event.')
            if t in SIMPLE_HIT:
                key='weaponTags' if t=='WeaponHasTag' else SIMPLE_HIT[t]
                return assign('rawHitOperand','Compare the original zero ID or None CName directly, without substituting an item.',
                              'Supply hit.'+key+' as observed. Use decimal strings for raw IDs.')
            enum=HIT_ENUMS[t]
            require(enum in text,'Unexpected enum binding')
            if t=='DistanceCovered':
                trace('','ProcessCompare')
            path='hit.attackPosition and hit.targetPosition' if t=='DistanceCovered' else 'hit.'+ENUM_HITS[t]
            return conversion(enum,path)
        if t=='TargetBreachCanGetKilledByDamage':
            trace('TargetBreachCanGetKilledByDamagePrereqCondition','Evaluate')
            trace('BreachFinderComponent','CanTrackedBreachBeKilledByDamage')
            ctx['partial']='Duplicate target, non-player instigator or missing breach finder bypass the native damage test.'
    if h in CALLBACKS:
        method,required=CALLBACKS[h]
        trace('RPGManager' if h=='ObjectActionPrereq' else h,method)
        if h=='OnOffPrereq':
            trace(h,'OnUnregister')
        if h=='TemporalPrereq':
            trace(h,'OnRegister')
            trace(h+'State','CallbackRecall')
        if h=='WeaponShootPrereq':
            for name in ('CheckIfPlayerWeaponChanged','OnShoot','OnWeaponStateUpdate'):
                trace(h+'State',name)
        return assign('scriptCallback','The recorded script branch can be tested at the named call or callback.',required)
    if h=='StatPoolChangeOverTimePrereq' and f['timeFrame']==0 and not f['checkGain']:
        trace(h+'State','StatPoolUpdate')
        trace(h+'State','CheckHistory')
        return assign('emptyWindow','The recorded window is zero and the history test is strictly less than the window.',
                      'Supply healthCallback.old/new or, for a None pool, an explicitly delivered poolCallback.old/new loss in percent.')
    if h=='NPCIsAggressive':
        trace(h+'Prereq','IsFulfilled')
        ctx['partial']='A similarly named script exists. Only test it under an explicitly supplied binding.'
    return dict(mode='boundary',state='open',reason=row['reason'],required=row['required'],evidence=ctx)


def collect(db,src,s,scripts,prior):
    for row in prior['residualLedger']:
        k=int(row['id'])
        orig=_visit(db,s,k,{},(),[512],True,True,True)
        require(orig['mode']=='boundary' and orig['fields']==row['fields'] and orig['name']==row['name'],'Original condition drift')
        yield dict(row,**inspect(row,src,s,scripts))
    for row in prior['timerEvidence']['checks']:
        k=int(row['id'])
        orig=_visit(db,s,k,{},(),[512],True,True,True)
        callers=[dict(id=str(key),field=name,index=idx) for key,name,idx in src.execute(
            'SELECT src,field,idx FROM reference INDEXED BY inbound WHERE s=? AND dst=? ORDER BY src,field,idx',(s,k))]
        yield dict(row,mode=orig['mode'],kind=orig['kind'],handler=orig['handler'],state='timer',fields=orig['fields'],
                   inbound=len(callers),callers=callers,reason='Only a nominal interval can be computed after an accepted registration.',
                   evidence=dict(definitions=prior['timerEvidence']['byName'][row['timer']]))


def scenarios(ed):
    def hit(stage,**more):
        return dict(hit=dict(callbackType='HitTriggered',pipelineStage=stage,**more))
    def body(name):
        return dict(states=dict(BodyDisposalPSM=name),enumConversions={'gamePSMDetailedBodyDisposal':{'':0}})
    yield 'Prereqs.HitAttackTypePrereq',hit('PreProcess',selfInflictedPressureWave=False),hit('Process',selfInflictedPressureWave=False)
    yield 'Effectors.TEST3_inline1',hit('PostProcess',flags=['WasDeflected']),hit('PostProcess',flags=[])
    yield 'Takedown.GeneralStateChecks_inline3',body('Dispose'),body('Default')
    yield 'Prereqs.RandomChancePrereq',dict(randomUnit=.51),dict(randomUnit=.5)
    yield 'Prereqs.OnOffPrereq',dict(lifecycleEvent='OnApplied'),dict(lifecycleEvent='OnUnregister')
    yield 'Prereqs.SampleWeaponShootPrereq',dict(weaponEvents=['reload']),dict(weaponEvents=['reload','shoot'])
    yield 'Prereqs.ItemSlotsFilledPrereq',dict(isPlayer=True),dict(isPlayer=False)
    yield 'Prereqs.SampleHitStatusEffectPresentPrereq',dict(hit={'Target':dict(statusTypes=['Burning'])}),dict(hit={'Target':dict(statusTypes=[])})
    seat=dict(playerPresent=True,vehiclePresent=True)
    yield 'VehicleActions.IsNpcMountedInSlot',dict(vehicleSlot={**seat,'None':dict(activePassenger=True,npcOccupied=True)}),dict(vehicleSlot={**seat,'None':dict(activePassenger=False,npcOccupied=True)})
    yield 'Prereqs.SampleHitFlagPrereq',hit('Process',flags=[0]),hit('Process',flags=[10])
    yield 'Prereqs.RarityOfEquippedConsumableItemPrereq',dict(consumablesByTag={'None':['Common']}),dict(consumablesByTag={'None':['Uncommon','Common']})
    yield 'Prereqs.CharacterDataPrereq',dict(createdId='0',characterRecordId='0'),dict(createdId='0',characterRecordId='1')
    def charges(x):
        return dict(enumConversions={'EChargesItem':{'':0},'EChargesAmount':{'':1}},charges={'Grenade':dict(current=x,maximum=3)})
    yield 'Prereqs.ChargedItemsPrereq',charges(1),charges(2)
    if ed=='base':
        yield 'Condition.NotStatusEffectCerberusInPreAlerted',dict(actors=dict(Owner=dict(present=True))),dict(actors=dict(Owner=dict(present=False)))


def controls(db,s,ed):
    def run(name,sc):
        return dict(_visit(db,s,name,sc,(),[512],True,True,True,True),scenario=sc)
    def slim(result):
        return {key:result[key] for key in ('scenario','result','reason','observations') if key in result}
    for name,yes,no in scenarios(ed):
        rows=[run(name,sc) for sc in (yes,no,{})]
        require([r['result'] for r in rows]==['true','false','unknown'],f"{name} control changed {list(map(slim,rows))}")
        yield dict(rows[0],alternative=slim(rows[1]),absent=slim(rows[2]))


def partial(db,s):
    def run(name,sc,result):
        row=dict(_visit(db,s,name,sc,(),[512],True,True,True,True),scenario=sc)
        require(row['result']==result,f"{name} expected {result} got {row['reason']}")
        return row
    reaction=dict(reaction={'stimType':'Whistle'})
    yield run('Condition.NotWhistleStimType',reaction,'true')
    yield run('Condition.WhistleStimType',reaction,'false')
    def vehicle(wheeled):
        return dict(actors={'CombatTarget':dict(present=True),'AssignedVehicle':dict(present=True,wheeled=wheeled)})
    yield run('Condition.AssignedVehicleCanReachTarget',vehicle(False),'true')
    yield run('Condition.AssignedVehicleCannotReachTarget',vehicle(False),'false')
    yield run('Condition.AssignedVehicleCanReachTarget',vehicle(True),'unknown')
    yield run('UIElements.InSubMenu',dict(ui=dict(controller='RipperDocGameController',method='ReadUICondition')),'false')
    yield run('Takedown.GeneralStateChecks_inline3',dict(states=dict(BodyDisposalPSM='Dispose')),'unknown')
    for now,value in ((5.49,True),(5.5,False)):
        event=dict(definition='ItemHandling.ReloadCooldown',startedAt=5,now=now)
        row=run('Condition.ReloadCooldown',dict(registeredTimers=dict(Reload=event)),'unknown')
        require(row['timerWindow']['active']==value,'Reload timer boundary changed')
        yield row


def summary(db,s,pins,ledger):
    examples=list(controls(db,s,pins['edition']))
    guard=list(partial(db,s))
    for row in ledger:
        node=_visit(db,s,int(row['id']),{},(),[512],True,True,True,True)
        require(node['result']=='unknown' and node['mode']==row['mode'],'Unexpected empty scenario for '+row['name'])
    pending=[x for x in ledger if x['state']=='open']
    reasons=defaultdict(list)
    for row in pending:
        reasons[row['reason']].append(row['id'])
    n=Counter(x['state'] for x in ledger)
    linked=sum(x['inbound']>0 for x in pending)
    counts=dict(previousBoundary=len(ledger)-n['timer'],newlyModelled=n['modelled']+n['observed'],remainingBoundary=len(pending),
                linkedResidual=linked,noIndexedCaller=len(pending)-linked,observed=n['observed'],timer=n['timer'],
                controls=len(examples)*3,guardControls=len(guard),emptyChecks=len(ledger))
    detail=f"Of {counts['previousBoundary']} earlier gaps, {n['modelled']} have script checks and {n['observed']} additionally need supplied conversions of empty strings to enum, name or record IDs. {len(pending)} remain open, including {linked} with direct TweakDB callers."
    findings=[
      dict(title='Event delivery changes the outcome',detail='The generic hit record says Melee, but its compiled evaluation reads the pressure wave exclusion and nested predicates. Changing PreProcess to Process misses its synchronous registration.'),
      dict(title='Whistle and combat whistle have different codes',detail='Their stimulus records match different compiled enum members. The loop returns at the first mismatch. The inverted and normal variants therefore disagree even when the supplied stimulus is Whistle.'),
      dict(title='Empty names need an observation',detail=f"{n['observed']} checks need an explicit conversion input. No default conversion is inferred. The disposal example explicitly assumes code zero for comparison."),
      dict(title='A vehicle guard precedes pathfinding',detail='The non-wheeled branch can return without a navigation query. A wheeled vehicle still reaches native HasNavPathToTarget.'),
      dict(title='Reload has a measurable interval',detail=f"{n['timer']} checks can display nominal timing for a supplied accepted registration. Starting the half-second reload at 5 expires at 5.5. The native selector still needs its own evidence.")]
    return dict(sha=pins['sha'],counts=counts,summary=detail,findings=findings,examples=examples,guardExamples=guard,
                remainingIds=dict(reasons),remainingReasons={k:len(v) for k,v in reasons.items()},residualLedger=pending)


def publish(stage,check):
    prior=json.loads(PRIOR.read_text('utf8'))
    data=dict(version=VERSION,generation=prior['generation'],catalogs={})
    with closing(sqlite3.connect(stage)) as out,closing(open_readonly(DB)) as reader,closing(open_readonly(EQUIPMENT)) as src:
        out.executescript(DDL)
        for s,cat,ed,file,sha,ss,_ in reader.execute('SELECT * FROM source ORDER BY s'):
            folder=ROOTS[cat]/'r6/cache'
            require(sha256((folder/file).read_bytes()).hexdigest()==sha,'Cache changed')
            prev=prior['catalogs'][cat]
            old=prev['editions'][ed]
            with closing(open_readonly(DB)) as db:
                idx,pins=_source(db,cat,ed)
                require(idx==s and attach(db,s,pins) and attach_decisions(db,s,pins) and attach_predicates(db,s,pins),'Earlier studies unavailable')
                require(pins['generation']==data['generation'] and pins['snapshot']==prev['snapshot'] and ss==prev['scriptSha'] and old['sha']==sha,'Input drift')
                if cat not in data['catalogs']:
                    raw=(folder/'final.redscripts').read_bytes()
                    require(sha256(raw).hexdigest()==ss,'Script drift')
                    scripts=Scripts(raw)
                    data['catalogs'][cat]=dict(snapshot=pins['snapshot'],scriptSha=ss,editions={})
                ledger=list(collect(db,src,s,scripts,old))
                out.execute('INSERT INTO source VALUES(?,?,?,?,?,?,?,?)',(s,cat,ed,pins['generation'],pins['snapshot'],sha,ss,VERSION))
                out.executemany('INSERT INTO review VALUES(?,?,?,?,?,?)',((s,int(r['id']),r['mode'] if r['state'] in ('observed','modelled') else None,
                                r['state'],r['inbound'],json.dumps(r,ensure_ascii=False)) for r in ledger))
                out.commit()
                db.execute('ATTACH DATABASE ? AS repair',(stage.resolve().as_uri()+'?mode=ro',))
                result=summary(db,s,pins,ledger)
                data['catalogs'][cat]['editions'][ed]=result
                print(cat,ed,result['counts'],flush=True)
        require(out.execute('PRAGMA quick_check').fetchone()[0]=='ok','Integrity failed')
        if check:
            with closing(open_readonly(REPAIR)) as saved:
                for query in ('SELECT * FROM source ORDER BY s','SELECT * FROM review ORDER BY s,k'):
                    require(list(map(tuple,saved.execute(query)))==list(out.execute(query)),'Index drift')
    if not check:
        os.replace(stage,REPAIR)
    for cat,info in data['catalogs'].items():
        for ed,item in info['editions'].items():
            require(search(cat,ed,'boundary',closure=False)['total']==item['counts']['remainingBoundary'],'Repair checkpoint mismatch')
            require(search_repair(cat,ed,kind='linked')['total']==item['counts']['linkedResidual'],'Residual links changed')
        ep=info['editions']['ep1']
        info.update({k:ep[k] for k in ('counts','examples','summary','findings')})
    if check:
        require(json.loads(REPORT.read_text('utf8'))==data,'Report drift')
    else:
        temp=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        os.replace(temp,REPORT)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    stage=REPAIR.with_suffix('.'+uuid4().hex+'.tmp')
    with exclusive(HOME/'structures','repair-conditions'):
        try:
            publish(stage,parser.parse_args().check)
        finally:
            stage.unlink(missing_ok=True)

