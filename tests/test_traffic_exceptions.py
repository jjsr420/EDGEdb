import struct
import unittest

from tools.traffic_geometry import polygons,profiles
from tools.traffic_exceptions import explain,interp,nearest


class TestRoads(unittest.TestCase):
    def test_lane_direction_and_clamping(self):
        lane=dict(line=[[0,0,0],[3,4,0],[3,4,2]],accum=[5,7])
        self.assertEqual(interp(lane,2.5),[1.5,2,0])
        self.assertEqual(interp(lane,6),[3,4,1])
        self.assertEqual(interp(lane,9),[3,4,2])
        self.assertEqual(nearest([3,6,1],lane['line']),[3,4,1])

    def test_explanation(self):
        lane=dict(line=[[0,0,0],[10,0,0]],length=10)
        reverse=dict(lane,line=lane['line'][::-1])
        for delta,gap,kind in ((0,0,'within'),(1,0,'length'),(0,.03,'anchor'),(1,.03,'both')):
            f=dict(distance=1,parentFloat53=10+delta,vectors=[1,0,0])
            r=dict(distance=9-gap,vectors=[1+gap,0,0])
            self.assertEqual(explain(f,r,lane,reverse)['category'],kind)
        with self.assertRaises(ValueError):
            explain(f,r,lane,lane)
        with self.assertRaises(ValueError):
            explain(f,dict(r,distance=8),lane,reverse)

    def test_polygon_record(self):
        b=struct.pack('<IHB3fB2f',1,0,1,1,2,3,1,4,5)
        def decode(payload):
            return dict(polygons(payload,(0,0,0,0,0,len(payload),len(payload))))
        self.assertEqual(decode(b)[0]['line'],[(1,2,3)])
        for bad in (b[:-1],b+b'\0',b[:6]+b'\x80'+b[7:],b[:4]+b'\x01'+b[5:]):
            with self.assertRaises(ValueError):
                decode(bad)

    def test_profile_count(self):
        class Mock:
            def fields(self,chunk):
                return [('data.lanes','array',0,0,'array',1,0)]
        with self.assertRaises(ValueError):
            profiles(Mock(),b'')
