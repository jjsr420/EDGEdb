"""Fresh content checks and lexical path guards using a synthetic installation."""
from hashlib import sha256
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from edgedb import stock


class StockIntegrity(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base/'outer'/'game'
        self.exe = self.root/'bin/x64/Cyberpunk2077.exe'
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b'dummy')
        self.relative = 'archive/pc/content/test.archive'
        self.file = self.root/self.relative
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(b'first')
        self.version = self.enterContext(patch.object(stock, 'version', return_value='fixture'))
        profile = dict(files={self.relative: [5, sha256(b'first').hexdigest()]}, dictionaries=[])
        self.enterContext(patch.object(stock, 'approved', return_value=profile))

    def test_same_size_rewrite_with_restored_write_time(self):
        prepared = stock.manifest(self.root)
        stock.verify_game(self.root, prepared)
        before = self.file.stat()
        self.file.write_bytes(b'other')
        os.utime(self.file, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(stock.manifest(self.root), prepared)
        with self.assertRaisesRegex(ValueError, 'accepted baseline'):
            stock.verify_game(self.root, prepared)
        self.assertEqual(stock.content_digest(self.file, tuple(stock.stamp(self.file))),
                         sha256(b'other').hexdigest())

    def test_manifest_reads_metadata_and_each_verification_hashes(self):
        with patch.object(stock, 'file_digest', wraps=stock.file_digest) as digest:
            first = stock.manifest(self.root)
            self.assertEqual(stock.manifest(self.root), first)
            digest.assert_not_called()
            stock.verify_game(self.root, first)
            stock.verify_game(self.root, first)
            self.assertEqual(digest.call_count, 2)

    def test_open_file_identity_is_checked_before_and_after_read(self):
        real = self.file.stat()
        changed = SimpleNamespace(st_size=real.st_size, st_mtime_ns=real.st_mtime_ns,
                                  st_dev=real.st_dev, st_ino=real.st_ino+1)
        for observations, calls in [([changed], 0), ([real, changed], 1)]:
            with self.subTest(calls=calls), patch.object(stock.os, 'fstat', side_effect=observations), \
                 patch.object(stock, 'file_digest', wraps=stock.file_digest) as digest:
                with self.assertRaisesRegex(ValueError, 'changed during'):
                    stock.content_digest(self.file, tuple(stock.stamp(self.file)))
                self.assertEqual(digest.call_count, calls)

    def redirected(self, target, *, symlink=False):
        original = Path.lstat
        def inspect(path):
            if path == target:
                return SimpleNamespace(st_mode=stat.S_IFLNK if symlink else stat.S_IFDIR,
                                       st_file_attributes=0 if symlink else stat.FILE_ATTRIBUTE_REPARSE_POINT)
            if path.is_relative_to(target):
                self.fail('Visited a descendant of a rejected parent')
            return original(path)
        return patch.object(Path, 'lstat', inspect)

    def test_lexical_root_and_executable_checked_before_version_or_resolution(self):
        for target in (self.root.parent, self.root, self.root/'bin', self.exe.parent, self.exe, self.root/'archive'):
            with self.subTest(target=target), self.redirected(target), \
                 patch.object(Path, 'resolve', side_effect=AssertionError('Path resolved')):
                with self.assertRaisesRegex(ValueError, 'Redirected'):
                    stock.manifest(self.root)
                self.version.assert_not_called()

    def test_scan_cannot_erase_a_redirected_root(self):
        with self.redirected(self.root, symlink=True), patch.object(stock, 'manifest') as manifest:
            with self.assertRaisesRegex(ValueError, 'Redirected'):
                stock.scan(self.base/'output', 'fixture', self.root)
            manifest.assert_not_called()

    @unittest.skipUnless(os.name == 'nt', 'Windows reparse attributes')
    def test_native_reparse_flag_stops_before_lstat(self):
        kernel = stock.ctypes.windll.kernel32
        get_attributes = kernel.GetFileAttributesW
        original = Path.lstat
        def attributes(name):
            if Path(name) == self.exe.parent:
                return stat.FILE_ATTRIBUTE_REPARSE_POINT
            return get_attributes(name)
        def inspect(path):
            if path.is_relative_to(self.exe.parent):
                self.fail('lstat could follow a non-name-surrogate reparse point')
            return original(path)
        with patch.object(kernel, 'GetFileAttributesW', side_effect=attributes), patch.object(Path, 'lstat', inspect):
            with self.assertRaisesRegex(ValueError, 'Redirected'):
                stock.manifest(self.root)
            self.version.assert_not_called()

    def test_redirect_appearing_after_manifest_blocks_digest_and_dictionary(self):
        prepared = stock.manifest(self.root)
        state = tuple(stock.stamp(self.file))
        with self.redirected(self.file.parent), patch.object(Path, 'open') as opened:
            for call in (lambda: stock.verify_game(self.root, prepared),
                         lambda: stock.content_digest(self.file, state),
                         lambda: stock.dictionary_identity([self.file])):
                with self.assertRaisesRegex(ValueError, 'Redirected'):
                    call()
            opened.assert_not_called()

    def test_parent_traversal_rejected_before_access(self):
        with patch.object(Path, 'lstat', side_effect=AssertionError('File access')):
            with self.assertRaises(ValueError):
                stock.manifest(self.root/'anything'/'..')
            with self.assertRaises(ValueError):
                stock.game_input(self.root, '../test.archive', [5])
