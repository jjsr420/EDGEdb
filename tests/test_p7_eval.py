"""Tests for Phase 7.5 exit report and prose runtime-claim scanner."""
import json
from pathlib import Path
import unittest

from edgedb.p7_eval import scan_docs_for_runtime_claims

ROOT = Path(__file__).resolve().parents[1]
EXIT = ROOT / 'planning' / 'p7-exit.json'


class P7EvalTest(unittest.TestCase):
    def test_prose_scanner(self):
        clean = {'A.md': 'All counts reflect decoded CR2W rows offline.'}
        dirty = {'B.md': 'This sector is streamed at runtime in Night City.'}
        self.assertEqual(scan_docs_for_runtime_claims(clean), [])
        hits = scan_docs_for_runtime_claims(dirty)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]['doc'], 'B.md')

    @unittest.skipUnless(EXIT.is_file(), 'Requires the P7 exit report')
    def test_generated_p7_exit_invariants(self):
        data = json.loads(EXIT.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['package'], 'P7.5')
        self.assertEqual(data['status'], 'passed-offline')
        self.assertTrue(data['allChecksPassed'])
        self.assertEqual(data['passedChecks'], 5)
        self.assertEqual(data['totalChecks'], 5)
        self.assertFalse(data['runtimeClaimsMade'])
        rc = data['independentClients']['resourceClient']
        self.assertEqual(rc['catalogDistinctSources'] - rc['nonSectorSourceCount'], rc['distinctImportingSectors'])
        self.assertGreaterEqual(rc['catalogEdgeOccurrences'], rc['sectorEdgeOccurrences'])
        self.assertEqual(data['proseScanHits'], [])
        kinds = {c['name']: c['kind'] for c in data['checks']}
        self.assertEqual(kinds['staticAnalysisMakesNoRuntimeStreamingClaim'], 'regression-pin')


if __name__ == '__main__':
    unittest.main()
