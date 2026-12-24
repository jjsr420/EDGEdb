"""Isolated Phase 4 controls. All game evidence in this file is synthetic."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from edgedb import gameplay, p4_closure
from edgedb.p4_chain import evaluate_control
from tools.p4_exclusions import partition
from tools.p4_exit import item_trials
from tools.p4_resolution import rank,compare
from tools.p4_spellings import infer,twid


class ExclusionProofs(unittest.TestCase):
    def test_sorted_removals_and_no_change(self):
        self.assertEqual(partition([9,5,1,4],[4,5],{'receiver':'NPC'}),[1,9])
        self.assertEqual(partition([9,1],[1,9],None),[])
        self.assertEqual(partition([],[],None),[])
        self.assertEqual(partition([2,1],[],True),[1,2])

    def test_foreign_duplicate_and_unexplained_targets(self):
        for before,kept,proof in [([1,1],[1],True),([1],[1,1],True),([1],[2],True),
                                  ([1,2],[1],{}),([1],[],None),([],[1],True)]:
            with self.subTest(before=before,kept=kept), self.assertRaises(ValueError):
                partition(before,kept,proof)


class RecordEvidence(unittest.TestCase):
    def test_typed_overlap_precedes_shape_size_and_peer_support(self):
        a,b=('name',1),('rate',2)
        profiles={'Short':{a},'WrongPool':{('name',3),('rate',4)},'Wide':{a,b,('tag',5),('flag',6)}}
        self.assertEqual(rank({a,b},profiles,Counter(Short=100)),
                         [dict(kind='Wide',shared=2,possible=4,peerLinks=0)])
        self.assertEqual(rank({('name',42)},profiles,Counter()),[])
        self.assertEqual(rank(set(),profiles,Counter()),[])

    def test_symmetric_difference_and_equal_shapes_preserve_ties(self):
        a,b=('type',1),('rate',2)
        profiles={'Z':{a,b},'A':{a,b},'Extra':{a,b,('nested',3)}}
        hits=rank({a,b},profiles,Counter(Z=1,Extra=99,A=5))
        self.assertEqual([x['kind'] for x in hits],['A','Z'])
        self.assertEqual([x['peerLinks'] for x in hits],[5,1])

    def test_compare_both_editions_without_merging_fields(self):
        left={'b':('Bool','false'),'a':('Int32','1'),'x':('Float','1'),'f':('String','A')}
        right={'g':('String','A'),'b':('Bool','true'),'x':('Int32','1'),'a':('Int32','1')}
        self.assertEqual(compare(left,right),dict(equal=1,different=['b','x'],onlyLeft=['f'],onlyRight=['g']))
        self.assertEqual(compare(right,left),dict(equal=1,different=['b','x'],onlyLeft=['g'],onlyRight=['f']))
        self.assertEqual(compare({},{}),dict(equal=0,different=[],onlyLeft=[],onlyRight=[]))
        self.assertEqual(compare({'unset':None},{}),dict(equal=0,different=[],onlyLeft=['unset'],onlyRight=[]))
        self.assertEqual(compare({'unset':None},{'unset':None})['equal'],1)

    def test_exact_literals_outweigh_reconstructed_names(self):
        name='Items.Boost_inline7'
        other='Items.Sample'
        matches=infer({'Items.Boost'},{twid(name),twid(other)},[(name,42,500),('Items.Boost_inline8',43,510)],
                      [(name,1,70),(other,2,71)])
        self.assertEqual(set(matches),{twid(name),twid(other)})
        self.assertEqual(matches[twid(name)],{name:dict(rule='compiled literal',source=dict(symbol=42,at=500))})
        self.assertEqual(matches[twid(other)][other],dict(rule='alternate dictionary section',source=dict(space=2,at=71)))

    def test_full_name_family_bounds_and_descendants(self):
        owners={'Items.Boost','Vehicle.Car','Character.Actor','Items.KurtKnife'}
        cases={
            'Items.Boost_inline63':'inline ordinal',
            'Vehicle.Car_inline255':'inline ordinal',
            'Character.mq062_Actor':'quest prefix',
            'Items.BoarCarver':'weapon sibling',
            'Items.BoarCarver_inline2':'proposed parent and ordinal',
        }
        excluded=['Items.Boost_inline64','Vehicle.Car_inline256','Items.Boost_inline62_inline2','Items.Other_inline63']
        matches=infer(owners,{twid(n) for n in [*cases,*excluded]})
        self.assertEqual(set(matches),{twid(n) for n in cases})
        for name,why in cases.items():
            self.assertEqual(matches[twid(name)][name]['rule'],why)
        self.assertFalse(infer(owners,{twid('Items.BoarCarver_inline2')}))

    def test_competing_spellings_are_not_arbitrarily_reduced(self):
        # Inject an identifier collision so the test does not depend on a specific dictionary.
        with patch('tools.p4_spellings.twid',side_effect=lambda name:77 if name in ('A','B') else 1):
            matches=infer(set(),{77},[('B',10,1),('A',11,2)])
        self.assertEqual(set(matches[77]),{'A','B'})


class ItemProofs(unittest.TestCase):
    def setUp(self):
        self.control={
            'equipment':dict(id='111',name='Items.Boost',flat='378',at=144,field='OnEquip',idx=0),
            'statusEffects':dict(id='222',name='Buff.Active',flat='836',at=922,field='statusEffect',owner='333')}
        self.flats={
            '378':dict(flat='378',owner='111',at=144,field='OnEquip',value=['444'],type='array:TweakDBID'),
            '836':dict(flat='836',owner='333',at=922,field='statusEffect',value='222',type='TweakDBID')}
        present=dict(equipment=['Items.Boost'],statusEffects=['Buff.Active'])
        steps=[dict(id='111',field='OnEquip',flat='378',at=144,idx=0,to='444',value='444',role='Equip package'),
               dict(id='333',field='statusEffect',flat='836',at=922,idx=None,to='222',value='222',role='Required buff')]
        steps.extend(dict(field=f) for f in ('statType','value','effectors','prereqRecord','VFX','name'))
        self.example=dict(steps=steps,item=dict(id='111',name='Items.Boost'),visual=dict(candidates=['vfx']),
                          calls=[dict(at=501)],modifiers=[['a']],scenarios=[evaluate_control(deepcopy(self.control),present)])
        self.calls=Counter()

    def read(self,group,**kw):
        self.calls[group]+=1
        if group=='chain':
            return evaluate_control(deepcopy(self.control),json.loads(kw['scenario']))
        self.assertEqual(group,'flat')
        return dict(fields=[deepcopy(self.flats[kw['key']])])

    def test_nine_explicit_scenarios_and_proof_replay(self):
        trials=item_trials(self.example,self.read)
        self.assertEqual(len(trials),9)
        self.assertEqual(self.calls,Counter(chain=9,flat=18))
        observed={}
        for row in trials:
            scenario=row['scenario']
            pair=tuple(None if k not in scenario else bool(scenario[k]) for k in ('equipment','statusEffects'))
            observed[pair]=row['result']
            self.assertEqual({gate['input'] for gate in row['gates']},set(self.control))
            self.assertTrue(row['reason'])
        self.assertEqual(observed,{
            (True,True):'true',(True,False):'false',(True,None):'unknown',
            (False,True):'false',(False,False):'false',(False,None):'false',
            (None,True):'unknown',(None,False):'false',(None,None):'unknown'})

    def test_incomplete_or_replaced_control(self):
        bad=deepcopy(self.example)
        bad['steps'].pop()
        with self.assertRaises(ValueError):item_trials(bad,self.read)
        for key in ('calls','modifiers'):
            with self.subTest(key=key),self.assertRaises(ValueError):
                item_trials(dict(self.example,**{key:[]}),self.read)
        with self.assertRaises(ValueError):item_trials(dict(self.example,visual=dict(candidates=[])),self.read)
        self.example['scenarios'][0]['scenario']['equipment']=['Items.Other']
        with self.assertRaises(ValueError):item_trials(self.example,self.read)
        self.assertFalse(self.calls)

    def test_gates_and_combination_require_matching_results_and_reasons(self):
        changes=[lambda row:row.update(result='false'),lambda row:row.update(reason=''),
                 lambda row:row['gates'].pop(),lambda row:row['gates'][1].update(result='unknown'),
                 lambda row:row['gates'][0].update(reason='')]
        for change in changes:
            def tampered(group, change=change, **kw):
                row=self.read(group,**kw)
                if group=='chain':change(row)
                return row
            with self.subTest(change=change),self.assertRaises(ValueError):
                item_trials(self.example,tampered)

    def test_wrong_owner_offset_field_or_referenced_status(self):
        for key,patches in [('378',dict(at=145)),('378',dict(owner='777')),('836',dict(field='other')),
                            ('836',dict(owner='444')),('836',dict(value='999'))]:
            with self.subTest(key=key,patches=patches),patch.dict(self.flats[key],patches),self.assertRaises(ValueError):
                item_trials(self.example,self.read)


    def test_duplicate_or_substituted_gate_is_not_two_proofs(self):
        for change in ('duplicate','substitute','different input'):
            def tampered(group, change=change, **kw):
                row=self.read(group,**kw)
                if group=='chain':
                    gates=row['gates']
                    if change=='duplicate':
                        gates[1]=deepcopy(gates[0])
                    elif change=='substitute':
                        gates[1]['evidence']=deepcopy(gates[0]['evidence'])
                    else:
                        gates[1]['input']='effects'
                return row
            with self.subTest(change=change),self.assertRaises(ValueError):
                item_trials(self.example,tampered)

    def test_fabricated_package_flat_key_and_ordinal(self):
        for patches in [dict(value=['999','444']),dict(flat='379'),dict(value=[])]:
            with self.subTest(patches=patches),patch.dict(self.flats['378'],patches),self.assertRaises(ValueError):
                item_trials(self.example,self.read)
        self.example['steps'][0]['idx']=1
        with self.assertRaises(ValueError):item_trials(self.example,self.read)


class ClosureReader(unittest.TestCase):
    def setUp(self):
        self.base=Path('synthetic')/'local'/'structures'
        self.ctx=dict(catalog='stock251',snapshot='snapshot',generation='g',sha='cache',scriptSha='script',edition='ep1')
        self.metadata=dict(stock251='snapshot',generation='g',stock251Sha256='script')
        self.asset=str(twid('Items.Sample'))

    def db(self,path):
        db=sqlite3.connect(':memory:')
        db.execute('create table metadata(key,value)')
        db.executemany('insert into metadata values(?,?)',self.metadata.items())
        if path.name=='p4-resolution.sqlite':
            db.executescript("""create table source(s,cat,edition,sha);
                insert into source values(3,'stock251','ep1','cache');
                create table ledger(s,category,k,title,state,detail);""")
            for s,category,k,title,state in [(3,'target',self.asset,'Items.Sample','absent'),
                    (3,'target','2','Items.Sibling','edition'),(3,'collision',self.asset,'Items.Sample','conflict'),
                    (2,'target',self.asset,'Other edition','absent')]:
                row=dict(id=k,title=title,state=state,proof={'sample':s})
                db.execute('insert into ledger values(?,?,?,?,?,?)',(s,category,k,title,state,json.dumps(row)))
        else:
            self.assertEqual(path.name,'p4-exclusions.sqlite')
            db.execute('create table ledger(cat,at,stage,src,name,receiver,detail)')
            for cat,at,stage,src in [('stock251',90,'virtual',13),('stock251',91,'listener',15),
                                     ('stock25',90,'virtual',13),('stock251',90,'declaration',13)]:
                detail=dict(at=at,stage=stage,src=src)
                db.execute('insert into ledger values(?,?,?,?,?,?,?)',
                           (cat,at,stage,src,'SelectThing','Actor',json.dumps(detail)))
        db.execute('pragma query_only=on')
        return db

    def read(self,group,key='',q='',kind='',limit=20,offset=0,**overrides):
        with patch.object(p4_closure,'open_readonly',side_effect=self.db):
            return p4_closure.review(self.base,dict(self.ctx,**overrides),3,group,key,q,kind,limit,offset)

    def test_resolutions_are_paged_and_keep_proof_in_details(self):
        listing=self.read('resolutions',q='items.',offset=1,limit=1)
        self.assertEqual((listing['total'],len(listing['rows'])),(2,1))
        self.assertNotIn('proof',listing['rows'][0])
        named=self.read('resolution',key='Items.Sample')
        self.assertEqual(named,self.read('resolution',key=self.asset))
        self.assertEqual(named['rows'][0]['proof'],{'sample':3})
        self.assertEqual(self.read('resolutions',kind='edition')['total'],1)
        self.assertEqual(self.read('collisions',q=self.asset)['total'],1)
        self.assertEqual(self.read('collision',key=self.asset)['rows'][0]['state'],'conflict')
        self.assertEqual(self.read('resolutions',q="' OR 1=1 --")['total'],0)
        with self.assertRaises(ValueError):self.read('resolution',key=str(1<<40))

    def test_exclusion_query_distinguishes_stage_offset_and_function(self):
        rows=self.read('exclusion',key='90')
        self.assertEqual(rows['total'],2)
        self.assertEqual([r['stage'] for r in rows['rows']],['declaration','virtual'])
        self.assertEqual(self.read('exclusions',q='13',kind='virtual')['total'],1)
        self.assertEqual(self.read('exclusions',q='aCtOR')['total'],3)
        self.assertEqual(self.read('exclusions',q='91')['total'],1)
        for invalid in ('-1','1e2',str(1<<32),'00.0'):
            with self.subTest(key=invalid),self.assertRaises(ValueError):
                self.read('exclusion',key=invalid)

    def test_stale_database_metadata_fails_closed(self):
        for group,overrides in [('exclusions',dict(scriptSha='wrong')),('resolutions',dict(sha='wrong')),
                ('collisions',dict(edition='base')),('resolutions',dict(generation='wrong')),
                ('exclusions',dict(snapshot='previous'))]:
            with self.subTest(group=group,overrides=overrides),self.assertRaises(ValueError):
                self.read(group,**overrides)

    def test_receiver_queries_validate_source_and_route_numeric_ids(self):
        result=dict(catalog='stock251',generation='g',snapshot='snapshot',sha256='script')
        for group,func,args in [('receivers','search',('stock251','search','open',5,2)),
                                ('receiver','detail',('stock251',41,5,2)),
                                ('receiverSite','site',('stock251',41,5,2,'open'))]:
            with self.subTest(group=group),patch('edgedb.p4_receivers.'+func,return_value=result) as reader:
                self.assertEqual(self.read(group,key='41',kind='open',q='search',limit=5,offset=2),result)
                reader.assert_called_once_with(*args)
                for stale in [dict(scriptSha='other'),dict(snapshot='different')]:
                    with self.assertRaises(ValueError):self.read(group,key='41',**stale)
                if group!='receivers':
                    reader.reset_mock()
                    with self.assertRaises(ValueError):self.read(group,key=str(1<<32))
                    reader.assert_not_called()

    def test_provider_queries_keep_cache_and_physical_scopes_separate(self):
        for group,func,args in [('providers','search',('stock251','ep1','term',4,3)),
                                ('provider','inspect',('stock251','ep1','depot:5')),
                                ('physical','physical',('stock251','depot:5',4,3))]:
            pins={k:self.ctx[k] for k in ('catalog','generation','snapshot')}
            if group!='physical':
                pins.update(edition='ep1',sha='cache')
            with self.subTest(group=group),patch('edgedb.p4_providers.'+func,return_value=dict(source=pins)) as reader:
                self.assertEqual(self.read(group,key='depot:5',q='term',limit=4,offset=3)['source'],pins)
                reader.assert_called_once_with(*args)
                with self.assertRaises(ValueError):self.read(group,key='depot:5',snapshot='different')
                if group!='physical':
                    with self.assertRaises(ValueError):self.read(group,key='depot:5',sha='wrong')

    def test_study_pins_and_reader_filters(self):
        rows=[dict(id='1',kind='NPC',reason='Échec'),dict(id='2',kind='NPC',reason='Échec'),
              dict(id='3',kind='Item',reason='Échec')]
        detail=dict(sha='cache',rows=rows,residualLedger=rows)
        study=dict(generation='g',catalogs=dict(stock251=dict(snapshot='snapshot',scriptSha='script',editions=dict(ep1=detail))))
        with patch.object(Path,'stat',return_value=SimpleNamespace(st_mtime_ns=9)),patch.object(gameplay,'_hypotheses',return_value=study) as load:
            for group,report in [('spellings','spellings'),('unmodelled','predicates')]:
                self.assertEqual(self.read(group,q='ÉCHEC',kind='NPC',offset=1,limit=1),dict(total=2,rows=rows[1:2]))
                self.assertEqual(load.call_args.args[0].name,'p4-'+report+'.json')
            self.assertEqual(self.read('exit')['verification'],detail)
            for key in ('generation','snapshot','scriptSha','sha'):
                with self.subTest(key=key),self.assertRaises(ValueError):
                    self.read('unmodelled',**{key:'different'})

    def test_gameplay_rejects_invalid_requests_before_opening_catalogs(self):
        invalid=[dict(catalog='unknown'),dict(edition='mixed'),dict(group='invented'),dict(q='x'*257),
                 dict(limit=101),dict(limit=0),dict(offset=-1),dict(offset=10_000_001),
                 dict(kind='x\0y'),dict(key='x'*257)]
        with patch.object(gameplay,'current') as current,patch.object(gameplay,'open_readonly') as opened:
            for overrides in invalid:
                args=dict(catalog='stock251',group='exclusions')
                args.update(overrides)
                with self.subTest(overrides=overrides),self.assertRaises(ValueError):
                    gameplay.gameplay(self.base,**args)
            current.assert_not_called()
            current.return_value=self.base/'other'
            with self.assertRaises(ValueError):gameplay.gameplay(self.base,'stock251','spellings')
            opened.assert_not_called()


if __name__=='__main__':
    unittest.main()
