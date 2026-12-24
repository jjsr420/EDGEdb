"""Generate Phase 5 offline analysis (P5.2 behavior, P5.3 effects, P5.4 selectors).

Writes planning/p5-analysis.json and artifacts/P5Analysis.html.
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

from edgedb.p5_analysis import (  # noqa: E402
    BEHAVIOR_KINDS,
    EXPECTED_SELECTOR_BUCKETS,
    classify_behavior_item,
    classify_effect_binding,
    classify_selector_bucket,
    summarize_local_on_miss,
    summarize_lookup_pattern,
)
from edgedb.storage import HOME  # noqa: E402
from edgedb.trace_page import render_trace_page  # noqa: E402
from tools.re_record_lookup import EXE_SHA, need  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p5-analysis.json'
PAGE = ROOT / 'artifacts' / 'P5Analysis.html'
CAT = 'stock251'
SOURCES = (
    'classifications',
    'classify-resources',
    'fresh-install',
    'classify-anims',
    'trace-anims-selection',
    'p5-kickoff',
    'p5-motion-index',
    're-dodges',
    're-lipmap',
    're-facial',
    're-cover',
    'p4-motion',
    'selection-animation',
    'lipsync-twins',
    'animation-semantics',
)


def digest(path):
    with path.open('rb') as f:
        h = sha256()
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
        return h.hexdigest()


def load(name):
    return json.loads((PLAN / (name + '.json')).read_bytes())


def classification_meta(row):
    keys = ('owner', 'field', 'pathBasis', 'reason', 'slots', 'fields', 'syncSlots', 'review', 'flags')
    return {key: row.get(key) for key in keys if key in row}


def sorted_counts(counter):
    return dict(sorted(counter.items(), key=lambda item: (-item[1], str(item[0]))))


def build():
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snapshot = meta['catalogs'][CAT]['snapshot']
    sources = {name: {'file': name + '.json', 'sha256': digest(PLAN / (name + '.json'))} for name in SOURCES}
    docs = {name: load(name) for name in SOURCES}
    for name, doc in docs.items():
        nested = (doc.get('catalogs') or {}).get(CAT) if isinstance(doc.get('catalogs'), dict) else None
        cat = doc.get('catalog') or (CAT if nested is not None else None)
        snap = doc.get('snapshot') or ((nested or {}).get('snapshot') if isinstance(nested, dict) else None)
        need(cat == CAT, 'Wrong catalog in ' + name)
        need(snap == snapshot, 'Snapshot mismatch in ' + name)
    need(docs['animation-semantics'].get('generation') == meta['generation'], 'Generation mismatch in animation-semantics')

    cls = docs['classifications']
    cr = docs['classify-resources']['byID']
    ca = docs['classify-anims']
    tas = docs['trace-anims-selection']
    p5k = docs['p5-kickoff']
    mi = docs['p5-motion-index']
    rd = docs['re-dodges']
    rl = docs['re-lipmap']
    rf = docs['re-facial']
    rc = docs['re-cover']
    lt = docs['lipsync-twins']
    pm = docs['p4-motion']['catalogs'][CAT]
    sel = docs['selection-animation']['catalogs'][CAT]
    sem_summary = docs['animation-semantics']['catalogs'][CAT]
    cls_by_key = {row['key']: row for row in cls['resources']}
    pairs = mi['pairs']
    mi_counts = mi['counts']
    need(p5k['p5_1_motionExposure']['clipIndex']['pairs'] == mi_counts['pairs'], 'P5.1 clip index pair count mismatch')
    need(p5k['p5_1_motionExposure']['clipIndex']['eventRecords'] == mi_counts['eventRecords'], 'P5.1 clip index event count mismatch')
    need(mi_counts['pairs'] == 622 and mi_counts['eventRecords'] == 3952, 'Expected 622 pairs and 3,952 event records')

    kerenzikov_keys = {
        r['key'] for r in p5k['p5_5_vendorControls']['targets'] if r['category'] == 'kerenzikov-effect'
    }
    rd_by_key = {row['key']: row for row in rd['rows']}

    def linked_pairs(key, path):
        """Return indexed pair numbers that reference this resource key or workspot path."""
        found = set()
        for pair in pairs:
            if pair.get('set') == key:
                found.add(pair.get('pair'))
                continue
            if any(entry.get('rig') == key for entry in pair.get('sourceEntries') or []):
                found.add(pair.get('pair'))
                continue
            if any(
                spot.get('key') == key or spot.get('rig') == key or (path and spot.get('name') == path)
                for spot in pair.get('workspots') or []
            ):
                found.add(pair.get('pair'))
        return sorted(found, key=lambda value: (value is None, value))

    # --- P5.2: Behavior selection & non-scene animation host resources ---
    behavior_items = []
    behavior_linked = 0
    for r in cls['resources']:
        if r['kind'] in BEHAVIOR_KINDS:
            res = cr.get(r['key'], {})
            roles = sorted((res.get('roles') or {}).keys())
            cat = classify_behavior_item(r['kind'], r['key'], roles)
            links = linked_pairs(r['key'], r.get('path'))
            if links:
                behavior_linked += 1
            item = {
                'key': r['key'],
                'kind': r['kind'],
                'category': cat,
                'review': r['review'],
                'path': r.get('path'),
                'roles': roles,
                'roleBindings': res.get('roles') or {},
                'classification': classification_meta(cls_by_key[r['key']]),
                'coverRecordPathSeparate': cat == 'cover-action-csv-separate',
                'runtimeObserved': False,
            }
            if links:
                item['relatedMotionPairs'] = links
            behavior_items.append(item)
    behavior_items.sort(key=lambda x: (x['category'], x['key']))
    p5_2_by_kind = Counter(x['kind'] for x in behavior_items)
    p5_2_by_cat = Counter(x['category'] for x in behavior_items)
    ca_counts = ca['counts']

    wrapper_matches = []
    for name, match in sorted((pm.get('wrappers') or {}).get('matches', {}).items()):
        wrapper_matches.append({
            'variable': name,
            'profiles': len(match.get('profiles') or []),
            'overrideRows': len(match.get('overrideRows') or []),
            'weightCallLiterals': len(match.get('weightCallLiterals') or []),
        })
    oda_finding = next(
        (f for f in pm.get('findings') or [] if 'Oda wrapper' in (f.get('title') or '')),
        {},
    )
    oda_actions = []
    for rec in oda_finding.get('records') or []:
        action = {key: rec.get(key) for key in (
            'edition', 'id', 'kind', 'name', 'at', 'flat', 'flatAt', 'valueAt', 'field', 'values',
        ) if key in rec}
        action['parents'] = [
            {key: p.get(key) for key in ('field', 'index', 'id', 'name', 'kind') if key in p}
            for p in rec.get('parents') or []
        ]
        action['prerequisites'] = [
            {key: p.get(key) for key in ('field', 'id', 'name', 'kind') if key in p}
            for p in rec.get('prerequisites') or []
        ]
        oda_actions.append(action)
    oda_script = []
    for step in oda_finding.get('script') or []:
        entry = {key: step.get(key) for key in (
            'id', 'owner', 'method', 'at', 'target', 'targetOwner', 'call', 'native',
            'valueAt', 'value', 'parameterAt', 'parameter',
        ) if key in step}
        entry['names'] = step.get('names') or []
        oda_script.append(entry)
    weight_values = sorted({
        step['value'] for step in oda_script
        if isinstance(step.get('value'), (int, float)) and not isinstance(step.get('value'), bool)
    })
    oda_sel = sel.get('oda') or {}
    cover_selection = rc.get('selection') or {}
    cover_feature_counts = Counter(
        feature.get('feature') for feature in cover_selection.get('features') or []
    )
    p5_2_behavior = {
        'totalResources': len(behavior_items),
        'byKind': dict(sorted(p5_2_by_kind.items())),
        'byCategory': dict(sorted(p5_2_by_cat.items())),
        'relatedMotionPairCount': behavior_linked,
        'relatedMotionPairNote': 'Exact key, workspot name, set ID or rig ID overlap with the 622 indexed smart-object pairs.',
        'wrapperSelection': {
            'counts': pm.get('counts') or {},
            'filteredWrapperVariables': len(wrapper_matches),
            'wrapperOverrideRows': len((pm.get('wrappers') or {}).get('overrides') or []),
            'matches': wrapper_matches,
            'odaCase': {
                'findingTitle': oda_finding.get('title'),
                'findingDetail': oda_finding.get('detail'),
                'actions': oda_actions,
                'scriptSteps': oda_script,
                'weightValuesObserved': weight_values,
                'selection': {
                    'assignedSet': oda_sel.get('assigned'),
                    'rig': oda_sel.get('rig'),
                    'positions': oda_sel.get('positions') or {},
                    'compiled': oda_sel.get('compiled') or {},
                    'alternatives': oda_sel.get('alternatives') or {},
                    'gateNames': sel.get('counts', {}).get('odaGateNames'),
                    'positionsCount': sel.get('counts', {}).get('odaPositions'),
                    'entityLists': sel.get('counts', {}).get('odaEntityLists'),
                    'namesInAuthoredSet': sel.get('counts', {}).get('odaNamesInAuthoredSet'),
                    'namesWithAlternatives': sel.get('counts', {}).get('odaNamesWithAlternatives'),
                    'wrapperHitsInGraphsAndBehaviors': sel.get('counts', {}).get('odaWrapperHits'),
                },
                'unresolved': 'The compiled actions set wrapper weights of 1 and 0. The selected jump clip still depends on engine state; the graphs and behaviors contain no exact wrapper name.',
            },
        },
        'coverCase': {
            'key': rc.get('key'),
            'path': rc.get('path'),
            'counts': rc.get('counts') or {},
            'databases': [
                {
                    'key': db.get('key'),
                    'path': db.get('path'),
                    'controllers': db.get('controllers'),
                    'rows': db.get('rows'),
                    'coverRows': db.get('coverRows'),
                    'coverClips': db.get('coverClips'),
                    'features': db.get('features') or {},
                }
                for db in rc.get('databases') or []
            ],
            'combinations': rc.get('combinations') or [],
            'exoCases': [
                {'key': case.get('key'), 'name': case.get('name'), 'object': case.get('object'), 'at': case.get('at')}
                for case in rc.get('exoCases') or []
            ],
            'selection': {
                'counts': cover_selection.get('counts') or {},
                'featureCounts': dict(sorted(cover_feature_counts.items())),
            },
            'scope': rc.get('scope'),
            'unresolved': 'No automatic replacement was found; live selection, redirection and fallback remain unobserved.',
        },
        'alternatives': {
            'pairsWithWorkspots': mi_counts['pairsWithWorkspots'],
            'linkedWorkspotEntries': mi_counts['workspotAssignments'],
            'workspotPriorityValues': mi_counts['workspotPriorityValues'],
            'pairsWithPriority': mi_counts['pairsWithPriority'],
            'pairsWithVaryingPriority': mi_counts['pairsWithVaryingPriority'],
            'workspotVariablePriorityRanges': mi_counts['workspotVariablePriorityRanges'],
            'pairsWithAlternativeLists': mi_counts['pairsWithAlternatives'],
            'pairsWithCoexisting': mi_counts['pairsWithCoexisting'],
            'packageVsWorkspotComparable': sel.get('counts', {}).get('crossSourceTests'),
            'differingPriorities': sel.get('counts', {}).get('differingPriorities'),
            'disjointPriorities': sel.get('counts', {}).get('disjointPriorities'),
            'crossSource': sel.get('crossSource') or {},
        },
        'weightedChoiceEvidence': {
            'wrapperCounts': pm.get('counts') or {},
            'weightValuesObserved': weight_values,
            'probabilitiesDecoded': False,
            'runtimeChoiceObserved': False,
            'note': 'Alternatives, slot and stored priorities, wrapper weight calls (1 and 0) and coverage counts are retained. Runtime weights or probabilities and the selected alternative remain unobserved.',
        },
        'nonSceneAnimHosts': {
            'totalOtherIds': ca_counts.get('otherIds', 0),
            'setupIds': ca_counts.get('setupIds', 0),
            'mapTargetIds': ca_counts.get('mapTargetIds', 0),
            'compiledDroneIds': ca_counts.get('compiledDroneIds', 0),
            'componentIds': ca_counts.get('componentIds', 0),
            'componentFields': ca_counts.get('componentFields', 0),
            'variableIds': ca_counts.get('variableIds', 0),
            'variableFields': ca_counts.get('variableFields', 0),
            'workspotIds': ca_counts.get('workspotIds', 0),
            'workspotFields': ca_counts.get('workspotFields', 0),
            'workspotAndComponentIds': ca_counts.get('workspotAndComponentIds', 0),
        },
        'items': behavior_items,
    }

    # --- P5.3: Effect bindings (all 23 missing .effect IDs) ---
    effect_items = []
    for r in cls['resources']:
        if r['kind'] == 'effect':
            res = cr.get(r['key'], {})
            roles = sorted((res.get('roles') or {}).keys())
            is_k = r['key'] in kerenzikov_keys
            cat = classify_effect_binding(r.get('path'), roles, is_kerenzikov=is_k)
            link = rd_by_key.get(r['key'])
            event_link = None
            if link:
                event_link = {
                    key: link.get(key) for key in (
                        'key', 'path', 'clip', 'duration', 'slot', 'event', 'chunk',
                        'eventName', 'label', 'labelAt', 'descriptorId', 'field', 'uses', 'providers',
                    ) if key in link
                }
            effect_item = {
                'key': r['key'],
                'kind': 'effect',
                'category': cat,
                'review': r['review'],
                'path': r.get('path'),
                'roles': roles,
                'roleBindings': res.get('roles') or {},
                'classification': classification_meta(cls_by_key[r['key']]),
                'verifiedInP55': is_k,
                'eventLink': event_link,
                'runtimeObserved': False,
            }
            links = linked_pairs(r['key'], r.get('path'))
            if links:
                effect_item['relatedMotionPairs'] = links
            effect_items.append(effect_item)
    effect_items.sort(key=lambda x: (x['category'], x['key']))
    p5_3_by_cat = Counter(x['category'] for x in effect_items)
    p5_3_by_review = Counter(x['review'] for x in effect_items)

    index_effect_events = []
    index_sound_events = Counter()
    for pair in pairs:
        for ev in (pair.get('timeline') or {}).get('events') or []:
            if ev.get('type') == 'animAnimEvent_Effect':
                index_effect_events.append({
                    'pair': pair.get('pair'),
                    'animation': pair.get('animation'),
                    'set': pair.get('set'),
                    'name': ev.get('name'),
                    'startFrame': ev.get('startFrame'),
                    'durationFrames': ev.get('durationFrames'),
                    'chunk': ev.get('chunk'),
                    'offset': ev.get('offset'),
                })
            elif ev.get('type') in ('animAnimEvent_Sound', 'animAnimEvent_SoundFromEmitter'):
                index_sound_events[ev.get('name') or 'unknown'] += 1
    particle = rd.get('particle') or {}
    from edgedb.p5_exit import build_clip_label_negative_control  # noqa: PLC0415
    clip_control = build_clip_label_negative_control(rd)
    particle_selector_confirmed = bool(
        clip_control['checkedKerenzikovControls'] == len(rd.get('rows') or [])
        and clip_control['checkedKerenzikovControls'] > 0
        and clip_control['matchingParticleTrackPresent']
        and clip_control['particleTrackNotUsedBySelector']
    )
    p5_3_effect = {
        'totalEffects': len(effect_items),
        'byReview': dict(sorted(p5_3_by_review.items())),
        'byCategory': dict(sorted(p5_3_by_cat.items())),
        'kerenzikovVerifiedCount': sum(1 for x in effect_items if x['verifiedInP55']),
        'nonKerenzikovPriorityCount': sum(
            1 for x in effect_items if x['review'] == 'priority' and not x['verifiedInP55']
        ),
        'kerenzikov': {
            'counts': rd.get('counts') or {},
            'source': rd.get('source') or {},
            'links': [
                {
                    key: row.get(key) for key in (
                        'key', 'path', 'clip', 'duration', 'slot', 'event', 'chunk', 'eventName',
                        'label', 'labelAt', 'descriptorId', 'field', 'uses', 'providers',
                    ) if key in row
                }
                for row in rd.get('rows') or []
            ],
            'genericLabelContext': {
                'path': rd.get('genericPath'),
                'records': rd.get('generic') or [],
                'note': 'Generic kerenzikov records point to a separate ability effect. They do not establish a fallback for the nine numbered requests.',
            },
            'comparisonAsset': {
                'key': particle.get('key'),
                'path': particle.get('name'),
                'sha256': particle.get('sha'),
                'duration': particle.get('duration'),
                'ruid': particle.get('ruid'),
                'matchingEvents': particle.get('matchingEvents'),
                'events': particle.get('events'),
                'embedded': particle.get('embedded'),
                'maxParticles': particle.get('maxParticles'),
                'loops': particle.get('loops'),
                'drawer': particle.get('drawer'),
                'system': particle.get('system') or {},
                'modules': particle.get('modules') or [],
                'material': particle.get('material') or {},
                'note': 'Available unnumbered right dodge effect. It shares a placement RUID with its particle track but is a distinct resource from the nine numbered requests; automatic redirection is not established.',
            },
            'soundLinks': [],
            'materialLinks': [],
            'limits': rd.get('limitations') or [],
        },
        'indexEventTracks': {
            'countsByType': mi_counts['eventTypes'],
            'effectEvents': index_effect_events,
            'effectEventNames': sorted_counts(Counter(ev['name'] or 'unknown' for ev in index_effect_events)),
            'soundEvents': mi_counts['eventTypes'].get('animAnimEvent_Sound', 0),
            'soundFromEmitterEvents': mi_counts['eventTypes'].get('animAnimEvent_SoundFromEmitter', 0),
            'soundEventNames': sorted_counts(index_sound_events),
            'note': 'Event records in the 622-pair index carry typed names but no effect resource IDs. The nine animAnimEvent_Effect records use generic names and do not link to the 23 missing .effect IDs.',
        },
        'items': effect_items,
    }

    # --- P5.4: Selector separation across all 17,520 missing .anims ---
    ca_by_id = ca['byID']
    tas_by_id = tas['byID']
    need(set(ca_by_id.keys()) == set(tas_by_id.keys()), 'classify-anims and trace-anims-selection key mismatch')

    buckets = Counter()
    lookup_patterns = Counter()
    local_patterns = Counter()
    mapped_roles = Counter()
    flag_counts = Counter()
    only_lipsync = 0
    with_events = 0
    non_scene_with_events = 0
    bucket_with_events = Counter()
    total_bindings = 0

    for key, arow in ca_by_id.items():
        trow = tas_by_id[key]
        bucket = classify_selector_bucket(arow, trow)
        buckets[bucket] += 1
        lookup_patterns[summarize_lookup_pattern(arow.get('lookup'))] += 1
        local_patterns[summarize_local_on_miss(arow.get('localOnMiss'))] += 1
        mapped = arow.get('mapped') or {}
        if mapped.get('role'):
            mapped_roles[mapped['role']] += 1
        total_bindings += len(arow.get('bindings') or [])
        for flag in arow.get('flags') or []:
            flag_counts[flag] += 1
        if arow.get('onlyLipsync'):
            only_lipsync += 1
        has_ev = bool(arow.get('eventLinks'))
        if has_ev:
            with_events += 1
            bucket_with_events[bucket] += 1
            if bucket == 'non-scene-or-other':
                non_scene_with_events += 1

    # Sanity invariants
    need(len(effect_items) == 23, 'Expected 23 missing .effect IDs')
    need(set(buckets) == set(EXPECTED_SELECTOR_BUCKETS), 'Selector buckets mismatch the expected set')
    need(buckets.get('scene-unbucketed', 0) == 0, 'Unbucketed selector rows remain')
    need(sum(buckets.values()) == len(ca_by_id), 'Selector buckets must cover every missing .anims ID')
    need(len(mi_counts['eventTypes']) == 11, 'Expected 11 animation event types in the index')

    facial_rows = []
    for row in rf.get('rows') or []:
        groups = row.get('groups') or []
        facial_rows.append({
            'key': row.get('key'),
            'path': row.get('path'),
            'peer': row.get('peer'),
            'peerRig': row.get('peerRig'),
            'peerRigName': row.get('peerRigName'),
            'peerBones': row.get('peerBones'),
            'counts': row.get('counts') or {},
            'groupCount': len(groups),
            'groupComparison': sorted_counts(Counter(g.get('comparison') or 'unknown' for g in groups)),
            'peerRigMatch': sorted_counts(Counter(str(g.get('peerRigMatch')).lower() for g in groups)),
            'channels': sorted_counts(Counter(g.get('channel') or 'unknown' for g in groups)),
            'links': sorted_counts(Counter(g.get('link') or 'unknown' for g in groups)),
            'priorities': sorted_counts(Counter(str(g.get('priority')) for g in groups)),
            'components': sorted_counts(Counter(g.get('component') or 'unknown' for g in groups)),
            'kinds': sorted_counts(Counter(g.get('kind') or 'unknown' for g in groups)),
        })
    facial_no_peer = sum(
        int(row.get('counts', {}).get('fields', 0)) - int(row.get('counts', {}).get('gameplayPeer', 0))
        for row in rf.get('rows') or []
    )
    sel_counts = sel.get('counts') or {}
    lt_totals = lt.get('totals') or {}
    body_type_fields = set()
    for row in list(ca_by_id.values()) + list(tas_by_id.values()):
        body_type_fields.update(
            key for key in row.keys() if 'bodytype' in key.lower() or 'body_type' in key.lower()
        )
    for pair in pairs:
        body_type_fields.update(
            key for key in pair.keys() if 'bodytype' in key.lower() or 'body_type' in key.lower()
        )
        timeline = pair.get('timeline') or {}
        body_type_fields.update(
            key for key in timeline.keys() if 'bodytype' in key.lower() or 'body_type' in key.lower()
        )
    body_type_fields = sorted(body_type_fields)

    dimensions = {
        'bodyType': {
            'explicitBodyTypeField': bool(body_type_fields),
            'bodyTypeFieldsFound': body_type_fields,
            'checkedSources': ['classify-anims byID rows', 'trace-anims-selection byID rows', 'p5-motion-index pair and timeline fields'],
            'note': 'No stored body-type selector key was found in the checked rows. They expose actor/player roles and rig IDs or bone trees instead. Body type is not separated beyond those observed dimensions.',
        },
        'sceneSelection': {
            'sceneIds': ca_counts.get('sceneIds', 0),
            'nonSceneIds': ca_counts.get('otherIds', 0),
            'actorRows': ca_counts.get('actorRows', 0),
            'bindingRows': total_bindings,
            'mappedRoles': dict(sorted(mapped_roles.items())),
            'flags': dict(sorted(flag_counts.items())),
            'lookupPatterns': dict(lookup_patterns.most_common()),
            'localOnMissPatterns': dict(local_patterns.most_common()),
            'buckets': dict(sorted(buckets.items())),
        },
        'controllerHost': {
            'components': ca_counts.get('componentIds', 0),
            'componentFields': ca_counts.get('componentFields', 0),
            'setupIds': ca_counts.get('setupIds', 0),
            'mapTargetIds': ca_counts.get('mapTargetIds', 0),
            'compiledDroneIds': ca_counts.get('compiledDroneIds', 0),
            'workspotIds': ca_counts.get('workspotIds', 0),
            'workspotFields': ca_counts.get('workspotFields', 0),
            'variableIds': ca_counts.get('variableIds', 0),
            'variableFields': ca_counts.get('variableFields', 0),
            'workspotAndComponentIds': ca_counts.get('workspotAndComponentIds', 0),
        },
        'rigSelection': {
            'scope': 'Game-wide animation selection census plus the two P5.5 facial targets.',
            'rigNameGroups': sel_counts.get('rigNameGroups'),
            'competingGroups': sel_counts.get('competingGroups'),
            'unresolvedRigGroups': sel_counts.get('unresolvedRigGroups'),
            'rigComparisons': sel_counts.get('rigComparisons'),
            'matchingSet': sel_counts.get('matchingSet'),
            'differentRig': sel_counts.get('differentRig'),
            'rigOrdered': sel_counts.get('rig_ordered'),
            'rigDifferent': sel_counts.get('rig_different'),
            'rigAllEdges': sel_counts.get('rig_allEdges'),
            'rigUnknown': sel_counts.get('rig_unknown'),
            'facialPeerRigMatch': {
                str(match): sum(
                    int(row['peerRigMatch'].get(str(match).lower(), 0)) for row in facial_rows
                )
                for match in ('true', 'false', 'none')
            },
        },
        'activeSetState': {
            'animationSets': sel_counts.get('animationSets'),
            'emptySets': sel_counts.get('emptySets'),
            'competingGroups': sel_counts.get('competingGroups'),
            'maxAlternatives': sel_counts.get('maxAlternatives'),
            'explicitPackagePriorities': sel_counts.get('explicitPackagePriorities'),
            'explicitWorkspotPriorities': sel_counts.get('explicitWorkspotPriorities'),
            'variablesInGraphs': sel_counts.get('variablesInGraphs'),
            'transitionChecks': sel_counts.get('transitionChecks'),
            'variablesInChecks': sel_counts.get('variablesInChecks'),
            'wrapperVariables': len(wrapper_matches),
            'wrapperConditionValues': sem_summary.get('conditions') or {},
            'note': 'Priorities, wrapper variables and transition checks are static records. No transition was executed.',
        },
        'sceneOverrideAlternatives': {
            'pairsWithAlternatives': mi_counts['pairsWithAlternatives'],
            'pairsWithCoexisting': mi_counts['pairsWithCoexisting'],
            'pairsWithWorkspots': mi_counts['pairsWithWorkspots'],
            'pairsWithVaryingPriority': mi_counts['pairsWithVaryingPriority'],
            'workspotVariablePriorityRanges': mi_counts['workspotVariablePriorityRanges'],
            'crossSourceTests': sel_counts.get('crossSourceTests'),
            'differingPriorities': sel_counts.get('differingPriorities'),
            'disjointPriorities': sel_counts.get('disjointPriorities'),
            'orderingReversals': sel_counts.get('orderingReversals'),
            'comparableSetPairs': sel_counts.get('comparableSetPairs'),
            'crossSource': sel.get('crossSource') or {},
            'channels': sel.get('channels') or {},
        },
        'facialAnimation': {
            'rows': facial_rows,
            'noPeerEntries': facial_no_peer,
            'note': 'Facial setup groups are retained separately from body/rig selection. Playback and engine fallback remain unverified.',
        },
        'voiceSelection': {
            'counts': rl.get('counts') or {},
            'map': rl.get('map'),
            'scope': rl.get('scope'),
            'note': 'English voice-map coverage is separate from local actor index and lipsync twin resolution.',
        },
        'lipsyncSelection': {
            'totals': lt_totals,
            'lookupPatterns': dict(lookup_patterns.most_common()),
            'localOnMissPatterns': dict(local_patterns.most_common()),
            'onlyLipsyncIds': only_lipsync,
            'withEventLinks': with_events,
            'note': 'Lipsync twin classes, English lookup and OnlyLipsync flags remain independent of scene selector tiers.',
        },
    }

    conflicts = [
        {
            'id': 'cross-actor-direct',
            'kind': 'scene actor collision',
            'count': tas.get('counts', {}).get('crossActorDirect'),
            'evidence': {
                'crossActorDirect': tas.get('counts', {}).get('crossActorDirect'),
                'crossActorCollisions': tas.get('counts', {}).get('crossActorCollisions'),
                'sampleRows': len(tas.get('crossActorSamples') or []),
            },
            'summary': 'The owning actor matches the English map while another actor misses and lands on an absent key.',
            'fallbackAssumed': False,
        },
        {
            'id': 'package-vs-workspot-priorities',
            'kind': 'priority range disagreement',
            'count': sel_counts.get('differingPriorities'),
            'evidence': {
                'comparableCases': sel_counts.get('crossSourceTests'),
                'differingPriorities': sel_counts.get('differingPriorities'),
                'disjointPriorities': sel_counts.get('disjointPriorities'),
                'crossSource': sel.get('crossSource') or {},
            },
            'summary': 'Stored package and workspot priorities disagree in range for some comparable set pairs; no universal ranking is assumed.',
            'fallbackAssumed': False,
        },
        {
            'id': 'slot-order-reversals',
            'kind': 'slot order reversal',
            'count': sel_counts.get('orderingReversals'),
            'evidence': {
                'orderingReversals': sel_counts.get('orderingReversals'),
                'reversalsWithRepeatedSet': sel_counts.get('reversalsWithRepeatedSet'),
                'comparableSetPairs': sel_counts.get('comparableSetPairs'),
            },
            'summary': 'Some strictly ranked set pairs reverse slot order; a repeated set occurs at different slot priorities.',
            'fallbackAssumed': False,
        },
        {
            'id': 'label-vs-particle-track',
            'kind': 'clip label versus typed selector',
            'count': len(rd.get('rows') or []),
            'evidence': {
                'checkedKerenzikovControls': len(rd.get('rows') or []),
                'spawners': rd.get('counts', {}).get('spawners'),
                'explicitDescriptorBindings': len(rd.get('rows') or []),
                'placementEventRuid': particle.get('ruid'),
                'particleTrackMatchingEvents': particle.get('matchingEvents'),
                'particleTrackUsedBySelector': False if particle_selector_confirmed else None,
                'particleSelectorEvidence': 'planning/re-dodges.json structured particle.ruid + native selector fields (ruid absent from selector step)' if particle_selector_confirmed else 'not confirmed',
                'freshDodgeAnalysesChecked': clip_control['checkedKerenzikovControls'],
            },
            'summary': 'The placement event ID also occurs in a shipped particle track, but the traced selector uses the explicit descriptor and never selects that file by the placement event.',
            'fallbackAssumed': False,
        },
        {
            'id': 'facial-peer-rig-mismatch',
            'kind': 'facial peer rig and priority',
            'count': sum(int(row['peerRigMatch'].get('false', 0)) for row in facial_rows),
            'evidence': {
                'rows': len(facial_rows),
                'groups': sum(row['groupCount'] for row in facial_rows),
                'noPeerEntries': facial_no_peer,
                'peerRigMatch': {
                    str(match): sum(int(row['peerRigMatch'].get(str(match).lower(), 0)) for row in facial_rows)
                    for match in ('true', 'false', 'none')
                },
                'priority200': rf.get('counts', {}).get('priority200'),
                'peerExplicitPriority': rf.get('counts', {}).get('peerExplicitPriority'),
            },
            'summary': 'Most facial setup groups reference a different rig from the peer set. The missing key is skipped before priority; playback is unverified.',
            'fallbackAssumed': False,
        },
        {
            'id': 'direct-miss-twin-evidence',
            'kind': 'direct miss with and without lipsync twin',
            'count': buckets.get('scene-direct-miss-confirmed-revision', 0),
            'evidence': dict(sorted(buckets.items())),
            'summary': 'Direct misses split into confirmed revision, no twin and unconfirmed twin buckets; the engine fallback is not assumed.',
            'fallbackAssumed': False,
        },
    ]

    event_pair = next(
        (pair for pair in pairs
         if pair['timeline']['events'] and any(spot.get('priority') is not None for spot in pair['workspots'])),
        pairs[0],
    )
    event_pair_spot = next(
        (spot for spot in event_pair['workspots'] if spot.get('priority') is not None),
        event_pair['workspots'][0] if event_pair['workspots'] else {},
    )
    descriptor_ids = sorted({str(row.get('descriptorId')) for row in rd.get('rows') or [] if row.get('descriptorId')})
    particle_ruid = particle.get('ruid')
    ruid_matches = sorted(
        descriptor for descriptor in descriptor_ids
        if particle_ruid is not None and descriptor == str(particle_ruid)
    )
    descriptor_observation = (
        f"All {len(descriptor_ids)} numbered descriptor IDs differ from the placement particle-track RUID {particle_ruid}; the available unnumbered right-dodge particle is a comparison asset."
        if len(descriptor_ids) == len(rd.get('rows') or []) and particle_ruid and not ruid_matches
        else f"{len(descriptor_ids)} numbered descriptor IDs; {len(ruid_matches)} match the placement particle-track RUID {particle_ruid}. The available unnumbered right-dodge particle is a comparison asset."
    )
    case_reports = [
        {
            'id': 'vendor-kerenzikov-9',
            'title': 'Nine numbered Kerenzikov dodge effects',
            'scope': 'RE_DODGES: event-to-effect links for nine missing .effect IDs.',
            'observed': [
                f"{len(rd.get('rows') or [])} distinct clips each send eventName kerenzikov with an explicit effectName label and descriptor ID.",
                f"{rd.get('counts', {}).get('spawners'):,} spawners across {rd.get('counts', {}).get('templates'):,} templates carry {rd.get('counts', {}).get('uses'):,} descriptor fields; providers = {rd.get('counts', {}).get('providers')}.",
                descriptor_observation,
            ],
            'evidence': {
                'counts': rd.get('counts') or {},
                'source': rd.get('source') or {},
                'clips': [row.get('clip') for row in rd.get('rows') or []],
                'labels': [row.get('label') for row in rd.get('rows') or []],
                'descriptorFields': [row.get('field') for row in rd.get('rows') or []],
                'descriptorIds': descriptor_ids,
                'comparisonRuid': particle_ruid,
                'descriptorMatchesRuid': ruid_matches,
                'genericRecords': len(rd.get('generic') or []),
            },
            'unresolved': [
                'Whether any actor played a clip or received the event at runtime.',
                'Whether a lookup miss produces an observable effect failure.',
                'Whether any automatic redirect to the unnumbered right-dodge effect exists.',
            ],
            'runtimeObserved': False,
            'noFallbackAssumed': True,
            'related': ['re-dodges.json', 'fresh-install.json', 'p5-analysis.json#p5_3_effectBindings'],
        },
        {
            'id': 'vendor-facial-2',
            'title': 'Two facial animation sets with supplied peers',
            'scope': 'RE_FACIAL: facial setup selection for two missing .anims IDs.',
            'observed': [
                f"{len(facial_rows)} missing facial sets span {sum(row['groupCount'] for row in facial_rows)} setup groups and {sum(int(row['counts'].get('fields', 0)) for row in facial_rows):,} fields.",
                f"{facial_no_peer} entries have no supplied same-channel peer; {rf.get('counts', {}).get('priority200')} entries store priority 200 while peer explicit priorities = {rf.get('counts', {}).get('peerExplicitPriority')}.",
                'The setup branch skips an unavailable key before priority, so priority 200 cannot displace a loaded peer set.',
            ],
            'evidence': {
                'rows': [
                    {
                        'key': row['key'], 'path': row['path'], 'peer': row['peer'],
                        'peerBones': row['peerBones'], 'counts': row['counts'],
                        'groupCount': row['groupCount'], 'groupComparison': row['groupComparison'],
                        'peerRigMatch': row['peerRigMatch'],
                    }
                    for row in facial_rows
                ],
                'noPeerEntries': facial_no_peer,
                'priority200': rf.get('counts', {}).get('priority200'),
                'peerExplicitPriority': rf.get('counts', {}).get('peerExplicitPriority'),
            },
            'unresolved': [
                'Playback remains unverified; the peer has its own key and request.',
                'Rig tree differences and engine fallback precedence are not observed.',
            ],
            'runtimeObserved': False,
            'noFallbackAssumed': True,
            'related': ['re-facial.json', 'fresh-install.json', 'p5_2_behaviorSelection', 'p5_4_selectorSeparation.dimensions.facialAnimation'],
        },
        {
            'id': 'vendor-cover-csv',
            'title': 'Missing cover_action.csv and the separate cover action database',
            'scope': 'RE_COVER: cover CSV lookup and action database separation.',
            'observed': [
                f"The separate action database carries {rc.get('counts', {}).get('coverRows')} cover rows for {rc.get('counts', {}).get('primary')} primary controllers and {rc.get('counts', {}).get('coverClips')} cover clips.",
                f"{rc.get('counts', {}).get('exo')} exo controllers reference a database with {rc.get('counts', {}).get('exoCoverRows')} Cover-prefixed rows.",
                f"{len(rc.get('combinations') or [])} controller/table combinations and {len(rc.get('exoCases') or [])} exo controller entities are retained; the CSV remains a separate missing target.",
            ],
            'evidence': {
                'counts': rc.get('counts') or {},
                'databases': [
                    {'key': db.get('key'), 'path': db.get('path'), 'coverRows': db.get('coverRows'), 'controllers': db.get('controllers')}
                    for db in rc.get('databases') or []
                ],
                'combinations': len(rc.get('combinations') or []),
                'exoCases': len(rc.get('exoCases') or []),
                'selectionCounts': cover_selection.get('counts') or {},
            },
            'unresolved': [
                'No automatic replacement was found; live selection, redirection and fallback remain unobserved.',
                'An empty lookup contributes an empty result and advances the loop; runtime failure is not established.',
            ],
            'runtimeObserved': False,
            'noFallbackAssumed': True,
            'related': ['re-cover.json', 'fresh-install.json', 'p5_2_behaviorSelection.coverCase'],
        },
        {
            'id': 'oda-jumps',
            'title': 'Oda jump wrapper selection and priorities',
            'scope': 'Oda jump actions, wrapper overrides, entity lists and stored priorities.',
            'observed': [
                f"{len(oda_actions)} Oda actions carry animationWrapperOverrides={oda_actions[0].get('values') if oda_actions else []}; script weight values observed: {weight_values}.",
                f"{sel_counts.get('odaPositions')} compiled jump positions across {sel_counts.get('odaEntityLists')} entity lists use {sel_counts.get('odaGateNames')} gate names; {sel_counts.get('odaNamesInAuthoredSet')} of those names occur in the authored mantis set and {sel_counts.get('odaNamesWithAlternatives')} have alternatives.",
                f"Exact wrapper-name hits in decoded graph/behavior scalar fields: {sel_counts.get('odaWrapperHits')}.",
            ],
            'evidence': {
                'actions': oda_actions,
                'scriptWeightValues': weight_values,
                'positions': oda_sel.get('positions') or {},
                'compiled': oda_sel.get('compiled') or {},
                'alternatives': oda_sel.get('alternatives') or {},
                'assignment': {'assignedSet': oda_sel.get('assigned'), 'rig': oda_sel.get('rig')},
                'counts': {
                    key: sel_counts.get(key) for key in (
                        'odaPositions', 'odaEntityLists', 'odaGateNames', 'odaNamesInAuthoredSet',
                        'odaNamesWithAlternatives', 'odaWrapperHits', 'variablesInGraphs',
                        'transitionChecks', 'variablesInChecks',
                    )
                },
            },
            'unresolved': [
                'The selected jump clip still depends on engine state.',
                'Wrapper activation and deactivation are stored, but which alternative plays is unobserved.',
            ],
            'runtimeObserved': False,
            'noFallbackAssumed': True,
            'related': ['p4-motion.json', 'selection-animation.json', 'animation-semantics.json', 'p5_2_behaviorSelection.wrapperSelection.odaCase'],
        },
        {
            'id': 'selector-cross-actor',
            'title': 'Cross-actor direct misses',
            'scope': 'English-map actor collisions across the 17,520 missing .anims IDs.',
            'observed': [
                f"{tas.get('counts', {}).get('crossActorDirect')} IDs are cross-actor-direct with {tas.get('counts', {}).get('crossActorCollisions'):,} collisions.",
                f"{len(tas.get('crossActorSamples') or [])} sample rows retain scene, actor and local-key evidence.",
            ],
            'evidence': {
                'counts': {
                    'crossActorDirect': tas.get('counts', {}).get('crossActorDirect'),
                    'crossActorCollisions': tas.get('counts', {}).get('crossActorCollisions'),
                    'tiers': tas.get('counts', {}).get('tiers') or {},
                },
                'samples': (tas.get('crossActorSamples') or [])[:5],
            },
            'unresolved': [
                'The owning actor matches the English map while another actor misses; runtime fallback precedence is unobserved.',
            ],
            'runtimeObserved': False,
            'noFallbackAssumed': True,
            'related': ['trace-anims-selection.json', 'classify-anims.json', 'p5_4_selectorSeparation.conflicts'],
        },
        {
            'id': 'selector-direct-miss',
            'title': 'Direct scene misses with revision or twin evidence',
            'scope': 'Direct-miss selector buckets for missing scene .anims.',
            'observed': [
                f"Confirmed revision: {buckets.get('scene-direct-miss-confirmed-revision', 0)}; no twin: {buckets.get('scene-direct-miss-no-twin', 0)}; twin unconfirmed: {buckets.get('scene-direct-miss-twin-unconfirmed', 0)}.",
                f"Scene-mapped covered controls: {buckets.get('scene-mapped-covered', 0)}; non-scene or other: {buckets.get('non-scene-or-other', 0)}.",
            ],
            'evidence': {
                'buckets': dict(sorted(buckets.items())),
                'bucketWithEvents': dict(sorted(bucket_with_events.items())),
                'lookupPatterns': dict(lookup_patterns.most_common()),
                'localOnMissPatterns': dict(local_patterns.most_common()),
            },
            'unresolved': [
                'The engine fallback for direct misses is not assumed from labels, twins or local maps.',
            ],
            'runtimeObserved': False,
            'noFallbackAssumed': True,
            'related': ['trace-anims-selection.json', 'classify-anims.json', 'lipsync-twins.json'],
        },
        {
            'id': 'selector-non-scene',
            'title': 'Non-scene animation hosts',
            'scope': '201 missing IDs outside scene actor bindings.',
            'observed': [
                f"{ca_counts.get('otherIds')} non-scene IDs cover {ca_counts.get('setupIds')} setup IDs, {ca_counts.get('mapTargetIds')} map targets, {ca_counts.get('compiledDroneIds')} compiled drone ID, {ca_counts.get('componentIds')} component IDs and {ca_counts.get('workspotIds')} workspot IDs.",
                f"{non_scene_with_events} of the {ca_counts.get('otherIds')} non-scene IDs have event links.",
            ],
            'evidence': {
                'counts': {
                    key: ca_counts.get(key) for key in (
                        'otherIds', 'setupIds', 'mapTargetIds', 'compiledDroneIds', 'componentIds',
                        'workspotIds', 'variableIds', 'componentFields', 'workspotFields',
                    )
                },
                'nonSceneWithEventLinks': non_scene_with_events,
            },
            'unresolved': [
                'Active selection by a non-scene host is not observed; stored bindings are static evidence only.',
            ],
            'runtimeObserved': False,
            'noFallbackAssumed': True,
            'related': ['classify-anims.json', 'classify-resources.json', 'p5_2_behaviorSelection'],
        },
        {
            'id': 'motion-pair-event',
            'title': 'Indexed smart-object motion event track',
            'scope': 'One deterministic P5.1 pair with events and a numeric workspot priority.',
            'observed': [
                f"Pair {event_pair.get('pair')} carries {len(event_pair['timeline']['events'])} events on {event_pair.get('animation')} in {event_pair.get('setName')} with raw timeline duration {event_pair['timeline'].get('duration')}.",
                f"Event records retain raw startFrame and durationFrames values; frame rate is {event_pair['timeline'].get('frameRate')}.",
                f"Linked workspot {event_pair_spot.get('name')} stores priority {event_pair_spot.get('priority')} with variables {event_pair_spot.get('variables')}.",
            ],
            'evidence': {
                'pair': event_pair.get('pair'),
                'animation': event_pair.get('animation'),
                'set': event_pair.get('set'),
                'setName': event_pair.get('setName'),
                'sourceEntries': event_pair.get('sourceEntries'),
                'timeline': event_pair.get('timeline'),
                'workspot': event_pair_spot,
                'contrasts': {'workspotPriorityValues': mi_counts['workspotPriorityValues'], 'pairsWithVaryingPriority': mi_counts['pairsWithVaryingPriority']},
            },
            'unresolved': [
                'Frame rate and wall-clock timestamps are not serialized in the decoded record.',
                'Raw event payload bytes are not decoded; event names and types are stored.',
                'Event delivery and animation selection at runtime are unobserved.',
            ],
            'runtimeObserved': False,
            'noFallbackAssumed': True,
            'related': ['p5-motion-index.json', 'p5-kickoff.json#p5_1_motionExposure.clipIndex', 'animation-semantics.json'],
        },
    ]

    doc = {
        'schema': 'edgedb.p5-analysis.2',
        'phase': 'P5',
        'packages': ['P5.2', 'P5.3', 'P5.4'],
        'status': 'complete-offline',
        'catalog': CAT,
        'snapshot': snapshot,
        'generation': meta['generation'],
        'build': p5k['build'],
        'exeSha256': EXE_SHA,
        'sources': sources,
        'p5_2_behaviorSelection': p5_2_behavior,
        'p5_3_effectBindings': p5_3_effect,
        'p5_4_selectorSeparation': {
            'totalAnims': len(ca_by_id),
            'sceneIds': ca_counts.get('sceneIds', 0),
            'actorRows': ca_counts.get('actorRows', 0),
            'nonSceneIds': ca_counts.get('otherIds', 0),
            'onlyLipsyncIds': only_lipsync,
            'withEventLinks': with_events,
            'nonSceneWithEventLinks': non_scene_with_events,
            'buckets': dict(sorted(buckets.items())),
            'bucketWithEvents': dict(sorted(bucket_with_events.items())),
            'lookupPatterns': dict(lookup_patterns.most_common()),
            'localOnMissPatterns': dict(local_patterns.most_common()),
            'dimensions': dimensions,
            'conflicts': conflicts,
            'caseReports': case_reports,
            'runtimeClaimsMade': False,
        },
        'limits': [
            'Offline static analysis only (stock PC 2.51). No live game launch, debugger, or save access.',
            'Clip labels and resource binding roles do not prove an effect or behavior fires at runtime.',
            'cover_action.csv remains separated from the cover-action record database path.',
            'P5.1 indexes 622 smart-object pairs and 3,952 event records; the 17,520 missing .anims files have no local provider. Frame rate, explicit clip tags, sync slots and raw event payload bytes remain undecoded.',
            'P5.2-P5.4 are complete within the offline scope. Remaining limits: full AI action/action-data/locomotion/equipment/combat-role/weighted-probability resolution, effect start/stop sound and per-target material links, a stored body-type selector field and runtime fallback precedence are unobserved offline. Live runtime confirmation belongs to P8.',
        ],
    }
    return doc


def render_html(doc):
    b = doc['p5_2_behaviorSelection']
    e = doc['p5_3_effectBindings']
    s = doc['p5_4_selectorSeparation']
    rows = []
    for x in e['items']:
        link = x.get('eventLink')
        note = 'Mixed review; verified in P5.5 vendor set'
        if x['verifiedInP55']:
            note = 'Mixed review; verified in P5.5 vendor set'
            if link:
                note = f"clip {link.get('clip')} sends {link.get('event')} {link.get('eventName')} -> {link.get('label')} -> {link.get('field')} / {link.get('descriptorId')}"
        else:
            note = 'Offline priority effect inventory; selecting event/sound/material not decoded'
        rows.append({
            'package': 'P5.3 · effect',
            'category': x['category'],
            'key': x['key'],
            'review': x['review'],
            'path': x['path'] or '—',
            'roles': ', '.join(x['roles']) or 'kerenzikov-vendor-control (P5.5)',
            'note': note,
        })
    for x in b['items']:
        cls_meta = x.get('classification') or {}
        rows.append({
            'package': 'P5.2 · behavior',
            'category': x['category'],
            'key': x['key'],
            'review': x['review'],
            'path': x['path'] or '—',
            'roles': ', '.join(x['roles']) or 'separate-from-cover-db',
            'note': (
                'Kept separate from cover DB' if x['coverRecordPathSeparate']
                else f"{x.get('kind')} host; owner {cls_meta.get('owner') or 'not recorded'}"
            ),
        })
    for bucket, count in s['buckets'].items():
        ev = s['bucketWithEvents'].get(bucket, 0)
        rows.append({
            'package': 'P5.4 · selector',
            'category': bucket,
            'key': f'{count:,} IDs',
            'review': 'offline',
            'path': f'{ev:,} event-linked',
            'roles': 'selector-bucket',
            'note': 'Disjoint bucket covering missing .anims IDs',
        })
    for dimension, data in s['dimensions'].items():
        if dimension == 'facialAnimation':
            info = f"{len(data.get('rows') or [])} rows, {data.get('noPeerEntries')} no-peer entries"
        elif dimension == 'voiceSelection':
            info = f"{data.get('counts', {}).get('mapEntries', 0):,} map entries"
        elif dimension == 'lipsyncSelection':
            info = f"{data.get('totals', {}).get('withTwin', 0):,} with twin"
        elif dimension == 'bodyType':
            info = f"explicit field: {data.get('explicitBodyTypeField')}"
        else:
            info = 'static selector records'
        rows.append({
            'package': 'P5.4 · dimension',
            'category': dimension,
            'key': dimension,
            'review': 'offline',
            'path': info,
            'roles': 'independent selector dimension',
            'note': data.get('note') or 'Separate dimension; runtime fallback is not assumed.',
        })
    for conflict in s['conflicts']:
        rows.append({
            'package': 'P5.4 · conflict',
            'category': conflict['kind'],
            'key': conflict['id'],
            'review': f"count {conflict.get('count')}",
            'path': 'fallbackAssumed: false',
            'roles': 'conflict',
            'note': conflict['summary'],
        })
    for case in s['caseReports']:
        rows.append({
            'package': 'P5.4 · case',
            'category': case['id'],
            'key': case['title'],
            'review': 'offline-uncertainty',
            'path': '; '.join(case['related'][:2]),
            'roles': 'observed / unresolved',
            'note': ' '.join(case['observed'][:2]) + ' Unresolved: ' + ' '.join(case['unresolved'][:1]),
        })

    cards = [
        ('P5.2 Behavior/Host', str(b['totalResources'])),
        ('Workspot / Rig / Beh / CSV', f"{b['byKind'].get('workspot', 0)} / {b['byKind'].get('rig', 0)} / {b['byKind'].get('behavior', 0)} / {b['byKind'].get('csv', 0)}"),
        ('P5.3 Missing .effect', str(e['totalEffects'])),
        ('Priority / Kerenzikov mixed', f"{e['nonKerenzikovPriorityCount']} / {e['kerenzikovVerifiedCount']}"),
        ('P5.4 Anims Separated', f"{s['totalAnims']:,}"),
        ('Case Reports / Conflicts', f"{len(s['caseReports'])} / {len(s['conflicts'])}"),
    ]
    return render_trace_page(
        title='Phase 5 · Behavior, Effects, Selectors & Case Uncertainty',
        kicker='EDGEdb · Phase 5 (P5.2–P5.4) · Stock PC 2.51 Scoped Offline',
        heading='P5.2 Behavior Selection, P5.3 Effect Bindings & P5.4 Selector Separation',
        summary=(
            'Scoped offline Phase 5 analysis: missing behavior/workspot/rig/csv hosts (53), missing .effect IDs (23) '
            'with nine Kerenzikov event links, disjoint selector buckets and independent selector dimensions across all '
            '17,520 missing .anims, plus conflict rows and eight per-case uncertainty reports. P5.2–P5.4 are complete within the offline scope.'
        ),
        cards=cards,
        scope=(
            'Offline only. No runtime claims made. P5.1 motion/event index is in P5Motion.html. Snapshot '
            + doc['snapshot'][:12] + '…'
        ),
        rows=rows,
        columns=[
            ('package', 'Package'),
            ('category', 'Category'),
            ('key', 'Key / Count'),
            ('review', 'Review'),
            ('path', 'Path / Events'),
            ('roles', 'Binding Roles'),
            ('note', 'Note'),
        ],
        filter_key='package',
        filter_label='Package',
        links=[
            ('P5 motion and event reader', 'P5Motion.html'),
            ('Phase 5 exit report', '../docs/P5_EXIT.md'),
            ('Animation semantics reader', 'AnimationSemantics.html'),
        ],
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check', action='store_true')
    args = p.parse_args()
    doc = build()
    blob = (json.dumps(doc, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    html = render_html(doc).encode('utf-8')
    if args.check:
        need(OUT.is_file() and OUT.read_bytes() == blob, 'Rebuild ' + OUT.name)
        need(PAGE.is_file() and PAGE.read_bytes() == html, 'Rebuild ' + PAGE.name)
        print(json.dumps({
            'ok': True,
            'p5_2_total': doc['p5_2_behaviorSelection']['totalResources'],
            'p5_3_total': doc['p5_3_effectBindings']['totalEffects'],
            'p5_4_total': doc['p5_4_selectorSeparation']['totalAnims'],
            'cases': len(doc['p5_4_selectorSeparation']['caseReports']),
        }))
        return
    OUT.write_bytes(blob)
    PAGE.write_bytes(html)
    print(json.dumps({
        'wrote': [str(OUT), str(PAGE)],
        'p5_2_total': doc['p5_2_behaviorSelection']['totalResources'],
        'p5_3_total': doc['p5_3_effectBindings']['totalEffects'],
        'p5_4_total': doc['p5_4_selectorSeparation']['totalAnims'],
        'cases': len(doc['p5_4_selectorSeparation']['caseReports']),
    }))


if __name__ == '__main__':
    main()
