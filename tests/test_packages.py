"""Small synthetic REDpackages. No game data or local index required."""
import json
from pathlib import Path
import sqlite3
from struct import pack, pack_into
from tempfile import TemporaryDirectory
import unittest
import zlib

from edgedb.names import depot_id
from edgedb.packages import (APPEARANCE, ENTITY, VERSION, package_slots,
                               read_package, read_compiled, package_users)
from tools.index_packages import DDL

MAX_ID = 2**64-1


def fixture(hashed=True, *, pointer=0, root_id=MAX_ID, obj_id=MAX_ID):
    names = ['entMeshComponent', 'name', 'CName', 'same', 'id', 'CRUID', 'mesh', 'raRef:CMesh',
             'link', 'handle:entMeshComponent', 'slots', 'array:gameOccupantSlotData',
             'role', 'gameMountingSlotRole', 'workSpotResource', 'rRef:workWorkspotResource']
    path = pack('<Q', MAX_ID) if hashed else b'base\\x.mesh'
    refs = pack('<I', 4 | len(path)<<23 | 1<<31) + path
    name_start = len(refs)+4*len(names)
    entries, strings = bytearray(), bytearray()
    for name in names:
        value = name.encode()+b'\0'
        entries.extend(pack('<I', (name_start + len(strings)) | len(value)<<24))
        strings.extend(value)
    meta = refs + entries + strings
    first = len(meta)+16
    # Two nested records. The final 16-bit enum determines where the next starts.
    slot = pack('<H', 2)+pack('<HHIHHI', 14, 15, 18, 12, 13, 20)+pack('<hH', 0, 3)
    body = b''.join((pack('<H', 5), pack('<HHI', 1, 2, 42), pack('<HHI', 4, 5, 44),
                     pack('<HHI', 6, 7, 52), pack('<HHI', 8, 9, 54), pack('<HHI', 10, 11, 58),
                     pack('<HQhiI', 3, obj_id, pointer, 1, 2), slot, slot))
    second = pack('<HHHIH', 1, 1, 2, 10, 3)
    header = pack('<BBHI6IhHQ', 4, 2, 7, 1, 0, 4, len(refs), name_start, len(meta), first,
                  -1, 1, root_id)
    return header + meta + pack('<4I', 0, first, 0, first+len(body)) + body + second


