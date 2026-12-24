"""Portable RDAR fixtures and metadata-only reader checks."""

from __future__ import annotations

import hashlib
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from edgedb.rdar import read_archive

_MAX = 2**64 - 1
_FIRST_INDEX_BYTE = 64
_FIRST_FILE = _FIRST_INDEX_BYTE + 28
_FIRST_SEGMENT = _FIRST_FILE + 3 * 56


def make_archive(*, middle_id: int = 42) -> bytes:
    """Three file rows, two distinct IDs, four segments and one absent target."""
    records = b"".join([
        struct.pack("<QQIIIII20s", middle_id, 21, 1, 0, 2, 0, 2, b"a" * 20),
        struct.pack("<QQIIIII20s", middle_id, 22, 0, 2, 3, 2, 3, b"b" * 20),
        struct.pack("<QQIIIII20s", _MAX, 23, 0, 3, 4, 3, 3, b"c" * 20),
    ])
    # Payload positions deliberately differ from segment table order.
    segments = b"".join([
        struct.pack("<QII", 48, 6, 8),
        struct.pack("<QII", 54, 4, 4),
        struct.pack("<QII", 40, 8, 12),
        struct.pack("<QII", 58, 6, 6),
    ])
    deps = struct.pack("<QQQ", middle_id, _MAX - 1, _MAX)
    tables = records + segments + deps
    index = struct.pack("<IIQIII", 8, 20 + len(tables), 0, 3, 4, 3) + tables
    header = struct.pack(
        "<4sIQIQIQ", b"RDAR", 12, _FIRST_INDEX_BYTE, len(index), 0, 0,
        _FIRST_INDEX_BYTE + len(index),
    )
    return header + bytes(range(24)) + index


class RdarTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sample.archive"
        self.content = make_archive()
        self.path.write_bytes(self.content)

    def test_exact_ordinals_counts_unsigned_ids_and_sums(self):
        archive = read_archive(self.path)
        self.assertEqual(archive.size, len(self.content))
        self.assertEqual(archive.segment_count, 4)
        self.assertEqual(archive.index_offset, _FIRST_INDEX_BYTE)
        self.assertEqual(archive.index_size, len(self.content) - _FIRST_INDEX_BYTE)
        self.assertEqual(archive.header_sha256, hashlib.sha256(self.content[:40]).hexdigest())
        index = self.content[_FIRST_INDEX_BYTE:]
        self.assertEqual(archive.index_sha256, hashlib.sha256(index).hexdigest())
        self.assertEqual(list(archive.rows), [
            (0, "42", "61" * 20, 0, 2, 10, 12, 0, 2),
            (1, "42", "62" * 20, 2, 3, 8, 12, 2, 3),
            (2, str(_MAX), "63" * 20, 3, 4, 6, 6, 3, 3),
        ])
        self.assertEqual(archive.dependencies[:], ("42", str(_MAX - 1), str(_MAX)))
        self.assertEqual(archive.rows[-1], archive.rows[2])
        self.assertEqual(archive.rows[:2], tuple(archive.rows)[:2])
        self.assertEqual(archive.dependencies[2:3], (str(_MAX),))
        with self.assertRaises(IndexError):
            _ = archive.rows[-4]
        with self.assertRaises(IndexError):
            _ = archive.dependencies[3]
        self.assertEqual(self.path.read_bytes(), self.content)

    def test_empty_index(self):
        header = struct.pack("<4sIQIQIQ", b"RDAR", 12, 40, 28, 0, 0, 68)
        prefix = struct.pack("<IIQIII", 8, 20, 0, 0, 0, 0)
        self.path.write_bytes(header + prefix)
        archive = read_archive(self.path)
        self.assertFalse(archive.rows)
        self.assertFalse(archive.dependencies)

    def test_malformed_inputs(self):
        for offset, fmt, value, message in [
            (0, "4s", b"ODDR", "RDAR v12"),
            (4, "I", 11, "RDAR v12"),
            (8, "Q", 39, "index bounds"),
            (8, "Q", _MAX, "index bounds"),
            (16, "I", 27, "index bounds"),
            (28, "I", 1, "debug bounds"),
            (32, "Q", _MAX, "declared size"),
            (_FIRST_INDEX_BYTE, "I", 9, "table sizes"),
            (_FIRST_INDEX_BYTE + 4, "I", 0, "table sizes"),
            (_FIRST_INDEX_BYTE + 16, "I", 2**32 - 1, "table sizes"),
            (_FIRST_INDEX_BYTE + 20, "I", 3, "table sizes"),
            (_FIRST_INDEX_BYTE + 24, "I", 0, "table sizes"),
            (_FIRST_FILE + 16, "I", 2, "segment span"),
            (_FIRST_FILE + 20, "I", 3, "segment span"),
            (_FIRST_FILE + 24, "I", 5, "segment span"),
            (_FIRST_FILE + 28, "I", 3, "dependency span"),
            (_FIRST_FILE + 32, "I", 4, "dependency span"),
            (_FIRST_SEGMENT, "Q", 0, "data bounds"),
            (_FIRST_SEGMENT, "Q", _MAX, "data bounds"),
            (_FIRST_SEGMENT + 8, "I", 17, "data bounds"),
        ]:
            with self.subTest(offset=offset, value=value):
                data = bytearray(self.content)
                struct.pack_into("<" + fmt, data, offset, value)
                self.path.write_bytes(data)
                with self.assertRaisesRegex(ValueError, message):
                    read_archive(self.path)

    def test_truncated_and_over_budget(self):
        with self.assertRaisesRegex(ValueError, "exceeds limit"):
            read_archive(self.path, max_index_bytes=16)
        self.path.write_bytes(self.content[:36])
        with self.assertRaisesRegex(ValueError, "Truncated"):
            read_archive(self.path)
        self.path.write_bytes(self.content[:-1])
        with self.assertRaisesRegex(ValueError, "declared size"):
            read_archive(self.path)

    def test_no_payload_reads_and_changed_source_is_rejected(self):
        original = Path.open
        calls = []

        def track(path, *args, **kwargs):
            stream = original(path, *args, **kwargs)
            original_read = stream.read

            def checked(count):
                calls.append((stream.tell(), count))
                return original_read(count)

            stream.read = checked
            return stream

        with patch.object(Path, "open", track):
            read_archive(self.path)
        self.assertEqual(calls[0], (0, 40))
        self.assertTrue(all(offset >= _FIRST_INDEX_BYTE for offset, _ in calls[1:]))
        self.assertEqual(sum(n for _, n in calls), len(self.content) - 24)
        other = Path(__file__).stat()
        with patch.object(Path, "stat", return_value=other):
            with self.assertRaisesRegex(ValueError, "changed during"):
                read_archive(self.path)


if __name__ == "__main__":
    unittest.main()
