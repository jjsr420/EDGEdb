"""Tests for Phase 6.3 dialogue/language coverage."""
import json
from pathlib import Path
import unittest

from edgedb.p6_presentation import classify_dialogue_availability

ROOT = Path(__file__).resolve().parents[1]
PRES = ROOT / 'planning' / 'p6-presentation.json'


class P6PresentationTest(unittest.TestCase):
    def test_distinguishes_missing_pack_from_missing_key(self):
        installed = {'en'}
        keys = {'en': {'depot:123'}}
        self.assertEqual(classify_dialogue_availability(installed, keys, 'en', 'depot:123'), 'present')
        self.assertEqual(classify_dialogue_availability(installed, keys, 'en', 'depot:999'), 'missing-dialogue-key')
        self.assertEqual(classify_dialogue_availability(installed, keys, 'de', 'depot:123'), 'missing-language-pack')

    @unittest.skipUnless(PRES.is_file(), 'Requires the P6 presentation study')
    def test_generated_p6_presentation_invariants(self):
        data = json.loads(PRES.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['package'], 'P6.3')
        self.assertFalse(data['runtimeClaimsMade'])
        self.assertEqual(data['archiveCount'], 40)
        self.assertEqual(len(data['installedTextLanguages']), 19)
        self.assertEqual(data['installedVoiceLanguages'], ['en'])
        self.assertEqual(len(data['textLanguagesWithoutVoicePack']), 18)
        w = data['availabilityWitness']
        self.assertEqual(w['enPresentCheck'], 'present')
        self.assertEqual(w['enMissingKeyCheck'], 'missing-dialogue-key')
        self.assertEqual(w['jaMissingPackCheck'], 'missing-language-pack')


if __name__ == '__main__':
    unittest.main()
