"""Pin the measured characterization of the unassigned (loose) TweakDB flat fields."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'planning' / 'p4-flat-pilot.json'


@unittest.skipUnless(REPORT.is_file(), 'Requires planning/p4-flat-pilot.json')
class PublishedPilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(REPORT.read_bytes())
        cls.m = cls.d['catalogs']['stock251']['editions']['ep1']
        cls.b = cls.d['catalogs']['stock251']['editions']['base']

    def test_identity(self):
        self.assertEqual(self.d['version'], 'p4-flat-pilot-1')
        self.assertEqual(self.d['focus'], 'stock251/ep1')
        self.assertEqual(len(self.d['generation']), 64)
        self.assertEqual(len(self.d['auditSha']), 64)

    def test_focus_population(self):
        self.assertEqual(self.m['loose'], 81608)
        self.assertEqual(self.m['named'], 81594)
        self.assertEqual(self.m['unlabelled'], 14)
        self.assertEqual(self.m['states'], {'no record': 76805, 'record prefix': 4789, 'unlabelled': 14})
        self.assertEqual(self.m['distinctLabels'], 81594)

    def test_type_mix(self):
        self.assertEqual(len(self.m['types']), 21)
        self.assertEqual(self.m['types']['Bool'], 17878)
        self.assertEqual(self.m['types']['TweakDBID'], 16661)
        self.assertEqual(self.m['types']['CName'], 10822)
        self.assertEqual(self.m['types']['Float'], 10735)
        self.assertEqual(self.m['types']['array:TweakDBID'], 8761)

    def test_ownership_split(self):
        self.assertEqual(self.m['distinctPrefixes']['record prefix'], 2532)
        self.assertEqual(self.m['distinctPrefixes']['no record'], 2622)
        self.assertEqual(list(self.m['families']['record prefix'])[:2], ['Items', 'Attacks'])
        self.assertEqual(list(self.m['families']['no record'])[:2], ['Character', 'RTDB'])

    def test_unlabelled_residual(self):
        rows = self.m['residual']
        self.assertEqual(len(rows), 14)
        self.assertTrue(all(r['proposal'] is None for r in rows))
        kinds = sorted(r['type'] for r in rows)
        self.assertEqual(kinds.count('Bool'), 12)
        self.assertEqual(kinds.count('TweakDBID'), 2)
        values = sorted(r['value'] for r in rows)
        self.assertEqual(values.count('"false"') + values.count('false'), 11)
        self.assertEqual(values.count('"true"') + values.count('true'), 1)

    def test_cross_cache_stability(self):
        for cat in ('stock25', 'stock251'):
            pair = self.d['crossCache'][f'{cat}/base -> {cat}/ep1']
            self.assertEqual(pair['added'], 597)
            self.assertEqual(pair['dropped'], 54533)
            self.assertEqual(pair['shared'], 81010 if cat == 'stock25' else 81011)
        for cat in ('stock25', 'stock251'):
            self.assertEqual(self.d['ep1Only'][cat]['total'], 597)
            self.assertEqual(self.d['ep1Only'][cat]['states'], {'no record': 389, 'record prefix': 208})

    def test_value_references(self):
        self.assertEqual(self.d['values'], dict(supplementRows=63075, supplementFlats=15079,
                                                distinctTargets=2404, assetFlats=584,
                                                membershipHits=0, markerHits=0))

    def test_literal_corroboration(self):
        self.assertEqual(self.m['literalKeys'], 393)
        self.assertEqual(self.m['literalStates'], {'no record': 304, 'record prefix': 89})

    def test_base_editions_mirror(self):
        self.assertEqual(self.b['loose'], 135544)
        self.assertEqual(self.b['named'], 135530)
        self.assertEqual(self.b['unlabelled'], 14)
        self.assertEqual(self.b['states']['no record'], 131163)

    def test_findings_present(self):
        titles = [f['title'] for f in self.d['findings']]
        for expected in ('Orphan by construction', 'Spellings nearly complete and collision-free',
                         'Value-type mix', 'Ownership of the spellings', 'The unlabelled residual',
                         'Cross-cache stability', 'Live-by-hash candidates',
                         'References the loose values carry'):
            self.assertIn(expected, titles)


if __name__ == '__main__':
    unittest.main()
