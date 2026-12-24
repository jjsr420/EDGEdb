"""Phase 8.3 pre-flight verifier and observation-harness helper.

Never launches the game or modifies game files during --preflight / --check.
Reads planning/p8-boundary.json, planning/fresh-records.json, and the pinned
executable + base tweakdb.bin read-only to verify every pre-launch condition.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p8_observe import (  # noqa: E402
    ALLOWED_RECORDS,
    read_flat_float_at,
    scan_unrecorded_plugins,
    sha256_file,
)

PLAN = ROOT / 'planning'
BOUNDARY = PLAN / 'p8-boundary.json'
FRESH = PLAN / 'fresh-records.json'
OUT = PLAN / 'p8-preflight.json'


def run_preflight():
    boundary = json.loads(BOUNDARY.read_text(encoding='utf-8'))
    fresh = json.loads(FRESH.read_text(encoding='utf-8'))
    pins = boundary['pins']
    exe_path = Path(pins['exePath'])
    game_root = exe_path.parents[2]

    exe_exists = exe_path.exists()
    exe_sha = sha256_file(exe_path) if exe_exists else None
    exe_matches = (exe_sha == pins['exeSha256'])
    unrecorded = scan_unrecorded_plugins(game_root) if game_root.exists() else []

    # Verify exact raw float bytes from base tweakdb.bin using pinned offsets from fresh-records.json
    base_ed = fresh['editions']['base']
    tweakdb_path = game_root / 'r6' / 'cache' / base_ed['file']
    flat_reads = {}
    if tweakdb_path.exists():
        for rec in ALLOWED_RECORDS:
            offs = base_ed['fence']['offsets'][rec]
            flat_reads[rec] = {
                'paddingInnerFence': read_flat_float_at(tweakdb_path, offs['paddingInnerFence']['valueAt']),
                'paddingOuterFence': read_flat_float_at(tweakdb_path, offs['paddingOuterFence']['valueAt']),
            }

    stop_triggers = []
    if not boundary['approval']['approved']:
        stop_triggers.append('boundary-not-approved')
    if not exe_matches:
        stop_triggers.append('stop-condition-1: exeSha256 mismatch')
    if unrecorded:
        stop_triggers.append(f'stop-condition-2: unrecorded plugins: {unrecorded}')

    return {
        'schema': 'edgedb.p8-preflight.1',
        'phase': 'P8',
        'package': 'P8.3',
        'experimentId': boundary['experimentId'],
        'boundaryApproved': bool(boundary['approval']['approved']),
        'exePath': str(exe_path),
        'exeSha256Expected': pins['exeSha256'],
        'exeSha256Observed': exe_sha,
        'exeMatchesPin': exe_matches,
        'unrecordedPlugins': unrecorded,
        'tweakdbBasePath': str(tweakdb_path),
        'tweakdbBasePresent': tweakdb_path.exists(),
        'flatReads': flat_reads,
        'stopTriggers': stop_triggers,
        'liveRunPerformed': False,
        'runtimeClaimsMade': False,
        'preflightPassed': len(stop_triggers) == 0,
    }


def main():
    ap = argparse.ArgumentParser(description='P8.3 read-only pre-flight verifier.')
    ap.add_argument('--check', action='store_true', help='Recompute and compare to planning/p8-preflight.json.')
    args = ap.parse_args()
    report = run_preflight()
    raw = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    if args.check:
        if not OUT.exists() or OUT.read_bytes() != raw:
            raise SystemExit(f'{OUT} is missing or out of date')
    else:
        OUT.write_bytes(raw)
    print(json.dumps({
        'ok': report['preflightPassed'],
        'exeMatchesPin': report['exeMatchesPin'],
        'unrecordedPlugins': len(report['unrecordedPlugins']),
        'tweakdbRecordsRead': len(report['flatReads']),
        'stopTriggers': report['stopTriggers'],
    }))
    if not report['preflightPassed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
