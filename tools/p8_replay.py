"""Build the bounded P5/P8 static prediction pack and run offline synthetic replay checks.

Strictly offline: never launches the game, touches saves, or authorizes live observation.
Run from EDGEdb:
    python.exe -B tools/p8_replay.py --public --check
    python.exe -B tools/p8_replay.py [--check]
"""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.observations import (
    PREDICTION_SCHEMA,
    SCHEMA,
    SnapshotMismatchError,
    evaluate_predictions,
)
from edgedb.trace_page import render_trace_page
from edgedb.storage import HOME, current

PLAN = ROOT / 'planning'
PRED_OUT = PLAN / 'p8-predictions.json'
REPORT_OUT = PLAN / 'p8-synthetic-replay.json'
TOUT = ROOT / 'artifacts/Observations.html'
CAT = 'stock251'
PUBLIC_PREDICTIONS = ROOT / 'tests' / 'fixtures' / 'p8' / 'p8-predictions.json'
SYNTHETIC_SHA256 = '88450b64f20272ab7cc264b94e63732ca534263e28913006114bcabdf841fe49'
SCOPE = ('P8.1 offline observation specification & synthetic replay only. No live game run, debugger, deployment, or save '
         'access is authorized. Every prediction pins real stock 2.51 IDs, snapshot and generation digests.')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def read(name):
    return json.loads((PLAN / (name + '.json')).read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def build_predictions():
    meta = json.loads((HOME / 'structures/current.json').read_bytes())
    snapshot = meta['catalogs'][CAT]['snapshot']
    generation = meta['generation']
    need(current(HOME, CAT).stem == CAT + '-' + snapshot, 'Catalog pointer changed')

    fresh = read('fresh-install')
    anims = read('trace-anims-selection')
    ink = read('trace-inkatlas')
    need(fresh['catalog'] == anims['catalog'] == ink['catalog'] == CAT, 'Wrong catalog')
    need(fresh['snapshot'] == anims['snapshot'] == ink['snapshot'] == snapshot, 'Snapshot mismatch')

    build = fresh.get('build') or '2.51 · 3.0.5832351'
    sources = {name: {'file': name + '.json', 'sha256': digest(PLAN / (name + '.json'))}
               for name in ('fresh-install', 'trace-inkatlas', 'trace-anims-selection', 're-record-lookup')}

    # 1. SquadFenceBase
    preds = [{
        'id': 'p8-tdb-squad-fence-base',
        'group': 'tweakdb',
        'target': 'RTDB.SquadFenceBase',
        'kind': 'tweakdb-lookup',
        'expectedOutcome': 'direct-flat-returns-zero-getter-null',
        'question': 'Do the 12 uses of RTDB.SquadFenceBase read inner/outer padding 0.0 via direct flat access while typed record getter returns absent?',
        'sourceEvidence': ['docs/RE_RECORD_LOOKUP.md', 'docs/TRACE_RECORDS.md'],
        'controlType': 'high-impact-hypothesis',
    }]

    # 2. Representative missing .inkatlas widget library
    ink_k = sorted(ink['byID'])[0]
    ink_row = ink['byID'][ink_k]
    preds.append({
        'id': 'p8-ui-inkatlas-sample',
        'group': 'ui-widget',
        'target': ink_k,
        'kind': 'widget-texture-atlas',
        'expectedOutcome': 'missing-atlas-empty-texture-or-skip',
        'question': f"When the library item requesting {ink_row.get('path') or ink_k} loads, does the missing textureAtlas render blank or log a failed load?",
        'sourceEvidence': ['docs/TRACE_INKATLAS.md', 'planning/trace-inkatlas.json'],
        'controlType': 'high-impact-hypothesis',
    })

    # 3. Cross-actor lip-sync miss (q305_02b_nix.scene / depot:10019914969587089628)
    nix_key = 'depot:10019914969587089628'
    need(nix_key in anims['byID'], 'Expected q305_02b_nix.scene key in trace-anims-selection')
    preds.append({
        'id': 'p8-anim-cross-actor-nix',
        'group': 'animation-lipsync',
        'target': nix_key,
        'kind': 'cross-actor-fallback',
        'expectedOutcome': 'player-misses-map-selects-local-index-0',
        'question': 'In q305_02b_nix.scene, does player actor 2 miss the English lipmap and fall back to local index 0 (absent Nix key)?',
        'sourceEvidence': ['docs/CLASSIFY_ANIMS.md', 'docs/RE_LIPMAP.md', 'planning/trace-anims-selection.json'],
        'controlType': 'high-impact-hypothesis',
    })

    # 4. All 12 pilot blockers (P5 bounded slice)
    for row in fresh['vendor']:
        k = row['key']
        path = row['path']
        low = path.lower()
        if low.endswith('.csv'):
            exp = 'empty-csv-loop-continues'
            ev = ['docs/RE_COVER.md', 'docs/RE_REDIRECTS.md']
        elif low.endswith('.anims'):
            exp = 'unavailable-key-skipped-before-priority'
            ev = ['docs/RE_FACIAL.md', 'docs/RE_REDIRECTS.md']
        else:
            exp = 'empty-handle-path-on-missing-effect'
            ev = ['docs/RE_DODGES.md', 'docs/RE_REDIRECTS.md']
        preds.append({
            'id': f"p5-pilot-{k.split(':', 1)[1]}",
            'group': 'pilot-blocker',
            'target': k,
            'kind': 'native-missing-branch',
            'expectedOutcome': exp,
            'question': f"Does stock 2.51 execute the predicted static branch ({exp}) for pilot blocker {path}?",
            'sourceEvidence': ev,
            'controlType': 'pilot-blocker',
        })

    return {
        'schema': PREDICTION_SCHEMA,
        'catalog': CAT,
        'build': build,
        'snapshot': snapshot,
        'generation': generation,
        'scope': SCOPE,
        'authorization': 'offline-only-no-live-run',
        'sources': sources,
        'counts': {
            'total': len(preds),
            'pilotBlockers': sum(1 for p in preds if p['group'] == 'pilot-blocker'),
            'highImpactHypotheses': sum(1 for p in preds if p['group'] != 'pilot-blocker'),
        },
        'predictions': preds,
    }


def run_synthetic_replay(predictions):
    """Run a synthetic observation log exercising observed, contradicted, dropped, unobserved, unmapped."""
    preds = predictions['predictions']
    events = [
        {'seq': 1, 'timestampMs': 100, 'predictionId': preds[0]['id'], 'outcome': preds[0]['expectedOutcome']},
        {'seq': 2, 'timestampMs': 200, 'predictionId': preds[1]['id'], 'outcome': 'unexpected-fallback-atlas-used'},
        {'seq': 3, 'timestampMs': 300, 'predictionId': 'unknown-synthetic-event', 'outcome': 'observed-unmapped'},
    ]
    gaps = [
        {'reason': 'synthetic-ring-buffer-overflow', 'droppedCount': 4, 'affectedPredictions': [preds[2]['id']]},
    ]
    log = {
        'schema': SCHEMA,
        'sessionId': 'synthetic-p8-smoke-01',
        'synthetic': True,
        'catalog': predictions['catalog'],
        'build': predictions['build'],
        'snapshot': predictions['snapshot'],
        'generation': predictions['generation'],
        'scenario': 'offline-schema-verification',
        'events': events,
        'gaps': gaps,
    }
    report = evaluate_predictions(predictions, log)

    # Also verify mismatch rejection
    bad = dict(log, snapshot='0' * len(log['snapshot']))
    rejected = False
    try:
        evaluate_predictions(predictions, bad)
    except SnapshotMismatchError:
        rejected = True
    need(rejected, 'Snapshot mismatch was not rejected!')
    report['mismatchRejectionVerified'] = rejected
    return report


def render(predictions, report):
    c = report['counts']
    rows = [
        {
            'key': r['id'],
            'cls': r['status'],
            'group': r['group'],
            'target': r['target'],
            'expected': r['predictedOutcome'],
            'detail': r['detail'],
            'sources': ', '.join(r['sourceEvidence']),
        }
        for r in report['results']
    ]
    return render_trace_page(
        title='EDGEdb · P5/P8 Observation Schema & Synthetic Replay',
        kicker='P8.1 Offline Specification · No Live Run Authorized',
        heading='Bounded P5/P8 predictions and synthetic replay report',
        summary='Validates the versioned edgedb.observation.1 schema against real stock 2.51 prediction specs using a synthetic log. Verifies observed, contradicted, dropped, unobserved, unmapped, and snapshot-mismatch rejection.',
        cards=[
            ('Predictions', str(predictions['counts']['total'])),
            ('Observed (synth)', str(c['observed'])),
            ('Contradicted (synth)', str(c['contradicted'])),
            ('Dropped (synth)', str(c['dropped'])),
            ('Unobserved (synth)', str(c['unobserved'])),
            ('Mismatch rejected', 'yes' if report['mismatchRejectionVerified'] else 'no'),
        ],
        scope=predictions['scope'],
        rows=rows,
        columns=[('key', 'Prediction ID'), ('cls', 'Synthetic status'), ('group', 'Group'),
                 ('target', 'Target'), ('expected', 'Predicted outcome'), ('detail', 'Detail'), ('sources', 'Evidence')],
        filter_key='cls',
        filter_label='Status',
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--public', action='store_true', help='Replay the bundled historical predictions without private sources.')
    args = ap.parse_args()
    if not args.public and not (HOME / 'structures/current.json').is_file():
        ap.error('Missing private catalog. Use --public --check for the bundled synthetic replay.')
    preds = json.loads(PUBLIC_PREDICTIONS.read_bytes()) if args.public else build_predictions()
    report = run_synthetic_replay(preds)
    r_bytes = (json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    if args.public:
        if sha256(r_bytes).hexdigest() != SYNTHETIC_SHA256:
            raise SystemExit('Bundled synthetic replay differs from its historical result')
        if args.check:
            print(json.dumps({'ok': True, 'synthetic': True, 'counts': report['counts'],
                              'mismatchRejectionVerified': report['mismatchRejectionVerified']}))
        else:
            sys.stdout.buffer.write(r_bytes)
        return
    p_bytes = (json.dumps(preds, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    h_bytes = render(preds, report).encode('utf-8')
    if args.check:
        need(PRED_OUT.exists() and PRED_OUT.read_bytes() == p_bytes, 'p8-predictions.json is out of date')
        need(REPORT_OUT.exists() and REPORT_OUT.read_bytes() == r_bytes, 'p8-synthetic-replay.json is out of date')
        need(TOUT.exists() and TOUT.read_bytes() == h_bytes, 'artifacts/Observations.html is out of date')
        print(json.dumps({'ok': True, 'counts': report['counts'], 'mismatchRejectionVerified': report['mismatchRejectionVerified']}))
        return
    PRED_OUT.write_bytes(p_bytes)
    REPORT_OUT.write_bytes(r_bytes)
    TOUT.parent.mkdir(parents=True, exist_ok=True)
    TOUT.write_bytes(h_bytes)
    print(json.dumps({'wrote': [str(PRED_OUT), str(REPORT_OUT), str(TOUT)], 'counts': report['counts'], 'mismatchRejectionVerified': report['mismatchRejectionVerified']}))


if __name__ == '__main__':
    main()
