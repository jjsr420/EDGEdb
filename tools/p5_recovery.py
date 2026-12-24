"""Build and check the offline Phase 5 recovery report (P5.1-P5.4).

Reads stock PC 2.51 catalog SQLite, decoded CR2W structures, planning/p5-analysis.json
and planning/p5-motion-index.json in read-only mode. Writes planning/p5-recovery.json
and docs/P5_RECOVERY.md. Never launches the game or modifies stock files.
"""
import argparse
from collections import Counter, defaultdict, deque
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p5_recovery import (  # noqa: E402
    EXPECTED_ANIMGRAPH_COPIES,
    EXPECTED_ANIMGRAPH_DISTINCT_KEYS,
    EXPECTED_ANIMGRAPH_IMPORTS_TOTAL,
    EXPECTED_ANIMGRAPH_LAYOUTS,
    EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES,
    EXPECTED_ANIMGRAPH_REACHABLE_CLASSES,
    EXPECTED_ANIMGRAPH_WITH_IMPORT_COPIES,
    EXPECTED_ANIMGRAPH_ZERO_IMPORT_COPIES,
    EXPECTED_ANIMSET_TYPED_CLASSES,
    EXPECTED_ANIMSET_TYPED_PROPERTIES,
    EXPECTED_BEHAVIOR_EDGES,
    EXPECTED_BEHAVIOR_RESOURCES,
    EXPECTED_DIMENSIONS,
    EXPECTED_EFFECT_EDGES,
    EXPECTED_EFFECT_HOSTS,
    EXPECTED_EFFECT_TARGETS,
    EXPECTED_SMART_ANIMSETS,
    EXPECTED_SMART_PAIRS,
    derive_fps,
    render_markdown,
    summarize_dimension_resolution,
)
from edgedb.storage import HOME, current, open_readonly  # noqa: E402
from edgedb.structures import Objects  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p5-recovery.json'
DOC = ROOT / 'docs' / 'P5_RECOVERY.md'
TYPES_DB = ROOT / '.local' / 'types' / 'types.sqlite'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def _sha256_file(path):
    return sha256(path.read_bytes()).hexdigest()


def animgraph_schema_proof():
    """Query the local type schema read-only and prove animAnimGraph has no animset path."""
    need(TYPES_DB.is_file(), 'Missing ' + str(TYPES_DB))
    with closing(sqlite3.connect(f'file:{TYPES_DB}?mode=ro', uri=True)) as db:
        types = {row[0]: row[1] for row in db.execute('SELECT name, parent FROM type_defs')}
        props = defaultdict(list)
        for owner, name, typ, target in db.execute(
            'SELECT owner, name, type, target FROM properties ORDER BY owner, ordinal'
        ):
            props[owner].append((name, typ, target))
        animset_rows = db.execute(
            "SELECT owner FROM properties WHERE target='animAnimSet' OR type LIKE '%:animAnimSet' "
            "OR type LIKE '%:array:animAnimSet%'"
        ).fetchall()
    animset_classes = {row[0] for row in animset_rows}

    def base_targets(typ, target):
        outs = set()
        if target and target in types:
            outs.add(target)
        value = typ or ''
        for prefix in (
            'array:handle:', 'array:raRef:', 'array:rRef:', 'array:ptr:', 'handle:',
            'raRef:', 'rRef:', 'ptr:', 'script_ref:', 'array:',
        ):
            if value.startswith(prefix):
                value = value[len(prefix):]
        if value in types:
            outs.add(value)
        return outs

    def all_props(cls):
        out = []
        visited = set()
        while cls and cls in types and cls not in visited:
            visited.add(cls)
            out.extend(props.get(cls, []))
            cls = types.get(cls)
        return out

    reachable = {'animAnimGraph'}
    queue = deque(['animAnimGraph'])
    path_has_animset = False
    while queue:
        cls = queue.popleft()
        for _name, typ, target in all_props(cls):
            if target == 'animAnimSet' or (typ or '').endswith(':animAnimSet'):
                path_has_animset = True
            for base in base_targets(typ, target):
                if base not in reachable:
                    reachable.add(base)
                    queue.append(base)
    return {
        'source': '.local/types/types.sqlite',
        'animSetTypedProperties': len(animset_rows),
        'animSetTypedClasses': len(animset_classes),
        'animGraphReachableClasses': len(reachable),
        'animGraphReachableClassNames': sorted(reachable),
        'animGraphHasAnimSetProperty': 'animAnimGraph' in animset_classes,
        'propertyPathExists': path_has_animset,
        'note': (
            'Traversal: BFS from animAnimGraph over property target/base types (array:, handle:, raRef:, '
            'rRef:, ptr: and script_ref: prefixes stripped), including inherited properties via '
            'type_defs.parent. Live read-only schema query; no decoded graph output was inspected for '
            'hand-authored field aliasing.'
        ),
    }


