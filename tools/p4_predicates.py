"""Final offline predicate sweep. Preserve the earlier decision checkpoint."""
from collections import Counter,defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import argparse,json,os,sqlite3,sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,open_readonly,exclusive
from edgedb.p4_conditions import DB,_source,_visit,search
from edgedb.p4_conditions_spatial import attach,values
from edgedb.p4_conditions_decisions import attach_decisions,concrete
from edgedb.p4_conditions_predicates import PREDICATES,VERSION,attach_predicates,classify,AI
from tools.p4_decisions import REPORT as PRIOR, SCRIPTS, ROOTS, EQUIPMENT, require
from tools.selection_equipment import extend,twid

REPORT=ROOT/'planning/p4-predicates.json'
DICTIONARY=HOME/'structures/p4-dictionary.sqlite'
DDL="""
CREATE TABLE source(s integer primary key,cat text,edition text,generation text,snapshot text,
                    sha text,scriptSha text,version text,unique(cat,edition));
CREATE TABLE predicate(s integer,k integer,predicateMode text,groupName text,blocker text,
                       required text,evidence text,primary key(s,k)) without rowid;
CREATE TABLE timer(s integer,k integer,name text,definition text,primary key(s,k)) without rowid;
"""
EXTRA=('visionModeType','tier','detectionThreshold','perfectDischargeWindow','target','intert')
BLOCKERS={
 'AIAssignedVehicleCanReachTargetCond':('native vehicle path query','HasNavPathToTarget consumes duration and inversion internally. Recover its branch and path history before predicting a result.'),
 'AIReactionCond':('multiple stimulus checks','The compiled loop rejects each mismatch. Confirm native stimulus type aliases before treating any combination as reachable.'),
 'BodyDisposalPSMPrereq':('empty state name','Resolve the empty state string against the compiled BodyDisposal enum. A state transition alone cannot specify the missing member.'),
 'NPCIsAggressive':('handler identity','The record asks for NPCIsAggressive. Verify the binding before using the similarly named NPCIsAggressivePrereq method.'),
 'gameHasDialogVisualizerVisiblePrereq':('native UI predicate','Recover which visualizer, visibility layer and focus rules the native handler checks.'),
 'gameTierPrereq':('missing comparison operator','The tier is present but comparisonType is None. Determine the default operator.'),
 'gameEntitiesWithStatusEffectPrereq':('missing effect selector','Supply the missing status effect or tag, comparison and range semantics.'),
 'IsPlayerBeingDetectedPrereq':('native detection threshold','The threshold is stored. The observer aggregation, units and comparison direction require native evidence.'),
 'UICondition':('UI dispatch','Identify the controller implementation consuming this enum and any inherited visibility rules.'),
 'StatPoolPrereq':('empty stat operand','The pool, comparison and threshold inputs must be concrete.'),
 'DeviceDetectingPlayerPrereqState':('state class as handler','Verify how the state class is registered and which sensor events drive this instance.'),
 'GenericHitPrereq':('incomplete hit registration','The attack label is present. Recover callback and pipeline defaults and verify how the generic handler consumes it.'),
 'HitFlagPrereq':('incomplete hit registration','A nonempty flag and callback pipeline including defaults are required.'),
 'TemporalPrereq':('zero-duration scheduler','A zero delay is submitted to the scheduler. The record alone cannot prove that a callback is delivered.'),
 'ItemSlotsFilledPrereq':('empty equipment selector','The area list is empty. Its equality would be vacuous without a concrete equipment population.'),
 'ObjectActionPrereq':('empty failure group','No failure prerequisites are stored. Verify how the action consumes an empty group before inferring availability.'),
 'PlayerCombatStateTimePrereq':('unbounded combat timer','No minimum or maximum is stored. Recover the triggering callback and valid state interval.'),
 'ReloadPrereq':('unverified reload listener','Identify the reload handler and its weapon-change and ammo semantics. The empty-reload variant is a different handler.'),
 'WeaponShootPrereq':('zero shot target','Identify how the sample initializes its counter. The stored shot count is zero.'),
 'StatPoolChangeOverTimePrereq':('empty change window','A positive interval and threshold are required for a nonempty event window.'),
 'ChargedItemsPrereq':('empty charge selector','The item class and charge range are both missing.'),
 'SetChancePrereq':('unverified chance scale','Determine the random draw interval, comparison and callback semantics.'),
 'RandomChancePrereq':('unverified chance scale','Recover a threshold and the draw interval from a bound handler.'),
 'IsPuppetInWorkspot':('handler identity','Find a compiled or native predicate for this specific workspot class and its cover exclusions.'),
 'OnOffPrereq':('opaque handler','Identify the observed state source, polarity and event registration.'),
 'IsNewPerkBoughtPrereq':('empty perk selector','Recover the perk identifier. The dictionary also spells the boolean field intert, which cannot safely imply inversion.'),
 'TargetKilledPrereq':('unverified callback binding','Establish the event registration, death predicate and duplicate target handling of this handler.'),
 'PlayerStateMachinePrereq':('empty state name','Resolve a concrete machine and state enum before testing transitions.')
}


