"""Reconcile both Phase 2 catalogs offline and save a metadata-only receipt."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edgedb.correspondence import report as correspondence_report
from edgedb.query import Reader
from edgedb.receipts import save_receipt, sha256_file, sha256_large
from edgedb.storage import HOME, ROOT, current


def require(ok, check):
    if not ok:
        raise ValueError('Phase 2 check failed for ' + check)


def index_totals(db, index, column, expected):
    # Each covering index is scanned in its own order. SQLite integrity_check
    # separately tests each table row against both indexes, including rowids.
    sql = f"""SELECT count(*),sum(n),max(n) FROM (
              SELECT count(*) n FROM edges INDEXED BY {index} GROUP BY {column})"""
    plan = [row[3] for row in db.execute('EXPLAIN QUERY PLAN ' + sql)]
    require(any('COVERING INDEX ' + index in line for line in plan), index + ' scan')
    keys, count, largest = db.execute(sql).fetchone()
    require(count == expected, index + ' occurrence count')
    return dict(distinctKeys=keys, occurrences=count, largestList=largest)


def check_slots(db, saved):
    """Stream the published occurrence order, retaining at most one header's targets."""
    # Each provider's archive dependencies occupy a half-open span. CR2W
    # imports restart at zero for each physical owner, including duplicate IDs.
    spans = [
        (None, """SELECT sid,ordinal,k,depLo,depHi,0 FROM providers NOT INDEXED
                  WHERE depHi>depLo ORDER BY rowid"""),
        ('h', """SELECT sid,ordinal,k,0,imports,embedded FROM inspections
                 WHERE imports>0 ORDER BY sid,ordinal"""),
    ]
    rows = db.execute("""SELECT sid,ordinal,src,pos,dst,label,verb,location
                         FROM edges NOT INDEXED ORDER BY rowid""")
    totals = Counter()
    for kind, sql in spans:
        for sid, ordinal, owner, start, stop, embedded in db.execute(sql):
            inside = 0
            seen = set()
            for pos in range(start, stop):
                row = next(rows, None)
                require(row is not None and row[:4] == (sid, ordinal, owner, pos)
                        and row[5] == kind, 'owner and occurrence position')
                if kind is None:
                    require(row[6] is None and row[4].startswith('depot:'), 'archive namespace')
                    continue
                if pos == 0:
                    first_offset = int(row[7])
                require(int(row[7]) == first_offset + 8*pos, 'header byte position')
                if row[6] == 'embeds':
                    require(row[4] == f'embedded:{sid}:{ordinal}:{pos}', 'embedded owner')
                    inside += 1
                else:
                    require(row[6] == 'imports' and row[4].startswith('depot:'), 'external namespace')
                    if row[4] in seen:
                        totals['repeatedExternalSlots'] += 1
                    seen.add(row[4])
            require(inside == embedded, 'per-copy embedded count')
            totals['embeddedSlots'] += inside
            totals['headerSlots' if kind else 'archiveSlots'] += stop-start

    previous = None
    for sid, ordinal, src, pos, dst, label, verb, location in rows:
        require(label == 'm' and location, 'media evidence')
        if (sid, ordinal, src) != previous:
            previous = sid, ordinal, src
            require(db.execute("""SELECT 1 FROM inspections WHERE sid=? AND ordinal=?
                                  AND k=? AND status='other'""", previous).fetchone(), 'media owner')
            next_pos = 0
        require(pos == next_pos, 'media position')
        next_pos += 1
        if verb == 'media':
            require(dst.startswith('depot:'), 'media path namespace')
            totals['mediaPaths'] += 1
        else:
            require(dst.startswith(('wwise.bank:', 'wwise.media:', 'opus.audio:')), 'audio namespace')
            totals['audioIdentifiers'] += 1
    expected = dict(archiveSlots=saved['rdarEdges'], headerSlots=saved['headerImports'],
                    embeddedSlots=saved['embedded'], mediaPaths=saved['media']['links'],
                    audioIdentifiers=saved['media']['numeric'])
    for metric, value in expected.items():
        require(totals[metric] == value, metric)
    return dict(totals, repeatedExternalSlots=totals['repeatedExternalSlots'])


def neighbors(reader, key, direction):
    cursor = 0
    while True:
        page = reader.neighbors(key, direction, 41, cursor)
        yield from page['matches']
        if not page['truncated']:
            return
        require(page['nextCursor'] > cursor, 'neighbor pagination')
        cursor = page['nextCursor']


