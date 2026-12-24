"""Synthetic, archive-independent checks for per-host rig selection."""
import unittest
from tools.selection_rigs import assess,verdict,component_graph


def node(p,o,n='root',rig=None,kind='entAnimatedComponent',**values):
    return dict(pid=p,obj=o,name=n,rig=rig,kind=kind,**values)


def build(nodes,sets=None,edges=(),bind='root'):
    groups={}
    rigs=[]
    for x in nodes:
        groups.setdefault((x['pid'],x['name']),[]).append(x)
        if x['rig']:
            rigs.append((x['pid'],x['name'],x['rig'],x['obj']))
    return component_graph(1,bind,dict(definition=1,root=2,edges=edges,available=rigs),groups,sets or {})


class TestHostRig(unittest.TestCase):
    def test_distinct_instances_are_not_combined(self):
        x=build([node(1,1,rig='a'),node(2,1,rig='b')])
        self.assertEqual(x['matches'],2)
        self.assertEqual([b['rigs'] for b in x['branches']],[['a'],['b']])
        answer=assess(x,lambda keys:dict(full='a' in keys))
        self.assertEqual(verdict([answer],True),'ambiguous only')
        self.assertEqual(verdict([answer],False),'unverified weights')

    def test_named_edge_needs_unique_destination(self):
        a=node(1,1,rig='a')
        b=node(2,1,'aux',rig='b')
        edges=[[[1,1],[2,1],'controlBinding']]
        self.assertEqual(build([a,b],edges=edges)['branches'][0]['rigs'],['a','b'])
        result=build([a,b,node(1,3,'aux')],edges=edges)
        self.assertEqual(result['branches'][0]['rigs'],['a'])
        self.assertEqual(len(result['collisions']),1)

    def test_unnamed_external_is_a_candidate_only(self):
        a=node(1,3,None,kind='entExternalComponent',externalComponentName=['root',15])
        v=build([a,node(2,2,rig='r')],bind='Component')
        self.assertEqual(v['implicit'],1)
        r=assess(v,lambda keys:dict(full='r' in keys))
        self.assertTrue(r['possible'])
        self.assertFalse(r['covered'])

    def test_external_cycle_stops(self):
        a=node(1,3,'root',kind='entExternalComponent',externalComponentName=['base',7])
        b=node(2,3,'base',kind='entExternalComponent',externalComponentName=['root',8])
        self.assertEqual(build([a,b])['branches'][0]['method'],'external cycle')

    def test_instanced_animation_and_independent_hosts(self):
        a=node(1,2,kind='entInstancedAnimationComponent',animations=['anim',45])
        good=build([a],{'anim':[dict(refs=[dict(rig='R')])]})
        bad=build([a],{'anim':[]})
        coverage=[assess(v,lambda keys:dict(full='R' in keys)) for v in (good,bad)]
        self.assertEqual(verdict(coverage,True),'some hosts')
        self.assertEqual(verdict(coverage[:1],True),'all hosts')
        self.assertEqual(verdict(coverage[1:],True),'no rig link')
