"""Pure helpers for the Phase 5 offline motion index (P5.1), exposure summary and control checks (P5.5)."""

VENDOR_COVER_KEY = 'depot:628304274119368619'
EXPECTED_VENDOR_COUNT = 12
EXPECTED_FACIAL_COUNT = 2
EXPECTED_KERENZIKOV_COUNT = 9
EXPECTED_COVER_COUNT = 1


def classify_vendor_target(entry):
    """Classify one of the 12 Phase 5.5 vendor control targets."""
    path = (entry.get('path') or '').lower()
    if entry.get('key') == VENDOR_COVER_KEY or path.endswith('cover_action.csv'):
        return 'cover-action-csv'
    if path.endswith('.anims'):
        return 'facial-anim'
    if 'kerenzikov' in path and path.endswith('.effect'):
        return 'kerenzikov-effect'
    return 'other-vendor'


def summarize_vendor_target(entry):
    """Extract a clean, self-contained P5.5 record for one vendor target."""
    analysis = entry.get('analysis') or {}
    category = classify_vendor_target(entry)
    return {
        'key': entry['key'],
        'path': entry['path'],
        'category': category,
        'study': analysis.get('study'),
        'title': analysis.get('title') or '',
        'summary': analysis.get('text') or '',
        'compiledFields': int(entry.get('compiledFields', 0)),
        'indexedFields': int(entry.get('indexedFields', 0)),
        'worldFields': int(entry.get('worldFields', 0)),
        'contentSwapRows': int(analysis.get('contentSwapRows', 0)),
        'hasEventLink': bool(analysis.get('event')),
        'hasPeerControl': bool(analysis.get('peer')),
        'coverRecordPathSeparate': category == 'cover-action-csv',
        'runtimeObserved': False,
    }


def compact_timeline(timeline):
    """Keep source event records and raw unit values without assuming a frame rate."""
    source = timeline or {}
    events = []
    for index, event in enumerate(source.get('events') or []):
        events.append({
            'index': index,
            'type': event.get('type'),
            'name': event.get('name'),
            'startFrame': event.get('frame'),
            'durationFrames': event.get('duration'),
            'chunk': event.get('chunk'),
            'offset': event.get('offset'),
        })
    return {
        'duration': source.get('duration'),
        'buffer': source.get('buffer'),
        'frameRate': None,
        'frameRateState': 'not-serialized-in-decoded-record',
        'events': events,
    }


def compact_motion_pair(row):
    """Build one searchable P5.1 index row from a decoded smart-object animation pair."""
    workspots = []
    for spot in row.get('workspots') or []:
        workspots.append({
            'key': spot.get('key'),
            'name': spot.get('name'),
            'path': spot.get('path'),
            'priority': spot.get('priority'),
            'variables': spot.get('variables') or [],
            'rig': spot.get('rig'),
            'target': spot.get('target'),
            'matches': spot.get('matches'),
            'overrideMatch': spot.get('overrideMatch'),
        })
    return {
        'pair': row.get('pair'),
        'animation': row.get('animation'),
        'set': row.get('set'),
        'setName': row.get('setName'),
        'rigs': row.get('rigs') or [],
        'sourceEntries': row.get('sourceEntries') or [],
        'matchingClips': row.get('matchingClips'),
        'clipCounts': row.get('counts') or {},
        'clipTypes': row.get('clipTypes') or {},
        'motionVariants': row.get('motionVariants'),
        'payloadVariants': row.get('payloadVariants'),
        'motionDigests': row.get('motionDigests') or [],
        'payloadDigests': row.get('payloadDigests') or [],
        'overrideVariables': row.get('overrideVariables') or [],
        'alternatives': row.get('alternatives') or [],
        'coexisting': row.get('coexisting') or [],
        'workspots': workspots,
        'smartObjectNodeTypes': row.get('nodeTypes') or {},
        'localRoles': row.get('localRoles') or {},
        'spatial': row.get('spatial') or {},
        'gatePosition': row.get('gatePosition'),
        'boneOffset': row.get('boneOffset'),
        'examplesInCityDatabase': row.get('examplesInCityDatabase') or [],
        'timeline': compact_timeline(row.get('timeline')),
    }


