"""Unit tests for Phase 10 (P10.1-P10.5) shared offline EDGEkit release contract."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from edgedb.demo import demo
from edgedb.p10_contract import (
    CAPABILITY_DESCRIPTOR_VERSION,
    SCHEMA_VERSION,
    TRANSPORT_VERSION,
    EdgedbClient,
    dispatch_envelope,
    mcp_call,
)
from edgedb.storage import published
from tools.p10_client_inspector import run_inspector_queries
from tools.p10_client_map import run_map_queries
from tools.p10_verify import compare_clients, run_p10_verification

ROOT = Path(__file__).resolve().parents[1]
EXIT_JSON = ROOT / 'planning' / 'p10-exit.json'


class P10ReleaseTest(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory(prefix='edgedb-p10-test-')
        demo(Path(self._td.name))
        self.paths = published(Path(self._td.name))
        self.client = EdgedbClient(self.paths)

    def tearDown(self):
        self._td.cleanup()

    def test_capabilities_versions_independent_and_read_only(self):
        res = self.client.capabilities()
        self.assertTrue(res['ok'])
        self.assertEqual(res['data']['descriptorVersion'], CAPABILITY_DESCRIPTOR_VERSION)
        self.assertEqual(res['data']['schemaVersion'], SCHEMA_VERSION)
        self.assertEqual(res['data']['transportVersion'], TRANSPORT_VERSION)
        self.assertTrue(res['data']['readOnly'])
        self.assertTrue(res['data']['loopbackOnly'])
        self.assertFalse(res['data']['runtimeClaimsMade'])

    def test_structured_error_codes_and_cancellation(self):
        self.assertEqual(self.client.call('nope', {'catalog': 'demo'})['error']['code'], 'unsupported_action')
        self.assertEqual(self.client.call('search', {'catalog': 'demo', 'bad': '1'})['error']['code'], 'unsupported_parameter')
        self.assertEqual(self.client.call('search', {'catalog': 'unknown'})['error']['code'], 'unknown_catalog')
        self.assertEqual(dispatch_envelope({}, 'search', {'catalog': 'demo'})['error']['code'], 'service_unavailable')
        self.assertEqual(
            dispatch_envelope(self.paths, 'search', {'catalog': 'demo'}, cancelled=lambda: True)['error']['code'],
            'cancelled',
        )

    def test_mcp_read_only_adapter_bounds_tools(self):
        ok = mcp_call(self.paths, 'edgedb_search', {'catalog': 'demo', 'q': 'sport'})
        self.assertTrue(ok['ok'])
        bad = mcp_call(self.paths, 'edgedb_delete_catalog', {'catalog': 'demo'})
        self.assertFalse(bad['ok'])
        self.assertEqual(bad['error']['code'], 'unsupported_action')

    def assert_exit_witnesses(self, doc):
        self.assertTrue(doc['allChecksPassed'])
        self.assertEqual(doc['passedChecks'], 9)
        self.assertEqual(doc['totalChecks'], 9)
        self.assertFalse(doc['runtimeClaimsMade'])
        self.assertGreater(len(doc.get('limits', [])), 0)
        self.assertGreater(len(doc.get('openItems', [])), 0)
        for check in doc['checks']:
            self.assertIsInstance(check.get('witness'), dict)
            self.assertGreater(len(check['witness']), 0)

    @unittest.skipUnless(EXIT_JSON.is_file(), 'Requires the saved P10 exit report')
    def test_exit_artifact_passes_all_checks_with_witnesses(self):
        self.assert_exit_witnesses(json.loads(EXIT_JSON.read_text(encoding='utf-8')))

    def test_verification_run_is_deterministic_and_passes(self):
        with tempfile.TemporaryDirectory(prefix='migration # ') as folder, patch.object(tempfile, 'tempdir', folder):
            doc = run_p10_verification()
        self.assert_exit_witnesses(doc)
        self.assertEqual(doc['status'], 'passed-offline')

    def test_independent_client_comparison_catches_wrapper_fault(self):
        inspector = run_inspector_queries(self.paths, catalog='demo', scenario='sport')
        mapper = run_map_queries(self.paths, catalog='demo', scenario='sport')
        _, clean_mismatches = compare_clients(inspector, mapper)
        self.assertEqual(clean_mismatches, [])

        # Inject a fault into the EdgedbClient wrapper output and verify detection.
        faulty = json.loads(json.dumps(inspector))
        faulty['usedBy']['data']['matches'] = []
        _, fault_mismatches = compare_clients(faulty, mapper)
        self.assertEqual([m['field'] for m in fault_mismatches], ['usedByEdgeIds'])


if __name__ == '__main__':
    unittest.main()
