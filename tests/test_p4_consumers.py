"""Consumer selection is evidence-aware. Reaching a comparison cannot make it a selector."""
import json
import sqlite3
import unittest
from unittest.mock import patch

from tools.p4_consumers import DDL, shortest, SELECT_FIELDS
from edgedb.p4_consumers import _depot, _page, search, inspect


class ResourceConsumerTests(unittest.TestCase):
    def test_no_fabricated_orphan_owner(self):
        self.assertEqual(shortest({}, {55:[(78,4,True)]}, True), {})

    def test_cycle_has_one_bounded_path(self):
        links={1:[(2,20,True)],2:[(1,10,True),(3,30,True)]}
        self.assertEqual(shortest({1:[90]},links),{1:[90],2:[20,90],3:[30,20,90]})

    def test_gated_shortcut_is_not_the_selected_path(self):
        graph={1:[(4,40,False),(2,20,True)],2:[(4,41,True)]}
        self.assertEqual(shortest({1:[1]},graph)[4],[40,1])
        self.assertEqual(shortest({1:[1]},graph,True)[4],[41,20,1])
        self.assertNotIn('hideOnItemsAdded',SELECT_FIELDS['ItemRecipe'])

    def test_parallel_occurrences_have_stable_order(self):
        self.assertEqual(shortest({1:[18]}, {1:[(4,33,True),(4,34,True)]})[4],[33,18])

    def test_decimal_ids_and_limits(self):
        self.assertEqual(_depot('00085'),'depot:85')
        self.assertEqual(_depot(2**64-1),'depot:18446744073709551615')
        for text in ('depot:depot:23','2.1',-5,'0',2**64):
            with self.assertRaises(ValueError):
                _depot(text)
        for limit,offset in [(0,0),(5,-1),(True,0),(201,0)]:
            with self.assertRaises(ValueError):
                _page(limit,offset)

    @staticmethod
    def sandbox():
        db=sqlite3.connect(':memory:')
        db.row_factory=sqlite3.Row
        db.executescript(DDL)
        details=dict(uses=[dict(flat='18')],archiveUses=[],dependencyRows=[])
        db.execute('INSERT INTO asset VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (3,'depot:85',None,'Weapon.1.asset',1,1,0,0,0,0,'owner',1,0,0,0,'Weapon.1.asset',json.dumps(details)))
        db.execute('INSERT INTO consumer VALUES(?,?,?,?,?,?,?,?,?,?)',
                   (3,'depot:85',48,'Weapon.1','WeaponItem','owner',0,'[1]','{}',0))
        db.execute('INSERT INTO step VALUES(?,?,?,?,?)',(3,1,48,None,json.dumps(dict(value='depot:85'))))
        return db

    def test_literal_search(self):
        with patch('edgedb.p4_consumers.open_readonly',return_value=self.sandbox()), \
             patch('edgedb.p4_consumers._source',return_value=(3,{})):
            self.assertEqual(search('stock251','ep1','WEAPON.1')['total'],1)

    def test_owner_readback_and_terminal_value(self):
        with patch('edgedb.p4_consumers.open_readonly',return_value=self.sandbox()), \
             patch('edgedb.p4_consumers._source',return_value=(3,{})):
            result=inspect('stock251','ep1','85',role='owner')
            self.assertEqual(result['rows'][0]['id'],'48')
            self.assertEqual(result['rows'][0]['steps'][0]['value'],'depot:85')
            self.assertEqual(len(result['uses']),1)

    def test_static_target_is_never_a_runtime_selection(self):
        with patch('edgedb.p4_consumers.open_readonly',return_value=self.sandbox()), \
             patch('edgedb.p4_consumers._source',return_value=(3,{})):
            self.assertEqual(inspect('stock251','ep1','85',role='selection')['total'],0)

