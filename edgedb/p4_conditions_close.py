"""Script branches and exact-argument observations for the final condition review."""
from contextlib import closing
import json
import struct
from .storage import HOME,open_readonly
from .p4_conditions import DB,_source,_number,_bool,TRUE,FALSE,UNKNOWN
from .p4_conditions_spatial import attach,values,get,Checks
from .p4_conditions_decisions import attach_decisions,concrete
from .p4_conditions_predicates import attach_predicates
from .p4_conditions_repair import attach_repair,route_repair,raw_id

CLOSE=HOME/'structures/close-conditions.sqlite'
VERSION='close-conditions-1'
KINDS=('','all','open','linked','modelled','native','observed','timer')


def attach_close(db,s,src):
    if not CLOSE.exists():return False
    db.execute('ATTACH DATABASE ? AS closure',(CLOSE.resolve().as_uri()+'?mode=ro&immutable=1',))
    row=db.execute('SELECT generation,snapshot,sha,scriptSha,version FROM closure.source WHERE s=?',(s,)).fetchone()
    if not row or tuple(row)!=(src['generation'],src['snapshot'],src['sha'],src['scriptSha'],VERSION):
        raise ValueError('Stale condition closure')
    src['closureVersion']=VERSION
    return True


def search_close(catalog,edition,q='',kind='',limit=30,offset=0):
    if (kind not in KINDS or not isinstance(q,str) or len(q)>256 or '\0' in q or type(limit)!=int or type(offset)!=int
            or not 1<=limit<=100 or not 0<=offset<=2000000):
        raise ValueError('Invalid condition closure query')
    with closing(open_readonly(DB)) as db:
        s,pins=_source(db,catalog,edition)
        if not all(func(db,s,pins) for func in (attach,attach_decisions,attach_predicates,attach_repair,attach_close)):
            raise ValueError('Incomplete condition evidence')
        filters={'open':"state='open'",'linked':"state='open' AND inbound>0",
                 'modelled':"state IN ('observed','native')",'observed':"state='observed'",
                 'native':"state='native'",'timer':"state='timer'"}
        where=' FROM closure.review WHERE s=? AND ('+filters.get(kind,'1')+') AND instr(lower(payload),lower(?))>0'
        args=(s,q.strip())
        total=db.execute('SELECT count(*)'+where,args).fetchone()[0]
        rows=db.execute("SELECT payload"+where+" ORDER BY (state='open') DESC,inbound DESC,k LIMIT ? OFFSET ?",(*args,limit,offset))
        return dict(source=pins,total=total,rows=[json.loads(x[0]) for x in rows],limit=limit,offset=offset)


def fp32(x):
    if not _number(x) or abs(x)>3.40282346e38:return None
    return struct.unpack('<f',struct.pack('<f',x))[0]


def entity(x):
    return isinstance(x,str) and x.isascii() and x.isdecimal() and len(x)<=20 and 0<int(x)<1<<64 and str(int(x))==x


def observe(node,sc,method,receiver,arguments):
    """The scenario has one snapshot. Receiver IDs and all scalar operands must agree."""
    query=dict(method=method,receiver=receiver,arguments=arguments)
    node['nativeQuery']=query
    calls=sc.get('nativeCalls')
    if not isinstance(calls,list):return None
    results=[]
    for entry in calls:
        if get(entry,'method')!=method or get(entry,'receiver')!=receiver:continue
        supplied=get(entry,'arguments')
        if not isinstance(supplied,dict) or set(supplied)!=set(arguments):continue
        if not all((fp32(supplied[k])==v if type(v)==float else type(supplied[k])==type(v) and supplied[k]==v) for k,v in arguments.items()):continue
        if type(entry.get('result'))!=bool:return None
        results.append(entry['result'])
    if len(set(results))!=1:return None
    query['observed']=results[0]
    return results[0]


