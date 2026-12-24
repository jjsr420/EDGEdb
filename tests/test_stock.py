"""Exercise the production scanner and publication path with tiny local fixtures."""

import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from edgedb import stock, storage
from edgedb.compare import compare
from edgedb.names import depot_id
from tests.test_rdar import make_archive


def keys(db):
    return {row[0] for row in db.execute('SELECT DISTINCT k FROM providers')}


class StockTests(unittest.TestCase):
    def setUp(self):
        from tests.game_fixture import use_fixture
        use_fixture(self)
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.home = self.folder / "catalogs"
        self.game = self.folder / "synthetic"
        self.pc = self.game / "archive" / "pc"
        self.base = self.pc / "content" / "a.archive"
        self.base.parent.mkdir(parents=True)
        self.base.write_bytes(make_archive())
        usage = self.enterContext(patch("edgedb.stock.shutil.disk_usage"))
        self.disk = SimpleNamespace(free=stock.MIN_FREE * 2)
        usage.return_value = self.disk

    def scan(self, **options):
        return stock.scan(self.home, "test", self.game, **options)

    def reader(self):
        path = storage.current(self.home, "test")
        return closing(storage.open_readonly(path))

    def add_ep1(self):
        extra = self.pc / "ep1" / "b.ARCHIVE"
        extra.parent.mkdir()
        extra.write_bytes(make_archive(middle_id=73))
        return extra

    def test_physical_rows_scoped_dependencies_and_distinct_counts(self):
        self.add_ep1()
        for ignored in ("mod/test.archive", "content/nested/x.archive", "content/junk.bin"):
            file = self.pc / ignored
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"ignore me")
        cache = self.game / "r6" / "cache" / "final.redscripts"
        cache.parent.mkdir(parents=True)
        cache.write_bytes(b"opaque")
        inputs = {f: f.read_bytes() for f in self.game.rglob("*") if f.is_file()}
        info = self.scan()
        self.assertEqual(info["unparsedCaches"], ["final.redscripts"])
        expected = dict(sources=2, rows=6, distinct=3, perArchiveDistinct=4, repeats=2,
                        named=0, edges=6, build="unknown")
        self.assertEqual({k: info[k] for k in expected}, expected)
        with self.reader() as db:
            self.assertEqual(keys(db), {"depot:42", "depot:73", "depot:18446744073709551615"})
            deps = db.execute(
                "SELECT ordinal,pos,dst FROM edges WHERE sid=1 ORDER BY pos"
            )
            self.assertEqual([tuple(row) for row in deps], [
                (0, 0, "depot:42"),
                (0, 1, "depot:18446744073709551614"),
                (1, 2, "depot:18446744073709551615"),
            ])
            stored = db.execute("SELECT v FROM meta WHERE k='info'").fetchone()[0]
            self.assertEqual(json.loads(stored), info)
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM edges")
        self.assertEqual(inputs, {f: f.read_bytes() for f in self.game.rglob("*") if f.is_file()})

    def test_pause_resume_and_clean_rebuild_agree(self):
        self.add_ep1()
        partial = self.scan(pause_after=1)
        self.assertTrue(partial["paused"])
        self.assertEqual(partial["checkpoint"], 1)
        self.assertEqual(storage.published(self.home), {})
        progress = []
        result = self.scan(progress=lambda *args: progress.append(args))
        self.assertEqual(progress[:2], [
            (1, "content/a.archive", True), (2, "ep1/b.ARCHIVE", False),
        ])
        self.assertEqual(result["rows"], 6)
        with self.reader() as old:
            self.assertEqual(self.scan(), result)
            self.assertEqual(self.scan(clean=True), result)
            self.assertEqual(len(keys(old)), 3)
        self.assertEqual(len(list(self.home.glob("*.sqlite"))), 1)

    def test_keyboard_interrupt_retains_completed_sources(self):
        self.add_ep1()

        def interrupt(*args):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.scan(progress=interrupt)
        self.assertEqual(storage.published(self.home), {})
        with patch.object(stock, "append_rows", wraps=stock.append_rows) as append:
            self.assertEqual(self.scan()["rows"], 6)
            self.assertEqual(append.call_count, 1)

    def test_changed_checkpoint_with_identical_file_stamp(self):
        self.scan(pause_after=1)
        before = self.base.stat()
        self.base.write_bytes(make_archive(middle_id=777))
        os.utime(self.base, ns=(before.st_atime_ns, before.st_mtime_ns))
        with self.assertRaisesRegex(ValueError, "Index changed since checkpoint"):
            self.scan()
        self.assertEqual(storage.published(self.home), {})
        self.scan(clean=True)
        with self.reader() as db:
            self.assertIn("depot:777", keys(db))

    def test_reader_stays_pinned_across_failure_and_new_publication(self):
        original = self.scan()
        with self.reader() as pinned:
            old_path = storage.current(self.home, "test")
            extra = self.add_ep1()
            extra.write_bytes(b"broken")
            with self.assertRaisesRegex(ValueError, "ep1/b.ARCHIVE"):
                self.scan()
            self.assertEqual(storage.current(self.home, "test"), old_path)
            self.assertEqual(keys(pinned), {"depot:42", "depot:18446744073709551615"})
            extra.write_bytes(make_archive(middle_id=73))
            updated = self.scan()
            self.assertNotEqual(updated["snapshot"], original["snapshot"])
            with self.reader() as fresh:
                self.assertEqual(keys(fresh) - keys(pinned), {"depot:73"})
                self.assertEqual(keys(pinned) - keys(fresh), set())
            self.assertTrue(old_path.exists())

    def test_changed_inputs_before_publish_invalidate_stage(self):
        self.scan()
        old_path = storage.current(self.home, "test")

        def change_inputs(sid, name, resumed):
            if name == "content/a.archive":
                self.add_ep1()

        with self.assertRaisesRegex(ValueError, "Input set changed"):
            self.scan(progress=change_inputs)
        self.assertEqual(storage.current(self.home, "test"), old_path)
        with patch.object(stock, "append_rows", wraps=stock.append_rows) as append:
            result = self.scan()
            self.assertEqual(append.call_count, 2)
            self.assertEqual(result["distinct"], 3)

    def test_compare_uses_physical_counts_and_distinct_ids_separately(self):
        self.scan()
        before = storage.current(self.home, "test")
        self.base.write_bytes(make_archive(middle_id=64))
        self.add_ep1()
        self.scan()
        after = storage.current(self.home, "test")
        diff = compare(before, after)
        # The max unsigned ID remains. A second occurrence in ep1 changes
        # both its provider list and its multiset of stored digest fields.
        expected = dict(common=1, leftOnly=1, rightOnly=2, changedProviders=1,
                        changedDigests=1, changedIndexes=1, changedPathIdSets=1)
        self.assertEqual({k: diff[k] for k in expected}, expected)
        self.assertEqual(diff["addedSources"], ["ep1/b.ARCHIVE"])
        self.assertEqual(diff["examples"]["leftOnly"], ["depot:42"])
        self.assertEqual(diff["examples"]["rightOnly"], ["depot:64", "depot:73"])
        self.assertEqual(diff["archiveChanges"]["content/a.archive"]["leftOnly"], 1)
        self.assertEqual(compare(after, before)["removedSources"], ["ep1/b.ARCHIVE"])
        self.assertEqual(compare(after, after)["archiveChanges"], {})

    def test_names_are_exact_deduplicated_and_provenanced(self):
        path = r"vehicle\test.mesh"
        key = depot_id(path)
        self.base.write_bytes(make_archive(middle_id=int(key)))
        names = self.folder / "paths.txt"
        data = f"{path}\n{path}\n{path.upper()}\nunused\n".encode()
        names.write_bytes(data)
        result = self.scan(dictionaries=[names])
        self.assertEqual(result["named"], 1)
        digest = hashlib.sha256(data).hexdigest()
        self.assertEqual(result["dictionaries"], [["paths.txt", digest]])
        with self.reader() as db:
            self.assertEqual([tuple(r) for r in db.execute("SELECT k,name,origin FROM names")],
                             [("depot:" + key, path, "paths.txt@" + digest)])
        old_path = storage.current(self.home, "test")
        names.write_bytes(b"broken\0line")
        with self.assertRaisesRegex(ValueError, "dictionary line"):
            self.scan(dictionaries=[names])
        self.assertEqual(old_path, storage.current(self.home, "test"))
        names.write_bytes(b"another\n")
        self.assertEqual(self.scan(dictionaries=[names])["named"], 0)

    def test_rejected_dictionary_contents_never_leak_into_resumed_scan(self):
        self.base.write_bytes(make_archive(middle_id=int(depot_id("known.mesh"))))
        names = self.folder / "names.txt"
        names.write_bytes(b"other.mesh")

        def change_dictionary(*args):
            names.write_bytes(b"known.mesh")

        with self.assertRaises(ValueError):
            self.scan(dictionaries=[names], progress=change_dictionary)
        self.assertEqual(storage.published(self.home), {})
        names.write_bytes(b"other.mesh")
        self.assertEqual(self.scan(dictionaries=[names])["named"], 0)
        with self.reader() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM names").fetchone()[0], 0)

    def test_invalid_scope_and_ids_and_space_floor(self):
        for catalog in ["demo", "../bad", "Mixed", "test/catalog", ""]:
            with self.subTest(catalog=catalog), self.assertRaises(ValueError):
                stock.scan(self.home, catalog, self.game)
        self.disk.free = stock.MIN_FREE - 1
        with self.assertRaises(OSError):
            self.scan()
        self.assertEqual(storage.published(self.home), {})
        self.base.unlink()
        with self.assertRaisesRegex(ValueError, "No stock archives"):
            self.scan()
        with self.assertRaisesRegex(ValueError, "archive/pc/content"):
            stock.scan(self.home, "test", self.folder)

    def test_single_writer_and_failed_publication_check(self):
        with storage.Build(self.home, "test", {}) as first:
            with self.assertRaises(OSError):
                with storage.Build(self.home, "test", {}):
                    self.fail("second writer acquired the same catalog")
            first.publish({"items": 1}, ["one"])
        old = storage.current(self.home, "test")

        def reject():
            raise ValueError("unexpected inputs")

        with storage.Build(self.home, "test", {"revised": True}) as replacement:
            with self.assertRaisesRegex(ValueError, "unexpected inputs"):
                replacement.publish({"items": 2}, ["two"], reject)
        self.assertEqual(storage.current(self.home, "test"), old)
        with storage.Build(self.home, "test", {}) as conflicting:
            with self.assertRaisesRegex(ValueError, "Inconsistent results"):
                conflicting.publish({"items": 3}, ["one"])
        self.assertEqual(storage.current(self.home, "test"), old)


if __name__ == "__main__":
    unittest.main()
