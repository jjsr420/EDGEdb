"""Trace the last eleven predicate handlers and each cooldown path in pinned local stock data."""
import argparse
from collections import Counter,defaultdict
from contextlib import closing,ExitStack
from hashlib import sha256
from itertools import product
from math import floor,isfinite
from pathlib import Path
from struct import pack,unpack
import sys
import json
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly,exclusive
from edgedb.gameplay import identifier
from edgedb.p4_conditions import evaluate
from edgedb.p4_conditions_spatial import values
from tools.close_conditions import ROOTS,Audit,REPORT as PREVIOUS,CLOSE,EQUIPMENT,record,require
from tools.p4_scripts_reader import uint,code

REPORT=ROOT/'planning/resolve-handlers.json'
DIR=HOME/'structures'
SUB='AISubActionStartCooldown_Record_Implementation'
ACT='TweakAIActionAbstract'
CHECK='TweakAIActionConditionAbstract'
USER='interactionWidgetGameController'
BUFF='BaseStatusEffect.Intelligence_Central_Milestone_3_Overclock_Buff'
MISSING='WaitForItemSpawnCooldown'


def f32(value):
    if type(value) not in (float,int) or abs(value)>3.4028234663852886e38 or not isfinite(value):
        raise ValueError('A finite, representable REDscript float is required')
    return unpack('<f',pack('<f',value))[0]


def payment(cost,*,memory=None,statuses=None,health=None,healthCost=None):
    """CanPayCost(null,true) on the single loaded Memory component. Stable reads within a callback."""
    if type(cost)!=int or not 0<=cost<2**31 or memory is None:return dict(result='unknown')
    m=f32(memory)
    if not 0<=m<2**31:raise ValueError('Memory outside FloorF input range')
    if floor(m)>=cost:return dict(result='true',via='Memory',available=floor(m))
    if type(statuses)!=list or any(type(t)!=str for t in statuses):return dict(result='unknown')
    if BUFF not in statuses:return dict(result='false',via='Insufficient Memory without overclock')
    if health is None or healthCost is None:return dict(result='unknown')
    # The helper rereads Memory and compares Float values before computing healthReduction.
    if m>=f32(cost):return dict(result='false',via='No shortage on the Float comparison')
    reduction=f32(f32(healthCost)*f32(f32(cost)-m))
    remainder=f32(f32(health)-reduction)
    return dict(result=str(remainder>0).lower(),via='Overclock',healthReduction=reduction,remainder=remainder)


def callback(delay,minimum,method,elapsed=None):
    """When does a delivered AISubActionStartCooldown callback invoke StartCooldowns?"""
    if method not in ('Activate','Update','Deactivate'):raise ValueError('Unsupported callback')
    d,m=f32(delay),f32(minimum)
    if method=='Activate':return d==0
    if (method=='Update' and d<=0) or (method=='Deactivate' and d>=0):return False
    if elapsed is None:return None if method=='Update' or m>0 else True
    t=f32(elapsed)
    if t<0:raise ValueError('Invalid elapsed time')
    if m>0 and m>t:return False
    return method=='Deactivate' or t>=d


def fieldset(db,s,key,fields):
    r=record(db,s,int(key) if str(key).isdigit() else identifier(key),set(fields))
    require(r and len(r['fields'])==len(fields),'Changed record or fields '+str(key))
    return r


def val(r,key):
    return r['fields'][key]['value']


