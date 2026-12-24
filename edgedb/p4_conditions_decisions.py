"""Fourth condition pass. Inputs are explicit observations at the point of evaluation."""
import json
import math
import struct
import zlib
from .storage import HOME
from .p4_conditions import _number, _combine, TRUE, FALSE, UNKNOWN, OPS
from .p4_conditions_spatial import Checks, get, values, role, vector
from .p4_conditions_extra import _event

DECISIONS=HOME/'structures/p4-decisions.sqlite'
VERSION='p4-decisions-1'
SEATS={'IsVehicleDoorLocked','IsVehicleDoorQuestLocked','CanPlayerHijackMountedNpcPrereq',
       'IsNpcMountedInSlotPrereq','IsNpcPlayingMountingAnimationPrereq'}
BOOL_INPUTS={'NPCIsCrowdPrereq':'isCrowd','IsHumanPrereq':'isHuman','NPCInScenePrereq':'inScene',
             'AIIsFromPreventionSystem':'fromPreventionSystem','AIIsFromDynamicSpawnSystem':'fromDynamicSpawnSystem',
             'AIIsHeatStage5Active':'heatStage5Active','ConnectedToBackdoorPrereq':'connectedToBackdoor',
             'NetworkBreachedPrereq':'isBreached','PlayerControlsDevicePrereq':'isDeviceControlled',
             'IsPlayerOnGroundPrereq':'onGround','NPCIsChildPrereq':'isChild',
             'NPCTrackingPlayerPrereq':'isTargetingPlayer','AIDriverCond':'isDriver'}
VEHICLE={'AIEverPerformedChase':'everPerformedChase','AIVehicleInsideInnerAreaOfAreaSpeedLimiter':'insideSpeedLimiter',
         'AIAssignedVehicleInPanicDriving':'panicDriving','AIAssignedVehicleInRace':'registeredInRace'}
HIT_TYPES={'StatPool':'statPoolToCompare','StatPoolComparison':'statPoolToCompare','Stat':'statToCompare',
           'WeaponSlot':'attachmentSlot','SourceType':'source','DamageType':'damageType',
           'ReactionPreset':'reactionPreset','InstigatorType':'instigatorType'}


def attach_decisions(db,s,src):
    if not DECISIONS.exists():
        return False
    db.execute('ATTACH DATABASE ? AS decisions',(DECISIONS.resolve().as_uri()+'?mode=ro&immutable=1',))
    row=db.execute('SELECT generation,snapshot,sha,scriptSha,version FROM decisions.source WHERE s=?',(s,)).fetchone()
    if not row or tuple(row)!=(src['generation'],src['snapshot'],src['sha'],src['scriptSha'],VERSION):
        raise ValueError('Stale decision condition index')
    src['decisionsVersion']=VERSION
    return True


def concrete(v):
    return isinstance(v,str) and v not in ('None','0','')


