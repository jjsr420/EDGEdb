"""Tests for Phase 6 kickoff inventory helpers and generated artifact."""
import json
from pathlib import Path
import unittest

from edgedb.p6_kickoff import TARGET_ROOTS, classify_lang_archives

ROOT = Path(__file__).resolve().parents[1]
KICKOFF = ROOT / 'planning' / 'p6-kickoff.json'


class P6KickoffTest(unittest.TestCase):
    def test_classify_lang_archives_distinguishes_missing_voice_packs(self):
        sources = [
            (1, 'content/lang_en_text.archive'),
            (2, 'content/lang_en_voice.archive'),
            (3, 'content/lang_ja_text.archive'),
            (4, 'ep1/lang_en_text.archive'),
            (5, 'ep1/lang_en_voice.archive'),
            (6, 'ep1/lang_ja_text.archive'),
            (7, 'content/basegame_3_nightcity.archive'),
        ]
        res = classify_lang_archives(sources)
        self.assertEqual(res['installedTextLanguages'], ['en', 'ja'])
        self.assertEqual(res['installedVoiceLanguages'], ['en'])
        self.assertEqual(res['textLanguagesWithoutVoicePack'], ['ja'])
        self.assertEqual(res['textArchiveCount'], 4)
        self.assertEqual(res['voiceArchiveCount'], 2)

    def test_kickoff_markdown_reflects_completed_p5(self):
        text = (ROOT / 'docs' / 'P6_KICKOFF.md').read_text(encoding='utf-8')
        self.assertIn('**P5 complete**', text)
        self.assertNotIn('on hold', text)

    @unittest.skipUnless(KICKOFF.is_file(), 'Requires the P6 kickoff study')
    def test_generated_p6_kickoff_invariants(self):
        data = json.loads(KICKOFF.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['phase'], 'P6')
        self.assertEqual(data['status'], 'ready-to-start')
        self.assertFalse(data['runtimeClaimsMade'])
        for root in TARGET_ROOTS:
            self.assertIn(root, data['decodedResourceCounts'])
        self.assertGreater(data['decodedResourceCounts']['questQuestResource'], 0)
        self.assertGreater(data['decodedResourceCounts']['questQuestPhaseResource'], 0)
        self.assertGreater(data['decodedResourceCounts']['scnSceneResource'], 0)
        self.assertEqual(data['languageCoverage']['installedVoiceLanguages'], ['en'])
        self.assertEqual(len(data['workPackages']), 5)
        self.assertEqual(len(data['exitCriteria']), 5)


if __name__ == '__main__':
    unittest.main()
