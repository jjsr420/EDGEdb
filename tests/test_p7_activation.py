"""Tests for Phase 7.4 activation rules and explicit P6 route join."""
import json
from pathlib import Path
import unittest

from edgedb.p7_activation import classify_link_evidence, is_layer_discoverable

ROOT = Path(__file__).resolve().parents[1]
ACT = ROOT / 'planning' / 'p7-activation.json'


class P7ActivationTest(unittest.TestCase):
    def test_evidence_and_discoverability_helpers(self):
        self.assertEqual(classify_link_evidence(True, False), 'explicit-edge')
        self.assertEqual(classify_link_evidence(True, True), 'explicit-edge')
        self.assertEqual(classify_link_evidence(False, True), 'proximity-only')
        self.assertEqual(classify_link_evidence(False, False), 'none')
        self.assertTrue(is_layer_discoverable(1, None))
        self.assertTrue(is_layer_discoverable(0, 'Quest'))

    @unittest.skipUnless(ACT.is_file(), 'Requires the P7 activation study')
    def test_generated_p7_activation_invariants(self):
        data = json.loads(ACT.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['package'], 'P7.4')
        self.assertFalse(data['runtimeClaimsMade'])
        c = data['counts']
        self.assertEqual(sum(cnt for _, cnt in data['descriptorCategories']), c['sectorDescriptors'])
        self.assertEqual(c['sectorVariants'], 34544)
        j = data['explicitP6Join']
        self.assertLessEqual(j['p7ToSceneWithQuestCallers'], j['p7ToSceneDistinctSc'])
        self.assertLessEqual(j['p7ToScenePairs'], j['p7ToSceneEdges'])


if __name__ == '__main__':
    unittest.main()
