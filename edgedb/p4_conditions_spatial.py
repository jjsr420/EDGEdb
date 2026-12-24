"""Scenarios for spatial and related AI predicates. Never queries an engine or save."""
import math
from .storage import HOME
from .p4_conditions import _number, _bool, _compare, _combine, TRUE, UNKNOWN

SPATIAL = HOME/'structures/p4-spatial.sqlite'
VERSION = 'p4-spatial-1'
GROUP = {
    'spatial':('AISpatialCond','AIOptimalDistanceCond'),
    'navigation':('AICalculatePathCond','AIIsOnNavmeshCond','AIMovementCond','AIRestrictedMovementAreaCond'),
    'cover':('AICoverCond','AIValidCoversCond','AIGoToCoverCond'),
    'target':('AITargetCond','AIStatPoolCond','AIHitCond','AITresspassingCond','AIIsInActiveCameraCond'),
    'other':('AIAmmoCountCond','AIBlockCountCond','AIDodgeCountCond','AIVehicleCond','AISquadCond','AICommandCond',
             'TemporalPrereq','CurrentHighLevelNPCStatePrereq','HitPrereqCondition','StatusEffectRemovedPrereq',
             'AINPCDifficultyCond','AISlotCond','AINPCTypeCond','AIWeakSpotCond')
}
FAMILY={h:g for g,items in GROUP.items() for h in items}


def attach(db,s,source):
    if not SPATIAL.exists():
        return False
    db.execute('ATTACH DATABASE ? AS spatial',(SPATIAL.resolve().as_uri()+'?mode=ro&immutable=1',))
    row = db.execute('SELECT generation,snapshot,sha,scriptSha,version FROM spatial.source WHERE s=?',(s,)).fetchone()
    if not row or tuple(row)!=(source['generation'],source['snapshot'],source['sha'],source['scriptSha'],VERSION):
        raise ValueError('Stale spatial condition index')
    source['spatialVersion']=VERSION
    return True


def values(fields):
    return {p['field']:p.get('label') or p.get('labels') or p['value'] for p in fields}


def supported(handler,f):
    if handler not in FAMILY:
        return False
    if handler=='AISpatialCond':
        return all(isinstance(f[k],str) and '.' in f[k] for k in ('source','target'))
    if handler=='AIOptimalDistanceCond':
        return True
    if handler=='AISlotCond':
        return (f['itemID'].startswith('Items.') or '.' in f['itemID']) and f['equipmentGroup']=='None' and f['itemTag']=='None' and not f['triggerModes'] and f['requestedTriggerModes']=='0' and f['slot']!='0' and f['itemCategory']=='0' and f['evolution']=='0' and f['checkIfEmptySlotIsSpawningItem']==-1
    if handler=='AIMovementCond':
        return (f['destination']=='0' and f['moveLocomotionAction']=='None' and
                (max(f['distanceToDestination'])>0 or f['movementType']!='None' or f['offMeshLinkType']!='None'
                 or any(v>=0 for key,v in f.items() if type(v)==int)))
    if handler=='AICommandCond':
        return bool(f['hasCommands']) and not any('Move' in c for c in f['hasCommands'])
    if handler=='AINPCTypeCond':
        return f['deviceState']==-1 and bool(f['visualTags'] or f['allowedNPCTypes']) and 'NPCType.AAny' not in f['allowedNPCTypes']
    if handler=='TemporalPrereq':
        return f['duration']>0 and f['randRange']==0
    if handler=='CurrentHighLevelNPCStatePrereq':
        return bool(f['stateName']) and 'invert' in f
    if handler=='StatusEffectRemovedPrereq':
        return f['checkType']=='CheckType.Record' and f['statusEffect']!='0'
    if handler=='HitPrereqCondition':
        typ = f['type']
        if f['onlyOncePerShot']:
            return False
        if typ=='Prereqs.TargetType':
            return f['targetType'] in ('Player','Puppet','Vehicle')
        if typ=='Prereqs.InstigatorType':
            return f['instigatorType'] in ('Player','Puppet')
        return typ=='Prereqs.SelfHit'
    if handler=='AICalculatePathCond':
        return f['target']!='0' or f['distance']>0
    if handler=='AIHitCond':
        return f['hitTimeout']>=0
    if handler=='AICoverCond':
        return f['coverType'] in (-1,0,1,2,3) and f['maxCoverToTargetAngle']<=0 and not f['coverExposureMethods']
    if handler=='AINPCDifficultyCond':
        return f['comparisonType'] in ('Equal','Greater','GreaterOrEqual','MoreOrEqual','Less','LessOrEqual')
    return True


