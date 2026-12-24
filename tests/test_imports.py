"""Portable end-to-end coverage of physical rows, empty RDAR spans and header imports."""
import struct
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from edgedb.names import decode_kark, depot_id
from edgedb.query import Reader
from edgedb.storage import current
from edgedb.stock import scan
from tests.test_headers import make_header


def wrap(block):
    index = 40+len(block)
    row = struct.pack('<QQIIIII20s', 56, 0, 0, 0, 1, 0, 0, bytes(20))
    seg = struct.pack('<QII',40,len(block),len(block))
    tables = struct.pack('<IIQIII',8,len(row)+len(seg)+20,0,1,1,0) + row + seg
    return struct.pack('<4sIQIQIQ',b'RDAR',12,index,len(tables),0,0,index+len(tables)) + block + tables


@patch('edgedb.stock.check_space')
class IntegratedImports(unittest.TestCase):
    def setUp(self):
        from tests.game_fixture import use_fixture
        use_fixture(self)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.home = self.root/'local'
        self.file = self.root/'archive/pc/content/portable.archive'
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(wrap(make_header()))

    def test_enrichment_is_explicit_and_pinned(self, _):
        scan(self.home,'test',self.root)
        with Reader(current(self.home,'test')) as before:
            self.assertIn('inconclusive',before.inspect('56')['coverage'])
            info = scan(self.home,'test',self.root,headers=['56'])
            self.assertEqual((info['rdarEdges'],info['imports'],info['missingImports']),(0,3,2))
            self.assertNotEqual(before.info['snapshot'],info['snapshot'])
            self.assertEqual(before.inspect('56')['uses'],[])
            with Reader(current(self.home,'test')) as r:
                response = r.inspect('56')
                self.assertEqual(response['header']['embedded'],1)
                first, embedded, last = response['uses']
                self.assertEqual(first['target'],'depot:'+depot_id(r'base\shared.mesh'))
                self.assertEqual(embedded['relation'],'embeds')
                self.assertEqual(embedded['import']['flags'],4)
                self.assertEqual(r.inspect(embedded['target'])['resolution'],'embedded')
                self.assertEqual(r.inspect(first['target'])['resolution'],'absent-in-scope')
                self.assertEqual(r.inspect(first['target'])['usedBy'],[first])
                self.assertEqual(last['evidence'],'CR2W header')
                self.assertEqual(last['condition'],'unknown')
                self.assertEqual(len(r.search('3D models')['matches']),3)
                self.assertEqual(r.inspect(first['target'])['reading']['kind'],'3D model')
                self.assertIn('no file',r.inspect(first['target'])['reading']['summary'])

    def test_rejected_header_keeps_previous_catalog(self, _):
        scan(self.home,'test',self.root)
        previous = current(self.home,'test')
        self.file.write_bytes(wrap(b'bad data'))
        for selected in [['56'],['54'],list(map(str,range(33)))]:
            with self.assertRaises(ValueError):
                scan(self.home,'test',self.root,headers=selected)
            self.assertEqual(current(self.home,'test'),previous)

    def test_no_decoder_called_for_malformed_envelope(self, _):
        for raw in (b'', b'KARK' + bytes(12), b'KARK' + struct.pack('<I',5000) + b'x'):
            with self.assertRaises(ValueError):
                decode_kark(raw,256)
