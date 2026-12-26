"""Audit the P8 run book.

The run book tells a reader what each open prediction would need. It must not
invent a run, must not quietly mark anything answered, and must not drift from
the prediction list or the exit record. This test rebuilds it and compares.
"""

import json
from pathlib import Path
import unittest

from tools import p8_runbook

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'planning'


def load(name):
    return json.loads((PLAN / name).read_text('utf8'))


@unittest.skipUnless(all((PLAN / name).is_file() for name in ('p8-runbook.json', 'p8-predictions.json', 'p8-exit.json')),
                     'Requires the private P8 runbook and predictions')
class RunbookAudit(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.book = load('p8-runbook.json')
        cls.predictions = load('p8-predictions.json')['predictions']
        cls.exit = {row['id']: row for row in load('p8-exit.json')['predictions']}

    def test_every_prediction_appears_exactly_once(self):
        ids = [row['id'] for row in self.book['predictions']]
        self.assertEqual(len(ids), len(set(ids)), 'a prediction appears twice')
        self.assertEqual(set(ids), {row['id'] for row in self.predictions})
        self.assertEqual(self.book['counts']['predictions'], len(self.predictions))

    def test_states_are_known_words(self):
        allowed = {'answered', 'probe-ready', 'gameplay-trigger', 'no-data-trigger'}
        for row in self.book['predictions']:
            self.assertIn(row['state'], allowed, row['id'])

    def test_answered_matches_the_exit_record(self):
        """A prediction is answered only if the exit record labels it and names a session."""
        for row in self.book['predictions']:
            labelled = self.exit[row['id']]
            answered = labelled.get('label') not in (None, 'unobserved')
            self.assertEqual(row['state'] == 'answered', answered, row['id'])
            if answered:
                self.assertTrue(row.get('sessionId'), 'answered without a session')

    def test_runtime_claims_are_not_invented(self):
        claimed = [row['id'] for row in self.book['predictions'] if row['runtimeClaimMade']]
        self.assertEqual(claimed, ['p8-tdb-squad-fence-base'])
        self.assertEqual(self.book['counts']['runtimeClaimsMade'], 1)

    def test_pending_work_names_a_blocker(self):
        for row in self.book['predictions']:
            if row['state'] == 'answered':
                self.assertIsNone(row['blocker'], row['id'])
            else:
                self.assertTrue(row['blocker'], f"{row['id']} is pending with no stated blocker")
                self.assertTrue(row['needs'], f"{row['id']} is pending with no stated need")

    @unittest.skipUnless((p8_runbook.HOME / 'structures/current.json').is_file() and
                         (ROOT / 'docs' / 'P8_RUNBOOK.md').is_file(), 'Requires the private study and runbook Markdown')
    def test_outputs_are_current(self):
        """Rebuild and compare byte for byte, the way --check does."""
        reader = p8_runbook.published(p8_runbook.HOME)
        book = p8_runbook.build(reader)
        body = json.dumps(book, ensure_ascii=False, indent=1, sort_keys=False) + '\n'
        committed = (PLAN / 'p8-runbook.json').read_text('utf8')
        self.assertEqual(committed, body, 'planning/p8-runbook.json is stale')
        page = (ROOT / 'docs' / 'P8_RUNBOOK.md').read_text('utf8')
        self.assertEqual(page, p8_runbook.render(book), 'docs/P8_RUNBOOK.md is stale')

    def test_no_trigger_is_claimed_without_a_referrer(self):
        """Nothing may be called reachable in play unless the catalogue says so."""
        for row in self.book['predictions']:
            if row['state'] == 'gameplay-trigger':
                self.assertGreater(row['target']['mentionedBy'], 0,
                                   f"{row['id']} claims a gameplay trigger with no referrer")


if __name__ == '__main__':
    unittest.main()
