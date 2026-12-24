"""Pin the experiment-1 probe keyset against the pinned lipsync-twins study (no launch).

Subject amended 2026-12-23: the original q114 subject is unreachable from any existing
save; the class question moves to the Epistrophy scan scene (sq025_05_scan), which the
owner reaches from an existing save.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TWINS = json.loads((ROOT/'planning/lipsync-twins.json').read_bytes())
BOUNDARY = json.loads((ROOT/'planning/p4-r1-boundaries.json').read_bytes())


class ProbeKeyset(unittest.TestCase):
    def setUp(self):
        self.byID = TWINS['byID']

    def test_subject_is_versions_request_with_supplied_twin(self):
        e = self.byID['depot:14858035563964977856']
        self.assertIn('versions\\gold\\lipsync\\en\\sq025_05_scan\\delamain_manic.anims', e['path'])
        self.assertEqual(e['twin']['key'], 'depot:13589581017056277422')
        self.assertIn('localization\\en-us\\lipsync\\', e['twin']['path'])

    def test_positive_control_is_current_stem_and_map_covered(self):
        e = self.byID['depot:12533888228091169786']
        self.assertIn('sq025\\scenes\\lipsync\\en\\sq025_05_scan\\delamain.anims', e['path'])
        self.assertNotIn('versions', e['path'])
        self.assertEqual(e['covered'], 1)
        self.assertEqual(e['twin']['key'], 'depot:16545689608838260681')

    def test_control_twin_is_not_shared_with_the_subject(self):
        self.assertNotEqual(self.byID['depot:12533888228091169786']['twin']['key'],
                            self.byID['depot:14858035563964977856']['twin']['key'])

    def test_negative_control_has_no_map_and_no_twin(self):
        e = self.byID['depot:10010290499703062805']
        self.assertFalse(e.get('twin'))
        self.assertEqual(e.get('mapRows', 0), 0)

    def test_boundary_records_the_amendment(self):
        e = next(x for x in BOUNDARY['experiments']
                 if x['experimentId'] == 'p4-r1-lipsync-map-selector')
        self.assertEqual(e['amendment']['subject']['key'], 'depot:14858035563964977856')
        self.assertIn('unreachable', e['amendment']['subjectAmendedFrom']['reason'])
        self.assertTrue(BOUNDARY['authorization']['approved'])
        self.assertFalse(BOUNDARY['liveRunPerformed'])


if __name__ == '__main__':
    unittest.main()
