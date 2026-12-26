"""P8.2 boundary must be complete, pinned, and must make no live claim before approval."""
from pathlib import Path
import json
import unittest

ROOT = Path(__file__).resolve().parents[1]
BOUNDARY = ROOT / 'planning' / 'p8-boundary.json'
DOC = ROOT / 'docs' / 'P8_BOUNDARY.md'
PREDICTIONS = ROOT / 'planning' / 'p8-predictions.json'


@unittest.skipUnless(BOUNDARY.is_file() and PREDICTIONS.is_file(), 'Requires the complete private P8 boundary')
class BoundaryTest(unittest.TestCase):
    def setUp(self):
        self.boundary = json.loads(BOUNDARY.read_text(encoding='utf-8'))
        self.prediction = json.loads(PREDICTIONS.read_text(encoding='utf-8'))

    def test_required_sections_present(self):
        for key in ('question', 'prediction', 'pins', 'controls', 'controlDesign', 'environment',
                    'isolation', 'instrumentation', 'dataCollected', 'notCollected',
                    'stopConditions', 'recovery', 'labels', 'successCriteria', 'outOfScope', 'approval'):
            self.assertIn(key, self.boundary, f'boundary is missing {key}')

    def test_makes_no_live_claim_before_approval(self):
        self.assertEqual(self.boundary['status'], 'approved')
        self.assertTrue(self.boundary['approval']['approved'])
        self.assertEqual(self.boundary['approval']['approvedBy'], 'owner')
        self.assertIn('approvedAt', self.boundary['approval'])
        # A boundary records intent. Any observation counts here would mean one ran.
        self.assertNotIn('results', self.boundary)
        self.assertNotIn('observedCount', self.boundary)

    def test_pins_match_the_prediction_pack(self):
        pins, pack = self.boundary['pins'], self.prediction
        self.assertEqual(pins['build'], pack['build'])
        self.assertEqual(pins['snapshot'], pack['snapshot'])
        self.assertEqual(pins['generation'], pack['generation'])
        self.assertEqual(pins['catalog'], pack['catalog'])

    def test_prediction_identity_matches_a_real_prediction(self):
        ids = {p['id'] for p in self.prediction['predictions']}
        self.assertIn(self.boundary['predictionId'], ids)
        chosen = next(p for p in self.prediction['predictions']
                      if p['id'] == self.boundary['predictionId'])
        self.assertEqual(chosen['expectedOutcome'], self.boundary['prediction']['expectedOutcome'])

    def test_controls_declare_two_positives_and_the_subject(self):
        roles = [c['role'] for c in self.boundary['controls']]
        self.assertEqual(roles.count('subject-under-test'), 1)
        positives = [c for c in self.boundary['controls'] if c['role'].startswith('positive-control')]
        self.assertEqual(len(positives), 2, 'need two positives so a constant value cannot pass')
        values = {c['expectedFlat']['paddingInnerFence'] for c in positives}
        self.assertEqual(len(values), 2, 'positives must carry distinct non-zero values')
        self.assertTrue(all(v != 0.0 for v in values), 'both positives must be non-zero')
        subject = next(c for c in self.boundary['controls'] if c['role'] == 'subject-under-test')
        self.assertEqual(subject['expectedRecordRow'], 'absent')
        self.assertEqual(subject['expectedFlat']['paddingInnerFence'], 0.0)

    def test_labels_are_exhaustive_and_exclusive(self):
        self.assertEqual(sorted(self.boundary['labels']),
                         sorted(['observed', 'contradicted', 'unobserved', 'dropped', 'unmapped']))
        joined = ' '.join(self.boundary['labelRules']).lower()
        self.assertIn('never becomes', joined)

    def test_guardrails_and_reversibility_are_recorded(self):
        self.assertEqual(len(self.boundary['guardrailsApplied']), 8)
        self.assertTrue(self.boundary['instrumentation']['manifestRequired'])
        self.assertTrue(self.boundary['instrumentation']['reversible'])
        self.assertTrue(self.boundary['instrumentation']['restorePathRequiredBeforeInstall'])

    def test_stop_conditions_cover_the_dangerous_cases(self):
        stops = ' '.join(self.boundary['stopConditions']).lower()
        for phrase in ('exesha256', 'unrecorded', 'save', 'cannot be reached'):
            self.assertIn(phrase, stops, f'stop conditions omit {phrase}')
        self.assertGreaterEqual(len(self.boundary['recovery']), 3)

    def test_isolates_personal_data_and_keeps_catalogues_stock(self):
        isolation = json.dumps(self.boundary['isolation']).lower()
        self.assertIn('no personal save enters', isolation)
        self.assertIn('registered stock archives', isolation)
        self.assertIn('network traffic', ' '.join(self.boundary['notCollected']).lower())

    @unittest.skipUnless(DOC.is_file(), 'Requires the complete private P8 boundary document')
    def test_document_points_at_the_machine_readable_twin(self):
        doc = DOC.read_text(encoding='utf-8')
        self.assertIn('planning/p8-boundary.json', doc)
        self.assertIn('approved (2026-12-22)', doc.lower())
        for section in ('The question', 'Pins', 'Controls', 'Stop conditions', 'Recovery', 'Approval'):
            self.assertIn(section, doc)


if __name__ == '__main__':
    unittest.main()
