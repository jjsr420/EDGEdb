"""Record two independent read-only stock archive-index scans for Phase 1."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edgedb.rdar import read_archive  # noqa: E402
from edgedb.receipts import save_receipt  # noqa: E402
from edgedb.stock import approved, manifest, stamp  # noqa: E402
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

CATALOGS = ('stock25', 'stock251')
OUTPUT = ROOT / 'planning' / 'p1-reproducibility.json'


def scan_indexes(root, inputs):
    """Read all registered RDAR headers and indexes and return their pinned metadata."""
    base = Path(root) / 'archive' / 'pc'
    rows = {}
    for name, expected in sorted(inputs['archives'].items()):
        path = base / name
        before = stamp(path)
        archive = read_archive(path)
        if stamp(path) != before or before != expected:
            raise ValueError('Archive changed during inventory scan: ' + name)
        rows[name] = dict(header=archive.header_sha256, idx=archive.index_sha256,
                          size=archive.size, total=len(archive.rows),
                          distinctIds=len({row[1] for row in archive.rows}),
                          dependencies=len(archive.dependencies))
    return rows


def digest(rows):
    raw = json.dumps(rows, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return sha256(raw).hexdigest()


def build_proof(roots):
    builds = {}
    for catalog in CATALOGS:
        root = Path(roots[catalog])
        inputs = manifest(root)
        profile = approved(inputs['build'])
        registered = {name for name in inputs['archives']}
        if not registered or not {'archive/pc/' + name for name in registered} <= set(profile['files']):
            raise ValueError('Archive list differs from registered profile for ' + catalog)
        with closing(open_readonly(current(HOME, catalog))) as db:
            info = json.loads(db.execute("SELECT v FROM meta WHERE k='info'").fetchone()[0])
            published = [dict(row) for row in db.execute(
                'SELECT name,header,idx,size,total,distinctIds,dependencies FROM sources ORDER BY name')]
        if info['build'] != inputs['build']:
            raise ValueError('Game build differs from published inventory for ' + catalog)
        first = scan_indexes(root, inputs)
        if manifest(root) != inputs:
            raise ValueError('Inputs changed during first scan for ' + catalog)
        second = scan_indexes(root, inputs)
        if manifest(root) != inputs:
            raise ValueError('Inputs changed during second scan for ' + catalog)
        expected_sources = [dict(name=name, **row) for name, row in sorted(first.items())]
        builds[catalog] = dict(
            build=info['build'], snapshot=info['snapshot'], archiveCount=len(first),
            scanA_sha256=digest(first), scanB_sha256=digest(second), agree=first == second,
            publishedSourcesAgree=published == expected_sources,
            archives=first,
        )
    return dict(schema='edgedb.p1-reproducibility.1',
                scope='Two read-only scans of all registered RDAR headers and indexes per build. '
                      'The scans use the pinned input manifest, reject archive changes and compare '
                      'with the published sources table. This does not rebuild catalog SQLite tables.',
                builds=builds)


def parse_roots(items):
    roots = {}
    for item in items:
        if '=' not in item:
            raise ValueError('Use --root CATALOG=PATH')
        catalog, path = item.split('=', 1)
        if catalog not in CATALOGS or not path or catalog in roots:
            raise ValueError('Use one --root for stock25 and one for stock251')
        roots[catalog] = path
    if set(roots) != set(CATALOGS):
        raise ValueError('Supply --root stock25=PATH and --root stock251=PATH')
    return roots


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='recompute and compare without writing')
    parser.add_argument('--root', action='append', default=[], metavar='CATALOG=PATH')
    args = parser.parse_args()
    proof = build_proof(parse_roots(args.root))
    for catalog, item in proof['builds'].items():
        if not item['agree'] or not item['publishedSourcesAgree']:
            raise ValueError('Phase 1 scans or source rows differ for ' + catalog)
    save_receipt(OUTPUT, json.dumps(proof, indent=2) + '\n', check=args.check)
    print('P1 reproducibility proof ' + ('matches.' if args.check else 'written.'))


if __name__ == '__main__':
    main()
