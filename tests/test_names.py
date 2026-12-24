import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from edgedb.names import depot_id, iter_names


class DepotNamesTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "names.txt"

    def test_retained_ids_preserve_unsigned_values(self):
        for path, expected in [
            (r"base\characters\entities\service\service__vendor_ma.ent", "16981794023684367237"),
            (r"base\characters\appearances\service\service__vendor_ma.app", "6983223067121973451"),
            (r"base\animations\anim_motion_database\cover_action.csv", "628304274119368619"),
        ]:
            self.assertEqual(depot_id(path), expected)
            self.assertNotEqual(depot_id(path.upper()), expected)
            self.assertNotEqual(depot_id(path.replace("\\", "/")), expected)

    def test_preserve_spelling_and_duplicates(self):
        data = "\ufeffhôtel.mesh\r\n\nA.app\nA.app\n spaced \r\nlast.ent"
        self.path.write_bytes(data.encode("utf-8"))
        self.assertEqual(list(iter_names(self.path)), ["hôtel.mesh", "A.app", "A.app", " spaced ", "last.ent"])

    def test_reject_malformed_lines(self):
        for raw in [b"x" * 65537, b"\xff", b"a\x00b", b"a\rb"]:
            with self.subTest(prefix=raw[:8]):
                self.path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    list(iter_names(self.path))

    def test_unrecognized_kark_or_assembly_never_reaches_decoder(self):
        with patch("edgedb.names.ctypes.WinDLL", create=True) as load:
            for suffix, length in [(".dll", 16_662_528), (".kark", 2_756_503)]:
                path = self.path.with_suffix(suffix)
                with path.open("wb") as stream:
                    stream.write(b"KARK\xff\xff\xff\xff")
                    stream.truncate(length)
                with self.assertRaisesRegex(ValueError, "Unrecognized"):
                    list(iter_names(path))
            load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
