"""Bounded final-pass predicates. Each scenario describes one actor at one callback."""
import json
import math
from .storage import HOME
from .p4_conditions import _number,_visit,_combine,_bool,TRUE,FALSE,UNKNOWN
from .p4_conditions_spatial import values,get,Checks,role,vector
from .p4_conditions_decisions import apply_decision,concrete
from .p4_conditions_extra import _event

PREDICATES=HOME/'structures/p4-predicates.sqlite'
VERSION='p4-predicates-1'


def attach_predicates(db,s,src):
    if not PREDICATES.exists():
        return False
    db.execute('ATTACH DATABASE ? AS predicates',(PREDICATES.resolve().as_uri()+'?mode=ro&immutable=1',))
    row=db.execute('SELECT generation,snapshot,sha,scriptSha,version FROM predicates.source WHERE s=?',(s,)).fetchone()
    if not row or tuple(row)!=(src['generation'],src['snapshot'],src['sha'],src['scriptSha'],VERSION):
        raise ValueError('Stale predicate index')
    src['predicateVersion']=VERSION
    return True


def registration(db,s,sc,ref,stack,budget):
    """AIActionHelper.StartCooldown with a valid owner and script context, before native registration."""
    duration=ref['duration']
    if not concrete(ref['name']) or duration<0:
        return dict(action='reject',reason='A negative duration or invalid name skips registration.')
    if duration==0:
        return dict(action='remove',reason='Zero duration requests removal of the named timer.')
    checks=[_visit(db,s,child,sc,stack,budget,True,True,True) for child in ref['activationCondition']]
    result,why=_combine('OR',checks) if checks else (TRUE,'No activation gate is required.')
    return dict(action={TRUE:'request',FALSE:'skip',UNKNOWN:'unknown'}[result],reason=why,activation=checks)


def route(db,s,sc,node,stack,budget):
    row=db.execute('SELECT * FROM predicates.predicate WHERE s=? AND k=?',(s,int(node['id']))).fetchone()
    if row is None:
        result,reason=apply_decision(db,s,sc,node)
        if node['mode']=='AICooldownCond':
            ref=node['reference']
            node['registration']=registration(db,s,sc,ref,stack,budget)
            node['nativeSelector']='Unknown polarity. Registration does not determine whether the condition passes.'
        return result,reason
    ctx=json.loads(row['evidence'])
    node['fields'].extend(ctx.get('recovered',[]))
    node['inbound']=ctx['inbound']
    if not row['predicateMode']:
        node['required']=row['required']
        return UNKNOWN,row['blocker']+'. '+row['required']
    node['mode']=row['predicateMode']
    return predicate(node,sc,ctx,values(node['fields']))


AI={'AISquadClosestToTargetCheck','AISquadFurthestToTargetCheck','AISquadSpatialForOwnTarget',
    'AISquadFilterOwnTargetSpotted','AISquadAvoidLastFilter','AIExtendTargetCirclingCond',
    'AIVelocityCond','AIMovementCond','AINPCTypeCond','AIThrowCond','AIFriendlyFireCond',
    'AICanShootInCarChaseCond','AIInArmedVehicleCond','AITargetInUnmountingRangeCond',
    'AITargetStandingOnTopOfMovingVehicleCond','AIMovingInCirclesCond','AILoSPositionCond'}
COUNTERS={'DismembermentTriggeredPrereq':'dismemberment','WoundedTriggeredPrereq':'wounded',
          'StartedUsingHealingItemOrCyberwarePrereq':'healingStarted','UsedHealingItemOrCyberwarePrereq':'healingUsed'}
HITS={'Prereqs.ConsecutiveHits','Prereqs.TargetCanGetKilledByDamage','Prereqs.SameTarget',
      'Prereqs.DismembermentTriggered','Prereqs.TargetIsCrowd'}
ACTORS={'NPCIsFollowerPrereq','IsPuppetActivePrereq','IsPlayerControlsDevicePrereq',
        'UsingCoverPSMPrereq','DialogueChoiceHubPrereq','IgnoreBarbedWirePrereq',
        'PlayerElevationPrereq','EntityNoticedPlayerPrereq'}
GEAR={'PerfectDischargePrereq','WeaponFirstReloadStatePrereq','ReloadFromEmptyPrereq'}


