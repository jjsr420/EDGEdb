"""Audit all unresolved records after the Phase 4 spatial study."""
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
from edgedb.p4_conditions import DB,_visit,_source,search
from edgedb.p4_conditions_spatial import values,attach
from edgedb.p4_conditions_decisions import VERSION,DECISIONS,attach_decisions,classify,concrete
from edgedb.storage import HOME,open_readonly,exclusive
from tools.p4_spatial import REPORT as PRIOR, SCRIPTS, ROOTS, EQUIPMENT, require

REPORT=ROOT/'planning/p4-decisions.json'
DDL="""
CREATE TABLE source(s integer primary key,cat text,edition text,generation text,snapshot text,
                    sha text,scriptSha text,version text,unique(cat,edition));
CREATE TABLE review(s integer,k integer,decisionMode text,category text,why text,context text,
                    primary key(s,k)) without rowid;
"""


def reference(src,s,h,fields):
    if h not in ('AIReactionCond','AICooldownCond'):
        return {}
    raw={p['field']:p['value'] for p in fields}
    k=raw['cooldowns'][0] if raw.get('cooldowns') else raw.get('preset')
    if not concrete(k):
        return {}
    row=src.execute('SELECT name,at,fields FROM definition WHERE s=? AND k=?',(s,int(k))).fetchone()
    if not row:
        return {}
    ref=dict(record=row['name'],at=row['at'],id=k,fields=[])
    for name,flat,at,g,i in json.loads(row['fields']):
        if name in ('name','duration','activationCondition','reactionGroup'):
            value,pos=src.execute('SELECT v,at FROM datum WHERE s=? AND g=? AND i=?',(s,g,i)).fetchone()
            ref[name]=json.loads(value)
            ref['fields'].append(dict(field=name,at=at,flat=str(flat),valueAt=pos))
    return ref


def why(h,f,prior):
    if h=='HitPrereqCondition':
        if f['type']=='Prereqs.ConsecutiveHits' and f['consecutiveHitsRequired']:
            return 'hit streak state and target reset'
        if f['type']=='Prereqs.HitIsQuickhackPresentInQueue' and concrete(f['hackCategory']):
            return 'quickhack queue order'
        return 'hit template without verified comparison or event inputs'
    if h=='AIReactionCond' and len(f['stimType'])>1:
        return 'multiple stimulus types and native type aliases'
    if h=='ObjectActionPrereq':
        return 'empty action failure group'
    if h.startswith('AISquad'):
        return 'squad ranking or list mutation'
    if h.startswith('AI'):
        return 'AI '+('target and device classification' if h=='AINPCTypeCond' else 'engine state or selection policy')
    if h.endswith(('PSMPrereq','NPCStatePrereq')):
        return 'empty state name or unsupported transition'
    if h=='UICondition' or h.startswith('gameHasDialog'):
        return 'UI context or custom predicate'
    if 'slotname' in f or 'slot' in f:
        return 'missing slot or vehicle context'
    if set(f)<= {'prereqClassName','invert','inverted'}:
        return 'script handler without stored operands'
    return prior


def audit(db,src,s):
    rows=db.execute("""SELECT k,handler,fields,reason FROM spatial.mapping JOIN node USING(s,k)
        WHERE s=? AND newMode IS NULL ORDER BY k""",(s,))
    for k,h,raw,prior in rows:
        fields=json.loads(raw)
        f=values(fields)
        ctx=reference(src,s,h,fields)
        category=classify(h,f,ctx)
        yield (s,k,h if category else None,category,None if category else why(h,f,prior),json.dumps(ctx))


def build():
    stage=DECISIONS.with_suffix('.'+uuid4().hex+'.sqlite')
    with closing(open_readonly(DB)) as reader, closing(open_readonly(EQUIPMENT)) as src, closing(sqlite3.connect(stage)) as out:
        out.executescript(DDL)
        for s,cat,edition,file,sha,ss,_ in reader.execute('SELECT * FROM source ORDER BY s'):
            with closing(open_readonly(DB)) as db:
                _,pins=_source(db,cat,edition)
                require(attach(db,s,pins),'Missing spatial index')
                require(src.execute('SELECT sha FROM source WHERE s=?',(s,)).fetchone()[0]==sha,'Equipment mismatch')
                out.execute('INSERT INTO source VALUES(?,?,?,?,?,?,?,?)',(s,cat,edition,pins['generation'],pins['snapshot'],sha,ss,VERSION))
                reviewed=list(audit(db,src,s))
                out.executemany('INSERT INTO review VALUES(?,?,?,?,?,?)',reviewed)
                print(cat,edition,Counter(row[3] for row in reviewed),flush=True)
        out.commit()
        require(out.execute('PRAGMA quick_check').fetchone()[0]=='ok','Decision index integrity')
    os.replace(stage,DECISIONS)


