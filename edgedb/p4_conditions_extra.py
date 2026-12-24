"""Explicit predicates for originally unclassified TweakDB conditions.

Only the rule builder derives a criterion. Evaluation never consults game state.
"""
from .p4_conditions import _number, _bool, _compare, _combine, _member, _slot, TRUE, FALSE, UNKNOWN, OPS

QUALITY = ('Common','CommonPlus','Uncommon','UncommonPlus','Rare','RarePlus',
           'Epic','EpicPlus','Legendary','LegendaryPlus','LegendaryPlusPlus')
TARGET = 'AIActionTarget.'
HIT_FIELDS = {'AttackType':'attackType','AttackSubType':'attackSubtype','WeaponEvolution':'weaponEvolution',
              'WeaponItemType':'weaponItemType','TargetNPCType':'npcType','TargetNPCRarity':'rarity',
              'DamageOverTimeType':'dotType'}
HIT_LISTS = {'WeaponType':('weaponTypes','weaponType'),'BodyPart':('zones','bodyPart'),
             'HitFlag':('flags','hitFlag'),'WeaponHasTag':('weaponTags','tagToCheck'),
             'AttackTag':('attackTags','attackTag')}


def named(value):
    return isinstance(value,str) and value not in ('','None','0')


def _check(mode, path, op, expected, **extra):
    return dict(mode=mode,path=path,op=op,expected=expected,**extra)


def _hit(typ,v):
    if typ in HIT_FIELDS:
        key = HIT_FIELDS[typ]
        if named(v.get(key)):
            return _check('hitValue',['hit',key],'is',v[key])
    if typ in HIT_LISTS:
        key,prop = HIT_LISTS[typ]
        if named(v.get(prop)):
            return _check('hitList',['hit',key],'contains',v[prop],negate=bool(v.get('invertHitFlag')))
    if typ=='StatusEffectPresent' and named(v.get('objectToCheck')):
        tag = v.get('checkType')
        key = {'CheckType.Type':'statusTypes','CheckType.Record':'statusEffects','CheckType.Tag':'statusTags'}.get(tag)
        value = v.get('tagToCheck' if tag=='CheckType.Tag' else 'statusEffect')
        if key and named(value):
            return _check('hitStatus',['hit',v['objectToCheck'],key],'contains',value)
    if typ=='DistanceCovered' and v.get('comparisonType') in OPS and _number(v.get('distanceRequired')):
        return _check('hitDistance',['hit','distance'],v['comparisonType'],v['distanceRequired'])
    if typ=='AgentMoving' and named(v.get('object')) and type(v.get('isMoving'))==bool:
        return _check('hitMoving',['hit',v['object'],'moving'],'is',v['isMoving'])


