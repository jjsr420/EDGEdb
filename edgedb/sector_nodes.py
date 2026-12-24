"""Offline sector placements. The appendix links NodeIdx to a CR2W handle.

Each v68 placement occupies 144 bytes in the decoded nodeData buffer. Coordinates
and quaternions retain the file's axes, precision and ordering. The time-of-day
mask and patch value are stored facts, without a runtime activation inference.
"""
from array import array
from bisect import bisect_right
from collections import Counter
from contextlib import closing
import json
import math
from pathlib import Path
import re
from struct import Struct, unpack_from
import sys
import zlib

from .headers import MAX_BLOCK
from .names import depot_id
from .storage import open_readonly

VERSION = 'sector-nodes-1'
ROOT = 'worldStreamingSector'
ROW = Struct('<20f5Q2fIB11s')
# Decoded typed values only. The single packed flag word becomes four columns.
INDEX_ROW = Struct('<20f4QIIBH2fIB')
PAGE = 256
FLAGS = ('BoostedToPrefabDistance', 'AllowForceStreamIn', 'IsInterior', 'NoCollision', 'Quest',
         'PrefabProxyMesh', 'Building', 'Decoration', 'Road', 'Terrain', 'VisualFluff',
         'IsExludedOnConsole', '2DCheck', 'Culling_IsCullable', 'Culling_IsForceCulledAlways',
         'Culling_IsForceCulledNearPeripheral', 'Culling_IsAdvertisementBillboardEntity',
         'GlobalIllumination', 'FallbackDrop', 'AllowDistanceBoosting', 'IsExludedOnNextGenConsoles')


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _vlq(block, at, stop):
    """RED signed VLQ uses six magnitude bits in the first byte."""
    _check(at < stop, 'Truncated sector count')
    lead = block[at]
    value = lead & 63
    more, shift = lead & 64, 6
    at += 1
    while more:
        _check(at < stop and shift <= 27, 'Invalid sector count')
        tail = block[at]
        value |= (tail & 127) << shift
        more = tail & 128
        shift += 7
        at += 1
    return (-value if lead & 128 else value), at


def node_ref_hash(text):
    """NodeRef omits # markers and semicolon aliases within each slash segment."""
    if not text:
        return '0'
    return depot_id(re.sub(r';[^/]*', '', text.replace('#', '')))


