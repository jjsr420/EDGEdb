import json
import sqlite3
from unittest import TestCase
from tools.source_gaps import match_fields


class ChangedFieldControls(TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.execute("""CREATE TABLE mapping(cat,provider,slot,refByte,present,
                         language,scene,preview,entry,voice)""")
        self.db.executemany("INSERT INTO mapping VALUES(?,?,?,?,0,'en-us','scene','preview',?,'voice')",
                            [('a','target',9,100,4),('b','target',10,200,5)])

    @staticmethod
    def item(path,slot=9,offset=100,src='source',flag=4,kind='raRef:animAnimSet'):
        fields=json.dumps([[0,path,offset,kind]])
        return ((src,'target',slot,offset-8,flag,fields,'bytes'),2,4,False)

    def basis(self,a,b):
        return match_fields('a','b','target',[a],[b],self.db)[0]['basis']

    def test_same_field_different_offsets(self):
        self.assertEqual(self.basis(self.item('p[2]'),self.item('p[2]',10,200)),'typed field')

    def test_owner_flag_type_and_index_cannot_be_dropped(self):
        for b in (self.item('p[2]',src='other'),self.item('p[2]',flag=0),
                  self.item('p[2]',kind='somethingElse'),self.item('p[3]')):
            self.assertEqual(self.basis(self.item('p[2]'),b),'unconfirmed')

    def test_shifted_scene_requires_same_voice(self):
        a=self.item('sceneEntries[4].animSets[2]')
        b=self.item('sceneEntries[5].animSets[2]',10,200)
        self.assertEqual(self.basis(a,b),'voice and scene')
        self.db.execute("UPDATE mapping SET voice='other' WHERE cat='b'")
        self.assertEqual(self.basis(a,b),'unconfirmed')

    def test_shifted_scene_rejects_wrong_array_member(self):
        self.assertEqual(self.basis(self.item('sceneEntries[4].animSets[2]'),
                                    self.item('sceneEntries[5].animSets[3]',10,200)),'unconfirmed')
