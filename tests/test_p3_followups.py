"""Guards for the two follow-up scans. No installed game required."""
from unittest import TestCase
from tools.p3_aliases import paths,tokens
from tools.p3_equipment import hypothesis
from tools.investigations import safe_ids


class FollowupTests(TestCase):
    def test_unordered_parents(self):
        self.assertEqual(paths(['Tip','Root','Branch'],[2,-1,1]),['Root|Branch|Tip','Root','Root|Branch'])

    def test_hierarchy_guards(self):
        for parents in ([1,0],[1,5]):
            with self.assertRaises(ValueError):
                paths(['A','B'],parents)

    def test_candidates_preserve_word_counts(self):
        self.assertEqual(tokens('connection_back'),tokens('Back_Connection'))
        self.assertNotEqual(tokens('arm_left'),tokens('arm_left_left'))

    def test_slot_ids_and_json(self):
        self.assertEqual(hypothesis('AttachmentSlots.WeaponRight'),'118070326407')
        self.assertNotEqual(hypothesis('AttachmentSlots.WeaponRight'),hypothesis('AttachmentSlots.weaponright'))
        self.assertEqual(safe_ids({'slot':[2**63+1,2]}),{'slot':['9223372036854775809',2]})
