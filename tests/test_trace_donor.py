import json
import unittest

from tools.trace_donor import REPORT,targets


@unittest.skipUnless(REPORT.is_file(),
                     'Requires planning/trace-donor.json')
class StockDonorEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc=json.loads(REPORT.read_bytes())
        cls.catalogs=cls.doc['catalogs']

    def test_every_target_is_consumed(self):
        keys={r['key']for r in targets()['absent']}
        for cat,d in self.catalogs.items():
            with self.subTest(cat=cat):
                self.assertEqual(keys,{r['key']for r in d['rows']})
                c=d['counts']
                self.assertEqual(c['compiledFields'],c['controllers']+c['dodgeDescriptors']+c['faceFields'])
                self.assertEqual(c['dependencyFields'],c['pairedDependencies'])
                self.assertEqual(c['compiledFields'],sum(sum(r['fields'].values())for r in d['rows']))
                self.assertEqual(c['controllers'],c['syncFields'])
                self.assertEqual(0,c['exactProviders'])
                self.assertEqual(c['worldFields'],sum('world' in x['host']for x in d['extraBindings']))

    def test_event_evidence_keeps_depot_ids_separate(self):
        for d in self.catalogs.values():
            missing=[r for r in d['rows']if r['path'].endswith('.effect')]
            self.assertEqual(9,len(missing))
            self.assertTrue(all(r['example']['ruid']==d['event']['ruid']for r in missing))
            self.assertEqual(d['profile']['uses'],sum(r['counts']['compiledFields']for r in missing))
            self.assertEqual(1,d['event']['matchingEvents'])
            self.assertNotIn(d['event']['key'],{r['key']for r in missing})
            self.assertTrue(all(i['providers']for i in d['event']['imports']))

    def test_rig_membership_and_variables(self):
        for d in self.catalogs.values():
            for spot in d['cover']['workspots']:
                self.assertEqual(11,len(spot['steps']))
                for group in spot['rigs']:
                    allNames={x[0]for s in group['slots'] for x in s['clips']}
                    plain={x[0]for s in group['slots']if not s['variables']for x in s['clips']}
                    self.assertEqual(group['matched'],len(allNames))
                    self.assertEqual(group['withoutListedVariables'],len(plain))
                    self.assertTrue(allNames<=d['cover']['names'].keys())

