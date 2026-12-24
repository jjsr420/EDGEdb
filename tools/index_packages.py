"""Build the pinned compiled-component sidecar from the two offline stock roots."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from struct import unpack
import sys
import time
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edgedb.deep import verify_source
from edgedb.headers import MAX_BLOCK, first_block
from edgedb.names import decode_kark
from edgedb.packages import VERSION, _unpack, package_slots, read_package
from edgedb.query import Reader
from edgedb.stock import check_space, stamp
from edgedb.storage import HOME, current, exclusive, fingerprint, open_readonly

ROOTS = {'stock25': Path(r'E:\Project_Re2077\Cyberpunk 2077'),
         'stock251': Path(r'E:\2077NewOrleans')}
DEST = HOME/'structures'
REPORT = ROOT/'planning'/'packages.json'
QUERY = """
SELECT p.*,i.sha,EXISTS(SELECT 1 FROM names n WHERE n.k=p.k) AS named
FROM providers p JOIN inspections i ON p.sid=i.sid AND p.ordinal=i.ordinal
WHERE p.k IN (SELECT k FROM names WHERE name LIKE '%.app' OR name LIKE '%.ent')
   OR (i.status='decoded' AND NOT EXISTS (SELECT 1 FROM names n WHERE n.k=p.k))
ORDER BY p.sid,p.ordinal
"""
DDL = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS owners(
 catalog TEXT, snapshot TEXT, sid INTEGER, ordinal INTEGER, k TEXT, sha TEXT, digest TEXT,
 result TEXT, reused INTEGER, PRIMARY KEY(catalog,sid,ordinal)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS results(
 result TEXT PRIMARY KEY, status TEXT, coverage TEXT, issues TEXT) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS packages(
 id INTEGER PRIMARY KEY, result TEXT, chunk INTEGER, buffer INTEGER, appearance TEXT, owner TEXT,
 pointer INTEGER, raw INTEGER, sha TEXT, objects INTEGER, refs INTEGER, fields INTEGER, handles INTEGER,
 issue TEXT, payload BLOB, UNIQUE(result,chunk));
CREATE TABLE IF NOT EXISTS uses(target INTEGER, package INTEGER, occurrences INTEGER);
CREATE INDEX IF NOT EXISTS owner_result ON owners(result,catalog);
"""


def encode(row):
    return json.dumps(row, ensure_ascii=False, separators=(',', ':'))


@lru_cache(2)
def verified(path, header, idx, total, state):
    return verify_source(path, list(state), dict(header=header, idx=idx, total=total))


def payload(stream, archive, row, slot):
    if 'inline' in slot:
        return slot['inline']
    segment = row['segLo'] + slot['buffer']
    if segment >= row['segHi'] or segment >= archive.segment_count:
        raise ValueError('Compiled data outside provider segment range')
    stream.seek(archive.index_offset+28+56*len(archive.rows)+16*segment)
    pos, stored, raw = unpack('<QII', stream.read(16))
    if not (0 < raw <= MAX_BLOCK and 0 < stored <= MAX_BLOCK and pos+stored <= archive.size):
        raise ValueError('Invalid compiled segment bounds')
    if (stored, raw) != (slot['stored'], slot['size']):
        raise ValueError('CR2W and archive package sizes differ')
    stream.seek(pos)
    data = stream.read(stored)
    if len(data) != stored:
        raise OSError('Truncated package segment')
    if data[:4] == b'KARK':
        if int.from_bytes(data[4:8], 'little') != raw:
            raise ValueError('KARK and archive package sizes differ')
        return decode_kark(data, MAX_BLOCK)
    if raw != stored:
        raise ValueError('Unknown package compression')
    return data


