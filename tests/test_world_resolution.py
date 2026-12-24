import json
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

from tools.resolve_world import depot, kit_paths, score_animation_sets, spellings, summary


class WorldResolutionTests(unittest.TestCase):
    def test_variant_path_is_a_candidate_only(self):
        path=r'test\level_design\ld_kit\meshes\floor\ld_kit_floor_1x1m_a.mesh'
        self.assertIn(path,set(kit_paths()))
        self.assertEqual(depot(path),'depot:7241781863071995219')
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript('CREATE TABLE edges(src,sid,ordinal,pos,guard,dst,label); CREATE INDEX by_target ON edges(dst);')
            self.assertEqual(spellings(db,depot(path)),[])
            db.execute('INSERT INTO edges VALUES (?,?,?,?,?,?,?)',
                       ('depot:1', 4, 72, 1, json.dumps([path]), depot(path),'h'))
            self.assertEqual(spellings(db,depot(path))[0]['slot'],1)
            db.execute("UPDATE edges SET dst='depot:0'")
            with self.assertRaises(ValueError):
                spellings(db,'depot:0')

    def test_only_owned_animation_hits(self):
        with closing(sqlite3.connect(':memory:')) as db, patch('tools.resolve_world.Objects') as objects:
            db.executescript("CREATE TABLE records(sha,root,shard,meta); INSERT INTO records VALUES ('id','animAnimSet',1,2);")
            obj=objects.return_value
            obj.objects=[['animAnimSet',None],['animAnimSetEntry',None],
                         ['animAnimation','walk_down_startup'],['animAnimation','walk_down_recover']]
            obj.handles=[(1,0,'animations[0]',17),(2,1,'animation',35),(3,0,'unrelated',37)]
            clips=score_animation_sets(None,db)['id']
            self.assertEqual([(x['name'],x['entryOffset']) for x in clips],[('walk_down_startup',17)])

    def test_counts_distinguish_records_and_ids(self):
        totals=summary([dict(status='unknown',uses=7),dict(status='import',uses=12),dict(status='unknown',uses=3)])
        self.assertEqual((totals['ids'], totals['uses']), (3,22))
        self.assertEqual(totals['usesByStatus'],{'unknown':10,'import':12})
