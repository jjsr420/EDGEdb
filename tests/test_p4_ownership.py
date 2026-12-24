"""Small fixtures for field evidence, class matches and independent state lists."""
from collections import Counter,defaultdict
from types import SimpleNamespace
import unittest

from tools.p4_ownership import getter_type,lineage,profile_for,resolve,role,state_graph

class FieldProfiles(unittest.TestCase):
    def test_scalar_and_array_reader_types(self):
        self.assertEqual(getter_type('GetStaticFloatParameterDefault'),'Float')
        self.assertEqual(getter_type('GetIntArrayDefault'),'array:Int32')
        self.assertEqual(getter_type('GetForeignKey'),'TweakDBID')
        self.assertEqual(getter_type('GetStaticCNameArrayParameter'),'array:CName')

    def test_type_agreement_and_ties(self):
        shape=frozenset((str(i),'Float') for i in range(6))
        signatures={k:{shape:n} for k,n in [('A',2),('B',1)]}
        inv={v:{'A','B'} for v in shape}
        self.assertEqual(profile_for('p',shape,signatures,inv)['kinds'],['A','B'])
        other=shape-{('0','Float')}|{('0','String')}
        self.assertFalse(profile_for('p',other,signatures,inv))
        self.assertFalse(profile_for('p',{('0','Float')},signatures,inv))
        self.assertEqual(profile_for('RTDB.A',other,signatures,inv)['basis'],'RTDB class')

    def test_priority_preserves_uncertainty(self):
        field=dict(label='P.cost',prefix='P',state='no record')
        self.assertEqual(role(field,[],set(),{'record':None},{}),'other flat')
        self.assertEqual(role(field,[],set(),{'record':'231'},{}),'other edition record')
        self.assertEqual(role(field,[{'basis':'typed key'}],{'P'},None,{}),'literal getter')
        self.assertEqual(role(dict(field,label=None),[],set(),None,{}),'unlabelled')

    def test_parent_cycle_is_rejected(self):
        with self.assertRaises(ValueError):lineage([None,SimpleNamespace(base=1)],1)

class MachineEdges(unittest.TestCase):
    def test_ordered_alternatives(self):
        self.assertEqual(resolve('go',['go','run'],{'go':['run','go']}),(['go','run'],'both'))
        self.assertEqual(resolve('go',['run'],{}),([],'unresolved'))
        self.assertEqual(resolve('go',['run'],{'go':['run']}),(['run'],'alias'))

    def fixture(self):
        def fields(**values):
            return {k:dict(value=v,flat=k,type='Float') for k,v in values.items()}
        return {
            'playerStateMachine':fields(stateMachineListDefinitions=['M','N']),
            'M':fields(packageName='p',name='M',startingState='run',states=['run','jump','missing']),
            'N':fields(packageName='p',name='N',startingState='run',states=['run']),
            'p.run':fields(transitionTo=['air','jump'],transitionCondition=['one'],speed=20),
            'p.jump':fields(alias=['air'])}

    def test_shared_package_has_separate_lists(self):
        c=Counter()
        machines,groups=state_graph(self.fixture(),{},{},c,defaultdict(list))
        a,b=[m['states'][0]['targets'] for m in machines]
        self.assertEqual([t['basis'] for t in a],['alias','name'])
        self.assertEqual([t['basis'] for t in b],['unresolved','unresolved'])
        self.assertIsNone(a[0]['condition'])
        self.assertEqual(b[1]['outsideList'],'p.jump')
        self.assertEqual(c['statesWithoutFields'],1)
        self.assertEqual(groups,{'p.run','p.jump'})

    def test_parameter_type_and_deduplication(self):
        c=Counter()
        reads=defaultdict(list)
        params={1:[dict(term='speed',at=5,type='Float'),dict(term='speed',at=6,type='Int32')]}
        state_graph(self.fixture(),params,{'RunDecisions':[1]},c,reads)
        self.assertEqual(len(reads['speed']),1)
        self.assertEqual(reads['speed'][0]['basis'],'name convention')
        self.assertEqual(c['explicitStateReads'],0)

    def test_explicit_empty_name_blocks_convention(self):
        f=self.fixture()
        f['p.run']['scriptedDecisionsClassName']=dict(value='')
        machines,_=state_graph(f,{}, {'RunDecisions':[1]},Counter(),defaultdict(list))
        self.assertFalse(machines[0]['states'][0]['classes'])

    def test_duplicate_members_rejected(self):
        f=self.fixture()
        f['N']['states']['value'].append('run')
        with self.assertRaises(ValueError):state_graph(f,{},{},Counter(),defaultdict(list))