def get(obj,*path):
    for k in path:
        if not isinstance(obj,dict):
            return None
        obj=obj.get(k)
    return obj


def vector(v):
    return isinstance(v,list) and len(v)==3 and all(_number(c) and abs(c)<1e10 for c in v)


def role(f,key):
    return f[key].removeprefix('AIActionTarget.')


class Checks:
    def __init__(self):
        self.rows=[]

    def add(self,label,x,want,ok):
        result=UNKNOWN if ok is None else _bool(ok)
        if ok is None:
            reason=f'Supply {label}. Required {want}.'
        else:
            reason=f'{label} is {round(x,5) if type(x)==float else x}. Required {want}.'
        self.rows.append(dict(name=label,value=x,required=want,result=result,reason=reason))

    def eq(self,k,x,y):
        self.add(k,x,y,x==y if type(x)==type(y) else None)

    def test(self,k,x,op,y):
        r,msg=_compare(k,x,op,y)
        self.rows.append(dict(name=k,value=x,required=[op,y],result=r,reason=msg))

    def span(self,k,x,pair,minimum=0):
        lo,hi=pair
        if lo>=minimum:
            self.test(k,x,'GreaterOrEqual',lo)
        if hi>=minimum:
            self.test(k,x,'LessOrEqual',hi)

    def members(self,k,x,required):
        if required:
            valid=isinstance(x,list) and all(isinstance(v,str) for v in x)
            self.add(k,x,required,all(y in x for y in required) if valid else None)

    def finish(self,node):
        node['observations']=self.rows
        if not self.rows:
            return UNKNOWN,'The supplied inputs cannot establish this check.'
        result,_=_combine('AND',self.rows)
        why=next((r['reason'] for r in self.rows if r['result']==result),self.rows[0]['reason'])
        return result,why if result!=TRUE or len(self.rows)==1 else f'All {len(self.rows)} checks passed. {why}'


def multiplier(f,sc,checks):
    if f['spatialHintMults']==[1,1,1]:
        return 1
    mul=sc.get('distanceMultiplier')
    if not _number(mul) or not 0<mul<10000:
        checks.add('distanceMultiplier',mul,'an observed positive multiplier',None)
        return None
    return mul