def classify(h,f,context):
    if h in VEHICLE or h in ('AITargetInPreventionFreeArea','AIIsShootingBlockedFromPrevention',
                             'AIWeaponLockedOnTargetCond','AISecurityCond','AISquadJustSelfFilter'):
        return 'selection'
    if h in ('HasNetworkPrereq','IsMountedByPreventionNPCPrereq','IsPuppetBreachedPrereq','IsPlayerMovingPrereq',
             'NPCDetectingPlayerPrereq'):
        return 'action'
    if h=='NPCHitSourcePrereq' and concrete(f.get('hitSource')):
        return 'hit'
    if h=='CharacterDataPrereq' and concrete(f.get('characterRecord')) or h=='NPCLocomotionTypePrereq' and concrete(f.get('locomotionType')):
        return 'other'
    if h=='HitPrereqCondition':
        t=f['type'].removeprefix('Prereqs.')
        if t in HIT_TYPES and concrete(f[HIT_TYPES[t]]):
            if t.startswith('Stat') and f['comparisonType'] not in OPS:
                return None
            return 'hit'
        if t=='TargetKilled' or t=='AmmoState' and (f['ammoState']=='LastBullet' or f['comparisonType'] in OPS):
            return 'hit'
    if h in ('HitReceivedPrereq','HitTriggeredPrereq') and f.get('conditions')==[] and not f.get('processMiss'):
        return 'hit'
    if h=='InstigatorSlotPrereq' and concrete(f['slot']) or h=='NPCHitReactionTypePrereq' and concrete(f['hitReactionType']):
        return 'hit'
    if h=='ObjectActionPrereq' and f['failureConditionPrereq']:
        return 'action'
    if h in SEATS and concrete(f.get('slotname')):
        return 'action'
    if h=='AICooldownCond' and len(f['cooldowns'])==1 and concrete(context.get('name')):
        return 'history'
    if h=='TemporalPrereq' and f['duration']>0 and f['randRange']>0:
        return 'history'
    if h=='StatPoolChangeOverTimePrereq' and f['timeFrame']>0 and f['valueToCheck']>0 and f['comparePercentage']:
        return 'history'
    if h=='ReloadFromEmptyPrereq' and f['listenedWeapons'] and f['minAmountOfAmmoReloaded']>0:
        return 'history'
    if h.endswith(('PSMPrereq','NPCStatePrereq')) and concrete(f.get('stateName')) and not h.startswith('Current'):
        return 'history'
    if h in ('AISlotCond','AIItemCond') and not f['checkAllItemsInEquipmentGroup']:
        return 'selection'
    if h in ('AICommandCond','AISquadContainsSelfCheck','AISquadFilterByAICondition','AIPercentageChanceCond',
             'AISquadMembersAmountCheck','AIActionCondition','AIHasWeapon','AICalculateLineOfSightVector',
             'AIWorkspotCond','AILookAtCond','AIVelocityDotCond','AIVelocitiesDotCond'):
        return 'selection'
    if h=='AIPreviousAttackCond' and f['previousAttackName']:
        return 'history'
    if h=='IsPlayerReachablePrereq':
        return 'action'
    if h=='AIReactionCond' and (context.get('reactionGroup') or len(f['stimType'])==1 or concrete(f['reactionBehaviorName']) or f['investigateController'] or f['thresholdValue']=='BaseStatPools.Fear'):
        return 'selection'
    if h=='ChargedItemsPrereq' and concrete(f.get('typeOfItem')) and f['howManyCharges'] in ('Empty','Last'):
        return 'other'
    if h in BOOL_INPUTS or h=='PuppetMortalPrereq':
        return 'other'
    if any(h==kind and concrete(f.get(k)) for kind,k in [('NPCRecordHasVisualTag','visualTag'),
           ('NPCRarityPrereq','rarity'),('NPCAttitudeTowardsPlayerPrereq','attitude'),
           ('ActionTargetInDistancePrereq','target'),('ActionTargetPrereq','target')]):
        return 'other'
    return None


def inspect_item(db,s,name,f,node,sc,slot):
    if not concrete(name):
        return UNKNOWN,'Supply a stock item record name.'
    try:
        raw=name.encode('utf8')
    except UnicodeEncodeError:
        return UNKNOWN,'Supply a valid UTF-8 stock item name.'
    if len(raw)>255:
        return UNKNOWN,'Item name exceeds the stock ID length.'
    row=db.execute('SELECT k,fields FROM item WHERE s=? AND k=? AND name=?',(s,len(raw)<<32 | zlib.crc32(raw),name)).fetchone()
    if not row:
        return UNKNOWN,f'{name} could not be verified in the selected item cache.'
    fields=json.loads(row['fields'])
    props=values(fields)
    c=Checks()
    for key in ('itemType','itemCategory','evolution'):
        if isinstance(f[key],list) and f[key]:
            x=props.get(key)
            c.add(name+'.'+key,x,f[key],x in f[key] if concrete(x) else None)
        elif concrete(f[key]):
            c.eq(name+'.'+key,props.get(key) if concrete(props.get(key)) else None,f[key])
    if concrete(f['itemTag']):
        c.members(name+'.tags',props.get('tags'),[f['itemTag']])
    if concrete(f['itemID']):
        c.eq('itemID',name,f['itemID'])
    if f['triggerModes']:
        c.members('triggerModes.'+slot,get(sc,'triggerModes',slot),f['triggerModes'])
    if concrete(f.get('requestedTriggerModes')):
        c.eq('requestedTriggerModes.'+slot,get(sc,'requestedTriggerModes',slot),f['requestedTriggerModes'])
    if not c.rows:
        c.eq(name+' is present',True,True)
    node['item']=dict(id=str(row['k']),name=name,fields=fields,slot=slot)
    return c.finish(node)