def source_script(raw,ledger):
    script=Audit(raw)
    bundle=script.b
    calls=[]
    def inspect(owner,name,wanted,contains=''):
        method=script.symbol(owner,name,contains)
        f=script.member(owner,name,contains)
        refs={x['pc']:x for x in script.operands(owner,name,contains)}
        body=code(raw,f.body,f.end,uint(raw,f.body-4))
        steps=[]
        for op,at,pc in body:
            if pc not in wanted:continue
            v=refs.get(pc,{})
            if op in (48,90):actual=bundle.symbols[uint(raw,at+1)].name
            elif op==37:actual=bundle.names[uint(raw,at+5)]
            else:actual=v.get('name',v.get('value',v.get('skip','opcode'+str(op))))
            require(actual==wanted[pc],f'Changed operand {owner}.{name} +{pc}, saw {actual}')
            steps.append(dict(v,at=at,pc=pc,op=op,operand=actual))
        require(len(steps)==len(wanted),'Missing bytecode steps')
        calls.append(dict(method,steps=steps,bodySha=sha256(raw[f.body:f.end]).hexdigest()))

    inspect('ApplyObjectActionEffector','ActionOn',{3:'OperatorLogicNot',18:'m_triggered',67:'OperatorLessEqual',91:'m_probability',
        111:'PuppetAction',132:'RegisterAsRequester',188:'SetExecutor',204:'GetPlayer',261:'SetObjectActionID;TweakDBID',
        298:'SetUp',367:'CanPayCost',382:'opcode1',383:'opcode19',397:'ProcessRPGAction;GameInstanceGameplayRoleComponent',443:'m_triggered'})
    inspect('PuppetAction','GetObjectActionRecord',{2:'GetObjectActionRecord',17:'m_objectActionID'})
    inspect('ScriptableDeviceAction','SetObjectActionID',{1:'m_objectActionID',30:'GetObjectActionRecord',55:'opcode52',64:'m_costComponents'})
    inspect('BaseScriptableAction','CanPayCost',{46:'GetExecutor',120:'Costs',212:'GetCost;',602:'StatPool',618:'StatPoolType',644:'FloorF',
        671:'GetStatPoolValue',739:'opcode20',745:'OperatorLess',789:'IsOverclockedStateActive',840:'checkForOverclockedState',
        880:'CanPayWithHealthInOverclockedState',929:'opcode20',934:'opcode20',965:'opcode19'})
    inspect('QuickHackableHelper','IsOverclockedStateActive',{32:'ObjectHasStatusEffect',57:BUFF})
    inspect('QuickHackableHelper','CanPayWithHealthInOverclockedState',{135:'Health',235:'Memory',370:'OverclockedStateHealthCost',
        391:'OperatorGreaterEqual',457:'opcode20',468:'OperatorMultiply',492:'OperatorSubtract',544:'OperatorGreater',559:'OperatorSubtract',593:0.0})
    inspect('BaseScriptableAction','CompleteAction',{293:'CompletionEffects',521:'ProcessStatusEffects;script_ref<array<ObjectActionEffect_Record>>GameInstance'})
    inspect('BaseScriptableAction','ProcessStatusEffects',{226:'Recipient',242:'Type',537:'Target',673:'ApplyStatusEffect',688:'m_requesterID',741:'StatusEffect'})
    inspect('NPCDetectingPlayerPrereq','OnRegister',{58:'NPCDetectingPlayerPrereqState',153:'RegisterListenerFloat',190:'PuppetState',199:'DetectionPercentage'})
    inspect('NPCDetectingPlayerPrereq','IsFulfilled',{40:'NPCPuppet',62:'OperatorGreater',90:'GetDetectionPercentage',106:'m_threshold'})
    inspect(USER,'OnChangeActiveVisualizer',{29:'m_isActive',38:'OperatorLogicOr',53:'OperatorLogicAnd',80:'OperatorEqual',123:'OperatorEqual',156:'m_id',167:'UpdateVisibility'})
    inspect(USER,'UpdateVisibility',{156:'SetButtonVisibility',171:'OperatorLogicAnd',186:'m_isActive',198:'OperatorLogicNot',213:'m_areContactsOpen'})
    inspect(USER,'ResolveRootVisibility',{13:'SetVisible',28:'OperatorLogicAnd',43:'m_dataActive',55:'OperatorLessEqual',70:'m_pendingRequests',79:'opcode3'})
    inspect('TweakAIActionCondition','GetActionRecord',{1:'GetActionRecord',25:'m_record'})
    inspect('TweakAIActionRecord','GetActionRecord',{18:'GetOverriddenNode',109:'GetID',215:'AIAction_Record'})
    inspect(CHECK,'Check',{18:'Initialize',501:'ActivationCheck',667:'ActivationCheck'})
    inspect('AICondition','ActivationCheck',{35:'GetTweakActionSystem',69:'ActivationCheck',114:'GetID'})
    inspect(CHECK,'Initialize',{76:'OperatorNotEqual',134:'StartInitCooldowns',160:'opcode20'})
    inspect(CHECK,'StartInitCooldowns',{23:'GetInitCooldownsCount',111:'GetInitCooldownsItem',136:'StartCooldown'})
    inspect(ACT,'Deactivate',{91:'DeactivateGeneralSubActions',196:'m_actionRecord',288:'StartCooldowns'})
    inspect(ACT,'DeactivateGeneralSubActions',{38:'GetSubActionsCount',127:'GetSubActionsItem',152:'Deactivate'})
    inspect('TweakAISubAction','Deactivate',{31:'CallDeactivateSubAction',56:'subActionRecord'})
    inspect(ACT,'StartCooldowns',{23:'GetCooldownsCount',111:'GetCooldownsItem',136:'StartCooldown'})
    inspect(SUB,'Activate',{3:'OperatorEqual',31:'Delay',47:0.,53:'StartCooldowns'})
    inspect(SUB,'Update',{3:'OperatorLessEqual',31:'Delay',117:'MinActionDuration',142:'OperatorGreater',186:'duration',
                           261:'Delay',286:'OperatorGreaterEqual',301:'duration',323:'Delay',341:'StartCooldowns'})
    inspect(SUB,'Deactivate',{46:'MinActionDuration',71:'OperatorGreater',115:'duration',131:'OperatorLess',159:'Delay',175:0.,181:'StartCooldowns'})
    inspect(SUB,'StartCooldowns',{22:'GetCooldownsCount',150:'StartCooldown',186:'GetCooldownsItem'})
    inspect('AIActionHelper','StartCooldown',{123:'OperatorLess',151:'Duration',247:'OperatorEqual',297:'RemoveCooldown',
               380:'GetActivationConditionCount',487:'CheckActionCondition',524:'GetActivationConditionItem',814:'Register'},'AIActionCooldown_Record')
    native=[script.symbol(o,n) for o,n in [('AIScriptUtils','CheckCooldownConditions'),('AIScriptUtils','CheckActionCondition'),
              ('AITweakActionSystem','ActivationCheck'),('AIScriptUtils','CallDeactivateSubAction'),('DeviceAction','SetUp')]]
    require(all(r['native'] and not r['body'] for r in native),'Native method now has a body')
    tokens=set(bundle.names)|set(bundle.strings)|set(bundle.tweaks)
    symbols=sorted({x['handler'] for x in ledger}|{x['name'] for x in ledger}|{MISSING,'DashBackCooldown','CerberusEscapeOpportunityCooldown',
                          'Interactions.LootVisualizerFamilyPrereq','Interactions.DeviceVisualizerFamilyPrereq','DeviceDetectingPlayerPrereq'})
    matches=[dict(name=k,literal=k in tokens,declared=k in bundle.classes) for k in symbols]
    require(not any(x['declared'] or x['literal'] for x in matches),'New matching symbol in script bundle')
    require(script.enum('gameVisionModeType')['members']==dict(Default=0,Focus=1),'New vision mode')
    return dict(methods=calls,native=native,checkedNames=matches,tiers=script.enum('GameplayTier')['members'],
                visionModes=script.enum('gameVisionModeType')['members'])


