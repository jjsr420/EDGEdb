"""Tests for Phase 7.1 world, block, and streaming-sector index."""
import json
from pathlib import Path
import unittest

from edgedb.p7_world import parse_float, parse_int

ROOT = Path(__file__).resolve().parents[1]
WORLD = ROOT / 'planning' / 'p7-world.json'


class P7WorldTest(unittest.TestCase):
    def test_parsers(self):
        self.assertEqual(parse_int('12'), 12)
        self.assertIsNone(parse_int('bad'))
        self.assertAlmostEqual(parse_float('-123.5'), -123.5)
        self.assertIsNone(parse_float('bad'))

    @unittest.skipUnless(WORLD.is_file(), 'Requires the P7 world study')
    def test_generated_p7_world_invariants(self):
        data = json.loads(WORLD.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['package'], 'P7.1')
        self.assertFalse(data['runtimeClaimsMade'])
        c = data['counts']
        self.assertEqual(c['worldWorldListResource'], 1)
        self.assertEqual(c['worldStreamingWorld'], 2)
        self.assertEqual(c['blocks'], 5)
        self.assertEqual(c['sectors'], 47988)
        self.assertEqual(c['inplaceContents'], 7324)
        self.assertEqual(c['descriptorsWithBounds'] + c['descriptorsMissingBounds'], c['sectorDescriptors'])
        self.assertEqual(c['sectorsWithDescriptor'] + c['sectorsWithoutDescriptor'], c['sectors'])
        self.assertGreater(c['sectorVariants'], 0)


if __name__ == '__main__':
    unittest.main()
