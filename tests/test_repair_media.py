from collections import Counter
from io import BytesIO
from struct import pack
import unittest

from tools.repair_media import video, opus, bank


class TestMedia(unittest.TestCase):
    def setUp(self):
        self.rows=[]
        self.counts=Counter()

    def emit(self,*row):
        self.rows.append(row)

    def test_video_directory(self):
        raw=pack('<4s10I3I',b'BIKi',64,2,10,2,16,16,30,1,0,0,57,66,72)
        video(raw,72,self.counts,self.emit)
        self.assertEqual(self.rows,[('frame',56,10,0,1,44),('frame',66,6,1,0,48)])
        for other in (raw[:-4],raw[:-4]+pack('<I',70),raw[:12]+pack('<I',12)+raw[16:]):
            with self.assertRaises(ValueError):
                video(other,72,Counter(),self.emit)

    def test_opus_groups(self):
        raw=pack('<4s4I',b'SND ',0,0,1,7)+pack('<I',42)+bytes(16)+pack('<7I',78,0,10,3,42,87,0)
        self.assertEqual(opus(raw,self.counts,self.emit),({42},{78,10},{87}))
        self.assertEqual(self.counts['emptyGroups'],1)
        self.assertEqual(self.counts['zeroSlots'],1)
        with self.assertRaises(ValueError):
            opus(raw[:-1],Counter(),self.emit)

    def test_event_bounds_and_actions(self):
        events={}
        fields=[('h.objectCount',None,0,4,None,1),('h.body',None,4,14,None,None)]
        def parse(n):
            data=BytesIO(pack('<IBIIBI',1,4,9,17,n,18))
            bank(data,0,fields,self.counts,self.emit,Counter(),events,{},set(),set())
        parse(1)
        self.assertEqual(events,{17:[18]})
        with self.assertRaises(ValueError):
            parse(2)

