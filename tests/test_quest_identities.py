"""Synthetic invariants for the placement identity investigation."""
from hashlib import sha256
from unittest import TestCase
from tools.quest_identities import alias, classify, descriptor_map, generated_candidates, node_ref_hash, recover

class QuestIdentities(TestCase):
    def test_evidence_priority(self):
        row=dict(sameOwner=0,sourceCount=0,cookedSlots=1,uses=2)
        self.assertEqual(classify(row),'placement only')
        row['cookedSlots']=2
        self.assertEqual(classify(row),'cooked only')
        row['sourceCount']=1
        self.assertEqual(classify(row),'other node')
        row['sameOwner']=1
        self.assertEqual(classify(row),'same owner')

    def test_preview_recovery(self):
        for raw,marker in [(b'abc',b'\x83'),('abc'.encode('utf-16-le'),b'\x03')]:
            preview='sha256 '+sha256(raw).hexdigest()
            self.assertEqual(recover(b'pad'+marker+raw,3,preview),'abc')
            with self.assertRaises(ValueError):
                recover(marker+raw[:-1],0,preview)
            with self.assertRaises(ValueError):
                recover(marker+raw,0,'wrong digest')

    def test_alias_invariant(self):
        self.assertEqual(alias('$/zone/#abc;alternative/location/#def'),{'#abc','#def'})
        self.assertEqual(node_ref_hash('$/zone/#abc;alternative/location/#def'),node_ref_hash('$/zone/abc/location/def'))

    def test_distinct_hypotheses(self):
        paths=list(generated_candidates(17))
        self.assertEqual(len(set(paths)),8)
        self.assertTrue(any('quest_0000000000000011.streamingsector' in p for p in paths))

    def test_ambiguity_is_explicit(self):
        source={'1/2':dict(key='depot:2',sid=1,ordinal=2)}
        entry=dict(category='Quest',variants={},questPrefabNodeRef='$/zone/#a',sid=1,ordinal=3,key='depot:4',index=1,offset=2)
        graph=dict(aliases={'#a':[dict(value='#a',path='phasePrefabs[0].prefabNodeRef'),
                                   dict(value='#a',path='other'),
                                   dict(value='$/zone/#a',path='phasePrefabs[1].prefabNodeRef')]},
                   blocks={'depot:2':[entry]})
        result=descriptor_map(source,graph)['1/2']
        self.assertEqual(len(result['questFields']),1)
        graph['blocks']['depot:2'].append(dict(entry,questPrefabNodeRef='$/zone/#b'))
        with self.assertRaises(ValueError):
            descriptor_map(source,graph)