def controls():
    def twin(f):return [f(x) for x in (True,False)]
    def movement(name):return twin(lambda yes:dict(movement={name:yes}))
    def tier(k):
        return twin(lambda yes:dict(actors=dict(Owner=dict(abilities=['Ability.IsTier'+str(k if yes else 5-k)+'Archetype']))))
    def visible(yes):
        return dict(actors=dict(CombatTarget=dict(present=True,isVisible=yes,
            equipment={'AttachmentSlots.WeaponRight':'Items.Preset_Unity_Default','AttachmentSlots.WeaponLeft':None})))
    def cover(yes):
        return dict(actors=dict(Owner=dict(abilities=['Ability.CanUseCovers'] if yes else []),
                               CombatTarget=dict(statusTags=['Cloak'])),
                    covers=dict(CurrentCover=dict(id=7,available=True,awareOfFlanking=False,hasExposureMethods=True),
                                SelectedCover=dict(id=7),DesiredCover=dict(id=7)),signals=[],squad=dict(hasTickets=[]))
    return {
        'RMAMovePolicy':movement('constrainedByRestrictedArea'),
        'HitMovePolicy':twin(lambda yes:dict(actors=dict(Owner=dict(hitHistory=dict(time=3,last=2 if yes else 1,severity=1))))),
        'AvoidLOSMovePolicy':twin(visible),
        'PauseByDynamicCollision':movement('isPauseByDynamicCollision'),
        'MovePolicyCooldownCoverActivation':twin(cover),
        'HackApplied':tier(2),
        'LOSMovePolicy':movement('lineOfSightFailed'),
        'PathMovePolicy':movement('pathFindingFailed'),
        'HackAppliedT3':tier(3),
        'CatchupDistanceDestinationReached':twin(lambda yes:dict(movement=dict(distanceToDestination=0.1 if yes else 1))),
        'SprintHarass':twin(lambda yes:dict(movement=dict(distanceToDestination=.01,isMoving=False,isDestinationCalculated=True),
                                          positions=dict(Owner=[0,0,0],CombatTarget=[10 if yes else 3,0,0]))),
        'AvoidLOSSprint':twin(visible)}


