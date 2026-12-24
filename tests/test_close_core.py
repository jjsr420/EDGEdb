"""Small controls for reachability, physical actor joins and masked skin weights."""
from types import SimpleNamespace
from unittest import TestCase

from tools.close_audio import audio_shape
from tools.close_voice import paired
from tools.close_dialogue import scene
from tools.close_origins import source_components
from tools.close_reach import walk,witness
from tools.close_rigs import select,cover
from tools.repair_lipsync import roles


def fields(**rows):
    return SimpleNamespace(fields=lambda i:((f,'',at,0,None,value,None)
                          for at,(f,value) in enumerate(rows.items())))


class StockReaderControls(TestCase):
    def test_immediate_and_shortest(self):
        adj={0:[(1,5),(3,12)],1:[(0,9),(2,-41)],2:[(3,7)]}
        via=walk(adj,{0})
        self.assertIsNone(via[0])
        self.assertNotIn(4,via)
        self.assertEqual(witness(via,2,list('abcd')),[['a','b',5],['b','c',-41]])
        self.assertEqual(witness(via,3,list('abcd')),[['a','d',12]])

    def test_source_cycles(self):
        graph={0:[(1,1)],1:[(2,2)],2:[(1,3)],3:[(4,4),(1,5)],4:[(3,6),(5,7)],
               5:[(5,8)],6:[(6,9)],7:[(8,10)]}
        ordinary,cycles=source_components(graph)
        self.assertEqual(ordinary,{0,7})
        self.assertEqual(cycles,{3:[3,4],4:[3,4],6:[6]})

    def test_no_recursion_limit(self):
        graph={i:[((i+1)%8000,1)] for i in range(8000)}
        roots,cycles=source_components(graph)
        self.assertFalse(roots)
        self.assertEqual(len(cycles[10]),8000)

    def test_player_by_explicit_id(self):
        stub=fields(**{'playerActors[2].actorId.id':'31','playerActors[2].voicetagId.id':'900000001122334455',
                       'playerActors[2].lipsyncAnimSet.id':'0','screenplayStore.lines[1].speaker.id':'31',
                       'screenplayStore.lines[2].speaker.id':'2','screenplayStore.lines[3].itemId.id':'8'})
        self.assertEqual(roles(stub)[0],[(31,'900000001122334455',1,'Player')])
        self.assertEqual([row[-1] for row in scene(stub)],[[('playerActors',2,None,'900000001122334455','0')],[],[]])

    def test_voice_component(self):
        self.assertTrue(paired(r'base\ncpd_mid_40.anims',r'voice\ncpd_mid_40_mq061_f_any.wem'))
        self.assertFalse(paired(r'base\ncpd_mid_4.anims',r'voice\ncpd_mid_40_mq061_f_any.wem'))

    def test_audio_scope(self):
        self.assertEqual(audio_shape(set()),'no primary map')
        self.assertEqual(audio_shape({('a','a')}),'shared')
        self.assertEqual(audio_shape({('a','b')}),'separate')
        self.assertEqual(audio_shape({('a',None)}),'partial')
        self.assertEqual(audio_shape({('a','a'),('a','b')}),'multiple pairs')

    def test_ambiguous_speaker(self):
        stub=fields(**{'actors[0].actorId.id':'0','playerActors[4].actorId.id':'0',
                       'screenplayStore.lines[2].speaker.id':'0'})
        self.assertEqual(len(next(scene(stub))[-1]),2)

    def test_masks_and_high_bits(self):
        chunk=dict(status='indexed',positive=[0],unusual=2,zero=1)
        data=dict(bones=['neck','hand'],parts=[chunk,dict(chunk,positive=[1])])
        self.assertEqual(select(data,1,False)['active'],['neck'])
        self.assertFalse(select(data,None,True)['active'])
        data['parts']=[chunk]*65
        result=select(data,0,False)
        self.assertEqual(result['unknown'],[64])
        self.assertEqual(result['included'],[64])

    def test_scope_branches(self):
        host=dict(branches=[dict(rigs=[1]),dict(rigs=[2])],implicit=False,
                  available=[(None,None,1,None),(None,None,2,None)])
        check=cover([host],{'neck'},{1:{'neck'},2:{'hand'}})
        self.assertEqual(check,[(False,True,[[],['neck']])])
