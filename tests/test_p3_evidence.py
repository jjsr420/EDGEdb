"""Synthetic Phase 3 evidence, with no game archives or published indexes."""
from importlib.util import find_spec
import sqlite3
from types import SimpleNamespace
import unittest

from tools import p3_geometry as geometry, p3_contexts as contexts, p3_render as render, p3_rigs as rigs
from edgedb import evidence


def layout(lanes=1):
    slots={0:dict(usage='PS_Position',type='PT_Short4N')}
    for k in range(lanes):
        slots[1+k]=dict(usage='PS_SkinIndices',type='PT_UByte4',usageIndex=k)
        slots[1+lanes+k]=dict(usage='PS_SkinWeights',type='PT_UByte4N',usageIndex=k)
    return dict(layout=slots,numVertices=1,stride=8+8*lanes)


def field(name,value,typ='Int32',kind='scalar',index=None):
    return name,typ,12,4,kind,value,index


@unittest.skipUnless(find_spec('numpy'),'Optional NumPy reader is unavailable')
class Weights(unittest.TestCase):
    def test_two_groups_padding_and_positive_lanes(self):
        info=dict(layout(2),byteOffset=3,stride=26,numVertices=2)
        v=bytes(8)+bytes([3,255,1,0,4,0,0,0,100,0,1,0,154,0,0,0])+bytes(2)
        part=geometry.skin(bytes(3)+v+v,info,5)
        self.assertEqual(part['positive'],[1,3,4])
        self.assertEqual(part['lanes'],8)
        self.assertEqual(rigs.weight_state(part),'checked')
        invalid=geometry.skin(bytes(3)+v+v,info,4)
        self.assertEqual(invalid['badIndices'],1)
        self.assertEqual(rigs.weight_state(invalid),'out of range')

    def test_spans_and_layout(self):
        for changes,status in [
            (dict(byteOffset=-1),'invalid span'),(dict(byteOffset=1),'invalid span'),
            (dict(stride=15),'invalid span'),(dict(numVertices=-1),'invalid span'),
            (dict(numVertices=0),'empty'),(dict(layout={}),'static')]:
            with self.subTest(changes=changes):
                self.assertEqual(geometry.skin(bytes(16),dict(layout(),**changes),2)['status'],status)
        for k,changes in [(0,dict(type='unexpected')),(1,dict(usageIndex=1)),(2,dict(streamIndex=1))]:
            info=layout()
            info['layout'][k].update(changes)
            self.assertEqual(geometry.skin(bytes(16),info,2)['status'],'unknown layout')
        info=layout()
        info['layout'][1],info['layout'][2]=info['layout'][2],info['layout'][1]
        self.assertEqual(geometry.skin(bytes(16),info,2)['status'],'unknown layout')

    def test_weights_and_mesh_totals(self):
        p=geometry.skin(bytes(16),layout(),2)
        self.assertEqual(rigs.weight_state(p),'weight sum exception')
        p.update(zeroWeight=0,minSum=251,maxSum=259,positive=[1],numVertices=2)
        self.assertEqual(rigs.weight_state(p),'checked')
        self.assertEqual(rigs.weight_state(dict(p,maxSum=260)),'weight sum exception')
        self.assertEqual(rigs.weight_state(dict(p,minSum=250)),'weight sum exception')
        data=dict(names=['A','B'],matrices=[[None]],parts=[p,dict(status='static',numVertices=5)])
        facts,used,valid=rigs.mesh_stats(data)
        self.assertEqual((used,valid,facts['vertices'],facts['weightedVertices']),([1],True,7,2))
        self.assertEqual((facts['incompleteMatrices'],facts['unequalMatrixCount']),(1,1))
        data['parts'].append(dict(p,status='invalid span'))
        self.assertFalse(rigs.mesh_stats(data)[2])
        self.assertFalse(rigs.mesh_stats(dict(data,parts=[]))[2])


