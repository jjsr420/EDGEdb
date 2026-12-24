"""Offline reverse path and visibility tests using the real schemas with miniature data."""
import re
import sqlite3
import unittest

from edgedb.texture import changes, path_type, value_name
from tools import impact_join, impact_materials, selection_materials, selection_visibility
from tools.selection_shadow import classify


class VisibilityRules(unittest.TestCase):
    def test_role_matches_complete_tokens(self):
        role=selection_visibility.role
        self.assertEqual(role(None),(None,None))
        self.assertEqual(role('MCF_RenderInScene | MCF_RenderInShadows'),(1,1))
        self.assertEqual(role('MCF_RenderInShadows | Other'),(0,1))
        self.assertEqual(role('MCF_RenderInSceneExtra'),(0,0))
        self.assertEqual(role('MCF_RenderInScene'),(1,0))

    def test_dispositions_require_alignment_and_positive_slots(self):
        d=selection_visibility.disposition
        for args,expected in [
            ((0,'omitted',0,0,0,0,0,0),'disabled'),
            ((1,'multiple providers',2,2,0,0,1,1),'multiple providers'),
            ((1,'exact',0,0,0,0,0,0),'empty look'),
            ((1,'exact',3,1,1,0,1,0),'unaligned'),
            ((1,'exact',2,0,2,0,0,0),'all clear'),
            ((1,'exact',2,0,1,1,0,0),'mask unknown'),
            ((None,'exact',2,1,0,1,1,1),'scene and shadow'),
            ((1,'exact',1,1,0,0,0,1),'shadow only'),
            ((1,'exact',1,1,0,0,1,0),'scene only'),
            ((1,'exact',1,1,0,0,0,0),'other flags')]:
            with self.subTest(expected=expected):
                self.assertEqual(d(*args),expected)

    def test_shadow_geometry_does_not_set_an_owner_default(self):
        for args,expected in [
            ((True,'Always','false'),'hidden owner'),
            ((None,'Never',None),'owner forbids'),
            ((False,'Always','true'),'no shadow chunks'),
            ((None,'Always','true'),'unknown geometry'),
            ((True,'Always',None),'both request'),
            ((True,None,'true'),'owner unspecified')]:
            with self.subTest(expected=expected):
                self.assertEqual(classify(*args),expected)

    def test_texture_evidence_precedence(self):
        self.assertEqual(value_name('values[34].BaseColor.red'),'BaseColor')
        self.assertEqual(value_name('header[5]'),'')
        exact=dict(disabled=False,selection='exact',origin='compiled',mask='set',scene=1,
                   aligned=True,called=True,uncertain=False,indirect=False,shadowed=False)
        for edits,state in [
            ({},'applicable'),(dict(uncertain=True),'possible'),
            (dict(disabled=True,uncertain=True),'excluded'),
            (dict(shadowed=True,indirect=True),'excluded'),
            (dict(aligned=False,mask='clear',scene=0),'possible'),
            (dict(mask='unknown'),'possible'),(dict(scene=None),'possible'),
            (dict(indirect=True),'indirect'),(dict(origin='part'),'possible'),
            (dict(called=False),'possible'),(dict(selection='omitted'),'possible')]:
            self.assertEqual(path_type(**dict(exact,**edits))[0],state)


