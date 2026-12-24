"""Synthetic tests for conditional receiver proof and read-only audit APIs."""
from types import SimpleNamespace as Item
import sqlite3
import unittest

from edgedb.p4_receivers import Reader,detail,search,site,valid_text
from tools.p4_receivers import (DDL,Review,closed_interval,constant_bool,outcomes,unique_implementation)


class Evidence(unittest.TestCase):
    def test_only_entire_literal_bodies(self):
        self.assertIs(constant_bool(bytes([39,19,0])),True)
        self.assertIs(constant_bool(bytes([39,20,0])),False)
        self.assertIsNone(constant_bool(bytes([39,19,0,39,20,0])))
        self.assertIsNone(constant_bool(bytes([39,19])))
        self.assertIsNone(constant_bool(b''))

    def test_unresolved_method_supports_either_outcome(self):
        result=outcomes([1,2,3],{1:True,2:False})
        self.assertEqual(result,dict(whenTrue=[1,3],whenFalse=[2,3]))

    def test_class_override_tie_and_missing_root(self):
        anc={1:(1,),2:(2,1),3:(3,2,1),4:(4,)}
        result=unique_implementation({1,2,3,4},{1:{10},2:{20,21}},anc)
        self.assertEqual(result,{10:{1},20:{2,3},21:{2,3},None:{4}})

    def test_incomplete_coverage_keeps_entire_set(self):
        review=Review.__new__(Review)
        review.partition=lambda ids:{1:{100},2:{200}}
        self.assertEqual(review.choices([1,2],{100}),[1])
        self.assertEqual(review.choices([1,2],{100,300}),[1,2])
        self.assertEqual(review.choices([1,2],set()),[1,2])

    def test_assignment_cannot_be_bypassed(self):
        body=Item(d=bytes([31,1,0,22,24]),ops=[(31,0,0),(22,3,3),(24,4,4)])
        self.assertFalse(closed_interval(body,1,2))
        body.ops[0]=(28,0,0)
        self.assertFalse(closed_interval(body,1,2))
        body.ops[0]=(1,0,0)
        self.assertTrue(closed_interval(body,1,2))

    def test_mutating_argument_usage_blocks_forwarding(self):
        review=Review.__new__(Review)
        review.safe_arg=lambda _:set()
        body=Item(ops=[(22,0,0),(25,1,1)],f=Item(id=9))
        self.assertFalse(review.read_only(body,1))
        body.ops[0]=(86,0,0)
        self.assertTrue(review.read_only(body,1))


class Ledger(unittest.TestCase):
    def setUp(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript(DDL+"""
          create table symbol(cat,id,owner,name,signature,at,native,callback);
          insert into symbol values('demo',11,'Controller','Enter','Enter()',100,0,0);
          insert into symbol values('demo',22,'Other','Choose','Choose()',200,1,0);
          insert into ledger values('demo',11,120,'Controller','Enter','Choose','parameter','new',
             2,1,'One caller narrows the parameter.','{}','[20,21,22]','[20,21]','[20,21]',
             '{"20":{"group":1},"21":{"group":2}}',2,'Base',2);
          insert into cohort values('demo',1,'["Camera","Turret"]'),('demo',2,'["Door"]');
          insert into method values('demo',20,'Base','Choose',0,0,100),
             ('demo',21,'Door','Choose',0,1,200),('demo',22,'Other','Choose',1,null,0);
          insert into route values('demo',11,120,'argument',11,130,1,'[20]','caller A','{"classGroup":1}'),
             ('demo',11,120,'argument',11,140,1,'[21]','caller B','{"classGroup":2}');
          insert into boundary values('demo',22,200,'Other','Choose','Choose','called','native',2,
             null,'Native boundary.','{}');
        """)
        self.reader=Reader('demo',db,db)

    def test_original_exclusions_and_hypothetical_selection(self):
        r=self.reader.site(120,1,0,'Door')
        self.assertEqual(r['selection']['ids'],[21])
        self.assertEqual(r['original'],[20,21,22])
        self.assertEqual(r['targets'][2]['state'],'dispatch exclusion')
        self.assertEqual(r['cases'][0]['excluded'],[21])
        self.assertFalse(r['cases'][0]['supportsReceiver'])
        page=self.reader.site(120,1,1,'Door')
        self.assertEqual(page['total'],2)
        self.assertTrue(page['cases'][0]['supportsReceiver'])
        self.assertEqual(self.reader.site(120,1,0,'Absent')['selection']['ids'],[])

    def test_search_pagination_and_function(self):
        self.assertEqual(self.reader.search('controller.en','new',1,0)['total'],1)
        self.assertEqual(self.reader.search('Choose','native',1,0)['total'],1)
        self.assertEqual(self.reader.search('%','all',1,0)['total'],0)
        self.assertEqual(self.reader.result(11,1,1)['totals']['cases'],2)
        self.assertEqual(self.reader.result(22,1,0)['native'][0]['at'],200)

    def test_reject_invalid_probes(self):
        for f,args in [(detail,('demo',True)),(site,('demo',-1)),(search,('demo','','all',101)),
                       (valid_text,('\0',)),(self.reader.search,('','invalid',1,0)),
                       (self.reader.site,(121,1,0))]:
            with self.assertRaises(ValueError):
                f(*args)
