"""Build and check the complete offline P5 x P6 scene -> animation event join.

Reads the stock251 catalog SQLite, .local/p6/scenes.sqlite, the full decoded census
(planning/p51-animset-census.json), planning/p5-motion-index.json, planning/p5-recovery.json,
planning/p51-closure.json and .local/types/types.sqlite strictly read-only.
Writes planning/p6-anim-join.json and docs/P6_ANIM_JOIN.md.
"""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.animset_population import scan_scene_anims  # noqa: E402
from edgedb.p5_exit import EXPECTED_SCENE_ANIMSET_POPULATION  # noqa: E402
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
)
from edgedb.p6_anim_join import (  # noqa: E402
    EXPECTED_JOIN_COUNTS,
    render_anim_join_markdown,
    validate_seam,
)
from edgedb.p6_indirect_reach import (  # noqa: E402
    EXPECTED_NEW_SET_KEY as INDIRECT_NEW_SET_KEY,
    EXPECTED_NEW_SET_NAME as INDIRECT_NEW_SET_NAME,
    EXPECTED_P5_JOIN as EXPECTED_INDIRECT_JOIN,
)
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p6-anim-join.json'
DOC = ROOT / 'docs' / 'P6_ANIM_JOIN.md'
SCENES_DB = HOME / 'p6' / 'scenes.sqlite'
CENSUS = PLAN / 'p51-animset-census.json'
CAT = 'stock251'

def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def _load_json(path):
    return json.loads(path.read_bytes())


