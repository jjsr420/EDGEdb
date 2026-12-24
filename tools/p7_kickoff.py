"""Build and check Phase 7 kickoff inventory (strictly read-only).

Reads stock251 catalog SQLite and structures/index.sqlite read-only.
Writes planning/p7-kickoff.json and docs/P7_KICKOFF.md.
"""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p7_kickoff import WORLD_ROOT_SQL, render_p7_kickoff_markdown  # noqa: E402
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p7-kickoff.json'
DOC = ROOT / 'docs' / 'P7_KICKOFF.md'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def build():
    dbfile = current(HOME, CAT)
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    ix_path = HOME / 'structures' / gen / 'index.sqlite'

    with closing(open_readonly(dbfile)) as db, closing(open_readonly(ix_path)) as ix:
        roots = [
            r[0]
            for r in ix.execute(f'SELECT DISTINCT root FROM records WHERE {WORLD_ROOT_SQL} ORDER BY root')
        ]
        sha_to_root = {
            r[0]: r[1]
            for r in ix.execute(
                f"SELECT sha, root FROM records WHERE root IN ({','.join('?' * len(roots))})",
                roots,
            )
        }
        counts = Counter()
        for (sha,) in db.execute("SELECT sha FROM inspections WHERE status='decoded'"):
            rt = sha_to_root.get(sha)
            if rt:
                counts[rt] += 1

    root_counts = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    total = sum(v for _, v in root_counts)

    join = json.loads((PLAN / 'p6-anim-join.json').read_bytes())
    seam = join.get('seam') or {}
    seam_checks = seam.get('checks') or []
    need(seam.get('joinComplete') is True, 'p6-anim-join seam.joinComplete must be true after full closure')
    need(seam.get('allChecksPassed') is True and bool(seam_checks),
         'p6-anim-join seam checks must pass')
    need(seam.get('remaining') == {'animsets': 0, 'pairs': 0, 'events': 0},
         'p6-anim-join seam remaining counts must be zero')
    seam_open_items = [
        {key: item.get(key) for key in ('id', 'phase', 'scope', 'status', 'state', 'title', 'summary')}
        for item in seam.get('openItems') or []
        if isinstance(item, dict)
    ]
    need(seam_open_items == [], 'p6-anim-join seam must record no open items')
    seam_closed_items = [
        {key: item.get(key) for key in ('id', 'phase', 'scope', 'status', 'state', 'title', 'summary')}
        for item in seam.get('closedItems') or []
        if isinstance(item, dict)
    ]
    closed_by_id = {item['id']: item for item in seam_closed_items}
    need(closed_by_id.get('P5.1-graph-ownership', {}).get('state') == 'mis-scoped',
         'p6-anim-join seam must record P5.1-graph-ownership as closed/mis-scoped')
    need(closed_by_id.get('P5.1-animset-population-coverage', {}).get('status') == 'closed'
         and closed_by_id.get('P5.1-animset-population-coverage', {}).get('state') == 'population-census',
         'p6-anim-join seam must record P5.1-animset-population-coverage as closed/population-census')
    need(closed_by_id.get('P5.1-scene-anims-absent-in-stock', {}).get('status') == 'closed'
         and closed_by_id.get('P5.1-scene-anims-absent-in-stock', {}).get('state') == 'absent-characterized',
         'p6-anim-join seam must record P5.1-scene-anims-absent-in-stock as closed/absent-characterized')
    need(closed_by_id.get('P6-indirect-scene-reachability', {}).get('state') == 'indirect-route-run',
         'p6-anim-join seam must record P6-indirect-scene-reachability as closed/indirect-route-run')

    return {
        'schema': 1,
        'phase': 'P7',
        'package': 'P7.0-kickoff',
        'status': 'ready-to-start',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'runtimeClaimsMade': False,
        'counts': {
            'matchedRootClasses': len(root_counts),
            'totalMatchedDecoded': total,
            'worldStreamingSector': counts.get('worldStreamingSector', 0),
            'worldStreamingSectorInplaceContent': counts.get('worldStreamingSectorInplaceContent', 0),
            'worldStreamingBlock': counts.get('worldStreamingBlock', 0),
            'worldStreamingWorld': counts.get('worldStreamingWorld', 0),
            'worldWorldListResource': counts.get('worldWorldListResource', 0),
            'worldAcousticDataResource': counts.get('worldAcousticDataResource', 0),
        },
        'rootCounts': [[k, v] for k, v in root_counts],
        'seam': {
            'source': 'planning/p6-anim-join.json',
            'joinComplete': seam.get('joinComplete'),
            'allChecksPassed': seam.get('allChecksPassed'),
            'checksPassed': sum(1 for chk in seam_checks if isinstance(chk, dict) and chk.get('passed') is True),
            'checksTotal': len(seam_checks),
            'directCounts': seam.get('directCounts'),
            'remaining': seam.get('remaining'),
            'openItems': seam_open_items,
            'closedItems': seam_closed_items,
            'runtimeClaimsMade': False,
        },
    }


def main():
    ap = argparse.ArgumentParser(description='Build or check P7 kickoff inventory.')
    ap.add_argument('--check', action='store_true', help='Verify JSON and markdown match live stock251 scan.')
    args = ap.parse_args()
    report = build()
    raw_json = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_p7_kickoff_markdown(report).encode('utf-8')
    if args.check:
        need(OUT.exists(), f'Missing {OUT}')
        need(DOC.exists(), f'Missing {DOC}')
        need(OUT.read_bytes() == raw_json, f'{OUT} is out of date')
        need(DOC.read_bytes() == raw_md, f'{DOC} is out of date')
    else:
        OUT.write_bytes(raw_json)
        DOC.write_bytes(raw_md)
    print(json.dumps({'ok': True, 'status': report['status'], **report['counts']}))


if __name__ == '__main__':
    main()
