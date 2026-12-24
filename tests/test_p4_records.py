"""Phase 4 directory, inference and gameplay checks using synthetic in-memory records."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgedb import gameplay as api
from tools import p4_labels, p4_records
from tools.selection_equipment import DDL as SOURCE_DDL, extend


def memory(ddl):
    db = sqlite3.connect(':memory:')
    db.row_factory = sqlite3.Row
    db.executescript(ddl)
    return db


class Discovery(unittest.TestCase):
    def test_script_word_boundaries_and_case(self):
        values = b'\0TrackTarget\0_badName\0not.valid\0no space\x0012invalid\0one_2\0'
        source = bytearray(116)
        source[:8] = b'REDS\x0e\0\0\0'
        struct.pack_into('<II',source,32,116,len(values))
        words = p4_labels.labels(bytes(source)+values)
        self.assertTrue({b'TrackTarget',b'trackTarget',b'_badName',b'one_2'} <= words)
        self.assertFalse({b'not.valid',b'no space',b'12invalid'} & words)
        with self.assertRaises(ValueError):
            p4_labels.labels(bytes(source)+values[:-1])

    def test_crc_extension_and_class_screen(self):
        self.assertEqual(extend(api.identifier('NPC.Test'),b'.rank'),api.identifier('NPC.Test.rank'))
        keys = [api.identifier(f'NPC.Test{i}') for i in range(5)]
        pool = {extend(k,b'.rank') for k in keys[:2]} | {extend(keys[-1],b'.single')}
        self.assertEqual(p4_labels.screen(keys,[b'.rank',b'.single'],pool),{'rank':2})

    def test_sparse_suffix_outside_three_sample_owners(self):
        keys=[api.identifier('NPC.'+str(i)) for i in range(5)]
        terms=[b'.bonus',b'.bonus',b'.weight']
        residual={extend(keys[i],b'.bonus') for i in (1,3)}
        residual.add(extend(keys[0],b'.weight'))
        residual.add(extend(keys[1],b'.weight')+(1<<32))
        self.assertEqual(p4_labels.screen(keys,terms,residual),{})
        self.assertEqual(p4_labels.complete_screen({'Actor':keys},terms,residual),{'Actor':{'bonus':2}})
        with self.assertRaises(ValueError):
            p4_labels.complete_screen({'Actor':keys},terms,residual,workers=0)

    def test_typed_candidates_need_repeat_support(self):
        keys = [api.identifier(f'Npc.{i}') for i in range(4)]
        owners = [(k,'Actor') for k in keys]
        unbound = {extend(k,b'.weight'):(g,0,90) for k,g in zip(keys,(5,5,6,7))}
        found,conflicts = p4_records.candidates(owners,unbound,{}, {b'.weight':123})
        self.assertEqual(conflicts,0)
        self.assertEqual(found,{extend(k,b'.weight'):(k,'Actor','weight',5,123) for k in keys[:2]})
        self.assertEqual(p4_records.candidates(owners,unbound,{'Actor':{'weight':2}}, {})[0][extend(keys[0],b'.weight')][-1],None)

    def test_ambiguity_invalidates_support_for_remaining_single_hit(self):
        # Use a deliberately overlapping fixture to exercise ambiguity handling.
        slots = {(1,b'.first'):501,(2,b'.first'):502,(1,b'.second'):503,(2,b'.second'):501}
        with patch.object(p4_records,'extend',side_effect=lambda k,suffix:slots[k,suffix]):
            residual = {k:(1,0,0) for k in slots.values()}
            result,n = p4_records.candidates([(1,'Item'),(2,'Item')],residual,{}, {b'.first':27,b'.second':91})
            self.assertEqual(n,1)
            self.assertEqual(result,{})


class FlatReadback(unittest.TestCase):
    def setUp(self):
        self.db = memory(p4_records.DDL)
        self.src = memory(SOURCE_DDL)
        self.addCleanup(self.src.close)
        self.addCleanup(self.db.close)
        self.key = api.identifier('Npc.One')
        self.other = api.identifier('Npc.Two')
        self.db.executemany('INSERT INTO owner VALUES(?,?,?,?,?,?,?)',[
            (3,self.key,'Character','Npc.One',800,1,1),(3,self.other,'Character','Npc.Two',810,0,0)])
        self.src.executemany('INSERT INTO pool VALUES(?,?,?,?,?,?,?)',[
            (3,1,'array:TweakDBID',1,1,201,257),(3,2,'raRef:CResource',1,1,600,608)])
        self.src.executemany('INSERT INTO datum VALUES(?,?,?,?,?,?)',[
            (3,1,0,201,33,json.dumps(['0',str(self.other),'999',str(self.other)])),
            (3,2,0,600,8,json.dumps('18446744073709551615'))])
        self.refs = extend(self.key,b'.items')
        self.flat = extend(self.key,b'.mesh')
        self.db.executemany('INSERT INTO directory VALUES(?,?,?,?,?,?,?,?)',[
            (3,self.refs,self.key,'items',100,1,0,0),(3,self.flat,self.key,'mesh',90,2,0,1)])
        self.db.execute("INSERT INTO evidence VALUES(3,'Character','mesh',2,5,911)")
        self.db.execute("INSERT INTO provider VALUES(3,'depot:18446744073709551615','example.mesh',2)")
        self.src.execute('INSERT INTO definition VALUES(?,?,?,?,?,?,?,?)',
                         (3,self.key,'Character','Npc.One',800,424,'Actors',json.dumps([['items',self.refs,100,1,0]])))

    def test_record_order_value_offsets_and_repeated_references(self):
        result = api.record(self.db,self.src,3,self.key,0,10)
        asset,refs = result['fields']
        self.assertEqual(result['record']['classHash'],'424')
        self.assertEqual([asset['at'],refs['at']],[90,100])
        self.assertEqual([asset['valueAt'],refs['valueAt']],[600,201])
        self.assertEqual(asset['support'],{'hits':5,'literalAt':911})
        self.assertEqual(asset['method'],'candidate')
        self.assertEqual(asset['value'],'18446744073709551615')
        self.assertEqual(asset['targets'][0]['providers'],2)
        self.assertEqual(asset['targets'][0]['key'],'depot:18446744073709551615')
        self.assertEqual([x['index'] for x in refs['targets']],[1,2,3])
        self.assertEqual(refs['targets'][1],{'id':'999','missing':True,'index':2})
        self.assertEqual([x['id'] for x in refs['targets'] if not x.get('missing')],[str(self.other)]*2)

    def test_incoming_pages_across_schema_candidate_and_unassigned(self):
        self.src.executemany('INSERT INTO reference VALUES(?,?,?,?,?)',
                             [(3,self.key,'items',i,self.other) for i in (1,3)])
        for i in range(2):
            k = 400+i
            owner = self.key if i==0 else None
            self.db.execute('INSERT INTO directory VALUES(?,?,?,?,?,?,?,?)',(3,k,owner,'test',500+i,1,0,i+1))
            self.db.execute('INSERT INTO supplement VALUES(?,?,?,?,?,?)',(3,owner,'test',i,self.other,k))
        result = api.incoming(self.db,self.src,3,self.other,1,2)
        self.assertEqual(result['total'],4)
        self.assertEqual([(r['index'],r['method']) for r in result['incoming']],[(3,'schema'),(0,'candidate')])
        self.assertEqual(result['incoming'][0]['flat'],str(self.refs))
        page = api.incoming(self.db,self.src,3,self.other,3,2)
        self.assertEqual([r['method'] for r in page['incoming']],['unassigned'])

    def test_empty_query_is_preserved_and_nonempty_member_offsets_are_restored(self):
        self.db.executemany('INSERT INTO membership VALUES(?,?,?,?,?,?)',[
            (3,42,'Query.A',700,None,None),(3,91,'Query.B',912,0,self.key),(3,91,'Query.B',920,1,self.other)])
        rows = api.search(self.db,3,'queries','Query.','',5,0)['rows']
        self.assertEqual([(r['at'],r['members']) for r in rows],[(700,0),(900,2)])
        self.assertEqual(api.lookup(self.db,self.src,3,'query','42',0,2,None)['total'],0)
        page = api.lookup(self.db,self.src,3,'query','91',1,2,None)
        self.assertEqual(page['rows'][0]['memberAt'],920)
        self.assertEqual(page['rows'][0]['id'],str(self.other))

    def test_sparse_matches_preserve_unknown_and_mismatched_types_without_promotion(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from tools.p4_sparse import scan,compare
        self.assertEqual(compare('Int32',{'Int32','Float'}),'compatible')
        self.db.execute("INSERT INTO source(s,sha) VALUES(3,'abc')")
        self.src.execute("INSERT INTO source(s,sha) VALUES(3,'abc')")
        self.db.execute("UPDATE directory SET field='other' WHERE method=0")
        for key in (self.key,self.other):
            for name in ('weight','other'):
                k=extend(key,('.'+name).encode())
                self.db.execute('INSERT INTO directory VALUES(?,?,?,?,?,?,?,?)',(3,k,None,None,200,2,0,2))
        with redirect_stdout(StringIO()):
            result=scan(self.db,self.src,3,{'Character':{'weight':2,'other':2}},{},'stock251','ep1')
        self.assertEqual(result['sha'],'abc')
        self.assertEqual(result['counts']['matches'],4)
        self.assertEqual(result['counts']['mismatch'],2)
        self.assertEqual(result['counts']['unseen'],2)
        self.assertEqual(self.db.execute('SELECT count(*) FROM directory WHERE src IS NULL').fetchone()[0],4)
        self.assertTrue(all(r['method']=='candidate' and r['hits']==2 for r in result['matches']))

    def test_unknown_query_does_not_impersonate_an_empty_query(self):
        with self.assertRaises(ValueError):
            api.lookup(self.db,self.src,3,'query','Not.A.Real.Query',0,2,None)

    def test_build_and_edition_are_never_combined(self):
        self.db.execute("INSERT INTO owner VALUES(1,87,'Character','Npc.Two',888,0,0)")
        self.assertEqual(api.search(self.db,3,'records','Npc.Two','Character',1,0)['total'],1)
        self.assertTrue(api.tag(self.db,3,87)['missing'])
        self.assertEqual(api.search(self.db,3,'records','%','Character',1,0)['total'],0)


class Contract(unittest.TestCase):
    def test_no_lossy_or_overlong_ids(self):
        self.assertEqual(api.decimal('18446744073709551615',64),2**64-1)
        for key in ('-2','1.0','1e6',' 2','0x01',str(1<<40)):
            with self.subTest(key=key),self.assertRaises(ValueError):
                api.decimal(key)
        with self.assertRaises(ValueError):
            api.identifier('é'*128)

    def test_strict_scenario(self):
        self.assertEqual(api.inputs('{"equipment":[]}'),{'equipment':[]})
        for q in ('{}{}','[]','null','true','{"x":{"a":0,"a":1}}','{"a":Infinity}','{"a":NaN}',
                  json.dumps({'tags':['a'*32768]})):
            with self.subTest(q=q[:16]),self.assertRaises(ValueError):
                api.inputs(q)

    def test_bad_group_or_page_fails_before_read(self):
        for opts in ({'group':'events'},{'limit':0},{'offset':-1},{'edition':'all'},{'key':'\0'}):
            with self.assertRaises(ValueError):
                api.gameplay(None,'stock25',**opts)

    def test_dispatch_rejects_mixed_script_fingerprints(self):
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            (home/'structures').mkdir()
            snapshot='b'*64
            (home/'stock25.json').write_text(json.dumps(dict(schema=1,snapshot=snapshot)))
            base=home/'structures'
            (base/'current.json').write_text(json.dumps(dict(generation='gen',catalogs={'stock25':{'snapshot':snapshot}})))
            for name,sql in [('p4-records',p4_records.DDL),('selection-equipment',SOURCE_DDL)]:
                with closing(sqlite3.connect(base/(name+'.sqlite'))) as db:
                    db.executescript(sql)
                    db.executemany('INSERT INTO metadata VALUES(?,?)',[('stock25',snapshot),('generation','gen')])
                    db.execute("INSERT INTO source(s,cat,edition,file,sha) VALUES(0,'stock25','ep1','fixture.bin','abc')")
                    if name=='p4-records':
                        db.execute("UPDATE source SET script='def'")
                    db.commit()
            with patch.object(api,'HOME',home),patch('edgedb.p4_scripts.search') as mocked:
                path=api.current(home,'stock25')
                mocked.return_value=dict(sha256='def',rows=[],total=0)
                result=api.gameplay(path,'stock25','symbols',q='NPC',limit=4,offset=8)
                mocked.assert_called_once_with('stock25','NPC',4,8)
                self.assertEqual(result['source']['cache'],'fixture.bin')
                self.assertEqual(result['source']['scriptSha'],'def')
                mocked.return_value=dict(sha256='wrong',rows=[],total=0)
                with self.assertRaises(ValueError):
                    api.gameplay(path,'stock25','symbols')