def native_gate(node,sc,f,initial):
    if initial[0]!=UNKNOWN:return initial
    if node['handler']=='AIAssignedVehicleCanReachTargetCond':
        if 'query' not in node:return initial
        vehicle=get(sc,'actors','AssignedVehicle','id')
        target=get(sc,'actors','CombatTarget','id')
        if not entity(vehicle) or not entity(target):return UNKNOWN,node['required']
        answer=observe(node,sc,'VehicleObject.HasNavPathToTarget',vehicle,dict(targetID=target,duration=f['duration'],invert=f['invert']))
        if answer is None:return UNKNOWN,node['required']
        node['skipInvert']=True
        return _bool(answer),'Matched the observed navigation query including target ID, duration and inversion. The script returns that answer directly.'
    hit=sc.get('hit')
    if get(hit,'targetPresent') is False:return FALSE,'The hit has no target.'
    if (get(hit,'sameAsLastTarget') is not False or get(hit,'playerInstigator') is not True or
        get(hit,'breachFinderPresent') is not True or get(hit,'targetPresent') is not True):
        return UNKNOWN,node['required']
    damage=fp32(get(hit,'computedHealthDamage'))
    finder=get(hit,'breachFinderOwner')
    if damage is None or not entity(finder):return UNKNOWN,node['required']
    answer=observe(node,sc,'BreachFinderComponent.CanTrackedBreachBeKilledByDamage',finder,dict(damage=damage))
    if answer is None:return UNKNOWN,node['required']
    node['rememberTarget']=answer
    return _bool(answer),'The native breach observation matches the computed Health damage. Only-once filtering is disabled. A success stores this target.'


def effector_gate(event,threshold):
    """Guard outcome only if ApplyObjectActionEffector.ActionOn has already been invoked."""
    if get(event,'called') is not True:return UNKNOWN
    if get(event,'triggered') is True:return FALSE
    draw=get(event,'randomUnit')
    if get(event,'triggered') is not False or not _number(draw) or not 0<=draw<=1:return UNKNOWN
    if fp32(draw)>threshold:return FALSE
    cost=get(event,'canPayCost')
    return _bool(cost) if type(cost)==bool else UNKNOWN


def aggressive(node,sc,context):
    if get(sc,'binding','NPCIsAggressive')!='NPCIsAggressivePrereq':return UNKNOWN,node['required']
    actor=sc.get('actor')
    def outcome(value,why):return _bool(value),'Under the supplied NPCIsAggressivePrereq binding, '+why
    if get(actor,'puppet') is False:return outcome(False,'the owner cast failed.')
    effects=get(actor,'statusEffects')
    if get(actor,'puppet') is not True or not isinstance(effects,list) or not all(concrete(x) for x in effects):
        return UNKNOWN,node['required']
    if 'GameplayRestriction.FistFight' in effects:return outcome(True,'the fist fight status takes precedence.')
    if get(actor,'reactionComponent') is False:return outcome(False,'there is no reaction component.')
    if get(actor,'reactionComponent') is not True:return UNKNOWN,node['required']
    preset=get(actor,'reactionPreset')
    if preset!='0':
        if not isinstance(preset,str) or preset not in context['presets']:return UNKNOWN,node['required']
        node['preset']=context['presets'][preset]
        if node['preset']['value']:return outcome(True,'the selected preset stores isAggressive=true.')
    if get(actor,'registeredAggressive') is True:return outcome(True,'the reaction system reports an aggressive registration.')
    if get(actor,'registeredAggressive') is not False:return UNKNOWN,node['required']
    active=get(actor,'active')
    attitude=get(actor,'attitudeTowardsPlayer')
    if active is False:return outcome(False,'the owner is inactive.')
    if active is True and attitude in ('AIA_Hostile','AIA_Neutral','AIA_Friendly'):
        return outcome(attitude=='AIA_Hostile','the final active-owner attitude is '+attitude+'.')
    return UNKNOWN,node['required']


