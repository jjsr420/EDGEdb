"""Pin the four drafted R1 experiment boundaries for the resource queue."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOUNDARIES = ROOT / 'planning' / 'p4-r1-boundaries.json'
TRIAGE = ROOT / 'planning' / 'p4-resource-triage.json'


@unittest.skipUnless(BOUNDARIES.is_file(), 'Requires the saved R1 boundaries')
class DraftedBoundaries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(BOUNDARIES.read_bytes())

    def test_approved_and_no_live_run(self):
        self.assertEqual(self.d['schema'], 'edgedb.boundary.1')
        self.assertFalse(self.d['liveRunPerformed'])
        self.assertEqual(self.d['status'], 'approved')
        self.assertTrue(self.d['authorization']['required'])
        self.assertTrue(self.d['authorization']['approved'])
        self.assertEqual(self.d['authorization']['approvedBy'], 'owner')
        self.assertEqual(self.d['authorization']['approvedOn'], '2026-12-23')
        self.assertEqual(self.d['runbook'], 'docs/P4_R1_RUNBOOK.md')

    @unittest.skipUnless(TRIAGE.is_file(), 'Requires P4 resource triage')
    def test_shared_pins_match_p8(self):
        report = json.loads(TRIAGE.read_bytes())
        pins = self.d['shared']['pins']
        self.assertEqual(pins['build'], '3.0.5832351')
        self.assertEqual(pins['catalog'], 'stock251')
        self.assertEqual(pins['snapshot'], report['snapshot'])
        self.assertEqual(pins['generation'], report['generation'])
        self.assertEqual(pins['executableSha256'],
                         'd9e567071cf23b4d7ba2cc6c2e9c2333da43292aba3a5a5405c4752b90d299b2')

    @unittest.skipUnless(TRIAGE.is_file(), 'Requires P4 resource triage')
    def test_four_experiments_match_triage(self):
        report = json.loads(TRIAGE.read_bytes())
        experiments = self.d['experiments']
        self.assertEqual(len(experiments), 4)
        reaches = {e['experimentId']: e['reaches'] for e in experiments}
        triage = {e['question']: e['wouldAffect'] for e in report['experiments']}
        # Experiment 2 was answered observed; the triage now carries only the three
        # remaining questions. Experiment 1's reach reflects its post-observation residual.
        self.assertEqual(reaches['p4-r1-lipsync-map-selector'], triage['Does the lip-sync map selector resolve a versions-folder scene to the same-stem current scene row?'])
        self.assertEqual(reaches['p4-r1-mesh-proxy-substitution'], triage['Does mesh proxy substitution engage when the proxy mesh is absent but an appearance-sharing dependency is supplied?'])
        self.assertEqual(reaches['p4-r1-atlas-slot-selection'], 215)  # historical reach at approval; the post-observation residual is 210
        # the inkatlas containers moved with the family; their triage reach reflects the residual
        self.assertNotIn('Does a material inherit the ancestor parameter value when its own override texture fails to load?', triage)
        self.assertEqual(sorted(reaches.values()), [215, 333, 1690, 7603])
        self.assertEqual(experiments[1]['postObservation']['outcome'], 'observed')
        self.assertEqual(experiments[1]['postObservation']['moved'], 1673)
        self.assertEqual(experiments[3]['postObservation']['outcome'], 'observed')
        self.assertEqual(experiments[3]['postObservation']['moved'], 207)
        for key in ('p4-r1-lipsync-map-selector', 'p4-r1-material-override-inheritance',
                    'p4-r1-mesh-proxy-substitution', 'p4-r1-atlas-slot-selection'):
            self.assertIn(key, reaches)
        self.assertEqual(self.d['experiments'][0]['postObservation']['outcome'], 'observed')
        self.assertEqual(self.d['experiments'][0]['postObservation']['moved'], 5599)

    def test_subjects_and_controls(self):
        subjects = {e['experimentId']: e['subject']['key'] for e in self.d['experiments']}
        self.assertEqual(subjects['p4-r1-lipsync-map-selector'], 'depot:1000576166128932167')
        self.assertEqual(subjects['p4-r1-material-override-inheritance'], 'depot:10000091156986136612')
        self.assertEqual(subjects['p4-r1-mesh-proxy-substitution'], 'depot:10271619340981373282')
        self.assertEqual(subjects['p4-r1-atlas-slot-selection'], 'depot:10143588524992009886')
        for e in self.d['experiments']:
            self.assertTrue(e['controls']['positive'] and e['controls']['negative'])
            self.assertIn('observed', e['successCriteria'])
            self.assertIn('contradicted', e['successCriteria'])

    def test_shared_guardrails(self):
        shared = self.d['shared']
        self.assertEqual(len(shared['stopConditions']), 5)
        self.assertEqual(shared['labels'], ['observed', 'contradicted', 'unobserved', 'dropped', 'unmapped'])
        self.assertIn('uninstall path', shared['instrumentation'])

    def test_declared_environment(self):
        declared = self.d['shared']['declaredEnvironment']
        self.assertEqual(len(declared), 1)
        item = declared[0]
        self.assertEqual(item['name'], 'address_library (Cyber Engine Tweaks address library)')
        self.assertEqual(item['sha256'], '9f06b49af1d40aeca6930bbee1d88db0f9ca72280d41fbf3ed58c23328210014')
        self.assertTrue(Path(item['path']).is_file())
        self.assertIn('restore', item)


if __name__ == '__main__':
    unittest.main()