def blocker(h,f):
    if h in BLOCKERS:
        return BLOCKERS[h]
    if h=='HitPrereqCondition':
        key=f['type'].removeprefix('Prereqs.')
        if key=='TargetBreachCanGetKilledByDamage':
            return 'native breach damage query','The script delegates to CanTrackedBreachBeKilledByDamage. Recover tracked breach identity, health units and damage processing.'
        blanks=[name for name,v in f.items() if v in ('','None','0')]
        return 'empty hit operand',f'{key} needs a concrete '+(', '.join(blanks) or 'comparison and event binding')+'.'
    if h.endswith(('PSMPrereq','NPCStatePrereq')):
        return 'empty state name',f'{h} stores an empty state name. Establish the enum value returned for this empty string before testing current or previous states.'
    if 'slotname' in f:
        return 'empty seat name','Recover a seat or its native fallback before testing door or passenger state.'
    empty=[key for key,v in f.items() if v in ('','None','0',[])]
    if empty:
        return 'empty recorded parameter',h+' requires a concrete '+', '.join(empty)+' or a verified fallback.'
    return 'unverified handler','Trace the event source, comparison and actual callback for '+h+'. No equivalent stored rule was established.'


def recover(src,labels,s,items):
    # Only accept an exact glossary path, a reproduced flat ID and an actual unassigned cache entry.
    requested={}
    for k,n,h,fields in items:
        if not n:
            continue
        known={p['field'] for p in fields}
        for key in EXTRA:
            if key in known:
                continue
            name=n+'.'+key
            flat=extend(k,('.'+key).encode())
            if flat!=twid(name):
                continue
            target=labels.execute('SELECT name,at FROM label WHERE space=1 AND k=?',(flat,)).fetchall()
            if len(target)==1 and target[0][0]==name:
                require(flat not in requested,'Duplicate native field candidate')
                requested[flat]=(k,key,target[0][1])
    result=defaultdict(list)
    kinds=dict(src.execute('SELECT g,kind FROM pool WHERE s=?',(s,)))
    for flat,g,i,at in src.execute('SELECT k,g,i,at FROM unbound WHERE s=?',(s,)):
        if flat not in requested:
            continue
        k,key,label_at=requested[flat]
        value,pos,size=src.execute('SELECT v,at,size FROM datum WHERE s=? AND g=? AND i=?',(s,g,i)).fetchone()
        result[k].append(dict(field=key,flat=str(flat),at=at,valueAt=pos,value=json.loads(value),size=size,
                              type=kinds[g],origin='exact dictionary flat',dictionaryAt=label_at))
    return result


def record(src,s,k):
    kind,name,at,blob=src.execute('SELECT kind,name,at,fields FROM definition WHERE s=? AND k=?',(s,int(k))).fetchone()
    rec=dict(id=str(k),record=name,kind=kind,at=at)
    for field,flat,pos,g,i in json.loads(blob):
        v=src.execute('SELECT v FROM datum WHERE s=? AND g=? AND i=?',(s,g,i)).fetchone()[0]
        rec[field]=json.loads(v)
    return rec


