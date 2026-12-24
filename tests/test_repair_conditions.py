import json
import unittest

from edgedb.p4_conditions import DB,evaluate,search
from edgedb.p4_conditions_repair import REPAIR,enum_lookup,raw_id,search_repair
from tools.repair_conditions import REPORT


class PureRepair(unittest.TestCase):
    def test_no_implicit_sentinel(self):
        enum={'enum':'example','members':{'Default':0}}
        for value in (None,True,0.0,'0',[],{},2**31,-(2**31)-1):
            self.assertIsNone(enum_lookup({'enumConversions':{'example':{'':value}}},enum))
        self.assertIsNone(enum_lookup({},enum))
        self.assertEqual(enum_lookup({'enumConversions':{'example':{'':0}}},enum),0)
        enum['members']['']=2
        self.assertEqual(enum_lookup({},enum),2)

    def test_ids(self):
        for x in (None,True,0,'','01','-1','0.0',str(1<<40),'０'):
            self.assertFalse(raw_id(x))
        self.assertTrue(raw_id('0'))
        self.assertTrue(raw_id(str((1<<40)-1)))

    def test_invalid_search(self):
        for args in (dict(q=[]),dict(kind='native'),dict(limit=True),dict(limit=101),dict(offset=-1),dict(q='\0')):
            with self.assertRaises(ValueError):
                search_repair('stock251','base',**args)


@unittest.skipUnless(DB.exists() and REPAIR.exists() and REPORT.exists(),'Requires stock condition evidence')
class Repair(unittest.TestCase):
    def run_case(self,name,**sc):
        return evaluate('stock251','ep1',name,sc)

    def test_partition_and_replay(self):
        for cat,block in json.loads(REPORT.read_text('utf8'))['catalogs'].items():
            for ed,row in block['editions'].items():
                counts=row['counts']
                self.assertEqual(counts['previousBoundary'],search(cat,ed,'boundary',repairs=False)['total'])
                self.assertEqual(counts['remainingBoundary'],search(cat,ed,'boundary',closure=False)['total'])
                self.assertEqual(counts['remainingBoundary']+counts['newlyModelled'],counts['previousBoundary'])
                for kind,field in [('linked','linkedResidual'),('open','remainingBoundary'),('timer','timer'),
                                   ('modelled','newlyModelled'),('observed','observed'),('all','emptyChecks')]:
                    self.assertEqual(counts[field],search_repair(cat,ed,kind=kind)['total'])
                for case in row['examples']:
                    for example in (case,case['alternative'],case['absent']):
                        node=evaluate(cat,ed,case['id'],example['scenario'])
                        self.assertEqual(node['result'],example['result'],case['name'])
                        self.assertEqual(node['source']['sha'],row['sha'])
                for example in row['guardExamples']:
                    node=evaluate(cat,ed,example['id'],example['scenario'])
                    self.assertEqual(node['result'],example['result'])

    def test_raw_slot_no_alias(self):
        obs={'playerPresent':True,'vehiclePresent':True,'seat_front_left':{'doorState':'Locked'}}
        name='VehicleActions.IsVehicleDoorLocked'
        self.assertEqual(self.run_case(name,vehicleSlot=obs)['result'],'unknown')
        obs['None']=obs['seat_front_left']
        self.assertEqual(self.run_case(name,vehicleSlot=obs)['result'],'true')
        self.assertEqual(self.run_case('VehicleActions.IsVehicleDoorQuestLocked',vehicleSlot=obs)['result'],'false')

    def test_quantity_constraints(self):
        sc={'enumConversions':{'EComparisonType':{'':0}}}
        def hit(n,c):
            return self.run_case('Prereqs.AmmoStateHitPrereqCondition',hit=dict(remainingAmmo=n,capacity=c),**sc)['result']
        self.assertEqual(hit(1,0),'unknown')
        self.assertEqual(hit(True,1),'unknown')
        self.assertEqual(hit(1,10),'true')
        self.assertEqual(hit(0,10),'false')

    def test_native_boundaries(self):
        name='Condition.AssignedVehicleCanReachTarget'
        event=dict(actors={'CombatTarget':dict(present=True),'AssignedVehicle':dict(present=True,wheeled=True)})
        row=self.run_case(name,**event)
        self.assertEqual(row['result'],'unknown')
        self.assertEqual(row['query']['method'],'HasNavPathToTarget')
        self.assertEqual(self.run_case('Takedown.IsTargetAggressive',actor=dict(aggressive=True))['result'],'unknown')
        for definition in ('ItemHandling.ReloadCooldown','fake'):
            event=dict(Reload=dict(definition=definition,startedAt=2,now=2.25))
            row=self.run_case('Condition.ReloadCooldown',registeredTimers=event)
            self.assertEqual(row['result'],'unknown')
            self.assertIs(row['timerWindow'].get('active'),True if definition!='fake' else None)
