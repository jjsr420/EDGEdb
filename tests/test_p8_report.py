"""Unit tests for Phase 8.4 scoped live-observation rollup."""
import copy
import json
from pathlib import Path
import unittest

from edgedb.p8_observe import VALID_LABELS
from edgedb.p8_report import build_p8_exit, render_p8_exit_md

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'planning'


class P8ReportTest(unittest.TestCase):
    def setUp(self):
        self.preds = json.loads((PLAN / 'p8-predictions.json').read_text(encoding='utf-8'))
        self.boundary = json.loads((PLAN / 'p8-boundary.json').read_text(encoding='utf-8'))
        self.preflight = json.loads((PLAN / 'p8-preflight.json').read_text(encoding='utf-8'))
        self.obs = json.loads((PLAN / 'p8-observation.json').read_text(encoding='utf-8'))

    def test_rollup_counts_and_checks_pass(self):
        report = build_p8_exit(self.preds, self.boundary, self.preflight, self.obs)
        self.assertTrue(report['allChecksPassed'])
        self.assertEqual(report['passedChecks'], 5)
        self.assertEqual(report['totalChecks'], 5)
        self.assertEqual(report['counts']['totalPredictions'], 15)
        self.assertEqual(report['counts']['labels']['observed'], 1)
        self.assertEqual(report['counts']['labels']['unobserved'], 14)
        self.assertEqual(report['counts']['labels']['contradicted'], 0)
        self.assertEqual(report['counts']['labels']['dropped'], 0)
        self.assertEqual(report['counts']['labels']['unmapped'], 0)
        self.assertFalse(report['staticArtifactsUpgraded'])
        self.assertEqual(report['runtimeClaimsScope'], ['p8-tdb-squad-fence-base'])

    def test_all_labels_exhaustive_and_deterministic_markdown(self):
        report = build_p8_exit(self.preds, self.boundary, self.preflight, self.obs)
        for row in report['predictions']:
            self.assertIn(row['label'], VALID_LABELS)
        md1 = render_p8_exit_md(report)
        md2 = render_p8_exit_md(report)
        self.assertEqual(md1, md2)
        self.assertIn('p8-tdb-squad-fence-base', md1)

    def test_fails_closed_if_live_float_wrong_or_missing(self):
        bad_obs = copy.deepcopy(self.obs)
        bad_obs['observations'][0]['liveFlats']['paddingInnerFence']['liveFloatValue'] = 999.0
        report = build_p8_exit(self.preds, self.boundary, self.preflight, bad_obs)
        self.assertFalse(report['allChecksPassed'])
        by_name = {c['name']: c['passed'] for c in report['checks']}
        self.assertFalse(by_name['liveRecordAndFloatSelfCheckPassed'])

    def test_fails_closed_if_saves_changed(self):
        bad_obs = copy.deepcopy(self.obs)
        bad_obs['savesUnchanged'] = False
        report = build_p8_exit(self.preds, self.boundary, self.preflight, bad_obs)
        self.assertFalse(report['allChecksPassed'])
        by_name = {c['name']: c['passed'] for c in report['checks']}
        self.assertFalse(by_name['isolationAndRecoveryVerified'])

    def test_checks_carry_structured_witnesses_and_supersedes(self):
        report = build_p8_exit(self.preds, self.boundary, self.preflight, self.obs)
        for check in report['checks']:
            self.assertIsInstance(check.get('witness'), dict)
            self.assertGreater(len(check['witness']), 0)
        by_name = {c['name']: c['witness'] for c in report['checks']}
        self.assertEqual(by_name['liveRecordAndFloatSelfCheckPassed']['supersedes']['sessionId'], 'p8-live-bfc67ee6831d')
        self.assertEqual(by_name['exhaustiveLabelsAcrossAllPredictions']['labels']['observed'], 1)
        self.assertEqual(by_name['exhaustiveLabelsAcrossAllPredictions']['labels']['unobserved'], 14)
        basis = report.get('claimBasis')
        self.assertIsInstance(basis, dict)
        self.assertFalse(basis['getterInvoked'])
        self.assertTrue(basis['getterMirrored'])
        self.assertFalse(basis['breakpointOrHookUsed'])
        self.assertTrue(basis['observationScopeNote'])
        self.assertEqual(
            by_name['runtimeClaimsStrictlyScoped']['claimBasis'],
            {
                'method': 'read-only-process-vm-read-mirror',
                'getterInvoked': False,
                'getterMirrored': True,
                'breakpointOrHookUsed': False,
            },
        )

    def test_fails_closed_on_pin_mismatch(self):
        bad_obs = copy.deepcopy(self.obs)
        bad_obs['exeSha256Observed'] = '0' * 64
        report = build_p8_exit(self.preds, self.boundary, self.preflight, bad_obs)
        self.assertFalse(report['allChecksPassed'])
        by_name = {c['name']: c['passed'] for c in report['checks']}
        self.assertFalse(by_name['boundaryApprovedAndPinsMatch'])


if __name__ == '__main__':
    unittest.main()
