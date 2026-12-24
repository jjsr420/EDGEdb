"""Later condition evidence. Empty fields and unresolved native behavior stay explicit."""
from contextlib import closing
import json
import math

from .storage import HOME,open_readonly
from .p4_conditions import DB,TRUE,FALSE,UNKNOWN,_source,_number,_bool
from .p4_conditions_spatial import attach,Checks,values,get,vector
from .p4_conditions_decisions import attach_decisions,concrete
from .p4_conditions_predicates import attach_predicates,route

REPAIR=HOME/'structures/repair-conditions.sqlite'
VERSION='repair-conditions-1'
KINDS=('','all','open','linked','modelled','observed','timer')


def attach_repair(db,s,src):
    if not REPAIR.exists():
        return False
    db.execute('ATTACH DATABASE ? AS repair',(REPAIR.resolve().as_uri()+'?mode=ro&immutable=1',))
    row=db.execute('SELECT generation,snapshot,sha,scriptSha,version FROM repair.source WHERE s=?',(s,)).fetchone()
    if not row or tuple(row)!=(src['generation'],src['snapshot'],src['sha'],src['scriptSha'],VERSION):
        raise ValueError('Stale condition repair evidence')
    src['repairVersion']=VERSION
    return True


def search_repair(catalog,edition,q='',kind='',limit=30,offset=0):
    if (kind not in KINDS or not isinstance(q,str) or len(q)>256 or '\0' in q or type(limit)!=int
            or type(offset)!=int or not 1<=limit<=100 or not 0<=offset<=10000000):
        raise ValueError('Invalid repair scope, query or page')
    with closing(open_readonly(DB)) as db:
        s,pins=_source(db,catalog,edition)
        if not (attach(db,s,pins) and attach_decisions(db,s,pins) and attach_predicates(db,s,pins) and attach_repair(db,s,pins)):
            raise ValueError('Incomplete repair indexes')
        filters={'open':"state='open'",'linked':"state='open' AND inbound>0",
                 'modelled':"state IN ('observed','modelled')",'observed':"state='observed'",'timer':"state='timer'"}
        where=' FROM repair.review WHERE s=? AND ('+filters.get(kind,'1')+') AND instr(lower(payload),lower(?))>0'
        args=(s,q.strip())
        total=db.execute('SELECT count(*)'+where,args).fetchone()[0]
        rows=db.execute("SELECT payload"+where+" ORDER BY (state='open') DESC,inbound DESC,k LIMIT ? OFFSET ?",(*args,limit,offset))
        return dict(source=pins,total=total,rows=[json.loads(x[0]) for x in rows],limit=limit,offset=offset)


def route_repair(db,s,sc,node,stack,budget):
    if node['handler']=='AICooldownCond':
        sc=timer_scenario(db,s,sc,node)
    row=db.execute("SELECT payload FROM repair.review WHERE s=? AND k=? AND state!='timer'",(s,int(node['id']))).fetchone()
    if row is None:
        return route(db,s,sc,node,stack,budget)
    review=json.loads(row[0])
    node.update(mode=review['mode'],fields=review['fields'],inbound=review['inbound'],evidence=review['evidence'],
                required=review['required'],repairState=review['state'])
    return decide(node,sc,values(node['fields']),review)


def timer_scenario(db,s,sc,node):
    """Compute a nominal window from an explicitly observed successful timer registration."""
    if 'registeredTimers' not in sc:
        return sc
    ctx=json.loads(db.execute('SELECT context FROM decisions.review WHERE s=? AND k=?',(s,int(node['id']))).fetchone()[0])
    name=ctx['name']
    event=get(sc,'registeredTimers',name)
    source,start,now=(get(event,k) for k in ('definition','startedAt','now'))
    if not concrete(source) or not all(_number(x) for x in (start,now)) or not 0<=start<=now:
        node['timerWindow']=dict(reason='Supply the last accepted definition, startedAt and now in simulation seconds.')
        return sc
    variants=[json.loads(x[0]) for x in db.execute('SELECT definition FROM predicates.timer WHERE s=? AND name=?',(s,name))]
    hit=[t for t in variants if source in (t['id'],t['record']) and t['duration']>0]
    if len(hit)!=1:
        node['timerWindow']=dict(reason='The claimed timer must use one matching positive-duration definition from this edition.')
        return sc
    ref=hit[0]
    end=start+ref['duration']
    node['timerWindow']=dict(name=name,definition=ref['id'],record=ref['record'],startedAt=start,now=now,
                             expires=end,duration=ref['duration'],active=now<end,
                             reason='Nominal interval after the supplied successful registration. The native selector remains unverified.')
    # Keep the previous explicit-policy API independent of this measurement.
    return sc


