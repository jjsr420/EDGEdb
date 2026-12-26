"""Unit tests for Phase 9 (P9.1-P9.5) cross-build diff and rollback rehearsal."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from edgedb.p9_diff import (
    build_p9_exit,
    classify_archive,
    compute_invalidation_plan,
    rehearse_atomic_rollback,
)

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'planning'


def diff_for_mutation():
    """Use a tiny synthetic pair when the full private study is unavailable."""
    path = PLAN / 'p9-diff.json'
    if path.is_file():
        return json.loads(path.read_bytes())
    sources = {
        key: dict(snapshot=key, build=key, archiveCount=57, duplicateProviderKeys=1, byClass={'content': 57})
        for key in ('stock25', 'stock251')
    }
    return {
        'sources': dict(sources, changedArchiveCount=1),
        'identityDiff': dict(addedIn251=1, removedFrom251=1, unchangedDigestAndSize=2, changedDigest=1,
                             totalDistinctDepotIds=5, changedDigestByExtension={'mesh': 1},
                             changedDigestByExtensionComplete={'mesh': 1}, providerCountChanged=0,
                             ambiguousProviderPolicy='preserve-all-providers-unresolved', xbmTexturesChanged=0),
        'tweakdbEditions': {
            'source': 'synthetic', 'generation': 'test', 'stock25Snapshot': 'stock25', 'stock251Snapshot': 'stock251',
            'editions': {name: dict(oldSha256='old', newSha256='new') for name in ('base', 'ep1')},
            'crossEditionOverlap': dict(sharedBothEditions=1, sharedSameStatus=1, baseOnlyDeltas=1,
                                        ep1OnlyDeltas=2, baseTotalDeltas=2, ep1TotalDeltas=3),
        },
        'invalidationPlan': dict(reused=['parser'], invalidated=['build']),
        'impact': dict(changedDigestTotal=1, changedStreamingSectorCount=0, changedStreamingSectorInplaceCount=0,
                       changedNonSectorAssetCount=1, changedNonSectorUnnamedCount=0, changedNonSectorWithDirectUsers=1,
                       sectorExtensionsExcluded=['streamingsector'], topImpactedNonSectorAssets=[{'depotKey': 'depot:1'}]),
        'openItems': [{'id': 'P9.texture-change-negative-result'}],
        'runtimeClaimsMade': False,
    }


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
        # A raw SQLite URI loses everything after the fragment delimiter.
        with tempfile.TemporaryDirectory(prefix='rollback # ') as folder, patch.object(tempfile, 'tempdir', folder):
            res = rehearse_atomic_rollback()
        self.assertTrue(res['passed'])
        self.assertEqual(res['beforeSwapBuild'], '3.0.5832351')
        self.assertEqual(res['existingReaderDuringSwapBuild'], '3.0.5832351')
        self.assertEqual(res['newReaderAfterRollbackBuild'], '3.0.5813403')
        self.assertFalse(res['gameDirectoryTouched'])

    @unittest.skipUnless(all((PLAN / name).is_file() for name in ('p9-diff.json', 'p9-exit.json')),
                         'Requires the p9-diff, p9-exit studies')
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
        diff_doc = diff_for_mutation()
        self.assertTrue(build_p9_exit(diff_doc, {'passed': True, 'gameDirectoryTouched': False})['allChecksPassed'])
        bad = copy.deepcopy(diff_doc)
        bad['identityDiff']['addedIn251'] += 1
        res = build_p9_exit(bad, {'passed': True, 'gameDirectoryTouched': False})
        self.assertFalse(res['allChecksPassed'])
        by_name = {c['name']: c['passed'] for c in res['checks']}
        self.assertFalse(by_name['identityDiffConservesTotalDepotIds'])

    def test_exit_fails_closed_if_edition_overlap_breaks(self):
        diff_doc = diff_for_mutation()
        self.assertTrue(build_p9_exit(diff_doc, {'passed': True, 'gameDirectoryTouched': False})['allChecksPassed'])
        bad = copy.deepcopy(diff_doc)
        bad['tweakdbEditions']['crossEditionOverlap']['baseOnlyDeltas'] += 1
        res = build_p9_exit(bad, {'passed': True, 'gameDirectoryTouched': False})
        self.assertFalse(res['allChecksPassed'])
        by_name = {c['name']: c['passed'] for c in res['checks']}
        self.assertFalse(by_name['tweakDbEditionsSeparatedAndCompared'])


if __name__ == '__main__':
    unittest.main()
