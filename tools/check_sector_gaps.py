"""Audit unresolved sector placement IDs against pinned inventory and embedded owners."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
import math
from pathlib import Path, PureWindowsPath
import sys

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

from edgedb.names import depot_id
from edgedb.query import Reader
from edgedb.receipts import save_receipt
from edgedb.sector_nodes import VERSION, ROW, PAGE, INDEX_ROW, _inflate, _read_page, _record
from edgedb.storage import HOME, current, open_readonly
from edgedb.headers import MAX_BLOCK

OUTPUT = BASE/'planning'/'sector-gaps.json'


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def find_embedded(reader, targets):
    """Check both stored pathHash values and exact imported path spellings."""
    result = defaultdict(list)
    owners = edges = nonzero = 0
    sql = """SELECT src,sid,ordinal,pos,guard FROM edges INDEXED BY by_target
             WHERE dst GLOB 'embedded:*' AND label='h'"""
    for source, sid, ordinal, slot, raw in reader.db.execute(sql):
        path, _, _, encoded = json.loads(raw)
        by_name = 'depot:'+depot_id(path)
        edges += 1
        for item in json.loads(encoded):
            owners += 1
            by_id = 'depot:'+item['pathHash']
            nonzero += int(item['pathHash'] != '0')
            for match, basis in ((by_name, 'spelling'), (by_id, 'pathHash')):
                if match in targets:
                    result[match].append(dict(key=source, sid=sid, ordinal=ordinal, chunk=item['chunk'],
                                              slot=slot, basis=basis, path=path))
    check(owners == reader.db.execute('SELECT sum(embedded) FROM inspections').fetchone()[0],
          'Embedded owner counts disagree with the inventory')
    return result, dict(ownerRows=owners, importSlots=edges, nonzeroStoredHashes=nonzero,
                        matchingTargets=len(result), matches=sum(map(len, result.values())))


def nonfinite(db, catalog, summary):
    """Separate transform anomalies from explicit values in distance fields."""
    by_field = Counter()
    affected = 0
    sql = """SELECT d.metadata,b.id,b.records FROM details d JOIN buffers b ON d.dataId=b.id
             JOIN sectors s ON s.result=d.result WHERE s.catalog=?
             AND json_extract(d.counts,'$.nonFinite')>0"""
    for raw, data_id, count in db.execute(sql, (catalog,)):
        meta = json.loads(_inflate(raw, MAX_BLOCK))
        for page, content in db.execute('SELECT page,content FROM pages WHERE dataId=?', (data_id,)):
            data = _read_page(content, min(PAGE, count-page*PAGE))
            for i, values in enumerate(INDEX_ROW.iter_unpack(data)):
                if all(map(math.isfinite, values[:20])) and all(map(math.isfinite, values[28:30])):
                    continue
                affected += 1
                row = _record(meta, page*PAGE+i, values)
                for field, value in row['nonFinite'].items():
                    by_field[field, value, row['type']] += 1
    check(affected == summary['nonFinite'], 'Non-finite field count differs from the placement pass')
    return dict(records=affected, fields=[dict(field=f, value=v, type=t, count=n)
                                          for (f, v, t), n in sorted(by_field.items())])


def audit(db, catalog, other):
    with Reader(current(HOME, catalog)) as reader, Reader(current(HOME, other)) as comparison:
        snapshot = reader.info['snapshot']
        entry = db.execute('SELECT summary FROM info WHERE catalog=? AND snapshot=? AND version=?',
                           (catalog, snapshot, VERSION)).fetchone()
        check(entry, 'Placement index is missing or stale')
        summary = json.loads(entry[0])
        sql = """SELECT i.target,s.k,s.sid,s.ordinal,count(*),min(u.record)
                 FROM inplace i JOIN uses u ON u.target=i.target
                 JOIN details d INDEXED BY data_result ON d.dataId=u.dataId
                 JOIN sectors s INDEXED BY result_owner ON s.result=d.result AND s.catalog=i.catalog
                 WHERE i.catalog=? AND i.providers=0 GROUP BY i.target,s.sid,s.ordinal
                 ORDER BY i.target,s.sid,s.ordinal"""
        uses, owners, resources = defaultdict(list), {}, set()
        for target, source, sid, ordinal, count, first in db.execute(sql, (catalog,)):
            key = 'depot:'+str(target+2**63)
            label = f'{sid}/{ordinal}'
            owners.setdefault(label, dict(key=source, name=reader.name(source), sid=sid, ordinal=ordinal))
            resources.add(source)
            uses[key].append(dict(owner=label, count=count, firstRecord=first, firstOffset=first*ROW.size+104))
        check(len(uses) == summary['external']['absent'], 'Absent target count differs from reverse index')
        checked, embedded = find_embedded(reader, uses)
        same_name = defaultdict(list)
        for key, name in reader.db.execute(
                "SELECT DISTINCT k,name FROM names WHERE name LIKE '%.streamingsector_inplace' ORDER BY k,name"):
            same_name[PureWindowsPath(name).name].append((key, name))
        details = []
        stats = Counter()
        for key, locations in uses.items():
            check(not reader.db.execute('SELECT 1 FROM providers WHERE k=? LIMIT 1', (key,)).fetchone(),
                  'An absent target now has a direct provider')
            alternate_count = comparison.db.execute('SELECT count(*) FROM providers WHERE k=?', (key,)).fetchone()[0]
            rows = reader.db.execute("""SELECT src,sid,ordinal,pos,guard FROM edges INDEXED BY by_target
                                        WHERE dst=? AND label='h' ORDER BY sid,ordinal,pos""", (key,))
            paths, candidates = {}, {}
            for source, sid, ordinal, slot, raw in rows:
                path = json.loads(raw)[0]
                check('depot:'+depot_id(path) == key, 'Header path does not match its depot ID')
                paths.setdefault(path, dict(path=path, source=source, sid=sid, ordinal=ordinal, slot=slot))
                for other_id, other_path in same_name[PureWindowsPath(path).name]:
                    if other_id == key or other_path == path:
                        continue
                    copies = reader.db.execute('SELECT count(*) FROM providers WHERE k=?', (other_id,)).fetchone()[0]
                    if copies:
                        check('depot:'+depot_id(other_path) == other_id, 'Invalid alternate spelling')
                        candidates[other_id] = dict(key=other_id, path=other_path, providers=copies)
            total = sum(x['count'] for x in locations)
            stats['uses'] += total
            stats['targetsWithHeaderSpelling'] += int(bool(paths))
            stats['targetsWithSameFilename'] += int(bool(candidates))
            stats['targetsPresentInOtherBuild'] += int(alternate_count > 0)
            details.append(dict(key=key, uses=total, locations=locations, embedded=checked.get(key, []),
                                otherBuildProviders=alternate_count, spellings=list(paths.values()),
                                sameFilenameCandidates=list(candidates.values())))
        check(stats['uses'] == summary['external']['unresolvedUses'], 'Absent hash use count differs from index')
        labels = Counter(PureWindowsPath(reader.name(k) or 'unknown').stem.split('_')[0] for k in sorted(resources))
        return dict(snapshot=snapshot, comparedWith=other, otherSnapshot=comparison.info['snapshot'],
                    targets=len(uses), resources=len(resources), providers=len(owners), filenameGroups=dict(sorted(labels.items())),
                    **stats, embeddedAudit=embedded, nonFinite=nonfinite(db, catalog, summary),
                    owners=owners, gaps=details)


def main(check=False):
    with closing(open_readonly(HOME/'structures'/'nodes.sqlite')) as db:
        catalogs = {a: audit(db, a, b) for a, b in [('stock25', 'stock251'), ('stock251', 'stock25')]}
    first, second = ({x['key'] for x in info['gaps']} for info in catalogs.values())
    out = dict(version=VERSION, sharedAbsentIDs=len(first & second), onlyStock25=sorted(first-second),
               onlyStock251=sorted(second-first), catalogs=catalogs,
               interpretation='No direct provider means no exact depot ID in that stock catalog. '
                              'The embedded audit checks both explicit path hashes and imported spelling hashes. '
                              'Same-filename candidates keep their own depot IDs and are never substituted.',
               locations='Owner IDs are archive source ID / physical ordinal. Each firstOffset is the external '
                         'hash field in the decoded nodeData buffer. Use node_users for all matching locations.')
    save_receipt(OUTPUT, json.dumps(out, indent=2)+'\n', check=check)
    if check: print('planning/sector-gaps.json matches.')
    for catalog, info in catalogs.items():
        print(catalog, json.dumps({k: v for k, v in info.items() if k not in ('owners', 'gaps')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='recompute and compare without writing')
    main(check=parser.parse_args().check)
