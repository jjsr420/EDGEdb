"""Tests for Phase 7.2 shared-infrastructure support matrix."""
import json
from pathlib import Path
import unittest

from edgedb.p7_infra import classify_node_domain

ROOT = Path(__file__).resolve().parents[1]
INFRA = ROOT / 'planning' / 'p7-infra.json'


class P7InfraTest(unittest.TestCase):
    def test_classify_node_domain(self):
        self.assertEqual(classify_node_domain('worldStaticMeshNode'), 'geometry')
        self.assertEqual(classify_node_domain('worldFoliageNode'), 'vegetation')
        self.assertEqual(classify_node_domain('worldTriggerAreaNode'), 'collision')
        self.assertEqual(classify_node_domain('worldAISpotNode'), 'population_spawners')
        self.assertEqual(classify_node_domain('worldTrafficSplineNode'), 'roads_traffic')
        self.assertEqual(classify_node_domain('AreaShapeOutline'), 'other')

    @unittest.skipUnless(INFRA.is_file(), 'Requires the P7 infrastructure study')
    def test_generated_p7_infra_invariants(self):
        data = json.loads(INFRA.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['package'], 'P7.2')
        self.assertFalse(data['runtimeClaimsMade'])
        c = data['counts']
        self.assertEqual(sum(d['chunkCount'] for d in data['domains']), c['totalSectorNodeChunks'])
        self.assertEqual(sum(d['classCount'] for d in data['domains']), c['totalSectorNodeClasses'])
        self.assertEqual(c['resolvedDescribedKeys'] + c['unresolvedDescribedKeys'], c['distinctDescribedSectorKeys'])


if __name__ == '__main__':
    unittest.main()