def _collect_p5_3(db, ix, folder, analysis):
    items = [
        x for x in analysis['p5_3_effectBindings']['items']
        if x.get('review') == 'priority' and not x.get('verifiedInP55')
    ]
    need(len(items) == EXPECTED_EFFECT_TARGETS, f'Expected {EXPECTED_EFFECT_TARGETS} priority non-Kerenzikov effects, got {len(items)}')

    binding_classes = Counter()
    unique_hosts = set()
    targets = []
    total_edges = 0
    total_bindings = 0
    ent_with_compiled = 0
    ent_sound_fields = 0
    ent_material_fields = 0
    scene_audio_mix_nodes = 0
    game_effect_set_summary = None

    for x in items:
        key = x['key']
        prov = db.execute('SELECT count(*) FROM providers WHERE k=?', (key,)).fetchone()[0]
        need(prov == 0, f'Expected providers=0 for {key}, got {prov}')
        edges = db.execute(
            'SELECT src, sid, ordinal, pos, verb, location FROM edges WHERE dst=? ORDER BY sid, ordinal, pos',
            (key,),
        ).fetchall()
        total_edges += len(edges)
        host_rows = []
        for src, sid, ord_, pos, verb, loc in edges:
            unique_hosts.add((sid, ord_))
            insp = db.execute('SELECT sha, status FROM inspections WHERE sid=? AND ordinal=?', (sid, ord_)).fetchone()
            need(insp and insp['status'] == 'decoded', f'Host not decoded: sid={sid} ord={ord_}')
            nm = db.execute('SELECT name FROM names WHERE k=? LIMIT 1', (src,)).fetchone()
            o = Objects(folder, ix, {'sha': insp['sha']})
            root_cls = o.objects[0][0]
            bindings = []
            for ci, obj in enumerate(o.objects):
                cls = obj[0]
                matched = False
                fpath_hit = None
                off_hit = None
                flds = None
                for row in o.fields(ci):
                    if row[4] == 'import' and row[6] == pos:
                        matched = True
                        fpath_hit = row[0]
                        off_hit = row[2]
                        break
                if not matched:
                    continue
                total_bindings += 1
                binding_classes[cls] += 1
                entry = {'chunk': ci, 'class': cls, 'field': fpath_hit, 'offset': off_hit}
                if cls == 'entEffectDesc':
                    flds = list(o.fields(ci))
                    fnames = [r[0] for r in flds]
                    has_compiled = any(n.startswith('compiledEffectInfo') for n in fnames)
                    if has_compiled:
                        ent_with_compiled += 1
                    ruids = [r[5] for r in flds if r[0].endswith('.eventRUID')]
                    tags = [r[5] for r in flds if '.placementTags[' in r[0] and r[4] == 'scalar']
                    comps = [r[5] for r in flds if '.componentNames[' in r[0] and r[4] == 'scalar']
                    ent_sound_fields += sum(1 for n in fnames if 'sound' in n.lower() or 'audio' in n.lower())
                    ent_material_fields += sum(1 for n in fnames if 'material' in n.lower())
                    entry['hasCompiledEffectInfo'] = has_compiled
                    entry['eventRuidCount'] = len(ruids)
                    entry['placementTags'] = tags
                    entry['componentNames'] = comps
                elif cls == 'worldEffectNode':
                    fmap = {r[0]: r[5] for r in o.fields(ci)}
                    entry['debugName'] = fmap.get('debugName')
                    entry['sourcePrefabHash'] = fmap.get('sourcePrefabHash')
                elif cls == 'scnSceneResource':
                    entry['effectDefinitionField'] = fpath_hit
                    if (nm[0] if nm else '').endswith('scenes\\q110_08a_agent.scene'):
                        signposts = []
                        for sci, sobj in enumerate(o.objects):
                            if sobj[0] == 'questAudioMixNodeType':
                                vals = [r[5] for r in o.fields(sci) if r[0] == 'mixSignpost']
                                signposts.extend(vals)
                        scene_audio_mix_nodes = len(signposts)
                        entry['separateAudioMixSignposts'] = sorted(set(signposts))
                elif cls == 'gameEffectExecutor_VisualEffectAtInstigator':
                    if game_effect_set_summary is None:
                        c0 = {r[0]: r[5] for r in o.fields(0)}
                        game_effect_set_summary = {
                            'host': nm[0] if nm else src,
                            'tag': c0.get('effects[0].tag'),
                            'chunkClasses': [obj2[0] for obj2 in o.objects],
                        }
                bindings.append(entry)
            host_rows.append({
                'host': nm[0] if nm else src,
                'src': src,
                'sid': sid,
                'ordinal': ord_,
                'rootClass': root_cls,
                'importIndex': pos,
                'bindingCount': len(bindings),
                'bindings': bindings,
            })
        targets.append({
            'key': key,
            'path': x['path'],
            'category': x['category'],
            'providers': prov,
            'edgeCount': len(edges),
            'internalSoundAndMaterialStatus': 'absent-no-provider',
            'hosts': host_rows,
        })

    need(total_edges == EXPECTED_EFFECT_EDGES, f'Expected {EXPECTED_EFFECT_EDGES} effect edges, got {total_edges}')
    need(len(unique_hosts) == EXPECTED_EFFECT_HOSTS, f'Expected {EXPECTED_EFFECT_HOSTS} unique effect hosts, got {len(unique_hosts)}')
    need(ent_sound_fields == 0 and ent_material_fields == 0, 'Unexpected sound/material fields on entEffectDesc')

    return {
        'targetCount': len(targets),
        'providersTotal': 0,
        'edgeCount': total_edges,
        'uniqueHostCount': len(unique_hosts),
        'bindingChunkCount': total_bindings,
        'bindingClasses': dict(sorted(binding_classes.items())),
        'entEffectDescWithCompiledInfo': ent_with_compiled,
        'entEffectDescSoundFieldCount': ent_sound_fields,
        'entEffectDescMaterialFieldCount': ent_material_fields,
        'gameEffectSetSummary': game_effect_set_summary,
        'sceneAudioMixSignpostCount': scene_audio_mix_nodes,
        'internalEffectTracksStatus': 'absent-no-provider',
        'targets': targets,
    }


