"""Synthetic publication records only. Never read a local profile or saved game."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import sanitize_publication as scrub


class PublicPublication(unittest.TestCase):
    def publish(self, name, doc):
        data = (json.dumps(doc) + "\n").encode()
        clean = scrub.public_redact(name, data)
        self.assertEqual(clean, scrub.public_redact(name, clean))
        self.assertNotIn(b"private-marker", clean)
        return json.loads(clean)

    def test_directive_is_not_new_evidence(self):
        out = self.publish("owner-close-2026-12-23.json", {
            "verbatimOrder": ["private-marker"], "scope": {"openRecordsAtClose": 3},
            "runtimeClaimsMade": False})
        self.assertNotIn("verbatimOrder", out)
        self.assertIn("requested closure", out["decision"])
        self.assertIn("no new", out["decision"])
        self.assertFalse(out["runtimeClaimsMade"])
        self.assertEqual(out["scope"], {"openRecordsAtClose": 3})

    def test_observation_notes_slot_and_event_repeats(self):
        events = ["trigger-ignored", "verdict-received", "saves-snapshot-before",
                  "saves-snapshot-after", "save-loaded"]
        for name in ("p4-r1-lipsync-observation.json", "p4-r1-atlas-observation.json",
                     "p4-r1-material-sweep.json", "p4-r1-proxy-gates.json"):
            with self.subTest(name=name):
                doc = {"subject": {"save": "private-marker", "scene": "scene"},
                       "ownerNote": "private-marker", "ownerVerdict": "observed",
                       "savesNote": "private-marker", "savesUnchanged": False,
                       "events": [{"event": tag, "detail": "private-marker"} for tag in events]
                                 + [{"event": "scan", "detail": "technical count"}]}
                clean = self.publish(name, doc)
                self.assertNotIn("ownerNote", clean)
                self.assertEqual(clean["ownerVerdict"], "observed")
                self.assertFalse(clean["savesUnchanged"])
                self.assertEqual(clean["events"][-1], doc["events"][-1])
                self.assertEqual(clean["subject"]["scene"], "scene")

    def test_p8_nested_witness_and_projection(self):
        witness = {"savesBefore": {"count": 5, "digest": "private-marker"},
                   "savesAfter": {"count": 5, "digest": "private-marker"},
                   "savesUnchanged": True, "sessionId": "experiment"}
        expected = {"savesUnchanged": True, "sessionId": "experiment"}
        self.assertEqual(self.publish("p8-observation.json", witness), expected)
        exit_doc = {"checks": [{"witness": witness}, {"witness": [{"k": "technical"}]}],
                    "predictions": [{"id": "example", "label": "unobserved", "sessionId": None}],
                    "allChecksPassed": True}
        cleaned = self.publish("p8-exit.json", exit_doc)
        self.assertEqual(cleaned["checks"][0]["witness"], expected)
        self.assertEqual(cleaned["checks"][1], exit_doc["checks"][1])
        self.assertEqual(cleaned["predictions"], exit_doc["predictions"])
        self.assertTrue(cleaned["allChecksPassed"])

    def test_partial_verdict_repeats_leave_the_technical_scope(self):
        proxy = self.publish("p4-r1-proxy-gates.json", {
            "reason": "Surveyed gates and walked into them - private-marker. Scope unchanged.",
            "clarification": "Owner tested multiple city gates: private-marker. Controls kept."})
        self.assertTrue(proxy["reason"].endswith("Scope unchanged."))
        self.assertTrue(proxy["clarification"].endswith("Controls kept."))
        lips = self.publish("p4-r1-lipsync-observation.json", {
            "reason": "The absent legacy request twin loaded and private-marker "
                      "(owner verdict, labelled observed); original controls.",
            "outcomeBasis": "Owner visual verdict (private-marker) + positive control"})
        self.assertTrue(lips["reason"].endswith("original controls."))
        self.assertTrue(lips["outcomeBasis"].endswith("+ positive control"))
        boundaries = self.publish("p4-r1-boundaries.json", {"experiments": [
            {"postObservation": {"note": "Tested gates (gate_decorative): private-marker. Technical scope."}}]})
        self.assertTrue(boundaries["experiments"][0]["postObservation"]["note"].endswith("Technical scope."))

    def test_directories_and_slots_do_not_identify_installations(self):
        clean = self.publish("p4-r1-boundaries.json", {"experiments": [
            {"amendment": {"reach": "Load ManualSave-000 (private-marker) and run the scan."}}]})
        self.assertEqual(clean["experiments"][0]["amendment"]["reach"], "Load a local save and run the scan.")
        clean = self.publish("p4-r2-boundaries.json", {"shared": {"declaredEnvironment": [
            {"name": "overlay", "restore": "Restore from F:/test/private-marker-backup/"}]}})
        self.assertEqual(clean["shared"]["declaredEnvironment"][0]["name"], "overlay")

    def test_unmodified_bytes_preserved(self):
        raw = b'{"key": "ep1\\\\users\\\\sample", "n": 18446744073709551615}\r\n'
        for name in ("classifications.json", "p6-anim-join.json", "p8-exit.json", "stock251.json"):
            self.assertEqual(scrub.public_redact(name, raw), raw)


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

    def test_export_copy_preview_and_apply(self):
        witness = self.plan / "p8-observation.json"
        data = {"savesBefore": {"digest": "private-marker"}, "savesUnchanged": True}
        original = json.dumps(data).encode()
        witness.write_bytes(original)
        reference = self.plan / "study.json"
        reference.write_text(json.dumps({"source": sha256(original).hexdigest()}))
        self.assertNotIn("planning/p8-observation.json", scrub.sanitize(self.plan)["changed"])
        preview = scrub.sanitize(self.plan, public=True)
        self.assertEqual(preview["checked"], 3)
        self.assertEqual(len(preview["changed"]), 3)
        self.assertEqual(witness.read_bytes(), original)
        self.assertNotIn("private-marker", str(preview))
        actual = scrub.sanitize(self.plan, public=True, apply=True)
        self.assertEqual(actual["changed"], preview["changed"])
        self.assertEqual(json.loads(witness.read_bytes()), {"savesUnchanged": True})
        self.assertEqual(json.loads(reference.read_bytes())["source"], sha256(witness.read_bytes()).hexdigest())
        self.assertEqual(scrub.sanitize(self.plan, public=True)["changed"], [])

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