def selector(node,sc,ctx):
    """Do not assign an engine default to GetForeignKeyDefault or the following record getter."""
    mode=node['mode']
    hit=sc.get('hit')
    def final(answer,detail):return _bool(answer),'With the supplied zero-ID accessor result, '+detail
    missing=(UNKNOWN,node['required'])
    operand=get(sc,'zeroLookup',ctx['accessor'])
    if mode=='hackQueue':
        if get(hit,'scriptedPuppet') is False:return FALSE,'The target cast failed before inspecting the hacked action.'
        if get(hit,'scriptedPuppet') is not True:return missing
        if any(get(hit,key) is False for key in ('uploadPresent','queuePresent','uploadActive')):
            return FALSE,'An active upload with an action queue is required.'
        if not all(get(hit,key) is True for key in ('uploadPresent','queuePresent','uploadActive')):return missing
        ids=get(hit,'queuedHackCategoryIDs')
        if not raw_id(operand) or not isinstance(ids,list) or not ids or not all(raw_id(x) for x in ids):return missing
        return final(operand in ids,'the current upload and every queued action are checked for category '+operand+'.')
    if not isinstance(operand,str) or operand not in ctx['members']:return missing
    if mode=='triggerType':
        actual=get(hit,'triggerMode')
        if not isinstance(actual,str) or actual not in ctx['members']:return missing
        return final(actual==operand,'the event trigger mode is '+actual+' and the required mode is '+operand+'.')
    if mode=='armSlots':
        items=sc.get('validArmItems')
        if not isinstance(items,list) or not items:return missing
        if operand=='Tag':
            tags=[get(item,'tags') for item in items]
            if not all(isinstance(group,list) and all(isinstance(x,str) for x in group) for group in tags):return missing
            return final(any('None' in group for group in tags),'the Tag branch checks the None CName against every valid item.')
        if operand=='Type':
            typ=get(sc,'zeroLookup','ItemType_Record.Type')
            observed=[get(item,'itemType') for item in items]
            if not all(isinstance(x,str) and x in ctx['itemTypes'] for x in [typ,*observed]):return missing
            return final(typ in observed,'the arm slot loop compares item types with '+typ+'.')
        return final(False,'the arm slot switch only implements Tag and Type.')
    target=get(hit,'Target')
    if get(target,'puppet') is not True:return missing
    if operand=='Tag':
        values=get(target,'statusTags')
        if not isinstance(values,list) or not all(isinstance(x,str) for x in values):return missing
        return final('None' in values,'the tag comparison checks the raw None name.')
    if operand=='Type':
        typ=get(sc,'nameLookup','gamedataStatusEffectType','None')
        codes=get(target,'statusTypeCodes')
        if (type(typ)!=int or not -(1<<31)<=typ<1<<31 or not isinstance(codes,list)
                or not all(type(x)==int and -(1<<31)<=x<1<<31 for x in codes)):return missing
        return final(typ in codes,'the supplied status type code is '+str(typ)+'.')
    if operand=='Record':
        key=get(sc,'zeroLookup','BaseStatusEffect+NameToString(None)')
        ids=get(target,'statusEffectIDs')
        if not raw_id(key) or not isinstance(ids,list) or not all(raw_id(x) for x in ids):return missing
        return final(key in ids,'the resolved status ID is '+key+'.')
    return final(False,'no matching status check case exists.')


def pool(node,sc,context):
    if get(sc,'pool','owner') is False:return FALSE,'CompareValues rejects an absent owner.'
    if get(sc,'pool','owner') is not True:return UNKNOWN,node['required']
    pool=get(sc,'nameLookup','gamedataStatPoolType','None')
    comparison=get(sc,'nameLookup','EComparisonType','None')
    if not all(type(x)==int and -(1<<31)<=x<1<<31 for x in (pool,comparison)):return UNKNOWN,node['required']
    observed=fp32(get(sc,'pool','percent',str(pool)))
    threshold=fp32(get(sc,'pool','emptyModifiersResult'))
    if observed is None or threshold is None:return UNKNOWN,node['required']
    op=next((name for name,v in context['operators'].items() if v==comparison),'LessOrEqual')
    c=Checks()
    c.test('GetStatPoolValue for the owner, pool code '+str(pool),observed,op,threshold)
    return c.finish(node)


def script_duration(source,inputs):
    if 'duration' in source:return source['duration']
    flags=[get(inputs,k) for k in ('tier1','tier2','tier3','boss','maxTac')]
    if not all(type(x)==bool for x in flags):return None
    tier1,tier2,tier3,boss,maxtac=flags
    fields=source['settings']
    value=fields['blockResetCooldown']['value']
    if not tier1:
        if tier2:value+=fields['tier2BlockCooldownModifier']['value']
        elif tier3:value+=fields['tier3BlockCooldownModifier']['value']
    if boss or maxtac:value+=fields['bossBlockCooldownModifier']['value']
    return value


