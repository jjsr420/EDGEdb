import json
import unittest

from edgedb.names import depot_id
from tools.close_world import REPORT, match, prefab_tokens


class WorldChecks(unittest.TestCase):
    def test_repeated_instance_serials(self):
        self.assertEqual(prefab_tokens('$/x/truck_a_01_002_prefabKVLVIFA/tent_c_01_001_prefabAX6WFFQ'),
                         ['truck_a_01','tent_c_01'])
        self.assertEqual(prefab_tokens('#truck/tent_01'),[])

    def test_complete_path_required(self):
        stem=r'base\prefabs\example'
        key='depot:'+depot_id(stem+'.prefab')
        self.assertEqual(match({r'ep1\prefabs'},{'example'},'prefab',{key}),{})
        self.assertEqual(match({r'base\prefabs'},{'example'},'prefab',{key}),{key:stem+'.prefab'})

    @unittest.skipUnless(REPORT.exists(),'Install the offline world report first')
    def test_both_catalogs(self):
        rows=json.loads(REPORT.read_text('utf8'))['catalogs']
        self.assertEqual(set(rows),{'stock25','stock251'})
        for cat in rows.values():
            c=cat['counts']
            self.assertEqual(len(cat['placements']),1039)
            self.assertEqual(c['typedPrefabMatches']+c['compiledOnlyMatches']+c['stillUnspelled'],1026)
            self.assertEqual(c['withProxy'],c['uniqueProxyMesh'])
            self.assertEqual(c['withProxy'],c['sameArchiveProxy'])
            self.assertEqual(c['proxyNodesWithMesh'],c['proxyNodeCopies'])
            self.assertEqual(len(cat['conflicts']),12)
            for row in cat['placements']:
                if row['path']:
                    self.assertEqual(row['key'],'depot:'+depot_id(row['path']))
            for row in cat['drone']['compiled']:
                self.assertTrue(row['navigation'])
                self.assertEqual(len(row['observed']),3)

