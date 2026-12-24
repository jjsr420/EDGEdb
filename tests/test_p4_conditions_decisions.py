import json
import unittest
from contextlib import closing

from edgedb.p4_conditions import DB,TRUE,FALSE,UNKNOWN,_source,_visit,evaluate,search
from edgedb.p4_conditions_spatial import attach,values
from edgedb.p4_conditions_decisions import DECISIONS,attach_decisions,classify
from edgedb.storage import open_readonly
from tools.p4_decisions import REPORT,PRIOR


class DecisionRules(unittest.TestCase):
    def test_no_empty_operands(self):
        self.assertIsNone(classify('ObjectActionPrereq',{'failureConditionPrereq':[]},{}))
        self.assertIsNone(classify('IsVehicleDoorLocked',{'slotname':'None'},{}))
        self.assertIsNone(classify('HitPrereqCondition',{'type':'Prereqs.Stat','statToCompare':''},{}))
        self.assertIsNone(classify('DetailedLocomotionPSMPrereq',{'stateName':''},{}))
        self.assertIsNone(classify('AICooldownCond',{'cooldowns':['Example.Timer']},{}))


@unittest.skipUnless(DB.exists() and DECISIONS.exists() and REPORT.exists(),'Local decision data required')
class StockDecisions(unittest.TestCase):
    def check(self,name,**scenario):
        return evaluate('stock251','ep1',name,scenario)['result']

    def test_previous_and_current_boundaries(self):
        previous=json.loads(PRIOR.read_text('utf8'))
        current=json.loads(REPORT.read_text('utf8'))
        for cat,info in current['catalogs'].items():
            self.assertTrue(any(sym['native'] and sym['name'].startswith('CheckCooldownConditions') for sym in info['symbols']))
            for edition,r in info['editions'].items():
                c=r['counts']
                old=previous['catalogs'][cat]['editions'][edition]
                self.assertEqual(old['counts']['remainingBoundary'],c['previousBoundary'])
                self.assertEqual(c['previousBoundary'],c['missingInputReplays'])
                self.assertEqual(c['previousBoundary'],c['remainingBoundary']+c['newlyModelled'])
                self.assertEqual(c['newlyModelled'],sum(c[k] for k in ('hit','selection','history','action','other')))
                self.assertEqual(c['remainingBoundary'],search(cat,edition,'boundary',predicates=False)['total'])
                self.assertEqual(r['remainingReasons'],{key:len(ids) for key,ids in r['remainingIds'].items()})
                self.assertEqual(c['controls'],len(r['examples'])*3)
                for ex in r['examples']:
                    for case,expected in zip((ex,ex['alternative'],ex['absent']),(TRUE,FALSE,UNKNOWN)):
                        got=evaluate(cat,edition,ex['id'],case['scenario'])
                        self.assertEqual((got['source']['sha'],got['result'],got['reason']),(r['sha'],expected,case['reason']))

    def test_every_timer_has_observation_controls(self):
        for cat in ('stock25','stock251'):
            for ed in ('base','ep1'):
                with closing(open_readonly(DB)) as db:
                    s,src=_source(db,cat,ed)
                    self.assertTrue(attach(db,s,src) and attach_decisions(db,s,src))
                    seen=0
                    for k,ctx in db.execute("SELECT k,context FROM decisions.review WHERE s=? AND decisionMode='AICooldownCond'",(s,)):
                        key=json.loads(ctx)['name']
                        def timer(k=k, key=key, s=s, **kwargs):
                            return _visit(db,s,k,dict(cooldowns={key:kwargs}),(),[512],True,True)
                        first=timer(policy='active',now=9,expires=10)
                        yes=FALSE if values(first['fields'])['invert'] else TRUE
                        self.assertEqual(first['result'],yes)
                        self.assertEqual(timer(policy='ready',now=10,expires=10)['result'],yes)
                        self.assertNotEqual(timer(policy='active',now=10,expires=10)['result'],yes)
                        self.assertEqual(timer(now=9,expires=10)['result'],UNKNOWN)
                        self.assertEqual(timer(policy='ready',now=False,expires=10)['result'],UNKNOWN)
                        seen+=1
                    self.assertEqual(seen,87)

    def test_first_item_and_inventory(self):
        gun,knife='Items.Preset_Nue_Default','Items.Preset_Knife_Default'
        def group(items):
            return self.check('Condition.HasPrimaryEquipmentRangedInInventory',actors=dict(Owner=dict(equipmentGroups=dict(PrimaryEquipment=items))))
        self.assertEqual(group([gun,knife]),TRUE)
        self.assertEqual(group([knife,gun]),FALSE)
        self.assertEqual(group(['Items.Missing',gun]),UNKNOWN)
        self.assertEqual(group([]),FALSE)
        self.assertEqual(self.check('Condition.HasKnifeInInventory',actors=dict(Owner=dict(inventory=['Items.Missing',knife]))),TRUE)

    def test_network_gate_and_explanation(self):
        name='Prereqs.HasNetworkActive'
        self.assertEqual(self.check(name,connectedToBackdoor=False),UNKNOWN)
        self.assertEqual(self.check(name,connectedToBackdoor=True),TRUE)
        out=evaluate('stock251','ep1',name,dict(connectedToBackdoor=False,isBackdoor=False))
        self.assertEqual(out['result'],FALSE)
        self.assertEqual(out['children'][0]['via'],'failureConditionPrereq')
        self.assertIn('LocKey',out['reason'])

    def test_timers_and_transitions(self):
        name='BaseStatusEffect.SetFriendly_inline7'
        self.assertEqual(self.check(name,timer=dict(sampledDuration=3,lapsedTime=3)),TRUE)
        self.assertEqual(self.check(name,timer=dict(sampledDuration=3.5,lapsedTime=3)),FALSE)
        self.assertEqual(self.check(name,timer=dict(sampledDuration=8,lapsedTime=9)),UNKNOWN)
        name='NewPerks.PlayerStaticNotCrouchSprintingPrereq_inline4'
        prev=dict(DetailedLocomotionPSM='CrouchSprint')
        self.assertEqual(self.check(name,previousStates=prev,states=prev),FALSE)
        self.assertEqual(self.check(name,previousStates=prev,states=dict(DetailedLocomotionPSM='Walk')),TRUE)
        self.assertEqual(self.check(name,states=dict(DetailedLocomotionPSM='Walk')),UNKNOWN)

    def test_health_history_and_reset(self):
        name='Items.AdvancedSuddenAidRare_inline4'
        def case(events):
            return self.check(name,poolEventsSinceReset=dict(Health=events))
        self.assertEqual(case([[1,90,65],[2,65,100],[3,100,90]]),TRUE)
        self.assertEqual(case([[1,90,65],[3,65,100]]),UNKNOWN)
        self.assertEqual(case([[3,90,65],[2,65,50]]),UNKNOWN)
        self.assertEqual(case([[1,90,65],[4,65,50]]),FALSE)
        self.assertEqual(case([[1,100,60],[2,60,50]]),UNKNOWN)

    def test_single_shot_and_duplicate(self):
        name='Prereqs.AnyTakedownOrKill_inline1'
        key=evaluate('stock251','ep1',name)['id']
        data=dict(sameAsLastTarget=False,killedOrDefeated=True)
        self.assertEqual(self.check(name,hit=data),UNKNOWN)
        self.assertEqual(self.check(name,hit=dict(data,firstEligible={key:True})),TRUE)
        self.assertEqual(self.check(name,hit=dict(data,firstEligible={key:False})),FALSE)
        self.assertEqual(self.check('Prereqs.KurtKnifeThrowPrereq_inline1',hit=dict(sameAsLastTarget=True)),FALSE)

    def test_velocity_and_limits(self):
        name='Condition.TargetHeadingToOwnerDotProduct'
        def heading(v):
            return self.check(name,positions=dict(Owner=[0,0,0],CombatTarget=[2,0,0]),velocities=dict(CombatTarget=v))
        self.assertEqual(heading([-1,0,0]),TRUE)
        self.assertEqual(heading([0,1,0]),FALSE)
        self.assertEqual(heading([0,0,1]),UNKNOWN)
        for invalid in (True,'1',-1,100):
            self.assertEqual(self.check('Condition.Succeed75PercentOfTimes',roll=invalid),UNKNOWN)


if __name__=='__main__':
    unittest.main()