def trials(evaluate_here,key,scenarios):
    out=[]
    for sc in scenarios:
        r=evaluate_here(key,sc)
        out.append(dict(scenario=sc,result=r['result'],reason=r['reason']))
    return out


def timer_paths(src,s,timers,evaluate_here):
    definitions={d['id']:d for t in timers for d in t['evidence']['definitions']}
    sources=defaultdict(list)
    names=defaultdict(set)
    gates={}
    transitions=Counter()
    stats=Counter()
    tests=controls()
    byname=defaultdict(list)
    for k,x in sorted(definitions.items()):
        definition=fieldset(src,s,k,['duration','activationCondition','name'])
        require(all(val(definition,f)==x[f] for f in definition['fields']),'Cooldown evidence drift')
        routes=[]
        for parent,field,index,kind in src.execute('''SELECT r.src,r.field,r.idx,d.kind FROM reference r INDEXED BY inbound
                JOIN definition d ON d.s=r.s AND d.k=r.src WHERE r.s=? AND r.dst=? ORDER BY r.src,r.field,r.idx''',(s,int(k))):
            if kind=='AICooldownCond':continue
            is_sub=kind=='AISubActionStartCooldown'
            require((kind,field) in {('AIAction','cooldowns'),('AISubActionStartCooldown','cooldowns'),('AIAction','initCooldowns')},'New start site')
            p=fieldset(src,s,parent,[field]+(['delay','minActionDuration'] if is_sub else []))
            require(val(p,field)[index]==k,'Registration slot drift')
            route=dict(id=p['id'],name=p['name'],field=field,index=index,flat=p['fields'][field]['flat'],at=p['fields'][field]['valueAt'])
            if is_sub:
                d,m=val(p,'delay'),val(p,'minActionDuration')
                stage='Deactivate' if d<0 else 'Activate' if d==0 else 'Update'
                minimum=max(0,d,m) if d else 0
                require(callback(d,m,stage,minimum),'Missed timing threshold')
                for phase in ('Activate','Update','Deactivate'):
                    require(callback(d,m,phase,minimum)==(phase==stage),'Timing overlap')
                if minimum:require(not callback(d,m,stage,minimum/2),'Premature start')
                route.update(phase=stage,delay=d,minActionDuration=m,earliest=minimum)
            else:
                route['phase']='Initialize on record change' if field=='initCooldowns' else 'Action deactivation'
            transitions[route['phase']]+=1
            routes.append(route)
        if x['activationCondition']:
            gate,=x['activationCondition']
            if gate not in gates:
                row=fieldset(src,s,gate,['condition'])
                key=row['name'].split('.')[1].split('_')[0].removesuffix('Cooldown')
                cases=trials(evaluate_here,gate,tests[key]+[{}])
                require([r['result'] for r in cases]==['true','false','unknown'],'Changed gate '+key)
                gates[gate]=dict(record=row,scenarios=cases,uses=[])
            gates[gate]['uses'].append(k)
            stats['conditional']+=1
            stats['conditionalWithRoute']+=bool(routes)
        if x['duration']>0:
            stats['positiveDefinitions']+=1
            if routes:
                stats['startDefinitions']+=1
                names[x['name']].add(x['duration'])
            else:stats['noStartDefinitions']+=1
        byname[x['name']].append(dict(record=definition,startFields=routes))
    for t in timers:
        name=t['timer']
        reg=t['inspection'].get('scriptRegistration',{}).get('method')
        sources[name].append(dict(id=t['id'],record=t['name'],definition=t['definition'],invert=t['inverted'],script=reg))
        stats['withStartSource']+=bool(names[name] or reg)
    ledger={n:dict(checks=sources[n],definitions=byname[n],startDurations=sorted(names[n])) for n in sorted(sources)}
    no_start=[n for n,x in ledger.items() if not x['startDurations'] and not any(y['script'] for y in x['checks'])]
    los=[n for n in ledger if n.endswith('RingLOSMovePolicy')]
    require(len(los)==4 and all(ledger[n]['startDurations']==[1.5] for n in los),'LOS duration drift')
    for n in los:
        for z in ledger[n]['definitions']:
            k,=val(z['record'],'activationCondition')
            expected='LOSMovePolicy' if z['startFields'] else 'PathMovePolicy'
            require(expected+'Cooldown_inline0' in gates[k]['record']['name'] and val(z['record'],'duration')==(1.5 if z['startFields'] else 3),'Ring route changed')
    stats.update(timerChecks=len(timers),timerNames=len(ledger),timerGates=len(gates),gateControls=len(gates)*3,
                 noStartChecks=len(timers)-stats['withStartSource'],ringNames=len(los),startLinks=sum(transitions.values()))
    return dict(counts=dict(stats),gates=gates,phases=dict(transitions),timers=ledger,withoutStart=no_start,ringNames=los)


