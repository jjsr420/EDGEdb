"""Non-CR2W stock structures. All byte positions are resource-relative.

Opaque spans account for skipped bytes without persisting media payloads.
An Opus entry's on-disk interval comes from its index, never its logical
RIFF length. Its header dimensions must match the index independently.
"""
from collections import defaultdict
from contextlib import closing
import json
from struct import unpack_from, calcsize
import zlib

from .media import inspect_media, opus_candidate
from .names import depot_id
from .storage import open_readonly

VERSION = 'media-structure-1'
KEYS = ('path', 'type', 'offset', 'size', 'kind', 'value')
REASONS = {
    'RIFF audio': 'Audio samples and unparsed chunk contents remain opaque.',
    'Opus container': 'Compressed audio stays opaque. Stored spans use the Opus index and match each logical RIFF header.',
    'Wwise bank': 'Bank tables and section bounds only. Event behavior and embedded audio remain opaque.',
    'Audio index': 'Array locations mapped. Trailing words have no verified interpretation.',
    'ICU data': 'Package header and directory mapped. Locale records remain opaque.',
    'Bink video': 'Header only. Frame data, tracks and playback remain uninspected.',
}


class _Layout:
    def __init__(self, stream, pos, size):
        if pos < 0 or size <= 0:
            raise ValueError('Invalid media segment')
        self.stream, self.pos, self.size = stream, pos, size
        self.fields, self.end, self.unknown = [], 0, 0

    def read(self, at, size):
        if at < 0 or size < 0 or size > 8 * 1024 * 1024 or at + size > self.size:
            raise ValueError('Invalid metadata span')
        self.stream.seek(self.pos + at)
        data = self.stream.read(size)
        if len(data) != size:
            raise ValueError('Truncated metadata')
        return data

    def field(self, path, typ, at, size, value, kind='scalar'):
        if at != self.end or size < 0 or at + size > self.size:
            raise ValueError(f'Non-contiguous or out-of-range metadata at {path}')
        self.fields.append((path, typ, at, size, kind, value))
        self.end += size

    def skip(self, path, end):
        if end != self.end:
            count = end - self.end
            self.field(path, 'bytes', self.end, count, None, 'opaque')
            self.unknown += count

    def words(self, prefix, fmt, names):
        size = calcsize('<' + fmt)
        values = unpack_from('<' + fmt, self.read(self.end, size))
        for name, code, value in zip(names.split(), fmt, values, strict=True):
            self.field(prefix + name, {'B': 'Uint8', 'H': 'Uint16', 'I': 'Uint32'}[code],
                       self.end, calcsize('<' + code), value)
        return values


def opus_spans(stream, pos, size):
    """Return verified index intervals keyed by the candidate container depot ID."""
    result = inspect_media(stream, pos, size, 'Audio index')
    if result['status'] != 'inspected':
        raise ValueError(result['summary'])
    n = len(result['numeric'])
    stream.seek(pos + 20 + n * 10)
    bounds = stream.read(n * 10)
    if len(bounds) != n * 10:
        raise ValueError('Truncated Opus dimensions')
    groups = defaultdict(list)
    for i, item in enumerate(result['numeric']):
        header = unpack_from('<H', bounds, i * 2)[0]
        logical = unpack_from('<I', bounds, n * 6 + i * 4)[0]
        if not 12 <= header <= min(logical, item['size']):
            raise ValueError('Invalid Opus header dimensions')
        groups[item['container']].append((item['position'], item['size'], header, logical))
    return {'depot:' + depot_id(opus_candidate(k)): v for k, v in groups.items()}


