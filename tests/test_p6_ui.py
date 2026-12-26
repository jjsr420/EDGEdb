"""Tests for Phase 6.4 UI, journal, atlas, and style traceability."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'planning' / 'p6-ui.json'


class P6UiTest(unittest.TestCase):
    @unittest.skipUnless(UI.is_file(), 'Requires the P6 UI study')
    def test_generated_p6_ui_invariants(self):
        data = json.loads(UI.read_bytes())
        self.assertEqual(data['schema'], 1)
        self.assertEqual(data['package'], 'P6.4')
        self.assertFalse(data['runtimeClaimsMade'])
        c = data['counts']
        self.assertEqual(c['inkWidgetLibraryResource'], 1702)
        self.assertEqual(c['inkTextureAtlas'], 1355)
        self.assertEqual(c['inkStyleResource'], 208)
        self.assertEqual(c['gameJournalResource'], 3)
        self.assertEqual(c['totalResources'], 3268)
        self.assertGreater(c['libraryItems'], 0)
        self.assertGreater(c['textureSlots'], 0)
        self.assertGreater(c['atlasParts'], 0)
        self.assertGreater(c['styles'], 0)
        self.assertGreater(c['journalEntryChunks'], 0)
        self.assertIsNotNone(data['atlasPartSample'])


if __name__ == '__main__':
    unittest.main()