ENUM_ACTORS={'NPCAttitudeTowardsPlayerPrereq':'attitudeTowardsPlayer','NPCHitReactionTypePrereq':'hit.reactionType',
             'NPCHitSourcePrereq':'hit.source','NPCLocomotionTypePrereq':'locomotionType',
             'NPCRarityPrereq':'npcRarity','NPCReactionPresetPrereq':'reactionPreset'}
ENUM_HITS={'AttackType':'attackType','AttackSubType':'attackSubtype','DamageOverTimeType':'damageOverTimeType',
           'TargetNPCRarity':'rarity','TargetNPCType':'npcType','WeaponItemType':'weaponItemType',
           'WeaponEvolution':'weaponEvolution','DamageType':'damage','HitFlag':'flags',
           'DistanceCovered':'distanceCovered','AmmoState':'remainingAmmo'}
EMPTY_SWITCH={'BodyPart','InstigatorType','TargetType','SourceType','WeaponType','ReactionPreset'}
EMPTY_ACTOR={'AgentMoving','Stat','StatPool','StatPoolComparison'}
SIMPLE_HIT={'AttackTag':'attackTag','EffectNamePresent':'effectName','WeaponSlot':'attachmentSlot',
            'WeaponSource':'weaponRecordID','WeaponHasTag':'tagToCheck'}


def missing(review):
    return UNKNOWN,review['required']


def enum_lookup(obs,entry):
    """Do not turn an empty name into the first symbol or an assumed -1 sentinel."""
    table=entry['members']
    if '' in table:
        return table['']
    result=get(obs,'enumConversions',entry['enum'],'')
    return result if type(result)==int and -(1<<31)<=result<1<<31 else None


def code_for(x,entry):
    if type(x)==int and -(1<<31)<=x<1<<31:
        return x
    if concrete(x):
        return entry['members'].get(x)
    return None


def enum_compare(sc,node,review,c,path,f):
    entry=review['evidence']['conversion']
    desired=enum_lookup(sc,entry)
    if desired is None:
        return missing(review)
    key=entry['enum']
    raw=get(sc,*path)
    actual=code_for(raw,entry)
    if actual is None:
        return UNKNOWN,f'Supply {".".join(path)} as a signed 32-bit code or a declared {key} member.'
    invert_state=f.get('isInState') is False
    if f.get('previousState'):
        prev=code_for(get(sc,'previousStates',path[-1]),entry)
        c.eq('previous state code',prev,desired)
        invert_state=True
    c.add('.'.join(path),actual,('different from ' if invert_state else 'equal to ')+str(desired),
          (actual!=desired) if invert_state else (actual==desired))
    result,why=c.finish(node)
    return result,f'{key} empty-name conversion returned {desired} in this scenario. '+why


def event_check(h,sc,f,node,review,c):
    hit=sc.get('hit')
    if review['state']=='open':
        return missing(review)
    if h=='HitFlagPrereq':
        if not f['hitFlag']:
            flag=enum_lookup(sc,review['evidence']['conversion'])
            flags=get(hit,'flags')
            if flag is None or not isinstance(flags,list) or any(type(x)!=int for x in flags):
                return missing(review)
            c.eq('hit.flags contains '+str(flag),flag in flags,True)
        else:
            c.members('hit.flags',get(hit,'flags'),[f['hitFlag']])
    elif h=='GenericHitPrereq':
        c.eq('hit.selfInflictedPressureWave',get(hit,'selfInflictedPressureWave'),False)
    elif h=='TargetKilledPrereq':
        c.eq('hit.Target.kind',get(hit,'Target','kind'),'NPCPuppet')
        c.eq('hit.Target.wasJustKilledOrDefeated',get(hit,'Target','wasJustKilledOrDefeated'),True)
        return c.finish(node)
    elif h=='HitStatusEffectPresentPrereq':
        c.members('hit.Target.statusTypes',get(hit,'Target','statusTypes'),[f['statusEffect']])
        return c.finish(node)
    elif h=='HitIsMovingPrereq':
        if not concrete(get(hit,'attackType')):
            return missing(review)
        return FALSE,'The empty object selector matches none of Instigator, Source or Target. The callback exits without a puppet.'
    if h in ('GenericHitPrereq','HitFlagPrereq'):
        defaults=review['evidence']['defaults']
        for key in ('callbackType','pipelineType','pipelineStage'):
            expected=f.get(key,defaults[key])
            if (key=='pipelineType' and expected=='All') or (key=='pipelineStage' and not f.get('isSynchronous')):
                continue
            c.eq('hit.'+key,get(hit,key),expected)
        result,reason=c.finish(node)
        return result,reason+' '+review['reason']
    return missing(review)


