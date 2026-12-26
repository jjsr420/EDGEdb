"""Synthetic publication records only. Never read a local profile or saved game."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import sanitize_publication as scrub


class ProfileRedaction(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.plan = self.root / "planning"
        self.plan.mkdir()
        self.data = {
            "note": r"Windows backup at C:\Users\Example Person\Saved Games\Game-backup (3 files).",
            "ownerNote": "Scene rendered.",
            "approval": True,
            "sha256": "3"*64,
            "game": r"D:\Games\game\bin\x64\app.exe",
            "depot": r"ep1\users\sample\sample.world",
            "public": "C:/Users/Public/game",
            "runtimeClaimsMade": True,
            "counts": {"observed": 1, "unobserved": 14},
        }
        self.raw = (json.dumps(self.data, indent=2) + "\n").replace("\n", "\r\n").encode()
        self.subject = self.plan / "observation.json"
        self.subject.write_bytes(self.raw)

    def test_preview_apply_idempotent_and_duplicate(self):
        nested = self.plan / scrub.NESTED
        nested.parent.mkdir()
        nested.write_bytes(self.raw)
        unrelated = nested.parent/"unrelated.json"
        unrelated.write_bytes(self.raw)
        pointer = self.root / ".local/stock251.json"
        pointer.parent.mkdir()
        pointer.write_bytes(b'{"schema":1, "snapshot":"unchanged"}')
        preview = scrub.sanitize(self.plan)
        self.assertFalse(preview["applied"])
        self.assertEqual(preview["checked"], 3)
        self.assertEqual(len(preview["changed"]), 2)
        self.assertNotIn("Example Person", str(preview))
        self.assertEqual(self.subject.read_bytes(), self.raw)
        result = scrub.sanitize(self.plan, apply=True)
        self.assertEqual(result["changed"], preview["changed"])
        expected = self.raw.replace(rb'C:\\Users\\Example Person', b'%USERPROFILE%')
        self.assertEqual(self.subject.read_bytes(), expected)
        self.assertEqual(nested.read_bytes(), expected)
        self.assertEqual(unrelated.read_bytes(), self.raw)
        self.assertEqual(pointer.read_bytes(), b'{"schema":1, "snapshot":"unchanged"}')
        self.assertEqual(scrub.sanitize(self.plan, apply=True)["changed"], [])

    def test_escaped_nested_profile_and_game_names(self):
        data = {"path": "z:/users/Synthetic Account/My Game", "nested": json.dumps(self.data),
                "name": "users/name", "game": "ep1/users/character/file.world",
                "other": r"X:\Data\Users\Example Person\Tool", "user": "user input"}
        expected = dict(data, path="%USERPROFILE%/My Game", nested=json.dumps(self.data).replace(
            r"C:\\Users\\Example Person", "%USERPROFILE%"))
        self.assertEqual(json.loads(scrub.redact(json.dumps(data).encode())), expected)

    def test_exact_hash_chain_is_rebound_but_historical_pins_stay(self):
        def digest(path):
            return sha256(path.read_bytes()).hexdigest()
        source = self.plan / "sources.json"
        report = self.plan / "report.json"
        source.write_text(json.dumps({"actual": digest(self.subject), "historical": "d"*64}))
        report.write_text(json.dumps({"source": digest(source), "approval": True}))
        result = scrub.sanitize(self.plan, apply=True)
        self.assertEqual(len(result["changed"]), 3)
        self.assertEqual(json.loads(source.read_bytes()),
                         {"actual": digest(self.subject), "historical": "d"*64})
        self.assertEqual(json.loads(report.read_bytes()), {"source": digest(source), "approval": True})

    def test_recovers_preceding_edits_on_write_failure(self):
        other = self.plan / "second.json"
        other.write_bytes(self.raw)
        replace = scrub.replace_bytes
        def fail(path, old, new):
            if path == other:
                raise OSError("simulated failure")
            replace(path, old, new)
        with patch.object(scrub, "replace_bytes", side_effect=fail), self.assertRaises(OSError):
            scrub.sanitize(self.plan, apply=True)
        self.assertEqual(self.subject.read_bytes(), self.raw)
        self.assertEqual(other.read_bytes(), self.raw)
        self.assertEqual(set(self.plan.iterdir()), {self.subject, other})
