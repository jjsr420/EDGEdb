import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from edgedb.sector_tails import LAYOUTS
from edgedb.traffic import enrich_traffic
from tools.traffic_analysis import DDL, lane_pair, pose_match


class TrafficTests(unittest.TestCase):
    def test_pose_order(self):
        self.assertEqual(LAYOUTS['workspotPose'][1],list('xyzw rijk'.replace(' ','')))
        pose=[5,9,2,0,1,0,0,0]
        self.assertTrue(pose_match(pose,[5,9,2],[0,0,0,1]))
        self.assertFalse(pose_match(pose,[5,9,2],[1,0,0,0]))
        self.assertFalse(pose_match(pose,[5,9,3],[0,0,0,1]))

    def test_pair_tolerance_and_direction(self):
        def item(d,flag):
            return dict(distance=d,lane=dict(byte48=flag,float53=100),vectors=[3,4,5],pose=[0]*8)
        self.assertTrue(lane_pair(item(43,0),item(57.0009,1))['complementAt1mm'])
        self.assertFalse(lane_pair(item(43,0),item(57.0011,1))['complementAt1mm'])
        with self.assertRaises(ValueError):
            lane_pair(item(43,0),item(57,0))

    def test_pinned_bidirectional_join(self):
        with TemporaryDirectory() as folder:
            home=Path(folder)
            (home/'structures').mkdir()
            db=sqlite3.connect(home/'structures'/'traffic.sqlite')
            try:
                db.executescript(DDL)
                db.execute('INSERT INTO catalog VALUES (?,?,?,?)',('stock','generation','snapshot','{}'))
                node='18446744073709551614'
                use=dict(globalNodeId=node,key='depot:11',sid=2,ordinal=5,chunk=7,distance=10,
                         parentFloat53=18,parentFlag=0)
                trace=dict(globalNodeId=node,persistent=[dict(index=9)],placements=[],
                           nodeRefs=[dict(nodeRef='example')])
                db.execute('INSERT INTO hits VALUES (?,?,?,?,?,?)',('stock',2,5,7,node,json.dumps(use)))
                db.execute('INSERT INTO traces VALUES (?,?,?)',('stock',node,json.dumps(trace)))
                db.commit()
            finally:
                db.close()
            rows=[dict(type='AITrafficWorkspotCompiled',chunk=7),
                  dict(role='workspotHandle',values=dict(targetChunk=7)),
                  dict(role='persistentSpot',values=dict(globalNodeId=node))]
            for snapshot,generation in (('snapshot','other'),('old','generation')):
                enrich_traffic(home,'stock',snapshot,generation,2,5,'tails',rows)
                self.assertTrue(all('traffic' not in r for r in rows))
            enrich_traffic(home,'stock','snapshot','generation',2,5,'tails',rows)
            self.assertTrue(all(r['traffic']['globalNodeId']==node for r in rows))
            self.assertEqual(rows[0]['traffic']['placements'],[])
            self.assertEqual(rows[1]['traffic']['distanceCandidate'],10)
            self.assertEqual(rows[2]['traffic']['compiledUses'][0]['chunk'],7)