def hit_template(sc,f,node,review,c):
    hit=sc.get('hit')
    t=f['type'].removeprefix('Prereqs.')
    if t=='WeaponSourceHasModWithTag':
        if not concrete(get(hit,'attackType')):
            return missing(review)
        return TRUE,review['reason']
    if t in EMPTY_SWITCH or t in EMPTY_ACTOR:
        if not concrete(get(hit,'attackType')):
            return missing(review)
        return FALSE,review['reason']
    if t=='TargetBreachCanGetKilledByDamage':
        if get(hit,'sameAsLastTarget') is True or get(hit,'playerInstigator') is False or get(hit,'breachFinderPresent') is False:
            return FALSE,'The script rejects a duplicate target, non-player instigator or missing breach finder before the native damage query.'
        return missing(review)
    if t in SIMPLE_HIT:
        field=SIMPLE_HIT[t]
        if t=='WeaponHasTag':
            tags=get(hit,'weaponTags')
            if not isinstance(tags,list) or not all(isinstance(x,str) for x in tags):
                return missing(review)
            c.members('hit.weaponTags',tags,[f[field]])
        elif t in ('WeaponSlot','WeaponSource'):
            raw=get(hit,field)
            if not isinstance(raw,str) or not raw.isascii() or not raw.isdecimal() or len(raw)>13 or int(raw)>=1<<40:
                return missing(review)
            c.eq('hit.'+field,int(raw),int(f[field]))
        else:
            c.eq('hit.'+field,get(hit,field),f[field])
        return c.finish(node)
    if t in ENUM_HITS and 'conversion' in review['evidence']:
        entry=review['evidence']['conversion']
        threshold=enum_lookup(sc,entry)
        if threshold is None:
            return missing(review)
        field=ENUM_HITS[t]
        raw=get(hit,field)
        if t in ('AttackSubType','AttackType','WeaponEvolution') and threshold<0:
            threshold=entry['members']['Invalid']
        if t=='DamageType':
            c.test('hit.damage.'+str(threshold),get(raw,str(threshold)),'Greater',0)
        elif t=='HitFlag':
            if not isinstance(raw,list) or not all(type(x)==int for x in raw):
                return missing(review)
            c.eq('hit.flags contains '+str(threshold),threshold in raw,not f['invertHitFlag'])
        elif t in ('DistanceCovered','AmmoState'):
            op=next((k for k,v in entry['members'].items() if v==threshold),'')
            op=op if op in ('Greater','GreaterOrEqual','Equal','NotEqual','Less') else 'LessOrEqual'
            if t=='AmmoState':
                ammo,capacity=get(hit,'remainingAmmo'),get(hit,'capacity')
                if type(ammo)!=int or type(capacity)!=int or ammo<0 or capacity<=0:
                    return missing(review)
                c.test('ammo ratio',ammo/capacity,op,min(max(f['ratioToCompare'],0),1))
            else:
                p,q=get(hit,'attackPosition'),get(hit,'targetPosition')
                if not vector(p) or not vector(q):
                    return missing(review)
                c.test('hit distance',math.dist(p,q),op,f['distanceRequired'])
        elif t=='DamageOverTimeType' and get(hit,'attackType')!='Effect':
            if concrete(get(hit,'attackType')):
                return FALSE,'Only effect attacks enter the damage-over-time type comparison.'
            return missing(review)
        else:
            actual=code_for(raw,entry)
            if actual is None:
                return missing(review)
            c.eq('hit.'+field,actual,threshold)
        return c.finish(node)
    return missing(review)


