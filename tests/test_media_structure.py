from contextlib import closing
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from struct import pack
import tempfile
import unittest
import zlib

from edgedb.media_structure import VERSION, inspect_structure, media_summary, opus_spans, read_media
from tests.test_media import chunk, bank_header
from tools.index_media import DDL


def wave(logical, stored):
    fmt = chunk(b'fmt ', pack('<HHIIHH', 1, 2, 48000, 192000, 4, 16))
    return b'RIFF' + pack('<I', 36 + logical) + b'WAVE' + fmt + b'data' + pack('<I', logical) + bytes(stored)


class RestrictedReader(BytesIO):
    def __init__(self, data, forbidden):
        super().__init__(data)
        self.forbidden = forbidden

    def read(self, count=-1):
        if count < 0 or any(self.tell() < end and self.tell() + count > start for start, end in self.forbidden):
            raise AssertionError('Read media payload')
        return super().read(count)


class StructureTests(unittest.TestCase):
    def check_spans(self, result, size):
        end = unknown = 0
        for path, _, at, length, kind, _ in result['fields']:
            self.assertEqual(at, end, path)
            end += length
            if kind == 'opaque':
                unknown += length
        self.assertEqual(end, size)
        self.assertEqual(unknown, result['unknownBytes'])

    def test_standalone_riff_skips_audio_and_preserves_relative_offsets(self):
        data = wave(7, 7)
        stream = RestrictedReader(b'xx' + data + b'tail', [(46, len(data) + 2)])
        result = inspect_structure(stream, 2, len(data), 'RIFF audio')
        self.check_spans(result, len(data))
        self.assertEqual(result['unknownBytes'], 7)
        self.assertIn(('wave.chunks[0].sampleRate', 'Uint32', 24, 4, 'scalar', 48000), result['fields'])
        with self.assertRaises(ValueError):
            inspect_structure(stream, 2, len(data) - 1, 'RIFF audio')

    def test_opus_logical_and_stored_lengths_are_distinct(self):
        table = (b'SND \x02\x00\x00\xf0\x00\x00\x00\x00' + pack('<II', 2, 0) +
                 pack('<IIHHIIHHIIII', 1, 2, 5, 5, 0, 47, 44, 44, 47, 50, 124, 244))
        spans = next(iter(opus_spans(BytesIO(table), 0, len(table)).values()))
        self.assertEqual(spans, [(0, 47, 44, 124), (47, 50, 44, 244)])
        data = wave(80, 3) + wave(200, 6)
        stream = RestrictedReader(data, [(44, 47), (91, 97)])
        result = inspect_structure(stream, 0, len(data), 'RIFF audio', spans)
        self.assertEqual(result['root'], 'Opus container')
        self.assertEqual(result['unknownBytes'], 9)
        self.check_spans(result, len(data))
        with self.assertRaisesRegex(ValueError, 'RIFF header'):
            inspect_structure(stream, 0, len(data), 'RIFF audio')
        with self.assertRaisesRegex(ValueError, 'Opus index'):
            inspect_structure(stream, 0, len(data), 'RIFF audio', [(0, 47, 45, 124)])

    def test_bank_sections_skip_embedded_audio(self):
        prefix = bank_header() + chunk(b'DIDX', pack('<III', 1, 0, 6))
        data = prefix + chunk(b'DATA', bytes(6)) + chunk(b'HIRC', pack('<I', 0))
        stream = RestrictedReader(data, [(len(prefix) + 8, len(prefix) + 14)])
        result = inspect_structure(stream, 0, len(data), 'Wwise bank')
        self.check_spans(result, len(data))
        self.assertEqual(result['unknownBytes'], 46)
        self.assertEqual([f[-1] for f in result['fields'] if f[1] == 'FourCC'],
                         ['BKHD', 'DIDX', 'DATA', 'HIRC'])

    def test_video_and_icu_avoid_payload_reads(self):
        data = b'KB2j' + pack('<10I', 80, 1, 21, 1, 800, 600, 30, 1, 0, 0) + bytes(44)
        stream = RestrictedReader(data, [(44, len(data))])
        result = inspect_structure(stream, 0, len(data), 'Bink video')
        self.check_spans(result, len(data))
        self.assertEqual(result['unknownBytes'], 48)
        with self.assertRaisesRegex(ValueError, 'Bink'):
            inspect_structure(stream, 0, len(data) - 1, 'Bink video')
        data = (pack('<HHH', 24, 0x27DA, 20) + bytes(6) + b'CmnD' +
                pack('<IIIII', 1, 3, 1, 12, 16) + bytes(4) + bytes(16))
        stream = RestrictedReader(data, [(40, len(data))])
        self.check_spans(inspect_structure(stream, 0, len(data), 'ICU data'), len(data))

    def test_unrecognized_signature_does_not_consume_bytes(self):
        result = inspect_structure(RestrictedReader(b'', [(0, 123)]), 0, 123, 'unknown')
        self.assertEqual(result['status'], 'unsupported')
        self.assertEqual(result['unknownBytes'], 123)

    def test_reader_requires_exact_catalog_snapshot_and_owner(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.assertIsNone(read_media(home, 'stock', 'abc', 1, 2))
        folder = home / 'structures'
        folder.mkdir()
        with closing(sqlite3.connect(folder / 'media.sqlite')) as db:
            db.executescript(DDL)
            db.execute('INSERT INTO catalogs VALUES (?,?,?,?)', ('stock', 'abc', VERSION, '{"checked":1}'))
            fields = [['sample', 'Uint32', 0, 4, 'scalar', 6]]
            db.execute('INSERT INTO media VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                       ('stock', 1, 2, 'depot:12', 123, 4, 'example', 'mapped', 0, '',
                        zlib.compress(json.dumps(fields).encode())))
            db.commit()
        self.assertEqual(media_summary(home, 'stock', 'abc')['checked'], 1)
        self.assertFalse(media_summary(home, 'stock', 'def'))
        self.assertIsNone(read_media(home, 'stock', 'def', 1, 2))
        self.assertIsNone(read_media(home, 'stock', 'abc', 1, 3))
        self.assertEqual(read_media(home, 'stock', 'abc', 1, 2)['fields'][0]['value'], 6)
