"""Pin the live-route study of script-referenced loose TweakDB flats."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'planning' / 'p4-flat-live.json'


@unittest.skipUnless(REPORT.is_file(), 'Requires planning/p4-flat-live.json')
class PublishedLiveStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads(REPORT.read_bytes())
        cls.m = cls.d['catalogs']['stock251']

    def test_identity(self):
        self.assertEqual(self.d['version'], 'p4-flat-live-1')
        self.assertEqual(len(self.d['generation']), 64)
        self.assertEqual(self.d['candidateStates'], {'no record': 304, 'record prefix': 89})

    def test_population(self):
        self.assertEqual(self.m['literalRows'], 466)
        self.assertEqual(self.m['distinctKeys'], 393)
        self.assertEqual(self.m['occurrences'], {'getter': 444, 'compare': 2, 'nosite': 20})
        self.assertEqual(self.m['getterCoveredKeys'], 383)
        self.assertEqual(self.m['keysWithoutGetter'], 10)

    def test_getter_names(self):
        names = self.m['getterNames']
        self.assertEqual(names['GetFloat'], 333)
        self.assertEqual(names['GetInt'], 27)
        self.assertEqual(names['GetBool'], 24)
        self.assertEqual(names['GetCName'], 18)
        self.assertEqual(names['GetForeignKey'], 5)
        self.assertEqual(names['GetForeignKeyArray'], 7)
        self.assertEqual(sum(names.values()), 444)

    def test_type_agreement(self):
        self.assertEqual(self.m['typeAgreement'], {'agree': 439, 'mismatch': 5})
        for m in self.m['mismatches']:
            self.assertEqual(m['name'], 'NewPerks.Intelligence_Left_Milestone_2.preventInQueueAgain')
            self.assertEqual(m['getter'], 'GetForeignKey')
            self.assertEqual(m['poolType'], 'array:CName')

    def test_enclosing_classes(self):
        self.assertEqual(self.m['distinctClasses'], 215)
        top = [c['symbol'] for c in self.m['topClasses'][:3]]
        self.assertEqual(top, ['RPGManager.GetCyberwareUpgradeCost;Item_Record',
                               'WeaponPositionComponent.UpdateWeaponPositionDataFromTweakDB;',
                               'BreachFinderComponent.Init;GameObject'])

    def test_residual_no_site(self):
        names = {r['name'] for r in self.m['residual']}
        self.assertEqual(len(names), 10)
        self.assertTrue(all(n.startswith(('Constants.CraftingSystem.', 'IdleActions.MoveOnSplineWithCompanionParams.'))
                            for n in names))

    def test_builds_agree(self):
        a, b = self.d['catalogs']['stock25'], self.d['catalogs']['stock251']
        for key in ('literalRows', 'distinctKeys', 'occurrences', 'getterCoveredKeys',
                    'typeAgreement', 'distinctClasses'):
            self.assertEqual(a[key], b[key], key)


if __name__ == '__main__':
    unittest.main()
