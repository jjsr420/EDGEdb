import json
import sqlite3
import unittest
from io import BytesIO
from struct import pack
from zipfile import ZipFile

from tools.source_gog import MAIN,REPORT,compare,database_payload,public_builds,product_manifest


class GogEvidence(unittest.TestCase):
    def test_header_only_hashdb(self):
        def read(body):
            data=BytesIO()
            with ZipFile(data,'w') as z:z.writestr('probe.hashdb',body)
            return database_payload(data.getvalue(),'probe.hashdb')
        self.assertEqual(read(pack('<III',12,1,0))['fileChecksums'],0)
        with self.assertRaises(ValueError):read(pack('<III',12,1,1))
        with self.assertRaises(ValueError):read(pack('<III',12,1,0)+b'new evidence')

    def test_filename_mismatch_and_case(self):
        inv=[{'path':'archive/pc/content/a.archive'},{'path':'r6/cache/tweakdb.bin'}]
        differences=compare(inv,{'archive/pc/content/A.archive'},{inv[0]['path']},set())
        self.assertEqual(differences['missingFiles'],[inv[0]['path']])
        self.assertEqual(differences['extraFiles'],['archive/pc/content/A.archive'])
        self.assertEqual(differences['missingSources'],[])
        self.assertEqual(differences['missingCache'],[inv[1]['path']])

    def test_public_projection_and_conflicting_products(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript('CREATE TABLE Builds(productId INTEGER,manifest TEXT); CREATE TABLE Manifests(productId INTEGER,hash TEXT,manifest TEXT);')
        root='a'*32
        item=dict(build_id='12345',product_id=MAIN,version_name='2.51',generation=2,date_published='2000-01-01T10:00:00+0000',
                  public=True,os='windows',urls=[dict(url='https://invalid.example/'+root,parameters='omitted')])
        db.execute('INSERT INTO Builds VALUES (?,?)',(int(MAIN),json.dumps(dict(items=[item,dict(item,public=False,build_id='45678')]))))
        descriptor=dict(productId=MAIN,manifest='b'*32,compressedSize=99,size=123,languages=['en-US'])
        product=dict(baseProductId=MAIN,buildId='12345',platform='windows',version=2,depots=[descriptor],
                     offlineDepot=dict(manifest='c'*32,size=42),other='omitted')
        db.execute('INSERT INTO Manifests VALUES (?,?,?)',(int(MAIN),root,json.dumps(product)))
        builds=public_builds(db)
        self.assertEqual(list(builds),['12345'])
        result=product_manifest(db,builds)
        self.assertEqual(result['englishOrShared'][0]['manifestId'],'b'*32)
        self.assertNotIn('omitted',json.dumps([builds,result]))
        self.assertNotIn('https://',json.dumps([builds,result]))
        db.execute('UPDATE Manifests SET hash=?',('d'*32,))
        with self.assertRaises(ValueError):product_manifest(db,builds)

    @unittest.skipUnless(REPORT.exists(),'Requires saved GOG metadata')
    def test_saved_inventory(self):
        data=json.loads(REPORT.read_bytes())
        for key,entry in data['catalogs'].items():
            self.assertEqual(entry['counts']['matched'],57)
            self.assertEqual(entry['counts']['cacheMatched'],3)
            self.assertEqual(entry['counts']['fileChecksums'],0)
            self.assertEqual({v['buildId'] for v in entry['products']},{entry['buildId']})
            self.assertEqual(entry['versionName'],'2.5_RedModFix' if key=='stock25' else '2.51')
            self.assertEqual(sum(map(len,entry['differences'].values())),0)