def _riff(layout, start, stored, header, logical, prefix):
    end = start + stored
    if end > layout.size or start != layout.end or stored < 12:
        raise ValueError('Invalid RIFF interval')
    data = layout.read(start, 12)
    declared = unpack_from('<I', data, 4)[0]
    if data[:4] != b'RIFF' or data[8:] != b'WAVE' or declared + 8 != logical:
        raise ValueError('RIFF header disagrees with its interval')
    layout.field(prefix + 'signature', 'FourCC', start, 4, 'RIFF')
    layout.field(prefix + 'logicalSizeMinus8', 'Uint32', start + 4, 4, declared)
    layout.field(prefix + 'format', 'FourCC', start + 8, 4, 'WAVE')
    for i in range(256):
        at = layout.end
        if at == end:
            break
        if at + 8 > (start + header if header else end):
            raise ValueError('Truncated RIFF chunk header')
        raw, size = unpack_from('<4sI', layout.read(at, 8))
        tag = raw.decode('ascii')
        key = f'{prefix}chunks[{i}].'
        layout.field(key + 'tag', 'FourCC', at, 4, tag)
        layout.field(key + 'logicalSize', 'Uint32', at + 4, 4, size)
        body_end = at + 8 + size
        if header and raw == b'data':
            if at + 8 != start + header or body_end != start + logical:
                raise ValueError('Opus index and RIFF data disagree')
            layout.skip(key + 'compressedAudio', end)
            return
        if body_end > (start + header if header else end):
            raise ValueError('RIFF chunk exceeds its interval')
        if raw == b'fmt ' and size >= 16:
            layout.words(key, 'HHIIHH', 'formatTag channels sampleRate bytesPerSecond blockAlign bitsPerSample')
        layout.skip(key + 'body', body_end)
        if size % 2 and body_end < end:
            layout.skip(key + 'padding', body_end + 1)
    if layout.end != end or header:
        raise ValueError('Incomplete RIFF structure')