def terms(src,s,fields):
    ids=next(x['value'] for x in fields if x['field']=='valueToCheck')
    result=[]
    for k in ids:
        t=record(src,s,k)
        if t['modifierType']!='Additive':
            return []
        if t['kind']=='CombinedStatModifier':
            if t['opSymbol']!='*' or t['refObject']!='Player':
                return []
            stat=src.execute('SELECT name FROM definition WHERE s=? AND k=?',(s,int(t['refStat']))).fetchone()
            if not stat or not stat[0]:
                return []
            t['stat']=stat[0]
        elif t['kind']!='ConstantStatModifier':
            return []
        result.append(t)
    return result


def audit(db,src,labels,s):
    items=[(k,n,h,json.loads(raw)) for k,n,h,raw in db.execute("""SELECT k,name,handler,fields FROM decisions.review
            JOIN node USING(s,k) WHERE s=? AND decisionMode IS NULL ORDER BY k""",(s,))]
    recovered=recover(src,labels,s,items)
    for k,name,h,fields in items:
        links=[dict(id=str(a),field=b,index=i) for a,b,i in src.execute(
            'SELECT src,field,idx FROM reference INDEXED BY inbound WHERE s=? AND dst=? ORDER BY src,field,idx',(s,k))]
        ctx=dict(inbound=len(links),callers=links,recovered=recovered[k])
        if h=='StatPoolPrereq':
            ctx['terms']=terms(src,s,fields)
        f=values(fields+ctx['recovered'])
        group=classify(h,f,ctx)
        reason,required=(None,None) if group else blocker(h,f)
        yield s,k,h if group else None,group,reason,required,json.dumps(ctx)


def timers(src,s):
    for k, in src.execute("SELECT k FROM definition WHERE s=? AND kind='AIActionCooldown' ORDER BY k",(s,)):
        r=record(src,s,k)
        yield s,k,r['name'],json.dumps(r)


def build():
    stage=PREDICATES.with_suffix('.'+uuid4().hex+'.sqlite')
    with closing(open_readonly(DB)) as reader,closing(open_readonly(EQUIPMENT)) as src,closing(open_readonly(DICTIONARY)) as labels,closing(sqlite3.connect(stage)) as out:
        out.executescript(DDL)
        for s,cat,ed,file,sha,ss,_ in reader.execute('SELECT * FROM source ORDER BY s'):
            with closing(open_readonly(DB)) as db:
                _,pins=_source(db,cat,ed)
                require(attach(db,s,pins) and attach_decisions(db,s,pins),'Missing decision study')
                require(src.execute('SELECT sha FROM source WHERE s=?',(s,)).fetchone()[0]==sha,'Equipment mismatch')
                out.execute('INSERT INTO source VALUES(?,?,?,?,?,?,?,?)',(s,cat,ed,pins['generation'],pins['snapshot'],sha,ss,VERSION))
                reviewed=list(audit(db,src,labels,s))
                out.executemany('INSERT INTO predicate VALUES(?,?,?,?,?,?,?)',reviewed)
                out.executemany('INSERT INTO timer VALUES(?,?,?,?)',timers(src,s))
                print(cat,ed,Counter(row[3] for row in reviewed),flush=True)
        out.commit()
        require(out.execute('PRAGMA quick_check').fetchone()[0]=='ok','Predicate index integrity')
    os.replace(stage,PREDICATES)


