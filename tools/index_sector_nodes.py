"""Build the read-only worldStreamingSector placement sidecar for both stock builds."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from struct import Struct, unpack
import sys
import time

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

from edgedb.deep import verify_source
from edgedb.headers import first_block, MAX_BLOCK
from edgedb.names import decode_kark
from edgedb.query import Reader
from edgedb.sector_nodes import ROOT, VERSION, PAGE, ROW, INDEX_ROW, _read_page, pack_nodes, sector_header
from edgedb.stock import check_space, stamp
from edgedb.storage import HOME, current, exclusive, open_readonly, fingerprint

ROOTS = {'stock25': Path(r'E:\Project_Re2077\Cyberpunk 2077'),
         'stock251': Path(r'E:\2077NewOrleans')}
DEST = HOME/'structures'
REPORT = BASE/'planning'/'sector-nodes.json'
DDL = """
CREATE TABLE IF NOT EXISTS info(catalog TEXT PRIMARY KEY,snapshot TEXT,version TEXT,summary TEXT);
CREATE TABLE IF NOT EXISTS sectors(
 catalog TEXT,sid INTEGER,ordinal INTEGER,k TEXT,sha TEXT,digest TEXT,result TEXT,
 PRIMARY KEY(catalog,sid,ordinal)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS details(
 result TEXT PRIMARY KEY,dataId INTEGER,metadata BLOB,counts TEXT,reason TEXT) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS buffers(id INTEGER PRIMARY KEY,sha TEXT UNIQUE,records INTEGER,nodeIndices BLOB);
CREATE TABLE IF NOT EXISTS pages(dataId INTEGER,page INTEGER,content BLOB,PRIMARY KEY(dataId,page)) WITHOUT ROWID;
"""
REVERSE = """
CREATE TABLE IF NOT EXISTS uses(target INTEGER,dataId INTEGER,record INTEGER,node INTEGER,instance INTEGER,
 PRIMARY KEY(target,dataId,record)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS inplace(catalog TEXT,target INTEGER,providers INTEGER,
 PRIMARY KEY(catalog,target)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS data_result ON details(dataId,result);
CREATE INDEX IF NOT EXISTS result_owner ON sectors(result,catalog);
"""


def inputs():
    pointer = json.loads((DEST/'current.json').read_text('utf8'))
    gen = pointer['generation']
    if len(gen) != 64 or any(c not in '0123456789abcdef' for c in gen):
        raise ValueError('Invalid structural generation')
    with closing(open_readonly(DEST/gen/'index.sqlite')) as index:
        roots = {r[0] for r in index.execute('SELECT sha FROM records WHERE root=?', (ROOT,))}
    if not roots:
        raise ValueError('No published streaming sector roots')
    snapshots, sources, rows = {}, {}, []
    seen = set()
    for catalog, root in ROOTS.items():
        base = root/'archive'/'pc'
        with Reader(current(HOME, catalog)) as reader:
            snapshot = reader.info['snapshot']
            if pointer['catalogs'][catalog]['snapshot'] != snapshot:
                raise ValueError('Structure inventory differs from pinned catalog')
            snapshots[catalog] = snapshot
            data = {s['id']: dict(s) for s in reader.db.execute('SELECT * FROM sources')}
            # Select by actual root class, including unnamed providers.
            for sid, ordinal, sha, key in reader.db.execute('SELECT sid,ordinal,sha,k FROM inspections WHERE sha IS NOT NULL'):
                if sha not in roots:
                    continue
                seen.add(sha)
                source = data[sid]
                if (catalog, sid) not in sources:
                    path = base/source['name']
                    if not path.resolve().is_relative_to(base.resolve()):
                        raise ValueError('Stock source outside archive root')
                    sources[catalog, sid] = path, source
                row = reader.db.execute('SELECT * FROM providers WHERE k=? AND sid=? AND ordinal=?',
                                        (key, sid, ordinal)).fetchone()
                if row is None:
                    raise ValueError('Missing inspected provider')
                identity = [VERSION, sha, row['digest'], row['storedSize'], row['rawSize']]
                if row['digest'] in (None, '', '0'*40, 'da39a3ee5e6b4b0d3255bfef95601890afd80709'):
                    identity += [catalog, sid, ordinal]
                rows.append(dict(row, catalog=catalog, sha=sha, result=fingerprint(identity)))
    if roots != seen:
        raise ValueError('A published streaming sector has no stock provider')
    rows.sort(key=lambda r: (r['catalog'],r['sid'],r['ordinal']))
    return gen, snapshots, sources, rows


@lru_cache(2)
def verified(path, header, idx, total, state):
    return verify_source(path, list(state), dict(header=header, idx=idx, total=total))


def buffer_bytes(stream, archive, row, meta):
    segment = row['segLo']+1+meta['buffer']
    if segment >= row['segHi'] or segment >= archive.segment_count:
        raise ValueError('Node buffer outside provider segment range')
    stream.seek(archive.index_offset+28+56*len(archive.rows)+16*segment)
    pos, stored, raw = unpack('<QII', stream.read(16))
    if (stored, raw) != (meta['stored'], meta['raw']):
        raise ValueError('Node buffer and archive sizes differ')
    if not (0 < stored <= MAX_BLOCK and 0 < raw <= MAX_BLOCK and pos+stored <= archive.size):
        raise ValueError('Invalid sector segment bounds')
    stream.seek(pos)
    data = stream.read(stored)
    if len(data) != stored:
        raise OSError('Truncated sector buffer')
    if data[:4] == b'KARK':
        if int.from_bytes(data[4:8], 'little') != raw:
            raise ValueError('Node buffer KARK size disagreement')
        return decode_kark(data, MAX_BLOCK)
    if raw != stored:
        raise ValueError('Unsupported node buffer compression')
    return data


def inspect_batch(args):
    path, source, rows = args
    archive = verified(path, source['header'], source['idx'], source['total'], tuple(json.loads(source['stamp'])))
    out = []
    with path.open('rb') as stream:
        for row in rows:
            block = first_block(stream, archive, row)
            if sha256(block).hexdigest() != row['sha'] or archive.rows[row['ordinal']][2] != row['digest']:
                raise ValueError('A stock provider differs from its pinned inventory')
            meta = {}
            try:
                meta = sector_header(block)
                data = buffer_bytes(stream, archive, row, meta)
                header, indices, pages = pack_nodes(data, meta)
                out.append((row['result'], sha256(data).hexdigest(), header, indices, pages, meta['counts'], None))
            except ValueError as exc:
                out.append((row['result'], None, None, None, [], dict(unknownBytes=meta.get('raw', 0)), str(exc)))
    return out


def build(db, sources, rows):
    existing = {r[0] for r in db.execute('SELECT result FROM details WHERE reason IS NULL')}
    batches, owners = [], []
    for row in rows:
        path, source = sources[row['catalog'], row['sid']]
        owners.append(tuple(row[k] for k in ('catalog','sid','ordinal','k','sha','digest','result')))
        if row['result'] not in existing:
            if not batches or path != batches[-1][0] or len(batches[-1][2]) >= 32:
                batches.append((path, source, []))
            batches[-1][2].append(row)
            existing.add(row['result'])
    with db:
        db.executemany('INSERT OR REPLACE INTO sectors VALUES (?,?,?,?,?,?,?)', owners)
    print(f'{len(rows):,} sector providers, {len(batches):,} batches', flush=True)
    started = time.monotonic()
    failures = Counter()
    # Limit both active CPU use and the number of compressed results in flight.
    with ProcessPoolExecutor(max_workers=2) as pool:
        queue = {}
        for step in range(len(batches)+5):
            if step < len(batches):
                queue[step] = pool.submit(inspect_batch, batches[step])
            if step < 5:
                continue
            i = step-5
            for result, sha, header, indices, pages, counts, reason in queue.pop(i).result():
                identifier = None
                if reason:
                    failures[reason] += 1
                else:
                    prior = db.execute('SELECT id FROM buffers WHERE sha=?', (sha,)).fetchone()
                    if prior:
                        identifier = prior[0]
                    else:
                        identifier = db.execute('INSERT INTO buffers VALUES (NULL,?,?,?)',
                                                (sha, counts['records'], indices)).lastrowid
                        db.executemany('INSERT INTO pages VALUES (?,?,?)',
                                       ((identifier, n, page) for n, page in enumerate(pages)))
                db.execute('INSERT OR REPLACE INTO details VALUES (?,?,?,?,?)',
                           (result, identifier, header, json.dumps(counts), reason))
            if (i+1)%32 == 0 or i+1 == len(batches):
                check_space(HOME)
                db.commit()
                print(f'{i+1}/{len(batches)} batches in {time.monotonic()-started:.1f}s, '
                      f'failures {failures.most_common(4)}', flush=True)
    if db.execute('SELECT count(*) FROM sectors JOIN details USING(result)').fetchone()[0] != len(rows):
        raise ValueError('Incomplete sector coverage')


def index_links(db, snapshots):
    """Build the reverse lookup from typed pages. No second archive pass."""
    db.executescript(REVERSE)
    select = Struct('<104xQI15xIx')
    if select.size != INDEX_ROW.size:
        raise ValueError('Unexpected placement schema')
    entries = db.execute("""SELECT DISTINCT dataId FROM details
                          WHERE json_extract(counts, '$.externalHashes') > 0 ORDER BY dataId""").fetchall()
    for i, (identifier,) in enumerate(entries):
        count = db.execute('SELECT records FROM buffers WHERE id=?', (identifier,)).fetchone()[0]
        for page, content in db.execute('SELECT page,content FROM pages WHERE dataId=?', (identifier,)):
            raw = _read_page(content, min(PAGE, count-page*PAGE))
            matches = [(target-2**63, identifier, page*PAGE+j, node, instance)
                       for j, (target, node, instance) in enumerate(select.iter_unpack(raw)) if target]
            db.executemany('INSERT OR REPLACE INTO uses VALUES (?,?,?,?,?)', matches)
        if (i+1)%4096 == 0:
            db.commit()
            print(f'{i+1}/{len(entries)} buffers containing external hashes', flush=True)
    db.commit()
    counts = {}
    for catalog, snapshot in snapshots.items():
        stats = Counter()
        cursor = db.execute("""SELECT u.target,count(*) FROM uses u
                             JOIN details d INDEXED BY data_result ON d.dataId=u.dataId
                             JOIN sectors s INDEXED BY result_owner ON s.result=d.result
                             WHERE s.catalog=? GROUP BY u.target""", (catalog,))
        with Reader(current(HOME, catalog)) as reader:
            if reader.info['snapshot'] != snapshot:
                raise ValueError('Stock inventory changed during external link audit')
            rows = []
            for target, total in cursor:
                key = 'depot:'+str(target+2**63)
                providers = reader.db.execute('SELECT count(*) FROM providers WHERE k=?', (key,)).fetchone()[0]
                rows.append((catalog, target, providers))
                stats['targets'] += 1
                stats['uses'] += total
                stats['absent' if not providers else 'unique' if providers==1 else 'multiple'] += 1
                stats['unresolvedUses' if not providers else 'resolvedUses'] += total
            db.executemany('INSERT OR REPLACE INTO inplace VALUES (?,?,?)', rows)
        counts[catalog] = dict(stats)
        db.commit()
    return counts


def report(db, gen, snapshots):
    external = index_links(db, snapshots)
    catalogs = {}
    for catalog, snapshot in snapshots.items():
        counts, issues = Counter(), Counter()
        example = None
        for sid, ordinal, k, raw, error in db.execute(
                'SELECT sid,ordinal,k,counts,reason FROM sectors JOIN details USING(result) WHERE catalog=?',
                (catalog,)):
            stats = json.loads(raw)
            counts.update(stats)
            counts['checked'] += 1
            if error:
                issues[error] += 1
                counts['failed'] += 1
            else:
                counts['decoded'] += 1
                if example is None and 100 <= stats['records'] <= 500 and stats.get('resolvedNodeRefs'):
                    example = dict(key=k, sid=sid, ordinal=ordinal)
        for field in ('unknownBytes','failed','ambiguousNodeRefs','nullHandles','unknownGroups','nonFinite'):
            counts.setdefault(field, 0)
        if counts['records']*ROW.size != counts['decodedBytes']:
            raise ValueError('Sector byte coverage differs from record count')
        if external[catalog].get('uses', 0) != counts['externalHashes']:
            raise ValueError('Reverse reference counts differ from typed hash field counts')
        summary = dict(counts, example=example, snapshot=snapshot, issues=dict(issues), version=VERSION,
                       external=external[catalog])
        db.execute('INSERT OR REPLACE INTO info VALUES (?,?,?,?)', (catalog, snapshot, VERSION, json.dumps(summary)))
        catalogs[catalog] = summary
    return dict(version=VERSION, generation=gen, catalogs=catalogs, recordBytes=ROW.size, pageSize=PAGE,
                uniqueBuffers=db.execute('SELECT count(*) FROM buffers').fetchone()[0],
                scope='Each physical provider whose pinned root class is worldStreamingSector. Only nodeData buffers.',
                links='A placement holds a node slot. Its sector handle points to a CR2W object. '
                      'NodeRef names require a unique matching global ID in that same sector.',
                limits='Transforms and masks describe stored setup. Runtime visibility and active variants are unverified.')


def publish(stage, result):
    stage.replace(DEST/'nodes.sqlite')
    result['bytes'] = (DEST/'nodes.sqlite').stat().st_size
    REPORT.with_suffix('.json.tmp').write_text(json.dumps(result, indent=2)+'\n', encoding='utf8')
    REPORT.with_suffix('.json.tmp').replace(REPORT)
    print(json.dumps(result, indent=2))


def main():
    check_space(HOME)
    with exclusive(DEST, 'nodes'):
        if sys.argv[1:] == ['--links']:
            stage = DEST/'nodes-links.stage.sqlite'
            with closing(open_readonly(DEST/'nodes.sqlite')) as old, closing(sqlite3.connect(stage)) as db:
                snapshots = dict(old.execute('SELECT catalog,snapshot FROM info WHERE version=?', (VERSION,)))
                if set(snapshots) != set(ROOTS):
                    raise ValueError('Incompatible node index')
                gen = json.loads(REPORT.read_text('utf8'))['generation']
                old.backup(db)
                db.execute('PRAGMA cache_size=-65536')
                result = report(db, gen, snapshots)
                db.commit()
                if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                    raise ValueError('Reverse node database integrity failure')
            publish(stage, result)
            return
        if sys.argv[1:]:
            raise SystemExit('Usage: python tools/index_sector_nodes.py [--links]')
        gen, snapshots, sources, rows = inputs()
        for path, source in sources.values():
            if stamp(path) != json.loads(source['stamp']):
                raise ValueError('Stock file changed since inventory')
        stage = DEST/('nodes-'+fingerprint([VERSION, snapshots])+'.stage.sqlite')
        with closing(sqlite3.connect(stage)) as db:
            db.execute('PRAGMA cache_size=-65536')
            db.executescript(DDL)
            build(db, sources, rows)
            for path, source in sources.values():
                if stamp(path) != json.loads(source['stamp']):
                    raise ValueError('Stock file changed during inspection')
            for catalog, snapshot in snapshots.items():
                if current(HOME, catalog).stem != catalog+'-'+snapshot:
                    raise ValueError('Sector input snapshot changed')
            result = report(db, gen, snapshots)
            db.commit()
            if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise ValueError('Sector placement database integrity failure')
        publish(stage, result)


if __name__ == '__main__':
    main()