def geometry(db,s,h,f,sc,a,node):
    source,target=role(f,'source'),role(f,'target')
    positions=sc.get('positions')
    seconds=f['predictionTime']
    if seconds>0:
        pred=sc.get('prediction')
        supplied=get(pred,'seconds')
        if not _number(supplied) or abs(supplied-seconds)>1e-6:
            a.add('prediction.seconds',supplied,seconds,None)
            return
        positions=get(pred,'positions')
    p,q=get(positions,source),get(positions,target)
    if not vector(p) or not vector(q):
        a.add('positions',None,f'{source} and {target} as [x,y,z]',None)
        return
    dist=math.dist(p,q)
    node['geometry']=dict(source=source,target=target,distance=dist,vertical=abs(p[2]-q[2]))
    if h=='AIOptimalDistanceCond':
        requested=f['checkRings'] or [sc.get('activeRing')]
        for ring in requested:
            if not isinstance(ring,str):
                continue
            row=db.execute('SELECT * FROM spatial.ring WHERE s=? AND name=?',(s,ring)).fetchone()
            if row is None:
                continue
            distance,tolerance=row['distance'],row['tolerance']
            if distance<0:
                continue
            if f['distanceMult']>=0:
                distance*=f['distanceMult']
            distance+=f['distanceOffset']
            if distance<0:
                continue
            if f['toleranceMult']>=0:
                tolerance*=f['toleranceMult']
            tolerance+=f['toleranceOffset']
            lo,hi=(row['distance']-tolerance,row['distance']+tolerance) if tolerance>0 else (distance,distance)
            if hi>0:
                node['ring']=dict(row)
                if f['failWhenCloserThanCurrentRing']:
                    lo=-1
                if f['failWhenFurtherThantCurrentRing']:
                    hi=-1
                a.span('ring distance in metres',dist,(lo,hi),1e-12)
                return
        a.add('activeRing',sc.get('activeRing'),'a named AIRingType record',None)
        return
    optional=None
    if f['targetOpt']!='0':
        key=role(f,'targetOpt')
        if key not in positions or (positions[key] is not None and not vector(positions[key])):
            a.add('positions.'+key,None,'[x,y,z] or explicit null when unavailable',None)
            return
        optional=positions[key]
    if max(f['distance'])>0:
        mul=multiplier(f,sc,a)
        if mul:
            a.span('distance in metres',dist,[d*mul for d in f['distance']],1e-12)
            if optional:
                a.span('optional distance',math.dist(p,optional),[d*mul for d in f['distance']],1e-12)
    a.span('absolute vertical separation',abs(p[2]-q[2]),f['zDiff'],1e-12)
    if optional:
        a.span('optional vertical separation',abs(p[2]-optional[2]),f['zDiff'],1e-12)
    if max(f['coneAngle'])>0 or f['angleDirection']:
        # Native GetAngleDegAroundAxis signs cannot be inferred from world pose alone.
        # Accept the measured signed angle for directional checks. For unsigned cones
        # derive an absolute horizontal angle under an explicit upright world frame.
        angle=sc.get('signedAngle')
        if angle is None and not f['angleDirection'] and not f['considerDirectionsOnly']:
            pivot=target if f['useTargetPOV'] else source
            x,y=(p[0]-q[0],p[1]-q[1]) if f['useTargetPOV'] else (q[0]-p[0],q[1]-p[1])
            forward=get(sc,'uprightForward',pivot)
            if optional:
                center=q if f['useTargetPOV'] else p
                forward=[optional[0]-center[0],optional[1]-center[1],0] if sc.get('upright') is True else None
            if vector(forward) and forward[2]==0 and math.hypot(*forward[:2])>0 and math.hypot(x,y)>0:
                angle=math.degrees(math.atan2(abs(forward[0]*y-forward[1]*x),forward[0]*x+forward[1]*y))
        if not _number(angle) or not -180<=angle<=180:
            a.add('signedAngle',angle,'a signed angle from −180 to 180 degrees',None)
        else:
            a.span('absolute angle in degrees',abs(angle),[d/2 for d in f['coneAngle']],1e-12)
            if f['angleDirection']:
                a.test('angle times direction',angle*f['angleDirection'],'GreaterOrEqual',0)
    if not a.rows:
        a.add('resolved positions',2,2,True)