class RigHierarchy(unittest.TestCase):
    def test_alias_key_is_not_an_identity(self):
        names=['Arm.L','arm_l','ARM-L']
        self.assertEqual(len({rigs.alias_key(v) for v in names}),1)
        self.assertEqual(len(set(names)),3)
        self.assertNotEqual(rigs.alias_key('arm_L2'),rigs.alias_key('arm_L'))
        self.assertNotEqual(rigs.alias_key('arm.L'),rigs.alias_key('arm.R'))

    def test_translation_uses_row_vectors(self):
        row=[0,1,0,0,-1,0,0,0,0,0,1,0,3,-2,-4,1]
        self.assertEqual(rigs.position_error(row,[2,3,4]),0)
        self.assertEqual(rigs.position_error(row,[2,3,6]),2)

    def test_rig_depth_retarget_and_display(self):
        def rig(parents):
            rows=[]
            for j,parent in enumerate(parents):
                rows.extend([field(f'boneNames[{j}]',f'joint{j}'),field(f'boneParentIndexes[{j}]',parent),
                             field(f'boneTransforms[{j}].Translation','1,2,3')])
            rows.extend([field('aPoseMS[2].Translation.X','4','Float'),field('retargetRig',None,'rRef','import',1)])
            return geometry.read_rig(SimpleNamespace(fields=lambda ch:rows),0,{1:'depot:21'})
        data=rig([-1,0,1])
        self.assertEqual(data['depth'],2)
        records=list(evidence.bones(evidence.unpack(geometry.pack(data))))
        self.assertIsNone(records[0]['parentName'])
        self.assertEqual(records[2]['parentName'],'joint1')
        self.assertEqual(records[2]['transform']['Translation'],[1,2,3])
        self.assertEqual(records[2]['retargets'],[['retargetRig','depot:21',12]])
        self.assertEqual(records[2]['model'],{'aPoseMS.Translation.X':4})
        for parents in [[1,0],[-1,2],[-2],[0]]:
            with self.assertRaisesRegex(ValueError,'Invalid rig parent'):
                rig(parents)


class ComponentContexts(unittest.TestCase):
    def test_hosts_must_be_unanimous(self):
        def answer(*names):
            return dict(rows=[dict(bone=v) for v in names])
        a,b,empty=answer('hand'),answer('head'),answer()
        for hosts,state,bone in [
            ([], 'no linked host', None),([empty],'no named slot',None),
            ([a,a],'shared host bone','hand'),([answer(None)],'slot without bone',None),
            ([answer('hand','hand'),a],'multiple slots',None),
            ([a,b],'different bones',None),([a,empty],'some hosts only',None)]:
            with self.subTest(state=state):
                self.assertEqual(contexts.slot_state(hosts),(state,bone))
                self.assertEqual(contexts.slot_state(hosts[::-1]),(state,bone))

    def test_component_id_and_observed_change(self):
        part=[(1,'sleeve','123','Mesh','blue','3')]
        app=[(11,'renamed','123','Mesh','red','0')]
        match=contexts.match_override
        state,rows=match(part,app,'old','red','0')
        self.assertEqual(state,'unique changed identity')
        self.assertEqual(rows[0]['compiledName'],'renamed')
        self.assertEqual(match(part,app,'sleeve',None,'0')[0],'named and verified change')
        self.assertEqual(match(part,app,'sleeve','red','1')[0],'named with different output')
        self.assertEqual(match(part,part,'sleeve','blue',None)[0],'named and same value')
        self.assertEqual(match(part,app,'sleeve',None,None)[0],'named only')
        self.assertEqual(match(part,app*2,None,'red',None),('unresolved',[]))
        self.assertEqual(match(part*2,app,None,'red',None),('unresolved',[]))
        self.assertEqual(match(part,[(1,'sleeve','123','Other','red','0')],None,'red',None),('unresolved',[]))
        for ident in ['0',None]:
            p=[(1,'sleeve',ident,'Mesh','blue','3')]
            self.assertEqual(match(p,p,None,'blue',None),('unresolved',[]))

    def test_distinct_candidates_do_not_select_a_winner(self):
        part=[(j,'sleeve',str(j),'Mesh','blue','3') for j in (1,2)]
        app=[(j,'renamed',str(j),'Mesh','red','0') for j in (2,1)]
        for target in ('sleeve',None,'obsolete'):
            state,rows=contexts.match_override(part,app,target,'red',None)
            self.assertEqual(state,'several changed identities')
            self.assertEqual({r['id'] for r in rows},{'1','2'})


