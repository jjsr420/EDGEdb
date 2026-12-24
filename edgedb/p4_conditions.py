"""Read archived condition trees and evaluate supplied scenario values offline."""
from contextlib import closing
import json
import math
import operator
import zlib

from .storage import HOME, open_readonly, current

DB = HOME/'structures/p4-conditions.sqlite'
VERSION = 'p4-conditions-1'
TRUE, FALSE, UNKNOWN = 'true', 'false', 'unknown'
OPS = {'Equal':('==',operator.eq), 'NotEqual':('!=',operator.ne),
       'Greater':('>',operator.gt), 'GreaterOrEqual':('>=',operator.ge),
       'MoreOrEqual':('>=',operator.ge), 'Less':('<',operator.lt), 'LessOrEqual':('<=',operator.le)}


def _source(db,cat,edition):
    pins = dict(db.execute('SELECT * FROM metadata'))
    source = db.execute('SELECT * FROM source WHERE cat=? AND edition=?',(cat,edition)).fetchone()
    if not source:
        raise ValueError('Unknown condition catalog or edition')
    if pins['version']!=VERSION or current(HOME,cat).stem != cat+'-'+pins[cat]:
        raise ValueError('Stale condition index')
    return source['s'], dict(catalog=cat,edition=edition,generation=pins['generation'],snapshot=pins[cat],
                             cache=source['file'],sha=source['sha'],scriptSha=source['scriptSha'])


def search(cat, edition, q='', limit=30, offset=0, *, decisions=True, predicates=True, repairs=True, closure=True):
    """Search by literal substring, including record ID, kind, script handler and mode."""
    if not isinstance(q,str) or len(q)>256 or type(limit)!=int or type(offset)!=int or not (1<=limit<=200 and 0<=offset<=1000000):
        raise ValueError('Expected query ≤256 characters, limit 1–200 and nonnegative offset ≤1000000')
    with closing(open_readonly(DB)) as db:
        s,src = _source(db,cat,edition)
        from .p4_conditions_spatial import attach
        extra=attach(db,s,src)
        table = 'node LEFT JOIN spatial.mapping USING(s,k)' if extra else 'node'
        mode = 'coalesce(mapping.newMode,node.mode)' if extra else 'node.mode'
        if extra and decisions:
            from .p4_conditions_decisions import attach_decisions
            if attach_decisions(db,s,src):
                table += ' LEFT JOIN decisions.review USING(s,k)'
                mode = 'coalesce(review.decisionMode,mapping.newMode,node.mode)'
                if predicates:
                    from .p4_conditions_predicates import attach_predicates
                    if attach_predicates(db,s,src):
                        table += ' LEFT JOIN predicates.predicate USING(s,k)'
                        mode = 'coalesce(predicate.predicateMode,review.decisionMode,mapping.newMode,node.mode)'
                        if repairs:
                            from .p4_conditions_repair import attach_repair
                            if attach_repair(db,s,src):
                                table += ' LEFT JOIN repair.review AS fixes USING(s,k)'
                                mode = 'coalesce(fixes.fixMode,'+mode+')'
                                if closure:
                                    from .p4_conditions_close import attach_close
                                    if attach_close(db,s,src):
                                        table += ' LEFT JOIN closure.review AS latest USING(s,k)'
                                        mode = 'coalesce(latest.finalMode,'+mode+')'
        clause = f" FROM {table} WHERE s=? AND instr(lower(coalesce(name,'')||' '||k||' '||kind||' '||handler||' '||{mode}),lower(?))>0"
        args = (s,q.strip())
        total = db.execute('SELECT count(*)'+clause,args).fetchone()[0]
        rows = db.execute(f'SELECT cast(k as text) id,name,kind,handler,{mode} mode,at'+clause+
                          ' ORDER BY name,k LIMIT ? OFFSET ?',(*args,limit,offset))
        return dict(total=total, rows=[dict(r) for r in rows], offset=offset, limit=limit, source=src)


def _bool(value):
    return TRUE if value else FALSE


def _number(value):
    return type(value) in (int,float) and abs(value) <= 1e300 and math.isfinite(value)


def _compare(label,value,op,target):
    if op not in OPS or not _number(target):
        return UNKNOWN, f'{label} has an unsupported comparison or threshold.'
    symbol,fn = OPS[op]
    if not _number(value):
        return UNKNOWN, f'Supply numeric {label} to check {symbol} {target}.'
    result = _bool(fn(value,target))
    return result, f'{label} is {value}. The comparison {value} {symbol} {target} is {result}.'


