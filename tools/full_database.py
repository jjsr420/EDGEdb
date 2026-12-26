"""Recreate the complete, versioned EDGEdb publication in an empty PostgreSQL target."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

from tools import pack_database, verify_complete_database as verifier

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'pg' / 'publication.json'


def check_publication(manifest):
    """The ZIP checksum protects transport. Pin the contents independently of ZIP metadata."""
    reference = json.loads(REFERENCE.read_bytes())
    records = sorted(manifest['files'], key=lambda row: row['path'])
    data = json.dumps(records, sort_keys=True, separators=(',', ':')).encode('utf-8')
    if (manifest['format'] != reference['format'] or manifest['fileCount'] != reference['fileCount']
            or manifest['counts'] != reference['counts'] or manifest['totalBytes'] != reference['totalBytes']
            or hashlib.sha256(data).hexdigest() != reference['fileListSha256']):
        raise ValueError('These inputs do not match the complete publication in pg/publication.json. '
                         'Use the matching archive and checkout. See docs/REDACTION.md for earlier kits.')
    return reference


@contextmanager
def inputs(args):
    if args.source:
        folder = args.source.absolute()
        print('Verifying the extracted input set and ledger checksums...', file=sys.stderr, flush=True)
        check_publication(pack_database.verify_directory(folder))
        yield folder
    else:
        with zipfile.ZipFile(args.archive) as zf:
            manifest, _ = pack_database.archive_manifest(zf)
            check_publication(manifest)
        print('Extracting and verifying the complete publication...', file=sys.stderr, flush=True)
        with TemporaryDirectory(prefix='edgedb-inputs-', dir=args.scratch) as tmp:
            folder = Path(tmp).absolute() / 'source'
            check_publication(pack_database.extract(args.archive, folder))
            yield folder


def pg_bin(folder):
    if not folder:
        psql = shutil.which('psql')
        if psql:
            folder = Path(psql).parent
        elif os.name == 'nt':
            folder = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'PostgreSQL/18/bin'
    if not folder or not (folder / ('psql.exe' if os.name == 'nt' else 'psql')).is_file():
        raise ValueError('Supply the PostgreSQL client directory with --pg-bin.')
    return folder.absolute()


def restore(args, binaries, report):
    """Restore only a registered dump, never arbitrary SQL from an untrusted backup."""
    reference = json.loads(REFERENCE.read_bytes())
    tables = ROOT / 'pg/reference-tables.json'
    if not tables.is_file() or not reference.get('backupSha256'):
        raise ValueError('No registered backup for this checkout.')
    inventory = verifier.read(tables)
    # Use canonical JSON so Git's platform line endings do not affect the digest.
    if hashlib.sha256(verifier.canonical(inventory).encode()).hexdigest() != reference.get('referenceSha256'):
        raise ValueError('The table inventory does not match this release. Restore the matching checkout.')
    verifier.check_reference(verifier.inventory_from_reference(inventory))
    print('Checking the PostgreSQL backup against the release digest...', flush=True)
    with args.backup.open('rb') as stream:
        digest, size = pack_database.transfer(stream)
    if size != reference['backupBytes'] or digest != reference['backupSha256']:
        raise ValueError('Wrong or incomplete PostgreSQL backup. No database changes made. '
                         'Use the matching release. See docs/REDACTION.md for earlier kits.')
    if args.check:
        print('The complete PostgreSQL backup matches this release.')
        return
    restore_archive(args.backup, binaries)
    subprocess.run([sys.executable, '-B', 'tools/verify_complete_database.py',
                    '--reference', tables, '--pg-bin', binaries, '--output', report],
                   cwd=ROOT, check=True)
    print('Restored database verified. Report saved to', report)


def restore_archive(backup, binaries):
    """Load a previously authenticated archive into an empty EDGEdb destination."""
    suffix = '.exe' if os.name == 'nt' else ''
    env = dict(os.environ)
    for key, default in [('PGUSER', None), ('PGDATABASE', None), ('PGPASSWORD', None),
                         ('PGHOST', 'localhost'), ('PGPORT', '5432')]:
        env[key] = env.get('EDGEDB_' + key, default)
    sql = ("SELECT count(*) FROM pg_catalog.pg_tables WHERE "
           "(schemaname='public' AND left(tablename,4)='edb_') OR left(schemaname,2)='s_'")
    existing = subprocess.check_output([binaries / ('psql' + suffix), '-XAtw', '-c', sql], env=env)
    if existing.strip() != b'0':
        raise ValueError('Choose an empty target. Existing EDGEdb or structure tables found.')
    print('Restoring the verified backup in one transaction...', flush=True)
    subprocess.run([binaries / ('pg_restore' + suffix), '-w', '--no-owner', '--no-privileges',
                    '--single-transaction', '--exit-on-error', '--dbname', env['PGDATABASE'],
                    backup.absolute()], env=env, check=True)


def rebuild(args):
    if not args.backup and not shutil.which('node'):
        raise ValueError('Node.js 24+ is required.')
    binaries = report = None
    if not args.check:
        for key in ('EDGEDB_PGDATABASE', 'EDGEDB_PGUSER', 'EDGEDB_PGPASSWORD'):
            if not os.environ.get(key):
                raise ValueError('Set ' + key + ' for a dedicated empty PostgreSQL database.')
        binaries = pg_bin(args.pg_bin)
        for package in (() if args.backup else ('pg', 'pg-copy-streams')):
            if not (ROOT / 'pg/node_modules' / package / 'package.json').is_file():
                raise ValueError('Install the locked packages with npm ci --prefix pg.')
        if not (ROOT / 'tools/verify_complete_database.py').is_file():
            raise ValueError('Missing database verifier. Restore the complete source checkout.')
        report = args.output.resolve()
        if report.suffix.lower() != '.json' or (args.source and report.is_relative_to(args.source.resolve())):
            raise ValueError('Choose a JSON report path outside the source pack.')
        if report.exists():
            old = json.loads(report.read_bytes())
            if not isinstance(old, dict) or old.get('schema') != 'edgedb.complete-verification.1':
                raise ValueError('Refusing to overwrite an unrelated file at the report path.')
        report.parent.mkdir(parents=True, exist_ok=True)
    if args.backup:
        return restore(args, binaries, report)
    with inputs(args) as folder:
        env = dict(os.environ, EDGEDB_DATA_ROOT=str(folder))
        loader = ['node', 'pg/etl.mjs', '--all']
        if args.check:
            subprocess.run(loader + ['--check'], env=env, cwd=ROOT, check=True)
            return
        subprocess.run(loader, env=env, cwd=ROOT, check=True)
        print('Import committed. Comparing every PostgreSQL table with the sources...', flush=True)
        subprocess.run([sys.executable, '-B', 'tools/verify_complete_database.py',
                        '--source', str(folder), '--pg-bin', str(binaries), '--output', str(report)],
                       env=env, cwd=ROOT, check=True)
        print('Complete database verified. Report saved to', report)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all', action='store_true', required=True, help='Load the entire reference publication')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--archive', type=Path, help='EDGEdb-full-inputs.zip from tools/download_database.py --archive')
    group.add_argument('--source', type=Path, help='Previously extracted input pack with manifest.json')
    group.add_argument('--backup', type=Path, help='EDGEdb-complete.pgarchive from tools/download_database.py --backup')
    parser.add_argument('--check', action='store_true', help='Verify every input without connecting to PostgreSQL')
    parser.add_argument('--pg-bin', type=Path, help='Directory containing psql')
    parser.add_argument('--scratch', type=Path, help='Existing directory for temporary archive extraction')
    parser.add_argument('--output', type=Path, default=ROOT / '.local/recovery/verification.json',
                        help='Verification report location (default .local/recovery/verification.json)')
    args = parser.parse_args(argv)
    if not args.archive and args.scratch:
        parser.error('--scratch is only for --archive')
    try:
        rebuild(args)
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'Full rebuild failed: {exc}\n')
