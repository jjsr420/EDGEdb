import json
import unittest

from tools.repair_animation import REPORT,item_indices,ranking,reload_gate


class AnimationRules(unittest.TestCase):
    def test_strict_requires_every_occurrence(self):
        rows=[[0,'A',100,None],[1,'B',90,None]]
        self.assertEqual(ranking(rows),('strict','A'))
        self.assertEqual(ranking(rows[::-1]),('strict','A'))
        self.assertEqual(ranking(rows+[[2,'A',80,None]]),('overlap',None))
        self.assertEqual(ranking(rows+[[2,'B',100,None]]),('tiedPeak',None))
        self.assertEqual(ranking(rows+[[2,'A',None,None]]),('omitted',None))
        self.assertEqual(ranking(rows+[[2,'B',80,[]]]),('differentVariables',None))
        self.assertEqual(ranking([[0,'A',1,['a','b']],[1,'B',2,['b','a']]]),('differentVariables',None))

    def test_wrapper_indices(self):
        self.assertEqual(item_indices([],2)['itemRequests'],[])
        self.assertIsNone(item_indices(['A'],1)['firstMissing'])
        two=item_indices(['A'],2)
        self.assertEqual(two['firstMissing'],dict(outer=0,item=1,wrapper=1))
        self.assertEqual(len(two['itemRequests']),1)
        repeated=item_indices(['A','B'],1)
        self.assertEqual(repeated['owner'],['A','B'])
        self.assertEqual([r['wrapper'] for r in repeated['itemRequests']],['A','A'])

    def test_reload_guard_order(self):
        initial=dict(weaponPresent=True,inventoryAmmo=True,full=False,shootState=0,sprint=False,vault=False,slide=False,
                     quickMelee=False,rangedAttack=False,sniper=False,aiming=False,time=.31)
        def case(**overrides):
            return reload_gate(dict(initial,**overrides),.3)['result']
        self.assertEqual(case(),'true')
        self.assertEqual(case(time=.3),'false')
        self.assertEqual(case(quickMelee=True,rangedAttack=True),'false')
        self.assertEqual(case(slide=True),'unknown')
        self.assertEqual(case(slide=True,canReloadDuringSlide=False),'false')
        self.assertEqual(case(slide=True,canReloadDuringSlide=True),'true')
        self.assertEqual(case(sniper=True,aiming=True),'false')
        self.assertEqual(case(sniper=True,aiming=True,rangedAttack=True),'true')
        self.assertEqual(case(shootState=4,rangedAttack=True),'false')
        self.assertEqual(case(weaponPresent=1),'unknown')


@unittest.skipUnless(REPORT.exists(),'Requires generated animation report')
class AnimationStock(unittest.TestCase):
    def test_all_scopes(self):
        data=json.loads(REPORT.read_bytes())
        self.assertEqual(set(data['catalogs']),{'stock25','stock251'})
        for cat,block in data['catalogs'].items():
            self.assertEqual(set(block['editions']),{'base','ep1'})
            priority=block['priority']
            n=priority['counts']
            self.assertEqual(n['groups'],n['sameRigGroups']+n['extraSameTreeGroups']+n['withoutComparableList'])
            self.assertEqual(n['strictAcrossAllExactLists'],len(priority['strictGroups']))
            self.assertTrue(all(v['rivals']==v['compared'] and v['allTogether'] for v in priority['strictGroups']))
            self.assertEqual([x['weight'] for x in block['methods']['routes']],[1.0,0.0])
            for ed,e in block['editions'].items():
                self.assertEqual(e['counts']['odaWrapperActions'],3 if ed=='base' else 8)
                self.assertEqual(len(e['states']['methods']),32)
                self.assertEqual(len(e['states']['outside']),3)
                for item in e['caliburn']['missing']:
                    key=item['parameter']['key']
                    self.assertEqual(item['parameter']['hits'],[])
                    self.assertTrue(item['example']['slot']['hits'])
                    self.assertTrue(all(key not in x['slots'] for x in e['caliburn']['vehicles']))
                    self.assertIn(key,item['example']['record']['slots'])
