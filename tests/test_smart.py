import struct
import unittest
from hashlib import sha256

from edgedb.smart import Cursor,animation,payload,decode,ROOT_TYPE,ANIMATION,pack,unpack
from edgedb.world import point_rows,prop_entry
from edgedb.names import depot_id
from collections import Counter


class SmartRecordTests(unittest.TestCase):
    def test_exact_payload_and_optional_words(self):
        prefix=b'\xff'*4+b'\x07\x02'+struct.pack('<2HB',1,65535,5)
        block=prefix+struct.pack('<Qfff',2**64-1,0,-35,90)
        values=payload(block,[0]*4+[0,len(block)])
        self.assertEqual(values[:4],(7,b'\x01\x00\xff\xff',6,5))
        self.assertEqual(values[4]['pathHash'],str(2**64-1))
        self.assertEqual(values[4]['values'],(0,-35,90))
        self.assertIsNone(payload(prefix,[0]*4+[0,len(prefix)])[4])
        for bad in (b'\0'+prefix[1:],block[:-1],block+b'\0'):
            with self.assertRaises(ValueError):
                payload(bad,[0]*4+[0,len(bad)])

    def test_lengths_and_missing_bytes(self):
        raw=b'\x46\x06'+bytes(390)
        self.assertEqual(Cursor(raw,0,len(raw)).count(),390)
        for raw in (b'\x40',b'\x81\x00',b'\x02\x00',b'\x40'+b'\xff'*5):
            with self.assertRaises(ValueError):
                Cursor(raw,0,len(raw)).count()

    def test_verified_spelling_and_mismatch(self):
        path=b'base\\test.anims'
        h=int(depot_id(path.decode()))
        data=bytearray(128)+b'\xff'*4+b'\x00\x00\x01'+struct.pack('<Q',h)+bytes([128+len(path)])+path
        clip,rig,names=animation(data,1,[0]*4+[128,len(data)-128],Counter(),[])
        self.assertEqual(clip+rig,[])
        self.assertEqual(names[0]['target'],'depot:'+str(h))
        data[-1]^=1
        with self.assertRaises(ValueError):
            animation(data,1,[0]*4+[128,len(data)-128],Counter(),[])

    def test_empty_database_and_omitted_arrays(self):
        data=bytes(128)+b'\xff'*4+bytes(3)
        class Blank:
            objects=[[ROOT_TYPE,0,0,0,0,0,0],
                     [ANIMATION,0,0,0,128,7,7,0,0,0,0,sha256(data[128:]).hexdigest()]]
            handles=[(1,0,'animationDatabase',1)]
        stats,refs,details=decode(Blank(),data)
        self.assertEqual((stats['records'],stats['decodedBytes'],refs),(0,7,[]))
        with self.assertRaises(ValueError):
            decode(Blank(),data[:-1]+b'\x01')
        self.assertEqual(unpack(pack(details))['smart'],[])

    def test_point_join_pagination_and_offsets(self):
        data=dict(smart=[dict(index=i,chunk=i+7,pointCount=31,pointStart=i*31,pattern=0,sequenceId=2,
                              sequenceLengthMatches=True,propertyOffset=200*i) for i in range(2)],
                  patterns=[[1]*31],properties={'1':dict(sourceAnimset='99',animationName='walk')},
                  positions={'3':dict(id=3)},sequences={'2':dict(sequence=[3]*31,sequenceOffset=100)},
                  owners=dict(propertyDictionary=10,transformDictionary=11,transformSequenceDictionary=12))
        total,rows=point_rows(data,None,0)
        self.assertEqual((total,len(rows)),(62,40))
        self.assertEqual((rows[31]['offset'],rows[31]['transformOffset'],rows[31]['index']),(200,100,31))
        self.assertEqual(rows[31]['target'],'depot:99')
        total,rows=point_rows(data,8,2)
        self.assertEqual((total,rows[0]['index'],rows[0]['offset']),(31,33,204))
        data['smart'][1]['sequenceLengthMatches']=False
        self.assertNotIn('transform',point_rows(data,8,0)[1][0])

    def test_named_property_type_survives(self):
        val=prop_entry('2',dict(type='Entry',sourceAnimset='192'),0,4)
        self.assertEqual((val['pointType'],val['target'],val['chunk']),('Entry','depot:192',4))