def _combine(mode,children):
    if not children:
        return UNKNOWN, 'This group has no recorded operands.'
    if mode=='forward':
        if len(children)!=1:
            return UNKNOWN, 'The condition wrapper has no unique operand.'
        return children[0]['result'], 'Follows the single condition reference.'
    decisive = FALSE if mode=='AND' else TRUE
    opposite = TRUE if mode=='AND' else FALSE
    for child in children:
        if child['result']==decisive:
            return decisive, f"{child['name'] or child['id']} is {decisive}, which decides this {mode} group."
    if any(r['result']==UNKNOWN for r in children):
        return UNKNOWN, f'{mode} has unknown inputs and no decisive {decisive} operand.'
    return opposite, f'All {len(children)} operands are {opposite}.'


def _get(d,key):
    return d.get(key) if isinstance(d,dict) else None


def _member(key,container,targets):
    if not targets:
        return UNKNOWN, f'No explicit {key} target.'
    if not isinstance(container,list) or not all(isinstance(v,str) for v in container):
        return UNKNOWN, f'Supply a complete list for {key} to test {targets[0]}.'
    found = next((x for x in targets if x in container),None)
    if found:
        return TRUE, f'Found {found} in {key}.'
    return FALSE, f'No match in {key} for {", ".join(targets)}.'


def _key_clause(key):
    if type(key) not in (str,int) or not 1<=len(str(key))<=512:
        raise ValueError('Expected a TweakDB ID or exact name')
    if str(key).isascii() and str(key).isdecimal():
        if not 0<int(key)<1<<40:
            raise ValueError('TweakDB ID out of range')
        return 'k=?', int(key)
    return 'name=?', str(key)


def _slot(db,s,scenario,fields,f,node):
    slot = fields.get('attachmentSlot',{}).get('label')
    check = fields.get('checkType',{}).get('label')
    supplied = scenario.get('equipment')
    if not slot or f.get('waitForVisuals'):
        return UNKNOWN, 'The slot is unresolved or requires visual readiness.'
    if not isinstance(supplied,dict) or slot not in supplied:
        return UNKNOWN, f'Supply equipment.{slot} as an item name, ID or null for an empty slot.'
    item = supplied[slot]
    if item is None:
        if check in ('CheckType.Type','CheckType.Tag','CheckType.Category','CheckType.Evolution','CheckType.Exist'):
            return FALSE, f'{slot} is explicitly empty.'
        return UNKNOWN, 'Empty-slot semantics for this check are unknown.'
    clause, param = _key_clause(item)
    if clause=='name=?':
        raw = param.encode('utf8')
        lookup = (len(raw)<<32) + zlib.crc32(raw)
        row = db.execute('SELECT * FROM item WHERE s=? AND k=? AND name=?',(s,lookup,param)).fetchone()
    else:
        row = db.execute('SELECT * FROM item WHERE s=? AND k=?',(s,param)).fetchone()
    if not row:
        return UNKNOWN, f'Item {item} is absent from this item catalog.'
    props = {v['field']:v for v in json.loads(row['fields'])}
    item_name = row['name'] or str(row['k'])
    node['item'] = dict(id=str(row['k']),name=item_name,slot=slot,fields=list(props.values()))
    if check=='CheckType.Exist':
        return TRUE, f'{slot} contains {item_name}.'
    if check=='CheckType.Tag':
        tag = f.get('itemTag')
        if not tag or tag=='None':
            return UNKNOWN, 'The required tag is unresolved.'
        return _member(f'{slot} item {item_name} tags',_get(props.get('tags'),'value'),[tag])
    match = {'CheckType.Type':('itemType','itemType'), 'CheckType.Category':('itemCategory','itemCategory'),
             'CheckType.Evolution':('weaponEvolution','evolution')}.get(check)
    if not match:
        return UNKNOWN, f'{check or "This check"} requires additional item state.'
    need,actual = fields.get(match[0]),props.get(match[1])
    if not need or not actual or '0' in (need['value'],actual['value']):
        return UNKNOWN, f'The requested or supplied {match[1]} is unresolved.'
    result = _bool(need['value']==actual['value'])
    return result, (f"{slot} item {item_name} has {actual.get('label') or actual['value']}. "
                    f"Required {need.get('label') or need['value']}. Match is {result}.")