def classify(h,f,ctx):
    if h in AI:
        return 'selection'
    if h in ACTORS:
        return 'actor'
    if h in GEAR:
        return 'equipment'
    if h=='ChargedItemsPrereq' and f['howManyCharges']=='FirstFromTop' and concrete(f['typeOfItem']):
        return 'equipment'
    if h=='ItemSlotsFilledPrereq' and f['equipAreas']:
        return 'equipment'
    if h=='StatPoolPrereq' and ctx.get('terms') and f['comparisonType'] in ('Greater','LessOrEqual'):
        return 'equipment'
    if h=='HitPrereqCondition' and (f['type'] in HITS or
        f['type']=='Prereqs.HitIsQuickhackPresentInQueue' and concrete(f['hackCategory'])):
        return 'hit'
    if h in COUNTERS or h in ('HitOrMissTriggeredPrereq','HitTriggeredPrereq'):
        return 'hit'
    if h=='HitFlagPrereq' and concrete(f['hitFlag']) and concrete(f.get('pipelineType')):
        return 'hit'
    if h=='UICondition' and f['enumName'] in ('IsIntroFinished','IsSetEquippingSubMenu'):
        return 'interface'
    if h=='gameTierPrereq' and f['comparisonType']=='LESS' and 'tier' in f:
        return 'interface'
    if h=='gameVisionModePrereq' and 'visionModeType' in f:
        return 'interface'
    if h=='gameEntitiesWithStatusEffectPrereq' and f['checkType']=='CheckType.Record' and concrete(f['statusEffect']) and f['comparisonType']=='Less':
        return 'actor'
    return None


def strings(x):
    return isinstance(x,list) and all(concrete(v) for v in x)


def early(node,why):
    node['skipInvert']=True
    return FALSE,why


def squad(h,f,sc,node,c):
    group=sc.get('squad')
    if h=='AISquadSpatialForOwnTarget':
        r,why=_combine('forward',node['children'])
        return r,'Individual spatial gate using the supplied owner and candidate roles. '+why
    if h=='AISquadFilterOwnTargetSpotted':
        threats=get(group,'candidateHostileThreats')
        target=get(group,'targetId')
        if not concrete(target):
            return UNKNOWN,'Supply squad.targetId resolved by the squad owner.'
        c.members('squad.candidateHostileThreats',threats,[target])
        return c.finish(node)
    if h=='AISquadAvoidLastFilter':
        members=get(group,'members')
        candidate=get(group,'candidate')
        last=get(group,'lastRecipient')
        if not strings(members) or not concrete(candidate):
            return UNKNOWN,'Supply squad.members and squad.candidate.'
        if len(members)<=1:
            node['skipInvert']=True
            return _bool(candidate in members),'The filter leaves a list of at most one member unchanged.'
        if not concrete(last):
            return UNKNOWN,'Supply squad.lastRecipient for this ticket.'
        if f['invert']:
            node['skipInvert']=True
            c.eq('squad.candidate',candidate,last)
        else:
            c.members('squad.members',members,[candidate])
            c.add('last recipient',last,'different from '+candidate,last!=candidate)
        return c.finish(node)
    me=get(group,'selfId')
    entries=get(group,'orderedCandidates')
    if not concrete(me) or not isinstance(entries,list):
        return UNKNOWN,'Supply squad.selfId and squad.orderedCandidates with each member’s position and resolved targetPosition.'
    best=0.
    selected=None
    closest=h=='AISquadClosestToTargetCheck'
    ranked=[]
    for item in entries:
        key=get(item,'id')
        if not concrete(key):
            return UNKNOWN,'Supply a stable ID for every candidate.'
        if get(item,'skipped') is True:
            continue
        p,t=get(item,'position'),get(item,'targetPosition')
        if not vector(p) or not vector(t):
            return UNKNOWN,'A candidate needs position and targetPosition or skipped for failed context or target resolution.'
        score=abs(math.dist(p,t)-f['ringRadius'])
        ranked.append(dict(id=key,distanceFromRing=score))
        # Keep the script's zero sentinel and its asymmetric treatment of ties.
        if best==0 or closest==(best>score):
            best,selected=score,key
    node['ranking']=ranked
    if selected is None:
        return early(node,'No candidate had a valid target and context.')
    c.eq('selected candidate',selected,me)
    return c.finish(node)


