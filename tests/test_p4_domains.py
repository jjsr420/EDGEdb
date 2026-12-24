"""Synthetic graphs exercise gameplay path identity without game installations."""
import json
import sqlite3
import unittest
from unittest.mock import patch
import zlib
from contextlib import closing
from edgedb.p4_domains import _page, _read, search
from tools.p4_domains import DDL, domain_of, role_of, project


class DomainGraph(unittest.TestCase):
    def test_cyberware_needs_typed_item_reference(self):
        self.assertEqual(domain_of(10,'Item',{10}),'Cyberware')
        self.assertIsNone(domain_of(10,'Item',{11}))
        self.assertEqual(domain_of(10,'WeaponItem',{10}),'Weapons')

    def test_perk_classes_remain_addressable(self):
        self.assertEqual(domain_of(2,'Perk',set()),'Perks')
        self.assertEqual(domain_of(3,'NewPerk',set()),'Perks')
        self.assertIsNone(domain_of(4,'NewPerkLevelData',set()))

    def test_duplicate_occurrences_and_cycles(self):
        graph={7:[(1,8,'Trigger'),(2,8,'Trigger')],8:[(3,7,'Link'),(4,9,'Status')]}
        path,counts=project(7,graph)
        self.assertEqual(path,[1,2,3,4])
        self.assertEqual(counts['Trigger'],2)
        self.assertEqual(counts['Status'],1)

    def test_gate_prevents_check_becoming_output(self):
        graph={3:[(1,4,'Gate')],4:[(2,5,'Status')]}
        path,counts=project(3,graph)
        self.assertEqual(path,[1])
        self.assertEqual(counts['Status'],0)
        self.assertEqual(role_of('requiresPerks','NewPerk',False),'Gate')
        self.assertEqual(role_of('startEffects','IPrereq',True),'Gate')

    def test_status_attack_data_is_an_intermediate(self):
        self.assertEqual(role_of('statusEffects','StatusEffectAttackData',False),'Link')
        self.assertEqual(role_of('statusEffect','StatusEffect',False),'Status')
        self.assertEqual(role_of('statusEffects',None,False),'Link')

    def test_bounds(self):
        for bad in (-1, False, 1.0, 201):
            with self.assertRaises(ValueError):
                _page(bad,0)

    def test_literal_substring_search_separates_domains(self):
        db=sqlite3.connect(':memory:')
        db.row_factory=sqlite3.Row
        db.executescript(DDL)
        db.executemany('INSERT INTO root VALUES(?,?,?,?,?,?,?,?,?,?,?)',[
            (2,1,'Weapons','Example_1','WeaponItem',42,0,0,0,0,None),
            (2,2,'AI actions','Example_1','AIAction',123,0,0,0,0,None),
            (2,3,'Weapons','ExampleX1','WeaponItem',43,0,0,0,0,None)])
        with patch('edgedb.p4_domains.open_readonly',return_value=db), \
             patch('edgedb.p4_domains._source',return_value=(2,{})):
            result=search('stock251','base','Weapons','_1')
            self.assertEqual(result['total'],1)
            self.assertEqual(result['rows'][0]['id'],'1')

    def test_paging_follows_projected_order(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.row_factory=sqlite3.Row
            db.executescript(DDL)
            db.execute('INSERT INTO root VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                       (0,11,'Abilities','Example','GameplayAbility',321,2,0,1,1,zlib.compress(b'[8,5]')))
            db.executemany('INSERT INTO arc VALUES(?,?,?,?,?,?,?,?)',[
                (0,n,11,'x',n,45,'Status',json.dumps(dict(idx=n))) for n in (5,8)])
            self.assertEqual(_read(db,0,'11',1,0)['steps'],[{'idx':8}])
            self.assertEqual(_read(db,0,'Example',1,1)['steps'],[{'idx':5}])
            self.assertEqual(_read(db,0,'11',1,2)['steps'],[])
            with self.assertRaises(ValueError):
                _read(db,1,'11',1,0)
            db.execute('DELETE FROM arc WHERE edge=8')
            with self.assertRaises(ValueError):
                _read(db,0,'11',1,0)