def inventory(db,s,sc,h,f,node):
    actor=role(f,'target') if h=='AISlotCond' else 'Owner'
    obs=get(sc,'actors',actor)
    group=f['equipmentGroup']
    if concrete(group):
        items=get(obs,'equipmentGroups',group)
        label=f'actors.{actor}.equipmentGroups.{group}'
    else:
        items=get(obs,'inventory')
        label=f'actors.{actor}.inventory'
    if h=='AISlotCond' and not concrete(group):
        slot=f['slot']
        if f['checkIfEmptySlotIsSpawningItem']!=-1:
            c=Checks()
            c.eq('emptySpawning.'+slot,get(obs,'emptySpawning',slot),bool(f['checkIfEmptySlotIsSpawningItem']))
            return c.finish(node)
        slots=get(obs,'equipment')
        if not isinstance(slots,dict) or slot not in slots:
            return UNKNOWN,f'Supply actors.{actor}.equipment.{slot} as a stock item name or null.'
        name=slots[slot]
        if name is None:
            return FALSE,f'{slot} is explicitly empty.'
        return inspect_item(db,s,name,f,node,obs,slot)
    if not isinstance(items,list) or len(items)>256:
        return UNKNOWN,f'Supply {label} as an ordered list of at most 256 entries.'
    if not items:
        return FALSE,label+' is empty.'
    if h=='AISlotCond':
        results=[]
        for item in items:
            slot,name=get(item,'slot'),get(item,'item')
            slots=get(obs,'equipment')
            ok=concrete(slot) and concrete(name) and isinstance(slots,dict) and slot in slots
            match=slots[slot]==name if ok and (slots[slot] is None or concrete(slots[slot])) else None
            if match:
                return TRUE,f'{name} from {group} is equipped in {slot}.'
            results.append(match)
        if None in results:
            return UNKNOWN,f'Supply {label} as slot and item pairs with corresponding equipment entries.'
        return FALSE,f'No item in {group} matched the observed equipment slots.'
    if concrete(group):
        result,reason=inspect_item(db,s,items[0],f,node,obs,None)
        return result,'The first entry of '+group+' is checked. '+reason
    unknown=None
    for name in items:
        result,reason=inspect_item(db,s,name,f,node,obs,None)
        if result==TRUE:
            return TRUE,reason
        if result==UNKNOWN:
            unknown=reason
    if unknown:
        node.pop('item',None)
        node.pop('observations',None)
        return UNKNOWN,unknown
    return FALSE,f'No matching item among {len(items)} inventory entries.'


