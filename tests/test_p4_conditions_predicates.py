import json
import unittest
from contextlib import closing
from edgedb.p4_conditions import DB,_source,_visit,search,evaluate,TRUE,FALSE,UNKNOWN
from edgedb.p4_conditions_predicates import PREDICATES,attach_predicates,classify,registration
from edgedb.p4_conditions_spatial import attach
from edgedb.p4_conditions_decisions import attach_decisions
from edgedb.storage import open_readonly
from tools.p4_predicates import PRIOR,REPORT


class PureTests(unittest.TestCase):
    def test_no_empty_parameters(self):
        for handler,f in [('ItemSlotsFilledPrereq',dict(equipAreas=[])),('StatPoolPrereq',dict()),
                          ('gameTierPrereq',dict(comparisonType='LESS')),('UICondition',dict(enumName='Visible')),
                          ('gameVisionModePrereq',{}),('HitPrereqCondition',dict(type='Prereqs.HitFlag'))]:
            self.assertIsNone(classify(handler,f,{}))

    def test_registration_is_distinct_from_cooldown_check(self):
        def decision(duration,name='Reload'):
            ref=dict(name=name,duration=duration,activationCondition=[])
            return registration(None,0,{},ref,(),[512])['action']
        self.assertEqual(decision(0),'remove')
        self.assertEqual(decision(-1),'reject')
        self.assertEqual(decision(.5),'request')
        self.assertEqual(decision(1,'None'),'reject')


