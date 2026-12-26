"""Tests for Phase 6.1 quest control-flow index."""
import json
from pathlib import Path
import unittest

from edgedb.p6_quests import is_node_class, parse_bool_int, parse_int

ROOT = Path(__file__).resolve().parents[1]
QUESTS = ROOT / 'planning' / 'p6-quests.json'


class P6QuestsTest(unittest.TestCase):
    def test_helpers(self):
        self.assertTrue(is_node_class('questSceneNodeDefinition'))
        self.assertTrue(is_node_class('questPhaseNodeDefinition'))
        self.assertFalse(is_node_class('questSocketDefinition'))
        self.assertEqual(parse_int('42'), 42)
        self.assertIsNone(parse_int('abc'))
        self.assertEqual(parse_bool_int('true'), 1)
        self.assertEqual(parse_bool_int('false'), 0)
        self.assertIsNone(parse_bool_int('maybe'))

    @unittest.skipUnless(QUESTS.is_file(), 'Requires the P6 quest study')
    def test_generated_p6_quests_invariants(self):
        data = json.loads(QUESTS.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['package'], 'P6.1')
        self.assertFalse(data['runtimeClaimsMade'])
        c = data['counts']
        self.assertEqual(c['questQuestResource'], 738)
        self.assertEqual(c['questQuestPhaseResource'], 3908)
        self.assertEqual(c['resources'], 4646)
        self.assertGreater(c['nodes'], 0)
        self.assertGreater(c['sockets'], 0)
        self.assertGreater(c['connections'], 0)
        self.assertGreater(c['factsSet'], 0)
        self.assertGreater(c['factsCondition'], 0)
        self.assertEqual(c['multiCallSiteSceneTargets'], 1040)
        self.assertEqual(c['multiCallerNodeIdSceneTargets'], 807)
        self.assertEqual(c['multiCallerResourceSceneTargets'], 737)


if __name__ == '__main__':
    unittest.main()
