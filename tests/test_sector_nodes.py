"""Synthetic sector envelopes and placement pages, with no stock dependencies."""
import json
from pathlib import Path
import sqlite3
from struct import pack, pack_into
from tempfile import TemporaryDirectory
import unittest

from edgedb.names import depot_id
from edgedb.sector_nodes import (VERSION, PAGE, ROW, node_ref_hash, node_summary, node_users, pack_nodes,
                                   read_nodes, sector_header)
from tools.index_sector_nodes import DDL, REVERSE

REF = '$/zone/#building;alias/door'
REF_ID = int(depot_id('$/zone/building/door'))
MAX_ID = 2**64-1


def placement(n, *, slot=None, padding=bytes(11), distance=200.0):
    bits = ((n%3 if slot is None else slot) | ((1 << 20 | 1 << 4) << 19)
            | (219 << 40) | (0x1234 << 48))
    return ROW.pack(n+.25, -17, 125, 0, 0, 0, 0, 1, 1, 2, 3,
                    1, 2, 3, 4, 5, 6, 7, 8, 9,
                    MAX_ID-1, REF_ID, MAX_ID-2, MAX_ID, bits, 50, distance, n, 1, padding)


def sector(count, *, refs=(REF,), variants=(0, 2), version=68):
    strings, names = bytearray(), bytearray()
    for name in ('', 'worldStreamingSector', 'worldEntityNode', 'worldMeshNode', 'level'):
        names.extend(pack('<II', len(strings), 0))
        strings.extend(name.encode()+b'\0')
    # Node slots 0 and 2 alias chunk 2. Node 1 resolves to chunk 1.
    appendix = (pack('<IBIII', 0x80000001, 3, 3, 2, 3) + bytes([len(refs)])
                + b''.join(bytes([0x80+len(ref)])+ref.encode() for ref in refs)
                + bytes([len(variants)]) + pack(f'<{len(variants)}ii', *variants, 1))
    body = b'\0'+pack('<HHIBH', 4, 1, 5, 3, 0)+pack('<II', version, len(appendix)+4)+appendix
    offset = 160+len(strings)+len(names)+24*4
    exports = pack('<HHIIIII', 1, 0, 0, len(body), offset, 0, 0)
    exports += b''.join(pack('<HHIIIII', i+2, 0, 0, 3, offset+len(body)+3*i, 0, 0) for i in range(2))
    buffers = pack('<6I', 0, 0, offset+len(body)+6, 45, ROW.size*count, 0)
    header = bytearray(160)
    pack_into('<4sI', header, 0, b'CR2W', 195)
    for i, data, stride in ((0, strings, 1), (1, names, 8), (4, exports, 24), (5, buffers, 24)):
        pack_into('<II', header, 40+12*i, len(header), len(data)//stride)
        header.extend(data)
    return header+body+bytes(6)


def write_index(home, raw, header):
    meta = sector_header(header)
    compressed, ids, pages = pack_nodes(raw, meta)
    (home/'structures').mkdir()
    db = sqlite3.connect(home/'structures'/'nodes.sqlite')
    db.executescript(DDL+REVERSE)
    counts = json.dumps(meta['counts'])
    db.execute("INSERT INTO info VALUES ('stock','pin',?,?)", (VERSION, json.dumps(dict(meta['counts'], external={}))))
    db.execute("INSERT INTO sectors VALUES ('stock',3,4,'depot:123','header','digest','result')")
    db.execute("INSERT INTO details VALUES ('result',5,?,?,NULL)", (compressed, counts))
    db.execute("INSERT INTO buffers VALUES (5,'body',?,?)", (meta['counts']['records'], ids))
    db.executemany('INSERT INTO pages VALUES (5,?,?)', enumerate(pages))
    db.executemany('INSERT INTO uses VALUES (?,5,?,?,?)',
                   ((values[23]-2**63, n, values[24] & 0x7ffff, values[27])
                    for n, values in enumerate(ROW.iter_unpack(raw))))
    db.execute("INSERT INTO inplace VALUES ('stock',?,2)", (MAX_ID-2**63,))
    db.commit()
    db.close()


class SectorNodeTests(unittest.TestCase):
    def test_node_ref_and_handle_mapping(self):
        meta = sector_header(sector(3))
        self.assertEqual(node_ref_hash(REF), str(REF_ID))
        self.assertEqual(meta['chunks'], [2, 1, 2])
        self.assertEqual(meta['types']['1'], 'worldEntityNode')
        self.assertEqual(meta['level'], 3)
        self.assertEqual(meta['buffer'], 0)
        self.assertEqual(meta['variants'], (0, 2))
        self.assertEqual(meta['nodeRefs'][str(REF_ID)][0][2], REF)

    def test_untrusted_lengths_and_slotted_bounds(self):
        with self.assertRaises(ValueError):
            sector_header(sector(2, variants=(0, 3)))
        with self.assertRaises(ValueError):
            sector_header(sector(2, version=67))
        for short in (0, 1, 4, 155, 160, len(sector(2))-7):
            with self.assertRaises(ValueError):
                sector_header(sector(2)[:short])
        for bad in (placement(0, slot=3), placement(0, padding=b'x'*11), placement(0)[:-1]):
            with self.assertRaises(ValueError):
                pack_nodes(bad, sector_header(sector(1, variants=(0,))))

    def test_paging_preserves_buffer_offsets_and_aliases(self):
        n = PAGE+3
        raw = b''.join(placement(i) for i in range(n))
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            write_index(home, raw, sector(n))
            self.assertIsNone(read_nodes(home, 'stock', 'wrong', 3, 4))
            self.assertIsNone(node_summary(home, 'stock', 'wrong'))
            self.assertEqual(node_summary(home, 'stock', 'pin')['records'], n)
            page = read_nodes(home, 'stock', 'pin', 3, 4, offset=PAGE-1, limit=3)
            self.assertEqual(page['total'], n)
            self.assertEqual(page['nextOffset'], PAGE+2)
            self.assertEqual(page['rows'][1]['offset'], 144*PAGE)
            self.assertEqual(page['rows'][1]['x'], PAGE+.25)
            self.assertTrue(page['rows'][1]['persistent'])
            filtered = read_nodes(home, 'stock', 'pin', 3, 4, chunk=2, limit=4)
            self.assertEqual([r['index'] for r in filtered['rows']], [0, 2, 3, 5])
            self.assertEqual(filtered['total'], sum(i%3 != 1 for i in range(n)))
            item = filtered['rows'][0]
            self.assertEqual((item['type'], item['chunk'], item['nodeIndex']), ('worldMeshNode', 2, 0))
            self.assertEqual(item['orientation'], [0,0,0,1])
            self.assertEqual(item['scale'], [1,2,3])
            self.assertEqual(item['preboostStreamingRefPoint'], [7,8,9])
            self.assertEqual(item['nodeRef'], REF)
            self.assertEqual(item['patchedNode'], str(MAX_ID-1))
            self.assertEqual(item['externalTarget'], 'depot:'+str(MAX_ID))
            self.assertEqual(item['streamingPriority'], 219)
            self.assertEqual(item['todvisMask'], 0x1234)
            self.assertIn('Quest', item['flagNames'])
            self.assertEqual(item['dataGroupName'], 'EP1')
            self.assertFalse(item['persistent'])
            self.assertEqual(read_nodes(home, 'stock', 'pin', 3, 4, chunk=0)['rows'], [])

    def test_ambiguous_node_ref_and_non_finite_values(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            header = sector(1, refs=(REF, '$/zone/building/door'), variants=(0,))
            write_index(home, placement(0, distance=float('inf')), header)
            page = read_nodes(home, 'stock', 'pin', 3, 4)
            row, = page['rows']
            self.assertIsNone(row['nodeRef'])
            self.assertEqual(row['nodeRefMatches'], 2)
            self.assertIsNone(row['streamingDistance'])
            self.assertEqual(row['nonFinite']['streamingDistance'], '+Infinity')
            json.dumps(page, allow_nan=False)

    def test_reverse_hash_field_identity(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp)
            write_index(home, b''.join(placement(n) for n in range(3)), sector(3))
            result = node_users(home, 'stock', 'pin', 'depot:'+str(MAX_ID), limit=1, offset=1)
            self.assertEqual((result['total'], result['nextOffset']), (3, 2))
            match, = result['matches']
            self.assertEqual((match['index'], match['chunk'], match['offset']), (1, 1, 144+104))
            page = read_nodes(home, 'stock', 'pin', match['sid'], match['ordinal'], offset=match['index'])
            self.assertEqual(page['rows'][0]['externalOffset'], match['offset'])
            self.assertEqual(page['rows'][0]['externalProviders'], 2)
            self.assertEqual(node_users(home, 'stock', 'stale', MAX_ID)['matches'], [])
            with self.assertRaises(ValueError):
                node_users(home, 'stock', 'pin', MAX_ID+1)
