"""Build or check Phase 8.4 scoped live-observation rollup."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p8_report import build_p8_exit, render_p8_exit_md  # noqa: E402

PLAN = ROOT / 'planning'
PUBLIC_INPUTS = ROOT / 'tests' / 'fixtures' / 'p8'
INPUTS = ('p8-predictions.json', 'p8-boundary.json', 'p8-preflight.json', 'p8-observation.json')
OUT_JSON = PLAN / 'p8-exit.json'
OUT_MD = ROOT / 'docs' / 'P8_EXIT.md'
PUBLIC_JSON_SHA256 = 'a5d0e65f6ad6a599082d6f678cf31814fe607019f358e0288a6f54d224f7095c'
HISTORICAL_MD_SHA256 = '2b93656c7204108301a557f7f238fe3e52cec6e1151c54d8d3aa3dc0aa834e9d'


def load_inputs(directory=PLAN):
    return tuple(json.loads((directory / name).read_bytes()) for name in INPUTS)


def render_outputs(*, public):
    report = build_p8_exit(*load_inputs(PUBLIC_INPUTS if public else PLAN))
    if public:
        # Never read from private planning files in public mode. Also omit the
        # empty placeholders produced by the full report's witness schema.
        witnesses = {check['name']: check['witness'] for check in report['checks']}
        live = witnesses['liveRecordAndFloatSelfCheckPassed']
        del live['tweakdbSingletonRva']
        for row in live['records'].values():
            del row['liveInnerValueAddr'], row['liveOuterValueAddr']
        isolation = witnesses['isolationAndRecoveryVerified']
        del isolation['savesBefore'], isolation['savesAfter']
        report['reproduction'] = {
            'mode': 'redacted-historical-evidence',
            'observationDateUtc': '2026-12-22',
            'liveRunPerformed': False,
        }
    json_bytes = (json.dumps(report, indent=2) + '\n').encode('utf-8')
    md_bytes = render_p8_exit_md(report).encode('utf-8')
    return report, json_bytes, md_bytes


def main(argv=None):
    ap = argparse.ArgumentParser(description='Build or verify P8.4 scoped observation rollup.')
    ap.add_argument('--public', action='store_true', help='Replay the bundled redacted historical evidence offline.')
    ap.add_argument('--check', action='store_true', help='Recompute and compare without writing.')
    args = ap.parse_args(argv)
    if not args.public and not all((PLAN / name).is_file() for name in INPUTS):
        ap.error('Missing private P8 inputs in planning/. Use --public for the bundled offline reproduction.')
    report, json_bytes, md_bytes = render_outputs(public=args.public)
    if not report['allChecksPassed']:
        raise SystemExit(f"P8.4 checks failed: {report['passedChecks']}/{report['totalChecks']}")
    outputs = ((OUT_JSON, json_bytes, PUBLIC_JSON_SHA256), (OUT_MD, md_bytes, HISTORICAL_MD_SHA256))
    for path, data, expected in outputs:
        if args.public and sha256(data).hexdigest() != expected:
            raise SystemExit(f'Public reproduction drift detected for {path.name}')
        if args.check and not args.public and not path.exists():
            raise SystemExit(f'Missing {path.name}')
        if (args.check or args.public) and path.exists() and path.read_bytes() != data:
            raise SystemExit(f'{path.name} differs from the generated report. No files were changed.')
    if not args.check:
        for path, data, _ in outputs:
            path.parent.mkdir(parents=True, exist_ok=True)
            if args.public:
                if not path.exists():
                    with path.open('xb') as stream:
                        stream.write(data)
            else:
                path.write_bytes(data)

    print(json.dumps({
        'ok': report['allChecksPassed'],
        'source': 'redacted-historical-evidence' if args.public else 'planning',
        'liveRunPerformed': False,
        'status': report['status'],
        'passedChecks': report['passedChecks'],
        'totalChecks': report['totalChecks'],
        'observed': report['counts']['labels']['observed'],
        'unobserved': report['counts']['labels']['unobserved'],
        'liveSessionId': report['liveSessionId'],
    }))


if __name__ == '__main__':
    main()
