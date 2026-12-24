"""Shared CR2W import reader and optional targeted inspection of unambiguous IDs."""
from collections import defaultdict
from hashlib import sha256
import json
import sqlite3
from struct import unpack_from

from .names import decode_kark, depot_id
from .rdar import read_archive

MAX_BLOCK = 64 * 1024 * 1024
MAX_PILOT = 32
VERSION = 'cr2w-v191-195-2'
STRIDES = (1,8,8,16,24,24,16)


def parse_header(block):
    """Return import metadata only. Embedded names are local to their owner."""
    if len(block) < 160 or len(block) > MAX_BLOCK or block[:4] != b'CR2W':
        raise ValueError('Expected a bounded CR2W first segment')
    version, flags = unpack_from('<II',block,4)
    # Older vegetation brushes in the shipped world use this same table layout.
    if version not in (191, 192, 193, 194, 195):
        raise ValueError(f'Unsupported CR2W version {version}')
    objects_end, buffers_end = unpack_from('<II',block,24)
    if not 160 <= objects_end <= len(block) or buffers_end < objects_end:
        raise ValueError('Invalid CR2W object bounds')
    tables = [unpack_from('<II',block,40+12*i) for i in range(10)]
    if any(n for _,n in tables[7:]):
        raise ValueError('Unknown CR2W tables')
    stop = 160
    for i,stride in enumerate(STRIDES):
        pos, count = tables[i]
        if count:
            if pos < stop or pos + count*stride > objects_end:
                raise ValueError('Invalid CR2W table bounds')
            stop = pos + count*stride
    string_start, length = tables[0]
    end = string_start + length
    def string(relative):
        at = string_start + relative
        if at >= end or (relative and block[at-1] != 0):
            raise ValueError('Invalid CR2W string reference')
        stop = block.find(b'\0',at,min(end,at+65537))
        if stop == -1:
            raise ValueError('Unterminated or oversized string')
        return block[at:stop].decode('utf8')
    name_start, name_count = tables[1]
    imp_start, imp_count = tables[2]
    owner_start, owner_count = tables[6]
    if imp_count > 65536 or owner_count > 65536:
        raise ValueError('Import or embedded count exceeds the header limit')
    imports = []
    for i in range(imp_count):
        pos = imp_start+8*i
        path, name, bits = unpack_from('<IHH',block,pos)
        if name >= name_count:
            raise ValueError('Invalid CR2W import class index')
        class_name = string(unpack_from('<I',block,name_start+name*8)[0])
        value = string(path)
        if not value:
            raise ValueError('Empty CR2W import path')
        imports.append(dict(path=value, ordinal=i, offset=pos, flags=bits,
                            className=class_name, embedded=[]))
    for i in range(owner_count):
        index, chunk, path_id = unpack_from('<IIQ',block,owner_start+16*i)
        if not 1 <= index <= imp_count or chunk >= tables[4][1]:
            raise ValueError('Invalid CR2W embedded owner')
        imports[index-1]['embedded'].append(dict(chunk=chunk,pathHash=str(path_id)))
    return dict(version=version, flags=flags, imports=imports)


def first_block(stream, archive, provider):
    segment = provider['segLo']
    if segment >= archive.segment_count or archive.rows[provider['ordinal']][3] != segment:
        raise ValueError('Segment does not match catalog')
    stream.seek(archive.index_offset + 28 + 56*len(archive.rows) + 16*segment)
    record = stream.read(16)
    if len(record) != 16:
        raise ValueError('Truncated segment entry')
    pos, stored, raw = unpack_from('<QII',record)
    if not (0 < stored <= MAX_BLOCK and 0 < raw <= MAX_BLOCK and pos+stored <= archive.size):
        raise ValueError('First segment outside header pilot budget')
    stream.seek(pos)
    data = stream.read(stored)
    if len(data) != stored:
        raise ValueError('Truncated first segment')
    if data[:4] == b'KARK':
        if int.from_bytes(data[4:8], 'little') != raw:
            raise ValueError('KARK and RDAR sizes disagree')
        return decode_kark(data, MAX_BLOCK)
    if raw != stored:
        raise ValueError('Unknown archive compression')
    return data


def index_headers(db, base, requested):
    """Stage all requested imports in the caller's transaction. Replace partial pilot data."""
    if not 1 <= len(requested) <= MAX_PILOT:
        raise ValueError('Select between 1 and 32 unique resources for a header pilot')
    groups = defaultdict(list)
    db.row_factory = sqlite3.Row
    try:
        for key in requested:
            rows = db.execute('SELECT p.*,s.name,s.idx FROM providers p JOIN sources s '
                              'ON s.id=p.sid WHERE k=? LIMIT 2',(key,)).fetchall()
            if len(rows) != 1:
                raise ValueError(f'{key} requires one unambiguous stock provider')
            groups[rows[0]['name']].append(rows[0])
    finally:
        db.row_factory = None
    receipts = {}
    for source, items in groups.items():
        path = base / source
        archive = read_archive(path)
        if archive.index_sha256 != items[0]['idx']:
            raise ValueError('Stock index changed during the pilot')
        with path.open('rb') as stream:
            for item in items:
                key = item['k']
                block = first_block(stream, archive, item)
                header = parse_header(block)
                receipts[key] = dict(version=header['version'], flags=header['flags'], source=source,
                                     ordinal=item['ordinal'], segmentSha256=sha256(block).hexdigest(),
                                     imports=len(header['imports']),
                                     embedded=sum(len(r['embedded']) for r in header['imports']))
                for imp in header['imports']:
                    i = imp['ordinal']
                    link = f"cr2w-{item['sid']}-{item['ordinal']}-{i}"
                    verb = 'embeds' if imp['embedded'] else 'imports'
                    # Embedded targets reuse the published deep-ledger identity:
                    # the host archive row, then the import ordinal.
                    target = (f'embedded:{item["sid"]}:{item["ordinal"]}:{i}' if imp['embedded']
                              else 'depot:' + depot_id(imp['path']))
                    location = (f"{source} · row {item['ordinal']} · imports[{i}] · "
                                f"offset {imp['offset']} · flags {imp['flags']}")
                    db.execute('INSERT OR IGNORE INTO names VALUES(?,?,?)',
                               (target,imp['path'],'CR2W ' + key))
                    db.execute('INSERT INTO edges(src,dst,sid,ordinal,pos,label,verb,location,guard) '
                               'VALUES(?,?,?,?,?,?,?,?,?)',
                               (key,target,item['sid'],item['ordinal'],i,link,verb,location,json.dumps(imp)))
    return receipts