class RenderEvidence(unittest.TestCase):
    def test_appearance_order_and_omitted_names(self):
        unnamed=(2,None,('a','b'))
        named=(1,'named',('b','a'))
        for rows,state in [
            ([], 'no recorded look'),([unnamed],'sole unnamed'),([(2,'',())],'sole unnamed'),
            ([named],'sole named'),([named,unnamed],'one unnamed among alternatives'),
            ([unnamed,(3,'alt',('a','b'))],'same slot sequence'),
            ([named,(3,'alt',('a','b'))],'other alternatives')]:
            self.assertEqual(render.classify(rows),state)
            self.assertEqual(render.classify(rows[::-1]),state)

    def test_parameter_presence_and_array_order(self):
        a={'x':[1,2],'unchanged':'same'}
        b={'x':[2,1],'new':0,'unchanged':'same'}
        self.assertEqual(render.delta([a,b]),['new','x'])
        self.assertEqual(render.delta([b,a]),['new','x'])
        self.assertEqual(render.delta([]),[])

    def test_pass_grouping_and_offsets(self):
        rows=[['techniques[2].passes[0].mode',1,12],['other',0,1],
              ['techniques[3].passes[0].mode',2,21],
              ['techniques[2].passes[0].stagePassNameRegular','first',31]]
        passes=list(evidence.passes(rows))
        self.assertEqual([r['label'] for r in passes],['first','Unspecified stage'])
        self.assertEqual(passes[0]['offsets'],{'mode':12,'stagePassNameRegular':31})
        self.assertEqual(render.pass_info(rows),[{k:v for k,v in r.items() if k in ('technique','index','values')} for r in passes])