def build():
    need(SCENES_DB.exists(), f'Missing {SCENES_DB}; run tools/p6_scenes.py first')
    need(CENSUS.exists(), f'Missing {CENSUS}; run tools/p51_animset_census.py first')
    census = _load_json(CENSUS)
    p5_mot = _load_json(PLAN / 'p5-motion-index.json')
    p5_rec = _load_json(PLAN / 'p5-recovery.json')
    closure = _load_json(PLAN / 'p51-closure.json')
    meta = _load_json(HOME / 'structures' / 'current.json')
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    need(census.get('snapshot') == snap and census.get('generation') == gen,
         'Census snapshot/generation mismatch')
    need(census.get('runtimeClaimsMade') is False, 'Census must make no runtime claims')

    c_counts = census['counts']
    c_pop = census['population']
    need(c_pop.get('sceneReferencedExistingSets') == 3509
         and c_pop.get('sceneReferencedMissingAnims') == 17315
         and c_pop.get('allSceneReferencedAnimsKeys') == 20829
         and c_pop.get('allSceneReferencedExistingSets') == 3509
         and c_pop.get('allSceneReferencedMissingAnims') == 17320
         and c_pop.get('unnamedSceneOnlyMissingAnims') == 5,
         'Census population drift')
    unnamed_only_census = census.get('unnamedSceneOnlyMissing') or []
    need(len(unnamed_only_census) == 5
         and all(item.get('edgeRows') == 1 and item.get('sceneKeys') for item in unnamed_only_census),
         'Census unnamed-scene-only missing keys drift')
    sets = census['sets']
    pairs = census['pairs']
    c_edges = census['edges']
    need(len(sets) == c_counts['sets'] == 3509, 'Census set count drift')
    need(len(pairs) == c_counts['distinctPairs'] == 35604, 'Census pair count drift')
    need(len(c_edges) == c_counts['sceneEdgeRows'] == 43801, 'Census edge count drift')
    need(sum(s['eventCount'] for s in sets) == c_counts['events'] == 86659, 'Census set event sum drift')
    need(sum(p['eventCount'] for p in pairs) == c_counts['events'], 'Census pair event sum drift')
    need(sum(n for _, n in census['eventTypes'].items()) == c_counts['events'], 'Census event type sum drift')
    need(sum(p.get('eventCount', 0) for p in pairs) == c_counts['events'], 'Census pair events drift')
    event_field_names = {'index', 'type', 'name', 'startFrame', 'durationFrames', 'chunk', 'offset'}
    need(all(len(p.get('events') or []) == p['eventCount'] for p in pairs),
         'Census pair event rows must match every eventCount')
    need(sum(len(p.get('events') or []) for p in pairs) == c_counts['events'],
         'Census event rows total drift')
    need(all(set(ev) == event_field_names for p in pairs for ev in (p.get('events') or [])),
         'Census event row fields drift')
    need(sum(a['sceneEdgeCount'] for a in sets) == len(c_edges), 'Census set edge sum drift')
    need(sum(v for v in census['incomingHostRootClasses'].values()) == c_counts['incomingHostEdgeRows'],
         'Census incoming host sum drift')
    need(census['incomingHostRootClasses'].get('scnSceneResource') == len(c_edges),
         'Census scnSceneResource edge count must equal scene edge rows')
    need(c_counts['namedSceneEdgeRows'] == 43793 and c_counts['unnamedSceneEdgeRows'] == 8,
         'Census named/unnamed scene edge split drift')

    # Recompute the scene population and the complete scene->existing-set edge set from stock data.
    dbfile = current(HOME, CAT)
    sets_by_key = {s['key']: s for s in sets}
    with closing(open_readonly(SCENES_DB)) as sdb, closing(open_readonly(dbfile)) as db:
        scene_rows = list(sdb.execute(
            'SELECT k, sid, ordinal, path, caller_count FROM scenes ORDER BY k, sid, ordinal'))
        scene_paths = {}
        caller_by_row = {}
        for row in scene_rows:
            scene_paths.setdefault(row['k'], row['path'])
            caller_by_row[(row['k'], row['sid'], row['ordinal'])] = row['caller_count']
        scan = scan_scene_anims(sdb, db)
        existing_sets = scan['existing']
        missing_sets = scan['missing']
        need(len(existing_sets) == 3509 and len(missing_sets) == 17315,
             'Scene animset population drift')
        need(set(sets_by_key) == existing_sets, 'Census sets must equal existing scene-referenced sets')
        all_scene_targets = scan['allTargets']
        all_scene_missing = scan['allMissing']
        unnamed_only_missing = scan['unnamedOnlyMissing']
        need(len(all_scene_targets) == 20829 and len(scan['allExisting']) == 3509
             and len(all_scene_missing) == 17320
             and unnamed_only_missing == sorted(item['key'] for item in unnamed_only_census),
             'All-scene animset population does not match the census')
        recomputed_edges = [r for r in scan['allEdges'] if r[1] in existing_sets]
        recomputed_edges.sort(key=lambda r: (r[1], r[0], r[2], r[3], r[4], r[5] or ''))
        census_edge_tuples = [
            (e['sceneKey'], e['animsetKey'], e['sceneSid'], e['sceneOrdinal'], e['edgePos'], e['edgeLabel'])
            for e in c_edges
        ]
        need(census_edge_tuples == recomputed_edges, 'Census scene edges do not match the catalog edges')
        distinct_scenes = {r[0] for r in recomputed_edges}
        scenes_with_callers = {
            r[0] for r in recomputed_edges
            if (caller_by_row.get((r[0], r[2], r[3])) or 0) > 0
        }

        population = {
            'namedScenes': len(scan['namedSceneKeys']),
            'unnamedScenes': len(scan['unnamedSceneKeys']),
            'scenesReferencingAnims': len({r[0] for r in scan['namedEdges']}),
            'scenesReferencingMissingAnims': len({r[0] for r in scan['namedEdges'] if r[1] in missing_sets}),
            'sceneReferencedAnimsKeys': len(scan['namedTargets']),
            'sceneReferencedExistingSets': len(existing_sets),
            'sceneReferencedMissingAnims': len(missing_sets),
        }
        for key, value in EXPECTED_SCENE_ANIMSET_POPULATION.items():
            if key in population:
                need(population[key] == value,
                     f'Scene animset population mismatch for {key}: {population[key]} != {value}')
        for key, value in population.items():
            need(c_pop.get(key) == value, f'Census population mismatch for {key}: {c_pop.get(key)} != {value}')

    total_sets = len(sets)
    total_pairs = len(pairs)
    total_events = sum(p['eventCount'] for p in pairs)
    edges_out = [
        {
            'sceneKey': e['sceneKey'],
            'scenePath': scene_paths.get(e['sceneKey']),
            'sceneSid': e['sceneSid'],
            'sceneOrdinal': e['sceneOrdinal'],
            'edgePos': e['edgePos'],
            'edgeLabel': e['edgeLabel'],
            'callerCount': caller_by_row.get((e['sceneKey'], e['sceneSid'], e['sceneOrdinal']), 0),
            'animsetKey': e['animsetKey'],
            'animsetName': sets_by_key[e['animsetKey']]['name'],
            'pairCount': sets_by_key[e['animsetKey']]['pairCount'],
            'eventCount': sets_by_key[e['animsetKey']]['eventCount'],
        }
        for e in c_edges
    ]
    edges_out.sort(key=lambda e: (
        e['animsetKey'], e['sceneKey'], e['sceneSid'], e['sceneOrdinal'],
        e['edgePos'], e['edgeLabel'] or ''))
    animset_summaries = [
        {
            'animsetKey': s['key'],
            'animsetName': s['name'],
            'sha': s['sha'],
            'rigKey': s['rigKey'],
            'rigName': s['rigName'],
            'pairCount': s['pairCount'],
            'eventCount': s['eventCount'],
            'sceneEdgeCount': s['sceneEdgeCount'],
            'sceneCount': s['sceneCount'],
        }
        for s in sets
    ]
    pairs_out = [
        {
            'pair': p['pair'],
            'animsetKey': p['animsetKey'],
            'animsetName': p['animsetName'],
            'animation': p['animation'],
            'derivedFps': None,
            'duration': p['duration'],
            'entryCount': p['entryCount'],
            'eventCount': p['eventCount'],
            'events': p['events'],
        }
        for p in sorted(pairs, key=lambda p: p['pair'])
    ]
    event_types_sorted = [[k, v] for k, v in census['eventTypes'].items()]
    distinct_event_types = len(event_types_sorted)
    edges_per_set = Counter(e['animsetKey'] for e in edges_out)
    need(all(animset_summaries[i]['sceneEdgeCount'] == edges_per_set.get(animset_summaries[i]['animsetKey'], 0)
             for i in range(len(animset_summaries))), 'Set edge counts must match edge rows')

    counts = {
        'edges': len(edges_out),
        'distinctScenes': len(distinct_scenes),
        'scenesWithQuestCallers': len(scenes_with_callers),
        'distinctAnimsets': len(animset_summaries),
        'totalP5Animsets': total_sets,
        'matchedPairs': total_pairs,
        'totalP5Pairs': total_pairs,
        'matchedEvents': total_events,
        'totalP5Events': total_events,
        'distinctEventTypes': distinct_event_types,
    }
    need(counts == EXPECTED_JOIN_COUNTS, f'Join counts drift: {counts}')
    direct_counts = {
        'sceneImportEdges': len(edges_out),
        'distinctScenes': len(distinct_scenes),
        'scenesWithQuestCallers': len(scenes_with_callers),
        'animsets': len(animset_summaries),
        'totalAnimsets': total_sets,
        'pairs': total_pairs,
        'totalPairs': total_pairs,
        'events': total_events,
        'totalEvents': total_events,
    }
    remaining = {'animsets': 0, 'pairs': 0, 'events': 0}

    p51 = p5_rec.get('p5_1_smartObjectCr2w') or {}
    host_classes = dict(sorted(census['incomingHostRootClasses'].items(), key=lambda kv: (-kv[1], kv[0])))
    host_edge_total = sum(int(v) for v in host_classes.values())
    ownership_field = (p5_mot.get('fieldCoverage') or {}).get('graphOwnership')
    p5_index_open_ids = [item.get('id') for item in (p5_mot.get('openItems') or []) if isinstance(item, dict)]
    p5_index_closed_ids = [item.get('id') for item in (p5_mot.get('closedItems') or []) if isinstance(item, dict)]
    graph_evidence = p51.get('animGraphImportEvidence') or {}
    schema_proof = p51.get('animGraphSchemaProof') or {}
    runtime_claims_made = False

    need(p51.get('directAnimGraphHostCount') == 0 and 'animAnimGraph' not in host_classes,
         'animAnimGraph must not be a direct host')
    need(
        graph_evidence.get('layouts') == EXPECTED_ANIMGRAPH_LAYOUTS
        and graph_evidence.get('copies') == EXPECTED_ANIMGRAPH_COPIES
        and graph_evidence.get('distinctKeys') == EXPECTED_ANIMGRAPH_DISTINCT_KEYS
        and graph_evidence.get('copiesWithZeroImports') == EXPECTED_ANIMGRAPH_ZERO_IMPORT_COPIES
        and graph_evidence.get('copiesWithImports') == EXPECTED_ANIMGRAPH_WITH_IMPORT_COPIES
        and graph_evidence.get('importsTotal') == EXPECTED_ANIMGRAPH_IMPORTS_TOTAL,
        'animAnimGraph import evidence mismatch in p5-recovery',
    )
    need(
        schema_proof.get('animSetTypedProperties') == EXPECTED_ANIMSET_TYPED_PROPERTIES
        and schema_proof.get('animSetTypedClasses') == EXPECTED_ANIMSET_TYPED_CLASSES
        and schema_proof.get('animGraphReachableClasses') == EXPECTED_ANIMGRAPH_REACHABLE_CLASSES
        and schema_proof.get('animGraphReachableClassNames') == list(EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES)
        and schema_proof.get('animGraphHasAnimSetProperty') is False
        and schema_proof.get('propertyPathExists') is False,
        'animAnimGraph schema proof mismatch in p5-recovery',
    )
    need(
        isinstance(ownership_field, dict)
        and ownership_field.get('status') == 'not-applicable'
        and ownership_field.get('state') == 'mis-scoped'
        and ownership_field.get('closedItem') == 'P5.1-graph-ownership'
        and p5_index_open_ids == []
        and sorted(p5_index_closed_ids) == [
            'P5.1-animset-population-coverage', 'P5.1-graph-ownership', 'P5.1-scene-anims-absent-in-stock'],
        'p5-motion-index scope correction mismatch',
    )
    closure_absent = closure.get('absent') or {}
    closure_review = closure_absent.get('reviewDistribution') or {}
    closure_kinds = ', '.join(sorted(closure_absent.get('kindDistribution') or {}))
    closure_twin_covered = (closure_absent.get('lipsyncTwinCoverage') or {}).get('covered', 0)
    need(closure.get('population', {}).get('existing') == 3509
         and closure.get('population', {}).get('missing') == 17315
         and closure.get('allScenes') == {
             'sceneKeys': 8614, 'unnamedSceneCopies': 2,
             'sceneReferencedAnimsKeys': 20829, 'existing': 3509, 'missing': 17320,
             'namedMissing': 17315, 'unnamedOnlyMissing': 5,
         }
         and closure_absent.get('keys') == 17320
         and closure_absent.get('namedKeys') == 17315
         and closure_absent.get('unnamedOnlyKeys') == 5
         and closure_absent.get('unclassified') == 0
         and closure_review == {'priority': 9819, 'explained': 4141, 'mixed': 3360},
         'p51-closure population/absent mismatch')

    closed_p5 = {
        'id': 'P5.1-graph-ownership',
        'phase': 'P5',
        'scope': 'P5.1',
        'status': 'closed',
        'state': 'mis-scoped',
        'title': 'animAnimGraph per-pair node ownership decode (closed as mis-scoped)',
        'summary': (
            'Closed as mis-scoped. animAnimGraph is a pose graph with no animset-typed property or property path: '
            f'none of the {EXPECTED_ANIMSET_TYPED_PROPERTIES} animAnimSet-typed properties across '
            f'{EXPECTED_ANIMSET_TYPED_CLASSES} classes belongs to animAnimGraph or its '
            f'{EXPECTED_ANIMGRAPH_REACHABLE_CLASSES} reachable classes; the additionalAnimDatabases -> '
            'animGenericAnimDatabase -> rows -> animationData path ends without an animset reference. Decoding all '
            f'{EXPECTED_ANIMGRAPH_COPIES} graphs would yield zero animset ownership; the '
            f"{graph_evidence.get('copiesWithZeroImports')} zero-import copies are expected."
        ),
        'evidence': {
            'schemaSource': schema_proof.get('source'),
            'animGraphHasAnimSetProperty': schema_proof.get('animGraphHasAnimSetProperty'),
            'propertyPathExists': schema_proof.get('propertyPathExists'),
            'animSetTypedProperties': schema_proof.get('animSetTypedProperties'),
            'animSetTypedClasses': schema_proof.get('animSetTypedClasses'),
            'animGraphReachableClasses': schema_proof.get('animGraphReachableClasses'),
            'schemaProof': schema_proof,
            'animGraphLayouts': graph_evidence.get('layouts'),
            'animGraphCopies': graph_evidence.get('copies'),
            'animGraphDistinctKeys': graph_evidence.get('distinctKeys'),
            'animGraphCopiesWithZeroImports': graph_evidence.get('copiesWithZeroImports'),
            'animGraphCopiesWithImports': graph_evidence.get('copiesWithImports'),
            'animGraphImportsTotal': graph_evidence.get('importsTotal'),
            'directAnimGraphHostCount': p51.get('directAnimGraphHostCount'),
            'incomingHostEdgeCount': p51.get('incomingHostEdgeCount'),
            'incomingHostRootClasses': p51.get('incomingHostRootClasses') or {},
            'graphOwnershipField': ownership_field,
            'graphNodeOwnershipClosedItem': p51.get('graphNodeOwnershipClosedItem'),
            'p5MotionIndexOpenItems': p5_index_open_ids,
            'p5MotionIndexClosedItems': p5_index_closed_ids,
            'note': schema_proof.get('note'),
        },
        'runtimeClaimsMade': False,
    }
    p51_population_closed = {
        'id': 'P5.1-animset-population-coverage',
        'phase': 'P5',
        'scope': 'P5.1',
        'status': 'closed',
        'state': 'population-census',
        'title': 'P5.1 animset population coverage (all 3,509 existing scene-referenced sets decoded)',
        'summary': (
            'Closed with the full decoded census (planning/p51-animset-census.json, docs/P51_ANIMSET_CENSUS.md, '
            'planning/p51-closure.json, docs/P51_CLOSURE.md): all 3,509 existing scene-referenced animsets are '
            'decoded, covering 35,605 animation entries (35,604 distinct set/name pairs) and 86,659 linked event '
            'records, with 43,801 scene import edge rows (43,793 from named scenes and 8 from unnamed scene copies).'
        ),
        'evidence': {
            'population': c_pop,
            'censusCounts': c_counts,
            'indexedPairs': total_pairs,
            'indexedEvents': total_events,
            'directSceneImport': direct_counts,
            'remaining': remaining,
            'graphOwnershipField': ownership_field,
            'p5MotionIndexOpenItems': p5_index_open_ids,
            'p5MotionIndexClosedItems': p5_index_closed_ids,
            'closureStudy': 'planning/p51-closure.json',
            'censusStudy': 'planning/p51-animset-census.json',
        },
        'runtimeClaimsMade': False,
    }
    p51_absent_closed = {
        'id': 'P5.1-scene-anims-absent-in-stock',
        'phase': 'P5',
        'scope': 'P5.1',
        'status': 'closed',
        'state': 'absent-characterized',
        'title': 'Scene-referenced .anims targets absent in stock (17,320 across all scene copies)',
        'summary': (
            f"{c_pop['allSceneReferencedMissingAnims']:,} of {c_pop['allSceneReferencedAnimsKeys']:,} distinct .anims "
            f"keys referenced by all scene copies have no provider in stock 2.51 ({round(100.0 * c_pop['allSceneReferencedMissingAnims'] / c_pop['allSceneReferencedAnimsKeys'], 1)}%): "
            f"{c_pop['sceneReferencedMissingAnims']:,} are referenced by named scenes (of {c_pop['sceneReferencedAnimsKeys']:,}) and "
            f"{c_pop['unnamedSceneOnlyMissingAnims']} are referenced only by {c_pop['unnamedScenes']} unnamed scene copies; "
            f"{c_pop['allSceneReferencedExistingSets']:,} exist. The absent population is fully characterized against the classification layer in planning/p51-closure.json: "
            f"priority {closure_review.get('priority', 0):,} (including all {c_pop['unnamedSceneOnlyMissingAnims']} unnamed-only keys), explained {closure_review.get('explained', 0):,}, mixed {closure_review.get('mixed', 0):,}, all kind {closure_kinds}, "
            f"including {closure_twin_covered:,} keys with a confirmed covered localized twin. No provider was created and these keys "
            'are not unjoined existing sets.'
        ),
        'evidence': {
            'population': c_pop,
            'unnamedSceneOnlyMissing': unnamed_only_census,
            'missingSharePct': round(100.0 * c_pop['allSceneReferencedMissingAnims']
                                     / c_pop['allSceneReferencedAnimsKeys'], 1),
            'namedMissingSharePct': round(100.0 * c_pop['sceneReferencedMissingAnims']
                                          / c_pop['sceneReferencedAnimsKeys'], 1),
            'absentCharacterization': {
                'keys': closure_absent.get('keys'),
                'namedKeys': closure_absent.get('namedKeys'),
                'unnamedOnlyKeys': closure_absent.get('unnamedOnlyKeys'),
                'unclassified': closure_absent.get('unclassified'),
                'reviewDistribution': closure_review,
                'kindDistribution': closure_absent.get('kindDistribution'),
                'lipsyncTwinCoverage': closure_absent.get('lipsyncTwinCoverage'),
            },
            'closureStudy': 'planning/p51-closure.json',
        },
        'runtimeClaimsMade': False,
    }
    p6_closed = {
        'id': 'P6-indirect-scene-reachability',
        'phase': 'P6',
        'scope': 'P6.2',
        'status': 'closed',
        'state': 'indirect-route-run',
        'title': 'Indirect scene reachability through entity templates and workspots to .anims',
        'summary': (
            'The indirect route has been run (planning/p6-indirect-reach.json, docs/P6_INDIRECT_REACH.md). On the '
            'earlier 30-set sample, the workspot route recovered exactly 1 set the direct join missed '
            f'(`{INDIRECT_NEW_SET_NAME}`, +{EXPECTED_INDIRECT_JOIN["newPairs"]} pairs, +{EXPECTED_INDIRECT_JOIN["newEvents"]} events); '
            'the entity-template route has no scene entry point (0 named-scene -> .ent edges) and nested scenes add '
            'nothing by construction. With the full decoded census, all 3,509 existing scene-referenced sets join '
            'directly through scene import edges; the 17,320 absent keys (17,315 named-scene + 5 unnamed-only) have '
            'no provider and stay absent evidence.'
        ),
        'evidence': {
            'directSceneImport': direct_counts,
            'remaining': remaining,
            'indirectStudy': 'planning/p6-indirect-reach.json',
            'indirectNewSetKey': INDIRECT_NEW_SET_KEY,
            'indirectNewSetName': INDIRECT_NEW_SET_NAME,
            'indirectJoin': EXPECTED_INDIRECT_JOIN,
            'hostRootEvidence': 'seam.incomingHostRootClasses',
            'censusStudy': 'planning/p51-animset-census.json',
        },
        'runtimeClaimsMade': False,
    }
    open_items = []
    closed_items = [closed_p5, p51_population_closed, p51_absent_closed, p6_closed]
    indirect_join = {
        'route': 'scene -> workspot -> anims (generic imports; no typed animset field on workWorkspotResource)',
        'study': 'planning/p6-indirect-reach.json',
        'newSetKey': INDIRECT_NEW_SET_KEY,
        'newSetName': INDIRECT_NEW_SET_NAME,
        **EXPECTED_INDIRECT_JOIN,
    }
    seam_checks = [
        {
            'name': 'joinCompleteIsTrue',
            'passed': bool(
                remaining == {'animsets': 0, 'pairs': 0, 'events': 0}
                and len(open_items) == 0 and len(closed_items) == 4
                and total_sets == 3509 and total_pairs == 35604 and total_events == 86659
            ),
            'summary': (
                '`joinComplete = true`: all 3,509 existing scene-referenced animsets, 35,604 pairs and 86,659 '
                'decoded event records join directly to scene import edges with zero remaining; no open seam items; '
                '17,320 absent scene-referenced keys across all scene copies (17,315 named + 5 unnamed-only) stay '
                'recorded as absent negative evidence.'
            ),
        },
        {
            'name': 'directCountsRecomputedFromRows',
            'passed': bool(
                len(edges_out) > 0
                and direct_counts['sceneImportEdges'] == len(edges_out) == sum(a['sceneEdgeCount'] for a in animset_summaries)
                and direct_counts['distinctScenes'] == len(distinct_scenes)
                and direct_counts['scenesWithQuestCallers'] == len(scenes_with_callers)
                and direct_counts['animsets'] == len(animset_summaries) == len(sets_by_key) == 3509
                and direct_counts['pairs'] == len(pairs_out) == total_pairs == sum(a['pairCount'] for a in animset_summaries)
                and direct_counts['events'] == total_events == sum(p['eventCount'] for p in pairs_out) == sum(a['eventCount'] for a in animset_summaries)
                and direct_counts['totalAnimsets'] == total_sets == 3509
                and direct_counts['totalPairs'] == total_pairs == 35604
                and direct_counts['totalEvents'] == total_events == 86659
                and sum(v for _, v in event_types_sorted) == total_events
                and remaining == {'animsets': 0, 'pairs': 0, 'events': 0}
                and len(c_edges) == len(edges_out)
                and census['counts']['animationEntries'] == 35605
                and all(len(p['events']) == p['eventCount'] for p in pairs_out)
                and sum(len(p['events']) for p in pairs_out) == total_events
                and all(e['pairCount'] == sets_by_key[e['animsetKey']]['pairCount']
                        and e['eventCount'] == sets_by_key[e['animsetKey']]['eventCount']
                        for e in edges_out)
            ),
            'summary': (
                'Direct counts (43,801 edges, 2,940 scenes, 1,218 with quest callers, 3,509 sets, 35,604 pairs, '
                '86,659 events) and every pair event row/edge pair and event count are recomputed from decoded census '
                'rows and catalog edges; remaining is zero.'
            ),
        },
        {
            'name': 'p5ScopeCorrectionRecorded',
            'passed': bool(
                p51.get('directAnimGraphHostCount') == 0
                and 'animAnimGraph' not in host_classes
                and isinstance(ownership_field, dict)
                and ownership_field.get('status') == 'not-applicable'
                and ownership_field.get('state') == 'mis-scoped'
                and ownership_field.get('closedItem') == 'P5.1-graph-ownership'
                and p5_index_open_ids == []
                and sorted(p5_index_closed_ids) == [
                    'P5.1-animset-population-coverage', 'P5.1-graph-ownership', 'P5.1-scene-anims-absent-in-stock']
                and closed_p5['status'] == 'closed' and closed_p5['state'] == 'mis-scoped'
                and closed_p5['evidence']['animGraphHasAnimSetProperty'] is False
                and closed_p5['evidence']['propertyPathExists'] is False
                and schema_proof.get('animSetTypedProperties') == EXPECTED_ANIMSET_TYPED_PROPERTIES
                and schema_proof.get('animSetTypedClasses') == EXPECTED_ANIMSET_TYPED_CLASSES
                and schema_proof.get('animGraphReachableClasses') == EXPECTED_ANIMGRAPH_REACHABLE_CLASSES
                and schema_proof.get('animGraphReachableClassNames') == list(EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES)
                and p51_population_closed['status'] == 'closed' and p51_population_closed['state'] == 'population-census'
                and p51_absent_closed['status'] == 'closed' and p51_absent_closed['state'] == 'absent-characterized'
                and p6_closed['status'] == 'closed' and p6_closed['state'] == 'indirect-route-run'
                and c_pop['sceneReferencedExistingSets'] == 3509
                and c_pop['sceneReferencedMissingAnims'] == 17315
                and c_pop['allSceneReferencedAnimsKeys'] == 20829
                and c_pop['allSceneReferencedMissingAnims'] == 17320
                and c_pop['unnamedSceneOnlyMissingAnims'] == 5
                and len(unnamed_only_census) == 5
                and closure_absent.get('keys') == 17320 and closure_absent.get('namedKeys') == 17315
                and closure_absent.get('unnamedOnlyKeys') == 5
                and len(sets_by_key) == 3509
            ),
            'summary': (
                '`P5.1-graph-ownership` is closed as `mis-scoped` (no animset-typed property or property path on '
                'animAnimGraph). `P5.1-animset-population-coverage` is closed by the full 3,509-set decoded census; '
                '`P5.1-scene-anims-absent-in-stock` is closed with all 17,320 absent keys across all scene copies '
                '(17,315 named + 5 unnamed-only) characterized against the classification layer; '
                '`P6-indirect-scene-reachability` is closed with the indirect route study.'
            ),
        },
        {
            'name': 'indirectSceneReachabilityClosedRecorded',
            'passed': bool(
                p6_closed['status'] == 'closed'
                and p6_closed['scope'] == 'P6.2'
                and p6_closed['state'] == 'indirect-route-run'
                and p6_closed['evidence']['indirectJoin'] == EXPECTED_INDIRECT_JOIN
                and EXPECTED_INDIRECT_JOIN['newSetsVsDirect'] == 1
                and EXPECTED_INDIRECT_JOIN['combinedSets'] == 6
                and EXPECTED_INDIRECT_JOIN['combinedPairs'] == 84
                and EXPECTED_INDIRECT_JOIN['combinedEvents'] == 601
                and p6_closed['evidence']['indirectNewSetKey'] == INDIRECT_NEW_SET_KEY
                and indirect_join.get('newSetsVsDirect') == 1
                and indirect_join.get('combinedEvents') == 601
                and indirect_join.get('newSetKey') == INDIRECT_NEW_SET_KEY
                and indirect_join.get('study') == 'planning/p6-indirect-reach.json'
            ),
            'summary': (
                'Closed P6-scope item `P6-indirect-scene-reachability` (indirect route run): the workspot route '
                f'recovered 1 set on the earlier 30-set sample (`{INDIRECT_NEW_SET_NAME}`, +4 pairs, +8 events); '
                'the entity-template route has no scene entry point and nested scenes add nothing. The full census '
                'now joins every existing scene-referenced set directly; 17,320 absent scene-referenced keys across '
                'all scene copies (17,315 named + 5 unnamed-only) have no provider.'
            ),
        },
        {
            'name': 'incomingHostEvidenceMatchesRecovery',
            'passed': bool(
                host_edge_total > 0
                and host_edge_total == int(census['counts']['incomingHostEdgeRows'])
                and host_classes.get('scnSceneResource') == len(edges_out) == 43801
                and host_classes.get('entEntityTemplate', 0) > 0
                and 'animAnimGraph' not in host_classes
                and p51.get('directAnimGraphHostCount') == 0
                and host_classes == census['incomingHostRootClasses']
            ),
            'summary': (
                f'Incoming host roots to all 3,509 sets sum to {host_edge_total:,} ('
                + ', '.join(f"`{k}` {v:,}" for k, v in host_classes.items())
                + f"); `scnSceneResource` = {host_classes.get('scnSceneResource', 0):,} matches the scene edge rows; "
                '`animAnimGraph` = 0.'
            ),
        },
        {
            'name': 'runtimeClaimsStayFalse',
            'passed': bool(
                runtime_claims_made is False
                and census.get('runtimeClaimsMade') is False
                and all(item.get('runtimeClaimsMade') is False for item in open_items + closed_items)
            ),
            'summary': 'No runtime, playback, save or mod claims are made by the seam block, the census, its items or the scene join.',
        },
    ]
    seam = {
        'schema': 'edgedb.seam.1',
        'joinComplete': True,
        'allChecksPassed': all(chk['passed'] for chk in seam_checks),
        'runtimeClaimsMade': runtime_claims_made,
        'directCounts': direct_counts,
        'remaining': remaining,
        'indirectJoin': indirect_join,
        'population': c_pop,
        'incomingHostRootClasses': host_classes,
        'openItems': open_items,
        'closedItems': closed_items,
        'checks': seam_checks,
    }
    report = {
        'schema': 1,
        'phase': 'P6',
        'package': 'P5xP6-anim-join',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'runtimeClaimsMade': runtime_claims_made,
        'counts': counts,
        'seam': seam,
        'animsets': animset_summaries,
        'edges': edges_out,
        'eventTypes': event_types_sorted,
        'pairs': pairs_out,
        'limits': [
            'Strictly offline static join of stock PC 2.51 scene import edges to the full decoded census of existing scene-referenced animsets (planning/p51-animset-census.json).',
            'Proves scene import edges reach every existing scene-referenced set and records its decoded animation pairs and event timelines; it does not prove which clip or event plays in a live scene.',
            'The join is complete for all 3,509 existing scene-referenced sets (35,604 pairs, 86,659 events; zero remaining) and carries the full decoded event rows on every pair in planning/p6-anim-join.json. 17,320 scene-referenced .anims keys across all scene copies (17,315 named + 5 unnamed-only) have no provider in stock and are recorded as absent negative evidence, not as unjoined existing sets.',
            'Closed P5-scope items: `P5.1-graph-ownership` (mis-scoped), `P5.1-animset-population-coverage` (population-census), `P5.1-scene-anims-absent-in-stock` (absent-characterized). Closed P6-scope item: `P6-indirect-scene-reachability` (indirect-route-run).',
            'The join is set-level for import reachability; per-set membership includes every decoded animation entry and event record (with raw startFrame/durationFrames and object chunk/offset) in the join/census, but it does not claim runtime clip selection.',
            'Built offline from decoded stock data; no live run, no save access or mods, and no playback assertions (`runtimeClaimsMade = false`).',
        ],
    }
    validate_seam(report)
    return report


def main():
    ap = argparse.ArgumentParser(description='Build or check the complete P5 x P6 scene -> animation event join.')
    ap.add_argument('--check', action='store_true', help='Verify JSON and markdown match live read-only join.')
    args = ap.parse_args()
    report = build()
    raw_json = (json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    raw_md = render_anim_join_markdown(report).encode('utf-8')
    if args.check:
        need(OUT.exists(), f'Missing {OUT}')
        need(DOC.exists(), f'Missing {DOC}')
        need(OUT.read_bytes() == raw_json, f'{OUT} is out of date')
        need(DOC.read_bytes() == raw_md, f'{DOC} is out of date')
    else:
        OUT.write_bytes(raw_json)
        DOC.write_bytes(raw_md)
    print(json.dumps({
        'ok': True,
        **report['counts'],
        'joinComplete': report['seam']['joinComplete'],
        'seamChecksPassed': sum(1 for chk in report['seam']['checks'] if chk['passed']),
        'seamChecksTotal': len(report['seam']['checks']),
    }))


if __name__ == '__main__':
    main()
