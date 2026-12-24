"""Build and check the full decoded census of all existing scene-referenced .anims sets.

Reads stock251 catalog SQLite, .local/p6/scenes.sqlite and the pinned structure shards
strictly read-only. Decodes every existing animset referenced by a scene (all 3,509 sets
referenced by named scenes), including all animation entries, durations and event records,
plus the 8 scene edge rows from 2 unnamed scene copies. Writes planning/p51-animset-census.json
and docs/P51_ANIMSET_CENSUS.md.
"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.animset_population import chunks as _chunks, scan_scene_anims  # noqa: E402
from edgedb.storage import HOME, current, open_readonly  # noqa: E402
from edgedb.structures import Objects  # noqa: E402

PLAN = ROOT / 'planning'
OUT_JSON = PLAN / 'p51-animset-census.json'
OUT_MD = ROOT / 'docs' / 'P51_ANIMSET_CENSUS.md'
SCENES_DB = HOME / 'p6' / 'scenes.sqlite'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def _scalar(fields, name):
    row = fields.get(name)
    if row is None:
        return None
    value = row[5]
    if value is None:
        return None
    return str(value)


def compute():
    start = time.monotonic()
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    folder = HOME / 'structures' / gen
    dbfile = current(HOME, CAT)

    with closing(open_readonly(SCENES_DB)) as sdb, closing(open_readonly(dbfile)) as db, \
            closing(open_readonly(folder / 'index.sqlite')) as idx:
        scene_rows = list(sdb.execute(
            'SELECT k, sid, ordinal, path, caller_count FROM scenes ORDER BY k, sid, ordinal'))
        scene_paths = {}
        caller_by_row = {}
        for row in scene_rows:
            scene_paths.setdefault(row['k'], row['path'])
            caller_by_row[(row['k'], row['sid'], row['ordinal'])] = row['caller_count']

        scan = scan_scene_anims(sdb, db)
        names = scan['names']
        scene_ref_rows = scan['namedEdges']
        scene_targets = scan['namedTargets']
        existing = sorted(scan['existing'])
        missing = sorted(scan['missing'])
        existing_set = set(existing)
        missing_set = set(missing)
        named_existing_edges = [row for row in scene_ref_rows if row[1] in existing_set]
        missing_edges = [row for row in scene_ref_rows if row[1] in missing_set]

        # All scene copies (including the 2 unnamed rows) are in the decoded join edges and absent accounting.
        all_scene_ref_rows = scan['allEdges']
        all_scene_targets = scan['allTargets']
        all_missing = scan['allMissing']
        unnamed_only_keys = scan['unnamedOnlyMissing']
        unnamed_only_refs = defaultdict(list)
        unnamed_only_set = set(unnamed_only_keys)
        for row in all_scene_ref_rows:
            if row[1] in unnamed_only_set:
                unnamed_only_refs[row[1]].append(row)
        unnamed_scene_only_missing = [
            {
                'key': k,
                'name': names.get(k),
                'sceneKeys': sorted({row[0] for row in unnamed_only_refs[k]}),
                'edgeRows': len(unnamed_only_refs[k]),
            }
            for k in unnamed_only_keys
        ]
        existing_edges = [row for row in all_scene_ref_rows if row[1] in existing_set]
        scenes_to_existing = {row[0] for row in existing_edges}
        named_scenes_to_existing = {row[0] for row in named_existing_edges}
        scenes_with_callers = {
            row[0] for row in existing_edges
            if (caller_by_row.get((row[0], row[2], row[3])) or 0) > 0
        }
        scene_set_pairs = {(row[0], row[1]) for row in existing_edges}
        named_scene_set_pairs = {(row[0], row[1]) for row in named_existing_edges}
        scenes_per_set = Counter(row[1] for row in scene_set_pairs)
        edges_per_set = Counter(row[1] for row in existing_edges)

        population = {
            'namedScenes': len(scan['namedSceneKeys']),
            'unnamedScenes': len(scan['unnamedSceneKeys']),
            'scenesReferencingAnims': len({row[0] for row in scene_ref_rows}),
            'scenesReferencingMissingAnims': len({row[0] for row in missing_edges}),
            'sceneReferencedAnimsKeys': len(scene_targets),
            'sceneReferencedExistingSets': len(existing),
            'sceneReferencedMissingAnims': len(missing),
            'distinctScenesReferencingExistingSets': len(named_scenes_to_existing),
            'scenesWithQuestCallersReferencingExistingSets': len(scenes_with_callers),
            'sceneEdgeRowsToExistingSets': len(named_existing_edges),
            'distinctSceneSetRefsToExistingSets': len(named_scene_set_pairs),
            'allSceneEdgeRowsToExistingSets': len(existing_edges),
            'unnamedSceneEdgeRowsToExistingSets': len(existing_edges) - len(named_existing_edges),
            'allDistinctScenesReferencingExistingSets': len(scenes_to_existing),
            'allDistinctSceneSetRefsToExistingSets': len(scene_set_pairs),
            'allSceneReferencedAnimsKeys': len(all_scene_targets),
            'allSceneReferencedExistingSets': len(scan['allExisting']),
            'allSceneReferencedMissingAnims': len(all_missing),
            'unnamedSceneOnlyMissingAnims': len(unnamed_only_keys),
        }

        # Provider copy per existing set.
        provider_copy = {}
        for chunk in _chunks(existing):
            marks = ','.join('?' * len(chunk))
            for row in db.execute(
                    f'SELECT k, sid, ordinal FROM providers WHERE k IN ({marks}) ORDER BY k, sid, ordinal',
                    tuple(chunk)):
                provider_copy.setdefault(row['k'], []).append((row['sid'], row['ordinal']))

        # Incoming edge rows from the whole graph into the existing population, by source root class.
        source_sha_counts = Counter()
        for chunk in _chunks(existing):
            marks = ','.join('?' * len(chunk))
            for row in db.execute(
                    f'''SELECT i.sha AS sha, COUNT(*) AS n
                        FROM edges e JOIN inspections i
                          ON i.sid=e.sid AND i.ordinal=e.ordinal AND i.k=e.src
                        WHERE e.dst IN ({marks}) GROUP BY i.sha''', tuple(chunk)):
                source_sha_counts[row['sha']] += row['n']
        root_by_sha = {}
        for chunk in _chunks(source_sha_counts.keys(), 400):
            marks = ','.join('?' * len(chunk))
            for row in idx.execute(
                    f'SELECT sha, root FROM records WHERE sha IN ({marks})', tuple(chunk)):
                root_by_sha[row['sha']] = row['root']
        need(set(root_by_sha) == set(source_sha_counts),
             'Missing structure root for an incoming host copy')
        host_classes = Counter()
        for sha, n in source_sha_counts.items():
            host_classes[root_by_sha[sha]] += n

        sets_out = []
        pairs_out = []
        event_types = Counter()
        event_names = Counter()
        event_scalar_fields = Counter()
        event_field_rows = Counter()
        sets_with_events = 0
        sets_with_rig = 0
        pairs_with_events = 0
        animation_entries = 0
        duplicate_names = 0
        events_total = 0
        events_start = 0
        events_duration = 0
        events_named = 0
        durations_present = 0
        next_pair = 0

        for number, key in enumerate(existing, 1):
            copies = provider_copy.get(key) or []
            need(copies, f'No provider for existing set {key}')
            decoded = []
            for sid, ordinal in copies:
                insp = db.execute(
                    'SELECT sha, status, kind FROM inspections WHERE sid=? AND ordinal=?',
                    (sid, ordinal)).fetchone()
                if insp is not None and insp['status'] == 'decoded':
                    decoded.append((sid, ordinal, insp['sha']))
            need(decoded, f'Existing set {key} has no decoded provider copy')
            need(len({d[2] for d in decoded}) == 1,
                 f'Existing set {key} has multiple decoded layouts: {sorted({d[2] for d in decoded})}')
            sid, ordinal, sha = decoded[0]
            o = Objects(folder, idx, {'sha': sha})
            need(o.objects and o.objects[0][0] == 'animAnimSet',
                 f'{key} decoded root is not animAnimSet')

            handles = defaultdict(dict)
            handle_offsets = {}
            for dest, owner, path, at in o.handles:
                handles[owner][path] = dest
                handle_offsets[owner, path] = at

            root_fields = {row[0]: row for row in o.fields(0)}
            rig_key = None
            rig_slot = None
            rig_row = root_fields.get('rig')
            if rig_row is not None and rig_row[4] == 'import':
                rig_slot = rig_row[6]
                hit = db.execute(
                    "SELECT dst FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h' AND pos=? LIMIT 1",
                    (key, sid, ordinal, rig_slot)).fetchone()
                if hit is not None:
                    rig_key = hit[0]
            if rig_key:
                sets_with_rig += 1

            entry_paths = sorted(
                (p for p in handles.get(0, {}) if p.startswith('animations[')),
                key=lambda p: int(p[len('animations['):-1]))
            by_name = defaultdict(list)
            for pos_index, path in enumerate(entry_paths):
                entry = handles[0][path]
                entry_handles = handles.get(entry, {})
                anim = entry_handles.get('animation')
                need(anim is not None, f'{key} {path} missing animation handle')
                need(o.objects[anim][0] == 'animAnimation',
                     f'{key} {path} animation handle points to {o.objects[anim][0]}')
                anim_fields = {row[0]: row for row in o.fields(anim)}
                anim_name = _scalar(anim_fields, 'name')
                need(anim_name, f'{key} {path} missing animation name')
                duration = _scalar(anim_fields, 'duration')
                if duration is not None:
                    durations_present += 1
                events = []
                ev_container = entry_handles.get('events')
                if ev_container is not None:
                    ev_paths = sorted(
                        (p for p in handles.get(ev_container, {}) if p.startswith('events[')),
                        key=lambda p: int(p[len('events['):-1]))
                    for ev_index, ev_path in enumerate(ev_paths):
                        ev_chunk = handles[ev_container][ev_path]
                        ev_chunk_offset = handle_offsets[(ev_container, ev_path)]
                        etype = o.objects[ev_chunk][0]
                        ev_fields = {row[0]: row for row in o.fields(ev_chunk)}
                        for fname, frow in ev_fields.items():
                            if frow[4] == 'scalar':
                                event_scalar_fields[fname] += 1
                                event_field_rows[(etype, fname)] += 1
                        pname = _scalar(ev_fields, 'eventName')
                        start_frame = _scalar(ev_fields, 'startFrame')
                        duration_frames = _scalar(ev_fields, 'durationInFrames')
                        if duration_frames is None:
                            duration_frames = _scalar(ev_fields, 'durationFrames')
                        events.append({
                            'index': ev_index,
                            'type': etype,
                            'name': pname,
                            'startFrame': start_frame,
                            'durationFrames': duration_frames,
                            'chunk': ev_chunk,
                            'offset': ev_chunk_offset,
                        })
                by_name[anim_name].append({
                    'entryPath': path,
                    'duration': duration,
                    'events': events,
                })
                animation_entries += 1

            set_pairs = 0
            set_events = 0
            set_start = 0
            set_duration = 0
            for anim_name in sorted(by_name):
                entry_group = by_name[anim_name]
                if len(entry_group) > 1:
                    duplicate_names += 1
                events = []
                event_offset = 0
                for entry in entry_group:
                    for ev in entry['events']:
                        copy = dict(ev)
                        copy['index'] = event_offset
                        event_offset += 1
                        events.append(copy)
                duration = next((e['duration'] for e in entry_group if e['duration'] is not None), None)
                pair_events = len(events)
                pair_start = sum(1 for ev in events if ev['startFrame'] is not None)
                pair_duration = sum(1 for ev in events if ev['durationFrames'] is not None)
                pair_named = sum(1 for ev in events if ev['name'] is not None)
                events_total += pair_events
                events_start += pair_start
                events_duration += pair_duration
                events_named += pair_named
                for ev in events:
                    event_types[ev['type']] += 1
                    if ev['name'] is not None:
                        event_names[ev['name']] += 1
                if pair_events:
                    pairs_with_events += 1
                set_pairs += 1
                set_events += pair_events
                set_start += pair_start
                set_duration += pair_duration
                pairs_out.append({
                    'pair': next_pair,
                    'animation': anim_name,
                    'animsetKey': key,
                    'animsetName': names.get(key),
                    'duration': duration,
                    'entryCount': len(entry_group),
                    'eventCount': pair_events,
                    'events': events,
                })
                next_pair += 1

            edge_count = edges_per_set.get(key, 0)
            scene_count = scenes_per_set.get(key, 0)
            if set_events:
                sets_with_events += 1
            sets_out.append({
                'key': key,
                'name': names.get(key),
                'sha': sha,
                'providerSid': sid,
                'providerOrdinal': ordinal,
                'rigKey': rig_key,
                'rigName': names.get(rig_key) if rig_key else None,
                'animationEntries': sum(len(v) for v in by_name.values()),
                'pairCount': set_pairs,
                'eventCount': set_events,
                'eventsWithStartFrame': set_start,
                'eventsWithDurationFrames': set_duration,
                'sceneEdgeCount': edge_count,
                'sceneCount': scene_count,
            })
            if number % 500 == 0 or number == len(existing):
                print(f'decoded {number}/{len(existing)} sets, {animation_entries} entries, {events_total} events, '
                      f'{round(time.monotonic() - start, 1)}s', flush=True)

        # Scene edges output, sorted deterministically.
        sets_by_key = {row['key']: row for row in sets_out}
        edges_out = []
        for src, dst, sid, ordinal, pos, label in existing_edges:
            aset = sets_by_key[dst]
            edges_out.append({
                'sceneKey': src,
                'scenePath': scene_paths.get(src),
                'sceneSid': sid,
                'sceneOrdinal': ordinal,
                'edgePos': pos,
                'edgeLabel': label,
                'callerCount': caller_by_row.get((src, sid, ordinal), 0),
                'animsetKey': dst,
                'animsetName': aset['name'],
                'pairCount': aset['pairCount'],
                'eventCount': aset['eventCount'],
            })
        edges_out.sort(key=lambda e: (
            e['animsetKey'], e['sceneKey'], e['sceneSid'], e['sceneOrdinal'],
            e['edgePos'], e['edgeLabel'] or ''))

        event_types_sorted = dict(sorted(event_types.items(), key=lambda kv: (-kv[1], kv[0])))
        event_names_sorted = dict(sorted(event_names.items(), key=lambda kv: (-kv[1], kv[0])))
        counts = {
            'sets': len(sets_out),
            'animationEntries': animation_entries,
            'distinctPairs': len(pairs_out),
            'duplicateAnimationNamePairs': duplicate_names,
            'pairsWithEvents': pairs_with_events,
            'setsWithEvents': sets_with_events,
            'setsWithRig': sets_with_rig,
            'events': events_total,
            'eventsWithStartFrame': events_start,
            'eventsWithDurationFrames': events_duration,
            'eventsWithName': events_named,
            'durationsPresent': durations_present,
            'distinctEventTypes': len(event_types_sorted),
            'distinctEventNames': len(event_names_sorted),
            'namedSceneEdgeRows': len(named_existing_edges),
            'unnamedSceneEdgeRows': len(edges_out) - len(named_existing_edges),
            'sceneEdgeRows': len(edges_out),
            'distinctSceneSetRefs': len(scene_set_pairs),
            'distinctScenes': len(scenes_to_existing),
            'scenesWithQuestCallers': len(scenes_with_callers),
            'incomingHostEdgeRows': sum(host_classes.values()),
        }

    report = {
        'schema': 'edgedb.p51-animset-census.1',
        'phase': 'P5',
        'package': 'P5.1',
        'status': 'decoded-full-census',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'runtimeClaimsMade': False,
        'scope': (
            'All existing .anims sets that scene copies reference in stock PC 2.51 (all 3,509 sets referenced by named '
            'scenes): every provider-decoded animAnimSet, every animation entry, duration and event record, joined to '
            'all scene import edges that reference each set. Sets without a stock provider are recorded as absent '
            'negative evidence outside this decoded census (17,320 scene-referenced keys across all scene copies: '
            '17,315 named-scene + 5 unnamed-scene-only).'
        ),
        'units': {
            'duration': 'raw serialized animation duration value (seconds as serialized)',
            'startFrame': 'raw serialized Uint32 startFrame value',
            'durationFrames': 'raw serialized durationInFrames value where present',
            'events': 'decoded animEventsContainer event objects linked from each animAnimSetEntry',
        },
        'population': population,
        'counts': counts,
        'eventTypes': event_types_sorted,
        'eventNames': event_names_sorted,
        'eventScalarFields': dict(sorted(event_scalar_fields.items())),
        'eventFieldRows': [
            [etype, fname, n] for (etype, fname), n in
            sorted(event_field_rows.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))
        ],
        'incomingHostRootClasses': dict(sorted(host_classes.items(), key=lambda kv: (-kv[1], kv[0]))),
        'sets': sets_out,
        'pairs': pairs_out,
        'edges': edges_out,
        'unnamedSceneOnlyMissing': unnamed_scene_only_missing,
        'limits': [
            'Offline static decode only. No live game launch, debugger, save access or playback claim.',
            'A stored animation entry or event record does not prove runtime selection, delivery or playback.',
            '17,320 scene-referenced .anims keys across all scene copies (17,315 named-scene + 5 unnamed-scene-only) have no stock provider and remain absent negative evidence (docs/P51_CLOSURE.md).',
            'Frame rate, explicit clip tags, sync slots and raw event payload bytes are not decoded.',
            'Decoded event fields keep raw scalar values; unknown or class-specific fields stay visible in eventFieldRows.',
        ],
    }
    return report


def render_markdown(report):
    p = report['population']
    c = report['counts']
    sets = report['sets']
    lines = [
        '# P5.1 — Full decoded scene-referenced animset census (Offline)',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`).",
        '- Decodes every existing animset referenced by a scene (all 3,509 sets referenced by named scenes): animation entries, raw durations and linked event records, plus all 43,801 scene import edge rows that reference each set (43,793 from named scenes and 8 from 2 unnamed scene copies).',
        f"- Runtime claims: `{str(report['runtimeClaimsMade']).lower()}`. Offline static evidence only.",
        '',
        '## Population',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Named scenes | {p['namedScenes']:,} |",
        f"| Named-scene-referenced `.anims` keys | {p['sceneReferencedAnimsKeys']:,} |",
        f"| Existing decoded sets | {p['sceneReferencedExistingSets']:,} |",
        f"| Absent in stock — named scenes (negative evidence) | {p['sceneReferencedMissingAnims']:,} |",
        f"| All scene keys (named + {p['unnamedScenes']} unnamed) `.anims` keys | {p['allSceneReferencedAnimsKeys']:,} |",
        f"| …existing in stock | {p['allSceneReferencedExistingSets']:,} |",
        f"| …absent in stock (negative evidence) | {p['allSceneReferencedMissingAnims']:,} |",
        f"| …referenced only by unnamed scene copies (all absent) | {p['unnamedSceneOnlyMissingAnims']:,} |",
        f"| Scene → existing-set edge rows (all scene copies) | {c['sceneEdgeRows']:,} |",
        f"| …from named scenes (excludes {c['unnamedSceneEdgeRows']} rows from unnamed scene copies) | {c['namedSceneEdgeRows']:,} |",
        f"| Distinct (scene, set) references (all scene copies) | {c['distinctSceneSetRefs']:,} |",
        f"| Distinct scenes referencing existing sets | {c['distinctScenes']:,} |",
        f"| Scenes with quest callers | {c['scenesWithQuestCallers']:,} |",
        '',
        '## Decoded content',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Sets decoded | {c['sets']:,} |",
        f"| Animation entries | {c['animationEntries']:,} |",
        f"| Distinct (set, animation) pairs | {c['distinctPairs']:,} |",
        f"| Pairs with events | {c['pairsWithEvents']:,} |",
        f"| Sets with events | {c['setsWithEvents']:,} |",
        f"| Event records | {c['events']:,} |",
        f"| Events with startFrame | {c['eventsWithStartFrame']:,} |",
        f"| Events with durationInFrames | {c['eventsWithDurationFrames']:,} |",
        f"| Events with eventName | {c['eventsWithName']:,} |",
        f"| Distinct event types | {c['distinctEventTypes']:,} |",
        f"| Distinct event names | {c['distinctEventNames']:,} |",
        f"| Sets with a rig import | {c['setsWithRig']:,} |",
        '',
        '## Event types',
        '',
        '| Event type | Count |',
        '| --- | ---: |',
    ]
    for et, n in report['eventTypes'].items():
        lines.append(f'| `{et}` | {n:,} |')
    lines += [
        '',
        '## Incoming host root classes (whole graph)',
        '',
        '| Root class | Edge rows |',
        '| --- | ---: |',
    ]
    for k, n in report['incomingHostRootClasses'].items():
        lines.append(f'| `{k}` | {n:,} |')
    lines += [
        '',
        '## Top referenced existing sets',
        '',
        '| Animset | Scenes | Edge rows | Pairs | Events |',
        '| --- | ---: | ---: | ---: | ---: |',
    ]
    for row in sorted(sets, key=lambda r: (-r['sceneCount'], r['name'] or '', r['key']))[:30]:
        lines.append(
            f"| `{row['name']}` | {row['sceneCount']:,} | {row['sceneEdgeCount']:,} | "
            f"{row['pairCount']:,} | {row['eventCount']:,} |")
    lines += [
        '',
        '## Coverage',
        '',
        f"- All {c['sets']:,} existing scene-referenced animsets decoded; every set has at least one scene import edge.",
        f"- All {c['animationEntries']:,} animation entries decoded ({c['distinctPairs']:,} distinct set/name pairs; "
        f"{c['duplicateAnimationNamePairs']} set/name pair repeats a name within its set).",
        f"- All {c['events']:,} linked event records decoded; per-pair timelines and raw values are in `planning/p51-animset-census.json`.",
        '',
        '## Limits',
        '',
    ]
    for lim in report['limits']:
        lines.append(f'- {lim}')
    lines.append('')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description='Build or check the full decoded P5.1 scene-referenced animset census.')
    ap.add_argument('--check', action='store_true', help='Recompute and compare JSON and markdown byte for byte.')
    args = ap.parse_args()
    report = compute()
    raw_json = (json.dumps(report, separators=(',', ':'), ensure_ascii=False) + '\n').encode('utf-8')
    raw_md = render_markdown(report).encode('utf-8')
    if args.check:
        need(OUT_JSON.exists(), f'Missing {OUT_JSON}')
        need(OUT_MD.exists(), f'Missing {OUT_MD}')
        need(OUT_JSON.read_bytes() == raw_json, f'{OUT_JSON} is out of date')
        need(OUT_MD.read_bytes() == raw_md, f'{OUT_MD} is out of date')
    else:
        OUT_JSON.write_bytes(raw_json)
        OUT_MD.write_bytes(raw_md)
    print(json.dumps({
        'ok': True,
        'sets': report['counts']['sets'],
        'pairs': report['counts']['distinctPairs'],
        'events': report['counts']['events'],
        'sceneEdges': report['counts']['sceneEdgeRows'],
    }))


if __name__ == '__main__':
    main()