def navigation(h,f,sc,a,node):
    if h in ('AICalculatePathCond','AIIsOnNavmeshCond'):
        key=node['name'] or node['id']
        obs=get(sc,'navigation',key)
        node['query']=dict(inputs='navigation.'+key,target=f.get('target'))
        if h=='AIIsOnNavmeshCond':
            node['query'].update(radius=f['radius'],tolerance=[0.1,0.1,1,1])
            for pos in (['center','behind','right','left'] if f['radius']>0 else ['center']):
                a.eq(pos,get(obs,pos),True)
        else:
            by_target=f['target']!='0'
            node['query'].update(path='target' if by_target else 'direction',startOffset=f['startPositionOffset'],
                                 tolerance=f['tolerance'],offMeshTags=f['allowedOffMeshTags'] if by_target else [],
                                 direction=f['directionAngle'],distance=f['distance'],wallProbeLift=0 if by_target else .5)
            a.eq('pathFound',get(obs,'pathFound'),True)
            if f['checkDynamicObstacle']:
                a.eq('dynamicClear',get(obs,'dynamicClear'),True)
            if f['checkStraightPath']:
                a.eq('wallHit',get(obs,'wallHit'),False)
    elif h=='AIRestrictedMovementAreaCond':
        assigned=get(sc,'restrictedArea','assigned')
        a.eq('restrictedArea.assigned',assigned,assigned if type(assigned)==bool else True)
        if assigned is True:
            who=role(f,'target')
            a.eq('inside '+who,get(sc,'restrictedArea','inside',who),True)
    else:
        movement=sc.get('movement')
        for key in ('isEvaluated','isMoving','lineOfSightFailed','pathFindingFailed','isDestinationChanged',
                    'isDestinationCalculated','constrainedByRestrictedArea','isPauseByDynamicCollision','isUsingOffMeshLink'):
            if f[key]>=0:
                a.eq('movement.'+key,get(movement,key),bool(f[key]))
        for key in ('offMeshLinkType','movementType'):
            if f[key]!='None':
                a.eq('movement.'+key,get(movement,key),f[key])
        if max(f['distanceToDestination'])>0:
            mul=multiplier(f,sc,a)
            if mul:
                a.span('movement.distanceToDestination',get(movement,'distanceToDestination'),
                       [d*mul for d in f['distanceToDestination']],1e-12)


def cover(h,f,sc,a,node):
    if h=='AIValidCoversCond':
        ring=sc.get('activeRing')
        allowed=f['limitToRings']
        if f['checkCurrentlyActiveRing']:
            if not isinstance(ring,str):
                a.add('activeRing',None,'an AIRingType name',None)
                return
            if allowed and ring not in allowed:
                node['skipInvert']=True
                a.add('activeRing',ring,allowed,False)
                return
            allowed=[ring]
        candidates=sc.get('selectedCovers')
        valid=False
        incomplete=not isinstance(candidates,list)
        for cand in candidates if isinstance(candidates,list) else []:
            if type(get(cand,'id'))!=int or (allowed and not isinstance(get(cand,'ring'),str)) or (
                    f['coversWithLOS']>=0 and type(get(cand,'usesLOS'))!=bool):
                incomplete=True
                continue
            if allowed and cand['ring'] not in allowed:
                continue
            if f['coversWithLOS']>=0 and cand['usesLOS']!=bool(f['coversWithLOS']):
                continue
            if cand['id']>0:
                valid=True
                break
        a.add('selectedCovers',candidates,dict(allowed=allowed,usesLOS=f['coversWithLOS']),True if valid else None if incomplete else False)
        return
    key=role(f,'cover')
    holder=role(f,'owner') if h=='AICoverCond' else role(f,'target')
    context=sc if holder=='Owner' else get(sc,'actors',holder)
    c=get(context,'covers',key)
    if h=='AIGoToCoverCond':
        d=get(context,'covers',role(f,'desiredCover'))
        if f['desiredCoverChanged']>=0:
            x,y=get(c,'id'),get(d,'id')
            diff=x!=y if type(x)==type(y)==int else None
            a.eq('desiredCoverChanged',diff,bool(f['desiredCoverChanged']))
        if f['isCoverSelected']>=0:
            v=get(d,'id')
            a.eq('selected cover ID present',v>0 if type(v)==int else None,bool(f['isCoverSelected']))
            if f['isCoverSelected']:
                a.eq('selected cover available',get(d,'available'),True)
        step=f['isEnteringOrLeavingCover']
        if step>=0:
            action=get(c,'action')
            kind=get(c,'kind')
            active=action in ('EnteringCover','LeavingCover') if step<=1 else action==('EnteringCover' if step==2 else 'LeavingCover')
            a.eq('non-high cover transition',active and kind!='High' if isinstance(action,str) and isinstance(kind,str) else None,step!=0)
        return
    a.eq(key+'.available',get(c,'available'),True)
    if f['coverType']>=0:
        kinds=[['ShootingSpot'],['Low','High','Regular'],['Low'],['High']][f['coverType']]
        kind=get(c,'kind')
        a.add(key+'.kind',kind,kinds,kind in kinds if isinstance(kind,str) else None)
    if f['isProtectingHorizontallyAgainstTarget']>=0:
        a.eq('aware of flanking threats',get(c,'awareOfFlanking'),not f['isProtectingHorizontallyAgainstTarget'])
        if key=='CurrentCover' and f['target']!='0':
            a.eq('target exposure check',get(c,'hasExposureMethods'),True)
    for prop in ('isOwnerExposed','isOwnerCrouching','hasAnyLastAvailableExposureMethods'):
        if f[prop]>=0:
            a.eq(key+'.'+prop,get(c,prop),bool(f[prop]))
    methods=f['checkChosenExposureMethod']
    if key=='CurrentCover' and methods:
        method=get(c,'exposureMethod')
        a.add('exposureMethod',method,methods,(method=='None' or method in methods) if isinstance(method,str) else None)


