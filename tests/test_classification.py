"""Portable classification rules, then optional read-only integration with the stock 2.51 receipt."""
from collections import Counter
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from edgedb import classification as c
from edgedb.__main__ import parser, run
from edgedb.service import dispatch
from edgedb.storage import HOME, current


FACE = 'depot:9562379042030747676'
COVER = 'depot:628304274119368619'
FENCE = 'tdb:82487012538'
CAT = 'stock251'


class ClassificationRules(unittest.TestCase):
    def test_visual_evidence_retains_the_source_field(self):
        base = dict(reason='Observed probe result', session='test', outcome='observed', ownerVerdict='yes')
        for name in ('p4-r1-atlas-observation', 'p4-r1-proxy-gates',
                     'p4-r1-material-sweep', 'p4-r1-lipsync-observation'):
            row = dict(studies=[name])
            for note in ('ownerNote', 'visualSummary'):
                with self.subTest(study=name, field=note):
                    item = dict(base, **{note: 'Visual feedback'})
                    proof = c.detail(row, {}, lambda _: dict(item, unused=True))['evidence'][name]
                    self.assertEqual(proof, item)
                    for key in item:
                        partial = dict(item)
                        del partial[key]
                        with self.assertRaises(KeyError):
                            c.detail(row, {}, lambda _: partial)
            for invalid in ('', ' ', None, False):
                with self.assertRaises(ValueError):
                    c.detail(row, {}, lambda _: dict(base, visualSummary=invalid))

    def test_public_summary_requires_matching_evidence_digest(self):
        name = 'p4-r1-material-sweep'
        row = dict(studies=[name])
        base = dict(reason='Probe', session='test', outcome='observed', ownerVerdict='yes')
        historical = json.dumps(dict(base, ownerNote='Witness note')).encode()
        published = json.dumps(dict(base, visualSummary='Public summary')).encode()
        def pinned(payload):
            return dict(sources={name: dict(sha256=sha256(payload).hexdigest())})
        with patch.object(c, 'PLAN') as plan:
            (plan / (name + '.json')).read_bytes.return_value = published
            with self.assertRaisesRegex(ValueError, 'evidence changed'):
                c.detail(row, pinned(historical))
            proof = c.detail(row, pinned(published))['evidence'][name]
            self.assertEqual(proof, json.loads(published))

    def test_public_revision_requires_the_exact_named_pair(self):
        name = 'p4-r1-material-sweep'
        base = dict(reason='Probe', session='test', outcome='observed', ownerVerdict='yes')
        historical = json.dumps(dict(base, ownerNote='Witness note')).encode()
        published = json.dumps(dict(base, visualSummary='Public summary')).encode()
        original = sha256(historical).hexdigest()
        current = sha256(published).hexdigest()
        row = dict(studies=[name], key=FACE, path=None, pathBasis='test', flags=['handled'], reason='Probe')
        data = dict(sources={name: dict(sha256=original)})
        pair = (original, current, 'redacted-public-copy')
        with patch.dict(c._PUBLIC_SOURCES, {name: pair}, clear=True), patch.object(c, 'PLAN') as plan:
            read = (plan / (name + '.json')).read_bytes
            read.return_value = published
            result = c.detail(row, data)
            self.assertEqual(result['evidence'][name], json.loads(published))
            self.assertEqual(result['evidenceProvenance'][name], dict(
                edition=pair[2], historicalSha256=original, publicSha256=current))
            self.assertEqual(data['sources'][name]['sha256'], original)
            text = c.report(dict(total=1, scope='Fixture', matches=[result]))
            for phrase in (original, current, pair[2]):
                self.assertIn(phrase, text)
            for other, digest in ((name, '0'*64), ('p4-r1-proxy-gates', original)):
                with self.assertRaisesRegex(ValueError, 'evidence changed'):
                    c._source(other, digest)
            # An earlier cache hit must never admit a different file.
            read.return_value = published + b'\n'
            with self.assertRaisesRegex(ValueError, 'evidence changed'):
                c.detail(row, data)
            read.return_value = historical
            result = c.detail(row, data)
            self.assertNotIn('evidenceProvenance', result)
            self.assertEqual(result['evidence'][name], json.loads(historical))

    def test_published_study_digests_and_representative_details(self):
        if not c.OUT.is_file():
            self.skipTest('Requires the classification overlay and planning receipts')
        data = json.loads(c.OUT.read_bytes())
        if not all((c.PLAN / (name+'.json')).is_file() for name in data['sources']):
            self.skipTest('Requires the complete set of planning receipts')
        public = {}
        for name, receipt in data['sources'].items():
            c._source(name, receipt['sha256'], public)
        rows = data['resources'] + data['records']
        for name in public:
            row = next(r for r in rows if name in r['studies'])
            result = c.detail(row, data)
            self.assertEqual(set(result['evidence']), set(row['studies']))
            self.assertEqual(result['evidenceProvenance'],
                             {study: public[study] for study in row['studies'] if study in public})

    def test_precedence_and_review(self):
        cases = [
            ([], False, 'unexplained', 'unexplained'),
            ([], True, 'unexplained', 'unexplained'),
            (['handled', 'conditional'], False, 'conditional', 'explained'),
            (['conditional', 'compiled'], False, 'compiled', 'explained'),
            (['handled', 'class'], True, 'class', 'explained'),
            (['metadata'], False, 'metadata', 'explained'),
            (['risk'], True, 'risk', 'priority'),
            (['risk'], False, 'risk', 'priority'),
            (['risk', 'handled'], False, 'risk', 'mixed'),
            (['conditional', 'risk'], False, 'risk', 'mixed'),
            (['risk', 'compiled'], False, 'risk', 'mixed'),
        ]
        for flags,record,primary,review in cases:
            with self.subTest(flags=flags,record=record):
                row=c.classify(flags,record)
                self.assertEqual((row['primary'],c.queue(row)),(primary,review))
                self.assertEqual('missing' in row['flags'],not record)
                self.assertEqual(row,c.classify(list(reversed(flags))+flags,record))
        for flags,record in [(['unknown'],False),(['class'],False),(['missing'],True),(['metadata'],True),
                             (['unexplained','risk'],False),(['unexplained','handled'],True),
                             (['unexplained','metadata'],False)]:
            with self.assertRaises(ValueError):
                c.classify(flags,record)

    def test_annotation_keeps_selection_and_ignores_other_ids(self):
        row=dict(c.classify(['handled','risk']),key=FACE,reason='Example evidence.')
        page=dict(report='Example',resolution='absent-in-scope',selected=False,
                  entries=[{'ids':(FACE,FACE,'depot:3',FENCE)}])
        c.annotate(page,{FACE:row,FENCE:{}})
        self.assertEqual(page['referenceClassifications'],{FACE:c.brief_row(row)})
        self.assertEqual(page['report'].count(FACE),1)
        self.assertIn('Handled lookup failure',page['report'])
        self.assertEqual((page['selected'],page['resolution']),(False,'absent-in-scope'))
        self.assertEqual(c.annotate({'key':FACE},{}),{'key':FACE})

    def test_overlay_rejects_duplicate_keys_and_unknown_schema(self):
        payload=dict(schema='edgedb.classifications.1',labels=c.LABELS,catalog=CAT,
                     records=[],resources=[dict(key=FACE),dict(key=FACE)])
        with patch.object(c,'OUT') as out:
            for changes,message in [({},'Duplicate'),({'schema':'old'},'Unsupported'),
                                    ({'catalog':'stock25'},'Unsupported'),({'labels':{}},'Unsupported')]:
                out.read_bytes.return_value=json.dumps(dict(payload,**changes)).encode()
                with self.assertRaisesRegex(ValueError,message):
                    c._load(object())

    def test_invalid_service_filters(self):
        # Invalid parameters must be rejected before opening a database.
        cases=[dict(group='other'),dict(flag='other'),dict(review='other'),dict(q='a'*513),
               dict(kind='a'*101),dict(limit='0'),dict(limit='201'),dict(limit='1.1'),
               dict(offset='-1'),dict(offset=str(2**31)),dict(edition='base'),dict(catalog='unknown')]
        for filters in cases:
            with self.subTest(filters=filters),self.assertRaises(ValueError):
                dispatch({CAT:None},'classifications',{'catalog':CAT,**filters})


