"""Pin the experiment-1 probe keyset against the pinned lipsync-twins study (no launch).

Subject amended 2026-12-23: the original q114 subject is unreachable from any existing
save; the class question moves to the Epistrophy scan scene (sq025_05_scan), which the
owner reaches from an existing save.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TWINS = ROOT / 'planning' / 'lipsync-twins.json'
BOUNDARY = ROOT / 'planning' / 'p4-r1-boundaries.json'


class ProbeKeyset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if TWINS.is_file():
            cls.byID = json.loads(TWINS.read_bytes())['byID']

    @unittest.skipUnless(TWINS.is_file(), 'Requires planning/lipsync-twins.json')
    def test_subject_is_versions_request_with_supplied_twin(self):
        e = self.byID['depot:14858035563964977856']
        self.assertIn('versions\\gold\\lipsync\\en\\sq025_05_scan\\delamain_manic.anims', e['path'])
        self.assertEqual(e['twin']['key'], 'depot:13589581017056277422')
        self.assertIn('localization\\en-us\\lipsync\\', e['twin']['path'])

    @unittest.skipUnless(TWINS.is_file(), 'Requires planning/lipsync-twins.json')
    def test_positive_control_is_current_stem_and_map_covered(self):
        e = self.byID['depot:12533888228091169786']
        self.assertIn('sq025\\scenes\\lipsync\\en\\sq025_05_scan\\delamain.anims', e['path'])
        self.assertNotIn('versions', e['path'])
        self.assertEqual(e['covered'], 1)
        self.assertEqual(e['twin']['key'], 'depot:16545689608838260681')

    @unittest.skipUnless(TWINS.is_file(), 'Requires planning/lipsync-twins.json')
    def test_control_twin_is_not_shared_with_the_subject(self):
        self.assertNotEqual(self.byID['depot:12533888228091169786']['twin']['key'],
                            self.byID['depot:14858035563964977856']['twin']['key'])

    @unittest.skipUnless(TWINS.is_file(), 'Requires planning/lipsync-twins.json')
    def test_negative_control_has_no_map_and_no_twin(self):
        e = self.byID['depot:10010290499703062805']
        self.assertFalse(e.get('twin'))
        self.assertEqual(e.get('mapRows', 0), 0)

    @unittest.skipUnless(BOUNDARY.is_file(), 'Requires the P4 R1 boundary')
    def test_boundary_records_the_amendment(self):
        boundary = json.loads(BOUNDARY.read_bytes())
        e = next(x for x in boundary['experiments']
                 if x['experimentId'] == 'p4-r1-lipsync-map-selector')
        self.assertEqual(e['amendment']['subject']['key'], 'depot:14858035563964977856')
        self.assertIn('unreachable', e['amendment']['subjectAmendedFrom']['reason'])
        self.assertTrue(boundary['authorization']['approved'])
        self.assertFalse(boundary['liveRunPerformed'])


if __name__ == '__main__':
    unittest.main()
