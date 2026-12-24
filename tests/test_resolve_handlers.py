import json
import unittest
from tools.resolve_handlers import BUFF,REPORT,callback,f32,payment


class HandlerProofs(unittest.TestCase):
    def test_negative_delays_run_at_deactivation(self):
        self.assertFalse(callback(-1,-1,'Activate'))
        self.assertFalse(callback(-1,-1,'Update',20))
        self.assertTrue(callback(-1,-1,'Deactivate'))
        self.assertIsNone(callback(-1,2,'Deactivate'))
        self.assertFalse(callback(-1,2,'Deactivate',1.99))
        self.assertTrue(callback(-1,2,'Deactivate',2))

    def test_zero_and_positive_delays(self):
        self.assertTrue(callback(0,1,'Activate'))
        self.assertFalse(callback(0,1,'Update',2))
        self.assertFalse(callback(0,1,'Deactivate',2))
        self.assertFalse(callback(.1,-1,'Activate'))
        self.assertIsNone(callback(.1,-1,'Update'))
        self.assertFalse(callback(.1,.7,'Update',.69))
        self.assertTrue(callback(.1,.7,'Update',.7))
        self.assertFalse(callback(.1,-1,'Deactivate',10))
        with self.assertRaises(ValueError):callback(.1,-1,'StartCooldowns')
        with self.assertRaises(ValueError):callback(.1,-1,'Update',-.1)

    def test_payment_is_one_memory_component(self):
        self.assertEqual(payment(4,memory=4.01)['result'],'true')
        self.assertEqual(payment(4,memory=3.99,statuses=[])['result'],'false')
        self.assertEqual(payment(4,memory=3.99)['result'],'unknown')
        self.assertEqual(payment(4,memory=3.99,statuses=[BUFF])['result'],'unknown')
        self.assertEqual(payment(True,memory=100)['result'],'unknown')
        self.assertEqual(payment(4.0,memory=100)['result'],'unknown')

    def test_overclock_uses_raw_shortage_and_positive_remaining_health(self):
        facts=dict(memory=3.5,statuses=[BUFF],healthCost=10)
        self.assertEqual(payment(4,health=5,**facts)['result'],'false')
        self.assertEqual(payment(4,health=5.25,**facts)['result'],'true')
        self.assertEqual(payment(4,health=5.25,**facts)['remainder'],.25)
        self.assertEqual(payment(4,health=5+1e-8,**facts)['result'],'false')
        self.assertEqual(payment(4,health=10,**dict(facts,statuses=['Overclock']))['result'],'false')

    def test_strict_inputs(self):
        for x in (None,True,'3',float('inf'),float('nan'),10**420):
            with self.assertRaises(ValueError):f32(x)
        with self.assertRaises(ValueError):payment(4,memory=-.1)
        with self.assertRaises(ValueError):payment(4,memory=2**31)

    @unittest.skipUnless(REPORT.exists(),'Requires saved offline evidence')
    def test_stock_intersections(self):
        data=json.loads(REPORT.read_bytes())
        for cat,block in data['catalogs'].items():
            self.assertTrue(all(r['native'] and not r['body'] for r in block['script']['native']))
            for ed,row in block['editions'].items():
                counts=row['counts']
                self.assertEqual(11,len(row['handlers']))
                self.assertEqual(3,sum(bool(r['direct']) for r in row['handlers']))
                self.assertEqual(30,counts['blockedParents'])
                self.assertEqual(counts['characters'],sum(x['count'] for x in row['autoLocomotion']['slots']))
                self.assertEqual(6,len({v['depot'] for v in row['weapon']['archiveClients']}))
                paths=row['registrations']
                self.assertEqual(87,sum(len(t['checks']) for t in paths['timers'].values()))
                self.assertEqual(44,sum(len(g['uses']) for g in paths['gates'].values()))
                self.assertEqual(counts['positiveDefinitions'],counts['startDefinitions']+counts['noStartDefinitions'])
                self.assertIn('DashBackCooldown',paths['withoutStart'])
                self.assertIn('WaitForItemSpawnCooldown',paths['withoutStart'])
                self.assertEqual(ed=='base','CerberusEscapeOpportunityCooldown' in paths['withoutStart'])
                for key in paths['ringNames']:
                    self.assertEqual([1.5],paths['timers'][key]['startDurations'])
                self.assertEqual([12,15],row['hackApplied'][-1]['matrix'][0]['eligibleDurations'])