def summarize_motion_index(pairs):
    """Count the P5.1 pair index from its rows, including event tracks and workspot priorities."""
    event_types = {}
    event_names = {}
    pairs_with_events = 0
    event_records = 0
    events_with_start_frame = 0
    events_with_duration_frames = 0
    for row in pairs:
        events = (row.get('timeline') or {}).get('events') or []
        if events:
            pairs_with_events += 1
        event_records += len(events)
        for event in events:
            if event.get('startFrame') is not None:
                events_with_start_frame += 1
            if event.get('durationFrames') is not None:
                events_with_duration_frames += 1
        for event in events:
            etype = event.get('type') or 'unknown'
            ename = event.get('name') or 'unknown'
            event_types[etype] = event_types.get(etype, 0) + 1
            event_names[ename] = event_names.get(ename, 0) + 1
    workspot_rows = [row for row in pairs if row.get('workspots')]
    priorities = [
        spot.get('priority') for row in workspot_rows for spot in row.get('workspots') or []
        if spot.get('priority') is not None
    ]
    varying = 0
    variable_ranges = {}
    for row in pairs:
        values = sorted({
            spot.get('priority') for spot in row.get('workspots') or []
            if spot.get('priority') is not None
        })
        if len(values) > 1:
            varying += 1
        if values:
            key = '+'.join(
                '+'.join(group) if isinstance(group, (list, tuple)) else str(group)
                for group in (row.get('overrideVariables') or [])
            ) or '(none)'
            entry = variable_ranges.setdefault(key, {'priorities': set(), 'pairs': 0})
            entry['priorities'].update(values)
            entry['pairs'] += 1
    ranges = {
        key: {'priorities': sorted(value['priorities']), 'pairs': value['pairs']}
        for key, value in sorted(variable_ranges.items())
    }
    return {
        'pairs': len(pairs),
        'pairsWithEvents': pairs_with_events,
        'eventRecords': event_records,
        'eventsWithStartFrame': events_with_start_frame,
        'eventsWithDurationFrames': events_with_duration_frames,
        'eventTypes': dict(sorted(event_types.items(), key=lambda item: (-item[1], item[0]))),
        'eventNames': dict(sorted(event_names.items(), key=lambda item: (-item[1], item[0]))),
        'pairsWithWorkspots': len(workspot_rows),
        'workspotAssignments': sum(len(row.get('workspots') or []) for row in pairs),
        'pairsWithPriority': sum(
            1 for row in pairs if any(
                spot.get('priority') is not None for spot in row.get('workspots') or []
            )
        ),
        'pairsWithVaryingPriority': varying,
        'workspotPriorityValues': sorted(set(priorities)),
        'workspotVariablePriorityRanges': ranges,
        'pairsWithOverrideVariables': sum(1 for row in pairs if row.get('overrideVariables')),
        'pairsWithAlternatives': sum(1 for row in pairs if row.get('alternatives')),
        'pairsWithCoexisting': sum(1 for row in pairs if row.get('coexisting')),
        'clipOccurrencesAcrossPairs': sum(int(row.get('matchingClips') or 0) for row in pairs),
        'pairsWithMotionDigest': sum(1 for row in pairs if row.get('motionDigests')),
        'pairsWithPayloadDigest': sum(1 for row in pairs if row.get('payloadDigests')),
    }



def index_timing_evidence(pairs, missing_paths=()):
    """Derive timing and field-scope evidence directly from the stored index rows."""
    pair_fields, timeline_fields, event_fields = set(), set(), set()
    timelines_with_duration = 0
    event_records = 0
    events_with_start = 0
    events_with_duration = 0
    frame_rates = set()
    for row in pairs or []:
        if not isinstance(row, dict):
            continue
        pair_fields.update(row.keys())
        timeline = row.get('timeline') or {}
        if isinstance(timeline, dict):
            timeline_fields.update(timeline.keys())
            if timeline.get('duration') is not None:
                timelines_with_duration += 1
            if timeline.get('frameRate') is not None:
                frame_rates.add(str(timeline.get('frameRate')))
            for event in timeline.get('events') or []:
                if not isinstance(event, dict):
                    continue
                event_records += 1
                event_fields.update(event.keys())
                if event.get('startFrame') is not None:
                    events_with_start += 1
                if event.get('durationFrames') is not None:
                    events_with_duration += 1
    all_fields = pair_fields | timeline_fields | event_fields
    tag_fields = sorted(field for field in all_fields if 'tag' in field.lower())
    sync_fields = sorted(field for field in all_fields if 'syncslot' in field.lower())
    raw_payload_fields = sorted(field for field in event_fields if 'payload' in field.lower())
    typed_payload_fields = sorted(
        field for field in event_fields if field in ('type', 'name', 'chunk', 'offset')
    )
    index_names = {row.get('setName') for row in pairs or [] if isinstance(row, dict) and row.get('setName')}
    missing_overlap = sorted(set(missing_paths or ()) & index_names)
    return {
        'indexedPairs': sum(1 for row in pairs or [] if isinstance(row, dict)),
        'timelinesWithDuration': timelines_with_duration,
        'eventRecords': event_records,
        'eventsWithStartFrame': events_with_start,
        'eventsWithDurationFrames': events_with_duration,
        'frameRateValues': sorted(frame_rates),
        'frameRateDecoded': bool(frame_rates),
        'explicitTagFields': tag_fields,
        'syncSlotFields': sync_fields,
        'rawPayloadFields': raw_payload_fields,
        'typedPayloadFields': typed_payload_fields,
        'rawPayloadBytesDecoded': bool(raw_payload_fields),
        'missingAnimsPathsIndexed': missing_overlap,
        'missingAnimsPerClipTimingDecoded': bool(missing_overlap),
        'pairFields': sorted(pair_fields),
        'timelineFields': sorted(timeline_fields),
        'eventFields': sorted(event_fields),
    }


def build_exit_readiness(vendor_rows, motion_counts):
    """Evaluate Phase 5 offline kickoff readiness without claiming runtime verification."""
    by_cat = {}
    for r in vendor_rows:
        by_cat[r['category']] = by_cat.get(r['category'], 0) + 1
    return {
        'vendorTargetsTotal': len(vendor_rows),
        'facialAnimTargets': by_cat.get('facial-anim', 0),
        'kerenzikovEffectTargets': by_cat.get('kerenzikov-effect', 0),
        'coverActionCsvTargets': by_cat.get('cover-action-csv', 0),
        'positiveControlIdsAvailable': int(motion_counts.get('coveredControl', 0)),
        'coverRecordKeptSeparate': by_cat.get('cover-action-csv', 0) == EXPECTED_COVER_COUNT,
        'missingAnimsSummarized': int(motion_counts.get('total', 0)),
        'openAnimsSummarized': int(motion_counts.get('open', 0)),
        'openAnimsWithEvents': int(motion_counts.get('openTotalWithEvents', 0)),
        'crossActorDirectCount': int(motion_counts.get('crossActorDirect', 0)),
        'runtimeClaimsMade': False,
    }
