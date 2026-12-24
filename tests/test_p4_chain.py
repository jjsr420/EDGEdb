import unittest
from tools.p4_chain_visuals import spawners
from edgedb.p4_chain import evaluate_control


class GameplayBranch(unittest.TestCase):
    def setUp(self):
        self.control = {
            'equipment':dict(name='Items.Boost',id='111',field='OnEquip',idx=0,at=144,flat='378'),
            'statusEffects':dict(name='Buff.Active',id='222',field='statusEffect',at=922,flat='836')
        }

    def test_matches_exact_name_and_numeric_strings(self):
        for item in ('Items.Boost','111'):
            for effect in ('Buff.Active','222'):
                response=evaluate_control(self.control,dict(equipment=[item],statusEffects=[effect]))
                self.assertEqual((response['result'],response['state']),('true','candidate'))

    def test_exclusion_has_predicate_location(self):
        response=evaluate_control(self.control,dict(equipment=['Items.Boost'],statusEffects=[]))
        self.assertEqual(response['result'],'false')
        self.assertIn('Buff.Active',response['reason'])
        self.assertEqual(response['gates'][1]['evidence']['at'],922)

    def test_exact_identity_blocks_nearby_variant(self):
        response=evaluate_control(self.control,dict(equipment=['Items.BoostPlus']))
        self.assertEqual(response['state'],'excluded')
        self.assertEqual(response['gates'][0]['evidence']['idx'],0)
        self.assertEqual(response['gates'][1]['result'],'unknown')

    def test_unspecified_lists_are_unknown(self):
        for scenario in (None,{},dict(equipment=None),dict(statusEffects=['222']),dict(equipment=['111'])):
            result=evaluate_control(self.control,scenario)
            self.assertEqual((result['result'],result['state']),('unknown','possible'))

    def test_reject_scalar_scenarios_and_silent_input_coercion(self):
        for malformed in (0,'',[],dict(equipment=[111]),dict(statusEffects={}),dict(equipment='Items.Boost')):
            with self.assertRaises(ValueError):
                evaluate_control(self.control,malformed)

    def test_effect_target_comes_from_referenced_object(self):
        from struct import pack_into
        data=bytearray(50)
        pack_into('<BBHI',data,0,1,1,6,0)
        pack_into('<III',data,8,0,4,9)
        pack_into('<I',data,28,4+(5<<24))
        data[32:37]=b'seed\0'
        decoded=dict(objects=[dict(index=0,name='fx',type='entEffectSpawnerComponent'),
                              dict(index=1,type='entEffectDesc',id='22'),dict(index=2,type='entEffectDesc',id='23')],
                     handles=[dict(index=0,object=2,type='handle:entEffectDesc',field='effectDescs[3]',offset=11)],
                     descriptors=[[2,'effectName','CName',40,2]],
                     references=[dict(index=i,field='effect',type='raRef:worldEffect',offset=i+10,**{'import':i-1})
                                 for i in (1,2)],
                     imports=[dict(target='depot:1',offset=123),dict(target='depot:2',offset=234)])
        n,rows=spawners(data,decoded)
        self.assertEqual(n,2)
        self.assertEqual(rows,[(0,'fx','effectDescs[3]',11,2,'23','seed',40,'depot:2',12,234)])