def compiled(cat,src):
    with closing(open_readonly(SCRIPTS)) as db:
        pins=dict(db.execute('SELECT * FROM metadata'))
        require(pins['generation']==src['generation'] and pins[cat]==src['snapshot'] and pins[cat+'Sha256']==src['scriptSha'],'Script pins')
        owners=('AICondition','AIActionHelper','AIActionTransactionSystem','AIScriptUtils','AITicketCondition',
                'PlayerStateMachinePrereq','NPCStatePrereq','StatPoolChangeOverTimePrereqState',
                'ReloadFromEmptyPrereqState','RPGManager','ScriptedPuppet','GameObject','IsPlayerReachablePrereq',
                'IsNpcMountedInSlotPrereq','IsNpcPlayingMountingAnimationPrereq','CanPlayerHijackMountedNpcPrereq',
                'IsVehicleDoorLocked','IsVehicleDoorQuestLocked','NPCRarityPrereq','NPCRecordHasVisualTag',
                'PuppetMortalPrereq','NPCIsCrowdPrereq','NPCHitReactionTypePrereq','InstigatorSlotPrereq',
                'TemporalPrereq','TemporalPrereqState','ChargedItemsStatPoolListener','NPCInScenePrereq',
                'ActionTargetInDistancePrereq','ActionTargetPrereq','NPCAttitudeTowardsPlayerPrereq')
        heads={'Check','IsCooldownActive','CheckCooldownConditions','CheckActionCondition','CheckPrereqs',
               'TranslateChoicesIntoQuickSlotCommands','CheckSlotsForEquipment','CheckEquipmentGroupForEquipment',
               'FilterAICondition','CheckContainsSelf','CheckMembersAmount','Evaluate','Initialize','IsFulfilled',
               'OnStatPoolValueChanged','CheckHistory','OnInventoryChangeStateUpdate','OnStateUpdate',
               'IsMoveCommand','WeaponHasTriggerModes','CallbackRecall','CheckOnlyOncePerShot',
               'OnWeaponStateUpdateLeft','OnWeaponStateUpdateRight','EvaluateCondition','StatPoolUpdate','FilterJustSelf'}
        owners+=('ConnectedToBackdoorPrereq','NetworkBreachedPrereq','HasNetworkPrereq','IsPlayerMovingPrereq',
                 'IsPlayerOnGroundPrereq','PlayerControlsDevicePrereq','IsPuppetBreachedPrereq','NPCIsChildPrereq',
                 'NPCLocomotionTypePrereq','NPCDetectingPlayerPrereq','NPCTrackingPlayerPrereq','NPCHitSourcePrereq',
                 'IsMountedByPreventionNPCPrereq','CharacterDataPrereq')
        for owner in owners:
            for row in db.execute("SELECT id,owner,name,at,body,end,native FROM symbol WHERE cat=? AND kind='function' AND owner=? ORDER BY id",(cat,owner)):
                if row['name'].partition(';')[0] not in heads:
                    continue
                yield dict(row)
        for row in db.execute("""SELECT id,owner,name,at,body,end,native FROM symbol WHERE cat=? AND kind='function'
                AND owner LIKE '%HitPrereqCondition' AND (name LIKE 'Evaluate;%' OR name LIKE 'CheckOnlyOncePerShot;%') ORDER BY id""",(cat,)):
            yield dict(row)


