import json
import unittest
from edgedb.p4_conditions import evaluate,search
from edgedb.p4_conditions_close import CLOSE,activity,effector_gate,observe,search_close,script_duration
from tools.close_conditions import REPORT,GUARD,timer_input


class Pure(unittest.TestCase):
    def test_invalid_query(self):
        for arg in (dict(q=1),dict(q='\0'),dict(kind='pretend'),dict(offset=True),dict(limit=-1)):
            with self.assertRaises(ValueError):search_close('stock251','ep1',**arg)

    def test_query_identity_and_float(self):
        q=dict(method='VehicleObject.HasNavPathToTarget',receiver='12',arguments=dict(targetID='3',duration=2.8,invert=True),result=False)
        def observed(*events):
            return observe({},dict(nativeCalls=list(events)),q['method'],'12',dict(targetID='3',duration=2.799999952316284,invert=True))
        self.assertIs(observed(q),False)
        self.assertIsNone(observed(q,dict(q,result=True)))
        self.assertIsNone(observed(dict(q,receiver='11')))
        self.assertIsNone(observed(dict(q,arguments=dict(q['arguments'],invert=1))))
        self.assertIsNone(observed(dict(q,result='false')))

    def test_timer_uses_returned_id(self):
        event=timer_input('Reload',True)
        self.assertEqual(activity(event,'Reload')['result'],'true')
        self.assertEqual(activity(event,'GuardBreak')['result'],'unknown')
        event['cooldownSystem']['byName']['Reload']=50
        self.assertEqual(activity(event,'Reload')['result'],'unknown')
        event['cooldownSystem']['exists']['50']=False
        self.assertEqual(activity(event,'Reload')['result'],'false')
        event['cooldownSystem']['owner']='0'
        self.assertEqual(activity(event,'Reload')['result'],'unknown')

    def test_callback_does_not_imply_invocation(self):
        sc=dict(triggered=False,randomUnit=1,canPayCost=True)
        self.assertEqual(effector_gate(sc,1),'unknown')
        sc['called']=True
        self.assertEqual(effector_gate(sc,1),'true')
        self.assertEqual(effector_gate(sc,.9),'false')
        self.assertEqual(effector_gate(dict(sc,triggered=True),1),'false')


@unittest.skipUnless(CLOSE.exists() and REPORT.exists(),'Requires condition closure evidence')
class Stock(unittest.TestCase):
    def test_partition(self):
        for cat,v in json.loads(REPORT.read_bytes())['catalogs'].items():
            for ed,edition in v['editions'].items():
                c=edition['counts']
                self.assertEqual(c['previousBoundary'],search(cat,ed,'boundary',closure=False)['total'])
                self.assertEqual(c['remainingBoundary'],search(cat,ed,'boundary')['total'])
                for scope,field in [('linked','linkedResidual'),('open','remainingBoundary'),('timer','timer'),('native','native'),
                                    ('observed','observed'),('modelled','newlyModelled'),('all','emptyChecks')]:
                    self.assertEqual(search_close(cat,ed,kind=scope)['total'],c[field])
                self.assertEqual(c['timerControls'],6*c['timer'])
                for case in edition['examples']:
                    node=evaluate(cat,ed,case['id'],case['scenario'])
                    self.assertEqual(node['result'],case['result'])
                    self.assertEqual(node['source']['sha'],edition['sha'])

    def test_guard_break_priority_and_cap(self):
        source=search_close('stock251','ep1','Condition.GuardBreakCooldown','timer')['rows'][0]['inspection']['scriptRegistration']
        self.assertEqual(source['method'],GUARD)
        flags=dict(tier1=False,tier2=False,tier3=True,boss=True,maxTac=True)
        self.assertEqual(script_duration(source,flags),3)
        self.assertEqual(script_duration(source,dict(flags,tier1=True)),4)
        self.assertIsNone(script_duration(source,{}))

    def test_timer_activity_is_not_selector(self):
        sc=timer_input('ShootingSpotSelection',True)
        for delta,result in ((1.49,'false'),(1.5,'true'),(-3,'false')):
            sc['shootingSpot']=dict(coverZ=delta,targetZ=0)
            out=evaluate('stock251','ep1','Condition.NotShootingSpotSelectionCooldown',sc)
            self.assertEqual(out['result'],'unknown')
            self.assertEqual(out['shootingSpot']['result'],result)
        sc['cooldowns']={'ShootingSpotSelection':dict(policy='active')}
        self.assertEqual(evaluate('stock251','ep1','Condition.NotShootingSpotSelectionCooldown',sc)['result'],'false')
        sc['cooldowns']['ShootingSpotSelection'].update(now=2,expires=1)
        self.assertEqual(evaluate('stock251','ep1','Condition.NotShootingSpotSelectionCooldown',sc)['result'],'unknown')

    def test_no_automatic_substitution(self):
        def apply(name,**sc):return evaluate('stock251','ep1',name,sc)['result']
        self.assertEqual(apply('Prereqs.TriggerModeHitPrereqCondition',hit={'triggerMode':'Burst'}),'unknown')
        self.assertEqual(apply('Takedown.IsTargetAggressive',actor={'puppet':True,'statusEffects':['GameplayRestriction.FistFight']}),'unknown')
        self.assertEqual(apply('UIElements.Visible',ui={'controller':'WardrobeUIGameController'}),'unknown')
        self.assertEqual(apply('Prereqs.AIActionTargetPrereq',binding={'AIActionTargetPrereq':'ActionTargetPrereq'}),'unknown')
