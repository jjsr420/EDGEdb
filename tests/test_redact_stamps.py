"""Synthetic SQLite fixtures for ETL-only publication copies."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from tools.redact_stamps import has_stamps, sanitized_copy


STORES = {
    ".local/stock25-" + "a" * 64 + ".sqlite": "sources",
    ".local/stock251-" + "b" * 64 + ".sqlite": "sources",
    ".local/structures/repair-payloads.sqlite": "done",
    ".local/structures/source-files.sqlite": "files",
    ".local/structures/source-integrity.sqlite": "checks",
}
CATALOG = next(iter(STORES))
STAMP = [107, 1700000000000000000, 1234567890123456789, 876543210987654]


class RedactStampTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.source = self.root / "input.sqlite"
        self.target = self.root / "output.sqlite"

    def make_source(self, table, stamps, *, garbage=False):
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("PRAGMA secure_delete=OFF")
            db.execute(f'CREATE TABLE "{table}"(id INTEGER PRIMARY KEY, stamp TEXT, payload BLOB)')
            db.executemany(f'INSERT INTO "{table}" VALUES (?,?,?)',
                           ((index, stamp, b"\x00\xff") for index, stamp in enumerate(stamps)))
            db.execute("CREATE TABLE detail(id INTEGER PRIMARY KEY, note TEXT)")
            db.execute("INSERT INTO detail VALUES (1, 'untouched')")
            if garbage:
                db.execute("INSERT INTO detail VALUES (2, ?)", ("obsolete" * 100 + json.dumps(STAMP),))
                db.execute("DELETE FROM detail WHERE id=2")

    def test_names_are_limited_to_published_stores(self):
        for name in STORES:
            self.assertTrue(has_stamps(name))
        for name in (CATALOG.replace(".local/", ".local/deep/"), CATALOG.upper(), CATALOG + "-wal",
                     ".local/structures/impact.sqlite", ".local/stock25.json", "planning/source-files.json"):
            self.assertFalse(has_stamps(name))
            with self.assertRaises(ValueError):
                sanitized_copy(name, self.source, self.target)

    def test_all_five_stores_keep_size_timestamp_and_unrelated_fields(self):
        for name, table in STORES.items():
            with self.subTest(name=name):
                self.make_source(table, [json.dumps(STAMP), json.dumps(STAMP), "[8,9,10,11]"])
                original = self.source.read_bytes()
                sanitized_copy(name, self.source, self.target)
                self.assertEqual(original, self.source.read_bytes())
                for private in STAMP[2:]:
                    self.assertNotIn(str(private).encode(), self.target.read_bytes())
                with closing(sqlite3.connect(self.target)) as db:
                    rows = db.execute(f'SELECT id,stamp,payload FROM "{table}" ORDER BY id').fetchall()
                    expected = [*STAMP[:2], 0, 0]
                    self.assertEqual([json.loads(r[1]) for r in rows], [expected, expected, [8, 9, 0, 0]])
                    self.assertEqual([r[2] for r in rows], [b"\x00\xff"] * 3)
                    self.assertEqual(db.execute("SELECT * FROM detail").fetchall(), [(1, "untouched")])
                    self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
                self.source.unlink()
                self.target.unlink()

    def test_historical_free_space_and_repeated_exports(self):
        self.make_source("sources", [json.dumps(STAMP)], garbage=True)
        original = self.source.read_bytes()
        device = str(STAMP[2]).encode()
        self.assertGreater(original.count(device), 1)
        sanitized_copy(CATALOG, self.source, self.target)
        sanitized_copy(CATALOG, self.source, self.root / "repeat.sqlite")
        sanitized_copy(CATALOG, self.target, self.root / "again.sqlite")
        clean = self.target.read_bytes()
        self.assertNotIn(device, clean)
        self.assertNotIn(str(STAMP[3]).encode(), clean)
        self.assertEqual(original, self.source.read_bytes())
        self.assertEqual(clean, (self.root / "repeat.sqlite").read_bytes())
        self.assertEqual(clean, (self.root / "again.sqlite").read_bytes())

    def test_invalid_stamps_sidecars_and_existing_outputs_fail_closed(self):
        for stamps in ([], [None], ["{}"], ["[1,2,3]"], ["[1,true,3,4]"], ["not JSON"]):
            self.make_source("sources", stamps)
            with self.assertRaises(ValueError):
                sanitized_copy(CATALOG, self.source, self.target)
            self.assertFalse(self.target.exists())
            self.source.unlink()
        self.make_source("sources", [json.dumps(STAMP)])
        original = self.source.read_bytes()
        with self.assertRaises(FileExistsError):
            sanitized_copy(CATALOG, self.source, self.source)
        self.assertEqual(self.source.read_bytes(), original)
        for suffix in ("-wal", "-journal"):
            sidecar = Path(str(self.source) + suffix)
            sidecar.touch()
            with self.assertRaises(ValueError):
                sanitized_copy(CATALOG, self.source, self.target)
            sidecar.unlink()
        self.assertFalse(self.target.exists())

    def test_unexpected_live_identity_elsewhere_prevents_release(self):
        self.make_source("sources", [json.dumps(STAMP)])
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("UPDATE detail SET note=?", (json.dumps(STAMP),))
        with self.assertRaisesRegex(ValueError, "Residual"):
            sanitized_copy(CATALOG, self.source, self.target)
        self.assertFalse(self.target.exists())