def target(h,f,sc,a):
    who=role(f,'target')
    actor=get(sc,'actors',who)
    if h=='AITargetCond':
        a.eq(who+'.present',get(actor,'present'),True)
        for key in ('isAlive','isActive','isVisible','isMoving','invalidExpectation'):
            if f[key]>=0:
                a.eq(who+'.'+key,get(actor,key),bool(f[key]))
        for k,source in (('minDetectionValue','detectionPercent'),('minAccuracyValue','accuracy'),('minAccuracySharedValue','sharedAccuracy')):
            if f[k]>=0:
                a.test(who+'.'+source,get(actor,source),'GreaterOrEqual',f[k]*(100 if source=='detectionPercent' else 1))
        if f['maxVisibilityToTargetDistance']>0:
            trace=get(actor,'traceEndDistance')
            a.add('traceEndDistance',trace,f['maxVisibilityToTargetDistance'],
                  trace<=f['maxVisibilityToTargetDistance'] or trace>=1e9 if _number(trace) else None)
    elif h=='AIStatPoolCond':
        pool=f['statPool']
        a.span(pool+'.percent',get(actor,'pools',pool,'percent'),f['percentage'])
        if f['isIncreasing']>=0:
            prop='regeneration' if f['isIncreasing'] else 'decay'
            a.test(pool+'.'+prop,get(actor,'pools',pool,prop),'Greater',0)
    elif h=='AIHitCond':
        history=get(actor,'hitHistory')
        now=get(history,'time')
        count=max(1,f['targetHitCount'])
        previous=get(history,'last') if f['targetHitCount']<=0 else get(history,'timestamps',str(count))
        if f['targetHitCount']<=0:
            a.test('last hit time',previous,'Greater',0)
        delay=now-previous if _number(now) and _number(previous) and previous<=now else None
        a.test('seconds since hit '+str(count),delay,'LessOrEqual',f['hitTimeout'])
        a.span('severity',get(history,'severity'),[f['minHitSeverity'],f['maxHitSeverity']],1)
        if f['attackTag']!='None':
            a.eq('attackTag',get(history,'attackTag'),f['attackTag'])
        if f['cumulatedDamageThreshold']>0:
            a.test('cumulativeDamage',get(history,'cumulativeDamage'),'Greater',f['cumulatedDamageThreshold'])
        if f['hitDirection']>0:
            a.eq('direction',get(history,'direction'),f['hitDirection'])
    elif h=='AITresspassingCond':
        key='inSafeArea' if f['checkSafeArea'] else 'trespassing'
        a.eq(who+'.'+key,get(actor,key),True)
    elif h=='AIIsInActiveCameraCond':
        a.eq(who+'.inCameraFrustum',get(actor,'inCameraFrustum'),True)


