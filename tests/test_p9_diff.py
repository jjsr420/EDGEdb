"""Unit tests for Phase 9 (P9.1-P9.5) cross-build diff and rollback rehearsal."""
import copy
import json
from pathlib import Path
import unittest

from edgedb.p9_diff import (
    build_p9_exit,
    classify_archive,
    compute_invalidation_plan,
    rehearse_atomic_rollback,
)

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'planning'


class P9DiffTest(unittest.TestCase):
    def test_classify_archive(self):
        self.assertEqual(classify_archive('content/basegame_1_engine.archive'), 'content')
        self.assertEqual(classify_archive('ep1/ep1_1_nightcity.archive'), 'expansion')
        self.assertEqual(classify_archive('content/lang_en_text.archive'), 'base-language')
        self.assertEqual(classify_archive('ep1/lang_en_voice.archive'), 'expansion-language')

    def test_invalidation_plan_reuses_unchanged(self):
        prev = {'parser': 'v1', 'dict': 'abc', 'snapshot': 's1'}
        nxt = {'parser': 'v1', 'dict': 'abc', 'snapshot': 's2'}
        plan = compute_invalidation_plan(prev, nxt)
        self.assertEqual(plan['invalidated'], ['snapshot'])
        self.assertEqual(plan['reused'], ['dict', 'parser'])

    def test_atomic_rollback_keeps_open_reader_consistent(self):
        res = rehearse_atomic_rollback()
        self.assertTrue(res['passed'])
        self.assertEqual(res['beforeSwapBuild'], '3.0.5832351')
        self.assertEqual(res['existingReaderDuringSwapBuild'], '3.0.5832351')
        self.assertEqual(res['newReaderAfterRollbackBuild'], '3.0.5813403')
        self.assertFalse(res['gameDirectoryTouched'])

    def test_generated_p9_artifacts_pass_all_checks(self):
        diff_doc = json.loads((PLAN / 'p9-diff.json').read_text(encoding='utf-8'))
        exit_doc = json.loads((PLAN / 'p9-exit.json').read_text(encoding='utf-8'))
        self.assertTrue(exit_doc['allChecksPassed'])
        self.assertEqual(exit_doc['passedChecks'], 9)
        self.assertEqual(exit_doc['totalChecks'], 9)
        self.assertFalse(exit_doc['runtimeClaimsMade'])
        for check in exit_doc['checks']:
            self.assertIsInstance(check.get('witness'), dict)
            self.assertGreater(len(check['witness']), 0)
        # F5: limits & openItems present on both artifacts
        self.assertGreater(len(diff_doc.get('limits', [])), 0)
        self.assertGreater(len(diff_doc.get('openItems', [])), 0)
        self.assertGreater(len(exit_doc.get('limits', [])), 0)
        self.assertGreater(len(exit_doc.get('openItems', [])), 0)
        # F2: no depot:depot: double prefixes anywhere in top impact or samples
        for row in diff_doc['impact']['topImpactedNonSectorAssets']:
            self.assertTrue(row['depotKey'].startswith('depot:'))
            self.assertFalse(row['depotKey'].startswith('depot:depot:'))
        for s in diff_doc['identityDiff']['sampleAdded'] + diff_doc['identityDiff']['sampleRemoved']:
            self.assertFalse(s.startswith('depot:depot:'))
        # F3: extension breakdown partitions changedDigest exactly
        d = diff_doc['identityDiff']
        self.assertEqual(sum(d['changedDigestByExtension'].values()), d['changedDigest'])
        self.assertEqual(sum(d['changedDigestByExtensionComplete'].values()), d['changedDigest'])
        # F4: non-sector count definition reconciles exactly
        imp = diff_doc['impact']
        self.assertEqual(
            imp['changedStreamingSectorCount']
            + imp['changedStreamingSectorInplaceCount']
            + imp['changedNonSectorAssetCount'],
            imp['changedDigestTotal'],
        )
        basis = exit_doc.get('claimBasis')
        self.assertIsInstance(basis, dict)
        self.assertFalse(basis['runtimeClaimsMade'])
        self.assertTrue(basis['knownTextureChangeNegativeResult'])
        self.assertTrue(basis['rollbackRehearsalSimulated'])
        self.assertFalse(basis['gameDirectoryTouched'])
        self.assertEqual(
            d['addedIn251'] + d['removedFrom251'] + d['unchangedDigestAndSize'] + d['changedDigest'],
            d['totalDistinctDepotIds'],
        )
        ov = diff_doc['tweakdbEditions']['crossEditionOverlap']
        self.assertEqual(ov['sharedBothEditions'] + ov['baseOnlyDeltas'], ov['baseTotalDeltas'])
        self.assertEqual(ov['sharedBothEditions'] + ov['ep1OnlyDeltas'], ov['ep1TotalDeltas'])

    def test_exit_fails_closed_if_conservation_breaks(self):
        diff_doc = json.loads((PLAN / 'p9-diff.json').read_text(encoding='utf-8'))
        bad = copy.deepcopy(diff_doc)
        bad['identityDiff']['addedIn251'] += 1
        res = build_p9_exit(bad, {'passed': True, 'gameDirectoryTouched': False})
        self.assertFalse(res['allChecksPassed'])
        by_name = {c['name']: c['passed'] for c in res['checks']}
        self.assertFalse(by_name['identityDiffConservesTotalDepotIds'])

    def test_exit_fails_closed_if_edition_overlap_breaks(self):
        diff_doc = json.loads((PLAN / 'p9-diff.json').read_text(encoding='utf-8'))
        bad = copy.deepcopy(diff_doc)
        bad['tweakdbEditions']['crossEditionOverlap']['baseOnlyDeltas'] += 1
        res = build_p9_exit(bad, {'passed': True, 'gameDirectoryTouched': False})
        self.assertFalse(res['allChecksPassed'])
        by_name = {c['name']: c['passed'] for c in res['checks']}
        self.assertFalse(by_name['tweakDbEditionsSeparatedAndCompared'])


if __name__ == '__main__':
    unittest.main()
