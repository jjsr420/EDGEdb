"""Tests for Phase 7.3 spatial lookup and transform helpers."""
import json
from pathlib import Path
import unittest

from edgedb.p7_spatial import (
    box_contains_point,
    box_crosses_plane_x,
    boxes_intersect,
    compose_translation_scale_yaw,
)

ROOT = Path(__file__).resolve().parents[1]
SPATIAL = ROOT / 'planning' / 'p7-spatial.json'


class P7SpatialTest(unittest.TestCase):
    def test_box_and_transform_helpers(self):
        b = (-10.0, -5.0, 0.0, 10.0, 5.0, 20.0)
        self.assertTrue(box_contains_point(b, 0.0, 0.0, 10.0))
        self.assertFalse(box_contains_point(b, 11.0, 0.0, 10.0))
        self.assertTrue(boxes_intersect(b, (5.0, 0.0, 0.0, 15.0, 10.0, 10.0)))
        self.assertFalse(boxes_intersect(b, (20.0, 0.0, 0.0, 30.0, 10.0, 10.0)))
        self.assertTrue(box_crosses_plane_x(b, 0.0))
        self.assertFalse(box_crosses_plane_x((1.0, 0.0, 0.0, 5.0, 5.0, 5.0), 0.0))
        # Hand-checked nested transform: parent at (10,20,0), scale 2, yaw 90 deg; local (3,0,5), scale 1.5, yaw 30
        out = compose_translation_scale_yaw((10.0, 20.0, 0.0, 2.0, 90.0), (3.0, 0.0, 5.0, 1.5, 30.0))
        self.assertEqual(out, (10.0, 26.0, 10.0, 3.0, 120.0))

    @unittest.skipUnless(SPATIAL.is_file(), 'Requires the P7 spatial study')
    def test_generated_p7_spatial_invariants(self):
        data = json.loads(SPATIAL.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['package'], 'P7.3')
        self.assertFalse(data['runtimeClaimsMade'])
        self.assertGreater(data['pointQueryWitness']['matchCount'], 0)
        self.assertGreaterEqual(
            data['boundsQueryWitness']['matchCount'],
            data['pointQueryWitness']['matchCount'],
        )
        sw = data['sharedAssetWitness']
        self.assertGreaterEqual(sw['distinctImportingSectors'], 2)
        self.assertEqual(sw['catalogDistinctSources'] - sw['nonSectorSourceCount'], sw['distinctImportingSectors'])
        self.assertGreaterEqual(sw['catalogEdgeOccurrences'], sw['sectorEdgeOccurrences'])


if __name__ == '__main__':
    unittest.main()