def sector_header(block):
    """Extract only the placement pointer and its exact lookup tables."""
    _check(160 <= len(block) <= MAX_BLOCK and block[:4] == b'CR2W', 'Expected a bounded CR2W')
    _check(unpack_from('<I', block, 4)[0] == 195, 'Unsupported sector CR2W version')
    strings, names, chunks, buffers = [unpack_from('<II', block, 40+12*i) for i in (0, 1, 4, 5)]
    for (start, count), width in zip((strings, names, chunks, buffers), (1, 8, 24, 24)):
        _check(160 <= start < start+count*width <= len(block), 'Invalid sector table')
    cache = {}

    def name(i):
        if i not in cache:
            _check(i < names[1], 'Sector name index out of range')
            pos = strings[0]+unpack_from('<I', block, names[0]+8*i)[0]
            end = block.find(b'\0', pos, min(sum(strings), pos+65536))
            _check(end > pos, 'Invalid sector name')
            cache[i] = block[pos:end].decode('utf8')
        return cache[i]

    kind, _, _, size, start = unpack_from('<HHIII', block, chunks[0])
    stop = start+size
    _check(name(kind) == ROOT and 160 < start < stop <= len(block) and not block[start],
           'Expected a streaming sector root')
    at = start+1
    meta = {}
    while at+2 <= stop and unpack_from('<H', block, at)[0]:
        _check(at+8 <= stop, 'Truncated sector field')
        key, typ, length = unpack_from('<HHI', block, at)
        _check(4 <= length <= stop-at-4, 'Sector field exceeds root')
        if name(key) == 'level' and length == 5:
            meta['level'] = block[at+8]
        if name(key) == 'category' and length == 6:
            meta['category'] = name(unpack_from('<H', block, at+8)[0])
        at += length+4
    at += 2
    _check(at+12 <= stop, 'Missing sector appendix')
    version, length, marker = unpack_from('<III', block, at)
    _check(version == 68 and length == stop-at-4, 'Unsupported sector appendix version or size')
    pointer = (marker & 0x7fffffff)-1
    _check(marker & 0x80000000 and 0 <= pointer < buffers[1], 'Missing external nodeData buffer')
    flags, _, position, stored, raw = unpack_from('<IIIII', block, buffers[0]+24*pointer)
    meta.update(version=version, pointerOffset=at+8, buffer=pointer, bufferFlags=flags,
                position=position, stored=stored, raw=raw)
    count, at = _vlq(block, at+12, stop)
    _check(0 <= count <= 524288 and at+count*4 <= stop, 'Invalid sector node count')
    meta['handleOffset'] = at
    handles = unpack_from(f'<{count}I', block, at)
    at += 4*count
    # Preserve aliases. Multiple slots can refer to the same object.
    chunks_by_slot, type_names = [], {}
    for handle in handles:
        _check(handle <= chunks[1], 'Invalid sector node handle')
        index = handle-1
        chunks_by_slot.append(index)
        if index >= 0 and index not in type_names:
            type_names[index] = name(unpack_from('<H', block, chunks[0]+24*index)[0])
    meta.update(chunks=chunks_by_slot, types={str(k): v for k, v in type_names.items()})
    nrefs, at = _vlq(block, at, stop)
    _check(0 <= nrefs <= 524288, 'Invalid sector NodeRef count')
    refs = {}
    for i in range(nrefs):
        pos = at
        n, at = _vlq(block, at, stop)
        length = -n if n < 0 else 2*n
        _check(0 <= length <= 65536 and at+length <= stop, 'Invalid sector NodeRef')
        text = block[at:at+length].decode('utf8' if n < 0 else 'utf-16le')
        at += length
        if text:
            refs.setdefault(node_ref_hash(text), []).append((i, pos, text))
    variants, at = _vlq(block, at, stop)
    _check(0 <= variants <= 524288 and at+4*variants+4 == stop, 'Invalid sector variant table')
    starts = unpack_from(f'<{variants}i', block, at)
    persistent = unpack_from('<i', block, stop-4)[0]
    _check(all(0 <= x <= raw//ROW.size for x in starts) and list(starts) == sorted(starts),
           'Invalid variant range')
    meta.update(nodeRefs=refs, refCount=nrefs, variants=starts, persistent=persistent)
    return meta


def _encode(value):
    return zlib.compress(json.dumps(value, separators=(',', ':'), ensure_ascii=False,
                                    allow_nan=False).encode(), 1)


def _inflate(data, maximum):
    stream = zlib.decompressobj()
    raw = stream.decompress(data, maximum+1)
    _check(len(raw) <= maximum and stream.eof and not stream.unused_data, 'Invalid sector index page')
    return raw


def _little_endian(values):
    if sys.byteorder != 'little':
        values.byteswap()
    return values


def pack_nodes(data, meta):
    """Validate records, split the packed values and compress column pages."""
    _check(len(data) == meta['raw'] <= MAX_BLOCK and len(data) % ROW.size == 0,
           'Invalid 144-byte sector record count')
    slots, refs = meta['chunks'], meta['nodeRefs']
    pages, indices = [], array('I')
    counts = Counter()
    lower, upper = [math.inf]*3, [-math.inf]*3
    active = set()
    padding = bytes(11)
    for start in range(0, len(data), PAGE*ROW.size):
        group = memoryview(data)[start:start+PAGE*ROW.size]
        out = bytearray(len(group)//ROW.size*INDEX_ROW.size)
        for index, row in enumerate(ROW.iter_unpack(group)):
            _check(row[-1] == padding, 'Nonzero sector record padding')
            bits = row[24]
            node = bits & 0x7ffff
            _check(node < len(slots), 'Sector placement node index outside handle table')
            flags, priority, mask = (bits >> 19) & 0x1fffff, (bits >> 40) & 255, bits >> 48
            INDEX_ROW.pack_into(out, index*INDEX_ROW.size, *row[:24], node, flags, priority, mask, *row[25:29])
            indices.append(node)
            active.add(node)
            if slots[node] < 0:
                counts['nullHandles'] += 1
            if row[21]:
                counts['globalIds'] += 1
                matches = refs.get(str(row[21]))
                if matches:
                    counts['resolvedNodeRefs' if len(matches) == 1 else 'ambiguousNodeRefs'] += 1
            if row[22]:
                counts['proxyMeshIds'] += 1
            if row[23]:
                counts['externalHashes'] += 1
            if row[28] not in (0, 1):
                counts['unknownGroups'] += 1
            if not all(map(math.isfinite, row[:20])) or not all(map(math.isfinite, row[25:27])):
                counts['nonFinite'] += 1
            for axis in (0, 1, 2):
                v = row[axis]
                if v < lower[axis] and math.isfinite(v):
                    lower[axis] = v
                if v > upper[axis] and math.isfinite(v):
                    upper[axis] = v
        # Transpose the decoded columns to make repeated transforms inexpensive.
        pages.append(zlib.compress(b''.join(out[i::INDEX_ROW.size] for i in range(INDEX_ROW.size)), 1))
    count = len(indices)
    counts.update(records=count, linked=count-counts['nullHandles'], nodes=len(slots), placedNodes=len(active),
                  nodeRefs=meta['refCount'], variants=len(meta['variants']), decodedBytes=len(data))
    if count and all(map(math.isfinite, lower+upper)):
        meta.update(minPosition=lower, maxPosition=upper)
    meta['counts'] = dict(counts)
    return _encode(meta), zlib.compress(_little_endian(indices).tobytes(), 1), pages


def _read_page(content, count):
    _check(0 < count <= PAGE, 'Invalid placement page size')
    n = INDEX_ROW.size
    columns = _inflate(content, count*n)
    _check(len(columns) == count*n, 'Truncated placement page')
    raw = bytearray(len(columns))
    for i in range(n):
        raw[i::n] = columns[i*count:(i+1)*count]
    return raw


def _record(meta, index, row):
    """Return JSON-safe setup values. All 64-bit IDs are decimal strings."""
    node, flags, priority, mask = row[24:28]
    _check(node < len(meta['chunks']), 'Invalid placement node slot')
    chunk = meta['chunks'][node]
    variant = bisect_right(meta['variants'], index)-1
    refs = meta['nodeRefs'].get(str(row[21]), []) if row[21] else []
    nonfinite = {}

    def number(name, value):
        if math.isfinite(value):
            return value
        nonfinite[name] = 'NaN' if math.isnan(value) else '+Infinity' if value > 0 else '-Infinity'
        return None

    def vector(name, values):
        return [number(f'{name}[{i}]', v) for i, v in enumerate(values)]

    result = dict(index=index, chunk=chunk if chunk >= 0 else None, type=meta['types'].get(str(chunk)),
                  offset=index*ROW.size, size=ROW.size, buffer=meta['buffer'], nodeIndex=node,
                  handleOffset=meta['handleOffset']+4*node, instanceIndex=row[30],
                  x=number('x', row[0]), y=number('y', row[1]), z=number('z', row[2]), w=number('w', row[3]),
                  orientation=vector('orientation', row[4:8]), scale=vector('scale', row[8:11]),
                  secondaryRefPointPosition=vector('secondaryRefPointPosition', row[11:14]),
                  streamingRefPoint=vector('streamingRefPoint', row[14:17]),
                  preboostStreamingRefPoint=vector('preboostStreamingRefPoint', row[17:20]),
                  patchedNode=str(row[20]), globalNodeId=str(row[21]), proxyMeshId=str(row[22]),
                  externalInplaceResourceHash=str(row[23]), nodeRef=refs[0][2] if len(refs)==1 else None,
                  externalTarget='depot:'+str(row[23]) if row[23] else None,
                  nodeRefIndex=refs[0][0] if len(refs)==1 else None,
                  nodeRefOffset=refs[0][1] if len(refs)==1 else None, nodeRefMatches=len(refs),
                  nodeFlags=flags, flagNames=[f for bit, f in enumerate(FLAGS) if flags & (1 << bit)],
                  streamingPriority=priority, todvisMask=mask,
                  secondaryRefPointDistance=number('secondaryRefPointDistance', row[28]),
                  streamingDistance=number('streamingDistance', row[29]),
                  dataGroup=row[31], dataGroupName={0: 'Base', 1: 'EP1'}.get(row[31]),
                  variantIndex=variant if variant >= 0 else None,
                  persistent=variant == meta['persistent'] if variant >= 0 else None)
    if nonfinite:
        result['nonFinite'] = nonfinite
    return result


def node_summary(home, catalog, snapshot):
    """Return counts only when both the catalog snapshot and decoder match."""
    path = Path(home)/'structures'/'nodes.sqlite'
    if not path.is_file():
        return None
    with closing(open_readonly(path)) as db:
        current = db.execute('SELECT summary FROM info WHERE catalog=? AND snapshot=? AND version=?',
                             (catalog, snapshot, VERSION)).fetchone()
        return json.loads(current[0]) if current else None


def read_nodes(home, catalog, snapshot, sid, ordinal, *, offset=0, limit=40, chunk=None):
    """Page placement order or the exact placements attached to one CR2W object.

    The offset argument counts filtered rows. Each result retains its absolute
    record index and byte offset in the decoded nodeData buffer. Handle and
    NodeRef offsets are relative to the decoded first CR2W segment.
    """
    _check(type(offset) is int and 0 <= offset < 2**63 and type(limit) is int and 1 <= limit <= 200,
           'Expected a nonnegative offset and a limit between 1 and 200')
    _check(chunk is None or type(chunk) is int and 0 <= chunk < 2**32, 'Invalid sector chunk')
    path = Path(home)/'structures'/'nodes.sqlite'
    if not path.is_file():
        return None
    with closing(open_readonly(path)) as db:
        result = db.execute('''SELECT s.k,s.sha AS headerSha,i.summary AS catalogInfo,d.dataId,d.metadata,d.counts,d.reason,
                   b.sha AS nodeSha,b.records FROM sectors s JOIN info i ON s.catalog=i.catalog
                   JOIN details d ON s.result=d.result LEFT JOIN buffers b ON d.dataId=b.id
                   WHERE s.catalog=? AND i.snapshot=? AND i.version=? AND s.sid=? AND s.ordinal=?''',
                            (catalog, snapshot, VERSION, sid, ordinal)).fetchone()
        if result is None:
            return None
        summary = dict(json.loads(result['counts']), key=result['k'], headerSha=result['headerSha'],
                       nodeSha=result['nodeSha'], version=VERSION, recordBytes=ROW.size)
        if result['reason']:
            return dict(status='failed', reason=result['reason'], total=0, offset=offset,
                        nextOffset=None, rows=[], summary=summary)
        meta = json.loads(_inflate(result['metadata'], MAX_BLOCK))
        n = result['records']
        _check(n == summary['records'] == meta['raw']//ROW.size, 'Sector count disagreement')
        for k in ('category', 'level', 'pointerOffset', 'buffer', 'bufferFlags', 'raw', 'stored',
                  'minPosition', 'maxPosition'):
            summary[k] = meta.get(k)
        summary.update(sectorVersion=meta['version'], persistentNodeIndex=meta['persistent'],
                       variantIndices=meta['variants'])
        if chunk is None:
            total = n
            selected = range(offset, min(n, offset+limit))
        else:
            slots = {i for i, target in enumerate(meta['chunks']) if target == chunk}
            selected, total = [], 0
            if slots:
                lookup = db.execute('SELECT nodeIndices FROM buffers WHERE id=?', (result['dataId'],)).fetchone()
                indices = _little_endian(array('I', _inflate(lookup[0], 4*n)))
                _check(len(indices) == n, 'Invalid slot lookup')
                for index, slot in enumerate(indices):
                    if slot in slots:
                        if offset <= total < offset+limit:
                            selected.append(index)
                        total += 1
        rows, previous = [], None
        audited = 'external' in json.loads(result['catalogInfo'])
        providers = {}
        for index in selected:
            page, local = divmod(index, PAGE)
            if page != previous:
                item = db.execute('SELECT content FROM pages WHERE dataId=? AND page=?',
                                  (result['dataId'], page)).fetchone()
                _check(item is not None, 'Missing placement page')
                decoded = _read_page(item[0], min(PAGE, n-page*PAGE))
                previous = page
            row = _record(meta, index, INDEX_ROW.unpack_from(decoded, local*INDEX_ROW.size))
            _check(chunk is None or row['chunk'] == chunk, 'Incorrect placement lookup')
            if row['externalTarget'] and audited:
                key = int(row['externalInplaceResourceHash'])-2**63
                if key not in providers:
                    hit = db.execute('SELECT providers FROM inplace WHERE catalog=? AND target=?',
                                     (catalog, key)).fetchone()
                    _check(hit is not None, 'Missing placement resource audit')
                    providers[key] = hit[0]
                row.update(externalProviders=providers[key], externalOffset=row['offset']+104)
            rows.append(row)
        return dict(status='decoded', total=total, offset=offset, rows=rows, summary=summary,
                    nextOffset=offset+limit if offset+limit < total else None)


def node_users(home, catalog, snapshot, target, *, offset=0, limit=40):
    """Find typed externalInplaceResourceHash fields, preserving physical copies."""
    _check(type(offset) is int and 0 <= offset < 2**63 and type(limit) is int and 1 <= limit <= 200,
           'Expected a nonnegative offset and a limit between 1 and 200')
    value = str(target).removeprefix('depot:')
    _check(re.fullmatch(r'(0|[1-9][0-9]{0,19})', value) and int(value) < 2**64,
           'Expected an unsigned decimal depot ID')
    path = Path(home)/'structures'/'nodes.sqlite'
    unavailable = dict(status='unavailable', matches=[], total=0, nextOffset=None)
    if not path.is_file():
        return unavailable
    with closing(open_readonly(path)) as db:
        summary = db.execute('SELECT summary FROM info WHERE catalog=? AND snapshot=? AND version=?',
                             (catalog, snapshot, VERSION)).fetchone()
        if not summary or 'external' not in json.loads(summary[0]):
            return unavailable
        joins = ''' FROM uses u JOIN details d INDEXED BY data_result ON d.dataId=u.dataId
                    JOIN sectors s INDEXED BY result_owner ON s.result=d.result
                    WHERE u.target=? AND s.catalog=?'''
        args = (int(value)-2**63, catalog)
        total = db.execute('SELECT count(*)'+joins, args).fetchone()[0]
        sql = ('SELECT s.k,s.sid,s.ordinal,s.result,u.record,u.node,u.instance'+joins+
               ' ORDER BY s.sid,s.ordinal,u.record LIMIT ? OFFSET ?')
        matches, last = [], None
        for key, sid, ordinal, result, index, node, instance in db.execute(sql, (*args, limit, offset)):
            if result != last:
                raw = db.execute('SELECT metadata FROM details WHERE result=?', (result,)).fetchone()
                meta = json.loads(_inflate(raw[0], MAX_BLOCK))
                last = result
            chunk = meta['chunks'][node]
            matches.append(dict(index=index, chunk=chunk if chunk >= 0 else None, sid=sid, ordinal=ordinal,
                                k=key, type=meta['types'].get(str(chunk)), offset=index*ROW.size+104, size=8,
                                field='externalInplaceResourceHash', recordOffset=index*ROW.size,
                                buffer=meta['buffer'], target='depot:'+value, nodeIndex=node, instanceIndex=instance))
        return dict(status='decoded', matches=matches, total=total,
                    nextOffset=offset+limit if offset+limit < total else None)