def decide(handler,fields):
    """Return one fully specified criterion or an explicit boundary reason."""
    v = {k:f.get('label',f.get('labels',f['value'])) for k,f in fields.items()}
    if handler=='HitPrereqCondition':
        typ = (v.get('type') or '').removeprefix('Prereqs.')
        rule = _hit(typ,v)
        if not rule:
            return None,'hit context or parameters'
        rule.update(hitType=typ,once=bool(v.get('onlyOncePerShot')))
        return rule,None
    if handler in ('HitTriggeredPrereq','HitReceivedPrereq'):
        if not all(named(v.get(k)) for k in ('pipelineStage','pipelineType','callbackType')) or not v.get('conditions'):
            return None,'hit event registration'
        return dict(mode='hitEvent',event={k:v[k] for k in ('callbackType','pipelineStage','pipelineType')},
                    ignoreWave=v.get('ignoreSelfInflictedPressureWave') is True),None
    if handler in ('PlayerDoesntHaveQuickhackPrereq','PlayerDoesntHaveRecipePrereq'):
        key = 'recipe' if handler=='PlayerDoesntHaveRecipePrereq' else 'quickhack'
        if named(v.get(key)):
            return _check('inventory',[key+'s'],'contains',v[key],negate=True),None
        return None,'empty item parameter'
    if handler=='RarityOfEquippedConsumableItemPrereq' and named(v.get('consumableItemTag')) and v.get('qualityLessThan') in QUALITY:
        return _check('quality',['firstTaggedQuality',v['consumableItemTag']],'qualityLess',v['qualityLessThan']),None
    if handler=='RarityOfEquippedCyberdeckPrereq' and _number(v.get('minimumQuality')):
        # IsFulfilled compares a Quality_Record.Value() by equality.
        return _check('cyberdeck',['equippedCyberdeckQuality'],'Equal',v['minimumQuality']),None
    if handler=='NPCRarityPrereq' and named(v.get('rarity')) and type(v.get('invert'))==bool:
        return _check('rarity',['npcRarity'],'is',v['rarity']),None
    if handler.endswith('PSMPrereq') or handler in ('HighLevelNPCStatePrereq','CurrentHighLevelNPCStatePrereq'):
        if named(v.get('stateName')) and type(v.get('isInState'))==bool and v.get('previousState') is False:
            return _check('state',['states',handler.removesuffix('Prereq')],'is',v['stateName'],negate=not v['isInState']),None
        return None,'state transition or empty name'
    target = v.get('target')
    if isinstance(target,str) and target.startswith(TARGET):
        who = ['actors',target.removeprefix(TARGET)]
        if handler=='AIStatusEffectCond':
            checks = [(a,v.get(b)) for a,b in [('statusEffects','statusEffect'),('statusTypes','statusEffectType'),
                                                ('statusTags','gameplayTag')] if named(v.get(b))]
            if len(checks)==1:
                key,value = checks[0]
                return _check('actorStatus',who+[key],'contains',value),None
        if handler=='AIAbilityCond' and len(v.get('abilities',[]))==1 and named(v['abilities'][0]):
            return _check('actorAbility',who+['abilities'],'contains',v['abilities'][0]),None
        if handler=='AIStateCond' and v.get('inStates') and all(named(x) for x in v['inStates']):
            return _check('actorState',who+['states'],'all' if v.get('checkAllTypes') else 'any',v['inStates']),None
        if handler=='AINPCRarityCond' and named(v.get('rarity')):
            return _check('actorRarity',who+['rarity'],'is',v['rarity']),None
        if handler=='AISlotCond':
            props = [(a,b) for a,b in [('itemType','Type'),('itemCategory','Category'),('itemTag','Tag'),('evolution','Evolution')]
                     if named(v.get(a))]
            if (len(props)==1 and named(v.get('slot')) and not any(named(v.get(k)) for k in
                   ('equipmentGroup','itemID','requestedTriggerModes')) and v.get('triggerModes')==[]
                   and v.get('checkIfEmptySlotIsSpawningItem')==-1):
                return _check('actorSlot',who+['equipment',v['slot']],'item',v[props[0][0]],check=props[0][1]),None
            return None,'equipment group, spawn or trigger mode'
    if handler=='AIPreviousAttackCond' and v.get('timeWindow')==-1:
        if v.get('previousAttackName') and all(named(k) for k in v['previousAttackName']) and v.get('previousAttackDirection')==-1:
            return _check('priorAttack',['previousAttack'],'oneOf',v['previousAttackName']),None
        if not v.get('previousAttackName') and _number(v.get('previousAttackDirection')) and v['previousAttackDirection']>=0:
            return _check('priorDirection',['previousAttackDirection'],'Equal',v['previousAttackDirection']),None
    if handler=='AISignalCond' and named(v.get('name')):
        return _check('signal',['signals'],'contains',v['name']),None
    if handler in ('StatPoolPrereq','ConstantStatPoolPrereq','ConsumableChargesPrereq') and v.get('comparisonType') in OPS:
        if named(v.get('statPoolType')) and len(v.get('valueToCheck',[]))==1:
            unit = 'percent' if v.get('comparePercentage') else 'absolute'
            target = v['objectToCheck'] if named(v.get('objectToCheck')) else 'Subject'
            return _check('pool',['pools',target,v['statPoolType'],unit],v['comparisonType'],None),None
        return None,'compound stat threshold'
    if handler in ('AISpatialCond','AICalculatePathCond','AIOptimalDistanceCond','AIValidCoversCond','AICoverCond','AIGoToCoverCond'):
        return None,'spatial, navigation or cover state'
    if handler in ('TemporalPrereq','AICooldownCond','AIHitCond','StatPoolChangeOverTimePrereq','AIPreviousAttackCond'):
        return None,'elapsed time, randomness or history'
    if handler.startswith('AI'):
        return None,'AI selection or target state'
    if handler=='ObjectActionPrereq':
        return None,'action failure policy'
    return None,'unmodelled handler or missing parameter'


