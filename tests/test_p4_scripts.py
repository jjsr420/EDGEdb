"""Synthetic records only. Stock verification is in the two --check commands."""
from contextlib import closing
import sqlite3
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.p4_scripts_reader import Bundle, Symbol, code
from tools.p4_scripts import Resolution, classify, DDL
from tools.p4_motion import minimum_provider_sets, literal_suffix
from edgedb import p4_scripts


class ScriptFormat(unittest.TestCase):
    def test_unknown_and_corrupt(self):
        with self.assertRaises(ValueError):
            Bundle(b'REDS'+bytes(128))
        for payload in (b'\xff', b'\x11\x00', b'\x17', b'\x33\x12\x00\x00\x00'):
            with self.assertRaises(ValueError):
                code(payload,0,len(payload),0)

    def test_virtual_address_space(self):
        payload = struct.pack('<BhHIHBIB',36,22,19,52,0,17,5,38)
        self.assertEqual(code(payload,0,len(payload),25),[(36,0,0),(17,11,15),(38,16,24)])
        with self.assertRaises(ValueError):
            code(payload,0,len(payload),len(payload))

    def test_hierarchy_retains_all_compatible_overrides(self):
        s = [Symbol(i,1,0,n,0,0) for i,n in enumerate(('', 'Base','Visible','Child','Sibling'))]
        s[2].base = s[4].base = 1
        s[3].base = 2
        s += [Symbol(i+5,5,i+1,'Fire;Bool',0,0) for i in range(4)]
        s += [Symbol(9,5,2,'Fire;Float',0,0)]
        b = SimpleNamespace(symbols=s,classes={v.name:v.id for v in s[1:5]},
                            dispatch={'Fire;Bool':[5,6,7,8],'Fire;Float':[9],'Other;':[5,7]})
        r = Resolution(b)
        self.assertEqual(r.resolve('Fire;Bool',2)[0],[6,7])
        self.assertEqual(r.resolve('Fire;Float',2)[0],[9])
        self.assertEqual(r.resolve('Other;',2)[0],[5,7])
        self.assertEqual(r.resolve('Fire;Bool',0)[0],[5,6,7,8])
        self.assertEqual(r.resolve('Fire;Float',4)[0],[9])
        self.assertEqual(r.resolve('Unknown;',2)[0],[])

    def test_listener_patterns_do_not_resolve_edges(self):
        self.assertEqual(classify('RegisterListenerBool',''),'subscription')
        self.assertEqual(classify('UnregisterListenerBool',''),'unsubscription')
        self.assertEqual(classify('QueueEvent',''),'dispatch')
        self.assertEqual(classify('Create','TweakDBID'),'constructed')
        self.assertEqual(classify('OnStatusEffectApplied',''),'')


class GraphReadback(unittest.TestCase):
    def test_query_validation(self):
        for limit,offset in [(101,0),(0,1),(10,-1),(2,0.5)]:
            with self.assertRaises(ValueError):
                p4_scripts.search('stock251','a',limit,offset)
        with self.assertRaises(ValueError):
            p4_scripts.search('../example')

    def test_exact_literal_and_ambiguous_reverse(self):
        from contextlib import nullcontext
        with closing(sqlite3.connect(':memory:')) as db:
            db.row_factory=sqlite3.Row
            db.executescript(DDL)
            for i in range(1,4):
                db.execute("insert into symbol(cat,id,kind,name,owner,signature) values ('stock25',?,'function','test','class','test()')",(i,))
            db.execute("insert into literal(cat,src,kind,key,at) values('stock25',1,'tweak','123',500)")
            db.execute("insert into site(cat,src,at,kind,retained) values ('stock25',1,100,'virtual',2)")
            db.executemany("insert into candidate values('stock25',100,?)",[(2,),(3,)])
            with patch.object(p4_scripts,'graph',return_value=nullcontext((db,{}))):
                self.assertEqual(p4_scripts.search('stock25','tweak:123')['total'],1)
                self.assertEqual(p4_scripts.search('stock25','resource:123')['total'],0)
                self.assertEqual(p4_scripts.search('stock25','%')['total'],0)
                self.assertEqual(len(p4_scripts.detail('stock25',1,limit=1)['calls'][0]['candidates']),2)
                self.assertEqual(p4_scripts.detail('stock25',3)['callers'][0]['retained'],2)
                self.assertEqual(p4_scripts.detail('stock25',3,offset=1)['callers'],[])


class MotionEvidence(unittest.TestCase):
    def test_single_branch_suppliers(self):
        branches=[(2,('left','right')),(3,('both','left')),(4,('both',))]
        rigs={'left':{'l'},'right':{'r'},'both':{'l','r'}}
        self.assertEqual(minimum_provider_sets(branches,{'l','r'},rigs),
                         [dict(rig='both',witnessRoutes=[3,4])])
        self.assertEqual(minimum_provider_sets(branches,{'x'},rigs),[])

    def test_final_scalar_only(self):
        b=SimpleNamespace(data=b'\x0c'+struct.pack('<f',1.0)+b'\x14')
        self.assertIs(literal_suffix(b,[(12,0,0),(20,5,5)])['value'], False)
        self.assertEqual(literal_suffix(b,[(12,0,0)])['value'],1.0)
        self.assertEqual(literal_suffix(b,[(12,0,0),(38,5,5)]),{})