def _collect_p5_1(db, ix, folder, motion):
    pairs = motion['pairs']
    need(len(pairs) == EXPECTED_SMART_PAIRS, f'Expected {EXPECTED_SMART_PAIRS} smart-object pairs, got {len(pairs)}')
    pair_entries = {(se['sid'], se['ordinal'], se['chunk']) for p in pairs for se in p['sourceEntries']}
    srcs = sorted({(se['sid'], se['ordinal']) for p in pairs for se in p['sourceEntries']})
    need(len(srcs) == EXPECTED_SMART_ANIMSETS, f'Expected {EXPECTED_SMART_ANIMSETS} animsets, got {len(srcs)}')

    fps_counts = Counter()
    tag_counts = Counter()
    buffer_classes = Counter()
    event_payload_fields = {}
    sync_chunk_count = 0
    pairs_with_fps = 0
    pairs_with_tags = 0
    checked_pairs = 0

    for sid, ord_ in srcs:
        insp = db.execute('SELECT sha, status FROM inspections WHERE sid=? AND ordinal=?', (sid, ord_)).fetchone()
        need(insp and insp['status'] == 'decoded', f'Animset not decoded: sid={sid} ord={ord_}')
        o = Objects(folder, ix, {'sha': insp['sha']})
        by_owner = {}
        for t, ow, hp, _ha in o.handles:
            by_owner.setdefault(ow, []).append((t, hp))
        for ci, obj in enumerate(o.objects):
            cls = obj[0]
            if 'sync' in cls.lower():
                sync_chunk_count += 1
            if (sid, ord_, ci) in pair_entries and cls == 'animAnimation':
                checked_pairs += 1
                flds = list(o.fields(ci))
                fmap = {r[0]: (r[4], r[5]) for r in flds}
                tvals = [r[5] for r in flds if r[0].startswith('tags.tags[') and r[4] == 'scalar']
                if tvals:
                    pairs_with_tags += 1
                    for tv in tvals:
                        tag_counts[tv] += 1
                buf_chunk = next((t for t, hp in by_owner.get(ci, []) if hp == 'animBuffer'), None)
                if buf_chunk is not None:
                    buffer_classes[o.objects[buf_chunk][0]] += 1
                    bflds = {r[0]: r[5] for r in o.fields(buf_chunk)}
                    dur = bflds.get('duration') or (fmap['duration'][1] if 'duration' in fmap else None)
                    fps = derive_fps(bflds.get('numFrames'), dur)
                    if fps is not None:
                        pairs_with_fps += 1
                        fps_counts[f'{fps:.1f}'] += 1
            if cls.startswith('animAnimEvent_'):
                s = event_payload_fields.setdefault(cls, Counter())
                for r in o.fields(ci):
                    if r[4] == 'scalar' and r[0] not in ('eventName', 'startFrame', 'durationInFrames'):
                        s[r[0]] += 1

    need(checked_pairs == EXPECTED_SMART_PAIRS, f'Expected {EXPECTED_SMART_PAIRS} checked animAnimation chunks, got {checked_pairs}')
    set_keys = sorted({p['set'] for p in pairs})
    host_roots = Counter()
    total_incoming = 0
    for sk in set_keys:
        for _src, hsid, hord, _hpos in db.execute('SELECT src, sid, ordinal, pos FROM edges WHERE dst=?', (sk,)):
            total_incoming += 1
            hinsp = db.execute('SELECT sha, status FROM inspections WHERE sid=? AND ordinal=?', (hsid, hord)).fetchone()
            if hinsp and hinsp['status'] == 'decoded':
                hrec = ix.execute('SELECT root FROM records WHERE sha=?', (hinsp['sha'],)).fetchone()
                host_roots[hrec['root'] if hrec else 'unknown'] += 1
            else:
                host_roots['undecoded'] += 1

    animgraph_shas = [
        r[0] for r in ix.execute("SELECT sha FROM records WHERE root='animAnimGraph'")
    ]
    graph_copies = 0
    graph_zero = 0
    graph_nonzero = 0
    graph_imports = 0
    graph_keys = set()
    if animgraph_shas:
        marks = ','.join('?' * len(animgraph_shas))
        for row in db.execute(
            f"SELECT k, imports FROM inspections WHERE status='decoded' AND sha IN ({marks})",
            tuple(animgraph_shas),
        ):
            graph_copies += 1
            graph_keys.add(row['k'])
            imports = int(row['imports'] or 0)
            if imports == 0:
                graph_zero += 1
            else:
                graph_nonzero += 1
                graph_imports += imports
    need(len(animgraph_shas) == EXPECTED_ANIMGRAPH_LAYOUTS,
         f'Expected {EXPECTED_ANIMGRAPH_LAYOUTS} animAnimGraph layouts, got {len(animgraph_shas)}')
    need(graph_copies == EXPECTED_ANIMGRAPH_COPIES,
         f'Expected {EXPECTED_ANIMGRAPH_COPIES} decoded animAnimGraph copies, got {graph_copies}')
    need(len(graph_keys) == EXPECTED_ANIMGRAPH_DISTINCT_KEYS,
         f'Expected {EXPECTED_ANIMGRAPH_DISTINCT_KEYS} distinct animAnimGraph keys, got {len(graph_keys)}')
    need(graph_zero == EXPECTED_ANIMGRAPH_ZERO_IMPORT_COPIES and graph_nonzero == EXPECTED_ANIMGRAPH_WITH_IMPORT_COPIES
         and graph_imports == EXPECTED_ANIMGRAPH_IMPORTS_TOTAL,
         'animAnimGraph import evidence changed')
    schema_proof = animgraph_schema_proof()
    need(
        schema_proof['animSetTypedProperties'] == EXPECTED_ANIMSET_TYPED_PROPERTIES
        and schema_proof['animSetTypedClasses'] == EXPECTED_ANIMSET_TYPED_CLASSES
        and schema_proof['animGraphReachableClasses'] == EXPECTED_ANIMGRAPH_REACHABLE_CLASSES
        and schema_proof['animGraphReachableClassNames'] == list(EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES)
        and schema_proof['animGraphHasAnimSetProperty'] is False
        and schema_proof['propertyPathExists'] is False,
        'animAnimGraph schema proof drift: ' + json.dumps(schema_proof, sort_keys=True),
    )

    return {
        'pairCount': checked_pairs,
        'uniqueAnimsetCount': len(srcs),
        'pairsWithDerivedFps': pairs_with_fps,
        'fpsFormula': 'round((numFrames - 1) / duration, 1)',
        'fpsDistribution': dict(fps_counts.most_common()),
        'bufferClasses': dict(sorted(buffer_classes.items())),
        'pairsWithTags': pairs_with_tags,
        'pairsWithoutTags': checked_pairs - pairs_with_tags,
        'tagCounts': dict(sorted(tag_counts.items())),
        'syncChunkCount': sync_chunk_count,
        'eventPayloadFields': {k: dict(sorted(v.items())) for k, v in sorted(event_payload_fields.items())},
        'incomingHostEdgeCount': total_incoming,
        'incomingHostRootClasses': dict(host_roots.most_common()),
        'directAnimGraphHostCount': host_roots.get('animAnimGraph', 0),
        'graphNodeOwnershipStatus': 'closed-mis-scoped-no-animset-property-path',
        'graphNodeOwnershipClosedItem': {
            'id': 'P5.1-graph-ownership',
            'phase': 'P5',
            'scope': 'P5.1',
            'status': 'closed',
            'state': 'mis-scoped',
            'reason': (
                'animAnimGraph is a pose graph with no animset-typed property or property path: none of '
                f"{schema_proof['animSetTypedProperties']} animAnimSet-typed properties across "
                f"{schema_proof['animSetTypedClasses']} classes belongs to animAnimGraph or its "
                f"{schema_proof['animGraphReachableClasses']} reachable classes; the additionalAnimDatabases -> "
                'animGenericAnimDatabase -> rows -> animationData path ends at animGenericAnimDatabase_AnimationData '
                'without an animset reference.'
            ),
        },
        'animGraphSchemaProof': schema_proof,
        'animGraphImportEvidence': {
            'layouts': len(animgraph_shas),
            'copies': graph_copies,
            'distinctKeys': len(graph_keys),
            'copiesWithZeroImports': graph_zero,
            'copiesWithImports': graph_nonzero,
            'importsTotal': graph_imports,
            'note': (
                f'{graph_zero} of {graph_copies} decoded animAnimGraph copies have imports = 0; this is expected '
                'because animAnimGraph does not reference animAnimSet.'
            ),
        },
    }


