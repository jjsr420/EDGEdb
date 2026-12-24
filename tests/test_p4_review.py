"""Synthetic checks for the dictionary, provenance and supplementary field browser."""
from contextlib import closing
import sqlite3
import struct
import unittest

from edgedb.p4_review import audit,check_source
from tools.p4_fields import DDL,classify
from tools.p4_dictionary import glossary,twid
from tools.p4_gaps import shapes,tails,spellings

class NameTables(unittest.TestCase):
    def payload(self):
        # Short negative lengths denote UTF-8 in the stock string format.
        return struct.pack('<5I',0xbb1db57,1,1,2,1)+b''.join(
            bytes([128+len(v)])+v for v in (b'X',b'X.a',b'Y.a',b'Z'))

    def test_table_boundaries(self):
        a=list(glossary(self.payload()))
        self.assertEqual([x[1:] for x in a],[(0,'X',20,0),(1,'X.a',22,0),(1,'Y.a',26,1),(2,'Z',30,0)])
        self.assertEqual(a[1][0],twid('X.a'))

    def test_unknown_header_and_trailing_bytes(self):
        for data in (bytes(20),self.payload()+b'x'):
            with self.assertRaises(ValueError):list(glossary(data))

    def test_owner_vocabulary_is_limited(self):
        terms=tails([b'rate',b'when'])
        self.assertEqual(list(spellings(twid('NPC.rate'),{twid('NPC'):'NPC'},terms)),['NPC.rate'])
        self.assertFalse(list(spellings(twid('NPC.damage'),{twid('NPC'):'NPC'},terms)))
        self.assertFalse(list(spellings(twid('NPC.rate'),{twid('Other'):'Other'},terms)))

    def test_family_path_is_only_a_proposal(self):
        result=shapes('Weakspots.Chimera_Weakspot_Front_01.entityTemplatePath')
        self.assertIn('weakspot_chimera_front_01',result)
        self.assertNotIn('weakspot_chimera_front_03',result)

class NameEvidence(unittest.TestCase):
    def test_prefix_must_be_a_stored_owner(self):
        args=(2,None,'Player',None,100,'Player.x',42)
        self.assertEqual(classify(*args,False),'no record')
        self.assertEqual(classify(*args,True),'record prefix')
        self.assertEqual(classify(2,None,'Other',None,100,'Player.x',42,True),'prefix conflict')

    def test_distinguish_missing_glossary_entry(self):
        for i,state in enumerate(['schema only','candidate only','unlabelled']):
            self.assertEqual(classify(i,1,'a','b',123,None,None,False),state)

    def test_conflicts_never_count_as_agreement(self):
        for method,kind in [(0,'schema'),(1,'candidate')]:
            for name,owner in [('a.b',2),('a.x',1),('other.b',1)]:
                self.assertEqual(classify(method,1,'a','b',123,name,owner,True),kind+' conflict')
            self.assertEqual(classify(method,1,'a','b',123,'a.b',1,True),kind+' agreement')

    def test_different_editions_same_id(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.row_factory=sqlite3.Row
            db.executescript(DDL)
            db.execute("insert into audit(s,k,label,owner,state) values(1,88,'X.a',32,'no record')")
            self.assertEqual(audit(db,1,88)['owner'],'32')
            self.assertEqual(audit(db,2,88)['state'],'schema agreement')

    def test_source_guards(self):
        check_source({'sha':'a'},{'sha':'a','edition':'base'})
        with self.assertRaises(ValueError):check_source({'sha':'b'},{'sha':'a'})