def hit_test(sc,h,f,node,c):
    if h in ('HitReceivedPrereq','HitTriggeredPrereq'):
        rule=dict(event={k:f[k] for k in ('callbackType','pipelineType','pipelineStage')},ignoreWave=f.get('ignoreSelfInflictedPressureWave') is True)
        result,reason,node['observations']=_event(rule,sc,[])
        return result,reason
    if h=='InstigatorSlotPrereq':
        c.eq('hit.instigatorSlot',get(sc,'hit','instigatorSlot'),f['slot'])
    elif h=='NPCHitSourcePrereq':
        c.eq('hit.source',get(sc,'hit','source'),f['hitSource'])
    elif h=='NPCHitReactionTypePrereq':
        c.eq('hit.reactionType',get(sc,'hit','reactionType'),f['hitReactionType'])
    else:
        t=f['type'].removeprefix('Prereqs.')
        if t.startswith('Stat'):
            subject=f.get('objectToCheck',f.get('comparisonSource'))
            name=f[HIT_TYPES[t]]
            group='stats' if t=='Stat' else 'pools'
            target=f.get('valueToCheck')
            if t=='StatPoolComparison':
                key=f['comparisonTarget']
                target=get(sc,'hit',key,group,name)
                if not _number(target):
                    return UNKNOWN,f'Supply hit.{key}.{group}.{name} to compare against {subject}.'
            c.test(f'hit.{subject}.{group}.{name}',get(sc,'hit',subject,group,name),f['comparisonType'],target)
        elif t=='AmmoState':
            ammo=get(sc,'hit','remainingAmmo')
            if f['ammoState']=='LastBullet':
                c.test('hit.remainingAmmo',ammo,'LessOrEqual',0)
            else:
                cap=get(sc,'hit','capacity')
                if not (_number(ammo) and _number(cap) and cap>0 and 0<=ammo<=cap):
                    return UNKNOWN,'Supply hit.remainingAmmo and positive hit.capacity.'
                ratio=struct.unpack('<f',struct.pack('<f',ammo/cap))[0]
                c.test('hit.remainingAmmo / hit.capacity',ratio,f['comparisonType'],f['ratioToCompare'])
        elif t=='DamageType':
            name=f['damageType']
            c.test('hit.damage.'+name,get(sc,'hit','damage',name),'Greater',0)
        elif t=='TargetKilled':
            same=get(sc,'hit','sameAsLastTarget')
            if type(same)!=bool:
                return UNKNOWN,'Supply hit.sameAsLastTarget to exclude a duplicate callback.'
            if same:
                node['skipInvert']=True
                return FALSE,'A repeated target is rejected before inversion.'
            c.eq('hit.killedOrDefeated',get(sc,'hit','killedOrDefeated'),True)
        else:
            field={'InstigatorType':'instigatorType','ReactionPreset':'reactionGroup','SourceType':'sourceType','WeaponSlot':'weaponSlot'}[t]
            c.eq('hit.'+field,get(sc,'hit',field),f[HIT_TYPES[t]])
            if t=='WeaponSlot':
                node['skipInvert']=True
        if f['onlyOncePerShot']:
            c.eq('hit.firstEligible.'+node['id'],get(sc,'hit','firstEligible',node['id']),True)
    return c.finish(node)


