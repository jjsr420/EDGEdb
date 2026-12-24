import sqlite3
import unittest

from edgedb.repair_scripts import Reader,detail,search
from tools.repair_scripts import DDL,anchors,classify_type,evidence_objects,pool_for_type,substitute


class StaticChecks(unittest.TestCase):
    def test_handles_require_active_component(self):
        host=dict(index=0,root=True,status='entity',type='Door',offset=100,rootId='0')
        comp=dict(index=1,root=True,status='id-agrees',type='Controller',offset=200,id='5',rootId='5')
        state=dict(index=2,root=False,status='nested',type='ControllerPS',offset=300)
        handle=dict(index=1,field='persistentState',type='handle:gamePersistentState',offset=211,object=2)
        data=dict(entity=0,objects=[host,comp,state],handles=[handle])
        self.assertEqual([r[2] for r in evidence_objects(data)],['entity','component','persistentState'])
        comp['id']='6'
        self.assertEqual([r[2] for r in evidence_objects(data)],['entity'])
        host['status']='unverified-root'
        self.assertFalse(list(evidence_objects(data)))

    def test_one_unknown_between_two_anchors(self):
        self.assertEqual(anchors(['Vehicle.',None,'_offer']),('Vehicle.','_offer'))
        self.assertFalse(anchors(['Vehicle.',0]))
        self.assertFalse(anchors(['Vehicle.',None,'_',1,'_offer']))

    def test_keep_argument_sets_together(self):
        self.assertEqual(substitute(['item.',0,'.',1],{0:['x'],1:['y']}),['item.','x','.','y'])
        self.assertIsNone(substitute(['item.',0,'.',1],{0:['x']}))

    def test_record_reference_mapping(self):
        self.assertEqual(pool_for_type('array:wref:Item_Record'),'array:TweakDBID')
        self.assertEqual(pool_for_type('ref:GameObject'),'ref:GameObject')

    def test_competition_is_retained(self):
        val=[dict(pool='Bool')]
        self.assertEqual(classify_type('Bool',val,val,['Bool'])[0],'both getters')
        self.assertEqual(classify_type('Bool',val,[],['String'])[0],'different pool')
        self.assertEqual(classify_type('Bool',[],[],[])[0],'open')

    def test_read_bounded_ledger(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript(DDL+"""
        insert into entry values('demo',11,1,'Foo','Bar','Create','names','local',0,1,'Candidate','{}');
        insert into candidate values('demo',11,'Items.A','23','caller','{}','{}');
        """)
        r=Reader(db,db,'demo')
        self.assertEqual(r.detail(11,'names',1,0,'base')['items'][0]['name'],'Items.A')
        self.assertEqual(r.query('items','matches',1,1,'base')['total'],1)
        with self.assertRaises(ValueError):
            r.detail(99,'names',1,0,'base')
        with self.assertRaises(ValueError):
            search('stock25',limit=0)
        with self.assertRaises(ValueError):
            detail('stock251',True)