@unittest.skipUnless(c.OUT.is_file() and (HOME/'stock251.json').is_file(),
                     'Requires the published stock251 catalog and classification index')
class PublishedClassifications(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path=current(HOME,CAT)
        if not path.is_file():
            raise unittest.SkipTest('Missing private stock251 database')
        cls.paths={CAT:path}
        cls.snapshot=path.stem.removeprefix(CAT+'-')
        view=c.overlay(CAT,cls.snapshot)
        if view is None:
            raise AssertionError('Classification index does not match stock251')
        cls.data,cls.index=view

    def api(self,**filters):
        return dispatch(self.paths,'classifications',dict(catalog=CAT,**filters))

    def cli(self,*args):
        options=parser().parse_args(['classifications',CAT,*args])
        with patch('edgedb.__main__.published',return_value=self.paths):
            return run(options)

    def need_sources(self,*keys):
        for name in {s for key in keys for s in self.index[key]['studies']}:
            if not (c.PLAN/(name+'.json')).is_file():
                self.skipTest('Requires '+name+' evidence')

    def test_exact_receipt_and_disjoint_queues(self):
        self.assertEqual(self.data['build'],'3.0.5832351')
        self.assertEqual(len(self.index),27554)
        for group,size,slots,fields,primary,flags,review in [
            ('resources',27530,41701,66884,
             dict(conditional=4108,handled=12746,closed=9648,metadata=1026,compiled=2),
             dict(missing=27530,conditional=7389,risk=9599,handled=13353,closed=9648,metadata=1026,unexplained=49,compiled=3),
             dict(explained=27530,open=0)),
            ('records',24,57,1277,
             {'class':5,'handled':19},
             {'handled':24,'class':5},
             dict(explained=24,open=0))]:
            rows=self.data[group]
            counts=self.data['counts'][group]
            with self.subTest(group=group):
                self.assertEqual((len(rows),sum(r['slots'] for r in rows),sum(r['fields'] for r in rows)),
                                 (size,slots,fields))
                self.assertEqual((counts['ids'],counts['slots'],counts['fields']),(size,slots,fields))
                self.assertEqual(Counter(r['primary'] for r in rows),primary)
                self.assertEqual(Counter(f for r in rows for f in r['flags']),flags)
                self.assertEqual((counts['primary'],counts['flags'],counts['review']),(primary,flags,review))
                self.assertEqual(Counter(r['review'] for r in rows),{k:v for k,v in review.items() if k!='open'})
                self.assertTrue(all(c.queue(r)==r['review'] for r in rows))
                for flag,total in flags.items():
                    self.assertEqual(self.api(group=group,flag=flag,limit='1')['total'],total)
                for state,total in review.items():
                    self.assertEqual(self.api(group=group,review=state,limit='1')['total'],total)

    def test_placement_origin_metadata(self):
        rows=[r for r in self.data['resources'] if 'metadata' in r['flags']]
        self.assertEqual(len(rows),1026)
        self.assertTrue(all(r['physicalKind']=='origin' and r['review']=='explained' and
                            r['primary']=='metadata' and r['slots']==0 and r['cohorts']==['world'] for r in rows))
        self.assertTrue(all(r['reason'].startswith('Placement source metadata, not an archive import.') for r in rows))
        self.assertEqual(self.api(flag='metadata',limit='1')['total'],1026)

    def test_widget_atlas_trace(self):
        rows=[r for r in self.data['resources'] if r['kind']=='inkatlas']
        self.assertEqual(len(rows),67)
        # 64 inkatlas rows are closed by the owner decision; the 3 base_milit
        # elevator-family containers were already explained by the R1 live observation
        # and were never open, so they carry no close stamp.
        self.assertTrue(all(r['primary']=='closed' and r['review']=='explained' and
                            'closed' in r['flags'] and
                            'owner-close-2026-12-23' in r['studies'] for r in rows
                            if 'atlas_base_milit' not in (r['path'] or '')))
        self.assertTrue(all(r['primary']=='handled' and r['review']=='explained' and
                            r['flags']==['missing','handled'] and
                            'p4-r1-atlas-observation' in r['studies'] for r in rows
                            if 'atlas_base_milit' in (r['path'] or '')))
        self.assertTrue(all(r['primary']=='closed' and r['review']=='explained' and
                            'closed' in r['flags'] and 'trace-inkatlas' in r['studies'] and
                            'textureAtlas fields' in r['reason'] and
                            'must load for a request' in r['reason'] for r in rows
                            if 'atlas_base_milit' not in (r['path'] or '')))
        thrton=next(r for r in rows if r['key']=='depot:4960728640264828822')
        self.assertIn('equal per-item counts for every item with a compiled buffer',thrton['reason'])
        self.assertIn('1 authored reference occurs in 1 item without a compiled packageData buffer.',thrton['reason'])
        self.assertNotIn('reference use',thrton['reason'])
        single=next(r for r in rows if r['key']=='depot:12174221568656759028')
        self.assertIn('The referencing item has no compiled packageData buffer.',single['reason'])
        self.need_sources('depot:1025732761170042592','depot:12174221568656759028')
        for key,expected_cls in [('depot:1025732761170042592','dual'),
                                 ('depot:12174221568656759028','authored-only')]:
            detail,=self.api(key=key)['matches']
            wa=detail['evidence']['trace-inkatlas']
            self.assertEqual((detail['review'],wa['cls']),('explained',expected_cls))
            self.assertGreater(wa['authoredRefs'],0)
            self.assertTrue(wa['owners'] and wa['root'] and wa['authored'])

    def test_widget_dependency_trace(self):
        rows=[r for r in self.data['resources'] if 'trace-widgetdeps' in r['studies']]
        self.assertEqual(len(rows),37)
        self.assertTrue(all(r['primary']=='closed' and r['review']=='explained' and
                            r['flags']==['missing','risk','closed'] and 'trace-widgetdeps' in r['studies'] and
                            'directly reference' in r['reason'] and
                            'must load for a request' in r['reason'] for r in rows))
        contra=next(r for r in rows if r['key']=='depot:15958412125609460716')
        self.assertEqual(contra['kind'],'inkanim')
        self.assertIn('animationLibraryResRef fields',contra['reason'])
        self.assertIn('No library item contains a reference.',contra['reason'])
        white=next(r for r in rows if r['key']=='depot:15915942748171294465')
        self.assertIn('44 authored and 44 compiled references with equal per-item counts across 44 items in 42 widget libraries',white['reason'])
        glitch=next(r for r in rows if r['key']=='depot:6563618645903929974')
        self.assertIn('The animation root adds 2 authored references in inkanimPlayVideoEvent.videoResource.',glitch['reason'])
        self.assertEqual(Counter(r['kind'] for r in rows),{'bk2':26,'inkstyle':6,'inkshapecollection':3,'tooltipslibrary_4k':1,'inkanim':1})
        self.need_sources('depot:15915942748171294465','depot:15958412125609460716')
        for key,cls,items in [('depot:15915942748171294465','dual',44),('depot:15958412125609460716','root-only',0)]:
            detail,=self.api(key=key)['matches']
            wd=detail['evidence']['trace-widgetdeps']
            self.assertEqual((detail['review'],wd['cls'],wd['itemCount']),('explained',cls,items))
            self.assertTrue(wd['owners'] and wd['root'])

    def test_remaining_and_appearance_traces(self):
        rows=self.data['resources']
        remaining=[r for r in rows if 'trace-remaining' in r['studies']]
        self.assertEqual(len(remaining),165)
        self.assertEqual(sum(1 for r in remaining if r['review']=='explained'),165)
        self.assertTrue(all('closed' in r['flags'] and 'owner-close-2026-12-23' in r['studies']
                            for r in remaining))
        rec_remaining=[r for r in self.data['records'] if 'trace-remaining' in r['studies']]
        self.assertEqual(len(rec_remaining),5)
        self.assertTrue(all(r['review']=='explained' and r['flags']==['handled'] and
                            'p4-cpo-items' in r['studies'] for r in rec_remaining))
        apps=[r for r in rows if r['kind']=='app']
        self.assertEqual(len(apps),30)
        self.assertTrue(all(r['review']=='explained' and 'closed' in r['flags'] and
                            'trace-appearances' in r['studies'] and 'trace-remaining' in r['studies'] for r in apps))
        scorpion=next(r for r in apps if r['key']=='depot:10238372031910139762')
        for phrase in ('513 import slots across 491 owner templates (513 field bindings)',
                       '491 of 88,855 appearance entries', '490 of 491 owner templates have incoming archive links',
                       'The referencing owner and selected appearance must load for a request.'):
            self.assertIn(phrase,scorpion['reason'])
        unref=next(r for r in apps if r['key']=='depot:10412146473274249025')
        self.assertIn('No stored archive edge or TweakDB record reaches those owner templates.',unref['reason'])
        self.assertIn('This is stored direct-field exposure only; owner loading and selected appearance remain unproven.',unref['reason'])
        self.assertNotIn('field bindings in 1 import slot across 1 host owner',unref['reason'])
        legacy=next(r for r in apps if 'to_be_removed' in (r['path'] or ''))
        self.assertIn('Legacy appearance file under to_be_removed.',legacy['reason'])
        self.assertNotIn('is still referenced by',legacy['reason'])
        self.need_sources('depot:10238372031910139762','depot:10412146473274249025')
        detail,=self.api(key='depot:10238372031910139762')['matches']
        ap=detail['evidence']['trace-appearances']
        self.assertEqual((detail['review'],ap['cls'],ap['ownerKeys'],len(ap['owners']),len(ap['witnesses']),
                          ap['incomingEdges'],ap['tdbRefs']),('explained','world-sector',491,491,513,1776,0))
        detail,=self.api(key='depot:10412146473274249025')['matches']
        ap=detail['evidence']['trace-appearances']
        self.assertEqual((ap['cls'],ap['ownerKeys'],ap['incomingEdges'],ap['tdbRefs'],ap['reachable']),
                         ('unreferenced',1,0,0,False))

    def test_overlap_and_vendor(self):
        rows=self.data['resources']
        external={r['key'] for r in rows if r['slots']}
        physical={r['key'] for r in rows if r['cohorts']}
        self.assertEqual((len(external),len(physical),len(external&physical),len(physical-external)),
                         (26185,1412,67,1345))
        counts=self.data['counts']
        self.assertEqual((counts['imports'],counts['overlap'],counts['physicalOnly']),(26185,67,1345))
        pilot=[r for r in rows if 'pilot' in r['cohorts']]
        self.assertEqual(Counter(r['kind'] for r in pilot),dict(anims=2,csv=1,effect=9))
        self.assertEqual(sum(r['slots'] for r in pilot),2085)
        for r in pilot:
            self.assertEqual(r['flags'],['missing','handled','risk','closed'])
            self.assertEqual((r['primary'],r['review']),('closed','explained'))
            self.assertEqual(bool(r['slots']),r['kind']=='anims')
            self.assertIn('fresh-install',r['studies'])

    def test_filters_and_pagination(self):
        kwargs=dict(flag='closed',review='explained',kind='json')
        first=self.api(**kwargs,limit='200')
        second=self.api(**kwargs,limit='200',offset=str(first['nextOffset']))
        expected=[r for r in self.data['resources'] if r['kind']=='json' and 'closed' in r['flags']]
        self.assertEqual((first['total'],first['nextOffset'],second['nextOffset']),(len(expected),200,None))
        self.assertEqual(first['matches']+second['matches'],expected)
        self.assertEqual(self.api(offset=len(expected),**kwargs)['matches'],[])
        self.assertEqual(self.api(group='all',flag='risk')['total'],9599)
        self.assertEqual(self.api(group='all')['total'],27554)
        self.assertEqual(self.api(group='records',flag='missing')['total'],0)
        self.assertEqual(self.api(q='FACE MaNtIsBlAdE_01')['matches'],[self.index[FACE]])
        self.assertEqual(self.api(key=FACE,flag='compiled')['total'],0)
        self.assertEqual(self.api(key='depot:1')['total'],0)

    def test_depot_key_and_cli_evidence(self):
        self.need_sources(FACE)
        for key in (FACE,FACE[6:],self.index[FACE]['path']):
            detail,=self.api(key=key)['matches']
            self.assertEqual(detail['key'],FACE)
            self.assertEqual(set(detail['evidence']),set(detail['studies']))
        trace=detail['evidence']['classify-imports']
        self.assertEqual(trace['route'][-1][-1],FACE)
        self.assertEqual((len(trace['slots']),detail['evidence']['fresh-install']['compiledFields']),(1049,10957))
        text=self.cli('--key',FACE[6:],'--text')
        for phrase in ('# EDGEdb · 2.51 reference classifications','1 match · 1 in this page',FACE,
                       'Potentially broken dependency','Source chain','Owner · ','Field · ',
                       'Archive 3 · row 952 · import 7 · byte 6074 · flag 4',
                       'appearanceAppearanceDefinition.resolvedDependencies[7] · byte 6852'):
            self.assertIn(phrase,text)
        self.assertIn('0 matches · 0 in this page',self.cli('--review','priority','--limit','2','--text'))

    def test_record_keys_and_cli(self):
        self.need_sources(FENCE)
        self.assertEqual(self.api(group='records',q='squadfencebase')['matches'],[self.index[FENCE]])
        for key in ('RTDB.SquadFenceBase',FENCE[4:],FENCE):
            result=self.api(group='records',key=key)
            row,=result['matches']
            self.assertEqual((row['key'],row['fields'],row['slots']),(FENCE,2,12))
            self.assertEqual(set(row['evidence']['fresh-records']),{'base','ep1'})
            self.assertEqual(row['evidence']['re-record-lookup']['id'],FENCE[4:])
        self.assertEqual(self.api(key=FENCE),result)
        self.assertEqual(self.cli('--group','records','--key',FENCE[4:]),result)
        text=self.cli('--group','records','--key','RTDB.SquadFenceBase','--text')
        self.assertIn('Class field storage',text)
        self.assertIn('## RTDB.SquadFenceBase',text)
        self.assertNotIn('Physically missing',text)

    def test_p4_record_study_evidence(self):
        'The two p4 record studies store rows under records; both decoders must resolve them.'
        rows=[r for r in self.data['records']
              if {'p4-cpo-items','p4-triage-findings'} & set(r['studies'])]
        self.assertEqual(len(rows),19)
        for row in rows:
            detail,=self.api(key=row['key'],group='records')['matches']
            self.assertEqual(detail['key'],row['key'])
            self.assertEqual(set(detail['evidence']),set(detail['studies']))
            for name in ({'p4-cpo-items','p4-triage-findings'} & set(row['studies'])):
                self.assertEqual(detail['evidence'][name]['id'],row['id'])

    def test_service_preserves_provider_resolution(self):
        page=dispatch(self.paths,'inspect',dict(catalog=CAT,key=FACE,limit='1'))
        self.assertEqual((page['resolution'],page['providers']),('absent-in-scope',[]))
        self.assertEqual(page['classification']['review'],'explained')
        self.assertEqual(page['usedBy'][0]['targetClassification'],c.brief(CAT,self.snapshot,FACE))
        only,=dispatch(self.paths,'search',dict(catalog=CAT,q=COVER[6:]))['matches']
        self.assertEqual(only['classification'],c.brief_row(self.index[COVER]))

    def test_catalog_and_snapshot_boundaries(self):
        self.assertIsNone(c.overlay('stock25',self.snapshot))
        self.assertIsNone(c.brief(CAT,'wrong-snapshot',FACE))
        with self.assertRaises(ValueError):
            dispatch({'stock25':self.paths[CAT]},'classifications',dict(catalog='stock25'))
        good=dict(id=CAT,snapshot=self.snapshot,build=self.data['build'])
        for change in [dict(snapshot='stale'),dict(id='stock25'),dict(build='3.0.5813403')]:
            with self.subTest(change=change),patch('edgedb.query.read_info',return_value=dict(good,**change)),self.assertRaises(ValueError):
                self.api()
        with self.assertRaisesRegex(ValueError,'evidence changed'):
            c._source('classifications','0'*64)

    def test_malformed_depot_keys(self):
        for k in ['depot:', 'depot:01','depot:-1','depot:abc',str(2**64),'a'*1025]:
            with self.subTest(key=k),self.assertRaises(ValueError):
                self.api(key=k)

    def test_tweakdb_key_range(self):
        for suffix in ('','-1','0x12','１２','one',str(2**64),'9'*21):
            with self.subTest(suffix=suffix),self.assertRaisesRegex(ValueError,'TweakDB'):
                self.api(key='tdb:'+suffix)
        for value in ('１２',str(2**64),'9'*21):
            with self.assertRaisesRegex(ValueError,'TweakDB'):
                self.api(group='records',key=value)
        for numeric in (0,2**64-1):
            self.assertEqual(self.api(key='tdb:'+str(numeric))['total'],0)