def history(sc,h,f,node,c,ctx):
    if h=='AICooldownCond':
        key=ctx['name']
        obs=get(sc,'cooldowns',key)
        policy=get(obs,'policy')
        now,expires=get(obs,'now'),get(obs,'expires')
        if policy not in ('active','ready') or not all(_number(x) for x in (now,expires)):
            return UNKNOWN,f'Supply cooldowns.{key} with now, expires and a policy of active or ready. The native polarity is unknown.'
        node['policy']=policy
        c.test(f'cooldowns.{key}.now',now,'Less' if policy=='active' else 'GreaterOrEqual',expires)
        result,why=c.finish(node)
        return result,f'Using supplied {policy} policy for {key}. Native polarity is unverified. '+why
    if h=='AIPreviousAttackCond':
        name=get(sc,'previousAttack','name')
        c.add('previousAttack.name',name,f['previousAttackName'],name in f['previousAttackName'] if isinstance(name,str) else None)
        if f['timeWindow']>=0:
            c.span('previousAttack.elapsed',get(sc,'previousAttack','elapsed'),[0,f['timeWindow']])
    elif h=='TemporalPrereq':
        duration=get(sc,'timer','sampledDuration')
        if not _number(duration) or abs(duration-f['duration'])>f['randRange']:
            return UNKNOWN,'Supply timer.sampledDuration in the stored random interval.'
        c.test('timer.lapsedTime',get(sc,'timer','lapsedTime'),'GreaterOrEqual',duration)
    elif h=='StatPoolChangeOverTimePrereq':
        key=f['statPoolType']
        events=get(sc,'poolEventsSinceReset',key)
        if not isinstance(events,list) or not events:
            return UNKNOWN,f'Supply poolEventsSinceReset.{key} as [time, oldPercent, newPercent] rows ending at the callback.'
        deltas=[]
        for row in events:
            if not vector(row) or not 0<=row[1]<=100 or not 0<=row[2]<=100 or deltas and row[0]<deltas[-1][0]:
                return UNKNOWN,'Each callback needs chronological time and valid percentages.'
            t,old,new=row
            delta=(new-old) if f.get('checkGain') else (old-new)
            deltas.append((t,max(0,delta)))
        if deltas[-1][1]==0:
            return UNKNOWN,'This callback supplies no change in the requested direction.'
        start,total=0,0
        for i,(t,delta) in enumerate(deltas):
            while t-deltas[start][0]>=f['timeFrame']:
                total-=deltas[start][1]
                start+=1
            total+=delta
            if total>=f['valueToCheck'] and i+1<len(deltas):
                return UNKNOWN,'A previous event already met the threshold. Supply only events since that reset.'
        c.test(f'{key} change in the last {f["timeFrame"]} seconds',total,'GreaterOrEqual',f['valueToCheck'])
    elif h=='ReloadFromEmptyPrereq':
        weapon=get(sc,'reload','weapon')
        c.add('reload.weapon',weapon,f['listenedWeapons'],weapon in f['listenedWeapons'] if concrete(weapon) else None)
        c.eq('reload.inventoryChanged',get(sc,'reload','inventoryChanged'),False)
        c.eq('reload.before',get(sc,'reload','before'),0)
        c.test('reload.after',get(sc,'reload','after'),'GreaterOrEqual',f['minAmountOfAmmoReloaded'])
    else:
        key=h.removesuffix('Prereq')
        state=f['stateName']
        current=get(sc,'states',key)
        if f.get('previousState'):
            c.eq('previousStates.'+key,get(sc,'previousStates',key),state)
        if f.get('previousState') or not f.get('isInState'):
            c.add('states.'+key,current,'anything except '+state,current!=state if concrete(current) else None)
        else:
            c.eq('states.'+key,current,state)
    return c.finish(node)


def direction(sc,h,f,node,c):
    if h=='AIVelocityDotCond':
        a,b=role(f,'velocityTarget'),role(f,'positionTarget')
        pos,goal=get(sc,'positions',a),get(sc,'positions',b)
        if not vector(pos) or not vector(goal):
            return UNKNOWN,f'Supply positions for {a} and {b}.'
        v1=get(sc,'velocities',a)
        v2=[y-x for x,y in zip(pos,goal,strict=True)]
    else:
        a,b=role(f,'firstTarget'),role(f,'secondTarget')
        v1,v2=get(sc,'velocities',a),get(sc,'velocities',b)
    if not vector(v1) or not vector(v2):
        return UNKNOWN,'Supply velocities over the recorded time periods.'
    denom=math.hypot(*v1[:2])*math.hypot(*(v2 if h=='AIVelocityDotCond' else v2[:2]))
    if not denom:
        return UNKNOWN,'No direction exists for a zero vector.'
    dot=max(-1,min(1,(v1[0]*v2[0]+v1[1]*v2[1])/denom))
    c.span('direction dot product',dot,f['dotRange'],-1)
    return c.finish(node)


def reach(sc,f,node,c):
    nav=get(sc,'reachability',node['name'])
    if f['checkForRMA']:
        c.eq('inRestrictedMovementArea',get(nav,'inRestrictedMovementArea'),True)
        if f['checkOnlyRMA']:
            return c.finish(node)
    if max(f['verticalTolerance'],f['horizontalTolerance'])<=0:
        c.eq('pathFound',get(nav,'pathFound'),True)
    else:
        point,goal=get(nav,'closestReachable'),get(nav,'destination')
        if isinstance(nav,dict) and 'closestReachable' in nav and point is None:
            return FALSE,'Navigation returned no closest reachable point.'
        if not vector(point) or not vector(goal):
            return UNKNOWN,f'Supply reachability.{node["name"]} with closestReachable and destination coordinates.'
        c.test('horizontal gap',math.dist(point[:2],goal[:2]),'LessOrEqual',f['horizontalTolerance'])
        c.test('destination height minus closest height',goal[2]-point[2],'LessOrEqual',f['verticalTolerance'])
    return c.finish(node)


