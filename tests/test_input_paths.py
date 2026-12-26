"""Synthetic locations only. No installation, game, or REDbridge process is needed."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgedb import names, paths


class InputPaths(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.runtime = self.base / "Runtime with spaces"
        self.exe = self.runtime / "REDbridge.exe"
        self.env = {
            "EDGEDB_STOCK25_ROOT": str(self.base / "old"),
            "EDGEDB_STOCK251_ROOT": str(self.base / "new"),
            "EDGEDB_FRESH_ROOT": str(self.base / "fresh"),
            "EDGEDB_REDBRIDGE": str(self.exe),
        }

    def test_defaults_and_missing_appdata(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(paths.stock_roots(), paths.DEFAULT_STOCK_ROOTS)
            self.assertEqual(paths.fresh_root(), paths.DEFAULT_FRESH_ROOT)
            with self.assertRaisesRegex(ValueError, "EDGEDB_REDBRIDGE"):
                paths.bridge_paths()
            os.environ["APPDATA"] = str(self.base)
            self.assertEqual(paths.bridge_paths()[0], self.base / paths.DEFAULT_REDBRIDGE_DIR)

    def test_explicit_path_then_environment_then_local_default(self):
        with patch.dict(os.environ, self.env):
            self.assertEqual(paths.bridge_paths(), (self.runtime, self.exe))
            self.assertEqual(paths.development_bridge(), self.runtime)
            self.assertEqual(paths.bridge_paths(self.base)[0], self.base)
            os.environ["EDGEDB_REDBRIDGE"] = str(self.runtime)
            self.assertEqual(paths.bridge_paths(), (self.runtime, self.exe))
            self.assertEqual(paths.stock_roots(), {"stock25": self.base/"old", "stock251": self.base/"new"})
            self.assertEqual(paths.fresh_root(), self.base/"fresh")
            os.environ["EDGEDB_STOCK25_ROOT"] = str(self.base/"other"/".."/"old")
            with self.assertRaisesRegex(ValueError, "traversal"):
                paths.stock_roots()

    def test_worker_imports_inherit_locations_and_retain_historical_protection(self):
        # Imported constants are fixed per process. Use a fresh interpreter just as a worker does.
        code = """
from edgedb.paths import stock_roots, fresh_root, bridge_paths, DEFAULT_STOCK_ROOTS, DEFAULT_FRESH_ROOT
from tools import index_packages, index_smart, index_sector_nodes, selection_equipment, p4_providers
from tools import fresh_imports, compare_game_source
for worker in (index_packages, index_smart, index_sector_nodes):
    assert worker.ROOTS == stock_roots()
assert list(index_smart.ROOTS) == ['stock251', 'stock25']
assert selection_equipment.BRIDGE == bridge_paths()[0]
assert p4_providers.DICTIONARY == bridge_paths()[0] / 'WolvenKit.Common.dll'
assert fresh_imports.FRESH == fresh_root()
assert compare_game_source.SOURCES['comparisonA'] == DEFAULT_FRESH_ROOT
for root in [*stock_roots().values(), *DEFAULT_STOCK_ROOTS.values()]:
    assert root in compare_game_source.SOURCES.values()
"""
        subprocess.run([sys.executable, "-B", "-c", code], check=True,
                       env={**os.environ, **self.env}, cwd=Path(__file__).resolve().parents[1])

    @unittest.skipUnless(os.name == "nt", "KARK decoder is Windows-only")
    def test_override_cannot_bypass_decoder_hash(self):
        self.runtime.mkdir()
        (self.runtime / "kraken.dll").write_bytes(b"wrong decoder")
        with patch.dict(os.environ, self.env), patch("edgedb.names.ctypes.WinDLL") as load:
            names._kraken.cache_clear()
            with self.assertRaisesRegex(ValueError, "Unrecognized kraken.dll"):
                names._kraken()
            load.assert_not_called()
