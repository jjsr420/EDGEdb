"""Unit tests for the P8.1 offline observation schema and replay evaluator."""
import json
from pathlib import Path
import unittest

from edgedb.observations import SCHEMA, SnapshotMismatchError, evaluate_predictions

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'p8'


class ObservationsTest(unittest.TestCase):
    def setUp(self):
        self.preds = json.loads((FIXTURE / 'p8-predictions.json').read_bytes())

    def _base_log(self, **overrides):
        log = {
            'schema': SCHEMA,
            'sessionId': 'test-session',
            'synthetic': True,
            'catalog': self.preds['catalog'],
            'build': self.preds['build'],
            'snapshot': self.preds['snapshot'],
            'generation': self.preds['generation'],
            'scenario': 'unit-test',
            'events': [],
            'gaps': [],
        }
        log.update(overrides)
        return log

    def test_snapshot_mismatch_rejected(self):
        with self.assertRaises(SnapshotMismatchError):
            evaluate_predictions(self.preds, self._base_log(snapshot='deadbeef'))

    def test_all_five_outcomes(self):
        p = self.preds['predictions']
        log = self._base_log(
            events=[
                {'seq': 1, 'timestampMs': 1, 'predictionId': p[0]['id'], 'outcome': p[0]['expectedOutcome']},
                {'seq': 2, 'timestampMs': 2, 'predictionId': p[1]['id'], 'outcome': 'wrong-outcome'},
                {'seq': 3, 'timestampMs': 3, 'predictionId': 'not-in-pack', 'outcome': 'mystery'},
            ],
            gaps=[{'reason': 'dropped-test', 'droppedCount': 2, 'affectedPredictions': [p[2]['id']]}],
        )
        rep = evaluate_predictions(self.preds, log)
        self.assertEqual(rep['counts']['observed'], 1)
        self.assertEqual(rep['counts']['contradicted'], 1)
        self.assertEqual(rep['counts']['dropped'], 1)
        self.assertEqual(rep['counts']['unmapped'], 1)
        self.assertEqual(rep['counts']['unobserved'], len(p) - 3)
        self.assertEqual(rep['droppedEventsInGaps'], 2)

    def test_prediction_pack_covers_required_targets(self):
        targets = {p['target'] for p in self.preds['predictions']}
        self.assertIn('RTDB.SquadFenceBase', targets)
        self.assertIn('depot:10019914969587089628', targets)
        self.assertEqual(self.preds['counts']['pilotBlockers'], 12)
        self.assertEqual(self.preds['counts']['total'], 15)


if __name__ == '__main__':
    unittest.main()
