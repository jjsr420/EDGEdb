"""Pin the approved R2 experiment boundaries (no live run yet)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R2 = ROOT / 'planning' / 'p4-r2-boundaries.json'
R1 = ROOT / 'planning' / 'p4-r1-boundaries.json'
TRIAGE = ROOT / 'planning' / 'p4-resource-triage.json'


@unittest.skipUnless(R2.is_file(), 'Requires the saved R2 boundaries')
class DraftedBoundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(R2.read_bytes())

    def test_draft_needs_approval_and_has_not_run(self):
        self.assertEqual(self.d['schema'], 'edgedb.boundary.1')
        self.assertEqual(self.d['arc'], 'R2')
        self.assertEqual(self.d['status'], 'approved')
        self.assertTrue(self.d['authorization']['approved'])
        self.assertEqual(self.d['authorization']['approvedBy'], 'owner')
        self.assertEqual(self.d['authorization']['approvedOn'], '2026-12-23')
        self.assertFalse(self.d['liveRunPerformed'])
        self.assertTrue(self.d['authorization']['required'])
        self.assertEqual(self.d['precedent'], 'docs/P4_R1_BOUNDARIES.md')
        self.assertEqual(self.d['runbook'], 'docs/P4_R2_RUNBOOK.md')

    @unittest.skipUnless(R1.is_file() and TRIAGE.is_file(), 'Requires R1 boundaries and P4 resource triage')
    def test_shared_guardrails_carry_over_from_r1(self):
        prior = json.loads(R1.read_bytes())
        triage = json.loads(TRIAGE.read_bytes())
        for key in ('pins','environment','isolation','stopConditions','recovery','labels','labelRules',
                    'visualVerification','dataCollected','notCollected'):
            self.assertEqual(self.d['shared'][key], prior['shared'][key], key)
        self.assertEqual(self.d['shared']['pins']['executableSha256'],
                         'd9e567071cf23b4d7ba2cc6c2e9c2333da43292aba3a5a5405c4752b90d299b2')
        self.assertEqual(self.d['shared']['pins']['snapshot'], triage['snapshot'])
        self.assertEqual(self.d['shared']['pins']['generation'], triage['generation'])
        self.assertEqual(len(self.d['shared']['stopConditions']), 5)
        cet=[e for e in self.d['shared']['declaredEnvironment'] if 'CET' in e['name']]
        self.assertGreaterEqual(len(cet), 29)
        self.assertTrue(all(Path(e['path']).is_file() for e in cet))
        self.assertEqual(self.d['shared']['labels'],
                         ['observed', 'contradicted', 'unobserved', 'dropped', 'unmapped'])

    def test_four_experiments_reach_the_residual_classes(self):
        experiments = self.d['experiments']
        self.assertEqual([e['experimentId'] for e in experiments],
                         ['p4-r2-clothing-proxy-substitution', 'p4-r2-sector-prop-proxy',
                          'p4-r2-lipsync-absent-key', 'p4-r2-material-no-ancestor'])
        reaches = {e['experimentId']: e['reaches'] for e in experiments}
        self.assertEqual(reaches['p4-r2-clothing-proxy-substitution'], 186)
        self.assertEqual(reaches['p4-r2-sector-prop-proxy'], 16)
        self.assertEqual(reaches['p4-r2-lipsync-absent-key'], 7603)
        self.assertEqual(reaches['p4-r2-material-no-ancestor'], 17)
        self.assertEqual(self.d['reach']['rowsReachedByExperiments'], sum(reaches.values()))
        self.assertLess(self.d['reach']['rowsReachedByExperiments'], self.d['reach']['openRows'])

    def test_subjects_are_open_rows_with_the_stated_shape(self):
        subjects = {e['experimentId']: e['subject'] for e in self.d['experiments']}
        self.assertEqual(subjects['p4-r2-clothing-proxy-substitution']['key'], 'depot:1164264129946892368')
        self.assertEqual(subjects['p4-r2-sector-prop-proxy']['key'], 'depot:10081102546057826939')
        self.assertEqual(subjects['p4-r2-lipsync-absent-key']['key'], 'depot:14279459194675414880')
        self.assertEqual(subjects['p4-r2-material-no-ancestor']['key'], 'depot:10920329654427998189')
        for e in self.d['experiments']:
            self.assertTrue(e['controls']['positive'] and e['controls']['negative'])
            for label in ('observed', 'contradicted', 'unobserved'):
                self.assertIn(label, e['successCriteria'])
            self.assertTrue(e['subject']['why'])

    @unittest.skipUnless((ROOT / 'planning/classifications.json').is_file(), 'Requires P4 classifications')
    def test_subjects_were_open_rows_at_drafting_and_are_closed_by_the_run(self):
        index = json.loads((ROOT/'planning/classifications.json').read_bytes())
        by_key = {r['key']: r for r in index['resources']}
        for e in self.d['experiments']:
            row = by_key.get(e['subject']['key'])
            self.assertIsNotNone(row, e['experimentId'] + ' subject must exist in the index')
            self.assertIn('closed', row['flags'],
                          e['experimentId'] + ' subject must carry the close stamp')

    def test_out_of_scope_keeps_the_owner_decision_tails(self):
        joined = ' '.join(self.d['outOfScope'])
        self.assertIn('direct-exposure', joined)
        self.assertIn('preventInQueueAgain', joined)


if __name__ == '__main__':
    unittest.main()