def compiled(cat,pins):
    with closing(open_readonly(SCRIPTS)) as scripts:
        raw=dict(scripts.execute('SELECT * FROM metadata'))
        require(raw['generation']==pins['generation'] and raw[cat]==pins['snapshot'] and raw[cat+'Sha256']==pins['scriptSha'],'Script index mismatch')
        owners={'AITicketCondition','AICondition','AIScriptUtils','AIActionHelper','AIHumanComponent','VehicleObject',
                'AISubActionPlayVoiceOver_Record_Implementation','ItemSlotsFilledPrereq','PerfectDischargePrereq',
                'ConsecutiveHitsPrereqCondition','TargetCanGetKilledByDamagePrereqCondition','SameTargetHitPrereqCondition',
                'TargetNPCIsCrowdHitPrereqCondition','HitIsQuickhackPresentInQueuePrereqCondition','DismembermentTriggeredHitPrereqCondition',
                'GenericHitPrereq','GenericHitPrereqState','HitOrMissTriggeredPrereqState','HitFlagPrereqState',
                'StatPoolPrereq','RPGManager','WeaponFirstReloadStatePrereqState',
                'NPCIsFollowerPrereq','IsPuppetActivePrereq','IsPlayerControlsDevicePrereqState','UsingCoverPSMPrereq',
                'DialogueChoiceHubPrereq','IgnoreBarbedWirePrereq','PlayerElevationPrereq','EntityNoticedPlayerPrereq',
                'WardrobeUIGameController','gameuiInventoryGameController','inkIGameController',
                'WoundedTriggeredPrereq','DismembermentTriggeredPrereq','UsedHealingItemOrCyberwarePrereq',
                'StartedUsingHealingItemOrCyberwarePrereq','ReloadFromEmptyPrereqState','BreachFinderComponent'}
        heads={'CheckDistanceRelationToTarget','FilterAgainstChoosingPreviouslySelected','FilterSpatialForOwnTarget',
               'FilterTargetSpotted','IsTargetSpotted','CheckCooldownConditions','StartCooldown','IsCooldownActive',
               'IsCooldownConditionFulfilled','GetReachedLoSPosition','HasNavPathToTarget','CheckEquipAreaSlots',
               'IsDischargePerfect','AddTimeWindow','Evaluate','CompareValues','IsFulfilled','CheckIfPlayerWeaponChanged',
               'Initialize','SetData','OnWeaponStateUpdate','OnWeaponStateUpdateLeft','OnWeaponStateUpdateRight',
               'OnInventoryChangeStateUpdate','OnStateUpdate','OnMissTriggered','ReadUICondition','CalculateStatModifiers',
               'CanTrackedBreachBeKilledByDamage'}
        symbols=[]
        for owner in sorted(owners):
            for row in scripts.execute("SELECT id,owner,name,at,body,end,native FROM symbol WHERE cat=? AND owner=? AND kind='function' ORDER BY id",(cat,owner)):
                name=row['name']
                if name.partition(';')[0] not in heads and not (owner=='AICondition' and any(x+'_Record' in name for x in AI)):
                    continue
                symbols.append(dict(row))
        selector=next(r for r in symbols if r['name']=='CheckCooldownConditions')
        callers=scripts.execute("SELECT count(*) FROM site WHERE cat=? AND name LIKE 'CheckCooldownConditions%'",(cat,)).fetchone()[0]
        require(selector['native'] and not selector['body'] and callers==0,'Revisit cooldown polarity')
        return dict(symbols=symbols,nativeCooldown=dict(selector=selector,compiledCallSites=callers))