def _bank(layout, result):
    items = {item['offset']: item for item in result['numeric']}
    i = 0
    while layout.end < layout.size:
        at = layout.end
        raw, size = unpack_from('<4sI', layout.read(at, 8))
        prefix = f'bank.sections[{i}].'
        layout.field(prefix + 'tag', 'FourCC', at, 4, raw.decode('ascii'))
        layout.field(prefix + 'size', 'Uint32', at + 4, 4, size)
        end = at + 8 + size
        if raw == b'BKHD':
            layout.words(prefix, 'II', 'version bankId')
        elif raw == b'DIDX':
            layout.field(prefix + 'entries', 'mediaId, offset, size', layout.end, size, size // 12, 'array')
        elif raw == b'STID':
            _, count = layout.words(prefix, 'II', 'category count')
            for index in range(count):
                item = items[layout.end]
                layout.field(f'{prefix}names[{index}]', 'bank ID and name', layout.end,
                             5 + len(item['name'].encode('utf8')), item['id'], 'record')
        elif raw == b'HIRC' and size >= 4:
            layout.words(prefix, 'I', 'objectCount')
        layout.skip(prefix + 'body', end)
        i += 1


def _icu(layout):
    header, magic, info = layout.words('icu.', 'HHH', 'headerSize magic infoSize')
    layout.skip('icu.reserved', 8)
    endian, _, _ = layout.words('icu.', 'BBB', 'bigEndian charsetFamily charWidth')
    layout.skip('icu.reservedByte', 12)
    if (magic != 0x27DA or info < 20 or header < 4 + info or endian or
            layout.read(12, 8) != b'CmnD\x01\0\0\0'):
        raise ValueError('Unrecognized ICU package header')
    layout.field('icu.format', 'FourCC', 12, 4, 'CmnD')
    layout.words('icu.', 'II', 'formatVersion dataVersion')
    layout.skip('icu.headerRemainder', header)
    count, = layout.words('icu.', 'I', 'entryCount')
    if not 0 < count <= 100_000:
        raise ValueError('Invalid ICU item count')
    directory = layout.read(layout.end, count * 8)
    first = unpack_from('<I', directory, 4)[0]
    previous = -1
    for index in range(count):
        name, item = unpack_from('<II', directory, index * 8)
        if not (4 + count * 8 <= name < first <= item < layout.size - header and previous < item):
            raise ValueError('Invalid ICU directory offset')
        previous = item
        for label, value in [('name', name), ('data', item)]:
            layout.field(f'icu.entries[{index}].{label}Offset', 'Uint32', layout.end, 4, value)
    layout.skip('icu.names', header + first)
    for index in range(count):
        end = layout.size if index + 1 == count else header + unpack_from('<I', directory, index * 8 + 12)[0]
        layout.skip(f'icu.entries[{index}].data', end)


def inspect_structure(stream, pos, size, kind, entries=None):
    """Emit contiguous, nonoverlapping fields. Bytes skipped are accounted once."""
    layout = _Layout(stream, pos, size)
    if kind == 'RIFF audio':
        if entries is None:
            _riff(layout, 0, size, None, size, 'wave.')
        else:
            kind = 'Opus container'
            for index, entry in enumerate(entries):
                _riff(layout, *entry, f'entries[{index}].')
    elif kind == 'Bink video':
        signature = layout.read(0, 4)
        if signature[:3] not in (b'KB2', b'BIK'):
            raise ValueError('Invalid Bink signature')
        layout.field('bink.signature', 'FourCC', 0, 4, signature.decode('ascii'))
        length, frames, largest = layout.words('bink.', 'III', 'sizeMinus8 frames largestFrame')
        layout.skip('bink.headerWord16', 20)
        width, height, num, den, _, _ = layout.words('bink.', 'IIIIII',
            'width height frameRateNumerator frameRateDenominator flags audioTracks')
        if length + 8 != size or not all((frames, width, height, num, den)) or largest > size:
            raise ValueError('Invalid Bink dimensions or length')
        layout.skip('bink.remainder', size)
    elif kind == 'ICU data':
        _icu(layout)
    elif kind in ('Audio index', 'Wwise bank', 'Plain JSON'):
        result = inspect_media(stream, pos, size, kind)
        if result['status'] != 'inspected':
            raise ValueError(result['summary'])
        if kind == 'Wwise bank':
            _bank(layout, result)
        elif kind == 'Audio index':
            layout.field('opus.signature', 'FourCC', 0, 4, 'SND ')
            _, _, count, _ = layout.words('opus.', 'IIII', 'versionWord reserved entryCount trailerWords')
            for name, width in [('mediaId', 4), ('container', 2), ('offset', 4),
                                ('headerSize', 2), ('storedSize', 4), ('logicalSize', 4)]:
                layout.field('opus.' + name, f'Uint{width*8}', layout.end, count * width, count, 'array')
            layout.skip('opus.trailer', size)
        else:
            layout.field('resourcePaths', 'JSON records', 0, size, len(result['links']), 'array')
    else:
        layout.skip('unrecognized', size)
        return dict(root=kind, fields=layout.fields, status='unsupported', unknownBytes=size,
                    reason='No structure reader for this signature.')
    if layout.end != size:
        raise ValueError('Resource bytes not fully accounted for')
    return dict(root=kind, fields=layout.fields, status='partial' if layout.unknown else 'mapped',
                unknownBytes=layout.unknown, reason=REASONS.get(kind, 'Resource path array validated.'))


def _query(home, catalog, snapshot, query, args=()):
    path = home / 'structures' / 'media.sqlite'
    if not path.is_file():
        return None
    with closing(open_readonly(path)) as db:
        return db.execute(query + ' WHERE catalog=? AND snapshot=? AND version=?',
                          (*args, catalog, snapshot, VERSION)).fetchone()


def media_summary(home, catalog, snapshot):
    row = _query(home, catalog, snapshot, 'SELECT summary FROM catalogs')
    return json.loads(row['summary']) if row else {}


def read_media(home, catalog, snapshot, sid, ordinal):
    row = _query(home, catalog, snapshot, '''SELECT * FROM catalogs JOIN
                 (SELECT * FROM media WHERE sid=? AND ordinal=?) USING (catalog)''', (sid, ordinal))
    if not row:
        return None
    fields = [dict(zip(KEYS, f, strict=True)) for f in json.loads(zlib.decompress(row['fields']))]
    return dict(root=row['root'], fields=fields, status=row['status'], unknownBytes=row['unknownBytes'],
                reason=row['reason'], size=row['size'], catalog=catalog, snapshot=snapshot,
                sid=sid, ordinal=ordinal, key=row['k'], version=VERSION, archiveOffset=row['offset'])
