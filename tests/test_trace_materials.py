from collections import Counter
import json
from struct import pack
import unittest

from tools.trace_materials import REPORT,indices,route_state


class MaterialTraces(unittest.TestCase):
    def test_first_span_and_explicit_offset(self):
        data=pack('<8H',3,2,1,0,1,1,3,0)
        part=dict(numIndices=3,numVertices=4)
        desc=dict(pe='IBCT_IndexUShort')
        self.assertEqual(indices(data,0,16,desc,part,0,6)['origin'],'first span')
        self.assertEqual(indices(data,0,16,desc,part,0,8)['origin'],'first span with alignment')
        span=indices(data,0,16,dict(desc,teOffset='8'),part,1,8)
        self.assertEqual((span['at'],span['origin'],span['triangles'],span['distinctIndexTriples']),(8,'explicit',1,0))
        self.assertEqual(indices(pack('<3I',0,1,2),0,12,dict(pe='IBCT_IndexUInt'),part,0,12)['maxIndex'],2)

    def test_invalid_indices(self):
        data=pack('<4H',0,1,3,0)
        desc=dict(pe='IBCT_IndexUShort')
        part=dict(numIndices=3,numVertices=4)
        for d,p,i,stop in [(desc,part,1,8),(desc,part,0,7),(dict(desc,teOffset=1),part,0,8),
                          (dict(desc,teOffset=4),part,1,8),(desc,dict(part,numVertices=3),0,6),
                          (desc,dict(part,numIndices=2),0,4)]:
            with self.assertRaises(ValueError):
                indices(data,0,8,d,p,i,stop)

    def test_selectors_preserve_absence(self):
        self.assertEqual(route_state('exact',1,{1},{1,2}),'selected')
        self.assertEqual(route_state('exact',2,{1},{1,2}),'other')
        self.assertEqual(route_state('omitted',None,{1},{1,2}),'subset')
        self.assertEqual(route_state('omitted',None,{1},{1}),'every look')
        self.assertEqual(route_state('omitted',None,set(),set()),'none')
        self.assertEqual(route_state('multiple providers',1,{1},{1}),'ambiguous')
        with self.assertRaises(ValueError):route_state('exact',7,{1},{1})

    @unittest.skipUnless(REPORT.is_file(), 'Requires planning/trace-materials.json')
    def test_both_catalogs(self):
        report=json.loads(REPORT.read_bytes())
        self.assertEqual(set(report['catalogs']),{'stock25','stock251'})
        for cat,d in report['catalogs'].items():
            rows=d['uses']
            self.assertEqual(Counter(r['state'] for r in rows),
                             Counter(assigned=449,particle=3,standalone=7,unselected=16,unresolved=2))
            traced={r['parent'] for r in rows if r['state'] in ('assigned','particle')}
            self.assertEqual((len(d['parentStates']),len(traced)),(135,128))
            slots=[s for x in rows for s in x.get('slots',[])]
            self.assertEqual(Counter(s['nameState'] for s in slots),Counter(matched=116,different=2,omitted=652))
            self.assertTrue(all(0<s['span']['distinctIndexTriples']==s['span']['triangles']
                                and s['span']['maxIndex']<s['span']['vertices'] for s in slots))
            picked=[r for x in rows for r in x.get('routes',[]) if r['state']=='selected']
            self.assertEqual({r['compiled']['appearance'] for r in picked},{'yellow','bartender'})
            self.assertTrue(all(r['bits']==['unknown'] and r['enabled'] is None for r in picked))
            effects=[x['effect'] for x in rows if x['state']=='particle']
            expected=[3295] if cat=='stock25' else [3354]
            self.assertTrue(all(e['sectors'][0]['records']==expected for e in effects))
            self.assertEqual(len({e['chain'][0]['owner'] for e in effects}),3)
            self.assertTrue(all(not x['unresolved'] and not x['slots'] and x['checkedSlots']>0
                                for x in rows if x['state']=='unselected'))
