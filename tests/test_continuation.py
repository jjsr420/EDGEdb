"""Control, validation and restart tests using only isolated synthetic catalogs."""
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import http.client
import json
import sqlite3
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from edgedb.__main__ import parser, run
from edgedb.demo import demo
from edgedb.query import Reader
from edgedb.service import dispatch, server
from edgedb.storage import current


class PathControls(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        demo(self.home)
        self.db = current(self.home,'demo')
        self.src, self.dst = 'event:smg', 'effect:missing'
        self.reader = self.enterContext(Reader(self.db))

    def search(self, **options):
        return self.reader.paths(self.src,self.dst,**options)

    def test_replay_after_cancel_before_any_work_and_midpage(self):
        expected = self.search()
        for calls in [0,1,2,4]:
            check = iter([False]*calls+[True])
            page = self.search(cancelled=lambda check=check:next(check))
            self.assertEqual(page['limits'],['cancelled'])
            self.assertTrue(page['pending']['active'])
            with Reader(self.db) as r:
                next_page = r.paths(self.src,self.dst,continuation=page['nextCursor'])
            self.assertEqual(page['paths']+next_page['paths'],expected['paths'])
            self.assertEqual(next_page['totalExamined'],expected['examined'])
            self.assertEqual(next_page['totalCycles'],1)
            self.assertEqual([e['id'] for e in next_page['cycleWitness']],['link-0','link-1'])
            self.assertFalse(next_page['truncated'])

    def test_time_budget_is_resumable(self):
        with patch('edgedb.traversal.monotonic', side_effect=[0,0,1]):
            first = self.search(timeout_ms=25)
        self.assertEqual(first['limits'],['time'])
        self.assertEqual(first['examined'],1)
        last = self.search(continuation=first['nextCursor'])
        self.assertEqual(last['paths'],self.search()['paths'])
        self.assertIsNone(last['nextCursor'])

    def test_scope_guard_and_bad_input(self):
        saved = self.search(limit=1)['nextCursor']
        for token in ('', 3, 'e30=.bad', saved[:-1], 'x'*2049, '!.abc', 'e30=.'+'0'*64):
            with self.subTest(token=str(token)[:50]), self.assertRaises(ValueError):
                self.search(continuation=token)
        for r in [self.reader, self.enterContext(Reader(self.db,'smg')),
                  self.enterContext(Reader(self.db,profile='unordered'))]:
            with self.assertRaises(ValueError):
                r.paths(self.src,self.dst if r!=self.reader else 'other:target',continuation=saved)
        for kw in [dict(applicable=True),dict(direction='usedBy'),dict(timeout_ms=0),
                   dict(timeout_ms=30001),dict(limit=101),dict(budget=0),dict(depth=65)]:
            with self.assertRaises(ValueError):
                self.search(continuation=saved,**kw)
        with Reader(self.db) as r:
            r.info['snapshot']='new generation'
            with self.assertRaises(ValueError):
                r.paths(self.src,self.dst,continuation=saved)

    def test_step_boundary_and_text_export(self):
        partial = self.search(depth=1)
        self.assertEqual(partial['pending']['example'],[self.src,'effect:dodge'])
        with self.assertRaisesRegex(ValueError,'Increase'):
            self.search(depth=1,continuation=partial['nextCursor'])
        cmd = ['paths','demo',self.src,self.dst,'--text']
        out = run(parser().parse_args(cmd+['--depth','1']),self.home)
        self.assertIn('Search incomplete',out)
        self.assertIn('--continuation '+partial['nextCursor'],out)
        final = run(parser().parse_args(cmd+['--continuation',partial['nextCursor']]),self.home)
        for text in ['trails[0].effect','trails[1].effect','Activation unknown','owner.track']:
            self.assertIn(text,final)

    def test_depth_ceiling_discloses_outstanding_work(self):
        self.reader.db.close()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.executemany("INSERT INTO edges(src,dst,label,verb,location,guard) VALUES (?,?,?,'uses','test','null')",
                           [(f't:{i}',f't:{i+1}',str(i)) for i in range(65)])
        with Reader(self.db) as r:
            at_limit = r.paths('t:0','t:14',depth=12)
            self.assertEqual(at_limit['limits'],['depth'])
            self.assertTrue(at_limit['truncated'])
            self.assertIsNotNone(at_limit['nextCursor'])
            found=r.paths('t:0','t:14',depth=14,continuation=at_limit['nextCursor'])
            self.assertEqual(len(found['paths'][0]['edges']),14)
            self.assertFalse(found['truncated'])
            stop=r.paths('t:0','t:65',depth=64,budget=5000)
            self.assertEqual(stop['limits'],['depth'])
            self.assertIsNone(stop['nextCursor'])
            self.assertEqual(stop['pending']['example'][-1],'t:64')
            self.assertEqual(at_limit['pending']['branches'],1)
            self.assertEqual(at_limit['pending']['example'][-1],'t:12')

    def test_disconnect_stops_live_traversal(self):
        started, closed, stopped = threading.Event(), threading.Event(), threading.Event()
        def wait_for_client(*args, **kwargs):
            started.set()
            closed.wait(3)
            result = dispatch(*args, **kwargs)
            if result['limits']==['cancelled'] and not result['examined']:
                stopped.set()
            return result
        with patch('edgedb.service.dispatch',side_effect=wait_for_client), server(self.home) as app:
            thread = threading.Thread(target=app.serve_forever,args=(0.025,),daemon=True)
            thread.start()
            try:
                with closing(http.client.HTTPConnection('127.0.0.1',app.server_port,timeout=5)) as c:
                    c.request('GET','/api/paths?catalog=demo&start=event:smg&end=effect:missing')
                    self.assertTrue(started.wait(3))
                closed.set()
                self.assertTrue(stopped.wait(3))
            finally:
                closed.set()
                app.shutdown()
                thread.join(3)

    def test_cli_token_resumes_over_loopback(self):
        args = ['paths','demo',self.src,self.dst,'--limit','1']
        first = run(parser().parse_args(args),self.home)
        self.assertEqual(first['limits'],['results'])
        saved = first['nextCursor']
        app = self.enterContext(server(self.home))
        thread = threading.Thread(target=app.serve_forever,args=(0.025,),daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(app.shutdown)
        def fetch(token):
            with closing(http.client.HTTPConnection('127.0.0.1',app.server_port,timeout=5)) as c:
                params = dict(catalog='demo',start=self.src,end=self.dst,continuation=token,
                              budget=10,limit=1,scenario='unknown',profile='default',
                              timeout_ms=2000,applicable='false',depth=5,direction='uses')
                c.request('GET','/api/paths?'+urlencode(params))
                response = c.getresponse()
                return response.status,json.loads(response.read())
        self.assertEqual(fetch(saved[:-1])[0],400)
        status,body = fetch(saved)
        self.assertEqual(status,200)
        self.assertEqual(body,run(parser().parse_args(args+['--continuation',saved]),self.home))
        self.assertEqual(first['paths']+body['paths'],self.search()['paths'])
        self.assertFalse(body['truncated'])
