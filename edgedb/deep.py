"""Resumable whole-catalog first-segment inspection for pinned, local stock data."""
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from struct import unpack_from

from .headers import MAX_BLOCK, parse_header
from .names import decode_kark, depot_id
from .query import read_info
from .rdar import read_archive
from .stock import check_space, manifest, stamp
from .storage import current, exclusive, fingerprint, open_readonly, validate_id

DECODER = 'first-segment-v1'
BATCH = 2048
WORK = """
CREATE TABLE IF NOT EXISTS result(
 sid INTEGER, ordinal INTEGER, k TEXT, status TEXT, kind TEXT, version INTEGER, flags INTEGER,
 imports INTEGER, embedded INTEGER, reason TEXT, sha TEXT, PRIMARY KEY(sid,ordinal)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS links(
 sid INTEGER, ordinal INTEGER, pos INTEGER, dst TEXT, byte INTEGER, flags INTEGER,
 className TEXT, path TEXT, owners TEXT, PRIMARY KEY(sid,ordinal,pos)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS progress(sid INTEGER PRIMARY KEY, next INTEGER, idx TEXT);
"""


@lru_cache(65536)
def _key(name):
    return 'depot:' + depot_id(name)


def read_part(stream, length):
    data = stream.read(length)
    if len(data) != length:
        raise OSError('Stock file truncated during inspection')
    return data


def identify(data):
    prefix = bytes(data[:4])
    if prefix == b'RIFF':
        return 'RIFF audio' if data[8:12] == b'WAVE' else 'RIFF'
    if prefix[:3] == b'KB2' or prefix[:3] == b'BIK':
        return 'Bink video'
    if prefix == b'BKHD':
        return 'Wwise bank'
    if prefix == b'SND ':
        return 'Audio index'
    if data[12:16] == b'CmnD':
        return 'ICU data'
    return 'Unknown ' + prefix.hex()


def inspect_segment(stream, pos, size, raw):
    """Inspect every first segment by signature, including unknown filenames.

    Read only the signature of uncompressed media. Compressed segments are decoded
    within the bound before deciding whether they carry a CR2W import table.
    """
    stream.seek(pos)
    prefix = read_part(stream, min(size,16))
    if prefix[:4] == b'KARK':
        if size > MAX_BLOCK or int.from_bytes(prefix[4:8],'little') != raw:
            raise ValueError('Invalid compressed segment size')
        block = decode_kark(prefix + read_part(stream,size-len(prefix)),MAX_BLOCK)
    elif size != raw:
        raise ValueError('Unknown compression')
    elif prefix[:4] == b'CR2W' or prefix.lstrip().startswith((b'[',b'{')):
        if raw > MAX_BLOCK:
            raise ValueError('Resource exceeds the 64 MiB inspection limit')
        block = prefix + read_part(stream,size-len(prefix))
    else:
        block = prefix
    if block[:4] != b'CR2W':
        if block[:16].lstrip().startswith((b'[',b'{')):
            json.loads(block)
            kind = 'Plain JSON'
        else:
            kind = identify(block)
        if kind.startswith('Unknown '):
            raise ValueError('Unrecognized format ' + kind.split(' ')[1])
        return ('other',kind,None,None,None,None,'This format has no CR2W import table.',None), []
    version = int.from_bytes(block[4:8],'little')
    digest = sha256(block).hexdigest()
    try:
        header = parse_header(block)
    except ValueError as exc:
        return ('failed','CR2W',version,None,None,None,str(exc),digest), []
    entries = header['imports']
    n = sum(len(e['embedded']) for e in entries)
    return ('decoded','CR2W',version,header['flags'],len(entries),n,None,digest), entries


def ledger_path(home, catalog, inputs):
    name = fingerprint([DECODER,inputs['build'],inputs['archives']])
    return home/'deep'/(catalog+'-'+name+'.sqlite')


def verify_source(path, state, expected):
    if stamp(path) != state:
        raise ValueError(f'{path.name} changed during inspection')
    archive = read_archive(path)
    if (archive.header_sha256 != expected['header'] or archive.index_sha256 != expected['idx']
            or len(archive.rows) != expected['total']):
        raise ValueError(f'{path.name} differs from the published inventory. Run scan first.')
    return archive


