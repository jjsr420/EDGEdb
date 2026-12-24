"""Evaluate a stock OnEquip branch with explicit, complete equipment and effect lists."""
from contextlib import closing
import json
from .storage import HOME, current, open_readonly

DB = HOME/'structures/p4-chain.sqlite'
VERSION = 'p4-chain-1'


def membership(scenario, key, wanted, identifier):
    entries = scenario.get(key)
    if entries is None:
        return dict(input=key, wanted=wanted, result='unknown',
                    reason=f'No complete {key} list was supplied.')
    if type(entries) is not list or len(entries) > 10000 or any(
            not isinstance(v, str) or not v or len(v) > 256 for v in entries):
        raise ValueError(f'{key} must be a list of exact record names or decimal ID strings')
    included = wanted in entries or identifier in entries
    return dict(input=key, wanted=wanted, result='true' if included else 'false',
                reason=f'{wanted} is {"present in" if included else "absent from"} the supplied {key} list.')


def evaluate_control(control, scenario):
    if scenario is None:
        scenario = {}
    if type(scenario) is not dict:
        raise ValueError('Expected a scenario object')
    gates = []
    for key in ('equipment', 'statusEffects'):
        evidence = control[key]
        gate = membership(scenario, key, evidence['name'], evidence['id'])
        gate['evidence'] = evidence
        gates.append(gate)
    result = ('false' if any(g['result']=='false' for g in gates) else
              'unknown' if any(g['result']=='unknown' for g in gates) else 'true')
    state = {'true':'candidate', 'false':'excluded', 'unknown':'possible'}[result]
    reason = {'false':'The selected OnEquip branch is excluded.', 'true':'Both supplied conditions match.',
              'unknown':'The supplied conditions leave this branch open.'}[result]
    return dict(scenario=scenario, result=result, state=state, reason=' '.join(
        [reason, *(g['reason'] for g in gates if g['result']==result)]), gates=gates)


def evaluate(cat, edition, scenario=None):
    with closing(open_readonly(DB)) as db:
        pins = dict(db.execute('SELECT * FROM metadata'))
        row = db.execute('SELECT sha,control FROM source WHERE cat=? AND edition=?', (cat,edition)).fetchone()
        if not row:
            raise ValueError('Unknown stock build or edition')
        if pins['version'] != VERSION or current(HOME,cat).stem != cat+'-'+pins[cat]:
            raise ValueError('Stale gameplay example')
        result = evaluate_control(json.loads(row['control']), scenario)
        result['source'] = dict(snapshot=pins[cat],generation=pins['generation'],catalog=cat,
                                edition=edition,sha=row['sha'])
        return result

