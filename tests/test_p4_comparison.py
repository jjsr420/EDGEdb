"""Regression fixtures for build deltas and state evidence."""
from types import SimpleNamespace
import unittest
from tools.p4_versions import archive_identity,ordered,difference,classify,shortest,typed_links
from tools.p4_states import transition_name,attach,resolve,effect_paths

class StockDeltas(unittest.TestCase):
    def test_aligned_merge_handles_absent_ends(self):
        a=[(1,'a'),(3,'b')]
        b=[(2,'c'),(3,'d'),(9,'e')]
        self.assertEqual(list(ordered(a,b)),[(1,a[0],None),(2,None,b[0]),(3,a[1],b[1]),(9,None,b[2])])
        self.assertEqual(list(ordered([],[])),[])

    def test_shifted_value_positions_do_not_change_semantics(self):
        self.assertIsNone(difference(('Float','0.5',100,4),('Float','0.5',200,4)))
        self.assertEqual(difference(('Bool','true'),('String','true')),'type changed')
        self.assertEqual(difference(('array:Int32','[0,2]'),('array:Int32','[2,0]')),'value changed')
        self.assertEqual(difference(None,('Int32','0')),'added')
        self.assertEqual(difference(('Int32','0'),None),'removed')

    def test_resource_archive_and_digest_independent_of_position(self):
        a=dict(archive='a',digest='a',bytes=10,sid=1,ordinal=3)
        self.assertEqual(archive_identity([a]),archive_identity([dict(a,ordinal=7)]))
        self.assertNotEqual(archive_identity([a]),archive_identity([dict(a,digest='b')]))
        self.assertNotEqual(archive_identity([a]),archive_identity([a,a]))

    def test_record_identity_and_class(self):
        x=('Friendly','Class',10,300)
        self.assertEqual(classify(x,('Friendly','Class',20,300),False),'unchanged')
        self.assertEqual(classify(x,('Friendly','Other',20,301),True),'class changed')
        self.assertEqual(classify(x,None,True),'removed')
        self.assertEqual(classify(None,x,True),'added')

    def test_repeated_reference_arrays_keep_index(self):
        self.assertEqual(typed_links(('array:TweakDBID','["0","24","24"]')),{1:'24',2:'24'})
        self.assertEqual(typed_links(('raRef:CResource','"12345678901234567890"')),{None:'depot:12345678901234567890'})
        self.assertEqual(typed_links(('String','"24"')),{})

    def test_shortest_path_across_cycle(self):
        rev={0:[(10,'first',0),(12,'short',1)],10:[(12,'long',2)],12:[(0,'loop',None)]}
        p=shortest(rev,{0})
        self.assertEqual(p[12],(0,'short',1,1))
        self.assertEqual(p[0][-1],0)
        self.assertEqual(shortest(rev,{}),{})

class ExecutionEvidence(unittest.TestCase):
    def test_transition_shorthand_stays_separate_from_literal(self):
        self.assertEqual(transition_name(dict(condition='=',token='reload')),'ToReload')
        self.assertEqual(transition_name(dict(condition='ExitCondition',token='reload')),'ExitCondition')
        for missing in [None,'']:self.assertIsNone(transition_name(dict(condition=missing,token='reload')))

    def test_gate_preserves_missing_and_wrong_type(self):
        gate=dict(field='send',default=False)
        for value,outcome in [(True,'pass'),(False,'skip'),(1,'unknown'),(None,'unknown')]:
            self.assertEqual(attach(gate,{'send':dict(value=value)})['outcome'],outcome)
        self.assertEqual(attach(gate,{})['outcome'],'unknown')
        self.assertIsNone(attach(None,{}))

    def test_class_shadowing_preserves_distinct_signatures(self):
        syms=[None,SimpleNamespace(name='Child'),SimpleNamespace(name='Base')]
        f=lambda i,n: SimpleNamespace(id=i,name=n,at=i*10,flags=0)
        methods={1:{'Enter':[f(7,'Enter;Int32')]},2:{'Enter':[f(8,'Enter;Int32'),f(9,'Enter;Float')]}}
        result=resolve([dict(id=1,name='Child',basis='stored class')],'Enter',{1:[1,2]},methods,syms)
        self.assertEqual([t['shadowed'] for t in result],[False,True,False])

    def test_motion_helpers_keep_one_shortest_path(self):
        results=list(effect_paths(7,{7:[(8,9),(10,11)],8:[(7,1),(10,4)]},{10:[{'at':20}]}))
        self.assertEqual(results,[dict(at=20,path=[dict(src=7,at=11,dst=10)])])
