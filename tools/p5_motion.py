"""Generate the Phase 5 scoped offline snapshot and P5.1 motion/event index.

Writes planning/p5-kickoff.json, planning/p5-motion-index.json and artifacts/P5Motion.html.
When the local animation-semantics detail is absent, --check validates the tracked index.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p5_motion import (  # noqa: E402
    EXPECTED_COVER_COUNT,
    EXPECTED_FACIAL_COUNT,
    EXPECTED_KERENZIKOV_COUNT,
    EXPECTED_VENDOR_COUNT,
    build_exit_readiness,
    compact_motion_pair,
    index_timing_evidence,
    summarize_motion_index,
    summarize_vendor_target,
)
from edgedb.storage import HOME  # noqa: E402
from edgedb.trace_page import render_trace_page  # noqa: E402
from tools.re_record_lookup import EXE_SHA, need  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p5-kickoff.json'
INDEX_OUT = PLAN / 'p5-motion-index.json'
DETAIL = ROOT / 'artifacts' / 'animation-semantics.json'
PAGE = ROOT / 'artifacts' / 'P5Motion.html'
CAT = 'stock251'
SOURCES = ('fresh-install', 'classify-anims', 'trace-anims-selection', 'lipsync-twins', 'animation-semantics')
GRAPH_OWNERSHIP_CLOSED_ITEM = {
    'id': 'P5.1-graph-ownership',
    'phase': 'P5',
    'scope': 'P5.1',
    'status': 'closed',
    'state': 'mis-scoped',
    'title': 'animAnimGraph per-pair node ownership decode (closed as mis-scoped)',
    'summary': (
        'Closed as mis-scoped. animAnimGraph is a pose graph with no animset-typed property or property path: '
        'its reference properties are rootNode, variables, animFeatures, additionalAnimDatabases and nodesToInit; '
        'the additionalAnimDatabases -> animGenericAnimDatabase -> rows -> animationData path ends without an '
        'animset reference. None of the 21 animAnimSet-typed properties across 20 classes belongs to animAnimGraph. '
        'Decoding all 533 graphs would yield zero animset ownership; the 483 zero-import copies are expected.'
    ),
    'runtimeClaimsMade': False,
}
P5_1_CLOSED_ITEMS = [
    {
        'id': 'P5.1-animset-population-coverage',
        'phase': 'P5',
        'scope': 'P5.1',
        'status': 'closed',
        'state': 'population-census',
        'title': 'P5.1 animset population coverage (closed: full 3,509-set decoded census)',
        'summary': (
            'Closed with the full decoded census (planning/p51-animset-census.json, docs/P51_ANIMSET_CENSUS.md, '
            'planning/p51-closure.json, docs/P51_CLOSURE.md): all 3,509 existing scene-referenced animsets are decoded, '
            'covering 35,605 animation entries (35,604 distinct set/name pairs) and 86,659 linked event records, with '
            '43,801 scene import edge rows (43,793 from named scenes and 8 from unnamed scene copies). The original '
            '30-set/622-pair smart-object index remains the smart-object sample; no animgraph decode is required.'
        ),
        'runtimeClaimsMade': False,
    },
    {
        'id': 'P5.1-scene-anims-absent-in-stock',
        'phase': 'P5',
        'scope': 'P5.1',
        'status': 'closed',
        'state': 'absent-characterized',
        'title': 'Scene-referenced .anims targets absent in stock (closed: 17,320 characterized across all scene copies)',
        'summary': (
            'Closed with the absent-population characterization (planning/p51-closure.json, docs/P51_CLOSURE.md): all '
            '17,320 scene-referenced .anims keys without a stock provider (17,315 named-scene + 5 unnamed-scene-only) are '
            'joined to the classification layer (priority 9,819, explained 4,141, mixed 3,360, all kind anims; 4,601 '
            'keys with a confirmed covered localized twin) and to their referencing scenes. No provider was created and '
            'no review state was forced; these keys are absent negative evidence, not unjoined existing sets.'
        ),
        'runtimeClaimsMade': False,
    },
]


def digest(path):
    with path.open('rb') as f:
        h = sha256()
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
        return h.hexdigest()


def load(name):
    return json.loads((PLAN / (name + '.json')).read_bytes())


def validate_index(index, meta, snapshot, summary_doc):
    """Validate a stored P5.1 index against pinned metadata and its own rows."""
    need(index.get('schema') == 'edgedb.p5-motion-index.1', 'Unexpected P5.1 index schema')
    need(index.get('catalog') == CAT, 'Wrong catalog in p5-motion-index')
    need(index.get('snapshot') == snapshot, 'Snapshot mismatch in p5-motion-index')
    need(index.get('generation') == meta['generation'], 'Generation mismatch in p5-motion-index')
    need((index.get('source') or {}).get('sha256') == summary_doc.get('detailsSha256'),
         'Stored index source digest differs from planning/animation-semantics.json')
    rows = index.get('pairs')
    need(isinstance(rows, list) and len(rows) == 622, 'Expected 622 stored P5.1 pairs')
    counts = summarize_motion_index(rows)
    need(counts == index.get('counts'), 'Stored P5.1 index counts do not match its rows')
    timing = index_timing_evidence(rows)
    need(timing['eventRecords'] == 3952 and timing['frameRateDecoded'] is False,
         'Stored P5.1 index timing evidence mismatch')
    ownership = (index.get('fieldCoverage') or {}).get('graphOwnership')
    need(isinstance(ownership, dict) and ownership.get('status') == 'not-applicable'
         and ownership.get('state') == 'mis-scoped'
         and ownership.get('closedItem') == 'P5.1-graph-ownership',
         'Stored P5.1 index must record graph ownership as closed/mis-scoped')
    open_ids = [item.get('id') for item in index.get('openItems') or [] if isinstance(item, dict)]
    need(open_ids == [],
         'Stored P5.1 index must record no open items after the P5.1 closure')
    closed_ids = [item.get('id') for item in index.get('closedItems') or [] if isinstance(item, dict)]
    for required in ('P5.1-graph-ownership', 'P5.1-animset-population-coverage', 'P5.1-scene-anims-absent-in-stock'):
        need(required in closed_ids,
             'Stored P5.1 index closedItems must include ' + required)
    return counts


def build_index(meta, snapshot, summary_doc, build):
    need(DETAIL.is_file(), 'Missing local detail ' + str(DETAIL))
    detail_digest = digest(DETAIL)
    need(summary_doc.get('detailsSha256') == detail_digest, 'Detail digest mismatch with planning/animation-semantics.json')
    detail = json.loads(DETAIL.read_bytes())
    need(detail.get('generation') == meta['generation'], 'Generation mismatch in animation-semantics detail')
    cat_detail = (detail.get('catalogs') or {}).get(CAT) or {}
    need(cat_detail.get('snapshot') == snapshot, 'Snapshot mismatch in animation-semantics detail')
    raw_rows = cat_detail.get('rows')
    need(isinstance(raw_rows, list) and len(raw_rows) == 622, 'Expected 622 smart-object animation pairs')
    pairs = [compact_motion_pair(row) for row in raw_rows]
    pairs.sort(key=lambda row: (int(row.get('pair') if row.get('pair') is not None else -1), row.get('set') or '', row.get('animation') or ''))
    counts = summarize_motion_index(pairs)
    timing = index_timing_evidence(pairs)
    need(counts['pairs'] == 622, 'P5.1 index pair count mismatch')
    need(counts['pairsWithEvents'] == 581, 'P5.1 index event-pair count mismatch')
    need(counts['eventRecords'] == 3952, 'P5.1 index event record count mismatch')
    need(timing['frameRateDecoded'] is False and timing['explicitTagFields'] == [] and timing['syncSlotFields'] == [],
         'P5.1 index field scope changed')
    index = {
        'schema': 'edgedb.p5-motion-index.1',
        'phase': 'P5',
        'package': 'P5.1',
        'status': 'offline-index',
        'catalog': CAT,
        'snapshot': snapshot,
        'generation': meta['generation'],
        'build': build,
        'exeSha256': EXE_SHA,
        'source': {
            'file': 'artifacts/animation-semantics.json',
            'sha256': detail_digest,
            'summaryFile': 'planning/animation-semantics.json',
            'note': 'Private local study detail verified against detailsSha256 and snapshot. The tracked index is planning/p5-motion-index.json; --check can validate it without the private detail.',
        },
        'scope': 'All 622 decoded smart-object animation pairs in stock 2.51 across 30 animsets, including 3,952 linked animation event records. This is a smart-object sample, not a census of the 3,509 existing scene-referenced animsets, and not an index of the 17,520 missing .anims files, which have no local provider.',
        'units': {
            'timelineDuration': 'raw source value from the anim set entry duration field (seconds as serialized)',
            'eventStartFrame': 'raw source startFrame value (frames as serialized; frame rate is not serialized)',
            'eventDurationFrames': 'raw source durationInFrames value (frames as serialized; frame rate is not serialized)',
            'transforms': 'raw source 8-number arrays retained without reinterpretation',
            'frameRate': None,
        },
        'fieldCoverage': {
            'rigOwnership': 'rigs paths and sourceEntries[].rig IDs',
            'exactClipIdentity': 'pair, animation, set, setName, sourceEntries chunk/offset, motionDigests and payloadDigests',
            'clipCountsAndTypes': 'matchingClips, clipCounts, clipTypes, motionVariants, payloadVariants',
            'eventTracks': 'timeline.events with type, name, startFrame, durationFrames, chunk and offset',
            'timestamps': 'event startFrame and durationFrames raw frame values plus raw timeline duration; wall-clock timestamps and frame rate are absent',
            'tags': 'absent: decoded smart-object records have no explicit tag array; event names and clipTypes stay typed separately',
            'syncSlots': 'absent: not decoded in these smart-object animation records',
            'payloads': 'typed event records with name, type, chunk and offset; raw payload bytes are not decoded',
            'graphOwnership': {
                'status': 'not-applicable',
                'phase': 'P5',
                'scope': 'P5.1',
                'state': 'mis-scoped',
                'closedItem': 'P5.1-graph-ownership',
                'summary': 'Closed as mis-scoped: animAnimGraph is a pose graph with no animset-typed property or property path. P5.1 keeps overrideVariables and wrapper evidence only.',
            },
        },
        'openItems': [],
        'closedItems': [dict(GRAPH_OWNERSHIP_CLOSED_ITEM)] + [dict(item) for item in P5_1_CLOSED_ITEMS],
        'timingEvidence': timing,
        'counts': counts,
        'pairs': pairs,
        'limits': [
            'Offline static index only. No live game launch, debugger or save access.',
            'A stored event record does not prove delivery, playback or runtime selection.',
            'The 17,520 missing .anims files have no provider and remain an exposure summary.',
            'Frame rate, explicit clip tags, sync slots and raw event payload bytes are not decoded.',
            'P5.1-graph-ownership is closed as mis-scoped: animAnimGraph has no animset-typed property or property path and cannot own animsets. P5.1-animset-population-coverage is closed by the full decoded census of all 3,509 existing scene-referenced sets (35,605 entries, 35,604 pairs, 86,659 events) in planning/p51-animset-census.json and docs/P51_ANIMSET_CENSUS.md. P5.1-scene-anims-absent-in-stock is closed with the 17,320-key absent-population characterization across all scene copies (17,315 named + 5 unnamed-only) in docs/P51_CLOSURE.md.',
        ],
    }
    return index


def build_doc(meta, snapshot, docs, index):
    fi = docs['fresh-install']
    ca = docs['classify-anims']
    tas = docs['trace-anims-selection']
    lt = docs['lipsync-twins']
    need(index.get('build') == fi['build'], 'Build mismatch in p5-motion-index')
    timing = index_timing_evidence(index['pairs'])

    vendor_rows = [summarize_vendor_target(x) for x in fi['vendor']]
    vendor_rows.sort(key=lambda r: (r['category'], r['key']))
    cat_counts = Counter(r['category'] for r in vendor_rows)
    need(len(vendor_rows) == EXPECTED_VENDOR_COUNT, 'Expected 12 P5.5 vendor targets')
    need(cat_counts['facial-anim'] == EXPECTED_FACIAL_COUNT, 'Expected 2 facial anim targets')
    need(cat_counts['kerenzikov-effect'] == EXPECTED_KERENZIKOV_COUNT, 'Expected 9 Kerenzikov effect targets')
    need(cat_counts['cover-action-csv'] == EXPECTED_COVER_COUNT, 'Expected 1 cover-action CSV target')

    motion_counts = dict(tas['counts'])
    ca_counts = dict(ca['counts'])
    lt_totals = dict(lt.get('totals') or {})

    cross_actor_samples = []
    for k, row in sorted(tas['byID'].items()):
        if row.get('tier') == 'cross-actor-direct':
            cross_actor_samples.append({
                'key': k,
                'path': row.get('path'),
                'tier': row['tier'],
                'hasEvents': bool(row.get('hasEvents')),
                'collisionCount': int(row.get('collisionCount', 0)),
                'versionEvidence': row.get('versionEvidence'),
            })
            if len(cross_actor_samples) >= 15:
                break

    readiness = build_exit_readiness(vendor_rows, motion_counts)
    idx_counts = index['counts']
    doc = {
        'schema': 'edgedb.p5-kickoff.3',
        'phase': 'P5',
        'milestone': 'P5.1-motion-index+P5.5-vendor-controls',
        'status': 'scoped-offline',
        'catalog': CAT,
        'snapshot': snapshot,
        'generation': meta['generation'],
        'build': fi['build'],
        'exeSha256': EXE_SHA,
        'sources': {
            name: {'file': name + '.json', 'sha256': digest(PLAN / (name + '.json'))}
            for name in SOURCES
        },
        'clipIndexSource': index['source'],
        'p5_1_motionExposure': {
            'totalMissingAnims': motion_counts['total'],
            'openAnims': motion_counts['open'],
            'coveredControlAnims': motion_counts['coveredControl'],
            'sceneIds': ca_counts.get('sceneIds', 0),
            'actorRows': ca_counts.get('actorRows', 0),
            'nonSceneIds': ca_counts.get('otherIds', 0),
            'componentIds': ca_counts.get('componentIds', 0),
            'componentFields': ca_counts.get('componentFields', 0),
            'variableIds': ca_counts.get('variableIds', 0),
            'workspotIds': ca_counts.get('workspotIds', 0),
            'openWithEvents': motion_counts['openTotalWithEvents'],
            'openWithoutEvents': motion_counts['openTotalWithoutEvents'],
            'crossActorCollisions': motion_counts['crossActorCollisions'],
            'crossActorDirect': motion_counts['crossActorDirect'],
            'openTiers': motion_counts['openTiers'],
            'lipsyncTwinTotals': lt_totals,
            'clipIndex': {
                'file': 'p5-motion-index.json',
                'pairs': idx_counts['pairs'],
                'pairsWithEvents': idx_counts['pairsWithEvents'],
                'eventRecords': idx_counts['eventRecords'],
                'eventsWithStartFrame': idx_counts['eventsWithStartFrame'],
                'eventsWithDurationFrames': idx_counts['eventsWithDurationFrames'],
                'eventTypes': idx_counts['eventTypes'],
                'pairsWithWorkspots': idx_counts['pairsWithWorkspots'],
                'pairsWithVaryingPriority': idx_counts['pairsWithVaryingPriority'],
                'timelinesWithDuration': timing['timelinesWithDuration'],
                'frameRateValues': timing['frameRateValues'],
                'explicitTagFields': timing['explicitTagFields'],
                'syncSlotFields': timing['syncSlotFields'],
                'rawPayloadFields': timing['rawPayloadFields'],
                'typedPayloadFields': timing['typedPayloadFields'],
                'missingAnimsNote': 'The 17,520 absent .anims files have no local provider and remain an exposure summary; they cannot be indexed as clips.',
            },
        },
        'p5_5_vendorControls': {
            'counts': dict(sorted(cat_counts.items())),
            'totalCompiledFields': sum(r['compiledFields'] for r in vendor_rows),
            'totalIndexedFields': sum(r['indexedFields'] for r in vendor_rows),
            'totalWorldFields': sum(r['worldFields'] for r in vendor_rows),
            'targets': vendor_rows,
        },
        'crossActorDirectSamples': cross_actor_samples,
        'readiness': readiness,
        'limits': [
            'Offline static analysis only (stock PC 2.51). No live game launch, debugger, or save access.',
            'Clip labels alone do not establish effect requests; runtime selection rules remain unobserved.',
            'The cover-action record database path and the missing cover_action.csv are tracked separately.',
            'P5.1 indexes all 622 decoded smart-object animation pairs and 3,952 linked event records, and the full decoded census (planning/p51-animset-census.json) covers all 3,509 existing scene-referenced sets: 35,605 animation entries, 35,604 distinct pairs and 86,659 events. The 17,520 missing .anims keys (17,320 scene-referenced across all scene copies: 17,315 named-scene + 5 unnamed-only) have no local provider and remain an exposure summary/absent evidence. Frame rate, explicit clip tags, sync slots and raw event payload bytes are not decoded.',
            'Runtime wrapper activation, weighted choice probabilities and effect playback remain unobserved.',
        ],
    }
    return doc


def build():
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snapshot = meta['catalogs'][CAT]['snapshot']
    docs = {name: load(name) for name in SOURCES}
    for name in ('fresh-install', 'classify-anims', 'trace-anims-selection', 'lipsync-twins'):
        need(docs[name]['catalog'] == CAT, 'Wrong catalog in ' + name)
        need(docs[name]['snapshot'] == snapshot, 'Snapshot mismatch in ' + name)
    sem_summary = docs['animation-semantics']
    sem_cat = (sem_summary.get('catalogs') or {}).get(CAT) or {}
    need(sem_cat.get('snapshot') == snapshot, 'Snapshot mismatch in animation-semantics')
    need(sem_summary.get('generation') == meta['generation'], 'Generation mismatch in animation-semantics')

    if DETAIL.is_file():
        index = build_index(meta, snapshot, sem_summary, docs['fresh-install']['build'])
    else:
        need(INDEX_OUT.is_file(), 'Missing P5.1 index; provide artifacts/animation-semantics.json or the tracked planning/p5-motion-index.json')
        index = json.loads(INDEX_OUT.read_bytes())
        validate_index(index, meta, snapshot, sem_summary)
    doc = build_doc(meta, snapshot, docs, index)
    return doc, index


def render_html(doc, index):
    m = doc['p5_1_motionExposure']
    v = doc['p5_5_vendorControls']
    counts = index['counts']
    rows = []
    for r in index['pairs']:
        timeline = r['timeline']
        events = timeline['events']
        event_names = ', '.join(sorted({e['name'] for e in events if e.get('name')}))
        spots = r.get('workspots') or []
        priorities = ', '.join(str(s['priority']) for s in spots if s.get('priority') is not None)
        rows.append({
            'key': f"pair:{r['pair']:03d}" if isinstance(r.get('pair'), int) else f"pair:{r.get('pair')}",
            'category': 'p5.1-motion-pair',
            'study': 'animation-semantics',
            'path': r['setName'] or r['set'] or '—',
            'fields': f"{len(events)} events · {r['matchingClips']} clips · dur {timeline['duration']} · ws {len(spots)}",
            'title': r['animation'] or '—',
            'summary': (
                f"set {r['set']}; rigs {', '.join(r.get('rigs') or []) or '—'}; "
                f"vars {r.get('overrideVariables') or '[]'}; alternatives {r.get('alternatives') or '[]'}; "
                f"events {event_names or 'none'}; workspot priorities {priorities or 'none'}"
            ),
        })
    for r in v['targets']:
        rows.append({
            'key': r['key'],
            'category': r['category'],
            'study': r['study'] or '—',
            'path': r['path'],
            'fields': f"{r['compiledFields']} / {r['indexedFields']} / {r['worldFields']}",
            'title': r['title'],
            'summary': r['summary'],
        })
    for s in doc['crossActorDirectSamples']:
        rows.append({
            'key': s['key'],
            'category': 'p5.1-cross-actor-sample',
            'study': 'trace-anims-selection',
            'path': s['path'] or '—',
            'fields': f"collisions: {s['collisionCount']}",
            'title': f"Event-linked cross-actor ({s['versionEvidence']})",
            'summary': 'Owning actor matches English map while another actor misses and lands on an absent key.',
        })
    cards = [
        ('P5.1 Indexed Pairs', f"{counts['pairs']:,}"),
        ('Event Records', f"{counts['eventRecords']:,}"),
        ('P5.1 Missing .anims', f"{m['totalMissingAnims']:,}"),
        ('P5.5 Vendor Targets', str(len(v['targets']))),
        ('Facial / Kerenzikov / Cover', f"{v['counts'].get('facial-anim', 0)} / {v['counts'].get('kerenzikov-effect', 0)} / {v['counts'].get('cover-action-csv', 0)}"),
        ('Cross-Actor Direct', f"{m['crossActorDirect']:,}"),
    ]
    return render_trace_page(
        title='Phase 5 · Motion and Event Index & Vendor Controls',
        kicker='EDGEdb · Phase 5 Scoped Offline · Stock PC 2.51',
        heading='P5.1 Motion and Event Index & P5.5 Vendor Control Verification',
        summary=(
            f"Offline P5.1 index of all {counts['pairs']} decoded smart-object animation pairs and "
            f"{counts['eventRecords']:,} linked event records, plus the 12 vendor/Kerenzikov/cover-action "
            "targets and the 17,520 missing .anims exposure summary. The absent .anims files have no provider and are not indexed as clips."
        ),
        cards=cards,
        scope=(
            'Offline only. Event startFrame and durationFrames are raw source frame counts; frame rate, explicit clip tags, '
            'sync slots and raw payload bytes are not decoded. Exact per-pair animAnimGraph node ownership is closed as mis-scoped: '
            'animAnimGraph has no animset-typed property or property path. Closed P5.1 items: P5.1-animset-population-coverage '
            '(full decoded census: 3,509 sets, 35,604 pairs, 86,659 events) and P5.1-scene-anims-absent-in-stock '
            '(17,320 keys absent in stock across all scene copies: 17,315 named-scene + 5 unnamed-only, characterized). Fields column for vendor rows shows compiled / indexed / world counts. '
            'Snapshot ' + doc['snapshot'][:12] + '…'
        ),
        rows=rows,
        columns=[
            ('key', 'Key'),
            ('category', 'Category'),
            ('study', 'Study'),
            ('path', 'Path'),
            ('fields', 'Fields / Info'),
            ('title', 'Finding'),
            ('summary', 'Details'),
        ],
        filter_key='category',
        filter_label='Category',
        links=[
            ('P5 analysis reader', 'P5Analysis.html'),
            ('Animation semantics reader', 'AnimationSemantics.html'),
            ('Phase 5 exit report', '../docs/P5_EXIT.md'),
        ],
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check', action='store_true')
    args = p.parse_args()
    doc, index = build()
    blob = (json.dumps(doc, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    index_blob = (json.dumps(index, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    html = render_html(doc, index).encode('utf-8')
    if args.check:
        need(OUT.is_file() and OUT.read_bytes() == blob, 'Rebuild ' + OUT.name)
        need(INDEX_OUT.is_file() and INDEX_OUT.read_bytes() == index_blob, 'Rebuild ' + INDEX_OUT.name)
        need(PAGE.is_file() and PAGE.read_bytes() == html, 'Rebuild ' + PAGE.name)
        print(json.dumps({'ok': True, 'readiness': doc['readiness'], 'indexPairs': index['counts']['pairs'], 'eventRecords': index['counts']['eventRecords'], 'detailPresent': DETAIL.is_file()}))
        return
    OUT.write_bytes(blob)
    INDEX_OUT.write_bytes(index_blob)
    PAGE.write_bytes(html)
    print(json.dumps({'wrote': [str(OUT), str(INDEX_OUT), str(PAGE)], 'readiness': doc['readiness'], 'indexPairs': index['counts']['pairs'], 'eventRecords': index['counts']['eventRecords'], 'detailPresent': DETAIL.is_file()}))


if __name__ == '__main__':
    main()
