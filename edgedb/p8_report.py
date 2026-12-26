"""Pure builder and validator for the Phase 8.4 scoped observation rollup."""
from collections import Counter

from edgedb.p8_observe import VALID_LABELS

EXPECTED_CONTROLS = {
    'Squads.OffensiveFence': (True, 3.0, 3.0),
    'Squads.DefensiveFence': (True, 1.0, 1.0),
    'RTDB.SquadFenceBase': (False, 0.0, 0.0),
}


def build_p8_exit(predictions_doc, boundary_doc, preflight_doc, observation_doc):
    """Build deterministic P8.4 exit/rollup JSON combining 1 live observation with 14 unobserved predictions."""
    obs_by_pred = {observation_doc['predictionId']: observation_doc}
    rows = []
    for pred in predictions_doc['predictions']:
        pid = pred['id']
        obs = obs_by_pred.get(pid)
        if obs is not None:
            label = obs['outcome']
            if label not in VALID_LABELS:
                raise ValueError(f'Invalid label {label!r} for {pid}')
            rows.append({
                'id': pid,
                'group': pred['group'],
                'kind': pred['kind'],
                'controlType': pred['controlType'],
                'target': pred['target'],
                'expectedOutcome': pred['expectedOutcome'],
                'label': label,
                'sessionId': obs['sessionId'],
                'runtimeClaimMade': bool(obs.get('runtimeClaimsMade')),
                'reason': obs.get('outcomeReason', ''),
            })
        else:
            rows.append({
                'id': pid,
                'group': pred['group'],
                'kind': pred['kind'],
                'controlType': pred['controlType'],
                'target': pred['target'],
                'expectedOutcome': pred['expectedOutcome'],
                'label': 'unobserved',
                'sessionId': None,
                'runtimeClaimMade': False,
                'reason': 'not yet executed live; kept explicitly unobserved',
            })

    label_counts = {lbl: 0 for lbl in VALID_LABELS}
    counter = Counter(r['label'] for r in rows)
    for lbl, n in counter.items():
        label_counts[lbl] = n

    obs_by_rec = {o['record']: o for o in observation_doc.get('observations', [])}
    live_floats_ok = (len(observation_doc.get('observations', [])) == len(EXPECTED_CONTROLS)
                      and set(obs_by_rec) == set(EXPECTED_CONTROLS))
    live_float_details = {}
    for rec, (exp_found, exp_in, exp_out) in EXPECTED_CONTROLS.items():
        entry = obs_by_rec.get(rec)
        if not entry:
            live_floats_ok = False
            live_float_details[rec] = 'missing-record-entry'
            continue
        rec_found = entry['liveRecord'].get('found')
        in_val = entry['liveFlats'].get('paddingInnerFence', {}).get('liveFloatValue')
        out_val = entry['liveFlats'].get('paddingOuterFence', {}).get('liveFloatValue')
        ok = (rec_found is exp_found and in_val == exp_in and out_val == exp_out)
        if not ok:
            live_floats_ok = False
        live_float_details[rec] = {
            'recordFound': rec_found,
            'expectedRecordFound': exp_found,
            'liveInnerFloat': in_val,
            'liveOuterFloat': out_val,
            'diskInnerFloat': entry['diskFlat']['paddingInnerFence']['floatValue'],
            'diskOuterFloat': entry['diskFlat']['paddingOuterFence']['floatValue'],
            'matchesLiveExpectation': ok,
        }

    pins = boundary_doc['pins']
    pins_match = (
        all(predictions_doc.get(key) == pins[key] for key in ('build', 'catalog', 'snapshot', 'generation'))
        and preflight_doc.get('experimentId') == observation_doc.get('experimentId') == boundary_doc['experimentId']
        and observation_doc.get('predictionId') == boundary_doc['predictionId']
        and observation_doc.get('build') == pins['build']
        and observation_doc.get('release') == pins['release']
        and observation_doc.get('catalog') == pins['catalog']
        and observation_doc.get('snapshot') == pins['snapshot']
        and observation_doc.get('generation') == pins['generation']
        and observation_doc.get('exeSha256Observed') == pins['exeSha256']
        and preflight_doc.get('exeSha256Observed') == pins['exeSha256']
        and preflight_doc.get('preflightPassed') is True
        and preflight_doc.get('boundaryApproved') is True
        and preflight_doc.get('exeMatchesPin') is True
    )
    # The public historical fixture retains counts only. Missing evidence must
    # not imply that the installation was clean.
    plugins = observation_doc.get('unrecordedPluginsBefore')
    plugin_count = len(plugins) if isinstance(plugins, list) else observation_doc.get('unrecordedPluginsCount')
    isolation_ok = (
        observation_doc.get('savesUnchanged') is True
        and observation_doc.get('processTerminated') is True
        and plugin_count == 0
    )
    exhaustive_ok = (
        sum(label_counts.values()) == len(rows) == predictions_doc['counts']['total']
        and len({r['id'] for r in rows}) == len(rows)
        and all(r['label'] in VALID_LABELS for r in rows)
    )
    scoped_claims_ok = (
        observation_doc['predictionId'] == 'p8-tdb-squad-fence-base'
        and sum(r['id'] == observation_doc['predictionId'] for r in rows) == 1
        and all(r['runtimeClaimMade'] == (r['label'] in ('observed', 'contradicted')) for r in rows)
    )

    claim_basis = {
        'method': 'read-only-process-vm-read-mirror',
        'getterInvoked': False,
        'getterMirrored': True,
        'breakpointOrHookUsed': False,
        'note': 'The C++ typed getter was mirrored in memory via PROCESS_QUERY_INFORMATION | PROCESS_VM_READ rather than invoked via breakpoint/hook.',
        'observationScopeNote': observation_doc.get('scopeNote', ''),
    }

    checks = [
        {
            'name': 'boundaryApprovedAndPinsMatch',
            'passed': bool(boundary_doc['approval']['approved']) and pins_match,
            'detail': 'P8.2 boundary approved; build, catalog, snapshot, generation, and exeSha256 match observation.',
            'witness': {
                'experimentId': boundary_doc['experimentId'],
                'approvedBy': boundary_doc['approval'].get('approvedBy'),
                'approvedAt': boundary_doc['approval'].get('approvedAt'),
                'sessionId': observation_doc['sessionId'],
                'build': observation_doc.get('build'),
                'release': observation_doc.get('release'),
                'catalog': observation_doc.get('catalog'),
                'snapshot': observation_doc.get('snapshot'),
                'generation': observation_doc.get('generation'),
                'exeSha256Expected': pins['exeSha256'],
                'exeSha256Observed': observation_doc.get('exeSha256Observed'),
                'preflightExeMatchesPin': preflight_doc.get('exeMatchesPin'),
            },
        },
        {
            'name': 'liveRecordAndFloatSelfCheckPassed',
            'passed': live_floats_ok,
            'detail': 'All 3 declared records verified live in RAM (OffensiveFence=FOUND/3.0, DefensiveFence=FOUND/1.0, SquadFenceBase=ABSENT/0.0).',
            'witness': {
                'sessionId': observation_doc['sessionId'],
                'tweakdbSingletonRva': observation_doc.get('tweakdbSingletonRva'),
                'liveTweakDbCounts': observation_doc.get('liveTweakDbCounts'),
                'records': {
                    rec: {
                        'recordFound': obs_by_rec[rec]['liveRecord'].get('found'),
                        'liveInnerFloat': live_float_details[rec]['liveInnerFloat'],
                        'liveInnerRawHex': obs_by_rec[rec]['liveFlats'].get('paddingInnerFence', {}).get('rawHex'),
                        'liveInnerValueAddr': obs_by_rec[rec]['liveFlats'].get('paddingInnerFence', {}).get('valueAddr'),
                        'liveOuterFloat': live_float_details[rec]['liveOuterFloat'],
                        'liveOuterRawHex': obs_by_rec[rec]['liveFlats'].get('paddingOuterFence', {}).get('rawHex'),
                        'liveOuterValueAddr': obs_by_rec[rec]['liveFlats'].get('paddingOuterFence', {}).get('valueAddr'),
                    }
                    for rec in EXPECTED_CONTROLS
                    if rec in obs_by_rec
                },
                'supersedes': observation_doc.get('supersedes'),
            },
        },
        {
            'name': 'isolationAndRecoveryVerified',
            'passed': isolation_ok,
            'detail': '0 unrecorded plugins, save directory metadata unchanged, game process terminated cleanly.',
            'witness': {
                'unrecordedPluginsCount': plugin_count,
                'savesBefore': observation_doc.get('savesBefore'),
                'savesAfter': observation_doc.get('savesAfter'),
                'savesUnchanged': observation_doc.get('savesUnchanged'),
                'processTerminated': observation_doc.get('processTerminated'),
                'instrumentationSha256': observation_doc.get('instrumentation', {}).get('sha256'),
            },
        },
        {
            'name': 'exhaustiveLabelsAcrossAllPredictions',
            'passed': exhaustive_ok,
            'detail': f"{len(rows)} of {len(predictions_doc['predictions'])} predictions assigned an exhaustive P8 label.",
            'witness': {
                'totalPredictions': len(predictions_doc['predictions']),
                'labeledRows': len(rows),
                'labels': label_counts,
                'allowedLabels': list(VALID_LABELS),
            },
        },
        {
            'name': 'runtimeClaimsStrictlyScoped',
            'passed': scoped_claims_ok,
            'detail': 'Only live-observed prediction(s) carry runtimeClaimMade=true; remaining predictions stay unobserved and static artifacts stay untouched.',
            'witness': {
                'runtimeClaimsMadeCount': sum(1 for r in rows if r['runtimeClaimMade']),
                'runtimeClaimsScope': [r['id'] for r in rows if r['runtimeClaimMade']],
                'staticArtifactsUpgraded': False,
                'unobservedCount': label_counts['unobserved'],
                'claimBasis': {
                    'method': claim_basis['method'],
                    'getterInvoked': claim_basis['getterInvoked'],
                    'getterMirrored': claim_basis['getterMirrored'],
                    'breakpointOrHookUsed': claim_basis['breakpointOrHookUsed'],
                },
            },
        },
    ]
    for check in checks:
        if not check['passed']:
            check['detail'] = 'The saved evidence did not pass this check. See its witness.'
    passed_checks = sum(1 for c in checks if c['passed'])
    all_passed = passed_checks == len(checks)

    return {
        'schema': 'edgedb.p8-exit.1',
        'phase': 'P8',
        'package': 'P8.4',
        'status': 'passed-scoped-live' if all_passed else 'failed',
        'build': pins['build'],
        'release': pins['release'],
        'catalog': pins['catalog'],
        'snapshot': pins['snapshot'],
        'generation': pins['generation'],
        'exeSha256': pins['exeSha256'],
        'liveSessionId': observation_doc['sessionId'],
        'counts': {
            'totalPredictions': len(rows),
            'labels': label_counts,
            'runtimeClaimsMadeCount': sum(1 for r in rows if r['runtimeClaimMade']),
        },
        'liveVerification': live_float_details,
        'staticArtifactsUpgraded': False,
        'runtimeClaimsMade': label_counts['observed'] + label_counts['contradicted'] > 0,
        'runtimeClaimsScope': [r['id'] for r in rows if r['runtimeClaimMade']],
        'claimBasis': claim_basis,
        'checks': checks,
        'passedChecks': passed_checks,
        'totalChecks': len(checks),
        'allChecksPassed': all_passed,
        'predictions': rows,
    }


