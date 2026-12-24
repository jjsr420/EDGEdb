"""Structural extension bounds and stock replay."""
import struct
import unittest

from edgedb.repair_structures import inspect,search,DB
from tools.repair_structures import Read,parse,KONPEKI


def decode(blob,kind,root='',names=(),buffers=0):
    return list(parse(Read(blob,100),kind,root,names,buffers=buffers))


class RecoveredLayouts(unittest.TestCase):
    def test_locale_both_lengths(self):
        for encoded in (b'\x82hi',b'\x02h\0i\0'):
            self.assertEqual(decode(struct.pack('<Q',2**64-1)+encoded,'LocalizationString'),
                             [dict(unk1=str(2**64-1),value='hi')])

    def test_exact_consumption(self):
        blob=struct.pack('<IffBB',1,0.5,3.75,1,0)
        self.assertEqual(decode(blob,'curveData:Float')[0]['keys'],[(0.5,3.75)])
        for broken in (blob[:-1],blob+b'suffix'):
            with self.assertRaises((ValueError,struct.error)):
                decode(broken,'curveData:Float')

    def test_channel_table_requires_partition(self):
        good=struct.pack('<IBBIiIIIff',1,1,0,4,20,1,12,16,0.25,1.0)
        self.assertEqual(decode(good,'multiChannelCurve:Float')[0]['first'],(0.25,))
        with self.assertRaises(ValueError):
            decode(good[:22]+struct.pack('<I',12)+good[26:],'multiChannelCurve:Float')

    def test_loot_ordinal_and_full_id(self):
        data=struct.pack('<BQBQQ',1,2**64-2,1,555,675)
        value,=decode(data,'$tail','gameLootResourceData')
        self.assertEqual(value['at'],109)
        self.assertEqual(value['nodeRefHash'],str(2**64-2))
        self.assertEqual(value['tweakDBIDs'],['555','675'])

    def test_physics_shape(self):
        data=struct.pack('<IBHHIBH',1,0,1,2,5,3,0)
        r,=decode(data,'array:physicsGeometryKey',names=['','pe','Uint8'])
        self.assertEqual(r,dict(index=0,at=104,fields={'pe':113},pe=3))
        with self.assertRaises(ValueError):
            decode(data,'array:physicsGeometryKey',names=['','pe','Float'])

    def test_decoration_empty_buffer(self):
        r,=decode(struct.pack('<iI',0,0x80000000),'$tail','CPhysicsDecorationResource')
        self.assertIsNone(r['buffer'])
        with self.assertRaises(ValueError):
            decode(struct.pack('<iI',0,0x80000002),'$tail','CPhysicsDecorationResource',buffers=1)


@unittest.skipUnless(DB.exists(),'Requires isolated structural index')
class StructureReplay(unittest.TestCase):
    def test_konpeki(self):
        for cat in ('stock25','stock251'):
            owner=inspect(cat,KONPEKI)['stats']
            self.assertEqual(owner['fieldSlots'],list(range(7)))
            self.assertEqual((owner['slot'],owner['chunk'],owner['renderBlob']),(7,1,2))
            self.assertFalse(owner['fieldConsumer'])

    def test_pages(self):
        row=search('stock251','gameLootResource')['rows'][0]
        page=inspect('stock251',row['key'],row['sid'],row['ordinal'],254,6)
        self.assertEqual([r['value']['index']for r in page['rows']],list(range(254,260)))
        with self.assertRaises(ValueError):
            inspect('stock251',row['key'])