def targeting(h,f,sc,node,c):
    who=role(f,'target') if 'target' in f else 'Owner'
    actor=get(sc,'actors',who)
    if h=='AIVelocityCond':
        v=get(sc,'velocities',who)
        c.span(who+' horizontal speed',math.hypot(*v[:2]) if vector(v) else None,f['range'])
    elif h=='AINPCTypeCond':
        kind=get(actor,'kind')
        if f['deviceState']>=0:
            if kind!='Device':
                return UNKNOWN,'Supply a resolved Device with active and off states.'
            c.eq('device active',get(actor,'active'),True)
            c.eq('device off',get(actor,'off'),False)
            result,why=c.finish(node)
            if f['deviceState']==0:
                return {TRUE:FALSE,FALSE:TRUE,UNKNOWN:UNKNOWN}[result],why+' Device state zero requests inactivity.'
        else:
            if kind not in ('Player','Puppet'):
                return UNKNOWN,'Supply a resolved target kind of Player or Puppet.'
            c.eq('actors.'+who+'.kind',kind,'Puppet')
            if f['isFollower']>=0:
                c.eq('actors.'+who+'.follower',get(actor,'follower'),bool(f['isFollower']))
    elif h=='AIMovementCond':
        move=sc.get('movement')
        if get(move,'hasPolicies') is False:
            return early(node,'The movement policy component is missing.')
        if get(move,'hasPolicies') is not True:
            return UNKNOWN,'Supply movement.hasPolicies for a resolved owner.'
        if concrete(f['destination']):
            key=role(f,'destination')
            a,b=get(move,'distanceToDestination'),get(move,'distanceFrom',key)
            if not _number(a) or not _number(b):
                return UNKNOWN,'Supply movement.distanceToDestination and movement.distanceFrom.'+key
            c.span('remaining distance difference',a-b,f['distanceToDestination'])
        else:
            return TRUE,'The script checks for movement policies. No further compiled comparison uses moveLocomotionAction in this handler.'
    elif h=='AIExtendTargetCirclingCond':
        spread=sc.get('spread')
        angles=get(spread,'activeSquadAngles')
        destination=get(spread,'destinationAngle')
        if not isinstance(angles,list) or not all(_number(x) and abs(x)<=180 for x in [destination,*angles]):
            return UNKNOWN,'Supply signed spread.destinationAngle and activeSquadAngles around the same target, relative to the owner.'
        threshold=f['spreadIncreaseAngle']
        upper,lower=max([0,*angles])+threshold,min([0,*angles])-threshold
        c.add('destination angle',destination,f'outside or on [{lower}, {upper}]',destination>=upper or destination<=lower)
    elif h=='AILoSPositionCond':
        los=get(actor,'lineOfSight')
        if get(los,'mode')=='Invalid':
            return TRUE,'Invalid sight mode bypasses the point test.'
        if get(los,'mode')!='Active':
            return UNKNOWN,'Supply the active sight mode and the position query result.'
        if 'position' in los and los['position'] is None:
            c.test('signed search time',get(los,'searchTime'),'Less',-f['maxNotFoundTime'])
        else:
            p,q=get(sc,'positions',who),get(los,'position')
            if not vector(p) or not vector(q):
                return UNKNOWN,'Supply the actor and line of sight positions or an explicit null point with signed searchTime.'
            c.test('horizontal gap',math.dist(p[:2],q[:2]),'Less',f['maxRadiusXY'])
            c.test('absolute height gap',abs(p[2]-q[2]),'Less',f['maxRadiusZ'])
    elif h=='AIMovingInCirclesCond':
        delay=get(actor,'leaveVehicleDelay')
        points=get(actor,'positionHistory')
        if not _number(delay) or not 0<=delay<=8 or not isinstance(points,list):
            return UNKNOWN,'Supply positionHistory and the observed leaveVehicleDelay, zero when on foot.'
        t=math.floor(f['time'])+1
        expected=t+max(0,math.floor((f['time']+delay-t)*4)+1)
        if len(points)!=expected or not all(vector(p) for p in points):
            return UNKNOWN,f'Supply {expected} positions, sampled by second through {t-1}s, then every 0.25s starting at {t}s.'
        c.test('largest distance from current position',max(math.dist(points[0],p) for p in points),'LessOrEqual',f['range'])
    elif h=='AIThrowCond':
        obs=sc.get('throw')
        if concrete(f['weaponSlot']):
            present=get(obs,'weaponInSlot',f['weaponSlot'])
            if present is True:
                return TRUE,'The requested slot already holds a weapon.'
            if present is not False:
                return UNKNOWN,'Supply throw.weaponInSlot for '+f['weaponSlot']
        start=get(obs,'start')
        if get(obs,'trajectory') is False:
            return FALSE,'The grenade trajectory query failed.'
        if get(obs,'trajectory') is not True or type(get(obs,'inCover'))!=bool or start not in ('LeftSide','RightSide','Top','Invalid'):
            return UNKNOWN,'Supply throw.trajectory, inCover and start for the resolved target.'
        if start=='Invalid':
            return FALSE,'Invalid grenade start direction.'
        if not obs['inCover']:
            return TRUE,'A valid grenade start is available outside cover.'
        methods=get(obs,'exposureMethods')
        if not strings(methods) or get(obs,'tolerance')!=f['clearLOSDistanceTolerance']:
            return UNKNOWN,'Supply exposureMethods from the query at the stored clearLOSDistanceTolerance.'
        allowed=['Lean_Over','Stand_Up','Crouching_Blind_Top'] if start=='Top' else [
            a+'_'+b+'_'+start.removesuffix('Side') for a in ('Standing','Crouching') for b in ('Step','Lean','Blind')]
        c.add('grenade exposures',methods,allowed,any(x in methods for x in allowed))
    else:
        return vehicle_and_fire(h,f,sc,node,c,actor,who)
    return c.finish(node)


