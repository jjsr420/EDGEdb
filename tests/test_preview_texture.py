"""Focused, synthetic tests for the read-only texture preview helper."""

from __future__ import annotations

from contextlib import redirect_stdout
from hashlib import sha1, sha256
import io
import json
import os
import sqlite3
import struct
from tempfile import TemporaryDirectory
import unittest
from pathlib import Path
from unittest.mock import patch
import zlib

from edgedb import preview
from edgedb.preview import PreviewError, preview_texture
from edgedb.rdar import read_archive
from edgedb.stock import stamp

CATALOG = "stock251"
SNAPSHOT = "a" * 64
REAL_VERIFY_DECODER = preview.verify_decoder
REAL_RESOLVE_BRIDGE = preview.resolve_bridge
BUILD = "3.0.5832351"
KEY = "depot:123456789"
XBM_NAME = r"base\test\sample.xbm"
ARCHIVE_REL = "content/sample.archive"


def pack_kark(data: bytes) -> bytes:
    return b"KARK" + struct.pack("<I", len(data)) + data


def fake_decode_kark(payload: bytes, max_size: int) -> bytearray:
    if len(payload) <= 8 or payload[:4] != b"KARK":
        raise ValueError("Expected a KARK block")
    size = int.from_bytes(payload[4:8], "little")
    if not 0 < size <= max_size:
        raise ValueError("KARK size exceeds the read budget")
    if len(payload) - 8 != size:
        raise ValueError("KARK decompression failed")
    return bytearray(payload[8:])


def make_png(width: int = 4, height: int = 3) -> bytes:
    def chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        preview.PNG_SIGNATURE
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes((width * 4 + 1) * height)))
        + chunk(b"IEND", b"")
    )