def _collect_p5_2(db, ix, folder, analysis):
    b = analysis['p5_2_behaviorSelection']
    items = b['items']
    need(len(items) == EXPECTED_BEHAVIOR_RESOURCES, f'Expected {EXPECTED_BEHAVIOR_RESOURCES} P5.2 resources, got {len(items)}')
    missing = 0
    edges_by_cat = Counter()
    unique_hosts = set()
    binding_classes = Counter()
    host_roots = Counter()
    total_edges = 0
    decoded_edges = 0
    total_bindings = 0
    for x in items:
        key = x['key']
        cat = x['category']
        prov = db.execute('SELECT count(*) FROM providers WHERE k=?', (key,)).fetchone()[0]
        if prov == 0:
            missing += 1
        rows = db.execute('SELECT sid, ordinal, pos FROM edges WHERE dst=? ORDER BY sid, ordinal, pos', (key,)).fetchall()
        edges_by_cat[cat] += len(rows)
        total_edges += len(rows)
        for sid, ord_, pos in rows:
            unique_hosts.add((sid, ord_))
            insp = db.execute('SELECT sha, status FROM inspections WHERE sid=? AND ordinal=?', (sid, ord_)).fetchone()
            if not insp or insp['status'] != 'decoded':
                continue
            decoded_edges += 1
            o = Objects(folder, ix, {'sha': insp['sha']})
            host_roots[o.objects[0][0]] += 1
            for ci, obj in enumerate(o.objects):
                if any(r[4] == 'import' and r[6] == pos for r in o.fields(ci)):
                    binding_classes[obj[0]] += 1
                    total_bindings += 1
    need(total_edges == EXPECTED_BEHAVIOR_EDGES, f'Expected {EXPECTED_BEHAVIOR_EDGES} P5.2 edges, got {total_edges}')
    return {
        'resourceCount': len(items),
        'missingResourceCount': missing,
        'byCategory': b['byCategory'],
        'edgeCount': total_edges,
        'decodedEdgeCount': decoded_edges,
        'uniqueHostCount': len(unique_hosts),
        'bindingChunkCount': total_bindings,
        'bindingClasses': dict(sorted(binding_classes.items())),
        'hostRootClasses': dict(sorted(host_roots.items())),
        'edgesByCategory': dict(sorted(edges_by_cat.items())),
        'nonSceneAnimHosts': b['nonSceneAnimHosts'],
        'weightedChoiceEvidence': b['weightedChoiceEvidence'],
        'runtimeDispatchStatus': 'absent-unobserved',
    }