def vehicle_and_fire(h,f,sc,node,c,actor,who):
    if h=='AIInArmedVehicleCond':
        c.eq('owner mounted',get(actor,'mounted'),True)
        c.eq('vehicle armed',get(actor,'vehicle','armed'),True)
    elif h=='AITargetStandingOnTopOfMovingVehicleCond':
        c.eq('target mounted',get(actor,'mounted'),False)
        c.eq('vehicle below',get(actor,'vehicleBelow'),True)
        c.test('speed of vehicle below',get(actor,'speedBelow'),'Greater',2)
    elif h=='AITargetInUnmountingRangeCond':
        if get(actor,'isPlayer') is not False:
            return UNKNOWN,'Player targets require the prevention or dynamic spawn service. Supply isPlayer=false for the non-player distance branch.'
        p,q=get(sc,'positions','Owner'),get(sc,'positions',who)
        c.test('non-player distance',math.dist(p,q) if vector(p) and vector(q) else None,'Less',15)
    elif h=='AICanShootInCarChaseCond':
        chase=sc.get('chase')
        if get(chase,'mounted') is False:
            return FALSE,'The owner has no vehicle mount.'
        if get(chase,'mounted') is not True:
            return UNKNOWN,'Supply chase.mounted.'
        if get(chase,'chasingTarget') is False:
            return TRUE,'The mounted owner is outside an active chase.'
        if get(chase,'targetIsPlayer') is False:
            return TRUE,'The chase target is a non-player.'
        if get(chase,'chasingTarget') is not True or get(chase,'targetIsPlayer') is not True:
            return UNKNOWN,'Supply chasingTarget and targetIsPlayer.'
        if get(chase,'targetVehicle') is True:
            if get(chase,'playerDriver') is False:
                return TRUE,'The target vehicle has a non-player driver.'
            if get(chase,'playerDriver') is not True:
                return UNKNOWN,'Supply chase.playerDriver.'
        elif get(chase,'targetVehicle') is False:
            if get(chase,'vehicleBelowTarget') is True:
                return TRUE,'The unmounted target is standing on a vehicle.'
            if get(chase,'vehicleBelowTarget') is not False:
                return UNKNOWN,'Supply chase.vehicleBelowTarget.'
        else:
            return UNKNOWN,'Supply chase.targetVehicle.'
        if not concrete(get(chase,'slot')):
            return UNKNOWN,'Supply the mounted seat in chase.slot.'
        key='driverMayShoot' if chase['slot']=='seat_front_left' else 'passengerMayShoot'
        c.eq('chase.'+key,get(chase,key),True)
    elif h=='AIFriendlyFireCond':
        fire=sc.get('fire')
        if get(fire,'doNotBlock') is True:
            return FALSE,'Friendly fire blocking is disabled by status.'
        if get(fire,'doNotBlock') is not False:
            return UNKNOWN,'Supply fire.doNotBlock for the friendly fire override status.'
        if get(fire,'friendlyFiring') is True:
            return TRUE,'The firing controller reports friendly fire.'
        if get(fire,'friendlyFiring') is not False:
            return UNKNOWN,'Supply fire.friendlyFiring.'
        if get(fire,'grapple')=='none':
            return FALSE,'No friendly fire or grapple.'
        if get(fire,'grapple')=='child':
            c.test('aggressive',get(fire,'aggressive'),'LessOrEqual',0)
            c.test('reckless',get(fire,'reckless'),'LessOrEqual',0)
            c.eq('grapple child active',get(fire,'active'),True)
        elif get(fire,'grapple')!='parent':
            return UNKNOWN,'Supply fire.grapple as none, parent or child.'
        c.eq('secondary attitude',get(fire,'attitude'),'AIA_Friendly')
    else:
        return UNKNOWN,'Unmapped selector.'
    return c.finish(node)