def build_rdar(decoded_segments, compress_flags, row_digest=None):
    """Build a one-row RDAR v12 archive with the given decoded segments."""
    payload = bytearray()
    entries = []
    stored_segments = []
    pos = 40
    for data, compressed in zip(decoded_segments, compress_flags):
        stored = pack_kark(data) if compressed else data
        stored_segments.append(stored)
        entries.append((pos, len(stored), len(data)))
        payload += stored
        pos += len(stored)
    if row_digest is None:
        # The archive digest covers the decoded first segment plus the stored
        # (possibly compressed) later CR2W buffer segments.
        row_digest = sha1(decoded_segments[0] + b"".join(stored_segments[1:])).digest()
    index_offset = 40 + len(payload)
    digest = row_digest if len(row_digest) == 20 else bytes.fromhex(row_digest)
    row = struct.pack("<QQIIIII20s", int(KEY[6:]), 0, 0, 0, len(entries), 0, 0, digest)
    segments = b"".join(struct.pack("<QII", *entry) for entry in entries)
    tables = row + segments
    prefix = struct.pack("<IIQIII", 8, 20 + len(tables), 0, 1, len(entries), 0)
    index = prefix + tables
    header = struct.pack("<4sIQIQIQ", b"RDAR", 12, index_offset, len(index), 0, 0, index_offset + len(index))
    return header + bytes(payload) + index, digest.hex(), sum(entry[1] for entry in entries), sum(entry[2] for entry in entries)


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        self.home = self.tmp / "local"
        self.home.mkdir()
        self.root = self.tmp / "game"
        (self.root / "bin/x64").mkdir(parents=True)
        (self.root / "bin/x64/Cyberpunk2077.exe").write_bytes(b"synthetic exe")
        self.archive_path = self.root / "archive/pc" / ARCHIVE_REL
        self.archive_path.parent.mkdir(parents=True)
        self.out_dir = self.tmp / "out"
        self.out_dir.mkdir()
        self.out_png = self.out_dir / "preview.png"
        self.bridge_dir = self.tmp / "bridge"
        self.bridge_dir.mkdir()
        self.png = make_png(4, 3)
        self.bridge_calls = []
        self.enterContext(patch("edgedb.preview.version", return_value=BUILD))
        self.enterContext(patch("edgedb.preview.decode_kark", side_effect=fake_decode_kark))
        self.enterContext(
            patch(
                "edgedb.preview.resolve_bridge",
                return_value=(self.bridge_dir, self.bridge_dir / "REDbridge.exe"),
            )
        )
        self.enterContext(
            patch("edgedb.preview.verify_decoder", side_effect=lambda base, exe=None: exe or base / "REDbridge.exe")
        )

        def fake_render(exe, xbm_path, png_path, *, timeout=60):
            self.bridge_calls.append(xbm_path.read_bytes())
            png_path.write_bytes(self.png)
            return {"version": "0.24.0", "wolvenKit": "10.0.0"}

        self.enterContext(patch("edgedb.preview.render_with_bridge", side_effect=fake_render))

    def write_fixture(self, *, segments=None, compress=None, names=None, digest_bytes=None, no_provider=False):
        if segments is None:
            segments = [b"CR2W" + b"header" * 20, b"\x80" * 64]
        if compress is None:
            compress = [True, False]
        if names is None:
            names = [XBM_NAME]
        data, digest_hex, stored_total, raw_total = build_rdar(segments, compress, digest_bytes)
        self.archive_path.write_bytes(data)
        self.archive_bytes = data
        self.digest_hex = digest_hex
        self.raw_total = raw_total
        self.stored_total = stored_total
        arc = read_archive(self.archive_path)
        source = {
            "id": 1,
            "name": ARCHIVE_REL,
            "stamp": json.dumps(stamp(self.archive_path)),
            "header": arc.header_sha256,
            "idx": arc.index_sha256,
            "size": arc.size,
            "total": len(arc.rows),
        }
        db_path = self.home / f"{CATALOG}-{SNAPSHOT}.sqlite"
        if db_path.exists():
            db_path.unlink()
        con = sqlite3.connect(db_path)
        try:
            con.executescript(
                """
                CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT NOT NULL);
                CREATE TABLE sources(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, stamp TEXT, header TEXT, idx TEXT,
                    size INTEGER, total INTEGER, distinctIds INTEGER, dependencies INTEGER);
                CREATE TABLE providers(k TEXT NOT NULL, sid INTEGER NOT NULL, ordinal INTEGER NOT NULL, digest TEXT,
                    storedSize INTEGER, rawSize INTEGER, segLo INTEGER, segHi INTEGER, depLo INTEGER, depHi INTEGER);
                CREATE TABLE names(k TEXT NOT NULL, name TEXT NOT NULL, origin TEXT NOT NULL,
                    PRIMARY KEY(k, name, origin)) WITHOUT ROWID;
                """
            )
            info = {"schema": 1, "id": CATALOG, "kind": "stock", "build": BUILD, "snapshot": SNAPSHOT}
            con.execute("INSERT INTO meta VALUES('info', ?)", (json.dumps(info),))
            con.execute(
                "INSERT INTO sources VALUES(1, ?, ?, ?, ?, ?, ?, 0, 0)",
                (source["name"], source["stamp"], source["header"], source["idx"], source["size"], source["total"]),
            )
            if not no_provider:
                con.execute(
                    "INSERT INTO providers VALUES(?, 1, 0, ?, ?, ?, 0, ?, 0, 0)",
                    (KEY, digest_hex, stored_total, raw_total, len(segments)),
                )
            for name in names:
                con.execute("INSERT INTO names VALUES(?, ?, 'test')", (KEY, name))
            con.commit()
        finally:
            con.close()
        (self.home / f"{CATALOG}.json").write_text(
            json.dumps({"schema": 1, "snapshot": SNAPSHOT}), encoding="utf8"
        )

    def edit_db(self, sql, params=()):
        con = sqlite3.connect(self.home / f"{CATALOG}-{SNAPSHOT}.sqlite")
        try:
            with con:
                con.execute(sql, params)
        finally:
            con.close()

    def read_info_from_db(self):
        con = sqlite3.connect(self.home / f"{CATALOG}-{SNAPSHOT}.sqlite")
        try:
            return json.loads(con.execute("SELECT v FROM meta WHERE k='info'").fetchone()[0])
        finally:
            con.close()

    def write_info_to_db(self, info):
        self.edit_db("UPDATE meta SET v=? WHERE k='info'", (json.dumps(info),))

    def run_preview(self, **kwargs):
        out = kwargs.pop("out", self.out_png)
        if out == self.out_png and out.exists():
            out.unlink()
        return preview_texture(
            kwargs.pop("key", KEY),
            out=out,
            catalog=kwargs.pop("catalog", CATALOG),
            game_root=kwargs.pop("game_root", self.root),
            home=self.home,
            redbridge=kwargs.pop("redbridge", None),
            **kwargs,
        )

    def assertPreviewError(self, code, **kwargs):
        with self.assertRaises(PreviewError) as caught:
            self.run_preview(**kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_decodes_kark_and_raw_segments_and_writes_png(self):
        self.write_fixture()
        result = self.run_preview()
        self.assertTrue(KEY == result["key"] and CATALOG == result["catalog"])
        self.assertEqual(result["name"], XBM_NAME)
        self.assertEqual(result["archive"], ARCHIVE_REL)
        self.assertEqual((result["sid"], result["ordinal"], result["copies"]), (1, 0, 1))
        self.assertEqual((result["rawBytes"], result["storedBytes"]), (self.raw_total, self.stored_total))
        self.assertEqual((result["width"], result["height"], result["pngBytes"]), (4, 3, len(self.png)))
        self.assertEqual(result["digest"], self.digest_hex)
        self.assertEqual((result["build"], result["snapshot"]), (BUILD, SNAPSHOT))
        self.assertIn("REDbridge 0.24.0", result["decoder"])
        self.assertEqual(self.out_png.read_bytes(), self.png)
        self.assertEqual(self.bridge_calls, [b"CR2W" + b"header" * 20 + b"\x80" * 64])
        self.assertEqual(self.archive_path.read_bytes(), self.archive_bytes)

    def test_decodes_uncompressed_segments(self):
        segments = [b"CR2W" + b"raw" * 30]
        self.write_fixture(segments=segments, compress=[False])
        result = self.run_preview()
        self.assertEqual((result["width"], result["height"]), (4, 3))
        self.assertEqual(self.bridge_calls, [segments[0]])

    def test_keeps_later_compressed_buffers_in_stored_form(self):
        first = b"CR2W" + b"header" * 20
        second = b"DDS " + b"pixels" * 20
        self.write_fixture(segments=[first, second], compress=[True, True])
        result = self.run_preview()
        expected = first + pack_kark(second)
        self.assertEqual(self.bridge_calls, [expected])
        self.assertEqual(result["digest"], sha1(expected).hexdigest())
        self.assertEqual(result["rawBytes"], len(first) + len(second))
        self.assertEqual(result["storedBytes"], len(pack_kark(first)) + len(pack_kark(second)))

    def test_rejects_non_texture_and_missing_copy(self):
        self.write_fixture(names=[r"base\test\mesh.mesh"])
        self.assertPreviewError("not_texture")
        self.write_fixture(names=[XBM_NAME], no_provider=True)
        self.assertPreviewError("not_found")

    def test_rejects_bad_key_catalog_and_game_root(self):
        self.write_fixture()
        for bad_key in ("not-a-key", "depot:01", "depot:18446744073709551616", ""):
            with self.subTest(key=bad_key):
                self.assertPreviewError("bad_request", key=bad_key)
        self.assertPreviewError("bad_request", catalog="Bad Catalog")
        self.assertPreviewError("game_root_missing", game_root="")
        self.assertPreviewError("game_root_invalid", game_root=str(self.tmp / "missing-game"))

    def test_rejects_build_and_catalog_snapshot_mismatch(self):
        self.write_fixture()
        with patch("edgedb.preview.version", return_value="3.0.0000000"):
            self.assertPreviewError("snapshot_mismatch")
        info = self.read_info_from_db()
        info["snapshot"] = "b" * 64
        self.write_info_to_db(info)
        self.assertPreviewError("snapshot_mismatch")
        info["snapshot"] = SNAPSHOT
        info["kind"] = "custom"
        self.write_info_to_db(info)
        self.assertPreviewError("snapshot_mismatch")

    def test_rejects_changed_archive_header_index_and_bytes(self):
        self.write_fixture()
        self.edit_db("UPDATE sources SET header=?", ("0" * 64,))
        self.assertPreviewError("source_changed")
        self.write_fixture()
        self.edit_db("UPDATE sources SET idx=?", ("0" * 64,))
        self.assertPreviewError("source_changed")
        self.write_fixture()
        self.archive_path.write_bytes(self.archive_bytes + b"changed")
        self.assertPreviewError("source_changed")

    def test_rejects_digest_mismatch(self):
        self.write_fixture(digest_bytes=b"\x00" * 20)
        self.assertPreviewError("digest_mismatch")

    def test_rejects_size_and_dimension_limits(self):
        self.write_fixture()
        self.assertPreviewError("too_large", max_raw=self.raw_total - 1)
        self.write_fixture()
        self.assertPreviewError("too_large", max_png=len(self.png) - 1)
        self.write_fixture()
        self.assertPreviewError("too_large", max_dimension=2)
        self.assertFalse(self.out_png.exists())

    def test_rejects_invalid_png_kark_failure_and_non_cr2w(self):
        self.write_fixture()
        original = self.png
        self.png = b"not a png"
        self.assertPreviewError("png_invalid")
        self.png = original
        self.write_fixture()
        with patch("edgedb.preview.decode_kark", side_effect=ValueError("forced KARK failure")):
            self.assertPreviewError("decode_failed")
        self.write_fixture(segments=[b"NOPE" + b"x" * 20], compress=[False])
        self.assertPreviewError("decode_failed")

    def test_refuses_output_inside_game_root(self):
        self.write_fixture()
        inside = self.root / "preview.png"
        self.assertPreviewError("bad_request", out=inside)
        self.assertFalse(inside.exists())

    def test_decoder_pin_checks_and_resolution(self):
        decoder_dir = self.tmp / "decoder"
        (decoder_dir / "lib").mkdir(parents=True)
        exe = decoder_dir / "REDbridge.exe"
        exe.write_bytes(b"exe")
        files = {"lib/x.dll": (3, sha256(b"abc").hexdigest())}
        (decoder_dir / "lib/x.dll").write_bytes(b"abc")
        with patch.object(preview, "DECODER_FILES", files):
            self.assertEqual(REAL_VERIFY_DECODER(decoder_dir), exe)
            (decoder_dir / "lib/x.dll").write_bytes(b"bad")
            with self.assertRaises(PreviewError) as caught:
                REAL_VERIFY_DECODER(decoder_dir)
            self.assertEqual(caught.exception.code, "decoder_mismatch")
            (decoder_dir / "lib/x.dll").unlink()
            with self.assertRaises(PreviewError) as caught:
                REAL_VERIFY_DECODER(decoder_dir)
            self.assertEqual(caught.exception.code, "decoder_missing")
            (decoder_dir / "lib/x.dll").write_bytes(b"abc")
            exe.unlink()
            with self.assertRaises(PreviewError) as caught:
                REAL_VERIFY_DECODER(decoder_dir)
            self.assertEqual(caught.exception.code, "decoder_missing")
        exe.write_bytes(b"exe")
        self.assertEqual(REAL_RESOLVE_BRIDGE(str(exe)), (decoder_dir, exe))
        self.assertEqual(REAL_RESOLVE_BRIDGE(str(decoder_dir)), (decoder_dir, exe))
        with patch.dict(os.environ, {"APPDATA": str(self.tmp / "appdata"), "EDGEDB_REDBRIDGE": ""}, clear=False):
            base, default_exe = REAL_RESOLVE_BRIDGE(None)
            self.assertEqual(base, self.tmp / "appdata" / preview.DEFAULT_REDBRIDGE_DIR)
            self.assertEqual(default_exe, base / "REDbridge.exe")

    def test_cli_reports_json_error(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = preview.main(["not-a-key", "--out", str(self.out_png)])
        self.assertEqual(code, 1)
        payload = json.loads(buffer.getvalue())
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "bad_request")


if __name__ == "__main__":
    unittest.main()
