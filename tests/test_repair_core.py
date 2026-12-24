from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import struct
from tempfile import TemporaryDirectory
import unittest

from edgedb.bridge import reply
from edgedb.demo import demo
from edgedb.query import Reader
from edgedb.service import dispatch
from edgedb.storage import current
from edgedb.traversal import shortest,MAX_DEPTH,MAX_ROW,Position
from tools.repair_lipsync import scene_name
from tools.repair_payloads import compare,read_segment
from tools.repair_wind import decode


class Repairs(unittest.TestCase):
    def test_protocol(self):
        data=json.dumps(dict(result='Mañana'),ensure_ascii=False).encode()
        self.assertEqual(reply(BytesIO(b'Content-Length: %d\r\n\r\n'%len(data)+data))['result'],'Mañana')
        for content in (b'',b'A\n\n',b'content-length: 3\n\n{}',
                        b'Content-Length: 2\nContent-Length: 2\n\n{}',
                        b'Content-Length: 20000000\n\n'):
            with self.assertRaises(ValueError):
                reply(BytesIO(content))

    def test_payload_classification(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE files(k,cat,recorded,sha,layout)')
            db.execute('CREATE INDEX resource ON files(k,cat)')
            cases=[('a','a','a'),('a','a','b'),('b','a','a'),('a','b','a')]
            for i,r in enumerate(cases):
                db.execute("INSERT INTO files VALUES(?,'stock25','a','a','a')",(str(i),))
                db.execute("INSERT INTO files VALUES(?,'stock251',?,?,?)",(str(i),*r))
            for key,group in [('4',('x','y')),('5',('x','x'))]:
                for k in group:
                    db.execute("INSERT INTO files VALUES(?,'stock25',?,?,?)",(key,k,k,k))
                for k in (group[::-1] if key=='4' else ['x']):
                    db.execute("INSERT INTO files VALUES(?,'stock251',?,?,?)",(key,k,k,k))
            self.assertEqual([r[1] for r in compare(db)],['identical','changed segments','index only','changed bytes','identical','multiplicity'])

    def test_segment_bounds(self):
        from hashlib import sha256
        digest=sha256()
        self.assertEqual(read_segment(BytesIO(b'ABC'),1,2,2,digest),0)
        self.assertEqual(digest.hexdigest(),sha256(b'BC').hexdigest())
        with self.assertRaises(OSError):
            read_segment(BytesIO(b'X'),1,2,2,digest)
        with self.assertRaises(ValueError):
            read_segment(BytesIO(b'ABC'),0,3,5,digest)

    def test_scene(self):
        self.assertEqual(scene_name(r'base\scenes\lipsync\en\test\actor.anims'),r'base\scenes\test.scene')
        self.assertIsNone(scene_name(r'base\actor.anims'))

    def test_wind_roundtrip(self):
        fields=[1]+[float(x) for x in range(246)]
        b=struct.pack('<I246f',*fields)
        self.assertEqual(decode(b),(1,fields[1:]))
        for bad in [b[:-1],b'\x00'*988,b[:4]+struct.pack('<f',float('nan'))+b[8:]]:
            with self.assertRaises(ValueError):
                decode(bad)

    def test_large_cursor_fits(self):
        vals=[MAX_ROW]*MAX_DEPTH
        position=Position(MAX_DEPTH,vals,MAX_ROW,MAX_ROW,MAX_ROW,vals,MAX_ROW,vals)
        token=position.encode('scope')
        self.assertEqual(Position.resume(token,'scope',MAX_DEPTH),position)

    def test_unbounded_shortest(self):
        with TemporaryDirectory(dir=Path(__file__).parent) as folder:
            home=Path(folder)
            demo(home)
            path=current(home,'demo')
            with closing(sqlite3.connect(path)) as db,db:
                edges=[(f'x:{i}',f'x:{i+1}',str(i)) for i in range(80)]
                edges.append(('x:69','x:4','cycle'))
                db.executemany("INSERT INTO edges(src,dst,label,verb,location,guard) VALUES(?,?,?,'uses','test','null')",edges)
                db.execute("INSERT INTO names VALUES('x:0','start','test')")
            with Reader(path) as reader:
                for a,b,mode in [('x:0','x:80','uses'),('x:80','x:0','usedBy')]:
                    result=shortest(reader,a,b,mode)
                    self.assertEqual(len(result['edges']),80)
                    self.assertTrue(result['found'])
                self.assertFalse(shortest(reader,'x:80','x:0')['found'])
                self.assertEqual(shortest(reader,'x:80','x:80')['edges'],[])
            with self.assertRaises(ValueError):
                dispatch({'demo':path},'repairs',dict(catalog='demo',group='refs'))
