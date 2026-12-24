from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from struct import pack
import tempfile
import unittest

from edgedb.names import depot_id
from edgedb.sector_tails import VERSION, LAYOUTS, layout, read_tails, tail_summary, _targets
from edgedb.storage import DDL as CATALOG_DDL, SCHEMA
from tools.index_sector_tails import DDL, inspect


def length(value):
    first = (value & 63) | (64 if value >= 64 else 0)
    buf = bytearray([first])
    value >>= 6
    while value:
        buf.append((value & 127) | (128 if value >= 128 else 0))
        value >>= 7
    return bytes(buf)


def inspect_appendix(data, owner, chunk=0, prefix=0):
    raw = memoryview(bytes(prefix) + data)
    spans = [(chunk,owner,None,None,prefix,len(data),sha256(data).hexdigest(),prefix)]
    return inspect(raw,spans)


class SectorAppendixTests(unittest.TestCase):
    def test_known_layouts_and_exact_dimensions(self):
        for kind, (fmt, fields) in LAYOUTS.items():
            self.assertEqual(len(fmt.unpack(bytes(fmt.size))), len(fields), kind)
        for owner, size, extra in (
            ('StaticMesh',33,b''),('GenericProxyMesh',41,b''),('StaticDecal',36,b'\x01'+bytes(16)),
            ('BendedMesh',30,b'\x01'+bytes(64)+b'\x01'+bytes(32)),('CableMesh',46,b'\0\0'),
            ('AcousticSector',21,bytes(4)),('Collision',48,b''),('FoliageDestruction',64,bytes(5))):
            block = length(size*3) + bytes(size*3) + extra
            name = 'worldCooked'+owner+'Node'
            with self.subTest(owner=owner):
                spans = layout(name,block)
                self.assertEqual(spans[1][3],3)
                self.assertEqual(sum(p[1] for p in spans),len(block))
                with self.assertRaises(ValueError):
                    layout(name,block[:-1])
        inferred = layout('worldInstancedOccluderNode', b'\x54\x01' + bytes(84*64))
        self.assertEqual(inferred[-1][3:5], (84,'inferred'))
        for bad in (b'\x80',b'\x40',b'\x40\x80\x80\x80\x80', b'\x22'+bytes(34)):
            with self.assertRaises(ValueError):
                layout('worldCookedStaticMeshNode',bad)

    def test_curve_arrays_and_persistent_spot_optional_yaw(self):
        data = pack('<I',16) + (pack('<I5fBB',1,1,2,3,4,5,0,1)*16)
        rows = layout('test',data,'[16]curveData:HDRColor')
        self.assertEqual(sum(r[2]=='colorKey' for r in rows),16)
        names = {i:s for i,s in enumerate(
            'worldPosition WorldPosition x y z FixedPoint Bits Int32 globalNodeId worldGlobalNodeID hash Uint64 yaw Float'.split(),1)}
        def prop(key, typ, value):
            return pack('<HHI',key,typ,len(value)+4)+value
        def obj(value):
            return b'\0'+value+b'\0\0'
        xyz = obj(b''.join(prop(k,6,obj(prop(7,8,pack('<i',k)))) for k in (3,4,5)))
        fixed = prop(1,2,xyz) + prop(9,10,obj(prop(11,12,pack('<Q',2**63))))
        data = pack('<I',2) + obj(fixed) + obj(fixed+prop(13,14,pack('<f',0)))
        rows = layout('test',data,'array:AISpotPersistentData',names=names)
        self.assertEqual([r[1] for r in rows],[4,110,122])
        self.assertEqual(LAYOUTS['persistentSpot'][0].unpack_from(data,4),(3,4,5,2**63))
        names[7] = 'unexpected'
        with self.assertRaises(ValueError):
            layout('test',data,'array:AISpotPersistentData',names=names)

    def test_partial_custom_workspots_and_malformed_ranges(self):
        data = bytes(60) + pack('<4f',0,0,0,1)
        for prefix in (0,3):
            summary,pages,_,_ = inspect_appendix(data[prefix:],'AITrafficWorkspotCompiled',prefix=prefix)
            self.assertEqual(summary['inferredBytes'],56)
            self.assertEqual(summary['unknownBytes'],20-prefix)
            self.assertEqual([p[4] for p in pages],[prefix,8,32,44])
        summary,pages,_,_ = inspect_appendix(b'\1','worldCookedStaticMeshNode')
        self.assertEqual(summary['unknownBytes'],1)
        self.assertEqual(json.loads(pages[0][-1])['sha256'],sha256(b'\1').hexdigest())
        with self.assertRaisesRegex(ValueError, 'differs'):
            inspect(memoryview(b'X'),[(1,'AreaShapeOutline',None,None,0,1,'bad',0)])

    def test_reader_pins_snapshot_and_crosses_storage_pages(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        (home/'structures').mkdir()
        data = length(33*300) + pack('<QQfI9B',2**64-1,21,3,4,*range(9))*300
        summary,pages,_,_ = inspect_appendix(data,'worldCookedStaticMeshNode',chunk=8)
        with closing(sqlite3.connect(home/'structures'/'tails.sqlite')) as db:
            db.executescript(DDL)
            db.execute('INSERT INTO catalogs VALUES (?,?,?,?)',('stock','abc',VERSION,'{"checked":1}'))
            db.execute('INSERT INTO blocks VALUES (?,?,?)',(1,'block',json.dumps(summary)))
            db.execute('INSERT INTO owners VALUES (?,?,?,?,?)',('stock',2,3,'depot:1',1))
            db.executemany('INSERT INTO pages VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',[(1,*p) for p in pages])
            db.commit()
        self.assertIsNone(read_tails(home,'stock','wrong',2,3))
        self.assertEqual(tail_summary(home,'stock','abc')['checked'],1)
        page = read_tails(home,'stock','abc',2,3,chunk=8,offset=255,limit=4)
        self.assertEqual(page['nextOffset'],259)
        self.assertEqual([r['element'] for r in page['rows']],[254,255,256,257])
        self.assertEqual(page['rows'][2]['values']['meshId'],str(2**64-1))
        self.assertEqual(read_tails(home,'stock','abc',2,3,chunk=9)['total'],0)
        with self.assertRaises(ValueError):
            read_tails(home,'stock','abc',2,3,limit=0)

    def test_names_require_exact_spelling_and_pinned_provider(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        snapshot = 'd'*64
        (home/'stock.json').write_text(json.dumps(dict(schema=SCHEMA,snapshot=snapshot)),encoding='utf8')
        name = r'base\model.mesh'
        key = 'depot:'+depot_id(name)
        with closing(sqlite3.connect(home/('stock-'+snapshot+'.sqlite'))) as db:
            db.executescript(CATALOG_DDL)
            db.execute("INSERT INTO meta VALUES ('info',?)",(json.dumps(dict(id='stock',snapshot=snapshot)),))
            db.executemany('INSERT INTO providers(k,sid,ordinal) VALUES (?,?,?)',
                           [(key,1,0),(key,2,0),('depot:1',1,1)])
            db.executemany('INSERT INTO names VALUES (?,?,?)',
                           [(key,name,'fixture'),('depot:1',name,'wrong hash'),('depot:2',name,'absent')])
            db.commit()
        rows = [dict(role='meshGroup',offset=10,values=dict(meshId=key[6:])),
                dict(role='decal',offset=20,values=dict(materialId='1')),
                dict(role='acoustic',offset=30,values=dict(dataId='2')),
                dict(role='foliage',offset=40,values=dict(foliageResourceHash=key[6:]))]
        _targets(home,'stock',snapshot,rows)
        self.assertEqual((rows[0]['targetName'],rows[0]['targetOffset'],rows[0]['targetProviders']),(name,42,2))
        self.assertEqual([r['targetStatus'] for r in rows[:3]],['named','unnamed','absent'])
        self.assertNotIn('target',rows[3])
        _targets(home,'stock','different',rows)
        self.assertEqual(rows[0]['targetStatus'],'catalog-unavailable')
        self.assertIsNone(rows[0]['targetName'])
