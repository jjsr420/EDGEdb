"""Build or check Phase 8.4 scoped live-observation rollup."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p8_report import build_p8_exit, render_p8_exit_md  # noqa: E402

PLAN = ROOT / 'planning'
PREDICTIONS = PLAN / 'p8-predictions.json'
BOUNDARY = PLAN / 'p8-boundary.json'
PREFLIGHT = PLAN / 'p8-preflight.json'
OBSERVATION = PLAN / 'p8-observation.json'
OUT_JSON = PLAN / 'p8-exit.json'
OUT_MD = ROOT / 'docs' / 'P8_EXIT.md'


def load_inputs():
    return (
        json.loads(PREDICTIONS.read_text(encoding='utf-8')),
        json.loads(BOUNDARY.read_text(encoding='utf-8')),
        json.loads(PREFLIGHT.read_text(encoding='utf-8')),
        json.loads(OBSERVATION.read_text(encoding='utf-8')),
    )


def main():
    ap = argparse.ArgumentParser(description='Build or verify P8.4 scoped observation rollup.')
    ap.add_argument('--check', action='store_true', help='Recompute and compare without writing.')
    args = ap.parse_args()

    preds, boundary, preflight, obs = load_inputs()
    report = build_p8_exit(preds, boundary, preflight, obs)
    json_bytes = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    md_bytes = render_p8_exit_md(report).encode('utf-8')

    if args.check:
        if not OUT_JSON.exists() or not OUT_MD.exists():
            raise SystemExit('Missing planning/p8-exit.json or docs/P8_EXIT.md')
        if OUT_JSON.read_bytes() != json_bytes:
            raise SystemExit('planning/p8-exit.json drift detected')
        if OUT_MD.read_bytes() != md_bytes:
            raise SystemExit('docs/P8_EXIT.md drift detected')
        if not report['allChecksPassed']:
            raise SystemExit(f"P8.4 checks failed: {report['passedChecks']}/{report['totalChecks']}")
    else:
        OUT_JSON.write_bytes(json_bytes)
        OUT_MD.write_bytes(md_bytes)

    print(json.dumps({
        'ok': report['allChecksPassed'],
        'status': report['status'],
        'passedChecks': report['passedChecks'],
        'totalChecks': report['totalChecks'],
        'observed': report['counts']['labels']['observed'],
        'unobserved': report['counts']['labels']['unobserved'],
        'liveSessionId': report['liveSessionId'],
    }))


if __name__ == '__main__':
    main()
