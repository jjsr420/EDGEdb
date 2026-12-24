"""Contract and stock controls for resource alternatives."""
import json
import sqlite3
import unittest
from unittest.mock import patch

from edgedb.p4_fallbacks import DB, search, inspect, phase3
from tools.p4_fallbacks import DDL, REPORT
from tools.p4_pilot import COVER


class FallbackReaderTests(unittest.TestCase):
    def test_bounds(self):
        for limit,offset in [(0,0),(12,-1),(201,0)]:
            with self.assertRaises(ValueError):
                search('stock251','base',limit=limit,offset=offset)

    def test_literal_and_exact(self):
        with patch('edgedb.p4_fallbacks.open_readonly') as op, patch('edgedb.p4_fallbacks._source',return_value=(2,{})):
            def fixture(*args):
                db=sqlite3.connect(':memory:')
                db.executescript(DDL)
                db.execute('INSERT INTO asset VALUES(?,?,?,?,?,?)',(2,'depot:55',1,'Test_1',json.dumps({'key':'depot:55'}),'{}'))
                return db
            op.side_effect=fixture
            self.assertEqual(search('stock251','base','TEST_1')['total'],1)
            self.assertEqual(search('stock251','base','%')['total'],0)
            self.assertEqual(inspect('stock251','base',55)['asset']['key'],'depot:55')
            with self.assertRaises(ValueError):
                inspect('stock251','base',0)
            with self.assertRaises(ValueError):
                inspect('stock251','base',56)


@unittest.skipUnless(DB.exists() and REPORT.exists(),'Private stock audit required')
class StockFallbackTests(unittest.TestCase):
    def test_edition_peers_and_excluded(self):
        for cat in ('stock25','stock251'):
            rows=search(cat,'ep1',limit=200)['rows']
            self.assertEqual(len(rows),175)
            self.assertEqual(len(search(cat,'base',limit=200)['rows']),160)
            self.assertEqual(sum(a['state']=='selector excluded' for a in rows),13)
            peers=[a for a in rows if a['state']=='edition peer']
            self.assertEqual(len(peers),2)
            for a in peers:
                review=inspect(cat,'ep1',a['key'])
                self.assertFalse(review['automaticFallback'])
                b=review['alternatives'][0]
                self.assertEqual(b['edition'],'base')
                self.assertEqual(b['comparison'],dict(fields=88,changed=['entityTemplatePath']))
                self.assertEqual(len(b['providers']),1)

    def test_cover_fallback_is_same_name(self):
        for cat in ('stock25','stock251'):
            rows=phase3(cat,'pilot',COVER)['rows']
            self.assertEqual(len(rows),114)
            self.assertTrue(all(r['name']==r['fallback'] and r['nameAt']!=r['fallbackAt'] for r in rows))

    def test_real_component_is_scoped(self):
        p=phase3('stock251','material','11617654044085747748')
        routes=[r for a in p['assignments'] for r in a['routes']]
        self.assertEqual([r['lookName']for r in routes],['bartender'])
        self.assertIsNone(routes[0]['mask'])

