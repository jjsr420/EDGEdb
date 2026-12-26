"""Restore or check the separate, sanitized December 24 database (639 tables)."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import full_database, pack_database, verify_complete_database as verify

REFERENCE = ROOT / 'pg/historical-tables.json'
FORMAT = 'edgedb.historical-verification.1'
STAMPS = (*verify.STAMP_TABLES, 'public.edb_stock25_sources', 'public.edb_stock251_sources',
          'public.edb_struct_repair_payloads_done', 'public.edb_struct_source_files_files',
          'public.edb_struct_source_integrity_checks')


def inventory():
    reference = verify.read(REFERENCE)
    tables = reference['tables']
    if len(tables) != 639 or sum(tables.values()) != 219895532 or reference['indexes'] != 503:
        raise ValueError('Unexpected historical table inventory. Restore the matching checkout.')
    return reference


def verify_backup(archive, reference):
    with archive.open('rb') as stream:
        digest, size = pack_database.transfer(stream)
    if (digest, size) != (reference['historicalSha256'], reference['historicalBytes']):
        raise ValueError('Wrong historical archive. Download the sanitized historical-v1 file. No restore attempted.')


def historical_sql():
    # Only catalog-derived identifiers enter the count commands.
    return r"""
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL standard_conforming_strings = on;
SET LOCAL search_path = pg_catalog;
SELECT format('SELECT json_build_array(''count'',%L,count(*)) FROM %I.%I',
              schemaname||'.'||tablename,schemaname,tablename) FROM pg_tables
WHERE schemaname='public' OR left(schemaname,2)='s_'
ORDER BY schemaname,tablename
\gexec
SELECT json_build_array('indexes',count(*)) FROM pg_indexes
WHERE schemaname='public' OR left(schemaname,2)='s_';
""" + '\n'.join(verify.redaction_sql(STAMPS)) + '\nCOMMIT;\n'


def compare(raw, reference):
    counts, checks, indexes = {}, {}, None
    for line in raw.splitlines():
        if not line.strip():
            continue
        tag, *row = json.loads(line)
        if tag == 'count' and row[0] not in counts:
            counts[row[0]] = row[1]
        elif tag == 'indexes' and indexes is None:
            indexes = row[0]
        elif tag == 'redaction' and row[0] not in checks:
            checks[row[0]] = dict(checked=row[1], flagged=row[2])
        else:
            raise ValueError('Unexpected PostgreSQL verification output.')
    expected = reference['tables']
    errors = [name + ': missing, unexpected or different row count'
              for name in sorted(counts.keys() | expected.keys()) if counts.get(name) != expected.get(name)]
    if indexes != reference['indexes']:
        errors.append('Index count mismatch')
    for name in (*STAMPS, *verify.DOCUMENT_TABLES):
        if checks.get(name) != dict(checked=expected.get(name), flagged=0):
            errors.append(name + ': missing or failed redaction check')
    return dict(schema=FORMAT, ok=not errors, errors=errors, tables=counts, indexes=indexes,
                rows=sum(counts.values()), identityChecks=checks)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--historical', type=Path, help='Verified EDGEdb-historical.pgarchive from historical-v1')
    group.add_argument('--verify-only', action='store_true', help='Check an existing historical database read-only')
    parser.add_argument('--check', action='store_true', help='Check the file and inventory offline, without PostgreSQL')
    parser.add_argument('--pg-bin', type=Path)
    parser.add_argument('--output', type=Path, default=ROOT / '.local/recovery/historical-verification.json')
    args = parser.parse_args(argv)
    if args.check and not args.historical:
        parser.error('--check requires --historical')
    try:
        reference = inventory()
        if args.historical:
            print('Checking the historical backup against its release checksum...', flush=True)
            verify_backup(args.historical, reference)
        if args.check:
            print('Historical archive and table inventory verified.')
            return
        for key in ('EDGEDB_PGUSER', 'EDGEDB_PGDATABASE', 'EDGEDB_PGPASSWORD'):
            if not os.environ.get(key):
                raise ValueError(f'Set {key} for a dedicated PostgreSQL database.')
        binaries = full_database.pg_bin(args.pg_bin)
        output = args.output.resolve()
        if output.suffix.lower() != '.json' or (output.exists() and verify.read(output).get('schema') != FORMAT):
            raise ValueError('Choose a separate JSON report path.')
        output.parent.mkdir(exist_ok=True, parents=True)
        if args.historical:
            full_database.restore_archive(args.historical, binaries)
        print('Checking every historical table, index count and redactions...', flush=True)
        report = compare(verify.run_psql(binaries, historical_sql()), reference)
        output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
        print('Tables', len(report['tables']), 'rows', report['rows'], 'indexes', report['indexes'])
        print('Report saved to', output)
        if not report['ok']:
            raise ValueError('Verification failed. Inspect the report before using this database.')
        print('Historical database verified.')
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'Historical recovery failed: {exc}\n')


if __name__ == '__main__':
    main()