def _leaf(db,s,scenario,fields,f,node):
    mode = node['mode']
    if mode=='always':
        return TRUE, 'The stored handler is AlwaysTruePrereq.'
    if mode=='equipment':
        return _slot(db,s,scenario,fields,f,node)
    if mode=='fact':
        fact = f.get('fact')
        if not fact or fact=='None':
            return UNKNOWN, 'Quest fact name is unresolved.'
        return _compare('facts.'+fact,_get(scenario.get('facts'),fact),f.get('comparisonType'),f.get('value'))
    if mode=='stat':
        target = f.get('objectToCheck')
        stat = f.get('statType')
        if not target or not stat or 'None' in (target,stat) or f.get('statModifiers'):
            return UNKNOWN, 'Missing stat context or unresolved threshold modifiers.'
        key = target+'.'+stat
        return _compare('stats.'+key,_get(scenario.get('stats'),key),f.get('comparisonType'),f.get('valueToCheck'))
    if mode=='difficulty':
        return _compare('difficulty',scenario.get('difficulty'),f.get('comparisonType'),f.get('comparedDifficulty'))
    if mode=='time':
        if f.get('delayFromStat','0')!='0' or f.get('repeated') or not f.get('delay'):
            return UNKNOWN, 'This timer depends on a stat, repeating event or unspecified delay.'
        return _compare('time in elapsed seconds',scenario.get('time'),'GreaterOrEqual',f['delay'])
    if mode in ('tags','visualTags'):
        return _member(mode,scenario.get(mode),f.get('allowedTags'))
    if mode=='isPlayer':
        value = scenario.get('isPlayer')
        if type(value)!=bool or 'invert' not in f:
            return UNKNOWN, 'Supply isPlayer as a boolean. This check also requires a stored invert flag.'
        return _bool(value), f'isPlayer was supplied as {_bool(value)}.'
    if mode in ('district','npcType'):
        prop = fields.get('district' if mode=='district' else 'allowedTypes',{})
        labels = [prop.get('label')] if mode=='district' else prop.get('labels',[])
        value = scenario.get(mode)
        if not labels or not all(labels) or not isinstance(value,str) or not value:
            return UNKNOWN, f'Supply an exact {mode} record name. The expected IDs must also resolve.'
        return _bool(value in labels), f'{mode} is {value}. Requested {", ".join(labels)}.'
    if mode=='perk':
        perk = f.get('perkType')
        if not perk or perk=='None':
            return UNKNOWN, 'Missing perk type.'
        return _compare('perks.'+perk,_get(scenario.get('perks'),perk),'GreaterOrEqual',f.get('level'))
    if mode=='status':
        target = f.get('objectToCheck')
        if target not in ('None','Player'):
            return UNKNOWN, 'Status effect target is unresolved.'
        name = 'playerStatus' if target=='Player' else 'status'
        check = fields.get('checkType',{}).get('label')
        if check=='CheckType.Tag':
            tag = f.get('tagToCheck')
            return _member(name+'Tags',scenario.get(name+'Tags'),[tag] if tag and tag!='None' else [])
        if check=='CheckType.Record' or f.get('checkType')=='0':
            label = fields.get('statusEffect',{}).get('label')
            return _member(name+'Effects',scenario.get(name+'Effects'),[label] if label else [])
        return UNKNOWN, 'Status check requires effect type or an unresolved target.'
    return UNKNOWN, f"{node['handler']} has no offline rule. Inspect its stored fields and related checks."