def replay_streak(sc,f,node,c):
    events=get(sc,'hit','history')
    if not isinstance(events,list) or not events or len(events)>512:
        return UNKNOWN,'Supply chronological hit.history since registration or the last miss, with attackTime and targetId.'
    count,previous,last=0,None,None
    for event in events:
        at=get(event,'attackTime')
        target=get(event,'targetId')
        if not _number(at) or at<0 or previous is not None and at<previous:
            return UNKNOWN,'Attack times must be nonnegative and chronological.'
        if get(event,'miss') is True:
            count,previous,last=0,at,None
            continue
        if not concrete(target):
            return UNKNOWN,'Supply targetId for each successful hit.'
        if previous is not None and at-previous>f['timeOut']:
            count=0
        count=1 if f['uniqueTarget'] and last!=target else count+1
        previous,last=at,target
    if not count:
        return UNKNOWN,'A miss resets the counter. End the replay on the hit to test.'
    c.add('consecutive hits',count,'multiple of '+str(f['consecutiveHitsRequired']),count%f['consecutiveHitsRequired']==0)
    return c.finish(node)


def hit(h,f,sc,node,c):
    data=get(sc,'hit')
    if h in ('HitOrMissTriggeredPrereq','HitTriggeredPrereq','HitFlagPrereq'):
        keys=('callbackType','pipelineType','pipelineStage')
        rule=dict(event={k:f[k] for k in keys},ignoreWave=False if h=='HitFlagPrereq' else f.get('ignoreSelfInflictedPressureWave',True))
        if h=='HitFlagPrereq':
            c.members('hit.flags',get(data,'flags'),[f['hitFlag']])
        if h=='HitOrMissTriggeredPrereq' and get(data,'isMiss') is True:
            pos=get(data,'position')
            if not vector(pos) or not any(pos):
                return UNKNOWN,'Only a miss with a nonzero hit position enters the synthesized hit callback.'
            sc=dict(sc,hit=dict(data,isMiss=False))
            node['syntheticHit']=True
        result,why,gates=_event(rule,sc,node['children']+c.rows)
        node['observations']=gates+c.rows
        return result,why
    t=f.get('type')
    if t=='Prereqs.ConsecutiveHits':
        return replay_streak(sc,f,node,c)
    if t=='Prereqs.TargetCanGetKilledByDamage':
        if get(data,'sameAsLastTarget') is True:
            return early(node,'The previous lethal target is excluded.')
        c.eq('hit.sameAsLastTarget',get(data,'sameAsLastTarget'),False)
        percent=get(data,'Target','pools','Health')
        maximum=get(data,'Target','maxHealth')
        if not (_number(percent) and 0<=percent<=100 and _number(maximum) and maximum>0):
            return UNKNOWN,'Supply hit.Target.pools.Health as a percentage and hit.Target.maxHealth.'
        damage=get(data,'healthDamage')
        c.test('hit.healthDamage',damage,'Greater',0)
        c.test('hit.healthDamage',damage,'GreaterOrEqual',maximum*percent/100)
    elif t=='Prereqs.SameTarget':
        attack=get(data,'attackType')
        if not concrete(attack):
            return UNKNOWN,'Supply hit.attackType.'
        if attack!='Effect' and get(data,'targetActive') is False:
            return TRUE,'A non-effect attack against an inactive target bypasses the history check.'
        if attack!='Effect' and get(data,'targetActive') is not True:
            return UNKNOWN,'Supply hit.targetActive.'
        prev=get(data,'previous')
        if isinstance(data,dict) and 'previous' in data and prev is None:
            return FALSE,'The target, weapon and source cache is empty.'
        for k in ('targetId','weaponId','sourceId'):
            new,old=get(data,k),get(prev,k)
            c.add('hit.'+k,new,old if concrete(old) else 'previous '+k,new==old if concrete(new) and concrete(old) else None)
    elif t=='Prereqs.TargetIsCrowd':
        c.eq('hit.Target.isCrowd',get(data,'Target','isCrowd'),True)
    elif t=='Prereqs.HitIsQuickhackPresentInQueue':
        categories=get(data,'queueCategories')
        if get(data,'activeUpload') is False:
            return early(node,'A missing or inactive upload fails before inversion.')
        if get(data,'activeUpload') is not True or not strings(categories) or not categories:
            return UNKNOWN,'Supply an active upload and ordered hit.queueCategories, current action first.'
        c.members('hit.queueCategories',categories[:1] if f['isTheNextQhInQueue'] else categories,[f['hackCategory']])
    else:
        key=COUNTERS.get(h,'dismemberment')
        a,b=get(sc,'counters',key,'previous'),get(sc,'counters',key,'current')
        valid=all(type(x)==int and 0<=x<2**32 for x in (a,b))
        c.add('counters.'+key,b,'different from '+str(a),b!=a if valid else None)
    return c.finish(node)


