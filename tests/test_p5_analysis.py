"""Unit tests for Phase 5 offline analysis (P5.2 behavior, P5.3 effects, P5.4 selectors)."""
import json
from pathlib import Path
import unittest

from edgedb.p5_analysis import (
    EXPECTED_SELECTOR_BUCKETS,
    classify_behavior_item,
    classify_effect_binding,
    classify_selector_bucket,
)

PLAN = Path(__file__).resolve().parents[1] / 'planning'


class P5AnalysisTest(unittest.TestCase):
    def test_classify_effect_binding(self):
        self.assertEqual(
            classify_effect_binding(r'base\fx\characters\npc\kerenzikov\x.effect', [], is_kerenzikov=True),
            'kerenzikov-vendor-control',
        )
        self.assertEqual(
            classify_effect_binding(r'base\fx\quest\q110\x.effect', ['scnSceneResource.effectDefinitions[].effect']),
            'scene-effect-definition',
        )
        self.assertEqual(
            classify_effect_binding(r'base\fx\impacts\blood.effect', ['gameEffectExecutor_VisualEffectAtInstigator.effect']),
            'gameplay-effect-executor',
        )
        self.assertEqual(
            classify_effect_binding(r'base\fx\env\dust.effect', ['worldEffectNode.effect']),
            'world-effect-node',
        )
        self.assertEqual(
            classify_effect_binding(r'base\fx\env\dust2.effect', ['entEffectDesc.effect']),
            'entity-effect-desc',
        )

    def test_classify_behavior_item(self):
        self.assertEqual(
            classify_behavior_item('csv', 'depot:628304274119368619', []),
            'cover-action-csv-separate',
        )
        self.assertEqual(
            classify_behavior_item('behavior', 'depot:1', ['AIbehaviorSimpleParameterizedBehavior.treeDefinition']),
            'ai-behavior-tree',
        )
        self.assertEqual(
            classify_behavior_item('rig', 'depot:2', ['workWorkspotTree.finalAnimsets[].rig']),
            'workspot-rig',
        )

    def test_classify_selector_bucket(self):
        self.assertEqual(
            classify_selector_bucket({'bindings': None}, {'tier': 'non-scene-or-other'}),
            'non-scene-or-other',
        )
        self.assertEqual(
            classify_selector_bucket({'bindings': [{}]}, {'tier': 'covered-control'}),
            'scene-mapped-covered',
        )
        self.assertEqual(
            classify_selector_bucket({'bindings': [{}]}, {'tier': 'cross-actor-direct'}),
            'scene-cross-actor-direct',
        )
        self.assertEqual(
            classify_selector_bucket({'bindings': [{}]}, {'tier': 'new-upstream-tier'}),
            'scene-unbucketed',
        )

    @unittest.skipUnless((PLAN / 'p5-analysis.json').is_file(), 'Requires planning/p5-analysis.json')
    def test_generated_p5_analysis_invariants(self):
        doc = json.loads((PLAN / 'p5-analysis.json').read_bytes())
        self.assertEqual(doc['schema'], 'edgedb.p5-analysis.2')
        self.assertEqual(doc['status'], 'complete-offline')
        b = doc['p5_2_behaviorSelection']
        e = doc['p5_3_effectBindings']
        s = doc['p5_4_selectorSeparation']
        self.assertEqual(b['totalResources'], 53)
        self.assertEqual(b['byKind'], {'behavior': 2, 'csv': 2, 'rig': 15, 'workspot': 34})
        self.assertTrue(all(x.get('kind') for x in b['items']))
        self.assertEqual(b['relatedMotionPairCount'], 0)
        combined_items = b['items'] + e['items']
        self.assertTrue(all(
            isinstance(value, int)
            for item in combined_items
            for value in item.get('relatedMotionPairs', [])
        ))
        self.assertTrue(all(item.get('relatedMotionPairs') for item in combined_items if 'relatedMotionPairs' in item))
        wrapper = b['wrapperSelection']
        self.assertEqual(wrapper['counts']['variables'], 300)
        self.assertEqual(wrapper['filteredWrapperVariables'], 300)
        self.assertEqual(wrapper['wrapperOverrideRows'], 436)
        self.assertEqual(len(wrapper['odaCase']['actions']), 3)
        self.assertEqual(wrapper['odaCase']['weightValuesObserved'], [0.0, 1.0])
        self.assertIn('OdaCybMalfunctionWrapper', wrapper['odaCase']['actions'][0]['values'])
        self.assertEqual(b['coverCase']['counts']['coverRows'], 114)
        self.assertEqual(b['coverCase']['counts']['primary'], 1966)
        self.assertEqual(b['coverCase']['counts']['exo'], 19)
        self.assertEqual(b['coverCase']['counts']['exoCoverRows'], 0)
        self.assertEqual(len(b['coverCase']['databases']), 2)
        self.assertEqual(len(b['coverCase']['combinations']), 4)
        self.assertEqual(b['alternatives']['pairsWithVaryingPriority'], 60)
        self.assertFalse(b['weightedChoiceEvidence']['probabilitiesDecoded'])
        self.assertFalse(b['weightedChoiceEvidence']['runtimeChoiceObserved'])
        self.assertEqual(e['totalEffects'], 23)
        self.assertEqual(e['byReview'], {'mixed': 9, 'priority': 14})
        self.assertEqual(e['kerenzikovVerifiedCount'], 9)
        self.assertEqual(e['nonKerenzikovPriorityCount'], 14)
        self.assertEqual(len(e['kerenzikov']['links']), 9)
        kerenzikov = [x for x in e['items'] if x['verifiedInP55']]
        self.assertTrue(all(x['review'] == 'mixed' for x in kerenzikov))
        self.assertTrue(all(x['eventLink'] and x['eventLink']['descriptorId'] for x in kerenzikov))
        self.assertEqual(e['kerenzikov']['soundLinks'], [])
        self.assertEqual(e['kerenzikov']['materialLinks'], [])
        self.assertEqual(e['indexEventTracks']['soundEvents'], 58)
        self.assertEqual(e['indexEventTracks']['soundFromEmitterEvents'], 2)
        self.assertEqual(len(e['indexEventTracks']['effectEvents']), 9)
        self.assertEqual(e['indexEventTracks']['effectEventNames'], {'fx': 1, 'land': 8})
        self.assertNotIn('descriptorId', e['indexEventTracks']['effectEvents'][0])
        self.assertEqual(set(s['buckets']), set(EXPECTED_SELECTOR_BUCKETS))
        self.assertNotIn('scene-unbucketed', s['buckets'])
        self.assertEqual(s['totalAnims'], 17520)
        self.assertEqual(sum(s['buckets'].values()), 17520)
        self.assertEqual(s['nonSceneIds'], 201)
        self.assertFalse(s['runtimeClaimsMade'])
        dims = s['dimensions']
        self.assertEqual(list(dims), [
            'bodyType', 'sceneSelection', 'controllerHost', 'rigSelection', 'activeSetState',
            'sceneOverrideAlternatives', 'facialAnimation', 'voiceSelection', 'lipsyncSelection',
        ])
        self.assertFalse(dims['bodyType']['explicitBodyTypeField'])
        self.assertEqual(dims['bodyType']['bodyTypeFieldsFound'], [])
        self.assertEqual(dims['facialAnimation']['noPeerEntries'], 17)
        self.assertEqual(len(dims['facialAnimation']['rows']), 2)
        self.assertEqual(dims['rigSelection']['facialPeerRigMatch'], {'true': 3, 'false': 718, 'none': 4})
        self.assertEqual(len(s['conflicts']), 6)
        self.assertTrue(all(c['fallbackAssumed'] is False for c in s['conflicts']))
        particle_conflict = next(c for c in s['conflicts'] if c['id'] == 'label-vs-particle-track')
        self.assertIs(particle_conflict['evidence']['particleTrackUsedBySelector'], False)
        self.assertEqual(particle_conflict['evidence']['freshDodgeAnalysesChecked'], 9)
        self.assertIn('planning/re-dodges.json', particle_conflict['evidence']['particleSelectorEvidence'])
        self.assertIn('ruid absent from selector step', particle_conflict['evidence']['particleSelectorEvidence'])
        self.assertEqual([c['id'] for c in s['caseReports']], [
            'vendor-kerenzikov-9', 'vendor-facial-2', 'vendor-cover-csv', 'oda-jumps',
            'selector-cross-actor', 'selector-direct-miss', 'selector-non-scene', 'motion-pair-event',
        ])
        self.assertTrue(all(c['runtimeObserved'] is False for c in s['caseReports']))
        self.assertTrue(all(c['noFallbackAssumed'] is True for c in s['caseReports']))
        self.assertTrue(all(c['evidence'] and c['unresolved'] for c in s['caseReports']))
        kerenzikov_case = next(c for c in s['caseReports'] if c['id'] == 'vendor-kerenzikov-9')
        self.assertEqual(len(kerenzikov_case['evidence']['descriptorIds']), 9)
        self.assertEqual(kerenzikov_case['evidence']['descriptorMatchesRuid'], [])
        self.assertEqual(kerenzikov_case['evidence']['comparisonRuid'], '2218675861028204544')
        self.assertTrue(kerenzikov_case['observed'][2].startswith('All 9 numbered descriptor IDs differ'))
        motion_case = next(c for c in s['caseReports'] if c['id'] == 'motion-pair-event')
        self.assertEqual(len(motion_case['evidence']['timeline']['events']), 5)
        self.assertIsNone(motion_case['evidence']['timeline']['frameRate'])
        self.assertTrue(all(isinstance(ev['startFrame'], (str, type(None))) for ev in motion_case['evidence']['timeline']['events']))


if __name__ == '__main__':
    unittest.main()
