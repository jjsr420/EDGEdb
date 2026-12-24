"""Tiny synthetic file trees. No test opens an installed game."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import compare_game_source as game


class InstallationComparison(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / 'fresh'
        known = {tag: self.base / tag for tag in ('stock25', 'stock251', 'comparisonA', 'comparisonB')}
        for path in known.values():
            path.mkdir()
        self.known = known
        exe = self.root / game.EXECUTABLE
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'synthetic file version')
        inventory = {}
        for name in game.approved('3.0.5832351')['files']:
            data = name.encode()
            item = self.root / name
            item.parent.mkdir(parents=True, exist_ok=True)
            item.write_bytes(data)
            inventory[name] = [len(data), sha256(data).hexdigest()]
        self.profile = dict(files=inventory, buildId='000001', release='test')
        self.names = list(inventory)
        self.enterContext(patch.object(game, 'SOURCES', known))
        self.version = self.enterContext(patch.object(game, 'version', return_value='test-build'))
        self.approved = self.enterContext(patch.object(game, 'approved', return_value=self.profile))

    def run_cli(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = game.main(list(map(str, args)))
        return code, out.getvalue(), err.getvalue()

    def test_match_uses_exact_list_and_never_certifies_origin(self):
        # Neither an unlisted file in a selected directory nor the build helper
        # is an input to the 60 content comparisons.
        extra = self.root / 'archive/pc/content/extra.archive'
        extra.write_bytes(b'unlisted')
        with patch.object(game, '_hash', wraps=game._hash) as hashed:
            data = game.compare(self.root, 'test-build')
        self.assertEqual(data['counts']['match'], 60)
        self.assertEqual([c.args[0] for c in hashed.call_args_list], [self.root / n for n in self.names])
        self.assertTrue(data['allMatch'])
        self.assertFalse(data['directoryReused'])
        self.assertIsNone(data['previousComparison'])
        self.assertFalse(data['independentOriginVerified'])
        self.assertFalse(data['publisherVerified'])
        self.assertNotIn(str(self.root), json.dumps(data))
        self.approved.assert_called_once_with('test-build')
        self.version.assert_called_once_with(self.root / game.EXECUTABLE)

    def test_missing_size_and_equal_size_mismatch_are_distinct(self):
        a, b, c = [self.root / n for n in self.names[:3]]
        a.unlink()
        b.write_bytes(b'different length')
        c.write_bytes(b'?' * c.stat().st_size)
        code, out, err = self.run_cli(self.root, '--json')
        self.assertEqual((code, err), (1, ''))
        data = json.loads(out)
        self.assertFalse(data['allMatch'])
        self.assertEqual([data['counts'][key] for key in ('match','missing','differentSize','differentHash')],
                         [57, 1, 1, 1])
        self.assertEqual(data['counts']['hashed'], 59)
        self.assertNotIn('actualSha256', data['files'][0])
        self.assertEqual(data['files'][1]['actualSha256'], sha256(b'different length').hexdigest())
        self.assertNotEqual(data['files'][2]['expectedSha256'], data['files'][2]['actualSha256'])

    def test_human_summary_and_refusal(self):
        code, out, _ = self.run_cli(self.root)
        self.assertEqual(code, 0)
        self.assertIn('60/60', out)
        self.assertIn(game.LIMIT, out)
        code, out, _ = self.run_cli(self.root, '--expect-build', 'different', '--json')
        self.assertEqual(code, 2)
        self.assertTrue(json.loads(out)['refused'])

    def test_all_known_roots_and_same_identity_are_refused_before_version(self):
        for path in self.known.values():
            with self.assertRaises(game.Refused):
                game.compare(path)
        with patch.object(os.path, 'samestat', return_value=True), self.assertRaises(game.Refused):
            game.compare(self.root)
        self.version.assert_not_called()

    def test_explicit_in_place_mode_is_limited_to_exact_previous_comparison_folders(self):
        for tag in ('comparisonA', 'comparisonB'):
            with self.subTest(tag=tag), patch.dict(game.SOURCES, {tag: self.root}):
                with self.assertRaises(game.Refused):
                    game.compare(self.root)
                code, out, err = self.run_cli(self.root, '--reinstalled-in-place', '--json')
                self.assertEqual((code, err), (0, ''))
                data = json.loads(out)
                self.assertTrue(data['allMatch'])
                self.assertTrue(data['directoryReused'])
                self.assertEqual(data['previousComparison'], tag)
                self.assertFalse(data['publisherVerified'])
                self.assertFalse(data['independentOriginVerified'])
        code, out, _ = self.run_cli(self.root, '--reinstalled-in-place', '--json')
        self.assertEqual(code, 2)
        self.assertTrue(json.loads(out)['refused'])

    def test_in_place_mode_cannot_bypass_active_root_or_alias_refusal(self):
        for tag in ('stock25', 'stock251'):
            with self.assertRaisesRegex(game.Refused, 'active catalog'):
                game.compare(self.known[tag], reinstalled_in_place=True)
            real = Path.stat
            def alias(path, *args, real=real, tag=tag, **kwargs):
                if path == self.known[tag]:
                    return real(self.root)
                return real(path, *args, **kwargs)
            with patch.dict(game.SOURCES, {'comparisonA': self.root}), patch.object(Path, 'stat', alias):
                with self.assertRaisesRegex(game.Refused, 'active catalog'):
                    game.compare(self.root, reinstalled_in_place=True)
        self.version.assert_not_called()

    def test_in_place_mode_preserves_mismatch_results(self):
        (self.root / self.names[0]).unlink()
        with patch.dict(game.SOURCES, {'comparisonB': self.root}):
            code, out, _ = self.run_cli(self.root, '--reinstalled-in-place')
            self.assertEqual(code, 1)
            self.assertIn('Reused directory comparisonB', out)
            self.assertIn('59/60', out)

    def test_hardlinked_file_refused_before_hashing(self):
        real = Path.lstat
        def inspect(p):
            info = real(p)
            if p == self.root / self.names[-1]:
                return SimpleNamespace(st_mode=info.st_mode, st_nlink=2)
            return info
        with patch.object(Path, 'lstat', inspect), patch.object(game, '_hash') as hashed, self.assertRaises(game.Refused):
            game.compare(self.root)
        hashed.assert_not_called()

    def test_reparse_at_ancestor_executable_directory_or_file_refused(self):
        real = Path.lstat
        for changed in (self.base, self.root, self.root / game.EXECUTABLE, self.root / 'archive/pc',
                        self.root / self.names[-1]):
            def inspect(p, changed=changed):
                info = real(p)
                if p == changed:
                    return SimpleNamespace(st_mode=info.st_mode, st_file_attributes=0x400)
                return info
            with self.subTest(changed=changed), patch.object(Path, 'lstat', inspect), \
                    patch.object(game, '_hash') as hashed, self.assertRaises(game.Refused):
                game.compare(self.root)
            hashed.assert_not_called()

    def test_invalid_inventory_and_unknown_build_not_hashed(self):
        with patch.object(game, '_hash') as hashed:
            self.approved.side_effect = ValueError('Unsupported')
            with self.assertRaises(game.Refused):
                game.compare(self.root)
            self.approved.side_effect = None
            for name in ('../outside.archive', 'archive/pc/content/a/other.archive', 'archive/pc/content/../x.archive',
                         'archive/pc/extra/file.archive', 'r6/cache/unlisted.bin', 'c:/test.archive'):
                files = self.profile['files'].copy()
                files[name] = files.pop(self.names[0])
                self.approved.return_value = dict(self.profile, files=files)
                with self.assertRaises(game.Refused):
                    game.compare(self.root)
            hashed.assert_not_called()

    def test_error_and_change_after_first_hash_do_not_count_as_matches(self):
        original = game._hash
        first = self.root / self.names[0]
        def hash_file(path, before):
            if path == self.root / self.names[1]:
                first.write_bytes(b'changed while other files were being read')
                return 'unreadable', None
            return original(path, before)
        with patch.object(game, '_hash', hash_file):
            data = game.compare(self.root)
        self.assertEqual(data['counts']['match'], 58)
        self.assertEqual(data['counts']['unreadable'], 1)
        self.assertEqual(data['counts']['changed'], 1)
        self.assertNotIn('actualSha256', data['files'][0])

    def test_executable_change_invalidates_entire_result(self):
        def mutate(i, n, name):
            if i == n:
                (self.root / game.EXECUTABLE).write_bytes(b'changed')
        with self.assertRaises(game.Refused):
            game.compare(self.root, progress=mutate)


class ProfileScope(unittest.TestCase):
    def test_current_profiles_have_expected_file_scope(self):
        for build in ('3.0.5813403', '3.0.5832351'):
            files = game._inventory(build)['files']
            self.assertEqual(len(files), 60)
            self.assertEqual(sum(k.startswith('archive/pc/content/') for k in files), 32)
            self.assertEqual(sum(k.startswith('archive/pc/ep1/') for k in files), 25)
            self.assertEqual({k for k in files if k.startswith('r6/')}, game.CACHES)

