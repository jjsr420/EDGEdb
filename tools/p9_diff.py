"""Build or check Phase 9 (P9.1-P9.5) cross-build diff and exit artifacts."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p9_diff import (  # noqa: E402
    build_p9_exit,
    compute_catalog_diff,
    rehearse_atomic_rollback,
    render_p9_diff_md,
    render_p9_exit_md,
)

LOCAL = ROOT / '.local'
PLAN = ROOT / 'planning'
DIFF_JSON = PLAN / 'p9-diff.json'
EXIT_JSON = PLAN / 'p9-exit.json'
DIFF_MD = ROOT / 'docs' / 'P9_DIFF.md'
EXIT_MD = ROOT / 'docs' / 'P9_EXIT.md'


def resolve_catalog_sqlite(name):
    meta = json.loads((LOCAL / f'{name}.json').read_text(encoding='utf-8'))
    snap = meta['snapshot']
    p = LOCAL / f'{name}-{snap}.sqlite'
    if not p.exists():
        raise SystemExit(f'Missing catalog sqlite: {p}')
    return p


def main():
    ap = argparse.ArgumentParser(description='Build or check P9 cross-build diff.')
    ap.add_argument('--check', action='store_true', help='Recompute and compare without writing.')
    args = ap.parse_args()

    db25 = resolve_catalog_sqlite('stock25')
    db251 = resolve_catalog_sqlite('stock251')
    versions_db = LOCAL / 'structures' / 'p4-versions.sqlite'
    if not versions_db.exists():
        raise SystemExit(f'Missing versions sqlite: {versions_db}')
    diff_doc = compute_catalog_diff(db25, db251, versions_db_path=versions_db)
    rollback = rehearse_atomic_rollback()
    exit_doc = build_p9_exit(diff_doc, rollback)

    diff_json_b = (json.dumps(diff_doc, indent=2, sort_keys=False) + '\n').encode('utf-8')
    exit_json_b = (json.dumps(exit_doc, indent=2, sort_keys=False) + '\n').encode('utf-8')
    diff_md_b = render_p9_diff_md(diff_doc).encode('utf-8')
    exit_md_b = render_p9_exit_md(exit_doc).encode('utf-8')

    if args.check:
        for path, expected in (
            (DIFF_JSON, diff_json_b),
            (EXIT_JSON, exit_json_b),
            (DIFF_MD, diff_md_b),
            (EXIT_MD, exit_md_b),
        ):
            if not path.exists():
                raise SystemExit(f'Missing {path}')
            if path.read_bytes() != expected:
                raise SystemExit(f'Drift detected in {path}')
        if not exit_doc['allChecksPassed']:
            raise SystemExit(f"P9 checks failed: {exit_doc['passedChecks']}/{exit_doc['totalChecks']}")
    else:
        DIFF_JSON.write_bytes(diff_json_b)
        EXIT_JSON.write_bytes(exit_json_b)
        DIFF_MD.write_bytes(diff_md_b)
        EXIT_MD.write_bytes(exit_md_b)

    print(json.dumps({
        'ok': exit_doc['allChecksPassed'],
        'status': exit_doc['status'],
        'passedChecks': exit_doc['passedChecks'],
        'totalChecks': exit_doc['totalChecks'],
        'added': diff_doc['identityDiff']['addedIn251'],
        'removed': diff_doc['identityDiff']['removedFrom251'],
        'changedDigest': diff_doc['identityDiff']['changedDigest'],
        'xbmTexturesChanged': diff_doc['identityDiff']['xbmTexturesChanged'],
    }))


if __name__ == '__main__':
    main()