def other(h,f,sc,a):
    if h=='AIAmmoCountCond':
        ammo=get(sc,'magazines',f['weaponSlot'])
        a.span('magazine count',get(ammo,'count'),[f['min'],f['max']])
        a.span('magazine percentage',get(ammo,'percent'),f['percentage'])
    elif h in ('AIBlockCountCond','AIDodgeCountCond'):
        for prop in ('BlockCount','DodgeCount','ParryCount'):
            a.span(prop,get(sc,'counters',prop),[f.get('min'+prop,-1),f.get('max'+prop,-1)])
        for prop,v in f.items():
            if prop.lower().startswith('ownerattack') and v>=0:
                a.test(prop,get(sc,'counters',prop),'GreaterOrEqual',v)
    elif h=='AIVehicleCond':
        veh=get(sc,'vehicles',role(f,'vehicle'))
        a.eq('vehicle present',get(veh,'present'),True)
        a.eq('vehicle destroyed',get(veh,'destroyed'),False)
        a.members('tags',get(veh,'tags'),f['hasTags'])
        a.members('freeSlots',get(veh,'freeSlots'),f['freeSlots'])
        if f['driverCheck']>=0:
            a.eq('activeDriver',get(veh,'activeDriver'),bool(f['driverCheck']))
        a.span('vehicle speed',get(veh,'speed'),f['currentSpeed'],1e-12)
    elif h=='AICommandCond':
        a.members('commands',get(sc,'actors',role(f,'target'),'commands'),f['hasCommands'])
    elif h=='AISquadCond':
        for prop in ('hasTickets','ticketsConditionCheck'):
            a.members('squad.'+prop,get(sc,'squad',prop),f[prop])
    elif h=='TemporalPrereq':
        a.test('timer.lapsedTime',get(sc,'timer','lapsedTime'),'GreaterOrEqual',f['duration'])
    elif h=='CurrentHighLevelNPCStatePrereq':
        a.eq('current high level state',get(sc,'states','CurrentHighLevelNPCState'),f['stateName'])
    elif h=='StatusEffectRemovedPrereq':
        a.eq('removedEffect',sc.get('removedEffect'),f['statusEffect'])
    elif h=='HitPrereqCondition':
        if f['type']=='Prereqs.SelfHit':
            t,i=get(sc,'hit','targetId'),get(sc,'hit','instigatorId')
            a.eq('same hit participant',t==i if type(t)==type(i)==str and t and i else None,True)
        else:
            key='targetType' if f['type']=='Prereqs.TargetType' else 'instigatorType'
            a.members(key+'s',get(sc,'hit',key+'s'),[f[key]])
    elif h=='AINPCDifficultyCond':
        a.test('powerDifferential',sc.get('powerDifferential'),f['comparisonType'],f['comparedDifficulty'])
    elif h=='AISlotCond':
        a.eq(f['slot'],get(sc,'actors',role(f,'target'),'equipment',f['slot']),f['itemID'])
    elif h=='AINPCTypeCond':
        actor=get(sc,'actors',role(f,'target'))
        if f['isFollower']>=0:
            a.eq('isFollower',get(actor,'isFollower'),bool(f['isFollower']))
        tags=get(actor,'visualTags')
        typ=get(actor,'npcType')
        tests=[]
        if f['visualTags']:
            tests.append(any(t in tags for t in f['visualTags']) if isinstance(tags,list) else None)
        if f['allowedNPCTypes']:
            tests.append(typ in f['allowedNPCTypes'] if isinstance(typ,str) else None)
        a.add('type or visual tag',[typ,tags],f['allowedNPCTypes']+f['visualTags'],
              True if True in tests else None if None in tests else False)
    elif h=='AIWeakSpotCond':
        name='allWeakSpots' if f['includeDestroyed'] else 'activeWeakSpots'
        a.members(name,sc.get(name),[f['weakspot']])


def apply_spatial(db,s,scenario,node):
    a=Checks()
    h=node['handler']
    f=values(node['fields'])
    group=FAMILY[h]
    if group=='spatial':
        geometry(db,s,h,f,scenario,a,node)
    elif group=='navigation':
        navigation(h,f,scenario,a,node)
    elif group=='cover':
        cover(h,f,scenario,a,node)
    elif group=='target':
        target(h,f,scenario,a)
    else:
        other(h,f,scenario,a)
    node['criterion']=dict(mode=node['mode'],family=group,handler=h)
    return a.finish(node)