def evaluate_ai(h,sc,f,node,review,c):
    if h=='AIReactionCond':
        entry=review['evidence']
        stim=get(sc,'reaction','stimType')
        if isinstance(stim,str):
            stim=stim.removeprefix('StimTypes.')
        if not concrete(stim) or stim not in entry['stimuli']:
            return missing(review)
        actual=entry['stimuli'][stim]
        for candidate in entry['requirements']:
            c.eq('reaction.stimType compared with '+candidate['name'],actual,candidate['ordinal'])
            if actual!=candidate['ordinal']:
                break
        result,reason=c.finish(node)
        return result,'The compiled loop exits on its first mismatch. '+reason
    if h=='AIAssignedVehicleCanReachTargetCond':
        node['skipInvert']=True
        vehicle=get(sc,'actors','AssignedVehicle')
        target=get(sc,'actors','CombatTarget','present')
        if target is False or get(vehicle,'present') is False:
            return FALSE,'Target or vehicle lookup failed before the navigation call.'
        if target is True and get(vehicle,'present') is True and get(vehicle,'wheeled') is False:
            return _bool(not f['invert']),'A resolved non-wheeled vehicle returns the negated invert flag.'
        if target is True and get(vehicle,'present') is True and get(vehicle,'wheeled') is True:
            node['query']=dict(method='HasNavPathToTarget',duration=f['duration'],invert=f['invert'])
        return missing(review)
    if h=='AIStatusEffectCond':
        # Inversion is checked per active selector, before the final return.
        node['skipInvert']=True
        if get(sc,'actors','Owner','present') is False:
            return FALSE,'The owner did not resolve.'
        if get(sc,'actors','Owner','present') is True:
            return TRUE,'Both IDs are zero and no gameplay tag is set. The script reaches its final success branch.'
        return missing(review)
    return missing(review)


def callback(h,sc,f,node,review,c):
    if h in ('SetChancePrereq','RandomChancePrereq'):
        roll=sc.get('randomUnit')
        if not _number(roll) or not 0<=roll<=1:
            return missing(review)
        c.test('randomUnit',roll,'Less' if h=='SetChancePrereq' else 'Greater',f.get('setChance',.5))
    elif h=='WeaponShootPrereq':
        events=sc.get('weaponEvents')
        if not isinstance(events,list) or not events or any(x not in ('weaponChanged','reload','shoot','stateUpdate') for x in events):
            return missing(review)
        left=None
        for x in events:
            if x in ('weaponChanged','reload'):
                left=f['howManyShots']
            elif x=='shoot' and left is not None:
                left-=1
        if left is None:
            return missing(review)
        c.test('remaining attacks after the current event',left,'GreaterOrEqual',0)
    elif h=='OnOffPrereq':
        event=sc.get('lifecycleEvent')
        if event not in ('OnApplied','OnUnregister'):
            return missing(review)
        c.eq('lifecycleEvent',event,'OnApplied')
    elif h=='TemporalPrereq':
        t=get(sc,'timer','lapsedTime')
        if get(sc,'timer','callbackDelivered') is not True or not _number(t) or t<0:
            return missing(review)
        c.test('delivered callback elapsed time',t,'GreaterOrEqual',f['duration'])
    elif h=='PlayerCombatStateTimePrereq':
        t=sc.get('combatStateTime')
        if not _number(t):
            return missing(review)
        if f['minTime']>=0:
            c.test('combatStateTime',t,'GreaterOrEqual',f['minTime'])
        if f['maxTime']>=0:
            c.test('combatStateTime',t,'Less',f['maxTime'])
        if not c.rows:
            return TRUE,'Both time limits are negative. The compiled comparisons are disabled.'
    elif h=='StatPoolChangeOverTimePrereq':
        delta=get(sc,'healthCallback' if f['statPoolType']=='Health' else 'poolCallback')
        old,new=get(delta,'old'),get(delta,'new')
        if not all(_number(x) and 0<=x<=100 for x in (old,new)) or old<=new:
            return missing(review)
        return FALSE,'A qualifying loss enters the callback. A strict age below zero cannot include even the current sample.'
    elif h=='ItemSlotsFilledPrereq':
        c.eq('equipment context is a player',sc.get('isPlayer'),True)
    elif h=='ObjectActionPrereq':
        if sc.get('call')!='RPGManager.CheckPrereqs':
            return missing(review)
        return TRUE,'CheckPrereqs initializes success and the zero-length group never enters its loop. This says nothing about whether a caller checks the empty group.'
    else:
        return missing(review)
    return c.finish(node)