def inspect(stream, archive, row):
    block = first_block(stream, archive, row)
    if sha256(block).hexdigest() != row['sha']:
        raise ValueError('Stock header differs from the pinned Phase 2 inspection')
    result = row['result']
    coverage, issues, packages = Counter(), Counter(), []
    try:
        slots = package_slots(block)
    except ValueError as exc:
        return (result, 'failed', '{}', encode({str(exc): 1})), packages
    coverage['slots'] = len(slots)
    for slot in slots:
        base = (result, slot['chunk'], slot['buffer'], slot['name'], slot['owner'],
                slot['pointerOffset'], slot['size'])
        digest = None
        try:
            data = payload(stream, archive, row, slot)
            digest = sha256(data).hexdigest()
            item = read_package(data, slot['owner'], authored=slot.get('authored'))
            raw = encode(item).encode('utf8')
            if len(raw) > MAX_BLOCK:
                raise ValueError('Package index record exceeds 64 MiB')
            blob = zlib.compress(raw, 1)
        except ValueError as exc:
            issues[str(exc)] += 1
            coverage['failed'] += 1
            packages.append(((*base, digest, 0, 0, 0, 0, str(exc), None), {}))
            continue
        objects, refs = len(item['objects']), len(item['references'])
        coverage.update(decoded=1, objects=objects, fields=item['fields'], references=refs,
                        imports=len(item['imports']), unboundImports=item['unboundImports'],
                        handles=len(item['handles']), roots=item['roots'],
                        opaqueFields=sum(item['unhandled'].values()), issues=sum(item['issues'].values()),
                        authoredArrays=int('authored' in slot), unmatchedAuthored=len(item['unmatchedAuthored']))
        coverage.update(o['status'] for o in item['objects'])
        coverage.update(o['comparison'] for o in item['objects'] if 'comparison' in o)
        issues.update(item['issues'])
        targets = Counter(int(item['imports'][r['import']]['target'][6:]) - 2**63 for r in item['references'])
        packages.append(((*base, digest, objects, refs, item['fields'], len(item['handles']), None, blob), targets))
    status = ('none' if not slots else 'failed' if not coverage['decoded'] else
              'partial' if issues or coverage['unboundImports'] else 'decoded')
    return (result, status, encode(coverage), encode(issues)), packages


def inspect_batch(args):
    path, source, rows = args
    archive = verified(path, source['header'], source['idx'], source['total'],
                       tuple(json.loads(source['stamp'])))
    with path.open('rb') as stream:
        return [inspect(stream, archive, row) for row in rows]


def inputs():
    sources, snapshots, rows = {}, {}, []
    for catalog, root in ROOTS.items():
        base = root/'archive'/'pc'
        with Reader(current(HOME, catalog)) as reader:
            snapshots[catalog] = reader.info['snapshot']
            data = {s['id']: dict(s) for s in reader.db.execute('SELECT * FROM sources')}
            for raw in reader.db.execute(QUERY):
                row = dict(raw)
                sid = row['sid']
                source = data[sid]
                if (catalog, sid) not in sources:
                    path = base/source['name']
                    if not path.resolve().is_relative_to(base.resolve()):
                        raise ValueError('Source outside stock root')
                    sources[catalog, sid] = path, source
                # The segment hash alone is insufficient. Include the provider digest
                # and both byte counts, and never deduplicate missing digest data.
                dedup = [VERSION, row['digest'], row['sha'], row['storedSize'], row['rawSize']]
                if (not row['digest'] or not row['sha'] or not int(row['digest'], 16)
                        or row['digest'] == 'da39a3ee5e6b4b0d3255bfef95601890afd80709'):
                    dedup.extend([catalog, sid, row['ordinal']])
                row.update(catalog=catalog, snapshot=snapshots[catalog], result=fingerprint(dedup))
                rows.append(row)
    return snapshots, sources, rows


