"""Unit tests for Phase 8.4 scoped live-observation rollup."""
import copy
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from edgedb.p8_observe import VALID_LABELS
from edgedb.p8_report import build_p8_exit, render_p8_exit_md
from tools import p8_report, p8_replay

ROOT = Path(__file__).resolve().parents[1]


class P8ReportTest(unittest.TestCase):
    def setUp(self):
        self.preds, self.boundary, self.preflight, self.obs = p8_report.load_inputs(p8_report.PUBLIC_INPUTS)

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

    def test_evidence_cannot_be_attached_to_another_pack_or_prediction(self):
        for target, key, value in [
            (self.preds, 'snapshot', '0' * 64),
            (self.obs, 'predictionId', self.preds['predictions'][1]['id']),
            (self.preflight, 'preflightPassed', False),
            (self.preflight, 'experimentId', 'unrelated-experiment'),
            (self.obs, 'unrecordedPluginsCount', 1),
        ]:
            with self.subTest(key=key), patch.dict(target, {key: value}):
                report = build_p8_exit(self.preds, self.boundary, self.preflight, self.obs)
                self.assertFalse(report['allChecksPassed'])
        self.preds['predictions'].pop()
        report = build_p8_exit(self.preds, self.boundary, self.preflight, self.obs)
        self.assertFalse(report['allChecksPassed'])

    def test_missing_subject_or_isolation_evidence_is_not_a_negative_result(self):
        for obj, key in [
            (self.obs['observations'][2]['liveRecord'], 'found'),
            (self.obs['observations'][2]['liveFlats'], 'paddingOuterFence'),
            (self.obs, 'unrecordedPluginsCount'),
        ]:
            with self.subTest(key=key), patch.dict(obj):
                del obj[key]
                report = build_p8_exit(self.preds, self.boundary, self.preflight, self.obs)
                self.assertFalse(report['allChecksPassed'])

    def test_historical_predictions_and_markdown_are_unchanged(self):
        report, body, page = p8_report.render_outputs(public=True)
        predictions = json.dumps(report['predictions'], indent=2).encode('utf-8')
        self.assertEqual(sha256(predictions).hexdigest(),
                         '0549fa4b698167ebc36b59475d6d5aeefcc381e60f3a561b503ee25c3f7a1c4f')
        self.assertEqual(sha256(page).hexdigest(), p8_report.HISTORICAL_MD_SHA256)
        self.assertEqual(sha256(body).hexdigest(), p8_report.PUBLIC_JSON_SHA256)
        self.assertFalse(report['reproduction']['liveRunPerformed'])
        self.assertEqual(report['liveSessionId'], 'p8-live-7f332395ec94')
        self.assertTrue(report['predictions'][0]['runtimeClaimMade'])
        for path in p8_report.PUBLIC_INPUTS.glob('*.json'):
            body += path.read_bytes()
        self.assertNotRegex(body, rb'(?i)0x[0-9a-f]+|[a-z]:[\\/]|valueAddr|handlePtr|savesBefore|savesAfter|'
                                  rb'unrecordedPluginsBefore|tweakdbSingletonRva|installPath|exePath')

    def test_public_replay_is_synthetic_and_separate(self):
        replay = p8_replay.run_synthetic_replay(self.preds)
        data = (json.dumps(replay, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
        self.assertEqual(sha256(data).hexdigest(), p8_replay.SYNTHETIC_SHA256)
        self.assertTrue(replay['synthetic'])
        self.assertTrue(replay['mismatchRejectionVerified'])
        self.assertEqual(replay['counts']['contradicted'], 1)

    def test_offline_check_is_read_only_and_write_preserves_other_reports(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            out = Path(folder) / 'planning' / 'p8-exit.json'
            page = Path(folder) / 'docs' / 'P8_EXIT.md'
            with patch.multiple(p8_report, OUT_JSON=out, OUT_MD=page):
                p8_report.main(['--public', '--check'])
                self.assertEqual(list(Path(folder).iterdir()), [])
                p8_report.main(['--public'])
                self.assertTrue(out.is_file() and page.is_file())
                p8_report.main(['--public', '--check'])
                out.write_bytes(b'private report')
                for args in (['--public'], ['--public', '--check']):
                    with self.assertRaisesRegex(SystemExit, 'differs'):
                        p8_report.main(args)
                    self.assertEqual(out.read_bytes(), b'private report')

    @unittest.skipUnless(all((p8_report.PLAN / name).is_file() for name in p8_report.INPUTS)
                         and p8_report.OUT_JSON.is_file() and p8_report.OUT_MD.is_file(),
                         'Requires the private P8 inputs and original report')
    def test_original_private_outputs_still_rebuild(self):
        with redirect_stdout(io.StringIO()):
            p8_report.main(['--check'])


if __name__ == '__main__':
    unittest.main()
