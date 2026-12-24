"""Small portable fixtures for the compiled scalar, named look and local material paths."""
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from edgedb.impact import mask_state,impact
from edgedb.names import depot_id
from edgedb.packages import read_package
from tools.impact_components import scalars
from tools.impact_materials import local
from tools.impact_join import classify_bones,named
from tests.test_packages import fixture


def material():
    strings=bytearray()
    names=bytearray()
    for s in ('','CMaterialInstance','baseMaterial','rRef:IMaterial','Albedo','rRef:ITexture'):
        names.extend(struct.pack('<II',len(strings),0))
        strings.extend(s.encode()+b'\0')
    refs=bytearray()
    for s in ('base\\test.mi','base\\test.xbm'):
        refs.extend(struct.pack('<IHH',len(strings),0,0))
        strings.extend(s.encode()+b'\0')
    body=b'\0'+struct.pack('<HHIHHI',2,3,6,1,0,1)+struct.pack('<IHHH',10,4,5,2)
    at=160+len(strings)+len(names)+len(refs)+24
    data=bytearray(160)
    struct.pack_into('<4sI',data,0,b'CR2W',195)
    struct.pack_into('<II',data,24,at+len(body),at+len(body))
    for i,pos,count in [(0,160,len(strings)),(1,160+len(strings),6),(2,at-40,2),(4,at-24,1)]:
        struct.pack_into('<II',data,40+12*i,pos,count)
    return bytes(data+strings+names+refs+struct.pack('<HHIIIII',1,0,0,len(body),at,0,0)+body)


class ImpactTests(unittest.TestCase):
    def test_nested_material(self):
        data=material()
        uses,keys=local(data)
        self.assertEqual([r[0] for r in uses],['baseMaterial','values[0].Albedo'])
        self.assertEqual(uses[1][1],'depot:'+depot_id('base\\test.xbm'))
        self.assertEqual(keys,[('Albedo',len(data)-2)])
        with self.assertRaises(ValueError):
            local(data[:-2]+b'\x03\x00')
        with self.assertRaises(ValueError):
            local(data[:-1])

    def test_scalars_recover_name_and_uint64(self):
        data=fixture()
        row=read_package(data,'appearanceAppearanceDefinition')['descriptors']
        _,_,_,at,_=row[0]
        values=list(scalars(data,[[0,'meshAppearance','CName',at,2],[0,'chunkMask','Uint64',at+2,8]]))
        self.assertEqual(values,[(0,'meshAppearance','same',at),(0,'chunkMask',str(2**64-1),at+2)])
        with self.assertRaises(ValueError):
            list(scalars(data,[[0,'meshAppearance','CName',at+2,2]]))

    def test_no_default_selection(self):
        self.assertEqual(named(1,1,'blue'),'exact')
        self.assertEqual(named(1,2,'blue'),'multiple providers')
        self.assertEqual(named(0,1,''),'omitted')
        self.assertEqual(named(0,0,'red'),'no provider')
        self.assertEqual(named(2,1,'red'),'duplicate')

    def test_mask(self):
        self.assertEqual(mask_state(None,0),'unknown')
        self.assertEqual(mask_state('0',0),'clear')
        self.assertEqual(mask_state(str(1<<63),63),'set')
        self.assertEqual(mask_state(str(1<<63),64),'unknown')
        self.assertEqual(mask_state(str(1<<63),-1),'unknown')

    def test_bone_compatibility_is_name_only(self):
        self.assertEqual(classify_bones(['head','jaw'],['head','jaw','ear']),('subset',0,[]))
        self.assertEqual(classify_bones(['head','jaw'],['head']),('missing names',1,['jaw']))
        self.assertEqual(classify_bones([],['head'])[0],'no mesh bones')

    def test_reject_partial_provider_and_bad_parameters(self):
        class Catalog:
            info={'id':'stock251','snapshot':'test'}
        with TemporaryDirectory() as tmp:
            for args in ({'sid':1},{'offset':-1},{'group':'unsupported'},{'name':'x'*257}):
                with self.assertRaisesRegex(ValueError,'Invalid view'):
                    impact(Catalog(),Path(tmp),'1',**args)
            with self.assertRaisesRegex(ValueError,'Build the stock'):
                impact(Catalog(),Path(tmp),'1')