class PageEvidence(unittest.TestCase):
    """Use tiny attached in-memory databases to exercise the actual SQL joins."""

    def setUp(self):
        self.db=db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        for schema in ('x','g','m','s','v'):
            db.execute(f"ATTACH ':memory:' AS {schema}")
        db.executescript("""
        CREATE TABLE metadata(key,value);
        INSERT INTO metadata VALUES('stock25','pin'),('generation','abc');
        CREATE TABLE package(catalog,k,sid,ordinal,chunk,pid);
        CREATE INDEX pk ON package(catalog,pid);
        INSERT INTO package VALUES('stock25','depot:9',2,17,1,8),('stock25','depot:9',1,15,1,8);
        CREATE TABLE m.file(catalog,k,sid,ordinal,bid);
        CREATE INDEX m.byKey ON file(catalog,k);
        INSERT INTO m.file VALUES('stock251','depot:7',1,2,3),('stock25','depot:7',2,3,3),('stock25','depot:7',1,2,3);
        CREATE TABLE g.objects(bid,obj,kind,data);
        CREATE TABLE m.part(bid,look,seq);
        CREATE TABLE v.layout(bid,obj,info);
        CREATE TABLE v.parents(cat,k,data);
        CREATE TABLE s.skin(rid,cat,pid,obj,bid,meshObj,prior,bind,state,bones,active,directGap,linkedGap,declaredGap,contexts,evidence);
        """)
        # Reuse the source schema so changes to the published column names break the test.
        db.executescript(contexts.DDL.replace('create table ','create table x.'))
        self.page=dict(catalog='stock25',key='depot:7',filter=None,sid=None,ordinal=None,chunk=None,offset=0)

    def test_wrong_build_rejected(self):
        contexts.check_db(self.db,'stock25','pin','abc')
        for args in [('stock251','pin','abc'),('stock25','old','abc'),('stock25','pin','old')]:
            with self.assertRaisesRegex(ValueError,'Stale'):
                contexts.check_db(self.db,*args)

    def test_parts_keep_the_physical_source(self):
        blob=geometry.pack({'components':[]})
        self.db.executemany('INSERT INTO x.part VALUES(?,?,?,?,?,?,?,?,?,?)',[
            (cat,1,2,'depot:7',4,'depot:9',8,at,'no shared ID',blob)
            for cat,at in [('stock251',1),('stock25',13),('stock25',9)]])
        page=dict(self.page,group='parts',sid=1,ordinal=2,chunk=4,filter='depot:9')
        page['rows']=evidence.extra_rows(self.db,page,1)
        self.assertEqual([r['at'] for r in page['rows']],[9,13])
        evidence.augment(self.db,page,lambda k:'resolved '+k,{'x'})
        row=page['rows'][0]
        self.assertEqual(row['label'],'resolved depot:9')
        self.assertEqual(row['partSource']['copies'],2)
        self.assertEqual(row['partSource']['ordinal'],15)
        self.assertNotIn('detail',row)
        self.assertEqual(evidence.extra_rows(self.db,dict(page,filter='other'),5),[])

    def test_filter_before_offset_and_case_sensitive_names(self):
        bones=dict(names=['Root','knee'],parents=[-1,0],transforms=[{},{}],model={},retarget=[])
        self.db.execute("INSERT INTO g.objects VALUES(3,0,'animRig',?)",(geometry.pack(bones),))
        page=dict(self.page,group='bones',chunk=0)
        self.assertEqual([v['label'] for v in evidence.extra_rows(self.db,page,1)],['Root','knee'])
        self.assertEqual(evidence.extra_rows(self.db,dict(page,filter='root'),10),[])
        hits=evidence.extra_rows(self.db,dict(page,filter='knee',offset=1),2)
        self.assertEqual([(r['sid'],r['parentName']) for r in hits],[(2,'Root')])

    def test_attachment_answers_keep_all_context_counts(self):
        answers=[dict(rows=[dict(package=8,bone='hand')]) for _ in range(10)]
        self.db.execute("INSERT INTO x.slot VALUES('stock25',7,2,NULL,'anchor','hand','unresolved binding','shared host bone','hand',?)",
                        (geometry.pack(answers),))
        row=dict(pid=7,obj=2,at=None,bind='anchor',slot='hand',status='unresolved binding')
        page=dict(self.page,group='attachments',rows=[row])
        evidence.augment(self.db,page,str,{'x'})
        result=row['hostEvidence']
        self.assertEqual((len(result['examples']),result['contexts']),(8,10))
        self.assertEqual(result['examples'][0]['rows'][0]['source']['copies'],2)
        with self.assertRaisesRegex(ValueError,'Attachment evidence'):
            evidence.augment(self.db,dict(page,catalog='stock251'),str,{'x'})

    def test_exact_route_match_keeps_alias_candidates_separate(self):
        row=dict(pid=4,obj=6,routeId=2,meshBid=3,meshObj=0,boneStatus='missing names')
        page=dict(self.page,group='skinning',rows=[row])
        record=dict(providers=['depot:12'],aliasCandidates={'Arm_L':['arm.L','arm-l']},remainingNames=['Arm_L'])
        self.db.execute("""INSERT INTO s.skin VALUES(2,'stock25',4,6,3,0,'missing names','rig',
            'remaining weighted names',3,2,1,1,1,0,?)""",(geometry.pack(record),))
        evidence.augment(self.db,page,str,{'s'})
        self.assertEqual(row['skinEvidence']['providerNames'],['depot:12'])
        self.assertEqual(row['skinEvidence']['linkedGap'],1)
        self.assertEqual(row['skinEvidence']['remainingNames'],['Arm_L'])
        row['meshObj']=1
        with self.assertRaisesRegex(ValueError,'Skin evidence'):
            evidence.augment(self.db,page,str,{'s'})

    def test_render_order_needs_consecutive_slot_indices(self):
        self.db.execute("INSERT INTO v.layout VALUES(3,0,?)",(geometry.pack([['first','high'],['second','low']]),))
        self.db.executescript("INSERT INTO m.part VALUES(3,4,1),(3,4,0),(3,5,0),(3,5,2);")
        rows=[dict(bid=3,meshObj=0,chunk=look,seq=1) for look in [4,5]]
        evidence.augment(self.db,dict(self.page,group='materials',rows=rows),str,{'v'})
        self.assertEqual((rows[0]['renderMask'],rows[0]['lodMask']),('second','low'))
        self.assertFalse(rows[1]['renderLayout']['ordinalMatch'])
        self.assertNotIn('renderMask',rows[1])