def examples(reader, saved):
    # Independent expected positions for the vendor and mechanic appearances.
    vendor = 'depot:16981794023684367237'
    appearances = ['depot:6983223067121973451', 'depot:16216676849644611311']
    faces = {'depot:9562379042030747676': 8, 'depot:15310493020661802135': 52}
    copies = 'depot:4202529424089658858'
    targets = set(appearances) | set(faces)
    reverse = {}
    for key in targets:
        items = list(neighbors(reader, key, 'usedBy'))
        reverse[key] = items
        require(len({e['id'] for e in items}) == len(items), 'unique occurrence IDs')
        if key in faces:
            expected = saved['originalTargets'][key[6:]]
            require(reader.providers(key)[0] == 'absent-in-scope', 'missing control')
            require(len(items) == expected['occurrences'] and
                    len({e['source'] for e in items}) == expected['sources'], 'paged face counts')

    checked = 0
    for src in [vendor, *appearances, copies]:
        outgoing = [e for e in neighbors(reader, src, 'uses') if e['target'] in targets]
        for dst in targets:
            forward = [e for e in outgoing if e['target'] == dst]
            backward = [e for e in reverse[dst] if e['source'] == src]
            require(forward == backward, 'forward and reverse evidence')
        slots = [(e['target'], e['import']['ordinal']) for e in outgoing]
        if src == vendor:
            require(slots == [(appearances[0], 0), (appearances[1], 1)], 'vendor positions')
        elif src in appearances:
            require(slots == list(faces.items()), 'appearance positions')
        else:
            repeated = [e for e in outgoing if e['target'] == next(iter(faces))]
            require(len(repeated) == 2 and len({e['location'] for e in repeated}) == 2,
                    'repeated face import across physical copies')
        require(all(e['condition'] == 'unknown' for e in outgoing), 'stock activation uncertainty')
        checked += len(outgoing)

    empty = reader.inspect('depot:10002881314758726542', limit=1)
    checks = empty['reading']['checks']
    require(empty['resolution'] == 'ambiguous' and len(checks) == 2
            and not any(p['selected'] for p in empty['providers'])
            and all(c['status'] == 'decoded' and c['imports'] == 0
                    and 'fields or scripts' in c['explanation'] for c in checks), 'empty copies')
    return dict(identicalBidirectionalExamples=checked, emptyCopies=len(checks),
                missingAnimations=len(faces), referringAppearances=len(appearances))


def audit(catalog, saved):
    path = current(HOME, catalog)
    with Reader(path) as reader:
        db, info = reader.db, reader.info
        require(info['id'] == catalog and info['kind'] == 'stock' and info.get('deep')
                and info['snapshot'] == saved['snapshot'] and info['build'] == saved['build']
                and db.execute('PRAGMA query_only').fetchone()[0], 'pinned read-only catalog')
        db.execute('PRAGMA cache_size=-65536')
        print(catalog, 'checking SQLite tables and indexes', flush=True)
        require([row[0] for row in db.execute('PRAGMA integrity_check')] == ['ok'], 'SQLite integrity')
        require(db.execute('SELECT count(*) FROM providers').fetchone()[0] == saved['checked']
                == db.execute('SELECT count(*) FROM inspections').fetchone()[0]
                == db.execute("""SELECT count(*) FROM providers p JOIN inspections i
                    ON i.sid=p.sid AND i.ordinal=p.ordinal AND i.k=p.k""").fetchone()[0], 'copy coverage')
        require(db.execute('SELECT count(*) FROM edges NOT INDEXED').fetchone()[0] == info['edges'],
                'edge table count')
        forward = index_totals(db, 'by_source', 'src', info['edges'])
        reverse = index_totals(db, 'by_target', 'dst', info['edges'])
        print(catalog, 'reconciling', info['edges'], 'occurrence positions', flush=True)
        slots = check_slots(db, saved)
        controls = examples(reader, saved)
        correspondence = correspondence_report(db)
        deep = info.get('deep') or {}
        require(correspondence['archiveDependencyRows'] == info.get('rdarEdges'), 'dependency row count')
        require(correspondence['headerImportRows'] == info.get('imports'), 'header import row count')
        require(correspondence['edgeRows'] == info.get('edges'), 'edge row count')
        require(correspondence['cr2wEmbeddedHandles'] == deep.get('embedded'), 'embedded handle count')
        require(correspondence['headerFlags'] == deep.get('flags'), 'header flag composition')
        require(correspondence['matchedPairs'] == correspondence['flag0HeaderImports'], 'flag-0 correspondence')
        require(path == current(HOME, catalog), 'unchanged snapshot')
        composition = {k: correspondence[k] for k in (
            'archiveDependencyRows', 'flag0HeaderImports', 'headerImportRows',
            'cr2wExternalImports', 'cr2wEmbeddedHandles', 'headerFlags', 'mediaRows',
            'edgeRows', 'matchedPairs', 'unmatchedDependencies', 'unmatchedFlag0Imports')}
        return dict(catalog=catalog, build=info['build'], snapshot=info['snapshot'],
                    sqliteIntegrity='ok', physicalCopies=saved['checked'], forward=forward,
                    reverse=reverse, positions=slots, controls=controls,
                    composition=composition, correspondence=correspondence)


def inputs_manifest():
    plan = ROOT / 'planning'
    calibration = plan / 'calibration.json'
    catalogs = {}
    for catalog in ('stock25', 'stock251'):
        path = current(HOME, catalog)
        catalogs[catalog] = dict(file=path.name, sha256=sha256_large(path))
    return dict(calibration=dict(file=calibration.name, sha256=sha256_file(calibration)),
                catalogs=catalogs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='recompute and compare without writing')
    args = parser.parse_args()
    plan = ROOT / 'planning'
    saved = json.loads((plan/'calibration.json').read_text('utf8'))
    inputs = inputs_manifest()
    builds = [audit(key, data) for key, data in zip(('stock25','stock251'), saved['builds'], strict=True)]
    require(inputs == inputs_manifest(), 'inputs changed during Phase 2 audit')
    report = dict(check='Phase 2 reference reconciliation', sqlite=sqlite3.sqlite_version,
                  inputs=inputs, builds=builds)
    save_receipt(plan/'phase2.json', json.dumps(report, indent=2)+'\n', check=args.check)
    print('Both snapshots passed. ' + ('planning/phase2.json matches.' if args.check else 'Wrote planning/phase2.json.'))


if __name__ == '__main__':
    main()
