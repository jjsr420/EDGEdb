"""Unit tests for edgedb.remaining_traces and planning/trace-remaining.json."""
import json
from pathlib import Path
import unittest

from edgedb.remaining_traces import classify_referenced_resource, referenced_reason

PLAN = Path(__file__).resolve().parents[1] / 'planning'


class RemainingTracesTest(unittest.TestCase):
    def test_classify_referenced_resource(self):
        self.assertEqual(
            classify_referenced_resource('app', r'base\characters\appearances\to_be_removed\x.app', ['entEntityTemplate.appearances[].appearanceResource']),
            'referenced-app-legacy',
        )
        self.assertEqual(
            classify_referenced_resource('app', r'base\characters\appearances\x.app', ['gameuiCharacterCustomizationPreset.headGroups[].customization[].resource']),
            'referenced-app-preset',
        )
        self.assertEqual(
            classify_referenced_resource('scene', r'ep1\openworld\x.scene', ['scnInterestingConversationData.sceneFilename']),
            'referenced-scene-conversation',
        )
        self.assertEqual(
            classify_referenced_resource('json', r'base\localization\en_db\stringidvariantlengthsreport.json', []),
            'untraced-loc-length-report',
        )
        self.assertEqual(
            classify_referenced_resource('w2mesh', r'test\level_design\a.w2mesh', ['entEntityTemplate.resolvedDependencies[]']),
            'legacy-entity-dep',
        )
        self.assertEqual(
            classify_referenced_resource('streamingworld', r'_compiled\default\.streamingworld', ['gsmGameDefinition.streamingWorld']),
            'empty-streaming-world',
        )
        msg = referenced_reason('streamingworld', 'empty-streaming-world', r'_compiled\default\.streamingworld', 25, 25, ['gsmGameDefinition.streamingWorld'], [])
        self.assertIn('empty world stem', msg)
        self.assertIn('25', msg)

    def test_reason_separates_field_bindings_slots_and_owners(self):
        msg = referenced_reason(
            'app', 'referenced-app-entity', r'base\characters\appearances\x.app',
            513, 491, ['entEntityTemplate.appearances[].appearanceResource'],
            ['game', 'sector', 'world'], import_slots=513,
        )
        self.assertIn('513 field bindings', msg)
        self.assertIn('513 import slots', msg)
        self.assertIn('491 host owners', msg)
        self.assertIn('Reachability groups: game, sector, world.', msg)
        legacy = referenced_reason(
            'app', 'referenced-app-legacy', r'base\characters\appearances\to_be_removed\x.app',
            2, 1, ['entEntityTemplate.appearances[].appearanceResource'], [], import_slots=1,
        )
        self.assertIn('Legacy appearance file under to_be_removed', legacy)
        self.assertIn('2 field bindings', legacy)
        self.assertIn('1 import slot across 1 host owner', legacy)
        self.assertIn('No quest/world reachability group is linked.', legacy)

    @unittest.skipUnless((PLAN / 'trace-remaining.json').is_file(), 'Requires planning/trace-remaining.json')
    def test_generated_remaining_invariants(self):
        doc = json.loads((PLAN / 'trace-remaining.json').read_bytes())
        c = doc['counts']
        self.assertEqual(c['totalResources'], 165)
        self.assertEqual(c['totalRecords'], 5)
        self.assertEqual(c['total'], 170)
        self.assertEqual(c['referencedResources'], 116)
        self.assertEqual(c['unownedResources'], 49)
        self.assertEqual(c['orphanRecords'], 5)
        self.assertEqual(c['stillUnexplained'], 54)
        self.assertEqual(len(doc['byID']), 165)
        self.assertEqual(len(doc['recordsByID']), 5)
        self.assertEqual(
            sum(1 for r in doc['byID'].values() if r['hasReference']),
            116,
        )
        self.assertEqual(
            sum(1 for r in doc['byID'].values() if r['status'] == 'unowned-confirmed'),
            48,
        )
        self.assertEqual(
            sum(1 for r in doc['byID'].values() if r['status'] == 'unselected-confirmed'),
            1,
        )
        apps = [r for r in doc['byID'].values() if r['kind'] == 'app']
        self.assertEqual(len(apps), 30)
        self.assertEqual(
            {r['cls'] for r in apps},
            {'referenced-app-legacy', 'referenced-app-preset', 'referenced-app-entity'},
        )
        self.assertTrue(all(r['hostCount'] <= r['importSlots'] for r in doc['byID'].values() if r['hasReference']))
        scorpion = doc['byID']['depot:10238372031910139762']
        self.assertEqual((scorpion['bindings'], scorpion['importSlots'], scorpion['hostCount']), (513, 513, 491))
        self.assertIn('491 host owners', scorpion['reason'])
        self.assertTrue(all(r['reason'].strip() for r in doc['byID'].values()))
        self.assertTrue(all(r['reason'].strip() for r in doc['recordsByID'].values()))


if __name__ == '__main__':
    unittest.main()
