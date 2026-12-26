"""Pin the detached record-prefix loose-flat study."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'planning' / 'p4-detached-fields.json'


@unittest.skipUnless(REPORT.is_file(), 'Requires planning/p4-detached-fields.json')
class PublishedDetachedStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(REPORT.read_bytes())
        cls.m = cls.d['population']

    def test_identity(self):
        self.assertEqual(self.d['version'], 'p4-detached-fields-1')
        self.assertEqual(self.d['focus'], 'stock251/ep1')
        self.assertEqual(len(self.d['generation']), 64)
        self.assertEqual(len(self.d['auditSha']), 64)

    def test_population(self):
        self.assertEqual(self.m['rows'], 4789)
        self.assertEqual(self.m['owners'], 2532)
        self.assertEqual(self.m['typeCount'], 12)
        self.assertEqual(self.m['types']['Float'], 2649)
        self.assertEqual(self.m['types']['Int32'], 861)
        self.assertEqual(self.m['types']['Bool'], 740)
        self.assertEqual(self.m['singleFieldOwners'], 1890)

    def test_template_families(self):
        self.assertEqual(self.m['familiesGe5'], 34)
        self.assertEqual(self.m['ownersInFamilies'], 2310)
        self.assertEqual(self.m['rowsInFamilies'], 4340)
        self.assertEqual(self.m['residualOwners'], 222)
        self.assertEqual(self.m['residualRows'], 449)
        top = self.m['topFamilies'][0]
        self.assertEqual(top['fields'], ['revealOrder'])
        self.assertEqual(top['owners'], 706)
        self.assertEqual(top['kinds']['FocusClue'], 422)
        second = self.m['topFamilies'][1]
        self.assertEqual((second['fields'], second['owners']), (['saveStatPools'], 297))

    def test_schema_status(self):
        self.assertEqual(self.m['familyFieldNames'], 111)
        self.assertEqual(self.m['schemaHits'], 24)

    def test_live_subset(self):
        self.assertEqual(self.m['literalKeys'], 89)
        self.assertEqual(sum(self.m['getterOccurrences'].values()), 102)
        self.assertEqual(self.m['getterOccurrences']['GetFloat'], 74)
        self.assertEqual(self.m['distinctClasses'], 52)
        self.assertEqual(self.m['topClasses'][0]['symbol'], 'BaseScriptableAction.GetCost;')
        self.assertEqual(self.m['topClasses'][0]['count'], 7)

    def test_findings_present(self):
        titles = [f['title'] for f in self.d['findings']]
        for expected in ('Template families, not noise', 'Unknown to the shipped class schemas',
                         'Frozen across builds', 'Value profile', 'Live-by-hash subset',
                         'Residual', 'Queue consequence'):
            self.assertIn(expected, titles)


if __name__ == '__main__':
    unittest.main()
