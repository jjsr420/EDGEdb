"""Pin the resource-queue triage attestation."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'planning' / 'p4-resource-triage.json'


@unittest.skipUnless(REPORT.is_file(), 'Requires planning/p4-resource-triage.json')
class PublishedResourceTriage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(REPORT.read_bytes())

    def test_identity(self):
        self.assertEqual(self.d['version'], 'p4-resource-triage-1')
        self.assertEqual(self.d['open'], 9648)
        self.assertEqual(len(self.d['generation']), 64)
        self.assertEqual(len(self.d['indexSha256']), 64)

    def test_blocker_classes(self):
        rows = {c['blocker']: c['rows'] for c in self.d['classes']}
        self.assertEqual(rows['lip-sync map selector'], 7603)
        self.assertEqual(rows['direct exposure'], 1080)
        self.assertEqual(rows['mesh proxy substitution'], 333)
        self.assertEqual(rows['partial alternative'], 267)
        self.assertEqual(rows['modeled skip, residual risk'], 256)
        self.assertEqual(rows['engine behavior, unverified'], 80)
        self.assertEqual(sum(rows.values()), 9648)
        self.assertEqual(len(self.d['classes']), 8)

    def test_lip_sync_class_shape(self):
        c = next(c for c in self.d['classes'] if c['blocker'] == 'lip-sync map selector')
        self.assertEqual(c['kinds'], {'anims': 7603})
        self.assertEqual(c['reviews'], {'mixed': 3346, 'priority': 4257})

    def test_inheritance_class_kinds(self):
        c = next(c for c in self.d['classes'] if c['blocker'] == 'material-override inheritance')
        self.assertEqual(c['kinds'], {'xbm': 17})
        self.assertEqual(c['reviews'], {'priority': 17})
    def test_thin_coverage(self):
        self.assertEqual(len(self.d['thinCoverage']), 53)
        kinds = {t['kind'] for t in self.d['thinCoverage']}
        self.assertIn('mesh', kinds)
        self.assertTrue(all(len(t['studies']) == 1 for t in self.d['thinCoverage']))

    def test_live_experiments(self):
        affects = [e['wouldAffect'] for e in self.d['experiments']]
        self.assertEqual(affects, [7603, 333])
        self.assertEqual(sum(affects), 7936)
        self.assertTrue(all(e['question'] and e['surface'] for e in self.d['experiments']))

    def test_kind_blockers(self):
        top = [(k['kind'], k['blocker'], k['rows']) for k in self.d['kindBlockers'][:3]]
        self.assertEqual(top, [('anims', 'lip-sync map selector', 7603),
                               ('mesh', 'mesh proxy substitution', 333),
                               ('json', 'modeled skip, residual risk', 256)])

    def test_findings_present(self):
        titles = [f['title'] for f in self.d['findings']]
        for expected in ('Coverage is complete', 'The queue waits on engine behavior, not stored data',
                         'Mixed rows are final under the current rules', 'Thin coverage',
                         'The remaining live questions size the whole queue'):
            self.assertIn(expected, titles)


if __name__ == '__main__':
    unittest.main()