def apply_decision(db,s,sc,node):
    row=db.execute('SELECT * FROM decisions.review WHERE s=? AND k=?',(s,int(node['id']))).fetchone()
    if not row or not row['decisionMode']:
        return UNKNOWN,'Still unresolved. '+(row['why'] if row else 'Missing review entry.')
    h=node['handler']
    f=values(node['fields'])
    node['mode']=row['decisionMode']
    ctx=json.loads(row['context'])
    if ctx:
        node['reference']=ctx
    c=Checks()
    if row['category']=='history':
        return history(sc,h,f,node,c,ctx)
    if row['category']=='hit':
        return hit_test(sc,h,f,node,c)
    if h in ('AISlotCond','AIItemCond'):
        return inventory(db,s,sc,h,f,node)
    if h=='AIHasWeapon':
        slot='AttachmentSlots.WeaponRight'
        actor=get(sc,'actors','Owner')
        return inspect_item(db,s,get(actor,'equipment',slot),dict(f,evolution='0',triggerModes=[],itemID='0'),node,actor,slot)
    if h=='ObjectActionPrereq':
        if len(node['children'])!=len(f['failureConditionPrereq']):
            return UNKNOWN,'Missing prerequisite links.'
        result,why=_combine('AND',node['children'])
        return result,'Target prerequisite group. '+why+' Failure message '+str(f.get('failureExplanation','unavailable'))+'.'
    if h in ('AISquadFilterByAICondition','AIActionCondition'):
        result,why=_combine('forward',node['children'])
        return result,'Single candidate gate only. '+why
    if h=='IsPlayerReachablePrereq':
        return reach(sc,f,node,c)
    if h in SEATS:
        label='seats.'+f['slotname']
        seat=get(sc,'seats',f['slotname'])
        props={'IsVehicleDoorLocked':dict(doorState='Locked'),'IsVehicleDoorQuestLocked':dict(doorState='QuestLocked'),
               'IsNpcMountedInSlotPrereq':dict(occupiedByNPC=True,activePassenger=True),
               'IsNpcPlayingMountingAnimationPrereq':dict(occupied=True,occupiedByNPC=False),
               'CanPlayerHijackMountedNpcPrereq':dict(activePassenger=True,attitude='AIA_Neutral')}
        for k,expected in props[h].items():
            c.eq(label+'.'+k,get(seat,k),expected)
        result,why=c.finish(node)
        if f['isCheckInverted']:
            return {TRUE:FALSE,FALSE:TRUE,UNKNOWN:UNKNOWN}[result],why+' The stored seat check is inverted.'
        return result,why
    if h=='AISquadJustSelfFilter':
        me=get(sc,'squad','selfId')
        who=get(sc,'squad','candidate')
        if not concrete(me) or not concrete(who):
            return UNKNOWN,'Supply squad.selfId and squad.candidate for this candidate test.'
        c.eq('squad.candidate',who,me)
    elif h in VEHICLE:
        key=role(f,'vehicle')
        prop=VEHICLE[h]
        c.eq(f'actors.{key}.{prop}',get(sc,'actors',key,prop),True)
    elif h=='AIIsShootingBlockedFromPrevention':
        for key in ('isPrevention','shootingFromVehicleBlocked'):
            c.eq(key,get(sc,key),True)
    elif h=='AITargetInPreventionFreeArea':
        key=role(f,'target')
        c.eq('actors.'+key+'.inPreventionFreeArea',get(sc,'actors',key,'inPreventionFreeArea'),True)
    elif h=='AIWeaponLockedOnTargetCond':
        c.eq('lockedOnTarget.'+f['weaponSlot'],get(sc,'lockedOnTarget',f['weaponSlot']),True)
    elif h=='AISecurityCond':
        if f['isConnected']>=0:
            c.eq('connectedToSecurity',get(sc,'connectedToSecurity'),bool(f['isConnected']))
        if concrete(f['areaType']):
            c.eq('securityAreaType',get(sc,'securityAreaType'),f['areaType'])
    elif h=='HasNetworkPrereq':
        link,backdoor,slaves=(get(sc,k) for k in ('connectedToBackdoor','isBackdoor','hasSlaveDevices'))
        direct=backdoor is True and slaves is True
        if link is True or direct:
            return TRUE,'A backdoor connection or a backdoor with slave devices was supplied.'
        if link is False and (backdoor is False or slaves is False):
            return FALSE,'Neither network route is present.'
        return UNKNOWN,'Supply connectedToBackdoor, isBackdoor and hasSlaveDevices.'
    elif h=='IsMountedByPreventionNPCPrereq':
        c.eq('vehicle.isPrevention',get(sc,'vehicle','isPrevention'),not f['isCheckInverted'])
    elif h=='IsPuppetBreachedPrereq':
        c.eq('isBreached',sc.get('isBreached'),f['isBreached'])
    elif h=='IsPlayerMovingPrereq':
        c.eq('isMoving',sc.get('isMoving'),f.get('isMoving',True))
    elif h=='NPCDetectingPlayerPrereq':
        threshold=f.get('percentage',0)
        c.test('detectionPercent',get(sc,'detectionPercent'),'GreaterOrEqual' if threshold else 'Greater',threshold)
    elif h=='CharacterDataPrereq':
        c.eq('characterRecord',sc.get('characterRecord'),f['characterRecord'])
    elif h=='NPCLocomotionTypePrereq':
        c.eq('locomotionType',sc.get('locomotionType'),f['locomotionType'])
    elif h in ('AISquadContainsSelfCheck','AISquadMembersAmountCheck'):
        members=get(sc,'squad','members')
        if not isinstance(members,list) or not all(concrete(x) for x in members):
            return UNKNOWN,'Supply squad.members as an array of candidate IDs.'
        if h=='AISquadContainsSelfCheck':
            me=get(sc,'squad','selfId')
            if not concrete(me):
                return UNKNOWN,'Supply squad.selfId.'
            c.members('squad.members',members,[me])
        else:
            size=len(members)-int(not f['countSelf'])
            if f['minAmount']>0:
                c.test('member count',size,'GreaterOrEqual',f['minAmount'])
            if f['maxAmount']>0:
                c.test('member count',size,'LessOrEqual',f['maxAmount'])
    elif h=='AIPercentageChanceCond':
        roll=sc.get('roll')
        if type(roll)!=int or not 0<=roll<100:
            return UNKNOWN,'Supply roll as an integer between 0 and 99.'
        c.test('roll',roll,'Less',f['successProbability'])
    elif h=='AICommandCond':
        actor=role(f,'target')
        obs=get(sc,'actors',actor)
        c.members('actors.'+actor+'.commands',get(obs,'commands'),f['hasCommands'])
        ignore,combat=get(obs,'ignoreInCombatMoveCommand'),get(obs,'isInCombat')
        active=False if ignore is False or combat is False else True if ignore is True and combat is True else None
        c.eq('move command suppressed in combat',active,False)
    elif h=='AILookAtCond':
        actor=role(f,'target')
        c.eq('rightArmLookAtLimitReached',get(sc,'actors',actor,'rightArmLookAtLimitReached'),f['rightArmLookAtActive'])
    elif h=='AIWorkspotCond':
        if f['isInWorkspot']==-1:
            c.eq('free investigation workspot',get(sc,'actors',role(f,'workspotObj'),'freeInvestigationWorkspot'),True)
        else:
            c.eq('workspot.active',get(sc,'workspot','active'),True)
            c.eq('workspot.currentCover',get(sc,'workspot','currentCover'),False)
            c.eq('workspot.enteringOrLeavingCover',get(sc,'workspot','enteringOrLeavingCover'),False)
            result,why=c.finish(node)
            if f['isInWorkspot']==0:
                return {TRUE:FALSE,FALSE:TRUE,UNKNOWN:UNKNOWN}[result],why+' The check requests absence.'
    elif h=='AIReactionCond':
        reaction=sc.get('reaction')
        if 'reactionGroup' in ctx:
            c.eq('reaction.group',get(reaction,'group'),ctx['reactionGroup'])
        if f['stimType']:
            c.eq('reaction.stimType',get(reaction,'stimType'),f['stimType'][0])
        if f['investigateController']:
            c.eq('reaction.investigateController',get(reaction,'investigateController'),True)
        if concrete(f['reactionBehaviorName']):
            name=get(reaction,'behavior')
            wanted=f['reactionBehaviorName']
            c.add('reaction.behavior',name,wanted,wanted in name if concrete(name) else None)
        if f['validStimPosition']:
            pos=get(reaction,'position')
            c.add('reaction.position',pos,'nonzero',any(pos) if vector(pos) else None)
        if f['thresholdValue']=='BaseStatPools.Fear':
            threshold=get(reaction,'fearThreshold')
            c.test('reaction.fearThreshold',threshold,'NotEqual',0)
            c.test('reaction.fear',get(reaction,'fear'),'GreaterOrEqual',threshold)
    elif h in ('AIVelocityDotCond','AIVelocitiesDotCond'):
        return direction(sc,h,f,node,c)
    elif h=='AICalculateLineOfSightVector':
        query={}
        for key in ('startPosition','endPosition'):
            name=role(f,key)
            pos=get(sc,'positions',name)
            if not vector(pos):
                return UNKNOWN,'Supply positions.'+name
            c.add('positions.'+name,pos,'nonzero',any(pos))
            query[key]=[x+y for x,y in zip(pos,f[key+'Offset'],strict=True)]
        node['query']=dict(query,includeNonPenetrable=not f['ignoreNonPenetrableObj'])
        c.eq('positionVisible',get(sc,'positionVisible',node['name']),True)
    elif h=='ChargedItemsPrereq':
        key=f['typeOfItem']
        points=get(sc,'charges',key,'roundedPoints')
        cost=get(sc,'charges',key,'useCost')
        if type(points)!=int or points<0 or not _number(cost) or cost<=0:
            return UNKNOWN,f'Supply charges.{key}.roundedPoints and positive useCost.'
        if f['howManyCharges']=='Last':
            c.test('charges',points/cost,'GreaterOrEqual',1)
        c.test('charges',points/cost,'Less',1 if f['howManyCharges']=='Empty' else 2)
    elif h=='NPCRecordHasVisualTag':
        tags=sc.get('visualTags')
        if not isinstance(tags,list) or not all(concrete(v) for v in tags):
            return UNKNOWN,'Supply visualTags.'
        c.eq('visualTags includes '+f['visualTag'],f['visualTag'] in tags,f['hasTag'])
    elif h=='NPCRarityPrereq':
        c.eq('npcRarity',sc.get('npcRarity'),f['rarity'])
    elif h=='NPCAttitudeTowardsPlayerPrereq':
        c.eq('attitudeTowardsPlayer',sc.get('attitudeTowardsPlayer'),f['attitude'])
    elif h=='PuppetMortalPrereq':
        mode=sc.get('godMode')
        c.add('godMode',mode,'mortal',mode not in ('Immortal','Invulnerable') if mode in ('Immortal','Invulnerable','Mortal','None') else None)
    elif h in BOOL_INPUTS:
        key=BOOL_INPUTS[h]
        c.eq(key,sc.get(key),True)
    elif h in ('ActionTargetInDistancePrereq','ActionTargetPrereq'):
        key=role(f,'target')
        if h=='ActionTargetPrereq':
            c.eq('actors.'+key+'.present',get(sc,'actors',key,'present'),True)
        else:
            dist=get(sc,'stats',f['distanceStat']) if concrete(f['distanceStat']) else f['distance']
            p,q=get(sc,'positions','Owner'),get(sc,'positions',key)
            c.test('distance to '+key,math.dist(p,q) if vector(p) and vector(q) else None,'Less',dist)
    return c.finish(node)
