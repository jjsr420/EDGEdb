"""Tests for Phase 6.5 bounded branch evaluator and exit checks."""
import json
from pathlib import Path
import unittest

from edgedb.p6_eval import evaluate_fact_condition, opposing_fact_values

ROOT = Path(__file__).resolve().parents[1]
EXIT = ROOT / 'planning' / 'p6-exit.json'


class P6EvalTest(unittest.TestCase):
    def test_evaluate_fact_condition_all_ops(self):
        for op, tv in (
            ('Equal', 1),
            ('NotEqual', 1),
            ('Greater', 3),
            ('GreaterOrEqual', 3),
            ('Less', 3),
            ('LessOrEqual', 3),
        ):
            mv, ev = opposing_fact_values(op, tv)
            self.assertEqual(evaluate_fact_condition('f', op, tv, {'f': mv}), 'true')
            self.assertEqual(evaluate_fact_condition('f', op, tv, {'f': ev}), 'false')
            self.assertEqual(evaluate_fact_condition('f', op, tv, {}), 'unknown')

    def test_unsupported_op_returns_unknown(self):
        self.assertEqual(evaluate_fact_condition('f', 'BogusOp', 1, {'f': 1}), 'unknown')

    @unittest.skipUnless(EXIT.is_file(), 'Requires the P6 exit report')
    def test_generated_p6_exit_invariants(self):
        data = json.loads(EXIT.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['phase'], 'P6')
        self.assertEqual(data['status'], 'passed-offline')
        self.assertTrue(data['allChecksPassed'])
        self.assertFalse(data['runtimeClaimsMade'])
        self.assertEqual(len(data['checks']), 5)
        for chk in data['checks']:
            self.assertTrue(chk['passed'], f"Failed check: {chk['name']}")
        c5 = next(chk for chk in data['checks'] if chk['name'] == 'staticAnalysisMakesNoPlaybackClaim')
        self.assertEqual(c5.get('kind'), 'regression-pin')
        self.assertEqual(c5['witness']['proseHits'], [])
        self.assertEqual([item['id'] for item in data['openItems']], [])
        self.assertEqual(data['closedItems'], ['P6-indirect-scene-reachability'])
        seam = data['seamStatus']
        self.assertIs(seam['joinComplete'], True)
        self.assertIs(seam['allChecksPassed'], True)
        self.assertEqual(seam['checksTotal'], 6)
        self.assertEqual(seam['checksPassed'], 6)
        self.assertEqual(seam['directCounts']['animsets'], 3509)
        self.assertEqual(seam['directCounts']['totalAnimsets'], 3509)
        self.assertEqual(seam['directCounts']['pairs'], 35604)
        self.assertEqual(seam['directCounts']['totalPairs'], 35604)
        self.assertEqual(seam['directCounts']['events'], 86659)
        self.assertEqual(seam['directCounts']['totalEvents'], 86659)
        self.assertEqual(seam['remaining'], {'animsets': 0, 'pairs': 0, 'events': 0})
        self.assertEqual(seam['openP5ScopeItemIds'], [])
        self.assertEqual(sorted(seam['closedP5ScopeItemIds']), [
            'P5.1-animset-population-coverage', 'P5.1-graph-ownership', 'P5.1-scene-anims-absent-in-stock',
        ])
        self.assertEqual(seam['openP6ScopeItemIds'], [])
        self.assertEqual(seam['closedP6ScopeItemIds'], ['P6-indirect-scene-reachability'])
        self.assertIs(seam['runtimeClaimsMade'], False)
        doc_text = (ROOT / 'docs' / 'P6_EXIT.md').read_text(encoding='utf-8')
        self.assertIn('## Open Items & Seam Status', doc_text)
        self.assertIn('joinComplete = true', doc_text)
        self.assertIn('P6-indirect-scene-reachability', doc_text)
        self.assertIn('P5.1-graph-ownership', doc_text)
        self.assertIn('P5.1-animset-population-coverage', doc_text)
        self.assertIn('P5.1-scene-anims-absent-in-stock', doc_text)
        cov = data['coverage']
        self.assertEqual(cov['unresolvedSceneTargets'], 32)
        self.assertEqual(cov['multiCallSiteSceneTargets'], 1040)
        self.assertEqual(cov['multiCallerNodeIdSceneTargets'], 807)
        self.assertEqual(cov['multiCallerResourceSceneTargets'], 737)


if __name__ == '__main__':
    unittest.main()