def _visit(db,s,key,scenario,stack,budget,spatial=False,decisions=False,predicates=False,repairs=False,closure=False):
    clause, param = _key_clause(key)
    table = 'node INDEXED BY byname' if clause=='name=?' else 'node'
    row = db.execute('SELECT * FROM '+table+' WHERE s=? AND '+clause,(s,param)).fetchone()
    if not row:
        if not stack:
            raise ValueError('No indexed condition for this ID or exact name')
        return dict(id=str(key),name=None,kind=None,handler=None,mode='boundary',fields=[],children=[],
                    result=UNKNOWN,reason='Referenced condition is absent from this scope.')
    k = row['k']
    node = dict(id=str(k),name=row['name'],kind=row['kind'],handler=row['handler'],mode=row['mode'],
                at=row['at'],fields=[],children=[])
    if k in stack or len(stack)>=40 or budget[0]<=0:
        node.update(result=UNKNOWN,reason='Cycle or explanation size limit reached.',limited=True)
        return node
    budget[0]-=1
    node['fields'] = json.loads(row['fields'])
    fields = {v['field']:v for v in node['fields']}
    f = {k:v['value'] for k,v in fields.items()}
    mode = node['mode']
    extra = db.execute('SELECT newMode,reason FROM spatial.mapping WHERE s=? AND k=?',(s,k)).fetchone() if spatial and mode=='boundary' else None
    if extra and extra['newMode']:
        from .p4_conditions_spatial import apply_spatial
        node['mode'] = extra['newMode']
        result,reason = apply_spatial(db,s,scenario,node)
    elif mode in ('AND','OR','forward'):
        if node['kind']=='MultiPrereq':
            op = 'nestedPrereqs'
        elif node['kind']=='HitPrereqCondition':
            op = 'conditions'
        else:
            op = 'condition' if mode=='forward' else mode
        ids = f.get(op,[])
        entries = enumerate(ids) if isinstance(ids,list) else [(None,ids)]
        for index,child in entries:
            if child=='0':
                detail = dict(id='0',name=None,kind=None,handler=None,mode='boundary',fields=[],children=[],
                              result=UNKNOWN,reason='Operand is an empty record reference.')
            else:
                detail = _visit(db,s,child,scenario,stack+(k,),budget,spatial,decisions,predicates,repairs,closure)
            detail.update(via=op,index=index)
            node['children'].append(detail)
        result, reason = _combine(mode,node['children'])
    else:
        if mode in ('boundary','hitEvent'):
            for field,ix,dst in db.execute('SELECT field,idx,dst FROM link WHERE s=? AND src=? AND isCondition=1 ORDER BY at,idx',(s,k)):
                child = _visit(db,s,dst,scenario,stack+(k,),budget,spatial,decisions,predicates,repairs,closure)
                child.update(via=field,index=ix)
                node['children'].append(child)
        if closure and extra:
            from .p4_conditions_close import route_close
            result,reason = route_close(db,s,scenario,node,stack+(k,),budget)
        elif repairs and extra:
            from .p4_conditions_repair import route_repair
            result,reason = route_repair(db,s,scenario,node,stack+(k,),budget)
        elif predicates and extra:
            from .p4_conditions_predicates import route
            result,reason = route(db,s,scenario,node,stack+(k,),budget)
        elif decisions and extra:
            from .p4_conditions_decisions import apply_decision
            result,reason = apply_decision(db,s,scenario,node)
        elif mode in ('boundary','always','equipment','fact','stat','difficulty','time','tags','visualTags','isPlayer',
                    'district','npcType','perk','status'):
            result, reason = _leaf(db,s,scenario,fields,f,node)
        else:
            from .p4_conditions_extra import apply_rule
            result, reason = apply_rule(db,s,scenario,fields,f,node)
    if (f.get('invert') is True or f.get('inverted') is True) and not node.get('skipInvert'):
        result = {TRUE:FALSE,FALSE:TRUE,UNKNOWN:UNKNOWN}[result]
        reason += f' Stored inversion leaves {result}.'
    node.update(result=result,reason=reason)
    return node


def evaluate(cat, edition, key, scenario=None, *, closure=True):
    """Evaluate one condition on explicit observations. No save, clock or live state."""
    if scenario is None:
        scenario = {}
    if not isinstance(scenario,dict) or len(json.dumps(scenario,allow_nan=False))>32768:
        raise ValueError('Supply a scenario object up to 32768 characters')
    with closing(open_readonly(DB)) as db:
        s,src = _source(db,cat,edition)
        from .p4_conditions_spatial import attach
        from .p4_conditions_decisions import attach_decisions
        spatial = attach(db,s,src)
        from .p4_conditions_predicates import attach_predicates
        decisions=spatial and attach_decisions(db,s,src)
        from .p4_conditions_repair import attach_repair
        predicates=decisions and attach_predicates(db,s,src)
        from .p4_conditions_close import attach_close
        repairs=predicates and attach_repair(db,s,src)
        result = _visit(db,s,key,scenario,(),[512],spatial,decisions,predicates,repairs,closure and repairs and attach_close(db,s,src))
        result.update(source=src,scenario=scenario)
        return result
