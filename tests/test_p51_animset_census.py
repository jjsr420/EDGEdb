"""Tests for the full decoded P5.1 scene-referenced animset census."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
CENSUS = ROOT / 'planning' / 'p51-animset-census.json'
DOC = ROOT / 'docs' / 'P51_ANIMSET_CENSUS.md'


class P51AnimsetCensusTest(unittest.TestCase):
    @unittest.skipUnless(CENSUS.is_file(), 'Requires the P5.1 census')
    def test_generated_census_invariants(self):
        self.assertTrue(CENSUS.exists())
        self.assertTrue(DOC.exists())
        data = json.loads(CENSUS.read_bytes())
        self.assertEqual(data['schema'], 'edgedb.p51-animset-census.1')
        self.assertEqual(data['phase'], 'P5')
        self.assertEqual(data['package'], 'P5.1')
        self.assertEqual(data['catalog'], 'stock251')
        self.assertIs(data['runtimeClaimsMade'], False)
        c = data['counts']
        self.assertEqual(c['sets'], 3509)
        self.assertEqual(c['animationEntries'], 35605)
        self.assertEqual(c['distinctPairs'], 35604)
        self.assertEqual(c['duplicateAnimationNamePairs'], 1)
        self.assertEqual(c['events'], 86659)
        self.assertEqual(c['pairsWithEvents'], 14176)
        self.assertEqual(c['setsWithEvents'], 2163)
        self.assertEqual(c['distinctEventTypes'], 20)
        self.assertEqual(c['sceneEdgeRows'], 43801)
        self.assertEqual(c['namedSceneEdgeRows'], 43793)
        self.assertEqual(c['unnamedSceneEdgeRows'], 8)
        self.assertEqual(c['incomingHostEdgeRows'], 144486)
        p = data['population']
        self.assertEqual(p['namedScenes'], 8612)
        self.assertEqual(p['unnamedScenes'], 2)
        self.assertEqual(p['sceneReferencedAnimsKeys'], 20824)
        self.assertEqual(p['sceneReferencedExistingSets'], 3509)
        self.assertEqual(p['sceneReferencedMissingAnims'], 17315)
        self.assertEqual(p['allSceneReferencedAnimsKeys'], 20829)
        self.assertEqual(p['allSceneReferencedExistingSets'], 3509)
        self.assertEqual(p['allSceneReferencedMissingAnims'], 17320)
        self.assertEqual(p['unnamedSceneOnlyMissingAnims'], 5)
        self.assertEqual(p['allSceneEdgeRowsToExistingSets'], 43801)
        self.assertEqual(p['allDistinctScenesReferencingExistingSets'], 2940)
        self.assertEqual(len(data['sets']), c['sets'])
        self.assertEqual(len(data['pairs']), c['distinctPairs'])
        self.assertEqual(len(data['edges']), c['sceneEdgeRows'])
        self.assertEqual(sum(s['animationEntries'] for s in data['sets']), c['animationEntries'])
        self.assertEqual(sum(s['pairCount'] for s in data['sets']), c['distinctPairs'])
        self.assertEqual(sum(s['eventCount'] for s in data['sets']), c['events'])
        self.assertEqual(sum(s['sceneEdgeCount'] for s in data['sets']), c['sceneEdgeRows'])
        self.assertEqual(sum(p['eventCount'] for p in data['pairs']), c['events'])
        self.assertEqual(sum(len(p['events']) for p in data['pairs']), c['events'])
        self.assertTrue(all(len(p['events']) == p['eventCount'] for p in data['pairs']))
        event_keys = {'index', 'type', 'name', 'startFrame', 'durationFrames', 'chunk', 'offset'}
        self.assertTrue(all(set(ev) == event_keys for p in data['pairs'] for ev in p['events']))
        self.assertEqual({item['key'] for item in data['unnamedSceneOnlyMissing']}, {
            'depot:14761983234991713705', 'depot:17102715318123690933',
            'depot:4839765989632683228', 'depot:5197356229647646157',
            'depot:9089301440063578568',
        })
        self.assertTrue(all(item['edgeRows'] == 1 and len(item['sceneKeys']) == 1
                            for item in data['unnamedSceneOnlyMissing']))
        self.assertEqual(sum(n for _, n in data['eventTypes'].items()), c['events'])
        self.assertEqual(sum(data['incomingHostRootClasses'].values()), c['incomingHostEdgeRows'])
        self.assertEqual(data['incomingHostRootClasses']['scnSceneResource'], c['sceneEdgeRows'])
        self.assertNotIn('animAnimGraph', data['incomingHostRootClasses'])
        self.assertEqual(sum(1 for s in data['sets'] if s['rigKey']), c['setsWithRig'])
        doc_text = DOC.read_text(encoding='utf-8')
        self.assertIn('35,605', doc_text)
        self.assertIn('35,604', doc_text)
        self.assertIn('86,659', doc_text)
        self.assertIn('43,801', doc_text)
        self.assertIn('20,829', doc_text)
        self.assertIn('17,315', doc_text)
        self.assertIn('17,320', doc_text)

    @unittest.skipUnless(CENSUS.is_file() and (CENSUS.parent / 'p51-closure.json').is_file(),
                         'Requires the P5.1 census and closure')
    def test_generated_closure_matches_all_scene_census(self):
        census = json.loads(CENSUS.read_bytes())
        closure_path = ROOT / 'planning' / 'p51-closure.json'
        closure_doc = ROOT / 'docs' / 'P51_CLOSURE.md'
        self.assertTrue(closure_path.exists())
        self.assertTrue(closure_doc.exists())
        closure = json.loads(closure_path.read_bytes())
        c = census['counts']
        p = census['population']
        self.assertIs(closure['runtimeClaimsMade'], False)
        self.assertEqual(closure['population'], {
            'namedScenes': 8612,
            'sceneReferencedAnimsKeys': 20824,
            'existing': 3509,
            'missing': 17315,
        })
        self.assertEqual(closure['allScenes'], {
            'sceneKeys': 8614,
            'unnamedSceneCopies': 2,
            'sceneReferencedAnimsKeys': 20829,
            'existing': 3509,
            'missing': 17320,
            'namedMissing': 17315,
            'unnamedOnlyMissing': 5,
        })
        study = closure['census']
        self.assertEqual(study['sets'], c['sets'])
        self.assertEqual(study['sceneEdgeTotal'], c['sceneEdgeRows'])
        self.assertEqual(study['sceneRefTotal'], c['distinctSceneSetRefs'])
        self.assertEqual(study['sceneEdgeTotal'], 43801)
        self.assertEqual(study['sceneRefTotal'], 42464)
        absent = closure['absent']
        self.assertEqual(absent['keys'], p['allSceneReferencedMissingAnims'])
        self.assertEqual(absent['keys'], 17320)
        self.assertEqual(absent['namedKeys'], p['sceneReferencedMissingAnims'])
        self.assertEqual(absent['unnamedOnlyKeys'], p['unnamedSceneOnlyMissingAnims'])
        self.assertEqual(absent['unclassified'], 0)
        self.assertEqual(sum(absent['reviewDistribution'].values()), absent['keys'])
        self.assertEqual(sum(absent['kindDistribution'].values()), absent['keys'])
        self.assertEqual(sum(absent['lipsyncTwinCoverage'].values()), absent['keys'])
        closure_doc_text = closure_doc.read_text(encoding='utf-8')
        self.assertIn('17,320 keys across all scene copies', closure_doc_text)
        self.assertIn('All distinct scene keys', closure_doc_text)
        self.assertIn('43,801', closure_doc_text)


if __name__ == '__main__':
    unittest.main()
