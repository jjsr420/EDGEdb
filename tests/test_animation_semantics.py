"""Small fixtures pin the boundaries between name, rig, gate and ordering evidence."""
from collections import Counter, defaultdict
import unittest

from tools.animation_semantics import gate_pairs, record_orders, roles, nav_indexes, events, workspot_rows


class Data:
    def __init__(self, fields, objects=(), handles=()):
        self.objects = objects
        self.rows = fields
        self.handles = handles

    def fields(self, index):
        return self.rows.get(index, ())


class SelectionTests(unittest.TestCase):
    def test_gate_needs_name_set_and_rig(self):
        definition = {
            'gates': [{'animationName': 'jump'}, {'animationName': 'Jump'}],
            'bodies': [
                {'rig': 'other', 'sets': [{'target': 'a', 'offset': 1}]},
                {'rig': 'r', 'sets': [{'target': 'b', 'offset': 2}],
                 'overrides': [{'target': 'a', 'offset': 3, 'variables': ['Gun']}]}
            ]
        }
        pairs = gate_pairs(definition, {('jump', 'a'): 0}, ['r'])
        self.assertEqual(pairs, [(0, {'animationName': 'jump', 'source': 'overrides',
                                      'setOffset': 3, 'variables': ['Gun']})])

    def test_distinct_coordinate_and_authored_key(self):
        ctx = {'definitions': [], 'nav': [
            {'bits': [1, 2, 3], 'authored': 'a'},
            {'bits': [1, 2, 3], 'authored': 'b'},
            {'bits': [1, 2, 4], 'authored': 'b'},
            {'bits': [1, 2, 4], 'authored': 'b'}
        ]}
        _, _, positions = nav_indexes(ctx, [], {}, [])
        self.assertEqual(set(positions), {(1, 2, 3), (1, 2, 4)})
        self.assertEqual(set(positions[1, 2, 3]), {'a', 'b'})
        self.assertEqual(len(positions[1, 2, 4]), 1)

    def test_compare_order_only_for_same_population(self):
        counts = Counter()
        orders = defaultdict(Counter)
        for choices in ([0], [3, 2], [2, 3], [3, 2], [2, 3, 4]):
            record_orders(counts, orders, choices)
        self.assertEqual(counts['competingDatabases'], 4)
        self.assertEqual(orders[2, 3], {(3, 2): 2, (2, 3): 1})
        self.assertEqual(len(orders), 2)

    def test_rig_does_not_cross_between_sets(self):
        roles_by_set = roles({'rigs': [
            {'target': 'r', 'index': 0, 'chunk': 1, 'animationSets': [{'target': 'a'}],
             'overrides': [{'target': 'a'}, {'target': 'a'}]},
            {'target': 's', 'index': 1, 'chunk': 2, 'animationSets': [], 'overrides': [{'target': 'b'}]}
        ]})
        self.assertNotIn(('r', 'b'), roles_by_set)
        self.assertEqual([x['ordinalInList'] for x in roles_by_set['r', 'a']], [0, 0, 1])

    def test_event_container_is_entry_local(self):
        data = Data({2: [('duration', '', 0, 0, 'scalar', '3', None)],
                     4: [('startFrame', '', 0, 0, 'scalar', '0', None)]},
                    [None] * 4 + [('Event',)],
                    [(3, 1, 'events', 19), (4, 3, 'events[0]', 27), (5, 6, 'events[0]', 29)])
        timeline = events(data, 1, 2)
        self.assertEqual(timeline['duration'], '3')
        self.assertEqual([e['frame'] for e in timeline['events']], ['0'])

    def test_workspot_keeps_priority_zero_and_omitted_separate(self):
        slot = 'finalAnimsets[0].animations.gameplay'
        tree = Data({0: [
            (slot + '[0].animSet', '', 10, 0, 'import', '', 0),
            (slot + '[0].priority', '', 11, 0, 'scalar', '0', None),
            (slot + '[1].variableNames[0]', '', 12, 0, 'scalar', 'x', None),
            (slot + '[1].variableNames[1]', '', 13, 0, 'scalar', 'y', None),
            ('finalAnimsets[0].rig', '', 14, 0, 'import', '', 1)
        ]}, [('workWorkspotTree',)])
        rows = list(workspot_rows(tree, [{'target': 'a'}, {'target': 'r'}], {}))
        self.assertEqual([x['rig'] for x in rows], ['r', 'r'])
        self.assertEqual([x['priority'] for x in rows], [0, None])
        self.assertEqual(rows[1]['variables'], ['x', 'y'])
        self.assertNotIn('target', rows[1])
