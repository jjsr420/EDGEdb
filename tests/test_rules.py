"""Guard the canonical rule list so it cannot silently drift out of the project docs."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / 'docs' / 'RULES.md'
GOVERNING = ('HANDOFF.md', 'CHECKPOINT.md', 'ROADMAP.md', 'docs/REPAIRS.md')


class RuleListTest(unittest.TestCase):
    def setUp(self):
        self.text = RULES.read_text(encoding='utf-8')

    def test_canonical_rule_file_lists_every_rule(self):
        for number in range(1, 8):
            self.assertIn(f'## R{number} —', self.text, f'R{number} missing from RULES.md')

    def test_rule_changes_are_recorded_in_the_change_log(self):
        log = self.text.split('## Change log', 1)[1]
        entries = [line for line in log.splitlines() if line.startswith('- **')]
        self.assertGreaterEqual(len(entries), 2, 'expected creation and lift entries')
        self.assertIn('R1', log, 'the lift entry must name the rule it changed')

    def test_governing_documents_point_at_the_canonical_list(self):
        for name in GOVERNING:
            body = (ROOT / name).read_text(encoding='utf-8')
            self.assertIn('RULES.md', body, f'{name} does not reference the canonical rule list')

    def test_no_governing_document_restates_an_unlifted_offline_ban(self):
        # Only imperative prohibitions count. Descriptive "No game launch" lines inside historical
        # checkpoint verification blocks record what an earlier run did and must not be rewritten.
        banned = re.compile(r'Stay offline|Keep tests offline', re.I)
        for name in GOVERNING:
            body = (ROOT / name).read_text(encoding='utf-8')
            self.assertIsNone(banned.search(body), f'{name} still carries the lifted prohibition')

    def test_lift_is_scoped_and_retains_the_protective_rules(self):
        log = self.text.split('## Change log', 1)[1]
        for retained in ('R3', 'R4', 'R5', 'R6'):
            self.assertIn(retained, log, f'the change log must state that {retained} was retained')

    def test_live_work_guardrails_are_recorded(self):
        self.assertIn('## Guardrails for live work', self.text)
        section = self.text.split('## Guardrails for live work', 1)[1].split('## ', 1)[0]
        items = re.findall(r'^\d+\. \*\*', section, re.M)
        self.assertEqual(len(items), 8, 'expected eight numbered guardrails')
        for phrase in ('Saves are isolated', 'recorded and reversible', 'pinned',
                       'Controls are declared first', 'Stop conditions',
                       'No silent upgrades', 'provenance stays local'):
            self.assertIn(phrase, section)

    def test_r2_governs_catalogues_not_instrumentation(self):
        section = self.text.split('## R2 ', 1)[1].split('## ', 1)[0]
        self.assertIn('catalogue', section.lower())
        self.assertIn('R7', section, 'R2 must point instrumentation at R7')


if __name__ == '__main__':
    unittest.main()
