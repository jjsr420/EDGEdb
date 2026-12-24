"""P8.1 offline observation schema and evaluator.

Strictly offline: validates and compares synthetic (or future separately authorized)
runtime observation logs against pinned static prediction specs. Rejects any
build/catalog/snapshot mismatch rather than silently joining across versions.
"""
from __future__ import annotations

SCHEMA = 'edgedb.observation.1'
PREDICTION_SCHEMA = 'edgedb.predictions.1'
OUTCOMES = ('observed', 'contradicted', 'unobserved', 'dropped', 'unmapped')


class SnapshotMismatchError(ValueError):
    """Raised when an observation log does not match the pinned prediction catalog/snapshot."""


def validate_observation(log: dict, expected: dict) -> list[str]:
    """Validate required fields and strict build/snapshot pinning. Returns error messages."""
    errors = []
    if log.get('schema') != SCHEMA:
        errors.append(f"Expected schema {SCHEMA!r}, got {log.get('schema')!r}")
    for field in ('sessionId', 'catalog', 'build', 'snapshot', 'generation', 'scenario', 'events'):
        if field not in log:
            errors.append(f"Missing required field: {field}")
    if not errors:
        for field in ('catalog', 'build', 'snapshot', 'generation'):
            if log[field] != expected[field]:
                raise SnapshotMismatchError(
                    f"Build/snapshot mismatch on {field}: log={log[field]!r} != expected={expected[field]!r}"
                )
        if not isinstance(log.get('events'), list):
            errors.append('events must be a list')
        if not isinstance(log.get('gaps', []), list):
            errors.append('gaps must be a list')
    return errors


def evaluate_predictions(predictions: dict, log: dict) -> dict:
    """Compare a validated observation log against a pinned prediction pack."""
    if predictions.get('schema') != PREDICTION_SCHEMA:
        raise ValueError(f"Expected prediction schema {PREDICTION_SCHEMA!r}")
    errors = validate_observation(log, predictions)
    if errors:
        raise ValueError('Invalid observation log: ' + '; '.join(errors))

    pred_by_id = {p['id']: p for p in predictions['predictions']}
    events_by_pred: dict[str, list[dict]] = {}
    unmapped = []
    dropped_total = 0

    for gap in log.get('gaps', []):
        dropped_total += int(gap.get('droppedCount', 0))

    for ev in log['events']:
        pid = ev.get('predictionId')
        if pid is None or pid not in pred_by_id:
            unmapped.append({
                'seq': ev.get('seq'),
                'timestampMs': ev.get('timestampMs'),
                'predictionId': pid,
                'observedOutcome': ev.get('outcome'),
                'status': 'unmapped',
            })
            continue
        events_by_pred.setdefault(pid, []).append(ev)

    results = []
    counts = {k: 0 for k in OUTCOMES}
    for p in predictions['predictions']:
        pid = p['id']
        matched = events_by_pred.get(pid, [])
        gap_hits = [g for g in log.get('gaps', []) if pid in (g.get('affectedPredictions') or [])]
        if gap_hits and not matched:
            status = 'dropped'
            detail = f"Collection gap dropped events affecting {pid}: {gap_hits[0].get('reason', 'unspecified')}"
        elif not matched:
            status = 'unobserved'
            detail = 'No event recorded in this session. Absence of observation never proves impossibility.'
        else:
            outcomes = {m.get('outcome') for m in matched}
            expected_outcome = p['expectedOutcome']
            if expected_outcome in outcomes and not (outcomes - {expected_outcome}):
                status = 'observed'
                detail = f"All {len(matched)} event(s) matched predicted outcome {expected_outcome!r}."
            elif any(o != expected_outcome for o in outcomes):
                status = 'contradicted'
                detail = f"Predicted {expected_outcome!r}, observed {sorted(str(o) for o in outcomes)}."
            else:
                status = 'unobserved'
                detail = 'Events recorded without a conclusive outcome.'
        counts[status] += 1
        results.append({
            'id': pid,
            'group': p['group'],
            'target': p['target'],
            'kind': p['kind'],
            'predictedOutcome': p['expectedOutcome'],
            'status': status,
            'eventCount': len(matched),
            'detail': detail,
            'sourceEvidence': p['sourceEvidence'],
        })
    counts['unmapped'] = len(unmapped)
    return {
        'schema': 'edgedb.observation-report.1',
        'sessionId': log['sessionId'],
        'synthetic': bool(log.get('synthetic', False)),
        'catalog': predictions['catalog'],
        'build': predictions['build'],
        'snapshot': predictions['snapshot'],
        'generation': predictions['generation'],
        'scenario': log['scenario'],
        'counts': counts,
        'droppedEventsInGaps': dropped_total,
        'unmappedEvents': unmapped,
        'results': results,
        'authorization': 'offline-synthetic-only' if log.get('synthetic') else 'requires-explicit-owner-authorization',
    }
