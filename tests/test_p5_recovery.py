"""Tests for offline Phase 5 P5.1-P5.4 recovery helpers and generated artifact."""
import json
from pathlib import Path
import unittest

from edgedb.p5_recovery import (
    EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES,
    EXPECTED_BEHAVIOR_EDGES,
    EXPECTED_BEHAVIOR_RESOURCES,
    EXPECTED_DIMENSIONS,
    EXPECTED_EFFECT_EDGES,
    EXPECTED_EFFECT_HOSTS,
    EXPECTED_EFFECT_TARGETS,
    EXPECTED_SMART_ANIMSETS,
    EXPECTED_SMART_PAIRS,
    derive_fps,
    summarize_dimension_resolution,
)

ROOT = Path(__file__).resolve().parents[1]
RECOVERY = ROOT / 'planning' / 'p5-recovery.json'
ANALYSIS = ROOT / 'planning' / 'p5-analysis.json'


class P5RecoveryTest(unittest.TestCase):
    def test_derive_fps_valid_and_edge_cases(self):
        self.assertEqual(derive_fps(31, 1.0), 30.0)
        self.assertEqual(derive_fps(16, 1.0), 15.0)
        self.assertIsNone(derive_fps(1, 1.0))
        self.assertIsNone(derive_fps(30, 0.0))
        self.assertIsNone(derive_fps(None, 1.0))
        self.assertIsNone(derive_fps(30, None))

    @unittest.skipUnless(ANALYSIS.is_file(), 'Requires planning/p5-analysis.json')
    def test_dimension_resolution_requires_all_nine(self):
        analysis = json.loads(ANALYSIS.read_bytes())
        summary = summarize_dimension_resolution(analysis['p5_4_selectorSeparation'])
        self.assertEqual(summary['dimensionCount'], EXPECTED_DIMENSIONS)
        self.assertFalse(summary['runtimeClaimsMade'])

    def test_dimension_resolution_rejects_incomplete_sets(self):
        broken = {'dimensions': {'bodyType': {'explicitBodyTypeField': False}}}
        with self.assertRaises(ValueError):
            summarize_dimension_resolution(broken)

    @unittest.skipUnless(RECOVERY.is_file(), 'Requires the P5 recovery study')
    def test_generated_p5_recovery_invariants(self):
        data = json.loads(RECOVERY.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['phase'], 'P5')

        p53 = data['p5_3_effectHosts']
        self.assertEqual(p53['targetCount'], EXPECTED_EFFECT_TARGETS)
        self.assertEqual(p53['providersTotal'], 0)
        self.assertEqual(p53['edgeCount'], EXPECTED_EFFECT_EDGES)
        self.assertEqual(p53['uniqueHostCount'], EXPECTED_EFFECT_HOSTS)
        self.assertEqual(p53['entEffectDescSoundFieldCount'], 0)
        self.assertEqual(p53['entEffectDescMaterialFieldCount'], 0)
        self.assertEqual(p53['internalEffectTracksStatus'], 'absent-no-provider')

        p51 = data['p5_1_smartObjectCr2w']
        self.assertEqual(p51['pairCount'], EXPECTED_SMART_PAIRS)
        self.assertEqual(p51['uniqueAnimsetCount'], EXPECTED_SMART_ANIMSETS)
        self.assertEqual(p51['pairsWithDerivedFps'], EXPECTED_SMART_PAIRS)
        self.assertEqual(p51['pairsWithTags'], 61)
        self.assertEqual(p51['tagCounts'], {'animatedFallback': 61})
        self.assertEqual(p51['pairsWithTags'] + p51['pairsWithoutTags'], EXPECTED_SMART_PAIRS)
        self.assertEqual(p51['syncChunkCount'], 0)
        self.assertEqual(p51['directAnimGraphHostCount'], 0)
        self.assertEqual(p51['incomingHostEdgeCount'], 5625)
        self.assertNotIn('graphNodeOwnershipOpenItem', p51)
        self.assertEqual(p51['graphNodeOwnershipClosedItem']['id'], 'P5.1-graph-ownership')
        self.assertEqual(p51['graphNodeOwnershipClosedItem']['status'], 'closed')
        self.assertEqual(p51['graphNodeOwnershipClosedItem']['state'], 'mis-scoped')
        self.assertEqual(p51['animGraphImportEvidence'], {
            'layouts': 502,
            'copies': 533,
            'distinctKeys': 526,
            'copiesWithZeroImports': 483,
            'copiesWithImports': 50,
            'importsTotal': 114,
            'note': '483 of 533 decoded animAnimGraph copies have imports = 0; this is expected because animAnimGraph does not reference animAnimSet.',
        })
        proof = p51['animGraphSchemaProof']
        self.assertEqual(proof, {
            'source': '.local/types/types.sqlite',
            'animSetTypedProperties': 21,
            'animSetTypedClasses': 20,
            'animGraphReachableClasses': 47,
            'animGraphReachableClassNames': list(EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES),
            'animGraphHasAnimSetProperty': False,
            'propertyPathExists': False,
            'note': (
                'Traversal: BFS from animAnimGraph over property target/base types (array:, handle:, raRef:, '
                'rRef:, ptr: and script_ref: prefixes stripped), including inherited properties via '
                'type_defs.parent. Live read-only schema query; no decoded graph output was inspected for '
                'hand-authored field aliasing.'
            ),
        })
        names = proof['animGraphReachableClassNames']
        self.assertEqual(names, sorted(set(names)))
        self.assertEqual(len(names), 47)
        self.assertIn('ECookingPlatform', names)
        self.assertIn('animRig', names)
        self.assertIn('animGenericAnimDatabase_AnimationData', names)
        self.assertNotIn('animAnimSet', names)
        self.assertIn('effectName', p51['eventPayloadFields']['animAnimEvent_Effect'])

        p54 = data['p5_4_dimensionResolution']
        self.assertEqual(p54['dimensionCount'], EXPECTED_DIMENSIONS)
        self.assertFalse(p54['runtimeClaimsMade'])

        p52 = data['p5_2_behaviorHosts']
        self.assertEqual(p52['resourceCount'], EXPECTED_BEHAVIOR_RESOURCES)
        self.assertEqual(p52['missingResourceCount'], EXPECTED_BEHAVIOR_RESOURCES)
        self.assertEqual(p52['edgeCount'], EXPECTED_BEHAVIOR_EDGES)
        self.assertEqual(p52['decodedEdgeCount'], EXPECTED_BEHAVIOR_EDGES)
        self.assertEqual(p52['bindingChunkCount'], 154)
        self.assertEqual(p52['runtimeDispatchStatus'], 'absent-unobserved')


if __name__ == '__main__':
    unittest.main()
