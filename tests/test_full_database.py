"""Full rebuild dispatch tests. No network, server, game or private inputs required."""
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from tools import full_database as full


class FullDatabaseTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.source = self.folder / 'source'
        self.source.mkdir()
        self.archive = self.folder / 'private.zip'
        with zipfile.ZipFile(self.archive, 'w'):
            pass
        self.out = self.folder / 'report.json'
        self.manifest = dict(format='test', fileCount=1, counts={'structures': 1},
                             totalBytes=20, files=[dict(path='study.sqlite', bytes=20, sha256='a' * 64)])
        digest = hashlib.sha256(json.dumps(self.manifest['files'], sort_keys=True,
                                           separators=(',', ':')).encode()).hexdigest()
        path = self.folder / 'reference.json'
        path.write_text(json.dumps(dict(self.manifest, fileListSha256=digest)), encoding='utf-8')
        self.enterContext(patch.object(full, 'REFERENCE', path))
        self.enterContext(patch.object(full, 'ROOT', self.folder))
        for pkg in ('pg', 'pg-copy-streams'):
            package = self.folder / 'pg/node_modules' / pkg / 'package.json'
            package.parent.mkdir(parents=True)
            package.touch()
        (self.folder / 'tools').mkdir()
        (self.folder / 'tools/verify_complete_database.py').touch()
        self.enterContext(patch.object(full.shutil, 'which', return_value='node'))
        self.enterContext(patch.object(full, 'pg_bin', return_value=self.folder))
        self.run_cmd = self.enterContext(patch.object(full.subprocess, 'run'))
        self.verify = self.enterContext(patch.object(full.pack_database, 'verify_directory', return_value=self.manifest))
        self.enterContext(patch.dict(os.environ, EDGEDB_PGDATABASE='empty', EDGEDB_PGUSER='loader',
                                     EDGEDB_PGPASSWORD='test', EDGEDB_DATA_ROOT='unrelated'))
        self.enterContext(patch('sys.stderr', new_callable=StringIO))
        self.enterContext(patch('sys.stdout', new_callable=StringIO))

    def invoke(self, *extra):
        full.main(['--all', '--source', str(self.source), '--output', str(self.out), *extra])

    def test_all_requires_matching_publication_and_report(self):
        self.invoke()
        self.verify.assert_called_once_with(self.source)
        load, verify = self.run_cmd.call_args_list
        self.assertEqual(load.args[0], ['node', 'pg/etl.mjs', '--all'])
        self.assertEqual(load.kwargs['env']['EDGEDB_DATA_ROOT'], str(self.source))
        self.assertTrue(load.kwargs['check'] and verify.kwargs['check'])
        self.assertIn('tools/verify_complete_database.py', verify.args[0])
        self.assertIn(str(self.out), verify.args[0])

    def test_preflight_does_not_require_database_credentials(self):
        with patch.dict(os.environ, {}, clear=True):
            self.invoke('--check')
        self.run_cmd.assert_called_once()
        self.assertEqual(self.run_cmd.call_args.args[0], ['node', 'pg/etl.mjs', '--all', '--check'])

    def test_same_counts_different_content_fails_before_connecting(self):
        self.manifest['files'][0]['sha256'] = 'b' * 64
        with self.assertRaises(SystemExit):
            self.invoke()
        self.run_cmd.assert_not_called()

    def test_source_and_unrelated_files_cannot_be_reports(self):
        for path in (self.source / 'manifest.json', self.out):
            path.write_text('{}', encoding='utf-8')
            with self.assertRaises(SystemExit):
                self.invoke('--output', str(path))
            self.assertEqual(path.read_text(), '{}')
        self.run_cmd.assert_not_called()

    def test_failed_import_stops_before_verification(self):
        self.run_cmd.side_effect = subprocess.CalledProcessError(1, 'loader')
        with self.assertRaises(SystemExit):
            self.invoke()
        self.run_cmd.assert_called_once()

    def backup(self):
        path = self.folder / 'full.pgarchive'
        path.write_bytes(b'fixture')
        inventory = full.verifier.read(Path(__file__).resolve().parents[1] / 'pg/reference-tables.json')
        (self.folder / 'pg/reference-tables.json').write_text(json.dumps(inventory), encoding='utf-8')
        full.REFERENCE.write_text(json.dumps(dict(
            referenceSha256=hashlib.sha256(full.verifier.canonical(inventory).encode()).hexdigest(),
            backupBytes=path.stat().st_size,
            backupSha256=hashlib.sha256(path.read_bytes()).hexdigest())), encoding='utf-8')
        return path

    def test_backup_refuses_wrong_inventory_before_reading_backup_or_connecting(self):
        path = self.backup()
        (self.folder / 'pg/reference-tables.json').write_text('{}', encoding='utf-8')
        with patch.object(full.subprocess, 'check_output') as query, \
                patch.object(full.pack_database, 'transfer') as transfer:
            for extra in (['--check'], ['--output', str(self.out)]):
                with self.assertRaises(SystemExit):
                    full.main(['--all', '--backup', str(path), *extra])
        query.assert_not_called()
        transfer.assert_not_called()
        self.run_cmd.assert_not_called()

    def test_backup_is_verified_before_server_access(self):
        path = self.backup()
        with patch.object(full.subprocess, 'check_output') as query:
            full.main(['--all', '--backup', str(path), '--check'])
            path.write_bytes(b'changed')
            with self.assertRaises(SystemExit):
                full.main(['--all', '--backup', str(path), '--output', str(self.out)])
        query.assert_not_called()
        self.run_cmd.assert_not_called()

    def test_backup_refuses_populated_database_and_restores_empty_target_atomically(self):
        path = self.backup()
        args = ['--all', '--backup', str(path), '--output', str(self.out)]
        with patch.object(full.subprocess, 'check_output', return_value=b'32'):
            with self.assertRaises(SystemExit):
                full.main(args)
        self.run_cmd.assert_not_called()
        with patch.object(full.subprocess, 'check_output', return_value=b'0'), \
                patch.object(full.shutil, 'which', return_value=None):
            full.main(args)
        load, verify = self.run_cmd.call_args_list
        self.assertIn('--single-transaction', load.args[0])
        self.assertNotIn('--clean', load.args[0])
        self.assertIn('--reference', verify.args[0])
        self.assertTrue(load.kwargs['check'] and verify.kwargs['check'])

    def test_archive_after_failure_only_cleans_its_own_temporary_directory(self):
        paths = []
        def extract(archive, root):
            self.assertEqual(archive, self.archive)
            paths.append(root)
            root.mkdir()
            return self.manifest
        self.run_cmd.side_effect = subprocess.CalledProcessError(1, 'loader')
        with patch.object(full.pack_database, 'archive_manifest', return_value=(self.manifest, b'')), \
                patch.object(full.pack_database, 'extract', side_effect=extract):
            with self.assertRaises(SystemExit):
                full.main(['--all', '--archive', str(self.archive), '--scratch', str(self.folder),
                           '--output', str(self.out)])
        self.assertFalse(paths[0].exists())
        self.assertTrue(self.archive.is_file())
        self.assertTrue(self.source.is_dir())
