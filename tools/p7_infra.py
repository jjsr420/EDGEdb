"""Build and check Phase 7.2 shared-infrastructure support matrix.

Reads .local/p7/world.sqlite, planning/p7-kickoff.json, and stock251 read-only.
Writes planning/p7-infra.json and docs/P7_INFRA.md.
"""
import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p7_infra import classify_node_domain, render_infra_markdown  # noqa: E402
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p7-infra.json'
DOC = ROOT / 'docs' / 'P7_INFRA.md'
WORLD_DB = HOME / 'p7' / 'world.sqlite'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def build():
    need(WORLD_DB.exists(), f'Missing {WORLD_DB}; run tools/p7_world.py first')
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']

    by_domain = defaultdict(list)
    total_chunks = 0
    total_classes = 0

    with closing(open_readonly(WORLD_DB)) as wdb, closing(open_readonly(current(HOME, CAT))) as db:
        for cls_name, cnt in wdb.execute('SELECT class, count FROM sector_node_classes ORDER BY count DESC, class ASC'):
            dom = classify_node_domain(cls_name)
            by_domain[dom].append((cls_name, cnt))
            total_chunks += cnt
            total_classes += 1

        desc_total = wdb.execute('SELECT count(*) FROM sector_descriptors').fetchone()[0]
        desc_keys = {r[0] for r in wdb.execute('SELECT DISTINCT sector_key FROM sector_descriptors WHERE sector_key IS NOT NULL')}
        decoded_rows = wdb.execute('SELECT count(*) FROM sectors').fetchone()[0]
        decoded_keys = {r[0] for r in wdb.execute('SELECT DISTINCT k FROM sectors')}
        unresolved = sorted(desc_keys - decoded_keys)
        unresolved_no_prov = 0
        for uk in unresolved:
            if db.execute('SELECT count(*) FROM providers WHERE k=?', (uk,)).fetchone()[0] == 0:
                unresolved_no_prov += 1

    domains_out = []
    for dom, items in by_domain.items():
        items_sorted = sorted(items, key=lambda kv: (-kv[1], kv[0]))
        domains_out.append({
            'domain': dom,
            'classCount': len(items_sorted),
            'chunkCount': sum(v for _, v in items_sorted),
            'topClasses': [[k, v] for k, v in items_sorted[:3]],
        })
    domains_out.sort(key=lambda r: (-r['chunkCount'], r['domain']))

    return {
        'schema': 1,
        'phase': 'P7',
        'package': 'P7.2',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'runtimeClaimsMade': False,
        'counts': {
            'totalSectorNodeClasses': total_classes,
            'totalSectorNodeChunks': total_chunks,
            'domains': len(domains_out),
            'descriptorsTotal': desc_total,
            'distinctDescribedSectorKeys': len(desc_keys),
            'decodedSectorRows': decoded_rows,
            'distinctDecodedSectorKeys': len(decoded_keys),
            'resolvedDescribedKeys': len(desc_keys & decoded_keys),
            'unresolvedDescribedKeys': len(unresolved),
            'unresolvedDescribedNoProvider': unresolved_no_prov,
        },
        'domains': domains_out,
        'limits': [
            'Classification is deterministic by node-class name tokens; `other` holds unclassified node/helper classes.',
            f'{len(unresolved)} distinct sector keys referenced by `worldStreamingBlock.descriptors` are not in decoded `sectors` ({unresolved_no_prov} with `providers = 0`).',
            'Counts reflect decoded CR2W chunks across all 47,988 stock PC 2.51 `worldStreamingSector` rows; no runtime streaming claim is made.',
        ],
    }


def main():
    ap = argparse.ArgumentParser(description='Build or check P7.2 shared-infrastructure support matrix.')
    ap.add_argument('--check', action='store_true', help='Verify JSON and markdown match live world.sqlite.')
    args = ap.parse_args()
    report = build()
    raw_json = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_infra_markdown(report).encode('utf-8')
    if args.check:
        need(OUT.exists(), f'Missing {OUT}')
        need(DOC.exists(), f'Missing {DOC}')
        need(OUT.read_bytes() == raw_json, f'{OUT} is out of date')
        need(DOC.read_bytes() == raw_md, f'{DOC} is out of date')
    else:
        OUT.write_bytes(raw_json)
        DOC.write_bytes(raw_md)
    print(json.dumps({'ok': True, **report['counts']}))


if __name__ == '__main__':
    main()