def cases():
    def owner(**v):
        return dict(actors=dict(Owner=v))
    def weapon(name):
        return owner(equipment={'AttachmentSlots.WeaponRight':name})
    def cooldown(t):
        return dict(cooldowns=dict(Reload=dict(policy='active',now=t,expires=5.5)))
    def hit(value):
        return dict(hit=dict(Target=dict(pools=dict(Health=value))))
    def previous(t):
        return dict(previousAttack=dict(name='QuickMelee',elapsed=t))
    def health(t):
        return dict(poolEventsSinceReset=dict(Health=[[t,100,80],[5,80,65]]))
    def reload(n):
        return dict(reload=dict(weapon='WeaponLeft',before=0,after=n,inventoryChanged=False))
    def seat(name):
        return dict(seats=dict(seat_back_left=dict(doorState=name)))
    def door(d):
        return dict(reachability={'Prereqs.IsPlayerReachableWhistleAction':dict(destination=[10,0,10],closestReachable=[d,0,2])})
    def command(b):
        return owner(commands=['AIMoveCommand'],isInCombat=True,ignoreInCombatMoveCommand=b)
    def group(members):
        return dict(squad=dict(members=members,selfId='A'))
    def callback(stage):
        return dict(hit=dict(callbackType='HitReceived',pipelineType='Damage',pipelineStage=stage,isMiss=False,selfInflictedPressureWave=False))
    gun,knife='Items.Preset_Nue_Default','Items.Preset_Knife_Default'
    return [
        ('Prereqs.IsNotBoss',dict(npcRarity='Normal'),dict(npcRarity='Boss')),
        ('Prereqs.HasNetworkActive',dict(connectedToBackdoor=False,isBackdoor=True,hasSlaveDevices=True),dict(connectedToBackdoor=False,isBackdoor=True,hasSlaveDevices=False)),
        ('Condition.HasRangedWeapon_inline0',weapon(gun),weapon(knife)),
        ('Condition.HasKnifeInInventory',owner(inventory=[gun,knife]),owner(inventory=[gun])),
        ('Condition.AIMoveCommand',command(False),command(True)),
        ('Tickets.BackUp_inline4',group(['A','B']),group(['B'])),
        ('Condition.Succeed75PercentOfTimes',dict(roll=74),dict(roll=75)),
        ('Condition.IsCivilian',dict(reaction=dict(group='Civilian')),dict(reaction=dict(group='Police'))),
        ('Condition.ReloadCooldown',cooldown(5.49),cooldown(5.5)),
        ('Condition.PreviousAttackNameQuickMelee2secTimeWindow',previous(2),previous(2.01)),
        ('Perks.TargetHasFullHealth_inline0',hit(90),hit(89)),
        ('Prereqs.ProcessHitReceived',callback('Process'),callback('PostProcess')),
        ('Items.AdvancedSuddenAidRare_inline4',health(2.01),health(2)),
        ('Items.AdvancedMicroGeneratorCommon_inline8',reload(2),reload(1)),
        ('VehicleActions.IsVehicleDoorLockedBackLeft',seat('Locked'),seat('QuestLocked')),
        ('Prereqs.IsPlayerReachableWhistleAction',door(6),door(5)),
        ('Perks.IsPlayerJumping',dict(states=dict(DetailedLocomotionPSM='Jump')),dict(states=dict(DetailedLocomotionPSM='Walk')))
    ]


def examples(db,s):
    for name,yes,no in cases():
        rows=[dict(_visit(db,s,name,sc,(),[512],True,True),scenario=sc) for sc in (yes,no,{})]
        require([r['result'] for r in rows]==['true','false','unknown'],
                f'{name} unexpected results {[(r["result"],r["reason"]) for r in rows]}')
        def slim(row):
            return {k:row[k] for k in ('scenario','result','reason','observations') if k in row}
        yield dict(rows[0],alternative=slim(rows[1]),absent=slim(rows[2]))