def gear(h,f,ctx,sc,node,c):
    if h=='ItemSlotsFilledPrereq':
        for area in f['equipAreas']:
            items=get(sc,'equipmentAreas',area)
            if not isinstance(items,list) or not all(x is None or concrete(x) for x in items):
                c.add('equipmentAreas.'+area,items,'complete slot list with null for empty slots',None)
            else:
                c.eq('occupied slots in '+area,sum(x is not None for x in items),len(items))
    elif h=='PerfectDischargePrereq':
        weapon=sc.get('weapon')
        threshold=get(weapon,'maxChargeThreshold')
        window=get(weapon,'perfectChargeWindow')
        charge=get(weapon,'charge')
        if not (_number(threshold) and threshold>0 and _number(window) and 0<=window<=100):
            return UNKNOWN,'Supply weapon.maxChargeThreshold and perfectChargeWindow to compute the instant IsFulfilled interval.'
        c.test('weapon.charge',charge,'GreaterOrEqual',(100-window)*threshold/100)
        c.test('weapon.charge',charge,'Less',threshold-1)
    elif h=='ChargedItemsPrereq':
        obs=get(sc,'charges',f['typeOfItem'])
        points,cost,maximum=(get(obs,k) for k in ('roundedPoints','useCost','maxCharges'))
        if type(points)!=int or points<0 or not _number(cost) or cost<=0 or not _number(maximum) or maximum<1:
            return UNKNOWN,'Supply roundedPoints, positive useCost and maxCharges.'
        c.test('charges remaining',points/cost,'Greater',maximum-1)
        c.test('charges remaining',points/cost,'LessOrEqual',maximum)
    elif h=='WeaponFirstReloadStatePrereq':
        states=get(sc,'weaponStatesSinceEquip')
        if not strings(states) or not states:
            return UNKNOWN,'Supply the complete weaponStatesSinceEquip sequence through this update.'
        c.add('weaponStatesSinceEquip',states,'no Reload since the weapon changed','Reload' not in states)
    elif h=='ReloadFromEmptyPrereq':
        reload=sc.get('reload')
        if not concrete(get(reload,'weapon')):
            return UNKNOWN,'Supply reload.weapon.'
        c.add('reload.weapon',reload['weapon'],f['listenedWeapons'],reload['weapon'] in f['listenedWeapons'])
        c.eq('reload.inventoryChanged',get(reload,'inventoryChanged'),False)
        c.eq('reload.before',get(reload,'before'),0)
        c.test('reload.after',get(reload,'after'),'GreaterOrEqual',f['minAmountOfAmmoReloaded'])
    elif h=='StatPoolPrereq':
        total=0.
        node['terms']=ctx['terms']
        for t in ctx['terms']:
            x=t['value']
            if 'stat' in t:
                value=get(sc,'playerStats',t['stat'])
                if not _number(value):
                    return UNKNOWN,'Supply playerStats.'+t['stat']+' for the additive threshold.'
                x*=value
            total+=x
        actor='Weapon' if f['objectToCheck']=='Weapon' else 'Player'
        name=f['statPoolType']
        c.test(f'poolPercent.{actor}.{name}',get(sc,'poolPercent',actor,name),f['comparisonType'],total)
    return c.finish(node)