def cases():
    def streak(t):
        return dict(hit=dict(history=[dict(attackTime=5,targetId='A'),dict(attackTime=t,targetId='A')]))
    def damage(d):
        return dict(hit=dict(sameAsLastTarget=False,Target=dict(maxHealth=400,pools=dict(Health=25)),healthDamage=d))
    def squad(x):
        rows=[dict(id='A',position=[0,0,0],targetPosition=[3,4,0]),dict(id='B',position=[0,0,0],targetPosition=[x,0,0])]
        return dict(squad=dict(selfId='A',orderedCandidates=rows))
    def window(x):
        return dict(weapon=dict(maxChargeThreshold=100,perfectChargeWindow=20,charge=x))
    def tech(x):
        return dict(playerStats={'BaseStats.CanFullyChargeWeapon':1,'BaseStats.CanOverchargeWeapon':0},poolPercent=dict(Weapon=dict(WeaponCharge=x)))
    def cover(x):
        return dict(throw=dict(weaponInSlot={'AttachmentSlots.WeaponRight':False},trajectory=True,start='Top',inCover=True,tolerance=0,exposureMethods=[x]))
    def slots(x):
        return dict(equipmentAreas=dict(MusculoskeletalSystemCW=['A','B'],IntegumentarySystemCW=[x]))
    def los(z):
        return dict(positions=dict(Owner=[1,1,1]),actors=dict(Owner=dict(lineOfSight=dict(mode='Active',position=[1,1,z]))))
    def posture(x):
        return dict(actors=dict(CombatTarget=dict(mounted=False,vehicleBelow=True,speedBelow=x)))
    def attack(x):
        return dict(hit=dict(isMiss=True,position=[3,2,1],attackType='Ranged',weaponTypes=['Ranged'],weaponSlot='AttachmentSlots.Weapon'+x,
                             callbackType='HitTriggered',pipelineStage='PostProcess',pipelineType='Damage',selfInflictedPressureWave=False))
    def queue(x):
        return dict(hit=dict(activeUpload=True,queueCategories=[x,'HackCategory.DamageHack']))
    def unlock(x):
        return dict(ui=dict(controller='WardrobeUIGameController',introFinished=x))
    def movement(x):
        return dict(movement=dict(hasPolicies=True,distanceToDestination=30,distanceFrom=dict(FriendlyTarget=x)))
    return [
        ('Condition.SquadClosestToCombatTarget',squad(6),squad(4)),
        ('Condition.CanThrowAtTarget',cover('Stand_Up'),cover('Standing_Lean_Left')),
        ('Condition.CloseToAvoidPos',los(1.99),los(2)),
        ('Condition.TargetStandingOnTopOfMovingVehicle',posture(2.1),posture(2)),
        ('Condition.IsFriendMoving',dict(velocities=dict(FriendlyTarget=[.25,0,3])),dict(velocities=dict(FriendlyTarget=[.24,0,3]))),
        ('Condition.DistanceToDestinationFriendlyTargetAbove20m',movement(20),movement(21)),
        ('Items.RookWeaponModAbility_inline3',streak(5.5),streak(5.51)),
        ('Prereqs.TargetCanGetKilledByDamageHitPrereqCondition',damage(100),damage(99)),
        ('Prereqs.MicroGeneratorShotRightPrereq',attack('Right'),attack('Left')),
        ('Items.CombatQuickhackExtraDamageInQueueBeforeDifferentTypeAbility_inline5',queue('HackCategory.ControlHack'),queue('HackCategory.DamageHack')),
        ('Perks.PerfectDischargePrereq',window(80),window(99)),
        ('Perks.PerfectChargeOvercharged',tech(75),tech(74)),
        ('NewPerks.Tech_Central_Perk_2_4_inline4',slots('C'),slots(None)),
        ('Perks.IsPlayerInAirDashElevation',dict(elevation=dict(minimum=-.26,maximum=.2)),dict(elevation=dict(minimum=-.25,maximum=.2))),
        ('UIElements.IsIntroFinished',unlock(True),unlock(False)),
        ('Interactions.LootVisualizerFamilyPrereq_inline2',dict(gameTier=2),dict(gameTier=3))
    ]


def examples(db,s):
    for name,a,b in cases():
        # Some stock items are edition-specific. This is a named demonstration set only.
        if not db.execute('SELECT 1 FROM node WHERE s=? AND name=?',(s,name)).fetchone():
            continue
        rows=[dict(_visit(db,s,name,sc,(),[512],True,True,True),scenario=sc) for sc in (a,b,{})]
        require([r['result'] for r in rows]==['true','false','unknown'],
                f'{name} unexpected results {[(r["result"],r["reason"]) for r in rows]}')
        def slim(row):
            return {k:row[k] for k in ('scenario','result','reason','observations') if k in row}
        yield dict(rows[0],alternative=slim(rows[1]),absent=slim(rows[2]))


