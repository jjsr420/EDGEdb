"""Physical duplicate owners, precise ID locations and stable page boundaries."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from edgedb.names import depot_id
from edgedb.sector_tails import LAYOUTS, encode_page, tail_users
from edgedb.storage import DDL as CATALOG_DDL
from tools.index_sector_tails import DDL as TAIL_DDL
from tools.index_tail_users import DDL, collect, slot_coverage


class TailUserTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        (self.home/'structures').mkdir()
        self.path = self.home/'structures'/'tail-uses.sqlite'
        self.name = r'base\one.mesh'
        self.key = 'depot:'+depot_id(self.name)
        self.stock = self.enterContext(closing(sqlite3.connect(':memory:')))
        self.stock.executescript(CATALOG_DDL)
        self.stock.executemany('INSERT INTO providers(k,sid,ordinal) VALUES (?,?,?)',
                               [(self.key,1,2),(self.key,3,4)])
        self.stock.execute('INSERT INTO names VALUES (?,?,?)',(self.key,self.name,'fixture'))
        self.db = self.enterContext(closing(sqlite3.connect(':memory:')))
        self.db.executescript(TAIL_DDL)
        self.db.executemany('INSERT INTO owners VALUES (?,?,?,?,?)',
                            [('test',1,2,'depot:3',1), ('test',4,5,'depot:3',1)])
        self.db.execute("INSERT INTO blocks VALUES (1,'sha','{}')")
        self.page(0,7,'worldInstancedMeshNode','meshGroup',200,200,8,int(self.key[6:]))
        self.page(200,8,'worldCookedStaticDecalNode','decal',50000,1,0,2**64-1)

    def page(self, start, chunk, owner, role, at, count, column, key):
        fmt, names = LAYOUTS[role]
        data = [0]*len(names)
        data[column] = key
        payload = encode_page(role,fmt.pack(*data)*count)
        self.db.execute('INSERT INTO pages VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                        (1,start,start+count,chunk,owner,at,fmt.size,role,None,'source',0,payload))

    def publish(self):
        with closing(sqlite3.connect(self.path)) as output:
            output.executescript(DDL)
            return collect(self.db,output,self.stock,'test',dict(snapshot='abc',checked=2,generation='gen'))

    def test_all_copies_and_exact_hash_offsets(self):
        summary = self.publish()
        self.assertEqual((summary['occurrences'],summary['named'],summary['absent']),(402,400,2))
        self.assertEqual(summary['multipleProviders'],400)
        p = tail_users(self.home,'test','abc',self.name,offset=199,limit=2)
        self.assertEqual(p['targetName'],self.name)
        self.assertEqual(p['targetProviders'],2)
        self.assertEqual([(r['sid'],r['ordinal'],r['index'],r['offset']) for r in p['matches']],
                         [(1,2,199,232+199*64),(4,5,0,232)])
        self.assertEqual(p['total'],400)
        self.assertEqual(p['nextOffset'],201)
        page = tail_users(self.home,'test','abc',self.key,offset=255,limit=3)
        self.assertEqual([r['element'] for r in page['matches']],[55,56,57])
        absent = tail_users(self.home,'test','abc',str(2**64-1))
        self.assertEqual(absent['total'],2)
        self.assertEqual(absent['targetProviders'],0)
        self.assertIsNone(absent['targetName'])
        self.assertEqual(absent['matches'][0]['field'],'materialId')
        self.assertEqual(absent['matches'][0]['offset'],50000)
        self.assertIsNone(absent['nextOffset'])
        json.dumps(p)

    def test_unavailable_snapshot_and_no_matches_are_distinct(self):
        self.assertIsNone(tail_users(self.home,'test','abc',self.key))
        self.publish()
        self.assertIsNone(tail_users(self.home,'test','wrong',self.key))
        self.assertEqual(tail_users(self.home,'test','abc','123')['total'],0)
        self.assertEqual(tail_users(self.home,'test','abc',self.key,offset=401)['matches'],[])
        with self.assertRaises(ValueError):
            tail_users(self.home,'test','abc',self.key,limit=0)

    def test_reject_inferred_reference(self):
        self.db.execute("UPDATE pages SET proof='inferred'")
        with self.assertRaisesRegex(ValueError,'location'):
            self.publish()

    def test_unset_material_slots_are_counted_without_links(self):
        self.page(201,9,'worldCookedStaticDecalNode','decal',50036,1,0,0)
        report = dict(catalogs=dict(test=self.publish()))
        with closing(sqlite3.connect(self.path)) as db:
            slot_coverage(db,report)
        stats = report['slotCoverage']['test']
        self.assertEqual(stats['emptyByField'],{'materialId':2})
        self.assertEqual((stats['nonzero'],stats['absentNonzero']),(402,2))
        page = tail_users(self.home,'test','abc','depot:0')
        self.assertEqual((page['targetStatus'],page['matches'],page['emptySlots']),('empty',[],2))
