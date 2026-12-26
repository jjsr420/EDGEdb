"""Tests for Phase 6.2 scene and caller-socket index."""
import json
from pathlib import Path
import unittest

from edgedb.p6_scenes import parse_array_len

ROOT = Path(__file__).resolve().parents[1]
SCENES = ROOT / 'planning' / 'p6-scenes.json'


class P6ScenesTest(unittest.TestCase):
    def test_parse_array_len(self):
        self.assertEqual(parse_array_len('12'), 12)
        self.assertEqual(parse_array_len(None), 0)
        self.assertEqual(parse_array_len('bad'), 0)

    @unittest.skipUnless(SCENES.is_file(), 'Requires the P6 scene study')
    def test_generated_p6_scenes_invariants(self):
        data = json.loads(SCENES.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['package'], 'P6.2')
        self.assertFalse(data['runtimeClaimsMade'])
        c = data['counts']
        self.assertEqual(c['scenes'], 8667)
        self.assertEqual(c['distinctSceneKeys'], 8614)
        self.assertEqual(c['callerLinks'], 5827)
        self.assertEqual(c['calledDistinctSceneKeys'], 1992)
        self.assertEqual(c['resolvedSceneTargets'], 1960)
        self.assertEqual(c['unresolvedSceneTargets'], 32)
        self.assertEqual(len(data['unresolvedSceneTargets']), 32)
        self.assertTrue(all(r['providers'] == 0 for r in data['unresolvedSceneTargets']))
        self.assertEqual(c['multiCallSiteSceneTargets'], 1040)
        self.assertEqual(c['multiCallerNodeIdSceneTargets'], 807)
        self.assertEqual(c['multiCallerResourceSceneTargets'], 737)
        self.assertEqual(c['sceneRowsWithQuestCallers'] + c['sceneRowsWithoutQuestCallers'], c['scenes'])
        self.assertEqual(
            c['distinctSceneKeysWithQuestCallers'] + c['distinctSceneKeysWithoutQuestCallers'],
            c['distinctSceneKeys'],
        )
        self.assertEqual(len(data['duplicateSceneKeysWithCallers']), 1)
        self.assertEqual(
            data['p5Join']['effectHostSceneKeysMatched'],
            data['p5Join']['effectHostSceneKeysTotal'],
        )


if __name__ == '__main__':
    unittest.main()