def decide(node,sc,f,review):
    h=node['handler']
    c=Checks()
    if h in VEHICLE:
        return vehicle(h,sc,node,review,c)
    if h in RAW_IDS:
        return resolve_id(h,sc,node,review,c)
    if h=='ChargedItemsPrereq':
        return charge_test(sc,node,review,c)
    if h=='IsNewPerkBoughtPrereq':
        key=enum_lookup(sc,review['evidence']['conversion'])
        level=get(sc,'perkLevels',str(key))
        if key is None or type(level)!=int or level<0:
            return missing(review)
        c.eq('perkLevels.'+str(key),level,f['level'])
        return c.finish(node)
    if h in ('NPCRecordHasVisualTag','EntityHasVisualTag'):
        tag=sc.get('emptyStringToName')
        tags=sc.get('visualTags')
        if not isinstance(tag,str) or not isinstance(tags,list) or not all(isinstance(x,str) for x in tags):
            return missing(review)
        c.eq('converted tag present',tag in tags,f['hasTag'])
        return c.finish(node)
    if h=='RarityOfEquippedConsumableItemPrereq':
        items=get(sc,'consumablesByTag',f['consumableItemTag'])
        if not isinstance(items,list) or not items or not concrete(items[0]) or items[0] not in review['evidence']['quality']['members']:
            return missing(review)
        ranks=('Common','CommonPlus','Uncommon','UncommonPlus','Rare','RarePlus','Epic','EpicPlus','Legendary','LegendaryPlus','LegendaryPlusPlus')
        c.test('first item combined quality',ranks.index(items[0]) if items[0] in ranks else 0,'Less',ranks.index(f['qualityLessThan']))
        return c.finish(node)
    if h=='PlayerStateMachinePrereq':
        key=get(sc,'enumConversions','','')
        if sc.get('blackboardPresent') is False:
            return FALSE,'IsFulfilled could not resolve a local blackboard.'
        if sc.get('blackboardPresent') is not True or type(key)!=int or not -(1<<31)<=key<1<<31:
            return missing(review)
        c.eq('compiled base state index',0,key)
        return c.finish(node)
    if h in ('AIReactionCond','AIStatusEffectCond','AIAssignedVehicleCanReachTargetCond'):
        return evaluate_ai(h,sc,f,node,review,c)
    if h=='HitPrereqCondition':
        return hit_template(sc,f,node,review,c)
    if h in ('HitFlagPrereq','GenericHitPrereq','HitStatusEffectPresentPrereq','TargetKilledPrereq','HitIsMovingPrereq'):
        return event_check(h,sc,f,node,review,c)
    if h in ENUM_ACTORS:
        return enum_compare(sc,node,review,c,ENUM_ACTORS[h].split('.'),f)
    if h.endswith(('PSMPrereq','NPCStatePrereq')) and 'conversion' in review['evidence']:
        return enum_compare(sc,node,review,c,['states',h.removesuffix('Prereq')],f)
    if h=='UICondition':
        if get(sc,'ui','controller')!='RipperDocGameController' or get(sc,'ui','method')!='ReadUICondition' or not f['isCustom']:
            return missing(review)
        return FALSE,'RipperDocGameController inherits inkIGameController.ReadUICondition, whose script body returns false.'
    if h=='NPCIsAggressive':
        if get(sc,'binding','NPCIsAggressive')!='NPCIsAggressivePrereq':
            return missing(review)
        c.eq('actor.IsAggressive()',get(sc,'actor','aggressive'),True)
        result,why=c.finish(node)
        return result,'Only under the explicitly supplied class binding. '+why
    if h=='HitAttackSubtypePrereq' and 'conversion' in review['evidence']:
        conv=review['evidence']['conversion']
        k=enum_lookup(sc,conv)
        hit=get(sc,'hit','attackSubtype')
        if k is None or code_for(hit,conv) is None:
            return missing(review)
        if k<0 or k==conv['members']['Invalid']:
            return FALSE,'The callback excludes Invalid attack subtypes.'
        return _bool(code_for(hit,conv)==k),'Compared the event subtype to the observed conversion.'
    if h=='AmmoStateHitTriggeredPrereq' and 'conversion' in review['evidence']:
        entry=review['evidence']['conversion']
        k=enum_lookup(sc,entry)
        ammo=get(sc,'hit','remainingAmmo')
        if k is None or type(ammo)!=int or ammo<0:
            return missing(review)
        if k==entry['members']['FirstBullet']:
            c.test('hit.remainingAmmo',ammo,'GreaterOrEqual',get(sc,'hit','capacity'))
        elif k==entry['members']['LastBullet']:
            c.eq('hit.remainingAmmo',ammo,0)
        else:
            return FALSE,'The callback has no branch for this magazine state.'
        return c.finish(node)
    return callback(h,sc,f,node,review,c)


