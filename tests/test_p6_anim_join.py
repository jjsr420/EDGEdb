"""Tests for the complete P5 x P6 scene -> animation event join."""
import copy
import json
from pathlib import Path
import unittest

from edgedb.p5_recovery import EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES
from edgedb.p6_anim_join import REQUIRED_SEAM_CHECKS, validate_seam

ROOT = Path(__file__).resolve().parents[1]
JOIN = ROOT / 'planning' / 'p6-anim-join.json'
DOC = ROOT / 'docs' / 'P6_ANIM_JOIN.md'


class P6AnimJoinTest(unittest.TestCase):
    @unittest.skipUnless(JOIN.is_file(), 'Requires planning/p6-anim-join.json')
    def test_generated_join_invariants(self):
        self.assertTrue(JOIN.exists())
        self.assertTrue(DOC.exists())
        data = json.loads(JOIN.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['package'], 'P5xP6-anim-join')
        self.assertFalse(data['runtimeClaimsMade'])
        c = data['counts']
        self.assertEqual(c['edges'], 43801)
        self.assertEqual(c['distinctScenes'], 2940)
        self.assertEqual(c['scenesWithQuestCallers'], 1218)
        self.assertEqual(c['distinctAnimsets'], 3509)
        self.assertEqual(c['totalP5Animsets'], 3509)
        self.assertEqual(c['matchedPairs'], 35604)
        self.assertEqual(c['totalP5Pairs'], 35604)
        self.assertEqual(c['matchedEvents'], 86659)
        self.assertEqual(c['totalP5Events'], 86659)
        self.assertEqual(c['distinctEventTypes'], 20)
        doc_text = DOC.read_text(encoding='utf-8')
        self.assertIn('3,509 of 3,509', doc_text)
        self.assertIn('35,604 of 35,604', doc_text)
        self.assertIn('86,659 of 86,659', doc_text)
        self.assertEqual(len(data['edges']), c['edges'])
        self.assertEqual(len(data['animsets']), c['distinctAnimsets'])
        self.assertEqual(len(data['pairs']), c['matchedPairs'])
        self.assertEqual(sum(p['eventCount'] for p in data['pairs']), c['matchedEvents'])
        self.assertEqual(sum(len(p['events']) for p in data['pairs']), c['matchedEvents'])
        self.assertTrue(all('derivedFps' in p and len(p['events']) == p['eventCount']
                            for p in data['pairs']))
        event_keys = {'index', 'type', 'name', 'startFrame', 'durationFrames', 'chunk', 'offset'}
        self.assertTrue(all(set(ev) == event_keys for p in data['pairs'] for ev in p['events']))
        animsets = {a['animsetKey']: a for a in data['animsets']}
        self.assertTrue(all(e['pairCount'] == animsets[e['animsetKey']]['pairCount']
                            and e['eventCount'] == animsets[e['animsetKey']]['eventCount']
                            for e in data['edges']))
        self.assertTrue(any(pair['events'][0]['type'] and pair['events'][0]['chunk']
                            for pair in data['pairs'] if pair['events']))
        self.assertEqual(sum(v for _, v in data['eventTypes']), c['matchedEvents'])
        self.assertEqual(sum(a['sceneEdgeCount'] for a in data['animsets']), c['edges'])
        self.assertEqual(sum(a['pairCount'] for a in data['animsets']), c['matchedPairs'])
        self.assertEqual(sum(a['eventCount'] for a in data['animsets']), c['matchedEvents'])

    @unittest.skipUnless(JOIN.is_file(), 'Requires planning/p6-anim-join.json')
    def test_seam_block_and_checks(self):
        data = json.loads(JOIN.read_bytes())
        seam = data['seam']
        self.assertEqual(seam['schema'], 'edgedb.seam.1')
        self.assertIs(seam['joinComplete'], True)
        self.assertIs(seam['runtimeClaimsMade'], False)
        self.assertIs(seam['allChecksPassed'], True)
        self.assertEqual(seam['directCounts'], {
            'sceneImportEdges': 43801,
            'distinctScenes': 2940,
            'scenesWithQuestCallers': 1218,
            'animsets': 3509,
            'totalAnimsets': 3509,
            'pairs': 35604,
            'totalPairs': 35604,
            'events': 86659,
            'totalEvents': 86659,
        })
        self.assertEqual(seam['remaining'], {'animsets': 0, 'pairs': 0, 'events': 0})
        self.assertEqual(seam['indirectJoin'], {
            'route': 'scene -> workspot -> anims (generic imports; no typed animset field on workWorkspotResource)',
            'study': 'planning/p6-indirect-reach.json',
            'newSetKey': 'depot:8239717494808580561',
            'newSetName': 'base\\animations\\vehicle\\special\\v_militech_wyvern\\av_militech_wyvern.anims',
            'indexedSets': 30,
            'indirectReachableSets': 5,
            'newSetsVsDirect': 1,
            'newPairs': 4,
            'newEvents': 8,
            'combinedSets': 6,
            'combinedPairs': 84,
            'combinedEvents': 601,
            'remainingSets': 24,
            'remainingPairs': 538,
            'remainingEvents': 3351,
        })
        self.assertEqual(seam['incomingHostRootClasses'], {
            'workWorkspotResource': 50846,
            'scnSceneResource': 43801,
            'entEntityTemplate': 41520,
            'appearanceAppearanceResource': 7829,
            'worldStreamingSectorInplaceContent': 206,
            'worldCookedPrefabData': 205,
            'animAnimSetupResource': 68,
            'gameSmartObjectResource': 11,
        })
        self.assertNotIn('animAnimGraph', seam['incomingHostRootClasses'])
        self.assertEqual([chk['name'] for chk in seam['checks']], list(REQUIRED_SEAM_CHECKS))
        for chk in seam['checks']:
            self.assertIs(chk['passed'], True, chk['name'])
            self.assertTrue(chk['summary'])
        items = {item['id']: item for item in seam['openItems']}
        self.assertEqual(set(items), set())
        closed = {item['id']: item for item in seam['closedItems']}
        self.assertEqual(set(closed), {
            'P5.1-graph-ownership', 'P5.1-animset-population-coverage',
            'P5.1-scene-anims-absent-in-stock', 'P6-indirect-scene-reachability'})
        population = closed['P5.1-animset-population-coverage']
        self.assertEqual(population['phase'], 'P5')
        self.assertEqual(population['scope'], 'P5.1')
        self.assertEqual(population['status'], 'closed')
        self.assertEqual(population['state'], 'population-census')
        self.assertIs(population['runtimeClaimsMade'], False)
        pop = seam['population']
        self.assertEqual(population['evidence']['population'], pop)
        self.assertEqual(pop['namedScenes'], 8612)
        self.assertEqual(pop['unnamedScenes'], 2)
        self.assertEqual(pop['sceneReferencedAnimsKeys'], 20824)
        self.assertEqual(pop['sceneReferencedExistingSets'], 3509)
        self.assertEqual(pop['sceneReferencedMissingAnims'], 17315)
        self.assertEqual(pop['allSceneReferencedAnimsKeys'], 20829)
        self.assertEqual(pop['allSceneReferencedExistingSets'], 3509)
        self.assertEqual(pop['allSceneReferencedMissingAnims'], 17320)
        self.assertEqual(pop['unnamedSceneOnlyMissingAnims'], 5)
        self.assertEqual(pop['allSceneEdgeRowsToExistingSets'], 43801)
        self.assertEqual(pop['unnamedSceneEdgeRowsToExistingSets'], 8)
        cc = population['evidence']['censusCounts']
        self.assertEqual(cc['sets'], 3509)
        self.assertEqual(cc['animationEntries'], 35605)
        self.assertEqual(cc['distinctPairs'], 35604)
        self.assertEqual(cc['events'], 86659)
        self.assertEqual(cc['sceneEdgeRows'], 43801)
        self.assertEqual(cc['namedSceneEdgeRows'], 43793)
        self.assertEqual(cc['incomingHostEdgeRows'], 144486)
        self.assertEqual(population['evidence']['remaining'], {'animsets': 0, 'pairs': 0, 'events': 0})
        absent = closed['P5.1-scene-anims-absent-in-stock']
        self.assertEqual(absent['phase'], 'P5')
        self.assertEqual(absent['scope'], 'P5.1')
        self.assertEqual(absent['status'], 'closed')
        self.assertEqual(absent['state'], 'absent-characterized')
        self.assertIs(absent['runtimeClaimsMade'], False)
        self.assertEqual(absent['evidence']['population'], pop)
        self.assertEqual(absent['evidence']['missingSharePct'], 83.2)
        self.assertEqual(absent['evidence']['namedMissingSharePct'], 83.1)
        self.assertEqual(absent['evidence']['absentCharacterization']['keys'], 17320)
        self.assertEqual(absent['evidence']['absentCharacterization']['namedKeys'], 17315)
        self.assertEqual(absent['evidence']['absentCharacterization']['unnamedOnlyKeys'], 5)
        self.assertEqual(absent['evidence']['absentCharacterization']['reviewDistribution'],
                         {'priority': 9819, 'explained': 4141, 'mixed': 3360})
        self.assertEqual(absent['evidence']['absentCharacterization']['unclassified'], 0)
        self.assertEqual({item['key'] for item in absent['evidence']['unnamedSceneOnlyMissing']}, {
            'depot:14761983234991713705', 'depot:17102715318123690933',
            'depot:4839765989632683228', 'depot:5197356229647646157',
            'depot:9089301440063578568',
        })
        graph = closed['P5.1-graph-ownership']
        self.assertEqual(graph['phase'], 'P5')
        self.assertEqual(graph['scope'], 'P5.1')
        self.assertEqual(graph['status'], 'closed')
        self.assertEqual(graph['state'], 'mis-scoped')
        self.assertIs(graph['runtimeClaimsMade'], False)
        self.assertIs(graph['evidence']['animGraphHasAnimSetProperty'], False)
        self.assertIs(graph['evidence']['propertyPathExists'], False)
        self.assertEqual(graph['evidence']['animSetTypedProperties'], 21)
        self.assertEqual(graph['evidence']['animSetTypedClasses'], 20)
        self.assertEqual(graph['evidence']['animGraphReachableClasses'], 47)
        self.assertEqual(graph['evidence']['animGraphCopies'], 533)
        self.assertEqual(graph['evidence']['animGraphCopiesWithZeroImports'], 483)
        self.assertEqual(graph['evidence']['animGraphCopiesWithImports'], 50)
        self.assertEqual(graph['evidence']['animGraphImportsTotal'], 114)
        self.assertEqual(graph['evidence']['directAnimGraphHostCount'], 0)
        self.assertEqual(graph['evidence']['schemaSource'], '.local/types/types.sqlite')
        self.assertEqual(graph['evidence']['schemaProof']['animGraphReachableClasses'], 47)
        self.assertEqual(
            graph['evidence']['schemaProof']['animGraphReachableClassNames'],
            list(EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES),
        )
        self.assertIn('ECookingPlatform', graph['evidence']['schemaProof']['animGraphReachableClassNames'])
        self.assertIn('including inherited properties via type_defs.parent', graph['evidence']['schemaProof']['note'])
        self.assertEqual(graph['evidence']['schemaProof']['propertyPathExists'], False)
        self.assertEqual(graph['evidence']['graphOwnershipField']['status'], 'not-applicable')
        self.assertIn('P5.1-graph-ownership', graph['evidence']['p5MotionIndexClosedItems'])
        indirect = closed['P6-indirect-scene-reachability']
        self.assertEqual(indirect['phase'], 'P6')
        self.assertEqual(indirect['scope'], 'P6.2')
        self.assertEqual(indirect['status'], 'closed')
        self.assertEqual(indirect['state'], 'indirect-route-run')
        self.assertIs(indirect['runtimeClaimsMade'], False)
        self.assertEqual(indirect['evidence']['remaining'], {'animsets': 0, 'pairs': 0, 'events': 0})
        self.assertEqual(indirect['evidence']['indirectNewSetKey'], 'depot:8239717494808580561')
        self.assertEqual(indirect['evidence']['indirectJoin']['newSetsVsDirect'], 1)
        self.assertEqual(indirect['evidence']['indirectJoin']['combinedSets'], 6)
        self.assertEqual(indirect['evidence']['indirectJoin']['combinedPairs'], 84)
        self.assertEqual(indirect['evidence']['indirectJoin']['combinedEvents'], 601)
        self.assertEqual(indirect['evidence']['indirectJoin']['remainingSets'], 24)
        self.assertEqual(indirect['evidence']['indirectJoin']['remainingPairs'], 538)
        self.assertEqual(indirect['evidence']['indirectJoin']['remainingEvents'], 3351)
        doc_text = DOC.read_text(encoding='utf-8')
        self.assertIn('joinComplete = true', doc_text)
        self.assertIn('17,320 of 20,829', doc_text)
        self.assertIn('17,315 of 20,824', doc_text)
        self.assertIn('5 unnamed-scene-only', doc_text)
        self.assertIn('### Closed Items', doc_text)
        self.assertIn('P5.1-graph-ownership', doc_text)
        self.assertIn('P5.1-animset-population-coverage', doc_text)
        self.assertIn('P5.1-scene-anims-absent-in-stock', doc_text)
        self.assertIn('P6-indirect-scene-reachability', doc_text)
        self.assertIn('Seam Checks', doc_text)
        self.assertNotIn('Deferred', doc_text)

    @unittest.skipUnless(JOIN.is_file() and (JOIN.parent / 'p51-animset-census.json').is_file(),
                         'Requires the P6 join and P5.1 census')
    def test_join_pairs_match_census_rows(self):
        census = json.loads((ROOT / 'planning' / 'p51-animset-census.json').read_bytes())
        data = json.loads(JOIN.read_bytes())
        census_pairs = {p['pair']: p for p in census['pairs']}
        self.assertEqual(len(data['pairs']), len(census_pairs))
        for pair in data['pairs']:
            source = census_pairs[pair['pair']]
            self.assertEqual(pair['events'], source['events'])
            for field in ('animsetKey', 'animsetName', 'animation', 'duration', 'entryCount', 'eventCount'):
                self.assertEqual(pair[field], source[field])
        self.assertEqual(data['eventTypes'], [[k, v] for k, v in census['eventTypes'].items()])

    @unittest.skipUnless(JOIN.is_file(), 'Requires planning/p6-anim-join.json')
    def test_validate_seam_rejects_population_and_event_drift(self):
        data = json.loads(JOIN.read_bytes())
        mutated = copy.deepcopy(data)
        mutated['seam']['population']['allSceneReferencedMissingAnims'] = 17315
        with self.assertRaises(ValueError):
            validate_seam(mutated)
        del mutated
        mutated = copy.deepcopy(data)
        pair = next(p for p in mutated['pairs'] if p['events'])
        pair['events'] = []
        pair['eventCount'] = 0
        with self.assertRaises(ValueError):
            validate_seam(mutated)
        del mutated
        mutated = copy.deepcopy(data)
        pair = next(p for p in mutated['pairs'] if p['events'])
        pair['events'][0]['type'] = ''
        with self.assertRaises(ValueError):
            validate_seam(mutated)

    @unittest.skipUnless(JOIN.is_file(), 'Requires planning/p6-anim-join.json')
    def test_validate_seam_rejects_false_completion_claims(self):
        data = json.loads(JOIN.read_bytes())
        validate_seam(copy.deepcopy(data))

        cases = []
        mutated = copy.deepcopy(data)
        mutated['seam']['joinComplete'] = False
        cases.append(('joinComplete=false', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['runtimeClaimsMade'] = True
        cases.append(('seam runtime claim', mutated))
        mutated = copy.deepcopy(data)
        mutated['runtimeClaimsMade'] = True
        cases.append(('report runtime claim', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['remaining']['pairs'] = 1
        cases.append(('nonzero remaining pairs', mutated))
        mutated = copy.deepcopy(data)
        mutated['counts']['totalP5Pairs'] = 35605
        mutated['seam']['remaining']['pairs'] = 1
        cases.append(('remaining mismatch against totals', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['directCounts']['events'] = 594
        cases.append(('direct count drift', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['closedItems'] = [item for item in mutated['seam']['closedItems'] if item['phase'] != 'P6']
        cases.append(('missing P6 closed item', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['closedItems'] = [
            item for item in mutated['seam']['closedItems']
            if item['id'] != 'P5.1-scene-anims-absent-in-stock'
        ]
        cases.append(('missing absent-targets closed item', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['closedItems'][0]['status'] = 'open'
        cases.append(('closed item reopened', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['closedItems'][0]['state'] = 'not-decoded'
        cases.append(('closed item wrong state', mutated))
        mutated = copy.deepcopy(data)
        names = mutated['seam']['closedItems'][0]['evidence']['schemaProof']['animGraphReachableClassNames']
        names[names.index('ECookingPlatform')] = 'FakeClass'
        cases.append(('schemaProof reachable class membership drift', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['closedItems'][0]['evidence']['schemaProof']['animGraphReachableClassNames'].pop()
        cases.append(('schemaProof reachable class count drift', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['closedItems'][0]['evidence']['schemaProof']['propertyPathExists'] = True
        cases.append(('schemaProof property path drift', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['closedItems'][0]['evidence']['schemaProof']['note'] = 'Traversal: BFS without inherited properties.'
        cases.append(('schemaProof traversal rule drift', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['closedItems'][0]['evidence']['animSetTypedProperties'] = 22
        cases.append(('closed evidence mirror drift', mutated))
        mutated = copy.deepcopy(data)
        del mutated['seam']['closedItems'][0]['evidence']['schemaProof']
        cases.append(('schemaProof missing', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['closedItems'][0].pop('evidence')
        cases.append(('closed item missing evidence', mutated))
        mutated = copy.deepcopy(data)
        extra_closed = copy.deepcopy(mutated['seam']['closedItems'][0])
        extra_closed['id'] = 'P5.1-extra-closed'
        mutated['seam']['closedItems'].append(extra_closed)
        cases.append(('extra closed item', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam'].pop('closedItems')
        cases.append(('missing closed items', mutated))
        mutated = copy.deepcopy(data)
        fake_open = copy.deepcopy(mutated['seam']['closedItems'][0])
        fake_open.update({'id': 'P9-fake', 'status': 'open', 'state': 'unknown'})
        mutated['seam']['openItems'] = [fake_open]
        cases.append(('unexpected open item', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['checks'][0]['passed'] = False
        cases.append(('failed seam check', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['checks'] = mutated['seam']['checks'][:-1]
        cases.append(('missing seam check', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['checks'][0]['summary'] = ''
        cases.append(('seam check missing summary', mutated))
        mutated = copy.deepcopy(data)
        extra = copy.deepcopy(mutated['seam']['checks'][0])
        extra['name'] = 'extraCheck'
        mutated['seam']['checks'].append(extra)
        cases.append(('extra seam check', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['allChecksPassed'] = False
        cases.append(('allChecksPassed false', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam'].pop('indirectJoin')
        cases.append(('missing indirectJoin', mutated))
        mutated = copy.deepcopy(data)
        mutated['seam']['indirectJoin']['newEvents'] = 9
        cases.append(('indirectJoin drift', mutated))
        mutated = copy.deepcopy(data)
        del mutated['seam']
        cases.append(('missing seam', mutated))
        for label, candidate in cases:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    validate_seam(candidate)

    def test_canonical_status_docs_record_closed_seam_items(self):
        docs = [
            ROOT / 'ROADMAP.md',
            ROOT / 'HANDOFF.md',
            ROOT / 'CHECKPOINT.md',
            ROOT / 'PROJECT_STATUS.md',
            ROOT / 'REPORT.html',
            ROOT / 'docs' / 'REPAIRS.md',
            ROOT / 'docs' / 'P5_EXIT.md',
            ROOT / 'docs' / 'P6_EXIT.md',
            ROOT / 'docs' / 'P6_ANIM_JOIN.md',
            ROOT / 'docs' / 'P7_KICKOFF.md',
        ]
        for path in docs:
            with self.subTest(path=path.name):
                text = path.read_text(encoding='utf-8')
                self.assertIn('P5.1-graph-ownership', text)
                self.assertIn('P5.1-animset-population-coverage', text)
                self.assertIn('P5.1-scene-anims-absent-in-stock', text)
                self.assertIn('P6-indirect-scene-reachability', text)
                self.assertIn('joinComplete', text)
                if path.name != 'REPORT.html':
                    self.assertNotIn('Deferred P5×P6 seam follow-up', text)
                    self.assertNotIn('Deferred Upstream Note', text)


if __name__ == '__main__':
    unittest.main()
