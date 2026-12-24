"""Publish and query all six evidence methods without touching the game or changing providers."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import unittest
from edgedb import reference_evidence as ev
from edgedb.__main__ import parser, run
from edgedb.service import dispatch
from edgedb.storage import HOME, current


class EvidenceContract(unittest.TestCase):
    def test_changed_range_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'changed'):
            ev.detail(BytesIO(b'xyz'),{'offset':0,'length':3,'sha256':'0'*64})


@unittest.skipUnless(ev.INDEX.is_file() and ev.ROWS.is_file(), 'Local study required')
class Corpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index=json.loads(ev.INDEX.read_bytes())
        cls.paths={'stock251':current(HOME,'stock251')}

    def api(self,**args):
        return dispatch(self.paths,'evidence',dict(catalog='stock251',**args))

    def test_all_six_checks_reconcile_with_input_and_export(self):
        data=self.index
        inventory=json.loads((ev.PLAN/'fresh-imports.json').read_bytes())
        remaining={r['key'] for r in inventory['missing']+inventory['physical']}
        counts=Counter()
        sha=sha256()
        self.assertEqual(len(remaining),27530)
        self.assertEqual(data['counts']['tests'],len(remaining)*6)
        with ev.ROWS.open('rb') as fp:
            for r in data['rows']:
                self.assertEqual(fp.tell(),r['offset'])
                item=ev.detail(fp,r)
                fp.seek(r['offset'])
                raw=fp.readline()
                self.assertEqual(len(raw),r['length'])
                sha.update(raw)
                remaining.remove(item['key'])
                self.assertEqual(item['snapshot'],data['snapshot'])
                self.assertEqual(item['tags'],r['tags'])
                for k,method in item['methods'].items():
                    self.assertTrue(method['summary'].strip())
                    self.assertEqual(method['state'],r['states'][k])
                self.assertEqual(item['methods']['negative']['exactProviderCount'],0)
                counts.update(r['tags'])
            self.assertEqual(fp.read(),b'')
        self.assertFalse(remaining)
        self.assertEqual(sha.hexdigest(),data['sha256'])
        self.assertEqual(dict(counts),data['counts']['tags'])

    def test_independent_filters_and_search(self):
        self.assertEqual(self.api(tag='restored',limit=1)['total'],2724)
        self.assertEqual(self.api(tag='outside',limit=1)['total'],30)
        self.assertEqual(self.api(tag='pilot',limit=1)['total'],12)
        self.assertEqual(self.api(tag='clipGap',limit=1)['total'],10)
        self.assertEqual(self.api(tag='multi',limit=1)['total'],67)
        self.assertEqual(self.api(method='implicit',state='hash_candidate',limit=2)['total'],147)
        self.assertEqual(self.api(tag='unnamed',limit=1)['total'],413)
        self.assertEqual(self.api(tag='bothEvent',limit=1)['total'],313)
        self.assertEqual(self.api(tag='questEvent',limit=1)['total'],668)
        self.assertEqual(self.api(review='open',limit=1)['total'],0)
        self.assertEqual(self.api(tag='metadata',limit=1)['total'],1026)
        self.assertEqual(self.api(tag='origin',limit=1)['total'],1026)
        self.assertEqual(self.api(tag='widgetAtlas',limit=1)['total'],67)
        self.assertEqual(self.api(tag='widgetDependency',limit=1)['total'],37)
        self.assertEqual(self.api(tag='remainingReference',limit=1)['total'],116)
        self.assertEqual(self.api(tag='appearanceField',limit=1)['total'],30)
        app=self.api(key='depot:10238372031910139762')['matches'][0]
        self.assertEqual((app['review'],app['kind']),('explained','app'))
        self.assertIn('remainingReference',app['tags'])
        self.assertIn('appearanceField',app['tags'])
        self.assertIn('Which owner template requests this appearance',app['question'])
        self.assertIn('513 import slots across 491 owner templates',app['focus'])
        self.assertEqual(len(app['methods']['behavior']['studies']['trace-appearances']['owners']),491)
        self.assertEqual(app['methods']['behavior']['studies']['trace-remaining']['importSlots'],513)
        wd=self.api(tag='widgetDependency',q='white.bk2',limit=1)['matches'][0]
        self.assertEqual((wd['kind'],wd['review']),('bk2','explained'))
        self.assertIn('44 authored and 44 compiled references',wd['focus'])
        self.assertIn('Which active widget item requests this resource',wd['question'])
        self.assertEqual(len(wd['methods']['behavior']['studies']['trace-widgetdeps']['root']),42)
        contra=self.api(key='depot:15958412125609460716')['matches'][0]
        self.assertIn('animationLibraryResRef fields',contra['focus'])
        self.assertIn('No library item contains a reference.',contra['focus'])
        self.assertEqual(contra['methods']['behavior']['studies']['trace-widgetdeps']['cls'],'root-only')
        atlas=self.api(tag='widgetAtlas',kind='inkatlas',limit=1)['matches'][0]
        self.assertIn('widgetAtlas',atlas['tags'])
        self.assertEqual(len(atlas['methods']['behavior']['studies']['trace-inkatlas']['root']),atlas['methods']['behavior']['studies']['trace-inkatlas']['rootSlots'])
        origin=self.api(key='depot:10015602568214601129')['matches'][0]
        self.assertEqual((origin['review'],origin['flags']),('explained',['missing','metadata']))
        key='depot:13542893816130167108'
        batch=self.api(q='pebbles.mi',tag='hash')
        self.assertIn(key,[r['key'] for r in batch['matches']])
        found=self.api(key=key)['matches'][0]
        self.assertIsNone(found['path'])
        self.assertTrue(found['candidate'].endswith('pebbles.mi'))
        self.assertEqual(found['pathBasis'],'candidate spelling')

    def test_widget_atlas_explanation(self):
        key='depot:4960728640264828822'
        row=self.api(key=key)['matches'][0]
        self.assertIn('7 authored and 6 compiled references',row['focus'])
        self.assertIn('equal per-item counts for every item with a compiled buffer',row['focus'])
        self.assertIn('1 authored reference occurs in 1 item without a compiled packageData buffer.',row['focus'])
        self.assertEqual(row['focus'],row['methods']['behavior']['summary'])
        self.assertNotIn('selected internal item and active screen are unknown',row['focus'])
        self.assertIn('Which active widget item requests this atlas',row['question'])
        atlas=[r for r in self.index['rows'] if 'widgetAtlas' in r['tags']]
        self.assertEqual(len(atlas),67)
        self.assertTrue(all('textureAtlas fields' in r['focus'] and 'selected internal item' not in r['focus']
                            for r in atlas))
        authored_only=self.api(key='depot:12174221568656759028')['matches'][0]
        self.assertIn('with no compiled packageData buffer in the referencing item.',authored_only['focus'])

    def test_cli_and_overlap(self):
        id='depot:10003492020320554045'
        row=self.api(key=id)['matches'][0]
        a=row['methods']['behavior']['studies']['classify-anims']
        self.assertTrue(a['mapped'] and a['revisionRows'] and a['revisedComparison'])
        self.assertTrue(row['methods']['historical']['scene']['sameClipLine'])
        self.assertIn('restored',row['tags'])
        args=parser().parse_args(['evidence','stock251','--key',id,'--text'])
        result=run(args)
        for title in ev.METHODS.values():self.assertIn(title,result)
        self.assertIn('1 match\n',result)

    def test_bad_filter_and_wrong_build(self):
        for bad in ({'tag':'universal'},{'state':'any'},{'method':'nonsense'},{'limit':101},
                    {'method':'implicit','state':'wrong'},{'offset':-1},{'extra':'bad'}):
            with self.assertRaises(ValueError):
                self.api(**bad)
        with self.assertRaises(ValueError):
            ev.search(self.paths['stock251'],'stock25')