def timer_summary(db,s):
    defs=defaultdict(list)
    actions=Counter()
    for name,raw in db.execute('SELECT name,definition FROM predicates.timer WHERE s=? ORDER BY k',(s,)):
        d=json.loads(raw)
        action='reject' if not concrete(name) or d['duration']<0 else 'remove' if d['duration']==0 else 'conditional' if d['activationCondition'] else 'request'
        actions[action]+=1
        defs[name].append(dict(d,registration=action))
    checks=[]
    for k,ctx in db.execute("SELECT k,context FROM decisions.review WHERE s=? AND decisionMode='AICooldownCond' ORDER BY k",(s,)):
        ref=json.loads(ctx)
        alternatives=defs[ref['name']]
        require(any(r['id']==ref['id'] and r['duration']==ref['duration'] and r['activationCondition']==ref['activationCondition']
                    for r in alternatives),'Cooldown definition mismatch')
        r=_visit(db,s,k,{},(),[512],True,True,True)
        require(r['result']=='unknown' and 'registration' in r,'Cooldown scenario must remain unknown without a policy')
        checks.append(dict(id=str(k),name=r['name'],at=r['at'],timer=ref['name'],record=ref['record'],definition=ref['id'],
                           inverted=values(r['fields'])['invert'],sameNameDefinitions=len(alternatives),registration=r['registration']['action'],
                           required='Observe owner timer state and establish the native comparison. Registration alone does not decide the condition.'))
    return dict(definitions=sum(map(len,defs.values())),names=len(defs),actions=actions,checks=checks,byName=defs,
                caveat='AIActionHelper.StartCooldown requests, skips or removes timers. AIScriptUtils.CheckCooldownConditions is native. The earlier scenario policy remains explicit.')


def summary(db,src,labels,s,pins,previous):
    expected={int(k) for group in previous['remainingIds'].values() for k in group}
    stored=list(map(tuple,db.execute('SELECT * FROM predicates.predicate WHERE s=? ORDER BY k',(s,))))
    require(stored==list(audit(db,src,labels,s)) and {x[1] for x in stored}==expected,'Previous unresolved set or evidence changed')
    require(list(map(tuple,db.execute('SELECT * FROM predicates.timer WHERE s=? ORDER BY k',(s,))))==list(timers(src,s)),'Timer evidence drift')
    groups=Counter()
    byhandler=defaultdict(Counter)
    ids=defaultdict(list)
    ledger=[]
    linked=0
    recovered=0
    for _,k,mode,group,why,required,raw in stored:
        ctx=json.loads(raw)
        out=_visit(db,s,k,{},(),[512],True,True,True)
        require(out['result']=='unknown' and out['mode']==(mode or 'boundary'),'Missing input or classification error for '+str(k))
        recovered+=len(ctx['recovered'])
        if mode:
            groups[group]+=1
            byhandler[mode]['newlyModelled']+=1
        else:
            row={key:out[key] for key in ('id','name','handler','at','kind','fields','inbound')}
            ledger.append(dict(row,reason=why,required=required,callers=ctx['callers']))
            ids[why].append(str(k))
            linked+=int(ctx['inbound']>0)
            byhandler[out['handler']]['remainingBoundary']+=1
    reasons={k:len(v) for k,v in sorted(ids.items(),key=lambda item:(-len(item[1]),item[0]))}
    ledger.sort(key=lambda x:(-x['inbound'],x['handler'],x['id']))
    cases_list=list(examples(db,s))
    require(len(cases_list)==len(cases()),'An example is absent from this edition')
    timer=timer_summary(db,s)
    counts=dict(previousBoundary=len(expected),newlyModelled=sum(groups.values()),remainingBoundary=len(ledger),
                controls=len(cases_list)*3,examples=len(cases_list),missingInputReplays=len(stored),
                linkedResidual=linked,noIndexedCaller=len(ledger)-linked,records=previous['counts']['records'],
                recoveredFields=recovered,suppliedPolicy=len(timer['checks']),timerDefinitions=timer['definitions'],
                timerNames=timer['names'],**groups)
    require(len(expected)==counts['newlyModelled']+len(ledger)==previous['counts']['remainingBoundary'],'Predicate accounting mismatch')
    require(counts['suppliedPolicy']==previous['counts']['suppliedPolicy'],'Cooldown coverage changed')
    notes=(f"{sum(groups.values())} more records have scenario rules. Of {len(ledger)} still open, {linked} have a recorded TweakDB caller. "
           f"All {len(expected)} newly reviewed records remain unknown without observations. The {len(timer['checks'])} native timer checks are tracked separately.")
    findings=[
        dict(title='Which records still matter to other records?',detail=f"{linked} open conditions have incoming TweakDB references. The other {counts['noIndexedCaller']} have no caller in this reference table. Script, native or dynamically constructed callers remain possible."),
        dict(title='The same target must be hit in time',detail='The Rook example accepts two hits exactly half a second apart. A longer gap, a miss or a different target restarts the streak. Every multiple of the required count qualifies.'),
        dict(title='Weapon charge depends on player stats',detail='The stock overcharge threshold starts at 49 and adds 25 times each of two player stats. With only the full charge stat enabled, charge must exceed 74.'),
        dict(title='Each squad member resolves a target',detail='The closest and furthest checks compare the absolute difference between distance and the stored ring radius. Selection order matters when distances tie.'),
        dict(title='Timer registration and native selection',detail=f"{timer['definitions']} timer definitions share {timer['names']} names. A negative duration skips registration. Zero requests removal. Positive durations may require an activation gate. The native selector still has no script body."),
        dict(title='Dictionary evidence',detail=f"{recovered} additional fields were confirmed by exact full name, reproduced ID and a matching stored flat. The loot visualizer tier check uses a threshold of 3.")
    ]
    return dict(sha=pins['sha'],counts=counts,examples=cases_list,summary=notes,findings=findings,byHandler=byhandler,
                remainingReasons=reasons,remainingIds=ids,residualLedger=ledger,timerEvidence=timer)


