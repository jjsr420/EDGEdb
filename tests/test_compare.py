import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgedb.compare import compare
from edgedb.stock import scan
from edgedb.storage import current


def archive(rows):
    """Rows contain unsigned IDs and one-byte markers for the stored digests."""
    n = len(rows)
    files = b"".join(
        struct.pack("<QQIIIII20s", key, 0, 0, i, i + 1, 0, 0, marker * 20)
        for i, (key, marker) in enumerate(rows)
    )
    segments = b"".join(struct.pack("<QII", 40 + i, 1, 1) for i in range(n))
    tables = files + segments
    index = struct.pack("<IIQIII", 8, 20 + len(tables), 0, n, n, 0) + tables
    header = struct.pack("<4sIQIQIQ", b"RDAR", 12, 40 + n, len(index), 0, 0, 40 + n + len(index))
    return header + bytes(n) + index


class ComparisonTest(unittest.TestCase):
    def setUp(self):
        from tests.game_fixture import use_fixture
        use_fixture(self)
        folder = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def catalog(self, label, archives):
        root = self.home / label
        directory = root / "archive" / "pc" / "content"
        directory.mkdir(parents=True)
        for name, rows in archives.items():
            (directory / f"{name}.archive").write_bytes(archive(rows))
        with patch("edgedb.stock.check_space"):
            scan(self.home, label, root)
        return current(self.home, label)

    def test_reordering_only_changes_fingerprint(self):
        rows = [(2**64 - 1, b"x"), (1, b"a"), (1, b"b")]
        left = self.catalog("left", {"main": rows})
        right = self.catalog("right", {"main": rows[::-1]})
        expected = [p.read_bytes() for p in (left, right)]
        result = compare(left, right)
        self.assertEqual(expected, [p.read_bytes() for p in (left, right)])
        self.assertEqual(result, json.loads(json.dumps(result)))
        self.assertEqual(result["changedIndexes"], 1)
        self.assertEqual(result["common"], 2)
        for key in ("changedPathIdSets", "changedProviders", "changedDigests", "leftOnly", "rightOnly"):
            self.assertEqual(result[key], 0, key)
        self.assertEqual(compare(left, left)["archiveChanges"], {})

    def test_repeated_provider_counts_and_digest_multiplicity(self):
        left = self.catalog("left", {"a": [(9, b"x"), (1, b"a"), (1, b"a"), (1, b"b")],
                                     "b": [(9, b"x"), (9, b"x")]})
        right = self.catalog("right", {"a": [(9, b"x"), (9, b"x"), (1, b"a"), (1, b"b"), (1, b"b")],
                                       "b": [(9, b"x")]})
        result = compare(left, right)
        self.assertEqual(result["common"], 2)
        self.assertEqual(result["changedProviders"], 1)
        self.assertEqual(result["examples"]["changedProviders"], ["depot:9"])
        self.assertEqual(result["changedDigests"], 1)
        self.assertEqual(result["examples"]["changedDigests"], ["depot:1"])
        self.assertEqual(result["changedIndexes"], 2)
        self.assertEqual(result["changedPathIdSets"], 0)

    def test_paired_and_one_sided_archives(self):
        high = 2**64 - 1
        left = self.catalog("left", {"a": [(1, b"a"), (high, b"b")], "b": [(3, b"c")], "c": [(5, b"d")]})
        right = self.catalog("right", {"b": [(1, b"a"), (3, b"c")], "c": [(5, b"d")], "d": [(7, b"e")], "e": []})
        result = compare(left, right)
        self.assertEqual(result["changedIndexes"], 1)
        self.assertEqual(result["changedPathIdSets"], 1)
        self.assertEqual(result["common"], 3)
        self.assertEqual(result["leftOnly"], 1)
        self.assertEqual(result["rightOnly"], 1)
        self.assertEqual(result["examples"]["leftOnly"], [f"depot:{high}"])
        self.assertEqual(result["examples"]["rightOnly"], ["depot:7"])
        self.assertEqual(result["removedSources"], ["content/a.archive"])
        self.assertEqual(result["addedSources"], ["content/d.archive", "content/e.archive"])
        self.assertEqual(result["archiveChanges"]["content/b.archive"]["rightOnly"], 1)
        self.assertEqual(result["archiveChanges"]["content/a.archive"]["leftOnly"], 2)
        self.assertNotIn("content/c.archive", result["archiveChanges"])
        self.assertEqual(result["examples"]["changedProviders"], ["depot:1"])
        self.assertEqual(result["changedDigests"], 0)

    def test_empty_comparison_and_example_limits(self):
        left = self.catalog("left", {"main": []})
        right = self.catalog("right", {"main": [(i, b"x") for i in range(20)]})
        self.assertEqual(compare(left, left)["common"], 0)
        forward = compare(left, right)
        reverse = compare(right, left)
        self.assertEqual(forward["rightOnly"], 20)
        self.assertEqual(reverse["leftOnly"], 20)
        self.assertEqual(len(forward["examples"]["rightOnly"]), 5)
        self.assertEqual(forward["examples"]["rightOnly"], reverse["examples"]["leftOnly"])


if __name__ == "__main__":
    unittest.main()
