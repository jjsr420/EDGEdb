"""Portable checks for the complete SQLite/JSON to PostgreSQL comparison."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from tools import p8_report
from tools import verify_complete_database as verify


class CompleteDatabaseVerification(unittest.TestCase):
    def test_optional_row_check_catches_changed_values_at_same_count(self):
        table = 'public.edb_names'
        expected = {table: [3, 'a'*64]}
        pg = verify.parse_rows(json.dumps(['checksum', table, 3, 'a'*64]).encode())
        pg.counts['public', 'edb_names'] = 3
        source = deepcopy(pg)
        self.assertTrue(verify.compare(source, pg, checksums=expected)['ok'])
        pg.row_checksums[table][1] = 'b'*64
        self.assertTrue(verify.compare(source, pg)['ok'])
        self.assertIn(table + ': row checksum', verify.compare(source, pg, checksums=expected)['errors'])
        pg.row_checksums.clear()
        self.assertFalse(verify.compare(source, pg, checksums=expected)['ok'])
        self.assertNotIn('record_send', verify.verification_sql())
        self.assertIn('record_send', verify.verification_sql(all_rows=True))
        self.assertIn('ORDER BY h', verify.verification_sql(all_rows=True))
        with self.assertRaises(ValueError):
            verify.parse_rows(b'["checksum","public.edb_names",3,"bad"]')

    def test_integer_affinity_with_stored_json_does_not_change_sibling_types(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE route(actor INTEGER, condition INTEGER, unequip INTEGER, slot INT, weight REAL)')
        db.execute("INSERT INTO route VALUES(3, '[]', '[1]', NULL, 0.25)")
        self.assertEqual(verify.study_columns(db, 'route'), [
            ('actor', 'bigint'), ('condition', 'text'), ('unequip', 'text'),
            ('slot', 'bigint'), ('weight', 'double precision')])

    def test_all_public_tables_are_covered(self):
        tables = set(verify.CATALOG_TABLES) | set(verify.TYPED) | {'edb_documents', 'edb_struct_import'}
        for mappings in verify.STUDIES.values():
            tables.update('edb_' + t for t in mappings.values())
        columns = verify.public_columns()
        self.assertEqual(len(tables), 32)
        self.assertEqual(set(columns), {('public', table) for table in tables})
        self.assertEqual(columns['public', 'edb_p8_predictions'][-3:],
                         [('runtime_claim', 'boolean'), ('session', 'text'), ('prediction', 'jsonb')])
        self.assertIn(('duration', 'double precision'), columns['public', 'edb_p5_pairs'])
        self.assertTrue(all(names for names in columns.values()))

    def test_selects_exactly_the_retained_stage_and_no_stray_catalog(self):
        self.assertTrue(verify.study_file(verify.IMPACT))
        self.assertFalse(verify.study_file('unpublished.stage.sqlite'))
        for catalog in verify.BUILDS:
            self.assertFalse(verify.study_file(catalog + '-' + 'd' * 64 + '.sqlite'))
        self.assertTrue(verify.study_file('repair-record-names.sqlite'))
        self.assertEqual(verify.structure_schema('Repair-record.names.sqlite'), 's_repair_record_names')
        long_name = verify.structure_schema('x' * 80 + '.sqlite')
        self.assertLessEqual(len(long_name), 63)
        self.assertNotEqual(long_name, verify.structure_schema('x' * 81 + '.sqlite'))

    def test_sqlite_counts_and_types_with_escaped_identifiers(self):
        with tempfile.TemporaryDirectory(prefix='study # ') as folder:
            root = Path(folder)
            target = root / 'structures'
            target.mkdir()
            db = sqlite3.connect(target / 'test-study.sqlite')
            try:
                db.execute('CREATE TABLE "with""quote" (k INTEGER, mixed, data BLOB, score REAL, sampled, label TEXT)')
                db.execute('INSERT INTO "with""quote" VALUES (3,1,?,1.75,5,NULL)', (b'bytes',))
                db.execute('INSERT INTO "with""quote" VALUES (4,?,?,NULL,6,?)', ('string', b'bytes', 'test'))
                db.execute('CREATE TABLE "empty" (payload BLOB)')
                db.commit()
            finally:
                db.close()
            (target / 'bad.stage.sqlite').write_bytes(b'excluded')
            inv = verify.Inventory()
            verify.collect_structures(inv, root)
            key = ('s_test_study', 'with"quote')
            self.assertEqual(inv.counts[key], 2)
            self.assertEqual(inv.counts['s_test_study', 'empty'], 0)
            self.assertEqual(inv.columns[key], [('k', 'bigint'), ('mixed', 'text'), ('data', 'bytea'),
                                                ('score', 'double precision'), ('sampled', 'bigint'), ('label', 'text')])
            self.assertEqual(inv.manifest[key][:2], ['test-study.sqlite', 2])
            self.assertEqual(inv.excluded, ['bad.stage.sqlite'])
            self.assertTrue(verify.compare(inv, deepcopy(inv))['ok'])
            for fault in ('missing', 'extra', 'count', 'manifest', 'type', 'all_text', 'schema'):
                with self.subTest(fault=fault):
                    pg = deepcopy(inv)
                    if fault == 'missing':
                        del pg.counts[key]
                    elif fault == 'extra':
                        pg.counts['s_test_study', 'stale'] = 8
                    elif fault == 'count':
                        pg.counts[key] -= 1
                    elif fault == 'manifest':
                        pg.manifest[key][1] = 0
                    elif fault == 'type':
                        pg.columns[key][2] = ('data', 'text')
                    elif fault == 'all_text':
                        pg.columns[key] = [(col, 'bytea' if typ == 'bytea' else 'text')
                                           for col, typ in inv.columns[key]]
                    else:
                        pg.schemas.add('s_unexpected')
                    self.assertFalse(verify.compare(inv, pg)['ok'])

    def test_splits_detect_same_total_wrong_catalog(self):
        source = verify.Inventory()
        for table in verify.CATALOG_TABLES:
            source.core(table, 'stock25', 3)
            source.core(table, 'stock251', 4)
            source.columns['public', table] = [('catalog', 'text')]
        pg = deepcopy(source)
        pg.split['edb_deep_links'] = {'stock25': 4, 'stock251': 3}
        report = verify.compare(source, pg)
        self.assertFalse(report['ok'])
        self.assertEqual(report['actual']['rows'], report['expected']['rows'])
        self.assertIn('public.edb_deep_links: catalog splits', report['errors'])

    def test_identity_checks_require_all_counts_and_no_leaks(self):
        tables = (*verify.STAMP_TABLES, *verify.DOCUMENT_TABLES)
        rows = [['redaction', table, i, 0] for i, table in enumerate(tables, 1)]
        source = verify.Inventory()
        for _, table, count, _ in rows:
            key = tuple(table.split('.'))
            source.counts[key] = count
            if key[0] != 'public':
                source.manifest[key] = ['study.sqlite', count, 8192]
        pg = deepcopy(source)
        pg.redactions = verify.parse_rows(b'\n'.join(json.dumps(row).encode() for row in rows)).redactions
        report = verify.compare(source, pg, require_redaction=True)
        self.assertTrue(report['ok'])
        self.assertEqual(len(report['identityChecks']), 6)
        for case in ('missing', 'wrong_total', 'found'):
            with self.subTest(case=case):
                bad = deepcopy(pg)
                if case == 'missing':
                    del bad.redactions['public.edb_sources']
                elif case == 'wrong_total':
                    bad.redactions['s_source_files.files']['checked'] -= 1
                else:
                    bad.redactions['public.edb_documents']['flagged'] = 1
                check = verify.compare(source, bad, require_redaction=True)
                self.assertFalse(check['ok'])
                self.assertIn('docs/REDACTION.md', check['errors'][0])

    def test_verifies_p8_projection_even_when_json_survives(self):
        report, _, _ = p8_report.render_outputs(public=True)
        table = 'edb_p8_predictions'
        source = verify.Inventory(columns=verify.public_columns())
        verify.predictions(source, report)
        source.counts['public', table] = 15
        rows = [['columns', 'public', table, source.columns['public', table]], ['count', 'public', table, 15]]
        for p in report['predictions']:
            rows.append(['detail', table, p['id'], p['kind'], p['label'], p['runtimeClaimMade'], p['sessionId'], p])

        def check():
            pg = verify.parse_rows(b'\n'.join(json.dumps(r).encode() for r in rows))
            return verify.compare(source, pg)

        self.assertTrue(check()['ok'])
        rows[2][5:7] = [False, None]
        bad = check()
        self.assertFalse(bad['ok'])
        self.assertIn('public.edb_p8_predictions: projected rows', bad['errors'])
        self.assertNotIn(report['liveSessionId'], json.dumps(bad))
        report['predictions'][0]['sessionId'] = None
        with self.assertRaises(ValueError):
            verify.predictions(verify.Inventory(), report)

    def test_public_reference_round_trip_and_typed_row_corruption(self):
        inv = verify.Inventory(columns=verify.public_columns())
        inv.counts = {key: 1 for key in inv.columns}
        for name in verify.CATALOG_TABLES:
            inv.core(name, 'stock251', 1)
            if name != 'edb_classifications':
                inv.core(name, 'stock25', 1)
        for name in (*verify.TYPED, 'edb_meta', 'edb_classifications', 'edb_documents'):
            inv.detail(name, ['private marker', name])
        inv.catalogs = {c: ['private marker', None, build] for c, build in verify.BUILDS.items()}
        inv.schemas.add('s_study')
        key = 's_study', 'record'
        inv.columns[key] = [('name', 'text')]
        inv.counts[key] = 2
        inv.manifest[key] = ['private marker', 2, 319]
        inv.excluded.append('private marker')
        with patch.object(verify, 'source_inventory') as files:
            encoded = json.dumps(verify.public_reference(inv))
            files.assert_not_called()
        self.assertNotIn('private marker', encoded)
        restored = verify.inventory_from_reference(json.loads(encoded))
        self.assertTrue(verify.compare(restored, inv)['ok'])
        self.assertEqual(verify.public_reference(restored), json.loads(encoded))
        inv.detail('edb_meta', ['private marker', 'edb_meta'])
        self.assertIn('public.edb_meta: projected rows', verify.compare(restored, inv)['errors'])
        inv.manifest[key][1] += 1
        self.assertIn('s_study.record: structure manifest', verify.compare(restored, inv)['errors'])
        inv.catalogs['stock251'][0] = 'different'
        self.assertFalse(verify.compare(restored, inv)['catalogIdentityMatches'])

    def test_reference_cli_checks_completeness_before_contacting_database(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(verify, 'pg_inventory') as pg:
            ref = Path(folder) / 'published.json'
            ref.write_text(json.dumps(verify.public_reference(verify.Inventory())), encoding='utf-8')
            output = Path(folder) / 'audit.json'
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), patch.object(verify, 'source_inventory') as files:
                rc = verify.main(['--reference', str(ref), '--output', str(output)])
                files.assert_not_called()
            self.assertNotEqual(rc, 0)
            self.assertIn('Incomplete reference inventory', json.loads(output.read_bytes())['errors'])
            pg.assert_not_called()

    def test_query_uses_one_read_only_snapshot_and_no_password_argument(self):
        with patch.dict('os.environ', {'EDGEDB_PGPASSWORD': 'dummy-test-only', 'EDGEDB_PGDATABASE': 'isolated'}):
            with patch.object(verify.subprocess, 'run') as call:
                call.return_value.returncode = 0
                call.return_value.stdout = b''
                verify.pg_inventory(None)
        sql = call.call_args.kwargs['input'].decode()
        self.assertIn('REPEATABLE READ READ ONLY', sql)
        self.assertIn('count(*)', sql)
        self.assertNotIn('reltuples', sql)
        self.assertNotIn('dummy-test-only', str(call.call_args.args))
        self.assertEqual(call.call_args.kwargs['env']['PGDATABASE'], 'isolated')

    def test_missing_inputs_write_a_failed_manifest_without_contacting_postgres(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(verify, 'pg_inventory') as postgres:
            output = Path(folder) / 'audit.json'
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc = verify.main(['--source', folder, '--output', str(output)])
            self.assertNotEqual(rc, 0)
            self.assertFalse(json.loads(output.read_bytes())['ok'])
            postgres.assert_not_called()
