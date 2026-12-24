"""Reconcile the saved widget dependency trace without opening the game."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import unittest

from edgedb.widgetdeps import classification_reason, reference_summary, select_keys

PLAN = Path(__file__).resolve().parents[1] / 'planning'
REPORT = PLAN / 'trace-widgetdeps.json'


@unittest.skipUnless(REPORT.exists(), 'Requires generated widget dependency trace evidence')
class SavedTrace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(REPORT.read_bytes())
        cls.rows = cls.data['byID']
        cls.counts = cls.data['counts']

    def test_receipt_and_population(self):
        data, counts, rows = self.data, self.counts, self.rows
        self.assertEqual(data['schema'], 'edgedb.trace-widgetdeps.1')
        self.assertEqual((data['catalog'], len(rows)), ('stock251', 37))
        for name, item in data['sources'].items():
            self.assertEqual(sha256((PLAN / item['file']).read_bytes()).hexdigest(), item['sha256'], name)
        fresh = json.loads((PLAN / 'fresh-imports.json').read_bytes())
        imports = json.loads((PLAN / 'classify-imports.json').read_bytes())
        for key in ('snapshot', 'generation', 'build'):
            self.assertEqual(data[key], fresh[key])
        missing = {x['key']: x for x in fresh['missing']}
        self.assertEqual(set(select_keys(missing, imports)), set(rows))
        self.assertTrue(set(rows) <= set(missing))
        self.assertTrue(all(missing[key]['kind'] != 'inkatlas' for key in rows))
        for key, row in rows.items():
            self.assertEqual(row['key'], key)
            self.assertEqual(row['path'], missing[key]['path'])
            self.assertEqual(row['kind'], missing[key]['kind'])
        self.assertEqual(counts['kinds'], {'bk2': 26, 'inkanim': 1, 'inkshapecollection': 3,
                                           'inkstyle': 6, 'tooltipslibrary_4k': 1})

    def test_counts_reconcile_per_id(self):
        counts, rows, data = self.counts, self.rows, self.data
        self.assertEqual(counts['ids'], len(rows))
        self.assertEqual(counts['rootOwners'], len(data['owners']))
        self.assertEqual(counts['widgetLibraries'] + counts['animationRoots'], counts['rootOwners'])
        self.assertEqual(counts['widgetLibraries'], 80)
        self.assertEqual(counts['animationRoots'], 1)
        self.assertEqual(counts['rootSlots'], sum(r['rootSlots'] for r in rows.values()))
        self.assertEqual(counts['rootBindings'], sum(r['rootBindings'] for r in rows.values()))
        self.assertEqual(counts['rootBindings'], sum(len(r['root']) for r in rows.values()))
        self.assertEqual(counts['rootSlots'], sum(o['rootSlots'] for o in data['owners']))
        self.assertEqual(counts['rootBindings'], sum(o['rootBindings'] for o in data['owners']))
        self.assertEqual(counts['rootExternalRefs'], sum(r['rootExternalRefs'] for r in rows.values()))
        self.assertEqual(counts['rootTypedRefs'], sum(r['rootTypedRefs'] for r in rows.values()))
        self.assertEqual(counts['rootExternalRefs'] + counts['rootTypedRefs'], counts['rootBindings'])
        self.assertEqual(counts['rootExternalRefs'], 90)
        self.assertEqual(counts['rootTypedRefs'], 6)
        self.assertEqual(counts['rootFlags'], {'4': 95})
        self.assertEqual(counts['libraryItems'], sum(o['items'] for o in data['owners']))
        self.assertEqual(counts['libraryItemsWithPackageData'] + counts['libraryItemsWithoutPackageData'],
                         counts['libraryItems'])
        self.assertEqual(counts['libraryItems'], 199)
        self.assertEqual(counts['libraryItemsWithoutPackageData'], 0)
        self.assertEqual(counts['itemsWithTargetRefs'], 93)
        self.assertEqual(counts['authoredRefs'], sum(len(r['authored']) for r in rows.values()))
        self.assertEqual(counts['compiledRefs'], sum(len(r['compiled']) for r in rows.values()))
        self.assertEqual(counts['authoredRefs'], 157)
        self.assertEqual(counts['compiledRefs'], 157)
        self.assertEqual(counts['idsWithItemRefs'], 36)
        self.assertEqual(counts['idsRootOnly'], 1)
        self.assertEqual(counts['idsWithRootTypedRefs'], 5)
        self.assertEqual(counts['idsWithRootExternalRefs'], 36)
        self.assertEqual(counts['opaqueAuthoredItems'], 41)
        self.assertEqual(counts['opaqueAuthoredFields'], 376)
        self.assertEqual(counts['opaqueAuthoredTypes'], {'LocalizationString': 376})
        self.assertEqual(counts['compiledImportSetDiffs'], 1)
        self.assertEqual(len(data['compiledImportSetDiffs']), 1)

    def test_reference_witnesses(self):
        rows = self.rows
        for key, r in rows.items():
            with self.subTest(key=key):
                self.assertEqual(r['cls'], 'dual' if r['authoredRefs'] else 'root-only')
                self.assertEqual(r['authoredRefs'], len(r['authored']))
                self.assertEqual(r['compiledRefs'], len(r['compiled']))
                self.assertEqual(r['compiledRefs'], r['authoredRefs'])
                self.assertEqual(r['rootBindings'], len(r['root']))
                self.assertEqual(r['rootBindings'], r['rootExternalRefs'] + r['rootTypedRefs'])
                self.assertEqual(r['ownerCount'], len(r['owners']))
                self.assertEqual(r['libraryCount'], sum(o['path'].lower().endswith('.inkwidget') for o in r['owners']))
                self.assertGreater(r['libraryCount'], 0)
                self.assertEqual(r['itemCount'], len({(w['owner'], w['item']) for w in r['authored']}))
                self.assertEqual(Counter(w['widgetType'] for w in r['authored']), Counter(r['widgetTypes']))
                self.assertEqual(Counter(w['widgetType'] for w in r['compiled']), Counter(r['compiledWidgetTypes']))
                self.assertEqual({w['owner'] for w in r['root']}, {o['key'] for o in r['owners']})
                for w in r['root']:
                    if w['field'].startswith('externalDependenciesForInternalItems['):
                        self.assertRegex(w['field'], r'^externalDependenciesForInternalItems\[\d+\]$')
                        self.assertEqual((w['objectType'], w['type']), ('inkWidgetLibraryResource', 'raRef:CResource'))
                    else:
                        self.assertIn((w['objectType'], w['field'], w['type']), (
                            ('inkanimPlayVideoEvent', 'videoResource', 'raRef:Bink'),
                            ('inkWidgetLibraryResource', 'animationLibraryResRef',
                             'raRef:inkanimAnimationLibraryResource')))
                    self.assertEqual(w['flags'], 4)
                self.assertTrue(all(w['type'] in ('raRef:Bink', 'raRef:CResource', 'raRef:inkStyleResource',
                                                  'rRef:inkShapeCollectionResource') for w in r['authored'] + r['compiled']))
                self.assertTrue(all(f['authoredRefs'] == f['compiledRefs'] for f in r['itemFields']))
        contra = rows['depot:15958412125609460716']
        self.assertEqual((contra['cls'], contra['rootTypedRefs'], contra['authoredRefs'], contra['itemCount']),
                         ('root-only', 1, 0, 0))
        self.assertEqual(contra['rootTypedFields'][0]['field'], 'animationLibraryResRef')
        glitch = rows['depot:6563618645903929974']
        self.assertEqual((glitch['cls'], glitch['authoredRefs'], glitch['rootTypedRefs'], glitch['ownerCount']),
                         ('dual', 2, 2, 2))
        self.assertEqual(glitch['rootExternalRefs'], 1)
        white = rows['depot:15915942748171294465']
        self.assertEqual((white['authoredRefs'], white['itemCount'], white['libraryCount'], white['rootSlots']),
                         (44, 44, 42, 42))

    def test_reason_and_summary_wording(self):
        white = self.rows['depot:15915942748171294465']
        reason = classification_reason(white)
        self.assertIn('in inkVideoWidget.videoResource fields', reason)
        self.assertIn('44 authored and 44 compiled references with equal per-item counts across 44 items in 42 widget libraries', reason)
        self.assertIn('The referencing widget item and active screen must load for a request.', reason)
        self.assertNotIn('widget library indexes this dependency', reason)
        summary = reference_summary(white)
        self.assertIn('The active screen, runtime activation and visible outcome remain unverified.', summary)
        contra = self.rows['depot:15958412125609460716']
        reason = classification_reason(contra)
        self.assertIn('in inkWidgetLibraryResource.animationLibraryResRef fields', reason)
        self.assertIn('1 authored root reference across 1 widget library. No library item contains a reference.', reason)
        glitch = self.rows['depot:6563618645903929974']
        reason = classification_reason(glitch)
        self.assertIn('The animation root adds 2 authored references in inkanimPlayVideoEvent.videoResource.', reason)
        single = self.rows['depot:10183435045717112288']
        self.assertIn('1 authored and 1 compiled reference with equal per-item counts across 1 item in 1 widget library.', classification_reason(single))


if __name__ == '__main__':
    unittest.main()