@unittest.skipUnless(DB.exists() and PREDICATES.exists() and REPORT.exists(),'Requires stock condition evidence')
class StockPredicates(unittest.TestCase):
    def check(self,name,**sc):
        return evaluate('stock251','ep1',name,sc)['result']

    def test_all_new_scenarios(self):
        report=json.loads(REPORT.read_text('utf8'))
        old=json.loads(PRIOR.read_text('utf8'))
        for cat,catdata in report['catalogs'].items():
            self.assertEqual(catdata['nativeCooldown']['compiledCallSites'],0)
            self.assertTrue(catdata['nativeCooldown']['selector']['native'])
            for ed,r in catdata['editions'].items():
                counts=r['counts']
                previous=old['catalogs'][cat]['editions'][ed]
                self.assertEqual(counts['previousBoundary'],previous['counts']['remainingBoundary'])
                self.assertEqual(counts['previousBoundary'],counts['remainingBoundary']+counts['newlyModelled'])
                self.assertEqual(counts['controls'],3*len(r['examples']))
                self.assertEqual(counts['remainingBoundary'],search(cat,ed,'boundary',repairs=False)['total'])
                for ex in r['examples']:
                    for case,want in zip([ex,ex['alternative'],ex['absent']],[TRUE,FALSE,UNKNOWN]):
                        replay=evaluate(cat,ed,ex['id'],case['scenario'])
                        self.assertEqual(replay['source']['sha'],r['sha'])
                        self.assertEqual((replay['result'],replay['reason']),(want,case['reason']))

    def test_complete_residual_ledger(self):
        for cat,catdata in json.loads(REPORT.read_text('utf8'))['catalogs'].items():
            for ed,r in catdata['editions'].items():
                ledger=r['residualLedger']
                self.assertEqual(len(ledger),r['counts']['remainingBoundary'])
                self.assertEqual(sum(bool(x['callers']) for x in ledger),r['counts']['linkedResidual'])
                self.assertEqual({x['id'] for x in ledger},{i for ids in r['remainingIds'].values() for i in ids})
                with closing(open_readonly(DB)) as db:
                    s,pins=_source(db,cat,ed)
                    self.assertTrue(attach(db,s,pins) and attach_decisions(db,s,pins) and attach_predicates(db,s,pins))
                    for x in ledger:
                        self.assertTrue(x['required'] and x['reason'])
                        self.assertEqual(x['inbound'],len(x['callers']))
                        out=_visit(db,s,x['id'],{},(),[512],True,True,True)
                        self.assertEqual((out['mode'],out['result'],out['fields']),('boundary',UNKNOWN,x['fields']))
                        self.assertIn(x['required'],out['reason'])
                    timers=r['timerEvidence']
                    self.assertEqual(len(timers['checks']),87)
                    self.assertEqual(sum(timers['actions'].values()),timers['definitions'])
                    for x in timers['checks']:
                        self.assertIn(x['definition'],{i['id'] for i in timers['byName'][x['timer']]})
                        out=_visit(db,s,x['id'],{},(),[512],True,True,True)
                        self.assertEqual(out['result'],UNKNOWN)
                        self.assertEqual(out['registration']['action'],x['registration'])

    def test_timer_cannot_infer_policy(self):
        name='Condition.ReloadCooldown'
        r=evaluate('stock251','ep1',name,dict(cooldowns=dict(Reload=dict(now=2,expires=3))))
        self.assertEqual(r['registration']['action'],'request')
        self.assertEqual(r['result'],UNKNOWN)
        r=evaluate('stock251','ep1','Condition.SyncCooldown')
        self.assertEqual(r['registration']['action'],'reject')
        self.assertEqual(r['result'],UNKNOWN)
        r=evaluate('stock251','ep1','Condition.HitMovePolicyCooldown')
        self.assertTrue(r['registration']['activation'])
        self.assertEqual(r['registration']['action'],'unknown')

    def test_streak_misses_and_multiples(self):
        def event(t,target='A'):
            return dict(attackTime=t,targetId=target)
        def run(*events):
            return self.check('Items.RookWeaponModAbility_inline3',hit=dict(history=list(events)))
        self.assertEqual(run(event(1),event(1.5)),TRUE)
        self.assertEqual(run(event(1),event(1.5001)),FALSE)
        self.assertEqual(run(event(1),event(1.1,'B')),FALSE)
        self.assertEqual(run(event(1),dict(attackTime=1.1,miss=True),event(1.2)),FALSE)
        self.assertEqual(run(event(1),event(1.1),event(1.2),event(1.3)),TRUE)
        self.assertEqual(run(event(1),event(0)),UNKNOWN)
        self.assertEqual(run(event(1),dict(attackTime=1.1,miss=True)),UNKNOWN)

    def test_inverted_quickhack_rejects_inactive(self):
        name='Items.CombatQuickhackExtraDamageInQueueBeforeDifferentTypeAbility_inline5'
        self.assertEqual(self.check(name,hit=dict(activeUpload=False)),FALSE)
        self.assertEqual(self.check(name,hit=dict(activeUpload=True,queueCategories=[])),UNKNOWN)

    def test_movement_history_and_chase(self):
        def history(d):
            return self.check('Condition.TargetMovingInCircles',actors=dict(CombatTarget=dict(
                positionHistory=[[0,0,0]]*15+[[d,0,0]],leaveVehicleDelay=0)))
        self.assertEqual(history(10),TRUE)
        self.assertEqual(history(10.01),FALSE)
        name='Condition.CanShootInCarChase'
        self.assertEqual(self.check(name,chase=dict(mounted=False)),FALSE)
        self.assertEqual(self.check(name,chase=dict(mounted=True,chasingTarget=False)),TRUE)
        self.assertEqual(self.check(name,chase=dict(mounted=True,chasingTarget=True)),UNKNOWN)

    def test_squad_order_and_ties(self):
        a,b=[dict(id=i,position=[0,0,0],targetPosition=[3,0,0]) for i in ('A','B')]
        squad=dict(selfId='A',orderedCandidates=[a,b])
        self.assertEqual(self.check('Condition.SquadClosestToCombatTarget',squad=squad),TRUE)
        self.assertEqual(self.check('Condition.SquadFurthestToCombatTarget',squad=squad),FALSE)
        self.assertEqual(self.check('Condition.SquadClosestToCombatTarget',squad=dict(selfId='A',orderedCandidates=[{}])),UNKNOWN)

    def test_recovered_values_and_numeric_validation(self):
        name='Interactions.LootVisualizerFamilyPrereq_inline2'
        result=evaluate('stock251','ep1',name,dict(gameTier=2))
        field=next(f for f in result['fields'] if f['field']=='tier')
        self.assertEqual(field['value'],3)
        self.assertTrue(field['dictionaryAt'] and field['valueAt'])
        self.assertEqual(self.check(name,gameTier=True),UNKNOWN)
        self.assertEqual(self.check('Perks.PerfectChargeOvercharged',poolPercent=dict(Weapon=dict(WeaponCharge=100))),UNKNOWN)
        self.assertEqual(self.check('UIElements.IsIntroFinished',ui=dict(controller='Other',introFinished=True)),UNKNOWN)


if __name__=='__main__':
    unittest.main()
