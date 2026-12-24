"""The bindings pager never exceeds its page budget and failed copies stay readable."""
import json
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgedb.query import Reader
from edgedb.storage import SCHEMA, fingerprint
from edgedb.structures import _copies, bindings, structure

BINDINGS = 50
SHA = 'c'*64


class BindingPages(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.home = self.folder/'home'
        self.generation = 'a'*64
        self.snapshot = 'b'*64
        side = self.home/'structures'/self.generation
        side.mkdir(parents=True)
        (self.home/'structures'/'current.json').write_text(json.dumps(
            {'schema': 2, 'generation': self.generation,
             'catalogs': {'test': {'snapshot': self.snapshot}}}), encoding='utf8')
        refs = [(slot, 0, 'field'+str(slot), slot, 'CName') for slot in range(BINDINGS)]
        refs_blob = zlib.compress(json.dumps(refs).encode())
        objects_blob = zlib.compress(json.dumps([[], [], [], []]).encode())
        (side/'0.bin').write_bytes(refs_blob+objects_blob)
        with closing(sqlite3.connect(side/'index.sqlite')) as index:
            index.execute("""CREATE TABLE records(sha TEXT PRIMARY KEY,shard INT,refs INT,meta INT,
                length INT,bindings INT,root TEXT,chunks INT,fields INT,buffers INT,bound INT,
                handles INT,arrays INT,opaque INT,unknownBytes INT)""")
            index.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                          (SHA, 0, 0, len(refs_blob), len(refs_blob)+len(objects_blob), BINDINGS,
                           'X', 1, 0, 0, 0, 0, 0, 0, 0))
            index.commit()
        path = self.home/'catalog.sqlite'
        db = sqlite3.connect(path)
        try:
            db.executescript("""
                CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
                CREATE TABLE sources(id INTEGER PRIMARY KEY,name TEXT);
                CREATE TABLE edges(src TEXT,dst TEXT,sid INT,ordinal INT,pos INT,label TEXT,
                    verb TEXT,location TEXT,guard TEXT);
                CREATE TABLE inspections(sid INT,ordinal INT,k TEXT,status TEXT,kind TEXT,
                    version INT,flags INT,imports INT,embedded INT,reason TEXT,sha TEXT);
                CREATE TABLE names(k TEXT,name TEXT,origin TEXT);
                CREATE TABLE providers(k TEXT,sid INT,ordinal INT,digest TEXT,storedSize INT,
                    rawSize INT,segLo INT,segHi INT,depLo INT,depHi INT);
                CREATE INDEX by_source ON edges(src);
                CREATE INDEX by_target ON edges(dst);
                """)
            info = dict(id='test', kind='stock', schema=SCHEMA, snapshot=self.snapshot, build='1.0',
                        rows=2*BINDINGS, distinct=3, sources=2, edges=2*BINDINGS, issues=0,
                        scenarios=[], profiles=[], examples=[], scope='Test fixture.')
            db.execute('INSERT INTO meta VALUES(?,?)', ('info', json.dumps(info)))
            db.execute('INSERT INTO sources VALUES(1,?)', ('a.archive',))
            db.execute('INSERT INTO sources VALUES(2,?)', ('b.archive',))
            db.execute('INSERT INTO inspections(sid,ordinal,k,status,kind,version,flags,imports,'
                       'embedded,reason,sha) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (1, 0, 'depot:2', 'decoded', 'CR2W', 191, 0, 0, 0, None, SHA))
            db.execute('INSERT INTO inspections(sid,ordinal,k,status,kind,version,flags,imports,'
                       'embedded,reason,sha) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (2, 0, 'depot:9', 'failed', 'Wwise bank', None, 0, 0, 0,
                        'Invalid Wwise bank structure', None))
            rows = [('depot:1', 'depot:2', 1, 0, slot, 'h', 'imports', 'x', '[]')
                    for slot in range(BINDINGS)]
            rows += [('depot:1', 'embedded:1:0:0', 1, 0, slot, 'h', 'embeds', 'x', '[]')
                     for slot in range(BINDINGS)]
            db.executemany('INSERT INTO edges VALUES(?,?,?,?,?,?,?,?,?)', rows)
            db.execute('INSERT INTO providers VALUES(?,2,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL)', ('depot:9',))
            db.commit()
        finally:
            db.close()
        self.path = path

    def test_full_header_page_continues_with_the_package_phase(self):
        with Reader(self.path) as r:
            page = bindings(r, self.home, 'depot:2')
            self.assertEqual(len(page['matches']), BINDINGS)
            scope = fingerprint([self.snapshot, 'depot:2', self.generation])[:16]
            self.assertEqual(page['nextCursor'], scope+'-p-0-0')
            again = bindings(r, self.home, 'depot:2', cursor=page['nextCursor'])
            self.assertEqual(again['matches'], [])
            self.assertIsNone(again['nextCursor'])

    def test_full_header_page_is_complete_outside_the_depot_namespace(self):
        with Reader(self.path) as r:
            page = bindings(r, self.home, 'embedded:1:0:0')
            self.assertEqual(len(page['matches']), BINDINGS)
            self.assertIsNone(page['nextCursor'])

    def test_failed_inspection_yields_a_failed_copy(self):
        with Reader(self.path) as r, closing(sqlite3.connect(
                self.home/'structures'/self.generation/'index.sqlite')) as raw:
            raw.row_factory = sqlite3.Row
            copies = list(_copies(r, 'depot:9', raw))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0]['status'], 'failed')
        self.assertEqual(copies[0]['chunks'], 0)

    def test_structure_page_reports_an_unreadable_copy(self):
        with Reader(self.path) as r:
            page = structure(r, self.home, 'depot:9')
            self.assertFalse(page['available'])
            self.assertIn('could not be read', page['reason'])


if __name__ == '__main__':
    unittest.main()