class ReversePaths(unittest.TestCase):
    """One texture in a base material, inherited by an external mesh material."""

    def setUp(self):
        self.db=db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript(impact_join.DDL)
        for alias,ddl in [('m',impact_materials.DDL),('u',selection_visibility.DDL),('z',selection_materials.DDL)]:
            db.execute(f"ATTACH ':memory:' AS {alias}")
            db.executescript(re.sub('create table ',f'create table {alias}.',ddl,flags=re.I))
        db.executescript("""
        CREATE INDEX fromTemplate ON selection(catalog,k,name);
        CREATE INDEX m.physical ON file(bid,catalog);
        CREATE INDEX m.target ON flow(target,bid);
        CREATE INDEX z.incoming ON arc(cat,b,obj);
        CREATE INDEX u.byMaterial ON piece(bid,owner,mesh,look);
        CREATE INDEX u.candidates ON candidate(cat,bid,mesh,look);

        INSERT INTO z.source VALUES('stock25','depot:7','CBitmapTexture',1,1);
        INSERT INTO m.file VALUES
          ('stock25',1,10,'depot:11','CMaterialInstance',11,'base'),
          ('stock25',1,20,'depot:12','CMaterialInstance',12,'child'),
          ('stock25',1,30,'depot:13','CMesh',13,'mesh'),
          ('stock251',2,41,'depot:11','CMaterialInstance',11,'other-build');
        INSERT INTO m.flow(rowid,bid,owner,field,target,at,embedded) VALUES
          (1,11,0,'values[3].BaseColor','depot:7',103,NULL),
          (2,12,0,'baseMaterial','depot:11',205,NULL),
          (3,13,-500001,'externalMaterials[0]','depot:12',308,NULL);
        INSERT INTO z.arc VALUES ('stock25',11,0,12,0,2,0),('stock25',12,0,13,-500001,3,0);
        INSERT INTO m.look VALUES(13,0,2,'mesh_blue',222);
        INSERT INTO u.flag VALUES(1,'MCF_RenderInScene','near',1,0),(2,'MCF_RenderInShadows','far',0,1);
        INSERT INTO u.piece VALUES(13,0,2,1,-500001,5,1);
        INSERT INTO route(rowid,catalog,sid,ordinal,k,chunk,pid,obj,component,variant,mesh,lookName,mask,origin,at,selection)
          VALUES(9,'stock25',4,43,'depot:14',6,18,7,'box','internal','depot:13','mesh_blue','2','compiled',999,'exact');
        INSERT INTO u.link(rid,cat,pid,obj,ident,enabled) VALUES(9,'stock25',18,7,'18446744073709551614',1);
        INSERT INTO u.candidate VALUES('stock25',13,0,2,9);
        INSERT INTO u.caller VALUES('stock25',4,43,6,'depot:15',5,82,4,'exposed',300);
        INSERT INTO selection(catalog,k,name) VALUES('stock25','depot:15','exposed'),('stock251','depot:15','exposed');
        """)
        self.q=db.execute

    def paths(self,group='applicable',limit=30,**kwargs):
        page=dict(catalog='stock25',key='depot:7',filter=None,sid=None,ordinal=None,chunk=None,offset=0,group=group)
        page.update(kwargs)
        return changes(self.db,page,limit,lambda key:'path/'+key)

    def test_inherited_exposed_variant_scope_and_direction(self):
        row,=self.paths(filter='exposed')
        self.assertEqual(row['label'],'exposed')
        self.assertEqual(row['caller']['at'],300)
        self.assertEqual(row['componentId'],'18446744073709551614')
        self.assertEqual(row['routeId'],9)
        self.assertEqual([s['maskBit'] for s in row['slots']],['set'])
        self.assertEqual([l['offset'] for l in row['layersToTexture']],[308,205,103])
        self.assertEqual([l['target'] for l in row['layersToTexture']],['depot:12','depot:11','depot:7'])
        self.assertEqual([len(l['sources']) for l in row['layersToTexture']],[1,1,1])
        for name in ['internal','mesh_blue','EXPOSED','unrelated']:
            self.assertEqual(self.paths(filter=name),[])
        self.assertEqual(self.paths(catalog='stock251'),[])
        for group in ['possible','excluded','indirect']:
            self.assertEqual(self.paths(group),[])

    def test_competing_parent_and_child_parameter(self):
        self.q('UPDATE z.arc SET ambiguous=1 WHERE ref=2')
        self.assertEqual(self.paths(),[])
        self.assertIn('provider',self.paths('possible')[0]['reason'])
        self.q("INSERT INTO m.atom VALUES(12,0,'Other',240)")
        self.assertEqual(len(self.paths('possible')),1)
        self.q("INSERT INTO m.atom VALUES(12,0,'BaseColor.red',260)")
        self.assertEqual(self.paths('possible'),[])
        self.assertIn('Closer material',self.paths('excluded')[0]['reason'])

    def test_unknown_or_scoped_texture_cannot_be_confirmed(self):
        self.q("INSERT INTO z.contained VALUES('stock25',11,'depot:7',5)")
        self.assertEqual(self.paths(),[])
        self.assertEqual(len(self.paths('possible')),1)
        self.q('DELETE FROM z.contained')
        self.q('UPDATE z.source SET payloads=2')
        self.assertEqual(self.paths(),[])
        self.q('DELETE FROM z.source')
        self.assertEqual(self.paths(),[])
        self.assertEqual(len(self.paths('possible')),1)
        self.q('UPDATE m.flow SET embedded=9 WHERE rowid=1')
        self.assertEqual(self.paths('possible'),[])

    def test_mask_scene_and_disabled_component(self):
        self.q("UPDATE route SET mask='0'")
        self.assertEqual(self.paths(),[])
        self.assertIn('Cleared',self.paths('excluded')[0]['reason'])
        self.q('UPDATE route SET mask=NULL')
        self.assertEqual(self.paths('possible')[0]['slots'][0]['maskBit'],'unknown')
        self.q('UPDATE u.piece SET flag=2')
        self.assertIn('Scene flag',self.paths('excluded')[0]['reason'])
        self.q('UPDATE u.piece SET flag=NULL')
        self.assertIn('correspondence',self.paths('possible')[0]['reason'])
        self.q('UPDATE u.link SET enabled=0')
        self.assertIn('disabled',self.paths('excluded')[0]['reason'])

    def test_missing_or_ambiguous_callers(self):
        self.q("INSERT INTO selection(catalog,k,name) VALUES('stock25','depot:15','exposed')")
        self.assertEqual(self.paths(),[])
        self.assertFalse(self.paths('possible')[0]['caller']['unique'])
        self.q('DELETE FROM u.caller')
        self.assertIsNone(self.paths('possible')[0]['caller'])
        self.assertEqual(self.paths('possible',filter='exposed'),[])

    def test_omitted_choice_and_header_only_reference(self):
        self.q("UPDATE route SET selection='omitted', lookName=NULL")
        self.q("UPDATE u.candidate SET look=NULL")
        self.assertEqual(self.paths(),[])
        self.assertIn('omitted',self.paths('possible')[0]['reason'])
        self.q("UPDATE m.flow SET field='header[7]' WHERE rowid=1")
        self.assertEqual(self.paths('possible'),[])
        self.assertIn('Secondary',self.paths('indirect')[0]['reason'])

    def test_no_route_and_no_material_slot(self):
        self.q('DELETE FROM u.candidate')
        row,=self.paths('indirect')
        self.assertEqual(row['lookName'],'mesh_blue')
        self.assertEqual(self.paths('indirect',filter='exposed'),[])
        self.q('DELETE FROM u.piece')
        row,=self.paths('indirect')
        self.assertEqual(row['slots'],[])
        self.assertEqual([l['offset'] for l in row['layersToTexture']],[308,205,103])
        self.q("INSERT INTO m.atom VALUES(12,0,'BaseColor',253)")
        self.assertEqual(self.paths('indirect'),[])
        self.assertEqual(self.paths('excluded')[0]['slots'],[])

    def test_shadowed_look_without_a_component_is_retained(self):
        self.q("INSERT INTO m.atom VALUES(12,0,'BaseColor',251)")
        self.q('DELETE FROM u.candidate')
        self.assertEqual(self.paths('indirect'),[])
        row,=self.paths('excluded')
        self.assertEqual(row['lookName'],'mesh_blue')
        self.assertIn('Closer',row['reason'])

    def test_page_order_preserves_separate_fields_with_identical_labels(self):
        self.q("INSERT INTO m.flow VALUES(11,0,'values[5].Roughness','depot:7',145,NULL)")
        rows=self.paths(limit=1)
        self.assertEqual([r['label'] for r in rows],['exposed','exposed'])
        self.assertEqual([r['layersToTexture'][-1]['offset'] for r in rows],[103,145])
        self.assertEqual(self.paths(limit=1,offset=1),rows[1:])

    def test_wrong_type_invalid_scope_and_cycles(self):
        with self.assertRaises(ValueError):
            self.paths(chunk=2)
        self.q("UPDATE z.source SET kind='CMesh'")
        with self.assertRaises(ValueError):
            self.paths()
        self.q("UPDATE z.source SET kind='CBitmapTexture'")
        self.q("INSERT INTO m.flow(rowid,bid,owner,field,target,at) VALUES(4,11,0,'baseMaterial','depot:12',108)")
        self.q("INSERT INTO z.arc VALUES('stock25',12,0,11,0,4,0)")
        with self.assertRaisesRegex(ValueError,'Cyclic'):
            self.paths()
