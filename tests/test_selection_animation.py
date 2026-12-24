"""Independent tests of priority evidence and co-occurrence boundaries."""
from collections import Counter
import unittest

from tools.selection_animation import ordered_pair, package_rows, selection, workspot_rows


class SelectionEvidenceTests(unittest.TestCase):
    def test_explicit_zero_and_omitted_are_distinct(self):
        meta = dict(descriptors=[
            [4, 'animations.gameplay[0].priority', 'Uint8', 50, 1],
            [4, 'animations.gameplay[0].animSet', 'raRef:animAnimSet', 51, 2],
            [4, 'animations.gameplay[1].animSet', 'raRef:animAnimSet', 53, 2],
        ], references=[dict(index=4, field='animations.gameplay[0].animSet',
                             type='raRef:animAnimSet', offset=51, **{'import': 0})],
                    imports=[{'target': 'set'}])
        data = bytearray(60)
        data[2] = 6
        rows = package_rows(data, meta)
        self.assertEqual(rows[4, 'gameplay', 0], ['set', 0, None, 51, 50, None])
        self.assertIsNone(rows[4, 'gameplay', 1][1])

    def test_priority_order_requires_same_variables(self):
        a = [0, 'a', 50, ['Weapon', 'Gang']]
        self.assertEqual(ordered_pair(a, [1, 'b', 2, ['Gang', 'Weapon']]), 'differentVariables')
        self.assertEqual(ordered_pair(a, [1, 'b', 50, a[3]]), 'equal')
        self.assertEqual(ordered_pair(a, [1, 'b', None, a[3]]), 'omitted')
        self.assertEqual(ordered_pair(a, [1, 'b', 0, a[3]]), 'higherFirst')
        self.assertEqual(ordered_pair(a, [1, 'b', 60, a[3]]), 'higherLast')

    def test_shared_name_with_wrong_rig_is_excluded(self):
        counts = Counter(competingGroups=1)
        profiles = [dict(source='package', profile=0, copies=3, rig='other', channel='gameplay',
                         rows=[[0, 'a', 5, None], [1, 'b', 3, None]])]
        x = selection(profiles, {'a': {'rig':'r'}, 'b': {'rig':'r'}}, {('r', 'jump'): {'a','b'}}, counts)
        self.assertEqual(x['choices'], [])
        self.assertEqual(x['distribution']['package gameplay']['differentRig'], 6)

    def test_repeated_slots_reverse_a_ranking(self):
        counts = Counter(competingGroups=1)
        profiles = [dict(source='workspot', profile=0, copies=5, rig='r', channel='gameplay',
                         rows=[[0, 'a', 5, None], [1, 'b', 3, None], [2, 'a', 1, None]])]
        x = selection(profiles, {'a': {'rig':'r'}, 'b': {'rig':'r'}}, {('r', 'jump'): {'a','b'}}, counts)
        self.assertEqual(counts['orderingReversals'], 1)
        self.assertEqual(counts['reversalsWithRepeatedSet'], 1)
        self.assertEqual(len(x['choices']), 1)

    def test_no_cross_channel_priority_join(self):
        counts = Counter()
        profiles = [dict(source=s, profile=i, copies=1, rig='r', channel=c, rows=[[0,'a',i, None]])
                    for i, (s,c) in enumerate([('package','gameplay'), ('workspot','cinematics')])]
        selection(profiles, {'a': {'rig':'r'}}, {}, counts)
        self.assertEqual(counts['crossSourceTests'], 0)
        profiles[1]['channel'] = 'gameplay'
        selection(profiles, {'a': {'rig':'r'}}, {}, counts)
        self.assertEqual(counts['disjointPriorities'], 1)

    def test_workspot_groups_keep_separate_rig_contexts(self):
        class Obj:
            def fields(self, i):
                return [
                    ('finalAnimsets[0].animations.cinematics[2].priority', '', 5, 1, 'scalar', '0', None),
                    ('finalAnimsets[1].animations.gameplay[2].animSet', '', 6, 2, 'import', None, 0),
                    ('finalAnimsets[1].rig', '', 8, 2, 'import', None, 1),
                ]
        rows = workspot_rows(Obj(), [{'target':'anim'}, {'target':'rig'}], 0)
        self.assertEqual(rows[1,'gameplay','rig'][0][1], 'anim')
        self.assertEqual(rows[0,'cinematics',None][0][2], 0)
