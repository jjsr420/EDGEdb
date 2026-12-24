"""Regression checks for the second pass, including every classified direct predicate."""
from contextlib import closing
import json
import unittest
from edgedb.p4_conditions import DB, evaluate, _visit, TRUE, FALSE, UNKNOWN
from edgedb.p4_conditions_extra import decide, _inspect, QUALITY
from edgedb.storage import open_readonly
from tools.p4_rules import controls


def _input(rule, value, k):
    result = value
    for part in reversed(rule['path']):
        result = {part:result}
    if rule.get('once'):
        result['hit']['firstEligible']={str(k):True}
    return result


def _variants(rule):
    op,y = rule['op'],rule['expected']
    if op=='is':
        return y,(not y) if type(y)==bool else 'different'
    if op=='oneOf':
        return y[0],'different'
    if op=='qualityLess':
        return QUALITY[0],y
    if op=='contains':
        return [y],[]
    if op in ('all','any'):
        return y,[]
    if op in ('Greater','NotEqual'):
        return y+1,y
    if op=='Less':
        return y-1,y
    if op in ('GreaterOrEqual','MoreOrEqual'):
        return y,y-1
    if op in ('LessOrEqual','Equal'):
        return y,y+1
    raise AssertionError(op)


class CriterionTests(unittest.TestCase):
    def test_malformed_collections_are_unknown(self):
        for op in ('all','any'):
            rule=dict(path=['tags'],op=op,expected=['Smoke'])
            self.assertEqual(_inspect({'tags':True},rule)[0],UNKNOWN)
            self.assertEqual(_inspect({'tags':['Smoke']},rule)[0],TRUE)
            self.assertEqual(_inspect({'tags':[]},rule)[0],FALSE)

    def test_state_transition_not_inferred(self):
        fields={n:{'value':v} for n,v in dict(stateName='Jump',isInState=True,previousState=True).items()}
        self.assertIsNone(decide('DetailedLocomotionPSMPrereq',fields)[0])

    def test_cyberdeck_is_equality(self):
        rule,_=decide('RarityOfEquippedCyberdeckPrereq',{'minimumQuality':{'value':6}})
        self.assertEqual(rule['op'],'Equal')
        self.assertEqual(_inspect({'equippedCyberdeckQuality':6},rule)[0],TRUE)
        self.assertEqual(_inspect({'equippedCyberdeckQuality':8},rule)[0],FALSE)


@unittest.skipUnless(DB.exists(),'Requires the local four-cache indexes')
class RuleEditionTests(unittest.TestCase):
    def test_real_examples_and_record_audit(self):
        with closing(open_readonly(DB)) as db:
            for s,edition,raw in db.execute('SELECT s,edition,counts FROM source'):
                self.assertEqual(len(list(controls(db,s,edition))),14)
                c=json.loads(raw)['counts']
                self.assertEqual(c['scriptCandidates']-c['rejectedSuffixes'],c['scriptFields'])
                self.assertEqual(c['previousBoundary'],c['newlyModelled']+c['boundary'])
                self.assertEqual(db.execute('SELECT count(*) FROM rule WHERE s=?',(s,)).fetchone()[0],c['previousBoundary'])
                self.assertEqual(db.execute('SELECT count(*) FROM rejected WHERE s=?',(s,)).fetchone()[0],9)

    def test_actor_isolation_and_incomplete_event(self):
        wrong={'actors':{'CombatTarget':{'statusEffects':['BaseStatusEffect.Cloaked']}}}
        self.assertEqual(evaluate('stock251','ep1','Condition.Cloaked',wrong)['result'],UNKNOWN)
        hit={'hit':{'weaponTypes':['Melee']}}
        self.assertEqual(evaluate('stock251','ep1','Perks.IsWeaponMelee',hit)['result'],UNKNOWN)
        hit['hit']['weaponTypes']=['Ranged']
        self.assertEqual(evaluate('stock251','ep1','Perks.IsWeaponMelee',hit)['result'],FALSE)

    def test_all_extended_predicates(self):
        with closing(open_readonly(DB)) as db:
            for s,raw in db.execute('SELECT s,counts FROM source'):
                assessed=0
                for k,criterion in db.execute('SELECT k,criterion FROM rule WHERE s=? AND criterion IS NOT NULL',(s,)):
                    rule=json.loads(criterion)
                    assessed+=1
                    def run(sc, k=k, s=s):
                        return _visit(db,s,k,sc,(),[512])
                    if rule['mode']=='hitEvent':
                        r=run({'hit':{'callbackType':'different'}})
                        self.assertEqual(r['result'],FALSE,(s,k))
                        ids=next(f['value'] for f in r['fields'] if f['field']=='conditions')
                        self.assertEqual([c['id'] for c in r['children']],ids)
                    elif rule['mode']=='actorSlot':
                        self.assertNotEqual(run(_input(rule,None,k))['result'],UNKNOWN,(s,k))
                        self.assertEqual(run(_input(rule,'Unknown.Item',k))['result'],UNKNOWN)
                    else:
                        good,bad=_variants(rule)
                        result={run(_input(rule,val,k))['result'] for val in (good,bad)}
                        self.assertEqual(result,{TRUE,FALSE},(s,k,rule))
                self.assertEqual(assessed,json.loads(raw)['counts']['newlyModelled'])
