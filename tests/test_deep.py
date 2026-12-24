"""Full-scan integration tests require no installed game or decoder."""
from contextlib import closing
from pathlib import Path
import sqlite3
from struct import pack_into
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from edgedb import deep, publication, stock
from edgedb.query import Reader
from edgedb.storage import current
from tests.test_headers import make_header, replace_u32
from tests.test_imports import wrap
from tests.test_media import bank_header


class FullScan(unittest.TestCase):
    def setUp(self):
        from tests.game_fixture import use_fixture
        use_fixture(self)
        folder = Path(self.enterContext(TemporaryDirectory(dir=Path(__file__).parent)))
        self.home = folder/'catalog'
        self.game = folder/'game'
        self.content = self.game/'archive/pc/content'
        self.content.mkdir(parents=True)
        for mod in [stock,deep,publication]:
            self.enterContext(patch.object(mod,'check_space'))

    def add(self, name, block, key=56):
        # The one-row RDAR fixture stores the first file 28 bytes into the index.
        data = bytearray(wrap(block))
        pack_into('<Q',data,40+len(block)+28,key)
        (self.content/name).write_bytes(data)

    def start(self):
        stock.scan(self.home,'test',self.game)
        return current(self.home,'test')

    def run_scan(self, **options):
        options.setdefault('strict_correspondence',False)
        return publication.deepen(self.home,'test',self.game,**options)

    def test_full_coverage_across_copies_resume_and_reverse(self):
        for index, version in enumerate((191,192,193,195)):
            self.add(str(index)+'.archive',replace_u32(make_header(),4,version))
        self.add('sound.archive',b'RIFF1234WAVE',key=57)
        prior = self.start()
        self.assertTrue(self.run_scan(stop=2)['paused'])
        self.assertEqual(current(self.home,'test'),prior)
        ticks = []
        info = self.run_scan(tick=lambda sid,*_:ticks.append(sid))
        self.assertEqual(ticks,[3,4,5])
        self.assertEqual(info['deep']['checked'],5)
        self.assertEqual(info['deep']['decoded'],4)
        self.assertEqual(info['deep']['other'],1)
        self.assertEqual(info['deep']['media']['noTable'],1)
        self.assertEqual((info['imports'],info['deep']['embedded'],info['missingImports']),(12,4,2))
        with Reader(current(self.home,'test')) as r:
            d = r.inspect('56',limit=2)
            self.assertEqual(len(d['headerRows']),4)
            self.assertEqual(d['resolution'],'ambiguous')
            self.assertEqual(d['totals']['uses'],{'entries':12,'distinct':6})
            self.assertEqual(r.inspect('57')['headerRows'][0]['kind'],'RIFF audio')
            rows = r.neighbors('56','uses')['matches']
            self.assertEqual(len(set(e['id'] for e in rows)),12)
            self.assertEqual(len(set(e['target'] for e in rows if e['relation']=='embeds')),4)
            for edge in rows:
                self.assertIn(edge,r.neighbors(edge['target'],'usedBy')['matches'])
                self.assertEqual(edge['evidence'],'CR2W header')
            self.assertEqual(r.inspect(rows[0]['target'],1)['totals']['usedBy']['entries'],4)
        self.assertEqual(self.run_scan()['snapshot'],info['snapshot'])

    def test_pause_point_must_exist(self):
        self.add('single.archive', make_header())
        prior = self.start()
        with self.assertRaisesRegex(ValueError, 'Pause'):
            self.run_scan(stop=2)
        self.assertEqual(current(self.home,'test'),prior)

    def test_empty_header_and_raw_media_are_distinct(self):
        block = replace_u32(make_header(),68,0)
        self.add('first.archive',replace_u32(block,116,0))
        self.add('sample.archive',b'KB2j0123456789abcdef',key=654)
        self.start()
        info = self.run_scan()
        self.assertEqual((info['deep']['zero'],info['deep']['other']),(1,1))
        with Reader(current(self.home,'test')) as r:
            empty = r.inspect('56')
            self.assertEqual(empty['header']['imports'],0)
            self.assertEqual(empty['fieldCoverage'],'not-scanned')
            self.assertIn('Other links may exist in fields or scripts',empty['report'])
            self.assertIsNone(r.inspect('654')['header'])

    def test_two_external_slots_survive_both_search_directions(self):
        self.add('duplicate.archive',make_header(embedded_import=3))
        self.start()
        self.run_scan()
        with Reader(current(self.home,'test')) as r:
            key = r'base\shared.mesh'
            target = r.inspect(key)
            self.assertEqual(target['resolution'],'absent-in-scope')
            self.assertEqual(target['totals']['usedBy'],dict(entries=2,distinct=1))
            expected = target['usedBy']
            self.assertEqual([e['import']['ordinal'] for e in expected],[0,1])
            self.assertEqual([e['import']['flags'] for e in expected],[0,4])
            self.assertEqual(expected[1]['import']['offset']-expected[0]['import']['offset'],8)
            for start,end,direction in [('56',key,'uses'),(key,'56','usedBy')]:
                first = r.paths(start,end,direction=direction,limit=1)
                second = r.paths(start,end,direction=direction,continuation=first['nextCursor'])
                found = [p['edges'][0] for p in first['paths']+second['paths']]
                self.assertEqual(found,expected)

    def test_external_names_and_numeric_identities_are_separate(self):
        self.add('audio.archive',bank_header(),key=1000)
        self.add('plain.archive',br'[{"ResourcePath":"Base\\test.bnk"}]',key=314)
        self.add('other.archive',b'RIFF1234WAVE',key=int(deep.depot_id(r'base\test.bnk')))
        self.start()
        info = self.run_scan()
        self.assertEqual(info['deep']['media']['inspected'],2)
        self.assertEqual(info['deep']['media']['candidates'],1)
        with Reader(current(self.home,'test')) as r:
            result = r.inspect('314')['uses'][0]
            self.assertEqual(result['evidence'],'Media table')
            self.assertEqual(r.inspect(result['target'])['resolution'],'absent-in-scope')
            self.assertEqual(r.inspect(result['media']['candidate'])['resolution'],'selected')
            bank = r.inspect('1000')['uses'][0]
            self.assertEqual(bank['target'],'wwise.bank:4294967295')
            self.assertEqual(r.inspect(bank['target'])['resolution'],'audio-id')
            self.assertEqual(r.inspect('4294967295')['resolution'],'absent-in-scope')

    def test_failure_does_not_publish_or_overwrite(self):
        self.add('malformed.archive',b'CR2Wbad')
        prior = self.start()
        with self.assertRaisesRegex(ValueError,'failures'):
            self.run_scan()
        self.assertEqual(current(self.home,'test'),prior)
        path = deep.collect(self.home,'test',self.game)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute('SELECT status FROM result').fetchone()[0],'failed')
        with self.assertRaisesRegex(ValueError,'failures'):
            self.run_scan()

    def test_incomplete_inspection_cannot_publish(self):
        self.add('first.archive',make_header())
        self.add('second.archive',make_header())
        prior = self.start()
        self.run_scan(stop=1)
        with self.assertRaises(ValueError):
            publication.publish(self.home,'test',self.game,strict_correspondence=False)
        self.assertEqual(current(self.home,'test'),prior)
        self.assertEqual(self.run_scan()['deep']['checked'],2)

    def test_changed_inventory_rejected(self):
        self.add('first.archive',make_header())
        prior = self.start()
        self.add('first.archive',make_header(),key=67)
        with self.assertRaisesRegex(ValueError,'differs'):
            self.run_scan()
        self.assertEqual(current(self.home,'test'),prior)

    def test_unreadable_media_is_recorded_and_published(self):
        self.add('good.archive',make_header())
        self.add('broken.archive',b'BKHD\x00\x00\x00\x00',key=77)
        self.start()
        info = self.run_scan()
        self.assertEqual(info['deep']['media']['failed'],1)
        self.assertEqual(info['deep']['failed'],1)
        with Reader(current(self.home,'test')) as r:
            page = r.inspect('77')
            self.assertEqual(page['headerRows'][0]['status'],'failed')
            self.assertEqual(page['headerRows'][0]['reason'],'Invalid Wwise bank structure')
