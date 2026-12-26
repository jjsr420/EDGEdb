"""Receiver proof invariants, using synthetic REDS instructions and the checked-in ledger."""
from types import SimpleNamespace
import json
import struct
import unittest
from tools.trace_dispatch import (Analysis, AND, OR, PLAN, Body, code,
                                  nearest, contradictory, dominates)


def mini(data, width, operator=AND):
    sy = [SimpleNamespace(name=n,base=0,type=0,flags=0,tag=1,parent=0,id=i)
          for i,n in enumerate(('', 'Parent', 'Child', 'value', operator, 'fn'))]
    sy[2].base = 1
    sy[3].type,sy[3].owner_kind,sy[3].parent = 1,'local',5
    b = SimpleNamespace(data=data,classes={'Parent':1,'Child':2},symbols=sy,dispatch={})
    a = Analysis(b,{},set())
    body = Body(b,sy[5],code(data,0,len(data),width),{})
    a.body = lambda src:(body,{})
    return a,body


def symbol(op,k):
    return struct.pack('<BI',op,k)


class ReceiverTests(unittest.TestCase):
    def test_inherited_base_and_competing_declarations(self):
        self.assertEqual(nearest([4,3,2,1],{2:[30,31],1:[25]}),(30,31))
        self.assertEqual(nearest([4,3,2,1],{1:[25]}),(25,))
        self.assertEqual(nearest([3,1],{2:[25]}),())

    def test_opaque_branch_is_never_rejected(self):
        self.assertTrue(contradictory([5,6],{5:False,6:False},True))
        self.assertFalse(contradictory([5,6],{5:False},True))
        self.assertFalse(contradictory([5,6],{5:True,6:False},True))
        self.assertFalse(contradictory([],{5:True},False))

    def test_control_flow_bypasses(self):
        self.assertTrue(dominates([(0,10),(10,70),(20,32)],10,40))
        self.assertFalse(dominates([(0,11)],10,40))
        self.assertFalse(dominates([(70,20)],10,40))
        self.assertFalse(dominates([None],10,40))

    def test_local_constructor_and_later_write(self):
        # A later assignment also matters when a loop returns to a call.
        first = b'\x16'+symbol(24,3)+symbol(48,1)
        a,body = mini(first,19)
        self.assertEqual(a.local_values(body,3)[0],{1})
        a,body = mini(first+b'\x16'+symbol(24,3)+symbol(48,2),38)
        self.assertEqual(a.local_values(body,3)[0],{1,2})
        a,body = mini(first+symbol(102,1)+symbol(24,3),37)
        self.assertIsNone(a.local_values(body,3))

    def test_cast_in_logical_predicate(self):
        # Layout in loaded bytes: call 0, handle test 15, cast 16, local 26,
        # skip 35, true 38, end 39. Both the final exit and skip must agree.
        d = (struct.pack('<BhHIH',36,37,0,4,0)+bytes([86])+symbol(90,2)+b'\0'+
             symbol(24,3)+struct.pack('<Bh',33,1)+bytes([19,38]))
        for name,required in ((AND,True),(OR,False)):
            a,body = mini(d,40,name)
            yes = list(a.guard_operands(body,0,len(body.ops),required))
            self.assertEqual(len(yes),1)
            term,proof = yes[0]
            self.assertEqual((term.label,proof['cls'],proof['required']),('value',2,required))
            self.assertFalse(list(a.guard_operands(body,0,len(body.ops),not required)))

    @unittest.skipUnless(PLAN.is_file(), 'Requires planning/trace-dispatch.json')
    def test_report_reconciles_all_sites(self):
        for page in json.loads(PLAN.read_bytes())['catalogs'].values():
            c = page['counts']
            sites = page['calls']+page['residual']
            self.assertEqual(len(sites),len({v['at'] for v in sites}))
            self.assertEqual(len(sites),c['reviewed'])
            self.assertEqual(sum(len(v['targets'])==1 for v in sites),c['single'])
            self.assertEqual(c['single']+c['remaining'],c['reviewed'])
            for case in page['calls']:
                removed = {v['id'] for v in case['excluded']}
                self.assertEqual(set(case['prior'])-set(case['targets']),removed)
                self.assertEqual(sorted(removed),sorted(k for r in case['rules'] for k in r['affects']))
                blocked = {k for r in case['rules'] for k in r['removed']}
                for r in case['rules']:
                    if r['rule']=='abstract':
                        for k in r['removed']:
                            entry = page['classes'][str(k)]
                            self.assertTrue(entry['verifiedAbstract'] and entry['source'][0]['abstract'])
                for item in case['excluded']:
                    self.assertTrue(item['classes'] and set(item['classes'])<=blocked)
                for item in case['retained']:
                    self.assertNotIn(item['example'],blocked)


if __name__=='__main__':
    unittest.main()
