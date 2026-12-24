import json
import unittest

from tools.p4_loot import DB, REPORT, proposed, twid


class LootCandidates(unittest.TestCase):
    def test_numeric_identity_and_role(self):
        self.assertEqual(proposed(78200396864,'queryTDBID'),'Query.GrenadeQuery')
        self.assertIsNone(proposed(78200396864,'itemTDBID'))
        self.assertIsNone(proposed(78200396864,'queryTDBID',['Query.Grenadequery']))
        self.assertEqual(proposed(132528548742,'itemTDBID'),'Items.sq023_switchblade_folded')
        self.assertIsNone(proposed(81782510425,'itemTDBID'))


@unittest.skipUnless(DB.exists() and REPORT.exists(),'Local compiled evidence required')
class LootEvidence(unittest.TestCase):
    def test_no_spelling_promotes_absent_record(self):
        catalogs = json.loads(REPORT.read_text('utf8'))['catalogs']
        self.assertEqual(set(catalogs),{'stock25','stock251'})
        for report in catalogs.values():
            self.assertEqual(len(report['missing']),14)
            self.assertEqual(sum(len(row['locations']) for row in report['missing']),20)
            self.assertEqual(sum(len(row['locations']) for row in report['expansionOnly']),10)
            for row in report['missing']:
                if row['spelling']:
                    self.assertEqual(twid(row['spelling']),int(row['id']))
                for evidence in row['editions'].values():
                    self.assertIsNone(evidence['record'])
                    self.assertIsNone(evidence['queryAt'])
                    self.assertEqual(evidence['rawIdHits'],0)
                self.assertEqual(row['scriptIdHits'],0)

    def test_vehicle_slot_evidence(self):
        catalogs = json.loads(REPORT.read_text('utf8'))['catalogs']
        for report in catalogs.values():
            for key,n in [('base',12),('ep1',14)]:
                audit = report['editions'][key]['caliburn']
                self.assertEqual(len(audit['vehicles']),n)
                self.assertEqual(sum(not v['localHits'] for v in audit['slots']),7)
                self.assertEqual({v['physicalName'] for v in audit['slots'] if v['declaredUses']},
                                 {'VehiclePowerWeaponLeftA','VehiclePowerWeaponRightA'})
                for v in audit['slots']:
                    self.assertEqual(v['declaredUses'],n if v['localHits'] else 0)
                    self.assertEqual(v['param'],'renderPlane')
                for v in audit['vehicles']:
                    self.assertEqual(v['fields']['entityTemplatePath']['value'],audit['template'])
                    self.assertEqual(v['fields']['weapons']['value'],[w['id'] for w in audit['weapons']])