def predicate(node,sc,ctx,f):
    h=node['handler']
    c=Checks()
    if h.startswith('AISquad'):
        return squad(h,f,sc,node,c)
    if h in AI:
        return targeting(h,f,sc,node,c)
    if h in COUNTERS or h in ('HitPrereqCondition','HitOrMissTriggeredPrereq','HitTriggeredPrereq','HitFlagPrereq'):
        return hit(h,f,sc,node,c)
    if h in GEAR or h in ('ChargedItemsPrereq','StatPoolPrereq','ItemSlotsFilledPrereq'):
        return gear(h,f,ctx,sc,node,c)
    if h=='NPCIsFollowerPrereq':
        c.eq('aiRole',sc.get('aiRole'),'Follower')
    elif h=='IsPuppetActivePrereq':
        c.eq('puppet.active',get(sc,'puppet','active'),True)
    elif h=='IsPlayerControlsDevicePrereq':
        device=get(sc,'device','activeId')
        if isinstance(sc.get('device'),dict) and 'activeId' in sc['device'] and device is None:
            return FALSE,'The active device ID was explicitly cleared.'
        c.add('device.activeId',device,'defined ID',True if concrete(device) else None)
    elif h=='UsingCoverPSMPrereq':
        c.eq('states.usingCover',get(sc,'states','usingCover'),f.get('isInState',True))
    elif h=='PlayerElevationPrereq':
        lo,hi=get(sc,'elevation','minimum'),get(sc,'elevation','maximum')
        value=max(abs(lo),abs(hi)) if _number(lo) and _number(hi) and lo<=hi else None
        c.test('largest absolute elevation',value,'Greater',f['elevationThreshold'])
    elif h=='IgnoreBarbedWirePrereq':
        start=get(sc,'barbedWire','entered')
        now=get(sc,'barbedWire','now')
        c.test('barbedWire.entered',start,'Greater',0)
        c.test('elapsed state time',now-start if _number(now) and _number(start) else None,'Greater',f['minStateTime'])
    elif h=='EntityNoticedPlayerPrereq':
        threshold=get(sc,'notice','valueToListen')
        c.test('notice.value',get(sc,'notice','value'),'GreaterOrEqual' if f['isPlayerNoticed'] else 'NotEqual',threshold)
    elif h=='DialogueChoiceHubPrereq':
        hubs=sc.get('dialogChoiceHubs')
        c.eq('choice hubs present',bool(hubs) if isinstance(hubs,list) else None,f['isChoiceHubActive'])
    elif h=='UICondition':
        menu=get(sc,'ui','controller')
        expected,key=('WardrobeUIGameController','introFinished') if f['enumName']=='IsIntroFinished' else ('gameuiInventoryGameController','outfitMode')
        if menu!=expected:
            return UNKNOWN,'Supply ui.controller='+expected+' for the verified ReadUICondition override.'
        c.eq('ui.'+key,get(sc,'ui',key),True)
    elif h=='gameTierPrereq':
        c.test('gameTier',sc.get('gameTier'),'Less',f['tier'])
    elif h=='gameVisionModePrereq':
        c.eq('visionMode',sc.get('visionMode'),f['visionModeType'])
    elif h=='gameEntitiesWithStatusEffectPrereq':
        # Native spatial collection is outside the rule. Only accept a preselected in-range set.
        group=sc.get('statusRange')
        entries=get(group,'entities')
        if not _number(get(group,'radius')) or group['radius']!=f['range'] or not isinstance(entries,list):
            return UNKNOWN,'Supply statusRange.radius and the complete eligible entity list at that radius.'
        if not all(strings(get(x,'statusEffects')) for x in entries):
            return UNKNOWN,'Supply every eligible entity’s complete statusEffects.'
        total=sum(f['statusEffect'] in x['statusEffects'] for x in entries)
        c.test('entities with '+f['statusEffect'],total,f['comparisonType'],f['count'])
    return c.finish(node)