def hacking(src,s,timers,run):
    byId={x['record']['id']:x['record'] for x in timers['timers']['HackApplied']['definitions']}
    data=[]
    for action in ['NetrunnerActions.HackAction','NetrunnerActions.HackAction_MaxTac','Oda.OdaHackLocomotion']:
        root=fieldset(src,s,action,['subActions','cooldowns'])
        entries=[]
        for key in val(root,'subActions'):
            kind=src.execute('SELECT kind FROM definition WHERE s=? AND k=?',(s,int(key))).fetchone()[0]
            if kind!='AISubActionStartCooldown':continue
            sub=fieldset(src,s,key,['cooldowns','delay','minActionDuration'])
            if callback(val(sub,'delay'),val(sub,'minActionDuration'),'Deactivate'):
                for cd in val(sub,'cooldowns'):
                    if cd in byId:entries.append(dict(subAction=sub,definition=cd))
        for cd in val(root,'cooldowns'):
            if cd in byId:entries.append(dict(subAction=None,definition=cd))
        matrix=[]
        for abilities in ([2],[3],[2,3],[]):
            scenario=dict(actors=dict(Owner=dict(abilities=['Ability.IsTier'+str(i)+'Archetype' for i in abilities])))
            durations=[]
            for item in entries:
                cd=byId[item['definition']]
                gate,=val(cd,'activationCondition')
                verdict=run(gate,scenario)['result']
                require(verdict!='unknown','Inconclusive tier gate')
                if verdict=='true':durations.append(val(cd,'duration'))
            matrix.append(dict(scenario=scenario,eligibleDurations=durations))
        data.append(dict(root=root,entries=entries,matrix=matrix))
    require([[r['eligibleDurations'] for r in v['matrix']] for v in data]==[[[12],[8],[],[]],[[],[8],[],[]],[[12,15],[8],[],[]]],'Unexpected HackApplied selection')
    return data