def publish(check=False):
    previous=json.loads(PRIOR.read_text('utf8'))
    data=dict(version=VERSION,generation=previous['generation'],catalogs={})
    with closing(open_readonly(PREDICATES)) as conn:
        require(conn.execute('PRAGMA quick_check').fetchone()[0]=='ok','Predicate integrity failed')
    with closing(open_readonly(DB)) as reader,closing(open_readonly(EQUIPMENT)) as src,closing(open_readonly(DICTIONARY)) as labels:
        for s,cat,ed,file,sha,ss,_ in reader.execute('SELECT * FROM source ORDER BY s'):
            folder=ROOTS[cat]/'r6/cache'
            require(sha256((folder/file).read_bytes()).hexdigest()==sha,'TweakDB changed')
            priorcat=previous['catalogs'][cat]
            prior=priorcat['editions'][ed]
            with closing(open_readonly(DB)) as db:
                idx,pins=_source(db,cat,ed)
                require(idx==s and attach(db,s,pins) and attach_decisions(db,s,pins) and attach_predicates(db,s,pins),'Study unavailable')
                require(pins['generation']==data['generation'] and pins['snapshot']==priorcat['snapshot']
                        and ss==priorcat['scriptSha'] and prior['sha']==sha,'Earlier evidence changed')
                if cat not in data['catalogs']:
                    require(sha256((folder/'final.redscripts').read_bytes()).hexdigest()==ss,'Compiled script changed')
                    data['catalogs'][cat]=dict(snapshot=pins['snapshot'],scriptSha=ss,editions={},**compiled(cat,pins))
                result=summary(db,src,labels,s,pins,prior)
                print(cat,ed,result['counts'],flush=True)
                require(search(cat,ed,'boundary',repairs=False)['total']==result['counts']['remainingBoundary'],'Historical predicate coverage mismatch')
                data['catalogs'][cat]['editions'][ed]=result
    if check:
        require(json.loads(REPORT.read_text('utf8'))==data,'Predicate report drift')
    else:
        stage=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        stage.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        os.replace(stage,REPORT)


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--check',action='store_true')
    args.add_argument('--report',action='store_true')
    opts=args.parse_args()
    with exclusive(HOME/'structures','p4-predicates'):
        if not (opts.check or opts.report):
            build()
        publish(opts.check)
