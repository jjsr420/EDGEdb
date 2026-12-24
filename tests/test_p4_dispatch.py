"""Bounded dispatch inference without a game installation."""
from contextlib import closing
import sqlite3
import struct
from types import SimpleNamespace as Row
import unittest

from collections import Counter
from unittest.mock import Mock
from edgedb.gameplay import identifier
from tools.p4_dispatch import Pass
from edgedb.p4_dispatch import detail
from tools.p4_dispatch import Body,DDL,Term,classes,element,restrict,names_for_pattern
from tools.p4_scripts_reader import code


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.b=Row(classes={'Actor':1,'Player':2},data=b'',
            symbols=[Row(name=''),Row(name='Actor'),Row(name='Player'),
                     Row(name='array:wref:Actor'),Row(name='owner',type=3,owner_kind='field')],
            strings=['literal'],names=['event'],tweaks=[])
        self.f=Row(parent=1,flags=0)

    def body(self,payload,virtual):
        self.b.data=payload
        return Body(self.b,self.f,code(payload,0,len(payload),virtual),{})

    def test_array_boundaries(self):
        self.assertEqual(element('array:ref:Actor'),'ref:Actor')
        self.assertEqual(element('wref:Player[2]'),'wref:Player')
        self.assertEqual(element('Player'),'')
        self.assertEqual(element('array:array:Actor'),'array:Actor')

    def test_array_receiver_expression(self):
        body=self.body(struct.pack('<BIBIB',72,3,26,4,2),19)
        expr,end=body.read(0)
        self.assertEqual(end,3)
        self.assertEqual(expr.types,('wref:Actor',))
        self.assertEqual(classes(expr,self.b),[1])

    def test_partial_resolution_preserves_prior_set(self):
        res=Row(ancestors={1:(1,),2:(2,1),3:(3,),4:(4,)},
                syms={11:Row(parent=1),12:Row(parent=2),13:Row(parent=3)})
        self.assertEqual(restrict([11,12,13],[2],res),[12])
        self.assertEqual(restrict([11,12,13],[1],res),[11,12])
        self.assertEqual(restrict([11,12,13],[2,3],res),[12,13])
        self.assertEqual(restrict([11,12,13],[2,4],res),[11,12,13])
        self.assertEqual(restrict([11,12,13],[],res),[11,12,13])
        self.assertEqual(classes(Term(1,'call',('ref:Actor','ref:Unknown')),self.b),[])

    def test_listener_literals_stay_separate(self):
        # Two adjacent literal operands are two different arguments.
        payload=struct.pack('<BhHIHBIBIB',36,31,9,1,0,14,0,16,0,38)
        body=self.body(payload,30)
        with self.assertRaises(ValueError):
            body.arguments(0)
        body=self.body(struct.pack('<BhHIHBIBIB',36,27,9,1,0,14,0,16,0,38),30)
        self.assertEqual([t.value for t in body.arguments(0)],['event','literal'])

    def test_condition_retains_both_inputs_and_checks_independent_exits(self):
        # PC 0 condition, PC 5 predicate, PC 6 and 15 candidate names, PC 24 exit.
        self.b.names=['Left','Right']
        good=struct.pack('<BhhBBIBIB',34,12,19,19,14,0,14,1,38)
        body=self.body(good,25)
        term,stop=body.read(0)
        self.assertEqual(stop,4)
        self.assertEqual(term.proof()['whenTrue']['value'],'Left')
        self.assertEqual(term.proof()['whenFalse']['value'],'Right')
        self.assertNotIn('value',term.proof())
        self.assertTrue(Term(1,'concatenation',parts=(term,)).has_conditional())
        for at in (1,3):
            corrupted=bytearray(good)
            corrupted[at]+=1
            with self.assertRaises(ValueError):
                self.body(corrupted,25).read(0)

    def test_conditional_registration_keeps_separate_candidates(self):
        p=Pass.__new__(Pass)
        p.b=self.b
        p.syms=[Row(name=''),Row(name='Actor'),Row(name='Player'),Row(parent=1),Row(parent=2),Row(parent=9)]
        p.res=Row(ancestors={1:(1,),2:(2,1),9:(9,)},syms=p.syms)
        p.callbacks={'OnLocal':[3],'OnRemote':[4,5]}
        p.counts=Counter()
        p.bound=Counter()
        p.symtype=lambda k:'CName' if k==21 else 'ref:IScriptable'
        p.save=Mock()
        names=Term(11,'conditional',('CName',),branches=(
            Term(12,'parameter',('Bool',),label='local'),
            Term(13,'literal',('CName',),'OnLocal'),Term(14,'literal',('CName',),'OnRemote')))
        p.registration(self.f,10,'subscription','RegisterListener',[Row(id=20,name='object'),
            Row(id=21,name='functionName')],[Term(11,'self',('Player',)),names])
        branch=p.save.call_args.kwargs['byBranch']
        self.assertEqual(branch['whenTrue']['targets'],[3])
        self.assertEqual(branch['whenFalse']['targets'],[4])
        self.assertEqual(p.bound,Counter([3,4]))

    def test_implicit_self_is_unavailable_in_static_functions(self):
        body=self.body(struct.pack('<BhHIHB',37,13,9,0,0,38),16)
        self.assertEqual(body.receiver(0).types,('Actor',))
        self.f.flags=1
        with self.assertRaises(ValueError):
            body.receiver(0)

    def test_enum_candidates_require_exact_record_name(self):
        b=Row(symbols=[Row(tag=3,name='Build'),Row(tag=2,id=1,parent=0,name='Special'),
                       Row(tag=2,id=2,parent=0,name='Invalid')])
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript(DDL+'create table definition(s,k,kind,name,at);')
            db.execute("insert into definition values(0,?,'Type','Other.Name',100)",(identifier('Types.Special'),))
            db.execute("insert into definition values(1,?,'Type','Types.Special',200)",(identifier('Types.Special'),))
            db.row_factory=sqlite3.Row
            count=names_for_pattern('test',dict(base=0,ep1=1),db,b,db,'Types.','Build')
            db.row_factory=None
            self.assertEqual(count,dict(seen=2,matches=1))
            self.assertEqual(db.execute('select baseAt,ep1At from expansion where member=1').fetchone(),(None,200))
            self.assertEqual(db.execute('select baseAt,ep1At from expansion where member=2').fetchone(),(None,None))

    def test_invalid_page_or_symbol(self):
        for k,limit,offset in ((0,25,0),(2**32,25,0),(True,25,0),(1,101,0),(1,1,-1)):
            with self.assertRaises(ValueError):
                detail('stock25',k,limit,offset)
