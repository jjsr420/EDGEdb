"""Check the complete stock inventories and vendor imports against the pinned game baseline."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edgedb.compare import compare
from edgedb.names import depot_id
from edgedb.query import Reader
from edgedb.stock import approved
from edgedb.storage import ROOT, HOME, current

BASELINE = ROOT/'planning/baselines.json'
REPORT = ROOT/'planning/calibration.json'
STOCK = ('stock25','stock251')
PAIR = ('depot:16981794023684367237','depot:6983223067121973451')
CASES = ('depot:9562379042030747676','depot:15310493020661802135')


def check(actual, expected, item):
    if actual != expected:
        raise ValueError(f'{item} differs. Measured {actual!r}, expected {expected!r}')


def inventory(r, cat):
    info = r.info
    check((info['kind'],info['id']),('stock',cat),'catalog selection')
    sources = {row['name']:row for row in r.db.execute('SELECT * FROM sources ORDER BY name')}
    profile = approved(info['build'])
    expected_archives = {relative.removeprefix('archive/pc/') for relative in profile['files']
                         if relative.startswith('archive/pc/')}
    check(set(sources), expected_archives, 'registered archive names for ' + cat)
    paths = {}
    for k in PAIR+CASES:
        path = r.name(k)
        check('depot:'+depot_id(path),k,'stock name')
        paths[k] = path
    def hits(keys):
        return sum(bool(r.providers(k)[1]) for k in keys)
    counts = dict(archiveCount=len(sources),baseCount=sum(s.startswith('content/') for s in sources),
                  ep1Count=sum(s.startswith('ep1/') for s in sources),
                  totalFileEntries=info['rows'],distinctPathIds=info['distinct'],
                  repeatedRowsWithinArchives=info['repeats'],sumOfUniqueFileIdsPerArchive=info['perArchiveDistinct'],
                  templateHits=hits(PAIR),unresolvedTargetHits=hits(CASES))
    check((counts['templateHits'],counts['unresolvedTargetHits']),(2,0),'stock template and facial animation controls')
    check(counts['baseCount']+counts['ep1Count'],len(sources),'archive scope')
    for src,dst in [(PAIR[0],PAIR[1]),*((PAIR[1],v) for v in CASES)]:
        exists = r.db.execute("SELECT 1 FROM edges WHERE src=? AND dst=? AND label='h' LIMIT 1",(src,dst)).fetchone()
        check(bool(exists),True,'vendor import')
    archives = {k:{field:v[field] for field in ('idx','header','total','dependencies','size','distinctIds')}
                for k,v in sources.items()}
    return dict(counts,build=info['build'],catalog=cat,snapshot=info['snapshot'],archives=archives,paths=paths)


def measure(left, right):
    stock = []
    for cat,file in zip(STOCK,(left,right)):
        with Reader(file) as r:
            stock.append(inventory(r,cat))
    check(stock[0]['paths'],stock[1]['paths'],'common calibration paths')
    diff = compare(left,right)
    return dict(version='game-inventory-1',stock=stock,
                comparison={k:v for k,v in diff.items() if isinstance(v,int)})


def validate_reproducibility(proof, builds):
    check(proof.get('schema'), 'edgedb.p1-reproducibility.1', 'P1 reproducibility schema')
    for catalog, build in zip(STOCK, builds):
        item = (proof.get('builds') or {}).get(catalog) or {}
        check(item.get('agree') is True and item.get('publishedSourcesAgree') is True and
              item.get('snapshot') == build['snapshot'] and
              item.get('scanA_sha256') == item.get('scanB_sha256'),
              True, 'P1 reproducibility proof for ' + catalog)
        archives = item.get('archives') or {}
        valid = all(isinstance(row, dict) and isinstance(row.get('header'), str) and
                    len(row['header']) == 64 and isinstance(row.get('idx'), str) and len(row['idx']) == 64 and
                    all(isinstance(row.get(key), int) for key in ('size', 'total', 'distinctIds', 'dependencies'))
                    for row in archives.values())
        check(len(archives) == item.get('archiveCount') == 57 and valid,
              True, 'P1 reproducibility archive manifest for ' + catalog)


def calibrate(left, right, record=False):
    baseline = measure(left,right)
    if not record:
        expected = json.loads(BASELINE.read_bytes())
        check(baseline['version'],expected['version'],'baseline version')
        check(len(expected['stock']),len(STOCK),'baseline scope')
        for actual,saved in zip(baseline['stock'],expected['stock']):
            check(set(actual['archives']),set(saved['archives']),'archive inventory')
            for name,values in actual['archives'].items():
                check(values,saved['archives'][name],name)
            for k,v in actual.items():
                if k!='archives':
                    check(v,saved[k],k)
        check(baseline['comparison'],expected['comparison'],'version comparison')
    report = dict(kind='game inventory',builds=[],comparison=baseline['comparison'])
    for index,file in enumerate((left,right)):
        prior = baseline['stock'][index]
        counts = {k:v for k,v in prior.items() if isinstance(v,int)}
        with Reader(file) as r:
            info = r.info
            check(info['snapshot'],prior['snapshot'],'inventory changed')
            dep_rows = sum(s['dependencies'] for s in prior['archives'].values())
            check(info.get('rdarEdges', info['edges']), dep_rows, 'dependency occurrences')
            stats = {}
            for key,sql in [
                ('sourcesWithSpans','SELECT count(distinct src) FROM edges NOT INDEXED WHERE label IS NULL'),
                ('distinctTargets','SELECT count(distinct dst) FROM edges NOT INDEXED WHERE label IS NULL'),
                ('absentTargetIds','SELECT count(*) FROM (SELECT DISTINCT dst FROM edges NOT INDEXED WHERE label IS NULL) e '
                                   'WHERE NOT EXISTS (SELECT 1 FROM providers WHERE k=e.dst)'),
                ('ambiguousNames','SELECT count(*) FROM (SELECT k FROM names GROUP BY k HAVING count(DISTINCT name)>1)')]:
                stats[key] = r.db.execute(sql).fetchone()[0]
            if info.get('deep'):
                checks = info['deep']
                stats.update(headersDecoded=checks['decoded'], other=checks['other'],
                             failed=checks['failed'], checked=checks['checked'],embedded=checks['embedded'],
                             withImports=checks['withImports'],zero=checks['zero'],
                             distinctExternal=checks['distinctExternal'],missingOccurrences=checks['missingOccurrences'],
                             media=checks['media'])
                stats['originalTargets'] = {}
                for key in CASES:
                    ident = key[6:]
                    matches = r.db.execute("SELECT COUNT(*),COUNT(DISTINCT src) FROM edges "
                                           "WHERE dst=? AND verb='imports'",('depot:'+ident,)).fetchone()
                    stats['originalTargets'][ident] = dict(occurrences=matches[0],sources=matches[1])
                actual = dict(r.db.execute("SELECT COALESCE(label,'rdar'),count(*) FROM edges "
                                           "NOT INDEXED GROUP BY label"))
                check(actual.get('h'),info['imports'],'published import rows')
                check(actual.get('rdar'),dep_rows,'published RDAR occurrences')
                check(actual.get('m',0),checks['media']['numeric']+checks['media']['links'],'media tables')
                check(sum(actual.values()),info['edges'],'all edge rows')
                check(r.db.execute('SELECT count(*) FROM inspections').fetchone()[0],info['rows'],'total inspected')
                # Compare by physical owner and target including repeat multiplicities.
                # No assumption that the archive preserves the original import order.
                stats['archiveFlagZeroDifferences'] = r.db.execute("""
                    SELECT count(*) FROM (
                      SELECT sid,ordinal,dst,SUM(CASE WHEN label IS NULL THEN 1 ELSE -1 END) AS diff
                      FROM edges NOT INDEXED
                      WHERE label IS NULL OR (label='h' AND json_extract(guard,'$[1]')=0)
                      GROUP BY sid,ordinal,dst HAVING diff != 0
                    )""").fetchone()[0]
                stats['profileKeys'] = {name: 'archive/pc/' + name for name in sorted(prior['archives'])}
                stats['names'] = dict(
                    rows=r.db.execute('SELECT count(*) FROM names').fetchone()[0],
                    distinctKeys=r.db.execute('SELECT count(DISTINCT k) FROM names').fetchone()[0],
                    providerIds=info['distinct'], providerIdsNamed=info['named'])
            report['builds'].append(dict(counts, build=info['build'], snapshot=info['snapshot'],
                rdarEdges=info.get('rdarEdges',info['edges']), headerImports=info.get('imports',0),
                missingImports=info.get('missingImports',0), named=info['named'], unnamed=info['distinct']-info['named'],
                databaseBytes=file.stat().st_size, **stats))
    if record:
        BASELINE.write_text(json.dumps(baseline,indent=2)+'\n',encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--record',action='store_true',help='Replace the pinned stock baseline and report')
    mode.add_argument('--check',action='store_true',help='Compare with the saved stock report without writing')
    args = parser.parse_args()
    output = calibrate(*(current(HOME,k) for k in STOCK),record=args.record)
    if args.check:
        check(output,json.loads(REPORT.read_bytes()),'calibration report')
        proof_path = ROOT/'planning/p1-reproducibility.json'
        check(proof_path.is_file(), True, 'P1 reproducibility proof exists')
        proof = json.loads(proof_path.read_text('utf8'))
        validate_reproducibility(proof, output['builds'])
    else:
        REPORT.write_text(json.dumps(output,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(output,indent=2))