def build():
    dbfile = current(HOME, CAT)
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    folder = HOME / 'structures' / gen
    analysis_path = PLAN / 'p5-analysis.json'
    motion_path = PLAN / 'p5-motion-index.json'
    analysis = json.loads(analysis_path.read_bytes())
    motion = json.loads(motion_path.read_bytes())

    with closing(open_readonly(dbfile)) as db, closing(open_readonly(folder / 'index.sqlite')) as ix:
        p5_3 = _collect_p5_3(db, ix, folder, analysis)
        p5_1 = _collect_p5_1(db, ix, folder, motion)
        p5_2 = _collect_p5_2(db, ix, folder, analysis)
    p5_4 = summarize_dimension_resolution(analysis['p5_4_selectorSeparation'])
    need(p5_4['dimensionCount'] == EXPECTED_DIMENSIONS, f'Expected {EXPECTED_DIMENSIONS} dimensions')

    return {
        'schema': 1,
        'phase': 'P5',
        'scope': 'offline-stock-2.51-p5.1-p5.4-recovery',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'sources': {
            'p5-analysis.json': _sha256_file(analysis_path),
            'p5-motion-index.json': _sha256_file(motion_path),
        },
        'p5_1_smartObjectCr2w': p5_1,
        'p5_2_behaviorHosts': p5_2,
        'p5_3_effectHosts': p5_3,
        'p5_4_dimensionResolution': p5_4,
        'limits': [
            'Strictly offline read-only extraction; no game launch, saves, mods, or runtime claims.',
            'All 14 priority non-Kerenzikov .effect targets and all 53 P5.2 behavior/workspot/rig/csv targets have providers=0 in stock PC 2.51.',
            'Phase 5 is complete by owner direction.',
        ],
    }


