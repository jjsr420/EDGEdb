import struct
from unittest import TestCase
from tools.selection_equipment import choices, extend, twid, header, values, family

class SelectionEquipment(TestCase):
    def test_slot_identity(self):
        self.assertEqual(twid('AttachmentSlots.PanamVehicleTurret'),147178870363)
        self.assertEqual(extend(147178870363,b'.entitySlotName'),twid('AttachmentSlots.PanamVehicleTurret.entitySlotName'))

    def test_bounds(self):
        with self.assertRaises(ValueError):
            header(bytes(32))
        with self.assertRaises(ValueError):
            values(struct.pack('<IB',1,2),0,5,'array:Bool')
        raw=struct.pack('<IBQQ',1,2,0,147178870363)
        self.assertEqual(values(raw,0,len(raw),'array:TweakDBID'),[(4,17,['0','147178870363'])])

    def test_choices(self):
        rows={
            1:('Character',{'primaryEquipment':'2','defaultEquipment':'3'}),
            2:('NPCEquipmentGroup',{'equipmentItems':['3','4']}),
            3:('NPCEquipmentItem',{'item':'51','equipSlot':'7','equipCondition':['11','12']}),
            4:('NPCEquipmentItemPool',{'pool':['5']}),
            5:('NPCEquipmentItemsPoolEntry',{'items':['3','3'],'weight':30,'minLevel':17})}
        result=list(choices(rows,1,'primaryEquipment'))
        self.assertEqual(len(result),3)
        self.assertEqual(result[0][-2:],[None,None])
        self.assertEqual(result[2][-2:],[17,30])
        self.assertEqual(result[1][7:11],[0,3,51,7])
        self.assertEqual(result[2][7:11],[1,3,51,7])
        self.assertEqual(result[1][12],'["11","12"]')
        self.assertEqual(list(choices(rows,1,'defaultEquipment'))[0][8],3)
        self.assertEqual(list(choices(rows,1,'secondaryEquipment')),[])

    def test_selection_by_inheritance(self):
        self.assertEqual(family(['Grenade','Gadget','WeaponItem','Item']),'Items')
        self.assertEqual(family(['AttachmentSlot']),'Slots')
        self.assertIsNone(family(['Unclassified']))

    def test_local_evidence_when_present(self):
        import json
        from contextlib import closing
        from tools.selection_equipment import DB,REPORT,open_readonly
        if not DB.is_file() or not REPORT.is_file():
            self.skipTest('Private stock evidence is local only')
        report=json.loads(REPORT.read_text('utf8'))
        with closing(open_readonly(DB)) as db:
            self.assertEqual(db.execute('select count(*) from source').fetchone()[0],4)
            for s,cat,edition in db.execute('select s,cat,edition from source'):
                counts=report['catalogs'][cat]['editions'][edition]['counts']
                self.assertEqual(counts['assignedFlats']+counts['unboundFlats'],counts['flats'])
                self.assertEqual(counts['resolvedSlotIDs'],19)
                self.assertEqual(db.execute('select count(*) from route where s=? and grp is null',(s,)).fetchone()[0],1)
                self.assertEqual(db.execute("""select count(*) from route r
                    join definition item on item.s=r.s and item.k=r.item and item.family='Items'
                    join definition slot on slot.s=r.s and slot.k=r.slot and slot.kind='AttachmentSlot'
                    where r.s=?""",(s,)).fetchone()[0],counts['equipmentRoutes'])
                hits=db.execute('select entitySlotName,hits from slotCheck where s=? and k=147178870363',(s,)).fetchall()
                self.assertEqual(len(hits),2)
                self.assertTrue(all(name=='turret' and json.loads(v)[0][2]=='turret_neck' for name,v in hits))