def activity(sc,name):
    """AIActionHelper.IsCooldownActive -> GameObject.IsCooldownActive, name lookup overload."""
    obs=sc.get('cooldownSystem')
    if not isinstance(obs,dict):return None
    out=dict(name=name,result=UNKNOWN,reason='Supply a valid owner, script context, cooldown system and the observed owner/name ID lookup and existence table.')
    if not entity(obs.get('owner')):return out
    out['owner']=obs['owner']
    if obs.get('hasScriptContext') is False:return dict(out,result=FALSE,reason='AIActionHelper rejects a missing script context.')
    if obs.get('hasScriptContext') is not True:return out
    if obs.get('present') is False:return dict(out,result=FALSE,reason='GameObject.IsCooldownActive returns false without a cooldown system.')
    if obs.get('present') is not True:return out
    cid=get(obs,'byName',name)
    if type(cid)!=int or not -(1<<31)<=cid<1<<31:return out
    exists=get(obs,'exists',str(cid))
    if type(exists)!=bool:return out
    return dict(out,cid=cid,result=_bool(exists),reason='Owner and name resolve to cooldown ID '+str(cid)+'. The supplied DoesCooldownExist result is '+str(exists).lower()+'.')


def cooldown(node,sc,context,initial):
    name=node['reference']['name']
    source=context.get('scriptRegistration')
    if source:
        node['scriptRegistration']=source
        event=get(sc,'scriptTimers',name)
        if get(event,'source')==source['method'] and get(event,'accepted') is True:
            start,now=get(event,'startedAt'),get(event,'now')
            duration=script_duration(source,event)
            if duration is not None and all(_number(v) for v in (start,now)) and 0<=start<=now:
                node['scriptWindow']=dict(name=name,startedAt=start,now=now,duration=duration,expires=start+duration,
                         active=now<start+duration,source=source['method'],scope='Nominal interval after the supplied successful registration')
    observed=activity(sc,name)
    if not observed:return initial
    node['timerActivity']=observed
    if name=='ShootingSpotSelection':
        a,b=fp32(get(sc,'shootingSpot','coverZ')),fp32(get(sc,'shootingSpot','targetZ'))
        if a is not None and b is not None:
            delta=fp32(a-b)
            if delta is not None:
                result=TRUE if delta>=1.5 or observed['result']==FALSE else FALSE if observed['result']==TRUE else UNKNOWN
                node['shootingSpot']=dict(result=result,deltaZ=delta,threshold=1.5,method='EvaluateShootingSpot')
    policy=get(sc,'cooldowns',name,'policy')
    if policy not in ('active','ready') or observed['result']==UNKNOWN or 'cid' not in observed:return initial
    value=observed['result']==TRUE
    if initial[0]!=UNKNOWN and initial[0]!=_bool(value==(policy=='active')):
        return UNKNOWN,'The supplied expiration comparison disagrees with the observed cooldown ID lookup.'
    node['policy']=policy
    return _bool(value==(policy=='active')),observed['reason']+' Applying the supplied '+policy+' policy. Native selector polarity remains unverified.'


def route_close(db,s,sc,node,stack,budget):
    initial=route_repair(db,s,sc,node,stack,budget)
    if node.get('repairState')!='open' and node['mode']!='AICooldownCond':return initial
    rec=db.execute('SELECT payload FROM closure.review WHERE s=? AND k=?',(s,int(node['id']))).fetchone()
    if not rec:return initial
    row=json.loads(rec[0])
    ctx=row['inspection']
    node.update(closureState=row['state'],mode=row['mode'],required=row['required'])
    if row['state']=='timer':return cooldown(node,sc,ctx,initial)
    if row['state']=='open':
        if 'effector' in ctx:
            proof=ctx['effector']
            node['downstream']=dict(method='ApplyObjectActionEffector.ActionOn',action=proof['action']['name'],
                                    processRequest=effector_gate(sc.get('effectorCallback'),proof['probability']['value']),
                                    scope='Only after supplied invocation. The prerequisite itself is unresolved.')
        return initial
    node['scriptMethods']=ctx.get('methods',[])
    if row['state']=='native':return native_gate(node,sc,values(node['fields']),initial)
    if row['mode']=='aggressionBinding':
        if initial[0]!=UNKNOWN and get(sc,'actor','puppet') is None:return initial
        return aggressive(node,sc,ctx)
    if row['mode']=='emptyPool':return pool(node,sc,ctx)
    if row['mode']=='visibleCallback':
        receiver=get(sc,'ui','controller')
        if receiver in ('inkIGameController','RipperDocGameController','WardrobeUIGameController','gameuiInventoryGameController') and get(sc,'ui','method')=='ReadUICondition':
            return FALSE,'Visible is distinct from IsIntroFinished and IsSetEquippingSubMenu. The supplied callback returns false. The non-custom UI dispatch remains unknown.'
        return UNKNOWN,node['required']
    return selector(node,sc,ctx)

