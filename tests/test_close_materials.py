import json
import unittest
from tools.close_materials import REPORT,proof,normalize,fingerprint


class SyntheticObjects:
    def __init__(self,handle,index):
        self.objects=[['instance',0,0,0,0],['texture'],['texture']]
        self.handle=handle
        self.index=index

    def fields(self,k):
        if k==0:
            return [('input','rRef:ITexture',4,2,'import',None,self.index),
                    ('blob','handle:type',8,4,'handle',None,self.handle)]
        return [('pixels','Buffer',40,2,'buffer',None,0),('bias','Float',0,4,'scalar','0',0)]


class MaterialBranches(unittest.TestCase):
    def test_normalization_is_scoped_to_imports(self):
        key=normalize('local base\\texture.xbm')
        self.assertEqual(normalize(key),key)
        def make(handle,index,payload='a',data=b'\0'*4,ref=key):
            d=SyntheticObjects(handle,index)
            return proof(d,0,{index:ref},{},lambda i:dict(sha=payload,size=42),data)['sha']
        self.assertEqual(make(1,1),make(2,8))
        self.assertNotEqual(make(1,1),make(2,8,payload='b'))
        self.assertNotEqual(make(1,1),make(2,8,data=b'\1\0\0\0'))
        self.assertNotEqual(make(1,1),make(2,8,ref='depot:5'))

    def test_child_comparison_requires_complete_external_inputs(self):
        one=dict(name='A',target='depot:3',embedded=None)
        two=dict(name='B',target='depot:4',embedded=None)
        self.assertIsNone(fingerprint([],0))
        self.assertIsNone(fingerprint([one],2))
        self.assertIsNone(fingerprint([dict(one,embedded=3)],1))
        self.assertNotEqual(fingerprint([one,two],2),fingerprint([two,one],2))

    @unittest.skipUnless(REPORT.exists(),'Requires stock evidence')
    def test_stock_partition(self):
        for item in json.loads(REPORT.read_bytes())['catalogs'].values():
            n=item['counts']
            self.assertEqual(n['missingUses'],sum(n[k] for k in ('emptyChild','otherParameters','referencesOnly')))
            self.assertEqual(n['comparedFields'],sum(n[k] for k in ('equalFields','differentFields','missingFields')))
            self.assertEqual(n['sameInputs'],sum(r['sameInputs'] for r in item['comparisons']))
            for row in item['comparisons']:
                complete=all(field['comparison']=='equal' for field in row['fields'])
                self.assertEqual(row['sameInputs'],complete)
                if not complete:
                    self.assertFalse(row['uses'])
                    self.assertTrue(any(not c['evidence'] for f in row['fields'] for c in f['candidates']))
