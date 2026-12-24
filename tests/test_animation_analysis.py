import unittest

from tools.animation_analysis import (
    anim_shape, motion_signature, project_points, rig_role, source_entries, vector_evidence,
)


class AnimationEvidence(unittest.TestCase):
    def test_uses_only_owned_entries(self):
        class Sets:
            objects=[['animAnimSet'],['animAnimSetEntry'],['animAnimation','aim',0,0,123],
                     ['animAnimation','other',0,0,456]]
            handles=[[1,0,'animations[0]',100],[2,1,'animation',109],[3,9,'animation',500]]

            def fields(self,chunk):
                return [['rig','rRef:animRig',321,2,'import','2',2]]
        entries,rig=anim_shape(Sets())
        self.assertEqual(entries,[['aim',2,123,1,109,100]])
        self.assertEqual(rig,[2,321])

    def test_repeated_providers_are_kept(self):
        data=dict(catalogs={'test':dict(sets={'s':[dict(sid=3,ordinal=i,sha='same') for i in (6,7)]})},
                  shapes={'same':[[['name',1,2,3,4,5]],None]})
        self.assertEqual([r['ordinal'] for r in source_entries(data,'test','s','name')],[6,7])
        self.assertEqual(source_entries(data,'test','s','wrong'),[])

    def test_same_motion_different_gate(self):
        row=dict(motion=[[0.0]*8],gatePosition=[0.0]*8,boneOffset=[0.0]*8)
        a,b=motion_signature(row)
        row['gatePosition'][1]=1.0
        c,d=motion_signature(row)
        self.assertEqual(a,c)
        self.assertNotEqual(b,d)

    def test_two_vectors_and_one_omission(self):
        v=dict(smart=[dict(tag=t,pattern=p,pointCount=2) for t,p in ((10,0),(10,0),(6,1))],
               patterns=[[1,2],[1,3]],properties={str(i):dict(id=i,animationName='aim',sourceAnimset=str(int(i>1)))
                                                   for i in (1,2,3)})
        v['properties']['2']['overObstacle']=True
        self.assertEqual(project_points(v),{1:3,2:2,3:1})
        a,b=vector_evidence(v)
        self.assertEqual(a['orderSha256'],b['orderSha256'])
        self.assertEqual(b['differencesFromFirst'],{'overObstacle':1})

    def test_rig_role_keeps_empty_override(self):
        self.assertEqual(rig_role([]),'unlisted')
        self.assertEqual(rig_role([None]),'setOnly')
        self.assertEqual(rig_role([[]]),'overrideOnly')
        self.assertEqual(rig_role([None,['Corpo']]),'both')