def edition_summary(db,src,s,pins,prior):
    expected={int(k) for group in prior['remainingIds'].values() for k in group}
    reviewed=list(audit(db,src,s))
    saved=list(map(tuple,db.execute('SELECT * FROM decisions.review WHERE s=? ORDER BY k',(s,))))
    require(reviewed==saved and {r[1] for r in saved}==expected,'Review scope mismatch')
    new=Counter()
    remaining=defaultdict(list)
    by_handler=defaultdict(Counter)
    policies=0
    links=0
    for _,k,mode,category,why,ctx in saved:
        row=_visit(db,s,k,{},(),[512],True,True)
        require(row['result']=='unknown',f'Unjustified certainty for {k}')
        require(row['mode']==(mode or 'boundary'),f'Rule index mismatch for {k}')
        if mode:
            new[category]+=1
            by_handler[mode]['newlyModelled']+=1
            policies+=mode=='AICooldownCond'
            links+=len(row['children'])
        else:
            remaining[why].append(str(k))
            by_handler[row['handler']]['remainingBoundary']+=1
    examples_list=list(examples(db,s))
    reasons={r:len(ids) for r,ids in sorted(remaining.items(),key=lambda item:(-len(item[1]),item[0]))}
    counts=dict(previousBoundary=len(expected),newlyModelled=sum(new.values()),remainingBoundary=sum(reasons.values()),
                controls=len(examples_list)*3,examples=len(examples_list),missingInputReplays=len(reviewed),
                suppliedPolicy=policies,withoutSuppliedPolicy=sum(new.values())-policies,
                directChildren=links,records=prior['counts']['records'],**new)
    require(counts['newlyModelled']+counts['remainingBoundary']==counts['previousBoundary']==prior['counts']['remainingBoundary'],'Count mismatch')
    summary=(f"{counts['newlyModelled']:,} further records can be tested in scenarios. {policies:,} require the caller to specify whether an active or a ready timer should pass. "
             f"{counts['remainingBoundary']:,} records still lack a rule. Missing inputs leave all {len(expected):,} reviewed records unknown.")
    findings=[
        dict(title='Quickhack target checks',detail='A target with no backdoor connection can still pass the network check if it is a backdoor with slave devices. A failed group retains the localization key for its explanation.'),
        dict(title='Equipment selection',detail='The right hand passes a ranged weapon check with a stock Nue and fails with a knife. Inventory and ordered equipment groups use different selection rules.'),
        dict(title='A hit at the threshold',detail='The full health check accepts 90 and rejects 89. The effect also depends on the hit pipeline and surrounding prerequisites.'),
        dict(title='The three second window',detail='Two losses of 20 and 15 percentage points meet a 35 point threshold when 2.99 seconds apart. At exactly three seconds the earlier loss has expired.'),
        dict(title='Cooldown policy is supplied',detail=f'{policies} checks resolve a named timer. Their native selector has no compiled body. Supply active or ready explicitly along with the observed expiry and time.'),
        dict(title='Remaining evidence',detail='The largest unresolved groups are '+', '.join(f'{why} ({count})' for why,count in list(reasons.items())[:3])+'.')
    ]
    return dict(sha=pins['sha'],counts=counts,summary=summary,findings=findings,examples=examples_list,
                byHandler=by_handler,remainingReasons=reasons,remainingIds=remaining)


def publish(check=False):
    prior=json.loads(PRIOR.read_text('utf8'))
    with closing(open_readonly(DECISIONS)) as test:
        require(test.execute('PRAGMA quick_check').fetchone()[0]=='ok','SQLite integrity')
    with closing(open_readonly(DB)) as reader,closing(open_readonly(EQUIPMENT)) as src:
        data=dict(version=VERSION,generation=prior['generation'],catalogs={})
        for s,cat,edition,file,sha,ss,_ in reader.execute('SELECT * FROM source ORDER BY s'):
            folder=ROOTS[cat]/'r6/cache'
            require(sha256((folder/file).read_bytes()).hexdigest()==sha,'TweakDB changed')
            priorcat=prior['catalogs'][cat]
            previous=priorcat['editions'][edition]
            with closing(open_readonly(DB)) as db:
                idx,pins=_source(db,cat,edition)
                require(idx==s and attach(db,s,pins) and attach_decisions(db,s,pins),'Decision extension unavailable')
                require(pins['generation']==data['generation'] and pins['snapshot']==priorcat['snapshot'] and
                        ss==priorcat['scriptSha'] and previous['sha']==sha,'Prior checkpoint mismatch')
                if cat not in data['catalogs']:
                    require(sha256((folder/'final.redscripts').read_bytes()).hexdigest()==ss,'Script cache changed')
                    data['catalogs'][cat]=dict(snapshot=pins['snapshot'],scriptSha=ss,symbols=list(compiled(cat,pins)),editions={})
                v=edition_summary(db,src,s,pins,previous)
                print(cat,edition,v['counts'],flush=True)
                require(search(cat,edition,'boundary',predicates=False)['total']==v['counts']['remainingBoundary'],'Decision checkpoint coverage mismatch')
                data['catalogs'][cat]['editions'][edition]=v
    if check:
        require(json.loads(REPORT.read_text('utf8'))==data,'Decision report drift')
    else:
        stage=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        stage.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        os.replace(stage,REPORT)


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--check',action='store_true')
    args.add_argument('--report',action='store_true')
    opts=args.parse_args()
    with exclusive(HOME/'structures','p4-decisions'):
        if not (opts.check or opts.report):
            build()
        publish(opts.check)
