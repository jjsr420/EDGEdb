import http.client
import json
import sqlite3
from contextlib import closing
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from edgedb.__main__ import parser, run
from edgedb.demo import demo
from edgedb.query import Reader, evaluate, typed
from edgedb.service import server
from edgedb.storage import current
from edgedb.stock import scan
from tests.reference import Memory
from tests.test_rdar import make_archive


class QueryTests(unittest.TestCase):
    def setUp(self):
        from tests.game_fixture import use_fixture
        use_fixture(self)
        tmp = self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent))
        self.home = Path(tmp)
        self.info = demo(self.home)
        self.path = current(self.home,'demo')

    def test_forward_reverse_and_paths_match_independent_reference(self):
        expected = Memory()
        for scenario in self.info['scenarios']:
            with Reader(self.path, scenario) as r:
                for key in expected.nodes:
                    for direction in ('uses','usedBy'):
                        edges = r.neighbors(key,direction)['matches']
                        actual = [(e['id'],e['source'],e['target'],e['location'],e['condition']) for e in edges]
                        self.assertEqual(actual,expected.neighbors(key,direction=='usedBy',scenario))
                for start,end in [('event:smg','effect:missing'),('vehicle:coupe','texture:stripe')]:
                    for applicable in (False,True):
                        paths = r.paths(start,end,applicable=applicable)['paths']
                        result = sorted(tuple((e['id'],e['location'],e['condition']) for e in p['edges']) for p in paths)
                        self.assertEqual(result,expected.paths(start,end,scenario,applicable))

    def test_cycles_missing_scope_paging_and_limits(self):
        with Reader(self.path) as r:
            d = r.inspect('effect:missing')
            self.assertEqual(d['resolution'],'absent-in-scope')
            self.assertEqual(len(d['usedBy']),2)
            self.assertEqual(d['usedBy'][0]['missingInputs'],['set'])
            first = r.neighbors('effect:missing','usedBy',1)
            last = r.neighbors('effect:missing','usedBy',1,first['nextCursor'])
            self.assertEqual(first['matches']+last['matches'],d['usedBy'])
            self.assertIsNone(last['nextCursor'])
            res = r.paths('event:smg','effect:missing')
            self.assertEqual(res['cycles'],1)
            self.assertEqual(len(res['paths']),2)
            self.assertEqual(len(r.paths('effect:missing','event:smg',direction='usedBy')['paths']),2)
            for opt in (dict(limit=1),dict(depth=1),dict(budget=1)):
                self.assertTrue(r.paths('event:smg','effect:missing',**opt)['truncated'])
            self.assertTrue(r.inspect('event:broken')['issueDetails'])
            self.assertIn('malformed',r.info['scope'])

    def test_reverse_path_beyond_first_page(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executemany("INSERT INTO edges(src,dst,label,verb,location,guard) VALUES (?,?,?,'uses','test','null')",
                           [(f's:t{i}','s:popular',str(i)) for i in range(201)]
                           + [('s:middle','s:popular','inner'),('s:end','s:middle','outer')])
        with Reader(self.path) as r:
            res = r.paths('s:popular','s:end',direction='usedBy',depth=2)
            self.assertEqual((res['start'],res['end'],res['direction']), ('s:popular','s:end','usedBy'))
            self.assertEqual([e['id'] for e in res['paths'][0]['edges']], ['inner','outer'])
            self.assertFalse(res['truncated'])
            self.assertEqual(r.paths('s:popular','s:end',direction='usedBy',budget=1)['limits'],['budget'])
        self.assertTrue(typed(r'base\widgets\name:mp.xbm').startswith('depot:'))

    def test_variant_and_namespace(self):
        outcomes = []
        for order in ['default','reversed','unordered']:
            with Reader(self.path, 'sport-incomplete', order) as r:
                d = r.inspect('material:sport')
                self.assertEqual(d['usedBy'][0]['missingInputs'],['paintPack'])
                outcomes.append([p['source'] for p in d['providers'] if p['selected']])
                self.assertEqual(d['snapshot'], self.info['snapshot'])
                self.assertEqual(r.inspect('18446744073709551615')['resolution'],'ambiguous')
                self.assertEqual(r.inspect('event:18446744073709551615')['resolution'],'selected')
                self.assertEqual(r.search('Missing dodge')['matches'][0]['key'],'effect:missing')
        self.assertEqual(outcomes,[['paint.archive'],['core.archive'],[]])
        with self.assertRaises(ValueError):
            typed('18446744073709551616')

    def test_explanations_match_the_machine_result(self):
        with Reader(self.path,'smg') as r:
            report = r.inspect('effect:missing')
            self.assertEqual([n['key'] for n in report['reading']['chain']],
                             ['event:smg','effect:dodge','effect:missing'])
            self.assertIn('SMG set is active',report['reading']['when'])
            self.assertIn(report['snapshot'],report['report'])
            self.assertEqual(run(parser().parse_args(['explain','demo','effect:missing','--scenario','smg']),
                                 self.home),report['report'])
        with Reader(self.path,'civilian') as r:
            self.assertIn('excludes',r.inspect('effect:missing')['reading']['when'])

    def test_rule_logic(self):
        check = {'eq':['x',True]}
        self.assertEqual(evaluate({'not':check},{}),('unknown',['x']))
        self.assertEqual(evaluate({'all':[check,{'eq':['y',False]}]}, {'y':True}), ('false',[]))
        self.assertEqual(evaluate({'any':[check,{'eq':['y',True]}]}, {'y':True}), ('true',[]))
        self.assertEqual(evaluate(check,{'x':1}),('false',[]))

    def test_cli_and_loopback_clients_agree(self):
        app = self.enterContext(server(self.home))
        worker = threading.Thread(target=app.serve_forever, args=(0.025,), daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(app.shutdown)
        def get(path, **headers):
            c = http.client.HTTPConnection('127.0.0.1', app.server_port, timeout=5)
            try:
                c.request('GET',path,headers=headers)
                result = c.getresponse()
                return result.status, result.read()
            finally:
                c.close()
        self.assertIn(b'EDGEdb',get('/')[1])
        cli = parser()
        for s in ('unknown','smg','civilian'):
            args = ['paths','demo','event:smg','effect:missing','--scenario',s,'--applicable']
            expected = run(cli.parse_args(args), self.home)
            params = dict(start=args[2],end=args[3],scenario=s,catalog='demo',applicable='true')
            status, body = get('/api/paths?'+urlencode(params))
            self.assertEqual(status,200)
            self.assertEqual(json.loads(body),expected)
            self.assertEqual(len(expected['paths']),0 if s=='civilian' else 2)
        for path in ('/api/inspect?catalog=demo','/api/search?catalog=../demo',
                     '/api/search?catalog=demo&limit=-1','/api/search?catalog=demo&catalog=demo'):
            self.assertEqual(get(path)[0],400)
        self.assertEqual(get('/api/catalogs',Host='external.example')[0],403)
        self.assertEqual(get('/api/catalogs',Origin='https://external.example')[0],403)
        self.assertEqual(get('/.local/demo.json')[0],404)

    @patch('edgedb.stock.check_space')
    def test_stock_provenance_and_missing_id(self,_):
        p = self.home/'archive/pc/content'
        p.mkdir(parents=True)
        (p/'a.archive').write_bytes(make_archive())
        scan(self.home,'stock',self.home)
        with Reader(current(self.home,'stock')) as r:
            d = r.inspect('42')
            self.assertEqual(len(d['uses']),3)
            self.assertEqual(d['uses'][0]['evidence'],'RDAR index')
            self.assertEqual(d['uses'][0]['condition'],'unknown')
            missing = r.inspect('18446744073709551614')
            self.assertEqual(missing['resolution'],'absent-in-scope')
            self.assertEqual(missing['usedBy'][0]['id'],d['uses'][1]['id'])
            self.assertEqual(len(r.search('18446744073709551614')['matches']),1)
            self.assertEqual(d['resolution'],'ambiguous')