def devices(src,rec,s,ledger):
    state,=[x for x in ledger if x['handler']=='DeviceDetectingPlayerPrereqState' and x['inbound']]
    def read(k,*fields):return fieldset(src,s,k,fields)
    action=read('MinigameAction.NetworkAutoLocomotionHack','completionEffects','targetPrereqs','instigatorPrereqs','memoryCost')
    effect=read(*val(action,'completionEffects'),'statusEffect','recipient')
    recipient=read(val(effect,'recipient'),'enumName')
    buff=read(val(effect,'statusEffect'),'packages','duration','maxStacks')
    package=read(*val(buff,'packages'),'effectors')
    effector=read(*val(package,'effectors'),'prereqRecord','effectorClassName','removeAfterActionCall','removeAfterPrereqCheck')
    require(val(effector,'prereqRecord')==state['id'] and val(recipient,'enumName')=='Target','Missing target chain')
    details=state['inspection']['effector']
    call=read(details['actionID']['value'],'costs','actionName')
    cost=read(*val(call,'costs'),'statPool','costMods')
    pool=read(val(cost,'statPool'),'enumName','stat')
    require(pool['name']=='BaseStatPools.Memory' and val(pool,'enumName')=='Memory' and cost['kind']=='StatPoolCost','Different payment component')
    terms=[]
    for key in val(cost,'costMods'):
        fields=['statType','modifierType','value']
        row=read(key,*fields)
        if row['kind']=='CombinedStatModifier':
            row=read(key,*fields,'opSymbol','refObject','refStat')
            row['refName']=read(val(row,'refStat'))['name']
        require(val(row,'statType')==val(pool,'stat'),'Different cost stat')
        terms.append(row)
    owners=defaultdict(list)
    for k,slot,field in src.execute('SELECT src,idx,field FROM reference INDEXED BY inbound WHERE s=? AND dst=? ORDER BY src',(s,int(action['id']))):
        r=read(k,'objectActions')
        require(r['kind']=='Character' and field=='objectActions' and val(r,field)[slot]==action['id'],'Unexpected caller')
        owners[slot].append(dict(id=str(k),name=r['name'],flat=r['fields'][field]['flat'],at=r['fields'][field]['valueAt']))
    unattributed=rec.execute('SELECT count(*) FROM supplement WHERE s=? AND dst=? AND src IS NULL',(s,int(action['id']))).fetchone()[0]
    scenarios=[dict(cost=4,memory=4),dict(cost=4,memory=3.5,statuses=[]),
               dict(cost=4,memory=3.5,statuses=[BUFF],health=5,healthCost=10),
               dict(cost=4,memory=3.5,statuses=[BUFF],health=5.25,healthCost=10),dict(cost=4,memory=3.5)]
    trials=[dict(inputs=t,**payment(**t)) for t in scenarios]
    require([r['result'] for r in trials]==['true','false','false','true','unknown'],'Overclock boundary')
    return dict(action=action,chain=[effect,recipient,buff,package,effector],condition=state['id'],details=details,calledAction=call,
                cost=cost,pool=pool,terms=terms,controls=trials,characters=sum(map(len,owners.values())),unassigned=unattributed,
                slots=[dict(index=k,count=len(v),example=v[0]) for k,v in sorted(owners.items())])


def visibility(src,s,script,run):
    matrix=[]
    for tier,mode,controls_device in product(sorted(set(script['tiers'].values())-{0}),script['visionModes'],[False,True]):
        scenario=dict(gameTier=tier,visionMode=mode,isDeviceControlled=controls_device)
        case=dict(scenario=scenario)
        for family in ('Loot','Device'):
            r=run('Interactions.'+family+'VisualizerFamilyPrereq',scenario)
            failed=[c['name'] for c in r['children'] if c['result']=='false']
            expected=tier>=3 or family=='Loot' and (mode!='Default' or controls_device)
            require(r['result']==('false' if expected else 'unknown') and bool(failed)==expected,'Unexpected visualizer parent')
            case[family]=dict(result=r['result'],failed=failed)
        matrix.append(case)
    return dict(parents=[fieldset(src,s,'Interactions.'+family+'VisualizerFamilyPrereq',['nestedPrereqs','aggregationType']) for family in ('Loot','Device')],
                scenarios=matrix,blocked={k:sum(x[k]['result']=='false' for x in matrix) for k in ('Loot','Device')})


