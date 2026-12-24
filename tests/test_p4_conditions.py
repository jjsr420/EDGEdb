import json
import unittest
from contextlib import closing

from edgedb import p4_conditions as p
from edgedb.storage import open_readonly
from tools.p4_conditions import select_mode, graph_summary, suffixes, examples


class ConditionRules(unittest.TestCase):
    def test_unknown_and_decisive(self):
        for mode,win,lose in [('AND','false','true'),('OR','true','false')]:
            for states,expected in [([],p.UNKNOWN),([p.UNKNOWN,win],win),([lose,p.UNKNOWN],p.UNKNOWN),([lose],lose)]:
                children = [dict(result=s,name='check') for s in states]
                self.assertEqual(p._combine(mode,children)[0],expected)

    def test_numeric_boundaries(self):
        for op,expected in [('Greater','false'),('LessOrEqual','true'),('Equal','true'),('MoreOrEqual','true'),('NotEqual','false')]:
            self.assertEqual(p._compare('example',3,op,3)[0],expected)
        for invalid in (False,None,'3',float('inf')):
            self.assertEqual(p._compare('example',invalid,'Equal',0)[0],'unknown')
        self.assertEqual(p._compare('example',3,'unknown',0)[0],'unknown')

    def test_no_unjustified_membership(self):
        self.assertEqual(p._member('tags',None,['x'])[0],'unknown')
        self.assertEqual(p._member('tags',[],['x'])[0],'false')
        self.assertEqual(p._member('tags',['x'],['x'])[0],'true')
        self.assertEqual(p._member('tags',['x'],[])[0],'unknown')

    def test_input_boundaries(self):
        self.assertEqual(graph_summary({1:[2,3],2:[3],3:[1]}),1)
        self.assertEqual(select_mode('AIActionCondition',{'condition':'123','other':['456']},'AIActionCondition'),'boundary')
        self.assertEqual(select_mode('gameMultiPrereq',{'aggregationType':'OR'},'MultiPrereq'),'OR')
        with self.assertRaises(ValueError):
            suffixes(b'BAD!\0\0\0\0')
        with self.assertRaises(ValueError):
            p.search('stock251','ep1',limit=0)
        with self.assertRaises(ValueError):
            p.evaluate('stock251','ep1','key',['bad'])

    def test_unresolved_relative_stat(self):
        fields = {'objectToCheck':'Owner','statType':'Cool','comparisonType':'Greater','valueToCheck':0.0,'statModifiers':['10']}
        result,_ = p._leaf(None,0,{'stats':{'Owner.Cool':1}}, {}, fields,{'mode':'stat'})
        self.assertEqual(result,'unknown')


@unittest.skipUnless(p.DB.exists(),'Local whole-game indexes required')
class ConditionStock(unittest.TestCase):
    def test_all_snapshots(self):
        for cat in ('stock251','stock25'):
            for edition in ('base','ep1'):
                cases = list(examples(cat,edition))
                self.assertEqual(len(cases),8)
                with closing(open_readonly(p.DB)) as db:
                    counts = json.loads(db.execute('SELECT counts FROM source WHERE cat=? AND edition=?',(cat,edition)).fetchone()[0])['counts']
                self.assertEqual(p.search(cat,edition)['total'],counts['nodes'])

    def test_lookup_and_unknown(self):
        result = p.search('stock251','ep1','Prereqs.WakakoReward')
        self.assertGreaterEqual(result['total'],1)
        detail = p.evaluate('stock251','ep1',result['rows'][0]['id'])
        self.assertEqual(detail['result'],'unknown')
        field = next(f for f in detail['fields'] if f['field']=='fact')
        self.assertEqual(field['origin'],'scriptSuffix')
        self.assertEqual(field['value'],'sq_q001_add_reward')
        self.assertGreater(field['scriptAt'],0)
        self.assertGreater(field['at'],0)
        self.assertGreater(field['valueAt'],0)

    def test_missing_slot_is_not_empty(self):
        def check(equipment):
            return p.evaluate('stock25','base','Items.JackieNuePrereq',{'equipment':equipment})['result']
        self.assertEqual(check({}),'unknown')
        self.assertEqual(check({'AttachmentSlots.WeaponRight':None}),'false')
        self.assertEqual(check({'AttachmentSlots.WeaponRight':'Unknown.Item'}),'unknown')

    def test_nested_slot_partial(self):
        r = p.evaluate('stock251','ep1','Prereqs.KatanaHeldPrereq',{'equipment':{'AttachmentSlots.WeaponRight':None}})
        self.assertEqual(r['result'],'false')
        self.assertEqual([c['result'] for c in r['children']],['false','false'])
        self.assertEqual([next(f['label'] for f in c['fields'] if f['field']=='itemType') for c in r['children']],
                         ['ItemType.Wea_Katana','ItemType.Wea_Sword'])
        self.assertEqual([c['index'] for c in r['children']],[0,1])
        self.assertEqual(p.evaluate('stock251','ep1','Condition.NotIsStoryGameDifficulty',{'difficulty':1})['result'],'false')
        self.assertEqual(p.evaluate('stock251','ep1','Condition.NotIsStoryGameDifficulty')['result'],'unknown')