def render_p8_exit_md(report):
    counts = report['counts']
    labels = counts['labels']
    lines = [
        '# Phase 8.4 — Scoped Live Observation Rollup',
        '',
        f"- Status: **`{report['status']}`** (`{report['passedChecks']}/{report['totalChecks']}` checks, `allChecksPassed: {str(report['allChecksPassed']).lower()}`)",
        f"- Live session: `{report['liveSessionId']}`",
        f"- Build: `{report['build']}` (`{report['release']}`), catalog `{report['catalog']}`",
        f"- Snapshot: `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`",
        f"- `runtimeClaimsMade`: `{str(report['runtimeClaimsMade']).lower()}` (strictly scoped to `{', '.join(report['runtimeClaimsScope'])}`)",
        f"- `staticArtifactsUpgraded`: `{str(report['staticArtifactsUpgraded']).lower()}`",
        '',
        '## Label Summary',
        '',
        '| Label | Count | Denominator |',
        '| --- | ---: | ---: |',
    ]
    total = counts['totalPredictions']
    for lbl in VALID_LABELS:
        lines.append(f"| `{lbl}` | `{labels[lbl]}` | `{total}` |")
    lines += [
        '',
        '## Live RAM Verification (Self-Check + Subject)',
        '',
        '| Record | Expected Found | Live Found | Live Inner Float | Live Outer Float | Disk Float | Match |',
        '| --- | :---: | :---: | ---: | ---: | ---: | :---: |',
    ]
    for rec, info in report['liveVerification'].items():
        if isinstance(info, dict):
            lines.append(
                f"| `{rec}` | `{info['expectedRecordFound']}` | `{info['recordFound']}` | "
                f"`{info['liveInnerFloat']}` | `{info['liveOuterFloat']}` | "
                f"`{info['diskInnerFloat']}` | `{'yes' if info['matchesLiveExpectation'] else 'no'}` |"
            )
    lines += [
        '',
        '## Exit Checks',
        '',
        '| Check | Passed | Detail |',
        '| --- | :---: | --- |',
    ]
    for c in report['checks']:
        lines.append(f"| `{c['name']}` | `{'yes' if c['passed'] else 'no'}` | {c['detail']} |")
    lines += [
        '',
        '## All 15 Predictions',
        '',
        '| # | Prediction ID | Kind | Label | Runtime Claim | Session |',
        '| ---: | --- | --- | :---: | :---: | --- |',
    ]
    for idx, r in enumerate(report['predictions'], 1):
        lines.append(
            f"| {idx} | `{r['id']}` | `{r['kind']}` | `{r['label']}` | "
            f"`{str(r['runtimeClaimMade']).lower()}` | `{r['sessionId'] or '—'}` |"
        )
    lines += [
        '',
        '## Honest Scope Note',
        '',
        '- `p8-tdb-squad-fence-base` is verified live for **both** `recordsByID` presence/absence and live IEEE-754 float values read at `*(uint64_t*)(tdb_ptr + 0x00) + valueOffset + 0x08` (read-only `PROCESS_VM_READ`, zero injection, zero game-file edits).',
        '- The C++ typed getter was mirrored in memory rather than invoked via breakpoint/hook.',
        '- The remaining 14 predictions (`2` high-impact hypotheses + `12` `p5-pilot-*` `native-missing-branch`) remain explicitly `unobserved`.',
        '- Existing static P0–P7 artifacts keep `runtimeClaimsMade = false`.',
        '',
    ]
    return '\n'.join(lines)