VEHICLE={'IsVehicleDoorLocked':'doorState','IsVehicleDoorQuestLocked':'doorState',
         'IsNpcMountedInSlotPrereq':'npcOccupied and activePassenger',
         'IsNpcPlayingMountingAnimationPrereq':'occupied and npcOccupied',
         'CanPlayerHijackMountedNpcPrereq':'activePassenger and attitude'}
RAW_IDS={'CharacterDataPrereq':'characterRecordId.',
         'PlayerDoesntHaveRecipePrereq':'recipeResultIndex[createdId] after a successful recipe and crafted item lookup.',
         'PlayerDoesntHaveQuickhackPrereq':'deckHacks and shardHacks as complete lists of decimal IDs.'}


def vehicle(h,sc,node,review,c):
    context=sc.get('vehicleSlot')
    slot=get(context,'None')
    c.eq('vehicleSlot.playerPresent',get(context,'playerPresent'),True)
    c.eq('vehicleSlot.vehiclePresent',get(context,'vehiclePresent'),True)
    if h in ('IsVehicleDoorLocked','IsVehicleDoorQuestLocked'):
        state=get(slot,'doorState')
        c.eq('door state resolved from the None slot',state if concrete(state) else None,
             'Locked' if h=='IsVehicleDoorLocked' else 'QuestLocked')
    if h in ('IsNpcMountedInSlotPrereq','CanPlayerHijackMountedNpcPrereq'):
        c.eq('None.activePassenger',get(slot,'activePassenger'),True)
    if h=='CanPlayerHijackMountedNpcPrereq':
        c.eq('None.attitude',get(slot,'attitude'),'AIA_Neutral')
    if h in ('IsNpcMountedInSlotPrereq','IsNpcPlayingMountingAnimationPrereq'):
        c.eq('None.npcOccupied',get(slot,'npcOccupied'),h=='IsNpcMountedInSlotPrereq')
    if h=='IsNpcPlayingMountingAnimationPrereq':
        c.eq('None.occupied',get(slot,'occupied'),True)
    return c.finish(node)


def raw_id(v):
    return isinstance(v,str) and v.isascii() and v.isdecimal() and len(v)<=13 and int(v)<1<<40 and v==str(int(v))


def resolve_id(h,sc,node,review,c):
    key=sc.get('createdId')
    if not raw_id(key):
        return missing(review)
    if h=='CharacterDataPrereq':
        if not raw_id(sc.get('characterRecordId')):
            return missing(review)
        c.eq('characterRecordId',sc['characterRecordId'],key)
    elif h=='PlayerDoesntHaveRecipePrereq':
        idx=get(sc,'recipeResultIndex',key)
        if type(idx)!=int:
            return missing(review)
        c.test('CraftBook.GetRecipeIndex on the crafted item',idx,'Less',0)
    else:
        deck,shards=sc.get('deckHacks'),sc.get('shardHacks')
        if not isinstance(deck,list) or not isinstance(shards,list) or not all(raw_id(x) for x in deck+shards):
            return missing(review)
        c.eq('ID in deck or software shard inventory',key in deck+shards,False)
    return c.finish(node)


def charge_test(sc,node,review,c):
    evidence=review['evidence']
    def label(entry):
        code=enum_lookup(sc,entry)
        return next((name for name,v in entry['members'].items() if v==code),None)
    item,amount=label(evidence['item']),label(evidence['quantity'])
    if item is None or amount is None:
        return missing(review)
    current,maximum=(get(sc,'charges',item,k) for k in ('current','maximum'))
    if not all(_number(x) and x>=0 for x in (current,maximum)):
        return missing(review)
    if amount=='Empty':
        c.test(item,current,'Less',1)
    elif amount=='Last':
        c.test(item,current,'GreaterOrEqual',1)
        c.test(item,current,'Less',2)
    elif amount=='FirstFromTop':
        c.test(item,current,'Greater',maximum-1)
        c.test(item,current,'LessOrEqual',maximum)
    elif amount=='Max':
        c.test(item,current,'Equal',maximum)
    return c.finish(node)

