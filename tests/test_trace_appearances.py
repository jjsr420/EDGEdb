"""Reconcile the saved stock 2.51 appearance field trace without opening the game."""
from hashlib import sha256
import json
from pathlib import Path
import unittest

from edgedb.appearances import classification_reason, reference_summary, select_keys

PLAN = Path(__file__).resolve().parents[1] / 'planning'
REPORT = PLAN / 'trace-appearances.json'


@unittest.skipUnless(REPORT.exists(), 'Requires generated appearance trace evidence')
class SavedAppearanceTrace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(REPORT.read_bytes())
        cls.rows = cls.data['byID']
        cls.counts = cls.data['counts']

    def test_receipt_population_and_sources(self):
        data, counts, rows = self.data, self.counts, self.rows
        self.assertEqual(data['schema'], 'edgedb.trace-appearances.1')
        self.assertEqual((data['catalog'], len(rows)), ('stock251', 30))
        for name, item in data['sources'].items():
            self.assertEqual(sha256((PLAN / item['file']).read_bytes()).hexdigest(), item['sha256'], name)
        fresh = json.loads((PLAN / 'fresh-imports.json').read_bytes())
        imports = json.loads((PLAN / 'classify-imports.json').read_bytes())
        for key in ('snapshot', 'generation', 'build'):
            self.assertEqual(data[key], fresh[key])
        missing = {x['key']: x for x in fresh['missing']}
        self.assertEqual(set(select_keys(missing, imports)), set(rows))
        self.assertTrue(all(missing[key]['kind'] == 'app' for key in rows))
        for key, row in rows.items():
            self.assertEqual((row['key'], row['path'], row['kind']), (key, missing[key]['path'], 'app'))
        self.assertEqual(counts['kinds'], {'app': 30})
        self.assertEqual(counts['classes'], {'menu-preset': 1, 'tweakdb-character': 3,
                                             'unreferenced': 24, 'world-sector': 2})
        self.assertEqual((counts['reachable'], counts['unreferenced']), (6, 24))
        self.assertEqual(counts['slots'], 556)
        self.assertEqual(counts['ownerKeys'], 534)
        self.assertEqual(counts['providerCopies'], 556)
        self.assertEqual(counts['physicalRows'], 556)
        self.assertEqual(counts['fieldBindings'], 915)
        self.assertEqual(counts['targetFields'], 893)
        self.assertEqual(counts['rootFlags'], {'4': 556})
        self.assertEqual(counts['ownerTypes'], {'entEntityTemplate': 532,
                                                'gameuiCharacterCustomizationPreset': 2})
        self.assertEqual((counts['appearanceEntries'], counts['matchingEntries'], counts['otherEntries'],
                          counts['otherSupplied']), (91927, 889, 91038, 91038))
        self.assertEqual((counts['allMatchingOwnerKeys'], counts['partialOwnerKeys'],
                          counts['noAppearanceOwnerKeys']), (33, 499, 2))
        self.assertEqual((counts['reachableOwnerKeys'], counts['incomingOwnerKeys'],
                          counts['tdbOwnerKeys'], counts['incomingEdges'],
                          counts['incomingUniqueEdges'], counts['tdbRefs']),
                         (499, 494, 5, 1871, 1276, 19))
        self.assertEqual((counts['tdbAppRefs'], counts['literalPathHits'], counts['settingsPathHits']),
                         (0, 0, 1))

    def test_per_id_reconciliation(self):
        for key, r in self.rows.items():
            with self.subTest(key=key):
                owners = r['owners']
                self.assertEqual(len(owners), r['ownerKeys'])
                self.assertEqual(len(r['witnesses']), r['fieldBindings'])
                self.assertEqual(sum(o['slots'] for o in owners), r['slots'])
                self.assertEqual(sum(o['providers'] for o in owners), r['providerCopies'])
                self.assertEqual(sum(len(o['targetFields']) for o in owners), r['targetFields'])
                self.assertEqual(sum(o['appearanceEntries'] for o in owners), r['appearanceEntries'])
                self.assertEqual(sum(o['matchingEntries'] for o in owners), r['matchingEntries'])
                self.assertEqual(sum(o['otherEntries'] for o in owners), r['otherEntries'])
                self.assertEqual(sum(o['incomingEdges'] for o in owners), r['incomingEdges'])
                self.assertEqual(sum(o['incomingUniqueEdges'] for o in owners), r['incomingUniqueEdges'])
                self.assertEqual(sum(len(o['tdbRefs']) for o in owners), r['tdbRefs'])
                self.assertEqual(sum(bool(o['incomingSources']) for o in owners), r['incomingOwnerKeys'])
                self.assertEqual(sum(bool(o['tdbRefs']) for o in owners), r['tdbOwnerKeys'])
                self.assertEqual(sum(o['reachable'] for o in owners), r['reachableOwnerKeys'])
                self.assertEqual(r['reachable'], r['cls'] != 'unreferenced')
                self.assertEqual(r['reachable'], r['reachableOwnerKeys'] > 0)
                self.assertTrue(all(w['flags'] == 4 for w in r['witnesses']))
                self.assertTrue(all(w['ownerPath'] for w in r['witnesses']))
                self.assertTrue(all(o['path'] for o in owners))
                self.assertEqual(r['matchingEntries'] + r['otherEntries'], r['appearanceEntries'])
                self.assertEqual(r['otherEntries'], r['otherSupplied'])
                self.assertEqual(r['allMatchingOwnerKeys'] + r['partialOwnerKeys'] +
                                 r['noAppearanceOwnerKeys'], r['ownerKeys'])
                kinds = {}
                for o in owners:
                    for kind, n in o['incomingKinds'].items():
                        kinds[kind] = kinds.get(kind, 0) + n
                self.assertEqual(kinds, r['incomingKinds'])

    def test_examples_and_reachability_split(self):
        scorpion = self.rows['depot:10238372031910139762']
        self.assertEqual((scorpion['cls'], scorpion['slots'], scorpion['ownerKeys'],
                          scorpion['fieldBindings'], scorpion['appearanceEntries'],
                          scorpion['matchingEntries'], scorpion['matchingIndices'],
                          scorpion['matchingNames']),
                         ('world-sector', 513, 491, 513, 88855, 491, [17],
                          ['ma_mq_001_01_scorpion_corpse']))
        self.assertEqual((scorpion['incomingOwnerKeys'], scorpion['incomingEdges'],
                          scorpion['incomingUniqueEdges']), (490, 1776, 1203))
        self.assertTrue(any(o['path'].endswith('ma_corpse_container_custom_scanning.ent') and
                            not o['reachable'] for o in scorpion['owners']))
        wa = self.rows['depot:11412616981788400391']
        self.assertEqual((wa['cls'], wa['ownerKeys'], wa['incomingOwnerKeys'], wa['incomingEdges'],
                          wa['incomingUniqueEdges'], wa['matchingIndices']),
                         ('world-sector', 2, 2, 93, 71, [78]))
        ma = self.rows['depot:13115559139177659881']
        self.assertEqual((ma['cls'], ma['ownerKeys'], ma['tdbOwnerKeys'], ma['tdbRefs'],
                          ma['reachableOwnerKeys']), ('tweakdb-character', 5, 2, 6, 2))
        preset = self.rows['depot:480426455955526164']
        self.assertEqual((preset['cls'], preset['ownerKeys'], preset['fieldBindings'],
                          preset['appearanceEntries'], preset['incomingOwnerKeys'],
                          preset['incomingKinds']),
                         ('menu-preset', 2, 4, 0, 2, {'inkgamesettings': 2}))
        self.assertEqual(preset['owners'][0]['incomingSources'][0]['path'],
                         'base\\gameplay\\gui\\cp_2077.inkgamesettings')
        unreferenced = [r for r in self.rows.values() if r['cls'] == 'unreferenced']
        self.assertEqual(len(unreferenced), 24)
        self.assertTrue(all(r['incomingEdges'] == 0 and r['tdbRefs'] == 0 and
                            r['reachableOwnerKeys'] == 0 for r in unreferenced))
        item = self.rows['depot:10412146473274249025']
        self.assertEqual((item['cls'], item['ownerKeys'], item['fieldBindings'],
                          item['appearanceEntries'], item['matchingEntries']),
                         ('unreferenced', 1, 6, 6, 6))
        literals = self.data['literals']
        self.assertEqual((literals['patternCount'], literals['pathHits']), (564, []))
        self.assertEqual(literals['settingsHits'], [
            {'file': 'bin/x64/Cyberpunk2077.exe', 'encoding': 'utf-8',
             'path': 'base\\gameplay\\gui\\cp_2077.inkgamesettings', 'offset': 72617800}])

    def test_reason_and_summary_wording(self):
        scorpion = self.rows['depot:10238372031910139762']
        reason = classification_reason(scorpion)
        self.assertIn('513 import slots across 491 owner templates (513 field bindings)', reason)
        self.assertIn('491 of 88,855 appearance entries in those templates target it', reason)
        self.assertIn('490 of 491 owner templates have incoming archive links from streaming sectors (1,776 edge rows)', reason)
        self.assertIn('The referencing owner and selected appearance must load for a request.', reason)
        self.assertIn('The active owner, runtime activation and visible outcome remain unverified.',
                      reference_summary(scorpion))
        preset = self.rows['depot:480426455955526164']
        reason = classification_reason(preset)
        self.assertIn('headGroups[].customization[].resource fields: 2 import slots across 2 presets (4 field bindings)', reason)
        self.assertIn('cp_2077.inkgamesettings reach 2 of 2 presets (2 edge rows)', reason)
        item = self.rows['depot:10412146473274249025']
        reason = classification_reason(item)
        self.assertIn('6 of 6 appearance entries in those templates target it', reason)
        self.assertIn('No stored archive edge or TweakDB record reaches those owner templates.', reason)
        self.assertIn('This is stored direct-field exposure only; owner loading and selected appearance remain unproven.', reason)
        self.assertIn('This is stored direct-field exposure only; runtime loading and visible outcome remain unverified.', reference_summary(item))
        legacy = next(r for r in self.rows.values() if r['cls'] == 'unreferenced' and 'to_be_removed' in r['path'])
        self.assertIn('Legacy appearance file under to_be_removed.', classification_reason(legacy))


if __name__ == '__main__':
    unittest.main()