def wait_chain(src,s,cat,scan,stock,run):
    root=fieldset(src,s,'ItemHandling.CombatCanEquipWeapon',['activationCondition','initCooldowns','cooldowns','animData'])
    entry=fieldset(src,s,val(root,'activationCondition'),['condition'])
    group=fieldset(src,s,val(entry,'condition'),['AND','invert'])
    cond=fieldset(src,s,val(group,'AND')[0],['cooldowns','invert'])
    timer=fieldset(src,s,*val(cond,'cooldowns'),['name','duration'])
    require(val(timer,'name')==MISSING and val(timer,'duration')==-1 and not val(root,'initCooldowns') and not val(root,'cooldowns'),'Changed WaitForItemSpawn path')
    rows=[]
    for t in scan.execute('''SELECT * FROM typed t JOIN host h USING(sha)
              WHERE t.k=? AND h.cat=? ORDER BY sid,ordinal,chunk''',(int(root['id']),cat)):
        names=[r[0] for r in stock.execute('SELECT DISTINCT name FROM names WHERE k=? ORDER BY name',(t['depot'],))]
        require(t['kind']=='TweakAIActionCondition' and t['field']=='record' and t['raw']==root['id'],'Different behavior client')
        rows.append(dict(t,names=names))
    scenarios=[dict(actors=dict(Owner=dict(statusTags=[tag]))) for tag in ['CrippledArm','DismemberedArm']]
    scenarios.extend([dict(covers=dict(SelectedCover=dict(kind='Low',action='EnteringCover'))),
                      dict(movement=dict(isUsingOffMeshLink=True,offMeshLinkType='Ladder')),{}])
    matrix=trials(run,entry['id'],scenarios)
    require(len(rows)==6 and [x['result'] for x in matrix]==['false']*4+['unknown'],'Behavior caller drift')
    return dict(archiveClients=rows,chain=[root,entry,group,cond,timer],matrix=matrix)


def edition(src,rec,cl,scan,stock,s,cat,ed,script,prior):
    run=lambda k,sc:evaluate(cat,ed,k,sc)
    ledger=prior['residualLedger']
    refs=[]
    for r in ledger:
        k=int(r['id'])
        got=run(r['id'],{})
        require(got['result']=='unknown' and got['handler']==r['handler'],'Residual gate changed')
        callers=[dict(x) for x in src.execute('SELECT src,idx,field FROM reference INDEXED BY inbound WHERE s=? AND dst=? ORDER BY src,idx',(s,k))]
        supplement=rec.execute('SELECT count(*) FROM supplement WHERE s=? AND dst=?',(s,k)).fetchone()[0]
        memberships=rec.execute('SELECT count(*) FROM membership WHERE s=? AND dst=?',(s,k)).fetchone()[0]
        archiveRefs=sum(scan.execute('SELECT count(*) FROM '+table+' WHERE k=?',(k,)).fetchone()[0] for table in ('typed','compiled'))
        require(len(callers)==r['inbound'] and not (supplement or memberships or archiveRefs),'New reference to a residual')
        refs.append(dict(id=r['id'],name=r['name'],className=r['handler'],direct=callers,supplement=supplement,memberships=memberships,
                         archiveRefs=archiveRefs,reason=r['reason'],required=r['required'],fields=values(got['fields'])))
    timers=[json.loads(t[0]) for t in cl.execute("SELECT payload FROM review WHERE s=? AND state='timer' ORDER BY k",(s,))]
    paths=timer_paths(src,s,timers,run)
    pairs=hacking(src,s,paths,run)
    auto=devices(src,rec,s,ledger)
    ui=visibility(src,s,script,run)
    waiting=wait_chain(src,s,cat,scan,stock,run)
    counts=dict(paths['counts'],remainingBoundary=len(refs),linkedResidual=sum(bool(x['direct']) for x in refs),newlyModelled=0,
                characters=auto['characters'],unassigned=auto['unassigned'],paymentControls=len(auto['controls']),
                behaviorClients=len(waiting['archiveClients']),waitControls=len(waiting['matrix']),hackControls=sum(len(x['matrix']) for x in pairs),
                visualizerChecks=2*len(ui['scenarios']),blockedLoot=ui['blocked']['Loot'],blockedDevice=ui['blocked']['Device'])
    counts['blockedParents']=counts['blockedLoot']+counts['blockedDevice']
    summary=f"{counts['blockedParents']} of {counts['visualizerChecks']} visualizer cases fail on known sibling checks. {auto['characters']:,} Character records list the AutoLocomotion minigame action. The 11 native or incomplete predicates still lack full rules."
    findings=[
        dict(title='The two visibility parents have different limits',detail='Across tiers 1 to 5, both vision modes and both device control states, 18 of 20 loot cases and 12 of 20 device cases are blocked. The remaining cases need the native visibility check.'),
        dict(title='The sensor sits behind a target effect',detail=f"The target completion effect appears on a minigame action listed by {auto['characters']:,} Character records. {auto['unassigned']} additional flats have no bound owner. The NPC detection listener registers a different state class."),
        dict(title='When a payment can pass',detail='On the downstream PuppetAction callback, the cost component uses Memory. An overclock health payment must leave strictly positive health. The final cost depends on the executor and stat calculations.'),
        dict(title='Six behavior files depend on a weapon condition',detail='The WaitForItemSpawnCooldown path reaches police retreat, alerted, background combat, combat root, Cerberus and Ribakov behavior records. Its own duration is negative and no start was established.'),
        dict(title='Check fields and timer starts differ',detail=f"{counts['noStartDefinitions']} of {counts['positiveDefinitions']} positive durations lack a direct start field. Four ring checks hold three seconds with path failure, while the start fields point to 1.5 seconds with line of sight failure."),
        dict(title='HackApplied depends on the action and archetype',detail='The standard hack has a 12 second tier 2 branch and an 8 second tier 3 branch. Oda has an additional 15 second tier 2 entry. Native dispatch and replacement of same-name cooldowns remain unknown.')]
    return dict(sha=prior['sha'],counts=counts,summary=summary,findings=findings,examples=[
        dict(title='Loot at tier two',detail='Device control prevents loot while the device parent still needs visibility.',scenario=dict(gameTier=2,isDeviceControlled=True,visionMode='Default')),
        dict(title='Overclock with half a Memory unit missing',detail='At a supplied cost of 4 and a health rate of 10, 5 health fails. 5.25 health passes.',controls=auto['controls'][2:4]),
        dict(title='Oda hack locomotion',detail='The tier 2 gate matches two potential durations. Only the tier 3 gate matches 8 seconds.',matrix=pairs[-1]['matrix'])],
        handlers=refs,visualizers=ui,autoLocomotion=auto,weapon=waiting,registrations=paths,hackApplied=pairs)


