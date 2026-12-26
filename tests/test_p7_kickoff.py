"""Tests for Phase 7 kickoff inventory."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
KICKOFF = ROOT / 'planning' / 'p7-kickoff.json'
DOC = ROOT / 'docs' / 'P7_KICKOFF.md'


class P7KickoffTest(unittest.TestCase):
    @unittest.skipUnless(KICKOFF.is_file(), 'Requires the P7 kickoff study')
    def test_generated_p7_kickoff_invariants(self):
        self.assertTrue(KICKOFF.exists())
        self.assertTrue(DOC.exists())
        data = json.loads(KICKOFF.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['phase'], 'P7')
        self.assertEqual(data['status'], 'ready-to-start')
        self.assertFalse(data['runtimeClaimsMade'])
        c = data['counts']
        self.assertEqual(c['matchedRootClasses'], len(data['rootCounts']))
        self.assertEqual(c['totalMatchedDecoded'], sum(v for _, v in data['rootCounts']))
        self.assertGreater(c['worldStreamingSector'], 0)
        self.assertGreater(c['worldStreamingBlock'], 0)
        self.assertGreater(c['worldStreamingWorld'], 0)
        self.assertGreater(c['worldWorldListResource'], 0)
        seam = data['seam']
        self.assertEqual(seam['source'], 'planning/p6-anim-join.json')
        self.assertIs(seam['joinComplete'], True)
        self.assertIs(seam['allChecksPassed'], True)
        self.assertEqual(seam['checksTotal'], 6)
        self.assertEqual(seam['remaining'], {'animsets': 0, 'pairs': 0, 'events': 0})
        self.assertEqual(seam['directCounts']['animsets'], 3509)
        self.assertEqual(seam['directCounts']['totalAnimsets'], 3509)
        self.assertEqual(seam['directCounts']['pairs'], 35604)
        self.assertEqual(seam['directCounts']['events'], 86659)
        items = {item['id']: item for item in seam['openItems']}
        self.assertEqual(set(items), set())
        closed = {item['id']: item for item in seam['closedItems']}
        self.assertEqual(set(closed), {
            'P5.1-graph-ownership', 'P5.1-animset-population-coverage',
            'P5.1-scene-anims-absent-in-stock', 'P6-indirect-scene-reachability',
        })
        self.assertEqual(closed['P5.1-graph-ownership']['status'], 'closed')
        self.assertEqual(closed['P5.1-graph-ownership']['state'], 'mis-scoped')
        self.assertEqual(closed['P5.1-animset-population-coverage']['status'], 'closed')
        self.assertEqual(closed['P5.1-animset-population-coverage']['state'], 'population-census')
        self.assertEqual(closed['P5.1-scene-anims-absent-in-stock']['status'], 'closed')
        self.assertEqual(closed['P5.1-scene-anims-absent-in-stock']['state'], 'absent-characterized')
        self.assertEqual(closed['P6-indirect-scene-reachability']['status'], 'closed')
        self.assertEqual(closed['P6-indirect-scene-reachability']['state'], 'indirect-route-run')
        doc_text = DOC.read_text(encoding='utf-8')
        self.assertIn('## P5 × P6 Seam Status (`joinComplete: true`)', doc_text)
        self.assertIn('P5.1-graph-ownership', doc_text)
        self.assertIn('P5.1-animset-population-coverage', doc_text)
        self.assertIn('P5.1-scene-anims-absent-in-stock', doc_text)
        self.assertIn('P6-indirect-scene-reachability', doc_text)
        self.assertNotIn('Deferred Upstream Note', doc_text)


if __name__ == '__main__':
    unittest.main()