def _at(obj,keys):
    for key in keys:
        if not isinstance(obj,dict):
            return None
        obj = obj.get(key)
    return obj


def _inspect(scenario,rule):
    x = _at(scenario,rule['path'])
    path = '.'.join(rule['path'])
    y,op = rule['expected'],rule['op']
    if op in OPS:
        return _compare(path,x,op,y)
    if op=='qualityLess':
        if x not in QUALITY:
            return UNKNOWN, f'Supply {path} as the quality of the first tagged item.'
        return _bool(QUALITY.index(x)<QUALITY.index(y)),f'{path} is {x}. Required quality below {y}.'
    if op in ('contains','any','all'):
        if op=='all':
            if not isinstance(x,list) or not all(isinstance(k,str) for k in x):
                return UNKNOWN, f'Supply a complete list for {path}.'
            return _bool(all(k in x for k in y)),f'{path} requires all of {", ".join(y)}.'
        return _member(path,x,[y] if op=='contains' else y)
    if op=='oneOf':
        if not named(x):
            return UNKNOWN, f'Supply {path} as a name.'
        return _bool(x in y),f'{path} is {x}. Allowed {", ".join(y)}.'
    if type(x)!=type(y) or x=='':
        return UNKNOWN, f'Supply {path} to check for {y}.'
    return _bool(x==y), f'{path} is {x}. Expected {y}.'


def _event(rule,scenario,children):
    gates = []
    for key,value in rule['event'].items():
        if key=='pipelineType' and value=='All':
            continue
        field = ['hit',key]
        result,reason = _inspect(scenario,_check('event',field,'is',value))
        gates.append(dict(name='hit.'+key,result=result,reason=reason))
    for k,active in [('selfInflictedPressureWave',rule['ignoreWave']),('isMiss',True)]:
        if active:
            outcome,reason = _inspect(scenario,_check('event',['hit',k],'is',False))
            if k=='isMiss' and outcome==FALSE:
                outcome,reason=UNKNOWN,'Miss handling requires the separate miss event.'
            gates.append(dict(name='hit.'+k,result=outcome,reason=reason))
    result,reason = _combine('AND',gates+children)
    if result==UNKNOWN:
        reason = next((g['reason'] for g in gates if g['result']==UNKNOWN),reason)
    return result,reason,gates


def apply_rule(db,s,scenario,fields,f,node):
    row = db.execute('SELECT criterion FROM rule WHERE s=? AND k=?',(s,int(node['id']))).fetchone()
    if not row or not row[0]:
        return UNKNOWN, 'No stored criterion for this condition.'
    import json
    rule = json.loads(row[0])
    node['criterion'] = rule
    if rule['mode']=='hitEvent':
        result,reason,node['eventChecks'] = _event(rule,scenario,node['children'])
        return result,reason
    if rule['mode']=='actorSlot':
        scope = _at(scenario,rule['path'][:2])
        proxy = dict(fields,attachmentSlot=fields['slot'],checkType={'label':'CheckType.'+rule['check']},
                     weaponEvolution=fields.get('evolution'))
        result,reason = _slot(db,s,scope if isinstance(scope,dict) else {},proxy,f,node)
        return result,'.'.join(rule['path'][:2])+' · '+reason
    result,reason = _inspect(scenario,rule)
    if rule.get('negate'):
        result = {TRUE:FALSE,FALSE:TRUE,UNKNOWN:UNKNOWN}[result]
        reason += f' The absence test gives {result}.'
    if rule.get('once') and result==TRUE:
        allowed = _at(scenario,['hit','firstEligible',node['id']])
        result = _bool(allowed) if type(allowed)==bool else UNKNOWN
        reason += f" The once-per-shot check hit.firstEligible.{node['id']} gives {result}."
    return result,reason