def build(verify):
    raw=PREVIOUS.read_bytes()
    old=json.loads(raw)
    data=dict(version='resolve-handlers-1',generation=old['generation'],sourceSha=sha256(raw).hexdigest(),catalogs={})
    with ExitStack() as stack:
        src,rec,cl,scan=[stack.enter_context(closing(open_readonly(p))) for p in (EQUIPMENT,DIR/'p4-records.sqlite',CLOSE,DIR/'p4-consumers-scan.sqlite')]
        pins=dict(scan.execute('SELECT * FROM metadata'))
        for cat,prior in old['catalogs'].items():
            current_path=current(HOME,cat)
            require(pins[cat]==prior['snapshot'] and current_path.stem==cat+'-'+prior['snapshot'] and pins['generation']==data['generation'],'Archive scan drift')
            folder=ROOTS[cat]/'r6/cache'
            raw=(folder/'final.redscripts').read_bytes()
            require(sha256(raw).hexdigest()==prior['scriptSha'],'Changed scripts')
            script=source_script(raw,prior['editions']['ep1']['residualLedger'])
            out=dict(snapshot=prior['snapshot'],scriptSha=prior['scriptSha'],script=script,editions={})
            with closing(open_readonly(current_path)) as stock:
                for ed,items in prior['editions'].items():
                    s,file,sha=src.execute('SELECT s,file,sha FROM source WHERE cat=? AND edition=?',(cat,ed)).fetchone()
                    require(sha==items['sha']==sha256((folder/file).read_bytes()).hexdigest(),'Changed edition')
                    require(tuple(cl.execute('SELECT generation,snapshot,sha,scriptSha FROM source WHERE s=?',(s,)).fetchone())==
                            (data['generation'],prior['snapshot'],sha,prior['scriptSha']),'Closure evidence drift')
                    require(tuple(rec.execute('SELECT cat,edition,sha FROM source WHERE s=?',(s,)).fetchone())==(cat,ed,sha),'Reference index drift')
                    row=edition(src,rec,cl,scan,stock,s,cat,ed,script,items)
                    out['editions'][ed]=row
                    print(cat,ed,row['counts'],flush=True)
            out.update({k:out['editions']['ep1'][k] for k in ('summary','counts','examples','findings')})
            data['catalogs'][cat]=out
    if verify:require(json.loads(REPORT.read_bytes())==data,'Changed handler report')
    else:
        stage=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        stage.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
        stage.replace(REPORT)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    with exclusive(DIR,'resolve-handlers'):build(parser.parse_args().check)
