"""Exercise the game-to-database wrapper with a synthetic, uncompressed RDAR."""
from contextlib import redirect_stderr
from io import StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from edgedb import stock
from edgedb.storage import current
from tests.game_fixture import use_fixture
from tests.test_imports import wrap
from tools import rebuild


class RebuildTests(unittest.TestCase):
    def setUp(self):
        use_fixture(self)
        self.enterContext(patch.dict(os.environ))
        self.enterContext(redirect_stderr(StringIO()))
        root = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        self.home = root / ".local"
        self.game = root / "game"
        self.base = self.game / "archive/pc/content/test.archive"
        self.base.parent.mkdir(parents=True)
        self.base.write_bytes(wrap(b"RIFF1234WAVE"))
        self.args = SimpleNamespace(game_root=self.game, catalog=None, bridge=root, check=False,
                                    rebuild=False, postgres=False)
        (root / "WolvenKit.Common.dll").write_bytes(b"names")
        self.enterContext(patch.dict(rebuild.CATALOGS, {"unknown": "stock25"}))
        self.enterContext(patch.object(stock, "approved", return_value={"release": "fixture", "files": [1]}))
        self.enterContext(patch("edgedb.names._read_known"))
        self.enterContext(patch("edgedb.names._kraken"))
        self.enterContext(patch("edgedb.names.iter_names", return_value=[]))
        for module in ("stock", "deep", "publication"):
            self.enterContext(patch("edgedb." + module + ".check_space"))

    def build(self):
        return rebuild.run(self.args, self.home)

    def test_read_only_check_and_wrong_catalog(self):
        self.args.check = True
        self.assertEqual(self.build()["verifiedFiles"], 1)
        stock.verify_game.assert_called_once()
        self.args.catalog = "stock251"
        with self.assertRaisesRegex(ValueError, "incompatible"):
            self.build()
        self.assertFalse(self.home.exists())

    def test_inventory_interruption_resume_and_verified_reuse(self):
        with patch.object(rebuild.publication, "deepen", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.build()
        inventory = current(self.home, "stock25")
        with patch.object(stock, "scan", side_effect=AssertionError("unexpected scan")):
            result = self.build()
            self.assertNotEqual(inventory, current(self.home, "stock25"))
            self.assertEqual(result["inspections"], 1)
            with patch.object(rebuild.publication, "deepen", side_effect=AssertionError("unexpected deepen")):
                self.assertEqual(self.build(), result)
        self.assertTrue(inventory.is_file())

    def test_changed_input_requires_explicit_rebuild(self):
        old = self.build()
        self.base.write_bytes(wrap(b"RIFF1234WAVEextra"))
        with self.assertRaisesRegex(ValueError, "different inputs"):
            self.build()
        self.assertEqual(current(self.home, "stock25"), Path(old["database"]))
        self.args.rebuild = True
        self.assertNotEqual(self.build()["snapshot"], old["snapshot"])
        self.assertTrue(Path(old["database"]).exists())

    def test_postgres_receives_only_selected_catalog_and_data_root(self):
        self.args.postgres = True
        os.environ["EDGEDB_DATA_ROOT"] = "unrelated"
        with patch.object(rebuild.subprocess, "run") as command:
            self.assertEqual(self.build()["postgres"], "core-only")
        command.assert_called_once()
        self.assertEqual(command.call_args.args[0],
                         ["node", "pg/etl.mjs", "--core-only", "--catalog", "stock25"])
        self.assertEqual(command.call_args.kwargs["env"]["EDGEDB_DATA_ROOT"], str(self.home.parent))
        self.assertTrue(command.call_args.kwargs["check"])
