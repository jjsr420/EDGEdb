"""Tiny script graphs with loops, virtual shortcuts and callback lifetime candidates."""
import sqlite3
from types import SimpleNamespace as Item
import unittest

from edgedb.p4_execution import Reader,detail
from tools.p4_execution import DDL,Scan,event_rule,routes,substitute


class Paths(unittest.TestCase):
    def test_shortcuts_cycles_and_unreachable(self):
        edges={1:[(2,10,False),(4,14,True)],2:[(1,20,False),(3,23,False)],3:[(4,34,False)]}
        self.assertEqual(routes([1],edges)[4],((14,1),))
        self.assertEqual(routes([1],edges,True)[4],((34,3),(23,2),(10,1)))
        self.assertNotIn(9,routes([1],edges))

    def test_nearest_method_keeps_ties(self):
        s=Scan.__new__(Scan)
        s.anc={1:(1,),2:(2,1),3:(3,2,1),4:(4,1)}
        s.desc={1:{1,2,3,4},2:{2,3}}
        s.virtual={10:[7,8,9]}
        s.sym={7:Item(parent=1),8:Item(parent=2),9:Item(parent=2)}
        self.assertEqual(s.partition(10),{7:{1,4},8:{2,3},9:{2,3}})

    def test_fields_must_share_one_invocation(self):
        self.assertIsNone(substitute(('root.',0,'.',1),{0:('A',)}))
        self.assertEqual(substitute(('root.',0,'.',0),{0:('A',)}),('root.','A','.','A'))

    def test_selector_mismatch(self):
        self.assertFalse(event_rule('RegisterToCallback','Click','Hover'))
        self.assertIn('unknown',event_rule('RegisterInputListener','Click','(omitted)'))
        self.assertTrue(event_rule('RegisterToCallback','Click','Click'))

    def test_read_forward_and_reverse_with_pages(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript(DDL+"""
          create table symbol(cat,id,owner,name,signature,at,native,callback);
          insert into symbol values('s',1,'HUD','OnInput','OnInput()',1,0,1),
            ('s',2,'HUD','Show','Show()',2,0,0),('s',3,'UI','Apply','Apply()',3,1,0);
          insert into edge values('s',1,10,2,'direct',1),('s',2,20,3,'direct',1),('s',2,30,3,'direct',1);
          insert into node values('s',2,'compiled',0,'[[20,3]]','[[20,3]]','[[10,1]]');
          insert into node values('s',3,'native',0,'[]','[]','[[20,2],[10,1]]');
        """)
        reader=Reader('s',db,db)
        page=reader.result(2,1,1)
        self.assertEqual(page['totals']['calls'],2)
        self.assertEqual(page['calls'][0]['at'],30)
        self.assertEqual(page['paths']['native'][0]['target']['name'],'Apply')
        self.assertEqual([x['at'] for x in reader.paths(3)['callback']],[10,20])
        with self.assertRaises(ValueError):
            reader.edge(1,20,3)

    def test_reject_invalid_id_and_offset(self):
        for key,offset in [(False,0),(-1,0),(1,-1)]:
            with self.assertRaises(ValueError):
                detail('stock251',key,1,offset)
