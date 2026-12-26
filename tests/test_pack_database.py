"""Small synthetic ETL inputs and hostile ZIP entries. No private files used."""
from contextlib import closing, redirect_stderr
from hashlib import sha256
import io
import json
from pathlib import Path
import sqlite3
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import warnings
import zipfile

from tools import pack_database as pack


class PrivatePack(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stderr(io.StringIO()))
        self.base = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.root = self.base / "source"
        self.output = self.base / "pack.zip"
        self.target = self.base / "extracted"
        for name in pack.REQUIRED | {".local/structures/study.sqlite", "planning/other.json"}:
            self.put(name, b'{"test":true}')
        for tag in pack.CATALOGS:
            snap = sha256(tag.encode()).hexdigest()
            pointer = {"schema": 1, "snapshot": snap}
            self.put(f".local/{tag}.json", json.dumps(pointer).encode())
            ledger = f"ledger {tag}".encode()
            self.put(f".local/deep/{tag}-{'0'*64}.sqlite", b"obsolete")
            self.put(f".local/deep/{tag}-{'a'*64}.sqlite", ledger)
            info = dict(id=tag, snapshot=snap, deep={"ledger": sha256(ledger).hexdigest()})
            with closing(sqlite3.connect(self.root / f".local/{tag}-{snap}.sqlite")) as db:
                db.execute("CREATE TABLE meta(k,v)")
                db.execute("INSERT INTO meta VALUES ('info',?)", (json.dumps(info),))
                db.execute("CREATE TABLE sources(stamp text)")
                db.execute("INSERT INTO sources VALUES ('[15, 123, 0, 0]')")
                db.commit()

    def put(self, name, data):
        file = self.root / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_bytes(data)
        return file

    def test_roundtrip_only_explicit_inputs(self):
        for name in (".env", "planning/private/session.json", "planning/other.jsonl",
                     ".local/structures/a.stage.sqlite", ".local/structures/a.sqlite-journal",
                     ".local/pgdata/other.sqlite", ".local/structures-excluded/work.sqlite",
                     ".local/session-media/test", ".local/HANDOFF.md", ".local/p6/other.sqlite",
                     ".local/structures/stock25-" + "c"*64 + ".sqlite",
                     ".local/stock251-" + "d"*64 + ".sqlite"):
            self.put(name, b"excluded")
        self.target.mkdir()
        manifest = pack.create(self.root, self.output)
        self.assertEqual(manifest["counts"], dict(pointers=2, catalogs=2, deep=2, p6=2,
                                                  p7=1, structures=1, planning=5))
        self.assertEqual(manifest["fileCount"], 15)
        self.assertEqual(pack.extract(self.output, self.target), manifest)
        self.assertEqual(pack.verify_directory(self.target), manifest)
        self.assertNotIn(str(self.root), (self.target / "manifest.json").read_text())
        for item in manifest["files"]:
            data = (self.target / item["path"]).read_bytes()
            self.assertEqual(data, (self.root / item["path"]).read_bytes())
            self.assertNotIn(data, (b"excluded", b"obsolete"))
        changed = self.target / "planning/other.json"
        changed.write_bytes(b"x" * changed.stat().st_size)
        with self.assertRaisesRegex(ValueError, "Checksum"):
            pack.verify_directory(self.target)

    def test_profile_path_blocks_packing_and_original_stamp_is_untouched(self):
        from tools.sanitize_publication import sanitize
        path = self.put("planning/other.json", json.dumps({"note": "D:/Users/DemoOwner/Saved Games"}).encode())
        with self.assertRaisesRegex(ValueError, "profile path"):
            pack.create(self.root, self.output)
        self.assertFalse(self.output.exists())
        self.assertIn(b"DemoOwner", path.read_bytes())
        sanitize(path.parent, apply=True)
        source = next((self.root / ".local").glob("stock25-*.sqlite"))
        with closing(sqlite3.connect(source)) as db:
            db.execute("UPDATE sources SET stamp='[15, 123, 77111, 88222]'")
            db.commit()
        old = source.read_bytes()
        pack.create(self.root, self.output)
        self.assertEqual(source.read_bytes(), old)
        pack.extract(self.output, self.target)
        self.assertNotIn(b"DemoOwner", (self.target / "planning/other.json").read_bytes())
        with closing(sqlite3.connect(self.target / ".local" / source.name)) as db:
            self.assertEqual(json.loads(db.execute("SELECT stamp FROM sources").fetchone()[0]), [15, 123, 0, 0])

    def test_historical_stage_requires_exact_file_and_digest(self):
        self.put(".local/structures/" + pack.PINNED_STAGE, b"wrong")
        self.put(".local/structures/" + pack.PINNED_STAGE + "-journal", b"obsolete journal")
        with self.assertRaisesRegex(ValueError, "pinned SHA"):
            pack.create(self.root, self.output)
        self.assertFalse(self.output.exists())
        with patch.object(pack, "STAGE_HASH", sha256(b"wrong").hexdigest()):
            self.assertEqual(pack.create(self.root, self.output)["counts"]["structures"], 2)
            pack.extract(self.output, self.target)
            self.assertFalse((self.target / ".local/structures" / (pack.PINNED_STAGE + "-journal")).exists())

    def test_invalid_pointer_and_new_sidecars_fail_closed(self):
        pack.create(self.root, self.output)
        pack.extract(self.output, self.target)
        (self.target / ".local/p7/world.sqlite-wal").write_bytes(b"unverified")
        with self.assertRaisesRegex(ValueError, "Close active"):
            pack.verify_directory(self.target)
        self.put(".local/stock25.json", b'{"schema":1, "snapshot":"../../../extra"}')
        with self.assertRaisesRegex(ValueError, "Invalid pointer"):
            pack.create(self.root, self.base / "another.zip")

    def test_wrong_ledger_is_not_accepted_even_as_sole_candidate(self):
        ledger = self.root / (".local/deep/stock25-" + "a"*64 + ".sqlite")
        ledger.unlink()
        with self.assertRaisesRegex(ValueError, "pinned SHA"):
            pack.create(self.root, self.output)
        self.assertFalse(self.output.exists())

    def test_never_overwrite_or_merge(self):
        pack.create(self.root, self.output)
        original = self.output.read_bytes()
        with self.assertRaisesRegex(ValueError, "exists"):
            pack.create(self.root, self.output)
        self.assertEqual(self.output.read_bytes(), original)
        self.target.mkdir()
        old = self.target / "important"
        old.write_bytes(b"retain")
        with self.assertRaisesRegex(ValueError, "empty"):
            pack.extract(self.output, self.target)
        self.assertEqual(old.read_bytes(), b"retain")

    def test_bad_zip_never_publishes_staging(self):
        pack.create(self.root, self.output)
        for name in ("../escaped", "planning/../escaped", "/absolute", "planning/a.json:fork",
                     r"planning\file.json", "planning/NUL.json", "planning/other.json",
                     "planning/OTHER.json", "planning/symlink.json", "manifest.json"):
            with self.subTest(name=name):
                data = io.BytesIO(self.output.read_bytes())
                with zipfile.ZipFile(data, "a") as archive, warnings.catch_warnings():
                    warnings.simplefilter("ignore", UserWarning)
                    entry = zipfile.ZipInfo(name)
                    if name == "planning/symlink.json":
                        entry.external_attr = stat.S_IFLNK << 16
                    archive.writestr(entry, b"abuse")
                with self.assertRaises(ValueError):
                    pack.extract(data, self.target)
                self.assertFalse(self.target.exists())
                self.assertFalse((self.base/"escaped").exists())

    def test_same_size_corruption_with_valid_zip_crc(self):
        pack.create(self.root, self.output)
        tampered = self.base / "modified.zip"
        with zipfile.ZipFile(self.output) as source, zipfile.ZipFile(tampered, "w") as dest:
            for name in source.namelist():
                data = source.read(name)
                dest.writestr(name, b"x"*len(data) if name == "planning/other.json" else data)
        with self.assertRaisesRegex(ValueError, "Checksum"):
            pack.extract(tampered, self.target)
        self.assertFalse(self.target.exists())

    def test_links_and_uncommitted_writes_are_excluded(self):
        linked = self.root / "planning/other.json"
        # Windows sandboxes may forbid creating hard links even within a test folder.
        metadata = SimpleNamespace(st_mode=stat.S_IFREG, st_nlink=2)
        with patch.object(Path, "lstat", return_value=metadata), self.assertRaisesRegex(ValueError, "unlinked"):
            pack.check_path(linked)
        self.put(".local/structures/study.sqlite-wal", b"pending")
        with self.assertRaisesRegex(ValueError, "Close active"):
            pack.create(self.root, self.output)