def collect_archive(work, path, expected, state, resume, tick):
    sid = expected['id']
    archive = verify_source(path, state, expected)
    total = len(archive.rows)
    if resume is not None:
        start, idx = resume
        if idx != archive.index_sha256 or not 0 <= start <= total:
            raise ValueError('Incompatible archive checkpoint')
        retry = [r[0] for r in work.execute(
            "SELECT ordinal FROM result WHERE sid=? AND status='failed' ORDER BY ordinal", (sid,))]
        if start == total and not retry:
            return
    else:
        start, retry = 0, []
    with path.open('rb',buffering=65536) as stream:
        stream.seek(archive.index_offset + 28 + 56*total)
        segments = read_part(stream, 16*archive.segment_count)
        results, links = [], []
        def visit(ordinal):
            _, key, _, first, *_ = archive.rows[ordinal]
            pos, size, raw = unpack_from('<QII',segments,16*first)
            try:
                facts, refs = inspect_segment(stream,pos,size,raw)
            except ValueError as exc:
                facts, refs = ('failed','Unreadable',None,None,None,None,str(exc),None), []
            results.append((sid,ordinal,'depot:'+key,*facts))
            for ref in refs:
                index = ref['ordinal']
                owners = ref['embedded']
                dst = f'embedded:{sid}:{ordinal}:{index}' if owners else _key(ref['path'])
                links.append((sid,ordinal,index,dst,ref['offset'],ref['flags'],ref['className'],
                              ref['path'],json.dumps(owners) if owners else None))

        def commit(next_row):
            if stamp(path) != state:
                raise ValueError('Archive changed while decoding')
            with work:
                work.executemany('INSERT OR REPLACE INTO result VALUES (?,?,?,?,?,?,?,?,?,?,?)',results)
                work.executemany('INSERT INTO links VALUES (?,?,?,?,?,?,?,?,?)',links)
                work.execute('INSERT OR REPLACE INTO progress VALUES (?,?,?)',
                             (sid,next_row,archive.index_sha256))
            results.clear()
            links.clear()
            if tick:
                tick(sid,next_row,total)
        for ordinal in retry:
            visit(ordinal)
            if len(results) >= BATCH or len(links) >= 20000:
                commit(start)
        for ordinal in range(start,total):
            visit(ordinal)
            if len(results) >= BATCH or len(links) >= 20000:
                commit(ordinal+1)
        if results or not total:
            commit(total)


def collect(home, catalog, root, *, tick=None, stop=None):
    """Create an isolated receipt database. No running reader observes pending work."""
    validate_id(catalog)
    root = Path(root).absolute()
    inputs = manifest(root)
    from .stock import verify_game
    verify_game(root,inputs)
    path = ledger_path(home,catalog,inputs)
    with exclusive(path.parent,catalog), closing(open_readonly(current(home,catalog))) as source:
        info = read_info(source)
        if info['kind'] != 'stock' or info['build'] != inputs['build']:
            raise ValueError('Game build does not match the selected stock inventory')
        sources = list(source.execute('SELECT * FROM sources ORDER BY id'))
        if stop is not None and not 1 <= stop <= len(sources):
            raise ValueError(f'Pause at an archive number from 1 to {len(sources)}')
        if {s['name'] for s in sources} != set(inputs['archives']):
            raise ValueError('Archive list changed. Run scan first.')
        with closing(sqlite3.connect(path)) as work:
            work.execute('PRAGMA cache_size=-49152')
            work.executescript(WORK)
            for row in sources:
                check_space(home)
                sid = row['id']
                saved = work.execute('SELECT next,idx FROM progress WHERE sid=?',(sid,)).fetchone()
                collect_archive(work,root/'archive'/'pc'/row['name'],row,inputs['archives'][row['name']],saved,tick)
                if stop == sid:
                    return path
            if inputs != manifest(root):
                raise ValueError('Selected installation changed during the run')
    return path