def main():
    ap = argparse.ArgumentParser(description='Build or verify planning/p5-recovery.json and docs/P5_RECOVERY.md.')
    ap.add_argument('--check', action='store_true', help='Rebuild in memory and verify committed files match byte-for-byte.')
    args = ap.parse_args()

    report = build()
    raw_json = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_markdown(report).encode('utf-8')

    if args.check:
        need(OUT.exists(), f'Missing {OUT}')
        need(DOC.exists(), f'Missing {DOC}')
        need(OUT.read_bytes() == raw_json, f'{OUT} is out of date; run tools/p5_recovery.py')
        need(DOC.read_bytes() == raw_md, f'{DOC} is out of date; run tools/p5_recovery.py')
    else:
        OUT.write_bytes(raw_json)
        DOC.write_bytes(raw_md)

    print(json.dumps({
        'ok': True,
        'effectTargets': report['p5_3_effectHosts']['targetCount'],
        'effectEdges': report['p5_3_effectHosts']['edgeCount'],
        'effectHosts': report['p5_3_effectHosts']['uniqueHostCount'],
        'smartPairs': report['p5_1_smartObjectCr2w']['pairCount'],
        'smartPairsWithDerivedFps': report['p5_1_smartObjectCr2w']['pairsWithDerivedFps'],
        'smartPairsWithTags': report['p5_1_smartObjectCr2w']['pairsWithTags'],
        'syncChunks': report['p5_1_smartObjectCr2w']['syncChunkCount'],
        'dimensions': report['p5_4_dimensionResolution']['dimensionCount'],
        'behaviorResources': report['p5_2_behaviorHosts']['resourceCount'],
        'behaviorEdges': report['p5_2_behaviorHosts']['edgeCount'],
    }))


if __name__ == '__main__':
    main()
