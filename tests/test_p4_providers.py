"""Physical scope, spelling quality and import pagination."""
import unittest

from edgedb.p4_providers import DB,search,inspect,physical
from tools.p4_providers import depot,stem_tokens,REPORT


class SpellingTests(unittest.TestCase):
    def test_typed_stems(self):
        self.assertIn('rey_06_hologram',stem_tokens('Character.sts_hey_rey_06_hologram.entityTemplatePath'))
        self.assertIn('chromanticore_vending_animated',stem_tokens('VendingAd.chromanticore_vending_e_animated.resource'))

    def test_limits(self):
        for limit in (0,201,True):
            with self.assertRaises(ValueError):
                search('stock251','base',limit=limit)


@unittest.skipUnless(DB.exists() and REPORT.exists(),'Local provider indexes required')
class StockProviders(unittest.TestCase):
    def test_all_new_candidates_match_and_remain_absent(self):
        for cat in ('stock25','stock251'):
            for ed,total,n in [('base',160,10),('ep1',175,12)]:
                rows=search(cat,ed,limit=200)['rows']
                self.assertEqual(len(rows),total)
                new=[r for r in rows if r['state']=='new candidate']
                self.assertEqual(len(new),n)
                for r in new:
                    self.assertEqual(depot(r['name']),r['key'])
                    self.assertEqual(inspect(cat,ed,r['key'])['providers'],[])

    def test_independent_phone_correspondence(self):
        r=inspect('stock251','ep1','5823571450585029912')
        self.assertEqual(r['dictionary'],[r['asset']['name']])
        peer=r['alternatives'][0]
        self.assertNotEqual(peer['key'],r['asset']['key'])
        self.assertEqual(peer['comparison'],dict(fields=15,changed=['entityTemplatePath','friendlyName']))
        self.assertTrue(any(t['from']=='Props.holofixer_handle'for t in peer['links']))
        with self.assertRaises(ValueError):
            inspect('stock251','base',r['asset']['key'])

    def test_local_scope_is_per_physical_file(self):
        r=physical('stock251','421203924168632886')
        self.assertEqual((len(r['localObjects']),r['total']),(9,13))
        self.assertEqual(sum(bool(t['localLinks'])for t in r['rows']),9)
        p=physical('stock251',r['key'],limit=3,offset=3)
        self.assertEqual(p['rows'],r['rows'][3:6])
        self.assertFalse(r['providers'])

    def test_independent_particle(self):
        r=physical('stock251','13950490190573542999')
        self.assertFalse(r['providers'])
        self.assertEqual((r['control']['matchingObjects'],r['control']['matchingFields']),(14,89))
        self.assertEqual(r['control']['key'],'depot:4067196940203028425')
        self.assertNotEqual(r['control']['key'],r['key'])

    def test_material_comparison(self):
        r=physical('stock251','11750675309532538483')
        witness,=r['parameters']['matches']
        self.assertEqual((len(witness['names']),len(witness['bindings'])),(31,5))
        self.assertTrue(witness['name'].endswith('device_diode.mt'))