def outer(owner, pointer):
    strings, names = bytearray(), bytearray()
    tp = 'DataBuffer' if owner == ENTITY else 'serializationDeferredDataBuffer'
    for name in ('', owner, 'compiledData', tp, 'name', 'CName', 'variant'):
        names.extend(pack('<II', len(strings), 0))
        strings.extend(name.encode()+b'\0')
    value = pack('<I', pointer | 0x80000000) if owner == ENTITY else pack('<H', pointer)
    body = (b'\0' + pack('<HHIH', 4, 5, 6, 6) + pack('<HHI', 2, 3, len(value)+4)
            + value + b'\0\0')
    start = 160+len(strings)+len(names)+24+48
    export = pack('<HHIIIII', 1, 0, 0, len(body), start, 0, 0)
    buffers = pack('<6I', 0, 0, start+len(body), 22, 32, 0)*2
    header = bytearray(160)
    pack_into('<4sI', header, 0, b'CR2W', 195)
    for i, data, size in ((0, strings, 1), (1, names, 8), (4, export, 24), (5, buffers, 24)):
        pack_into('<II', header, 40+i*12, len(header), len(data)//size)
        header.extend(data)
    return header+body


class PackageTests(unittest.TestCase):
    def test_owner_relative_pointers(self):
        for owner in (ENTITY, APPEARANCE):
            slot, = package_slots(outer(owner, 2))
            self.assertEqual((slot['chunk'], slot['name'], slot['buffer'], slot['size']), (0, 'variant', 2, 32))
            with self.assertRaises(ValueError):
                package_slots(outer(owner, 3))

    def test_object_identity_and_zero_based_targets(self):
        p = read_package(fixture(), APPEARANCE)
        a, b = p['objects']
        self.assertEqual(a['name'], b['name'])
        self.assertEqual(a['id'], str(MAX_ID))
        self.assertEqual(a['status'], 'id-agrees')
        self.assertEqual(a['comparison'], 'no-authored-array')
        self.assertEqual(b['status'], 'nested')
        self.assertEqual(p['handles'][0]['object'], 1)
        self.assertEqual(p['imports'][0]['target'], 'depot:'+str(MAX_ID))
        self.assertTrue(p['imports'][0]['sync'])
        self.assertEqual([r['field'] for r in p['references']],
                         ['mesh', 'slots[0].workSpotResource', 'slots[1].workSpotResource'])
        self.assertEqual(p['unboundImports'], 0)
        self.assertEqual(read_package(fixture(False))['imports'][0]['target'], 'depot:'+depot_id('base\\x.mesh'))

    def test_comparison_never_falls_back_to_name(self):
        authored = [dict(chunk=4, type='entMeshComponent', name='same', id='5')]
        p = read_package(fixture(root_id=5), APPEARANCE, authored=authored)
        self.assertEqual(p['objects'][0]['status'], 'id-mismatch')
        self.assertEqual(p['objects'][0]['comparison'], 'compiled-only')
        self.assertEqual(p['unmatchedAuthored'], authored)
        authored[0]['id'] = str(MAX_ID)
        p = read_package(fixture(), APPEARANCE, authored=authored)
        self.assertEqual(p['objects'][0]['authoredChunk'], 4)
        p = read_package(fixture(), APPEARANCE, authored=authored*2)
        self.assertEqual(p['objects'][0]['comparison'], 'ambiguous')

    def test_bad_data_does_not_bind_to_import_zero(self):
        p = read_package(fixture(pointer=2), APPEARANCE)
        self.assertEqual(len(p['references']), 2)
        self.assertEqual(p['issues'], {'bad-reference-index': 1})
        p = read_package(fixture(pointer=-1), APPEARANCE)
        self.assertEqual(len(p['references']), 2)
        self.assertFalse(p['issues'])
        for size in (0, 27, 28, 32, 36, 44, len(fixture())-1):
            with self.assertRaises(ValueError):
                read_package(fixture()[:size], APPEARANCE)
        bad = bytearray(fixture())
        pack_into('<I', bad, 12, 2**32-1)
        with self.assertRaises(ValueError):
            read_package(bad, APPEARANCE)

    def test_uncertain_root_order_cannot_verify_identity(self):
        bad = bytearray(fixture())
        at = read_package(bad, APPEARANCE)['handles'][0]['offset']
        pack_into('<i', bad, at, 0)
        package = read_package(bad, APPEARANCE)
        self.assertEqual(package['issues'], {'uncertain-root-order': 1})
        self.assertIsNone(package['objects'][0]['rootId'])
        self.assertEqual(package['objects'][0]['status'], 'unverified-root')

    def test_pinned_reader_and_reverse_round_trip(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home/'structures').mkdir()
            db = sqlite3.connect(home/'structures'/'packages.sqlite')
            db.executescript(DDL)
            db.execute("INSERT INTO meta VALUES ('version',?)", (VERSION,))
            db.execute("INSERT INTO owners VALUES ('a','pin',1,2,'depot:3','h','d','r',0)")
            db.execute("INSERT INTO results VALUES ('r','decoded','{}','{}')")
            item = read_package(fixture(), APPEARANCE)
            blob = zlib.compress(json.dumps(item).encode())
            db.execute("INSERT INTO packages VALUES (8,'r',9,2,'variant','owner',42,500,'sha',2,3,9,1,NULL,?)", (blob,))
            db.execute('INSERT INTO uses VALUES (?,8,3)', (MAX_ID-2**63,))
            db.commit()
            db.close()
            self.assertEqual(read_compiled(home, 'a', 'stale', 1, 2)['status'], 'snapshot-mismatch')
            self.assertEqual(read_compiled(home, 'a', 'pin', 1, 2, 7)['status'], 'none')
            fwd = read_compiled(home, 'a', 'pin', 1, 2, 9, limit=1, offset=1)
            reverse = package_users(home, 'a', 'pin', MAX_ID, limit=1, offset=1)
            self.assertEqual(reverse['total'], 3)
            self.assertEqual(reverse['nextOffset'], 2)
            self.assertEqual(reverse['references'][0]['field'], fwd['references'][0]['field'])
            self.assertEqual(reverse['references'][0]['referenceIndex'], 1)
            self.assertEqual(fwd['references'][0]['referenceIndex'], 1)
            self.assertEqual(reverse['references'][0]['chunk'], 9)
            self.assertEqual(reverse['references'][0]['id'], str(MAX_ID))
            with self.assertRaises(ValueError):
                package_users(home, 'a', 'pin', MAX_ID+1)
            with self.assertRaises(ValueError):
                read_compiled(home, 'a', 'pin', 1, 2, limit=0)
