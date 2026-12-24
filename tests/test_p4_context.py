"""Synthetic caller, local assignment and event contexts."""
import json
import sqlite3
import struct
from types import SimpleNamespace as Item
import unittest

from edgedb.p4_context import Reader,detail
from tools.p4_context import Body,Review,DDL,argument_slices,bounded_types,field_operand,local_source
from tools.p4_scripts_reader import code


class Inference(unittest.TestCase):
    def setUp(self):
        self.f=Item(parent=1,flags=0)
        self.symbols=[Item(name=''),Item(name='Device'),Item(name='Camera'),Item(name='Door'),
                      Item(name='object',owner_kind='local',type=1),Item(id=5,name='visibility',owner_kind='field',tag=8,type=6),
                      Item(name='BlackboardID_Bool')]
        self.anc={1:(1,),2:(2,1),3:(3,1),4:(4,)}

    def body(self,raw,n):
        b=Item(data=raw,symbols=self.symbols)
        return Body(b,self.f,code(raw,0,len(raw),n),{})

    def test_class_intersections_keep_every_possible_class(self):
        self.assertEqual(bounded_types([2,3],1,self.anc),(2,3))
        self.assertEqual(bounded_types([1],2,self.anc),(2,))
        self.assertEqual(bounded_types([2,4],1,self.anc),())
        self.assertEqual(bounded_types([],1,self.anc),())

    def test_first_use_can_carry_type(self):
        payload=struct.pack('<BBIBIBIBI',22,24,4,48,2,24,4,24,4)
        b=self.body(payload,37)
        first=local_source(b,b.read(3)[0],4)
        self.assertEqual(first[0].types,('Camera',))
        self.assertEqual(first[1],0)
        # A previous use could have been a mutable out parameter.
        self.assertIsNone(local_source(b,b.read(4)[0],5))

    def test_jump_can_bypass_assignment(self):
        payload=struct.pack('<BhBBIBIBI',31,19,22,24,4,48,2,24,4)
        b=self.body(payload,31)
        self.assertIsNone(local_source(b,b.read(4)[0],5))

    def test_first_argument_only(self):
        raw=struct.pack('<BhHIHBIBIB',36,31,9,2,0,24,4,26,5,38)
        b=self.body(raw,34)
        first,second=argument_slices(b,0)
        self.assertIsNone(field_operand(b,first))
        self.assertEqual(field_operand(b,second),5)

    def test_overriding_entry_eliminates_only_virtual_path(self):
        x=Review.__new__(Review)
        x.sym=self.symbols+[Item(parent=1,name='Start'),Item(parent=3,name='Start'),
                            Item(parent=1,name='Choice'),Item(parent=2,name='Choice'),Item(parent=3,name='Choice')]
        x.b=Item(dispatch={'Start':[7,8]})
        x.ids={100:[9,10,11]}
        x.anc=self.anc
        x.desc={1:{1,2,3},2:{2},3:{3}}
        self.assertEqual(x.implicit_choices(7,'virtual',(1,),100),(9,10))
        self.assertEqual(x.implicit_choices(7,'direct',(1,),100),(9,10,11))
        self.assertEqual(x.implicit_choices(7,'direct',(2,),100),(10,))
        x.implicit_choices.cache_clear()


class ContextReader(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript(DDL+'''
          create table symbol(cat text,id integer,owner text,name text,signature text,at integer,native integer,callback integer);
          insert into symbol values('stock',1,'HUD','Register','Register()',1,0,0);
          insert into symbol values('stock',2,'Scanner','SetVisible','SetVisible()',2,0,0);
          insert into symbol values('stock',3,'HUD','OnVisible','OnVisible()',3,0,1);
          insert into symbol values('stock',4,'HUD','token','token',4,0,0);
          insert into symbol values('stock',5,'HUD','Remove','Remove()',5,0,0);
          insert into channel values('stock',101,'ScannerBoard','visible','BlackboardID_Bool',1000);
          insert into event values('stock',1,10,'subscription','Register','HUD','OnVisible','Listener',101,4,'','{}','[3]');
          insert into event values('stock',2,20,'write','SetBool','Board','','Writer',101,null,'Bool','{}','[]');
          insert into event values('stock',5,30,'unsubscription','Unregister','','','Removal',101,4,'','{}','[]');
          insert into observer values('stock',1,10),('stock',3,10),('stock',2,20),('stock',5,30);
          insert into sender values('stock',20,10);
          insert into removal values('stock',30,10);
          insert into site values('stock',1,55,'Foo','self',2,2,'[2,3]',2,1,'','{}');
          insert into frame values('stock',1,55,2,66,'direct','Scanner','',2,1,'','{}','[2]');
          insert into frame values('stock',1,55,3,77,'virtual','Unknown','',2,2,'','{}','[2,3]');
        ''')
        self.read=Reader('stock',self.db,self.db)

    def test_both_event_directions(self):
        callback=self.read.result(3,1,0)['events'][0]
        self.assertEqual(callback['field']['id'],101)
        self.assertEqual(callback['targets'][0]['id'],3)
        self.assertEqual([(v['source']['id'],v['relation']) for v in callback['links']],[(2,'sender'),(5,'removal')])
        for k in (2,5):
            self.assertEqual(self.read.result(k,1,0)['events'][0]['links'][0]['source']['id'],1)

    def test_paging_retains_all_same_site_candidates(self):
        page=self.read.result(1,1,0)
        self.assertEqual(page['totals']['contexts'],2)
        self.assertEqual(page['contexts'][0]['site'],66)
        self.assertEqual(len(page['sites'][0]['targets']),2)
        page2=self.read.result(1,1,1)
        self.assertEqual(len(page2['contexts'][0]['targets']),2)
        self.assertEqual(self.read.result(3,1,0)['contexts'][0]['inSymbol']['id'],1)
        json.dumps(page)

    def test_invalid_request_stops_before_database_read(self):
        for k,limit,offset in [(False,1,0),(0,1,0),(4,150,0),(4,10,-1)]:
            with self.assertRaises(ValueError):
                detail('stock251',k,limit,offset)
