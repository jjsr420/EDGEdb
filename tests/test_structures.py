import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zlib

from edgedb.service import dispatch
from edgedb.structures import Objects, exact, frame, publication, structure, variant, _field


class StructuralReadTest(unittest.TestCase):
    def test_no_first_variant_fallback(self):
        rows = [dict(name='Bob',chunk=1),dict(name='Ana',chunk=2),dict(name='Bob',chunk=3)]
        self.assertEqual(exact(rows,'Bob')['status'],'ambiguous')
        self.assertEqual(exact(rows,'bob')['status'],'missing')
        self.assertEqual(exact(rows,'Ana')['matches'][0]['chunk'],2)
        self.assertEqual(exact([dict(name=None)],None)['status'],'missing')

    @patch('edgedb.structures.structure')
    def test_choice_follows_internal_name(self,read):
        read.side_effect=[
            dict(catalog='test',snapshot='a',key='entity',available=True,selected=dict(root='entEntityTemplate'),
                 variants=[dict(name='first',target='resource',value='second')]),
            dict(key='resource',available=True,selected=dict(root='appearanceAppearanceResource'),
                 variants=[dict(name='other',chunk=14),dict(name='second',chunk=23)])]
        result=variant(None,None,'entity','first')
        self.assertEqual((result['status'],result['chunk']),('exact',23))

    def test_split_pages_and_byte_jumps(self):
        data=Objects.__new__(Objects)
        data.objects=[[None]*17]
        data.objects[0][7]=4011
        data.objects[0][16]=[[0,100,0,1],[4000,4100,10,1]]
        fields=[['field','Uint8',100+i] for i in range(4011)]
        data.page=lambda pos,n: fields[:4000] if pos==0 else fields[4000:]
        self.assertEqual(data.field_page(0,3999,None),(fields[3999:],3999,None))
        self.assertEqual(data.field_page(0,0,4108),(fields[4000:],4000,None))
        self.assertEqual(data.field_page(0,0,4099),(fields[3920:4000],3920,4000))
        with self.assertRaises(ValueError):
            data.field_page(0,4011,None)

    def test_closed_on_truncated_or_extra_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'test'
            payload=zlib.compress(b'[[1]]')
            path.write_bytes(payload+b'x')
            self.assertEqual(frame(path,0,len(payload)),[[1]])
            for n in [len(payload)-1,len(payload)+1,0]:
                with self.assertRaises(ValueError):
                    frame(path,0,n)

    def test_other_snapshot_cannot_be_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            root=home/'structures'
            root.mkdir()
            (root/'current.json').write_text(json.dumps(dict(schema=2,generation='0'*64,
                catalogs={'stock':dict(snapshot='another')})))
            self.assertEqual(publication(home,'stock','old'),(None,{}))

    def test_import_identity_and_zero_index(self):
        row=['test','raRef:CMesh',42,2,'import','0',0]
        with self.assertRaises(ValueError):
            _field(None,row,{})
        class Stub:
            def name(self,key):
                return 'test.mesh'
        out=_field(Stub(),row,{0:dict(target='depot:10',importIndex=0)})
        self.assertEqual((out['offset'],out['targetName'],out['importIndex']),(42,'test.mesh',0))

    def test_bad_positions_and_parameter_names(self):
        class Stub:
            info=dict(id='x',snapshot='0')
        for kwargs in (dict(ordinal=1),dict(sid=1),dict(offset=-1),dict(chunk=2**45)):
            with self.assertRaises(ValueError):
                structure(Stub(),Path('.'),'10',**kwargs)
        with self.assertRaises(ValueError):
            dispatch({'test':None},'structure',dict(catalog='test',key='10',unexpected='true'))