def build(db, sources, rows):
    existing = {r[0] for r in db.execute('SELECT result FROM results')}
    seen = set()
    batches = []
    owners = []
    for row in rows:
        key = row['catalog'], row['sid']
        path, source = sources[key]
        result = row['result']
        owners.append((row['catalog'], row['snapshot'], row['sid'], row['ordinal'], row['k'],
                       row['sha'], row['digest'], result, int(result in seen)))
        if result not in seen and result not in existing:
            if not batches or path != batches[-1][0] or len(batches[-1][2]) >= 32:
                batches.append((path, source, []))
            batches[-1][2].append(row)
        seen.add(result)
    with db:
        db.executemany('INSERT OR REPLACE INTO owners VALUES (?,?,?,?,?,?,?,?,?)', owners)
    print(f'{len(rows):,} candidate providers, {len(seen):,} distinct records, {len(batches)} batches', flush=True)
    start = time.monotonic()
    with ProcessPoolExecutor(max_workers=3) as pool:
        kwargs = {'buffersize': 7} if sys.version_info >= (3, 14) else {}
        for i, batch in enumerate(pool.map(inspect_batch, batches, **kwargs), 1):
            for result, packages in batch:
                db.execute('INSERT OR REPLACE INTO results VALUES (?,?,?,?)', result)
                for package, targets in packages:
                    key = db.execute('INSERT INTO packages VALUES (NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                     package).lastrowid
                    db.executemany('INSERT INTO uses VALUES (?,?,?)',
                                   ((target, key, count) for target, count in targets.items()))
            if i % 15 == 0 or i == len(batches):
                check_space(HOME)
                db.commit()
                print(f'{i}/{len(batches)} batches in {time.monotonic()-start:.1f}s', flush=True)
    db.commit()
    db.execute('CREATE INDEX IF NOT EXISTS used_by ON uses(target,package,occurrences)')
    if db.execute('SELECT count(*) FROM owners JOIN results USING(result)').fetchone()[0] != len(rows):
        raise ValueError('Incomplete package coverage')


def summary(db, snapshots):
    stats = {}
    for catalog, snapshot in snapshots.items():
        coverage, status, issues = Counter(), Counter(), Counter()
        reused = 0
        for row in db.execute('SELECT status, coverage, issues, reused FROM owners JOIN results USING(result) '
                              'WHERE catalog=? AND snapshot=?', (catalog, snapshot)):
            status[row[0]] += 1
            coverage.update(json.loads(row[1]))
            issues.update(json.loads(row[2]))
            reused += row[3]
        for field in ('failed', 'id-mismatch', 'unknown-id', 'matched', 'type-mismatch', 'name-mismatch'):
            coverage.setdefault(field, 0)
        reverse = db.execute('SELECT sum(occurrences) FROM uses u JOIN packages p ON p.id=u.package '
                             'JOIN owners o ON p.result=o.result WHERE o.catalog=?', (catalog,)).fetchone()[0]
        if (reverse or 0) != coverage['references']:
            raise ValueError('Reverse package index counts disagree')
        stats[catalog] = dict(snapshot=snapshot, providers=sum(status.values()), reused=reused,
                              status=dict(status), coverage=dict(coverage), issues=dict(issues))
    return dict(version=VERSION, catalogs=stats, scope='Named .ent and .app plus unnamed decoded CR2W providers.',
                identity='ID agreement compares the package root table to the serialized id field. '
                         'Only an independent outer components array can establish an authored match.',
                limits='Typed package references and handles only. Opaque fields may conceal additional uses. '
                       'A package import alone does not establish a field binding or gameplay activation.')


def audit_roots(db, report):
    """Cross-check the actual root types independently of extension spellings."""
    pointer = json.loads((DEST/'current.json').read_text(encoding='utf8'))
    generation = pointer['generation']
    if len(generation) != 64 or any(c not in '0123456789abcdef' for c in generation):
        raise ValueError('Unexpected structure generation')
    with closing(open_readonly(DEST/generation/'index.sqlite')) as index:
        roots = dict(index.execute("SELECT sha,root FROM records WHERE root IN "
                                   "('entEntityTemplate','appearanceAppearanceResource')"))
    for catalog, info in report['catalogs'].items():
        if pointer['catalogs'][catalog]['snapshot'] != info['snapshot']:
            raise ValueError('Catalog and structure generations differ')
        with Reader(current(HOME, catalog)) as reader:
            if info['snapshot'] != reader.info['snapshot']:
                raise ValueError('Stale package snapshot')
            expected = {(s, o, sha) for s, o, sha in reader.db.execute(
                'SELECT sid,ordinal,sha FROM inspections WHERE sha IS NOT NULL') if sha in roots}
        actual = set(tuple(row) for row in db.execute('SELECT sid,ordinal,sha FROM owners WHERE catalog=?',
                                                       (catalog,)))
        if expected - actual:
            raise ValueError('An actual entity or appearance is missing from the component index')
        unknown, zero = Counter(), 0
        for result, in db.execute("SELECT result FROM owners JOIN results USING(result) "
                                  "WHERE catalog=? AND json_extract(coverage,'$.unknown-id')>0", (catalog,)):
            for blob, in db.execute('SELECT payload FROM packages WHERE result=? AND issue IS NULL', (result,)):
                for obj in _unpack(blob)['objects']:
                    if obj['status'] == 'unknown-id':
                        unknown[obj['type']] += 1
                        zero += int(obj['rootId'] == '0' and obj['id'] is None)
        if sum(unknown.values()) != info['coverage']['unknown-id']:
            raise ValueError('Unidentified component counts differ')
        info['rootAudit'] = dict(generation=generation, actualProviders=len(expected), missing=0,
                                 byType=dict(Counter(roots[sha] for _, _, sha in expected)),
                                 unrelatedCandidates=len(actual-expected), unknownIDsByType=dict(unknown),
                                 zeroRootWithNoID=zero)


def write_report(out):
    out['bytes'] = (DEST/'packages.sqlite').stat().st_size
    REPORT.with_suffix('.json.tmp').write_text(json.dumps(out, indent=2)+'\n', encoding='utf8')
    REPORT.with_suffix('.json.tmp').replace(REPORT)
    print(json.dumps(out, indent=2))


def main():
    check_space(HOME)
    with exclusive(DEST, 'packages'):
        if sys.argv[1:] == ['--audit']:
            with closing(open_readonly(DEST/'packages.sqlite')) as db:
                if db.execute("SELECT v FROM meta WHERE k='version'").fetchone()[0] != VERSION:
                    raise ValueError('Rebuild the package index before auditing')
                snapshots = dict(db.execute('SELECT DISTINCT catalog,snapshot FROM owners'))
                out = summary(db, snapshots)
                audit_roots(db, out)
                write_report(out)
            return
        if sys.argv[1:]:
            raise SystemExit('Usage: python tools/index_packages.py [--audit]')
        snapshots, sources, rows = inputs()
        for path, source in sources.values():
            if stamp(path) != json.loads(source['stamp']):
                raise ValueError('Stock input differs from pinned inventory')
        stage = DEST/('packages-'+fingerprint([VERSION, snapshots])+'.stage.sqlite')
        with closing(sqlite3.connect(stage)) as db:
            db.executescript(DDL)
            db.execute('INSERT OR REPLACE INTO meta VALUES (?,?)', ('version', VERSION))
            build(db, sources, rows)
            for path, source in sources.values():
                if stamp(path) != json.loads(source['stamp']):
                    raise ValueError('Stock input changed during package inspection')
            for catalog, snapshot in snapshots.items():
                if current(HOME, catalog).stem != catalog+'-'+snapshot:
                    raise ValueError('Catalog changed during package inspection')
            if db.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise ValueError('Failed package database integrity check')
            out = summary(db, snapshots)
            if (DEST/'current.json').is_file():
                audit_roots(db, out)
            db.commit()
        stage.replace(DEST/'packages.sqlite')
        write_report(out)


if __name__ == '__main__':
    main()
