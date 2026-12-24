"""Exact archive dependency to flag-0 import correspondence on synthetic edges."""
import json
import sqlite3
import unittest
from contextlib import contextmanager, closing

from edgedb import correspondence


def guard(flags):
    return json.dumps(['depot:target', flags, 'SampleClass', None])


@contextmanager
def database():
    db = sqlite3.connect(':memory:')
    try:
        yield _seeded(db)
    finally:
        db.close()


def _seeded(db):
    db.execute('''CREATE TABLE edges(src TEXT, dst TEXT, sid INTEGER, ordinal INTEGER,
        pos INTEGER, label TEXT, verb TEXT, location TEXT, guard TEXT, corresponds INTEGER)''')
    rows = [
        ('depot:a', 'depot:b', 1, 10, 0, None, None, None, None, None),
        ('depot:a', 'depot:b', 1, 10, 1, None, None, None, None, None),
        ('depot:a', 'depot:b', 1, 10, 0, 'h', 'imports', 'loc 0', guard(0), None),
        ('depot:a', 'depot:b', 1, 10, 1, 'h', 'imports', 'loc 1', guard(0), None),
        ('depot:a', 'depot:c', 1, 10, 2, 'h', 'imports', 'loc 2', guard(4), None),
        ('depot:a', 'embedded:a:1:3', 1, 10, 3, 'h', 'embeds', 'loc 3', guard(8), None),
        ('depot:d', 'depot:e', 2, 20, 0, 'm', 'media', 'loc m', None, None),
    ]
    db.executemany('INSERT INTO edges VALUES (?,?,?,?,?,?,?,?,?,?)', rows)
    return db


class CorrespondenceTests(unittest.TestCase):
    def test_exact_multiset_report(self):
        with database() as db:
            report = correspondence.report(db)
            self.assertEqual(report['archiveDependencyRows'], 2)
            self.assertEqual(report['flag0HeaderImports'], 2)
            self.assertEqual(report['matchedPairs'], 2)
            self.assertEqual(report['unmatchedDependencies'], 0)
            self.assertEqual(report['unmatchedFlag0Imports'], 0)
            self.assertEqual(report['headerImportRows'], 4)
            self.assertEqual(report['headerFlags'], {'0': 2, '4': 1, '8': 1})
            self.assertEqual(report['cr2wExternalImports'], 3)
            self.assertEqual(report['cr2wEmbeddedHandles'], 1)
            self.assertEqual(report['mediaRows'], 1)
            self.assertEqual(report['edgeRows'], 7)
            self.assertEqual(len(report['examples']), 2)
            self.assertEqual([x['dependencyPosition'] for x in report['examples']], [0, 1])
            self.assertEqual(len(report['mappingSha256']), 64)

    def test_repeat_multiplicity_must_match(self):
        with database() as db:
            db.execute("DELETE FROM edges WHERE rowid=4")
            with self.assertRaisesRegex(ValueError, 'Unmatched'):
                list(correspondence.matched_pairs(db))

    def test_target_mismatch_rejected(self):
        with database() as db:
            db.execute("UPDATE edges SET dst='depot:other' WHERE rowid=3")
            with self.assertRaisesRegex(ValueError, 'differ'):
                list(correspondence.matched_pairs(db))

    def test_link_edges_populates_both_directions(self):
        with database() as db:
            self.assertEqual(correspondence.link_edges(db), 2)
            links = dict(db.execute('SELECT rowid,corresponds FROM edges'))
            self.assertEqual(links, {1: 3, 2: 4, 3: 1, 4: 2, 5: None, 6: None, 7: None})

    def test_tolerant_report_and_link_record_unmatched_rows(self):
        with database() as db:
            db.execute("DELETE FROM edges WHERE rowid=4")
            report = correspondence.report(db, strict=False)
            self.assertEqual(report['matchedPairs'], 1)
            self.assertEqual((report['unmatchedDependencies'], report['unmatchedFlag0Imports']), (1, 0))
            self.assertEqual(correspondence.link_edges(db), 1)
            links = dict(db.execute('SELECT rowid,corresponds FROM edges'))
            self.assertEqual(links, {1: 3, 2: None, 3: 1, 5: None, 6: None, 7: None})

    def test_link_edges_requires_schema_column(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE edges(src TEXT,dst TEXT,sid INTEGER,ordinal INTEGER,pos INTEGER,label TEXT,verb TEXT,guard TEXT)')
            with self.assertRaisesRegex(ValueError, 'lacks a corresponds column'):
                correspondence.link_edges(db)


if __name__ == '__main__':
    unittest.main()
