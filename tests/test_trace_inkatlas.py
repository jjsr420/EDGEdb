"""Reconcile the saved widget atlas trace without opening the game."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import unittest

from edgedb.inkatlas import classification_reason, reference_summary

PLAN = Path(__file__).resolve().parents[1] / 'planning'
REPORT = PLAN / 'trace-inkatlas.json'


@unittest.skipUnless(REPORT.exists(), 'Requires generated atlas trace evidence')
class SavedTrace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(REPORT.read_bytes())
        cls.rows = cls.data['byID']
        cls.counts = cls.data['counts']

    def test_receipt_and_population(self):
        data, rows = self.data, self.rows
        self.assertEqual(data['schema'], 'edgedb.trace-inkatlas.1')
        self.assertEqual((data['catalog'], len(rows)), ('stock251', 67))
        for name, item in data['sources'].items():
            self.assertEqual(sha256((PLAN / item['file']).read_bytes()).hexdigest(), item['sha256'], name)
        fresh = json.loads((PLAN / 'fresh-imports.json').read_bytes())
        imports = json.loads((PLAN / 'classify-imports.json').read_bytes())
        for key in ('snapshot', 'generation', 'build'):
            self.assertEqual(data[key], fresh[key])
        self.assertEqual(imports['byID'].keys() >= rows.keys(), True)
        atlases = {x['key']: x for x in fresh['missing'] if x['kind'] == 'inkatlas'}
        self.assertEqual(set(atlases), set(rows))
        for key, row in rows.items():
            self.assertEqual(row['key'], key)
            self.assertEqual(row['path'], atlases[key]['path'])

    def test_counts_reconcile_per_id(self):
        counts, rows = self.counts, self.rows
        self.assertEqual(counts['ids'], len(rows))
        self.assertEqual(counts['rootDependencySlots'], sum(r['rootSlots'] for r in rows.values()))
        self.assertEqual(counts['rootDependencySlots'], sum(len(r['root']) for r in rows.values()))
        self.assertEqual(counts['widgetLibraries'], len(self.data['owners']))
        self.assertEqual(counts['libraryItems'], sum(o['items'] for o in self.data['owners']))
        self.assertEqual(counts['libraryItemsWithPackageData'] + counts['libraryItemsWithoutPackageData'],
                         counts['libraryItems'])
        self.assertEqual(counts['libraryItemsWithoutPackageData'], 16)
        self.assertEqual(counts['authoredRefs'], sum(r['authoredRefs'] for r in rows.values()))
        self.assertEqual(counts['compiledRefs'], sum(r['compiledRefs'] for r in rows.values()))
        self.assertEqual(counts['authoredOnlyRefs'], sum(r['authoredOnlyRefs'] for r in rows.values()))
        self.assertEqual(counts['authoredRefs'], sum(len(r['authored']) for r in rows.values()))
        self.assertEqual(counts['compiledRefs'], sum(len(r['compiled']) for r in rows.values()))
        self.assertEqual(counts['authoredOnlyRefs'], sum(len(r['authoredOnly']) for r in rows.values()))
        self.assertEqual(counts['idsWithCompiledRefs'], sum(bool(r['compiledRefs']) for r in rows.values()))
        self.assertEqual(counts['idsAuthoredOnly'], sum(r['cls'] == 'authored-only' for r in rows.values()))
        self.assertEqual(counts['idsWithAuthoredOnlyRefs'], sum(bool(r['authoredOnlyRefs']) for r in rows.values()))
        self.assertEqual(counts['rootFlags'], {'4': counts['rootDependencySlots']})
        self.assertEqual(counts['rootDependencySlots'], 196)
        self.assertEqual(counts['authoredRefs'], 667)
        self.assertEqual(counts['compiledRefs'], 512)
        self.assertEqual(counts['authoredOnlyRefs'], 155)

    def test_reference_witnesses(self):
        rows = self.rows
        for key, r in rows.items():
            with self.subTest(key=key):
                self.assertEqual(r['cls'], 'dual' if r['compiledRefs'] else 'authored-only')
                self.assertEqual(r['authoredRefs'], len(r['authored']))
                self.assertEqual(r['compiledRefs'], len(r['compiled']))
                self.assertEqual(r['authoredOnlyRefs'], len(r['authoredOnly']))
                self.assertEqual(r['ownerCount'], len(r['owners']))
                self.assertEqual(r['rootSlots'], len(r['root']))
                self.assertEqual(r['fields'], ['textureAtlas'])
                self.assertEqual(Counter(w['widgetType'] for w in r['authored']),
                                 Counter(r['widgetTypes']))
                self.assertEqual(Counter(w['widgetType'] for w in r['compiled']),
                                 Counter(r['compiledWidgetTypes']))
                self.assertEqual({w['owner'] for w in r['root']}, {o['key'] for o in r['owners']})
                self.assertTrue(all(w['field'] == 'textureAtlas' and w['type'] == 'raRef:inkTextureAtlas'
                                    for w in r['authored'] + r['compiled']))
                self.assertTrue(all(w['field'].startswith('externalDependenciesForInternalItems[') and
                                    w['flags'] == 4 for w in r['root']))
                self.assertTrue(all(w['owner'] in {o['key'] for o in r['owners']} for w in r['root']))
                self.assertTrue(all(w in r['authored'] for w in r['authoredOnly']))
        self.assertEqual(self.counts['authoredWidgetTypes'],
                         {'inkImageWidget': 650, 'inkLinePatternWidget': 16, 'inkMaskWidget': 1})
        self.assertEqual(self.counts['compiledWidgetTypes'],
                         {'inkImageWidget': 495, 'inkLinePatternWidget': 16, 'inkMaskWidget': 1})
        authored_only = {k for k, r in rows.items() if r['cls'] == 'authored-only'}
        self.assertEqual(authored_only, {
            'depot:12174221568656759028', 'depot:12394874706962563766',
            'depot:13653973444725102524', 'depot:14511503222836033658',
            'depot:2740412866640637173', 'depot:3427764469561510608'})
        self.assertEqual(rows['depot:4960728640264828822']['authoredOnlyRefs'], 1)
        self.assertEqual(rows['depot:13653973444725102524']['authoredRefs'], 93)
        self.assertEqual(rows['depot:14511503222836033658']['authoredRefs'], 57)

    def test_reason_and_summary_wording(self):
        thrton = self.rows['depot:4960728640264828822']
        reason = classification_reason(thrton)
        self.assertIn('7 authored and 6 compiled references with equal per-item counts for every item with a compiled buffer', reason)
        self.assertIn('1 authored reference occurs in 1 item without a compiled packageData buffer.', reason)
        self.assertNotIn('reference use', reason)
        summary = reference_summary(thrton)
        self.assertEqual(summary, reference_summary(thrton))
        self.assertIn('The active screen, runtime activation and visible outcome remain unverified.', summary)
        self.assertIn('equal per-item counts for every item with a compiled buffer', summary)
        single = self.rows['depot:12174221568656759028']
        self.assertIn('1 authored reference across 1 item in 1 widget library.', classification_reason(single))
        self.assertIn('The referencing item has no compiled packageData buffer.', classification_reason(single))
        self.assertIn('The referencing items have no compiled packageData buffer.',
                      classification_reason(self.rows['depot:13653973444725102524']))


if __name__ == '__main__':
    unittest.main()
