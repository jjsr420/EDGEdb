"""Generate the Phase 5 scoped offline exit report: planning/p5-exit.json and docs/P5_EXIT.md."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.animset_population import scan_scene_anims  # noqa: E402
from edgedb.p5_exit import (  # noqa: E402
    EXPECTED_BUILDS,
    EXPECTED_SCENE_ANIMSET_POPULATION,
    build_clip_label_negative_control,
    build_cover_separation_context,
    build_unresolved_context,
    evaluate_exit_checks,
    verify_build_gaps,
)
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
from edgedb.storage import HOME, current, open_readonly  # noqa: E402
from tools.re_record_lookup import EXE_SHA, need  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p5-exit.json'
DOC = ROOT / 'docs' / 'P5_EXIT.md'
SOURCES = (
    'structure-pilot',
    'fresh-install',
    're-dodges',
    'classify-anims',
    'trace-anims-selection',
    'p5-kickoff',
    'p5-motion-index',
    'p5-analysis',
    'p5-recovery',
)


def digest(path):
    with path.open('rb') as f:
        h = sha256()
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
        return h.hexdigest()


def load(name):
    return json.loads((PLAN / (name + '.json')).read_bytes())


def find_positive_event_control(tas, ca, snapshot):
    """Verify all event-linked covered-control entries against stock251 providers and pick the first present target."""
    db_path = ROOT / '.local' / f'stock251-{snapshot}.sqlite'
    need(db_path.is_file(), 'Missing stock251 catalog SQLite: ' + str(db_path))
    ca_by_id = ca['byID']
    scan = {'total': 0, 'resolvedPresent': 0, 'resolvedAbsent': 0, 'noTarget': 0}
    no_target_breakdown = {
        'sceneMissOutOfRangeRevisedComparison': 0,
        'voiceMissDifferentSupplied': 0,
        'other': 0,
    }
    chosen = None
    db = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    try:
        for key in sorted(tas['byID'].keys()):
            row = tas['byID'][key]
            if row.get('tier') != 'covered-control' or not row.get('hasEvents'):
                continue
            scan['total'] += 1
            ca_row = ca_by_id.get(key) or {}
            mapped = ca_row.get('mapped') or {}
            tgt = mapped.get('target')
            if not tgt:
                scan['noTarget'] += 1
                lookup = ca_row.get('lookup') or {}
                local = ca_row.get('localOnMiss') or {}
                if ca_row.get('revisedComparison') and 'sceneMiss' in lookup and 'outOfRange' in local:
                    no_target_breakdown['sceneMissOutOfRangeRevisedComparison'] += 1
                elif 'voiceMiss' in lookup and 'differentSupplied' in local:
                    no_target_breakdown['voiceMissDifferentSupplied'] += 1
                else:
                    no_target_breakdown['other'] += 1
                continue
            hit = db.execute('SELECT sid, ordinal FROM providers WHERE k=? LIMIT 1', (tgt,)).fetchone()
            if hit:
                scan['resolvedPresent'] += 1
                if chosen is None:
                    req_hit = db.execute('SELECT sid, ordinal FROM providers WHERE k=? LIMIT 1', (key,)).fetchone()
                    ev = row.get('events')
                    ev_count = ev if isinstance(ev, int) else (len(ev) if isinstance(ev, (list, dict)) else 1)
                    chosen = {
                        'key': key,
                        'path': row.get('path'),
                        'tier': row['tier'],
                        'hasEvents': bool(row.get('hasEvents')),
                        'eventCount': ev_count,
                        'review': row.get('review'),
                        'requestedKeyPresentInProviders': req_hit is not None,
                        'resolvedTargetKey': tgt,
                        'resolvedTargetPath': mapped.get('path') or row.get('twinPath'),
                        'resolvedTargetPresent': True,
                        'resolvedTargetSid': int(hit[0]),
                        'resolvedTargetOrdinal': int(hit[1]),
                    }
            else:
                scan['resolvedAbsent'] += 1
    finally:
        db.close()
    if chosen is not None:
        scan['noTargetBreakdown'] = no_target_breakdown
        chosen['coveredControlScan'] = scan
    return chosen


def scene_animset_population(p5mi, tas):
    """Count scene-referenced .anims targets and P5.1 sample coverage from stock data."""
    scenes_db = HOME / 'p6' / 'scenes.sqlite'
    need(scenes_db.is_file(), 'Missing ' + str(scenes_db) + '; run tools/p6_scenes.py first')
    dbfile = current(HOME, 'stock251')
    need(dbfile.is_file(), 'Missing stock251 catalog SQLite: ' + str(dbfile))
    with closing(open_readonly(scenes_db)) as sdb, closing(open_readonly(dbfile)) as db:
        scan = scan_scene_anims(sdb, db)
    missing = scan['missing']
    targets = scan['namedTargets']
    indexed_sets = {p['set'] for p in p5mi.get('pairs') or []}
    missing_exposure = {
        key for key, row in tas['byID'].items()
        if (row.get('path') or '').lower().endswith('.anims')
    }
    return {
        'namedScenes': len(scan['namedSceneKeys']),
        'unnamedScenes': len(scan['unnamedSceneKeys']),
        'scenesReferencingAnims': len({r[0] for r in scan['namedEdges']}),
        'scenesReferencingMissingAnims': len({r[0] for r in scan['namedEdges'] if r[1] in missing}),
        'sceneReferencedAnimsKeys': len(targets),
        'sceneReferencedExistingSets': len(scan['existing']),
        'sceneReferencedMissingAnims': len(missing),
        'indexedSets': len(indexed_sets),
        'indexedSetsSceneReferenced': len(indexed_sets & targets),
        'indexedSetsNotSceneReferenced': len(indexed_sets - targets),
        'missingExposureTotal': len(missing_exposure),
        'missingExposureOverlap': len(missing & missing_exposure),
        'missingExposureNotSceneReferenced': len(missing_exposure - missing),
        'allSceneReferencedAnimsKeys': len(scan['allTargets']),
        'allSceneReferencedExistingSets': len(scan['allExisting']),
        'allSceneReferencedMissingAnims': len(scan['allMissing']),
        'unnamedSceneOnlyMissingAnims': len(scan['unnamedOnlyMissing']),
    }


def build():
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    sources = {name: {'file': name + '.json', 'sha256': digest(PLAN / (name + '.json'))} for name in SOURCES}
    docs = {name: load(name) for name in SOURCES}

    sp = docs['structure-pilot']
    fi = docs['fresh-install']
    tas = docs['trace-anims-selection']
    p5k = docs['p5-kickoff']
    p5mi = docs['p5-motion-index']
    p5a = docs['p5-analysis']
    recovery = docs['p5-recovery']
    need(p5mi['snapshot'] == meta['catalogs']['stock251']['snapshot'], 'Snapshot mismatch in p5-motion-index')
    need(p5a['snapshot'] == meta['catalogs']['stock251']['snapshot'], 'Snapshot mismatch in p5-analysis')

    vendor_targets = sorted(r['key'] for r in fi['vendor'])
    vendor_paths = {r['key']: r['path'] for r in fi['vendor']}

    build_checks = {}
    build_gaps = {}
    for cat in EXPECTED_BUILDS:
        cat_info = sp['catalogs'][cat]
        need(cat_info['snapshot'] == meta['catalogs'][cat]['snapshot'], 'Snapshot mismatch in structure-pilot for ' + cat)
        gaps = cat_info['gaps']
        build_checks[cat] = {
            'snapshot': cat_info['snapshot'],
            'counts': cat_info['counts'],
            **verify_build_gaps(gaps, vendor_targets),
        }
        build_gaps[cat] = gaps

    gaps_identical = build_gaps['stock25'] == build_gaps['stock251']
    ca = docs['classify-anims']
    need(ca['snapshot'] == meta['catalogs']['stock251']['snapshot'], 'Snapshot mismatch in classify-anims')
    positive_control = find_positive_event_control(tas, ca, meta['catalogs']['stock251']['snapshot'])
    need(positive_control is not None, 'No provider-verified event-linked positive control found in stock251')
    rd = docs['re-dodges']
    need(rd['snapshot'] == meta['catalogs']['stock251']['snapshot'], 'Snapshot mismatch in re-dodges')
    clip_control = build_clip_label_negative_control(rd)
    cover_context = build_cover_separation_context(fi, p5k, p5a)
    missing_paths = {row.get('path') for row in tas['byID'].values() if row.get('path')}
    unresolved_context = build_unresolved_context(p5k, p5a, p5mi, missing_paths)

    p51_recovery = recovery['p5_1_smartObjectCr2w']
    p51_ownership = (p5mi.get('fieldCoverage') or {}).get('graphOwnership') or {}
    p51_index_open_ids = [
        item.get('id') for item in (p5mi.get('openItems') or []) if isinstance(item, dict)
    ]
    p51_index_closed_ids = [
        item.get('id') for item in (p5mi.get('closedItems') or []) if isinstance(item, dict)
    ]
    need(p51_recovery.get('directAnimGraphHostCount') == 0, 'Expected no direct animAnimGraph hosts')
    need(p51_ownership.get('status') == 'not-applicable'
         and p51_ownership.get('state') == 'mis-scoped'
         and p51_ownership.get('closedItem') == 'P5.1-graph-ownership'
         and p51_index_closed_ids == [
             'P5.1-graph-ownership', 'P5.1-animset-population-coverage', 'P5.1-scene-anims-absent-in-stock'],
         'p5-motion-index must record all three P5.1 items as closed')
    need(p51_index_open_ids == [],
         'p5-motion-index must record no open P5.1 items after full closure')
    graph_evidence = p51_recovery.get('animGraphImportEvidence') or {}
    schema_proof = p51_recovery.get('animGraphSchemaProof') or {}
    need(schema_proof.get('animSetTypedProperties') == EXPECTED_ANIMSET_TYPED_PROPERTIES
         and schema_proof.get('animSetTypedClasses') == EXPECTED_ANIMSET_TYPED_CLASSES
         and schema_proof.get('animGraphReachableClasses') == EXPECTED_ANIMGRAPH_REACHABLE_CLASSES
         and schema_proof.get('animGraphReachableClassNames') == list(EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES)
         and schema_proof.get('animGraphHasAnimSetProperty') is False
         and schema_proof.get('propertyPathExists') is False,
         'p5-recovery animGraphSchemaProof mismatch')
    need(graph_evidence.get('layouts') == EXPECTED_ANIMGRAPH_LAYOUTS
         and graph_evidence.get('copies') == EXPECTED_ANIMGRAPH_COPIES
         and graph_evidence.get('distinctKeys') == EXPECTED_ANIMGRAPH_DISTINCT_KEYS
         and graph_evidence.get('copiesWithZeroImports') == EXPECTED_ANIMGRAPH_ZERO_IMPORT_COPIES
         and graph_evidence.get('copiesWithImports') == EXPECTED_ANIMGRAPH_WITH_IMPORT_COPIES
         and graph_evidence.get('importsTotal') == EXPECTED_ANIMGRAPH_IMPORTS_TOTAL,
         'p5-recovery animGraphImportEvidence mismatch')
    population = scene_animset_population(p5mi, tas)
    for key, expected in EXPECTED_SCENE_ANIMSET_POPULATION.items():
        need(population[key] == expected,
             f'Scene animset population mismatch for {key}: {population[key]} != {expected}')
    p51_closure = json.loads((PLAN / 'p51-closure.json').read_bytes())
    p51_census = json.loads((PLAN / 'p51-animset-census.json').read_bytes())
    p6_join = json.loads((PLAN / 'p6-anim-join.json').read_bytes())
    census_counts = p51_census['counts']
    census_population = p51_census['population']
    need(census_counts['sets'] == 3509 and census_counts['events'] == 86659
         and census_counts['sceneEdgeRows'] == 43801,
         'p51-animset-census counts drift')
    join_seam = p6_join.get('seam') or {}
    need(join_seam.get('joinComplete') is True
         and join_seam.get('remaining') == {'animsets': 0, 'pairs': 0, 'events': 0}
         and join_seam.get('openItems') == [],
         'p6-anim-join must be complete with zero remaining and no open items')
    absent_study = p51_closure['absent']
    absent_review = absent_study.get('reviewDistribution') or {}
    absent_kinds = ', '.join(sorted(absent_study.get('kindDistribution') or {}))
    absent_twin_covered = (absent_study.get('lipsyncTwinCoverage') or {}).get('covered', 0)
    closed_p5_items = [
        {
            'id': 'P5.1-graph-ownership',
            'phase': 'P5',
            'scope': 'P5.1',
            'status': 'closed',
            'state': 'mis-scoped',
            'title': 'animAnimGraph per-pair node ownership decode (closed as mis-scoped)',
            'summary': (
                'Closed as mis-scoped. animAnimGraph is a pose graph with no animset-typed property or property path: '
                'none of the 21 animAnimSet-typed properties across 20 classes belongs to animAnimGraph or its 47 '
                'reachable classes; the additionalAnimDatabases -> animGenericAnimDatabase -> rows -> animationData '
                'path ends without an animset reference. Decoding all 533 graphs would yield zero animset ownership; '
                'the 483 zero-import copies are expected.'
            ),
            'evidence': {
                'directAnimGraphHostCount': p51_recovery['directAnimGraphHostCount'],
                'incomingHostEdgeCount': p51_recovery['incomingHostEdgeCount'],
                'incomingHostRootClasses': p51_recovery['incomingHostRootClasses'],
                'graphOwnershipField': p51_ownership,
                'graphNodeOwnershipClosedItem': p51_recovery.get('graphNodeOwnershipClosedItem'),
                'animGraphImportEvidence': graph_evidence,
                'schemaProof': schema_proof,
                'p5MotionIndexOpenItems': p51_index_open_ids,
                'p5MotionIndexClosedItems': p51_index_closed_ids,
            },
            'runtimeClaimsMade': False,
        },
        {
            'id': 'P5.1-animset-population-coverage',
            'phase': 'P5',
            'scope': 'P5.1',
            'status': 'closed',
            'state': 'population-census',
            'title': 'P5.1 animset population coverage (all 3,509 existing scene-referenced sets decoded)',
            'summary': (
                'Closed with the full decoded census (planning/p51-animset-census.json, docs/P51_ANIMSET_CENSUS.md): '
                'all 3,509 existing scene-referenced sets are decoded, covering 35,605 animation entries (35,604 distinct '
                'set/name pairs) and 86,659 linked event records, with 43,801 scene import edge rows (43,793 from named '
                'scenes and 8 from unnamed scene copies). The P5.1 index of 622 smart-object pairs remains the smart-object '
                'sample inside that full population; the population-level closure study is planning/p51-closure.json.'
            ),
            'evidence': {
                'population': population,
                'censusCounts': census_counts,
                'censusPopulation': census_population,
                'closureCensus': p51_closure.get('census'),
                'p5MotionIndexOpenItems': p51_index_open_ids,
                'p5MotionIndexClosedItems': p51_index_closed_ids,
                'graphOwnershipField': p51_ownership,
                'closureStudy': 'planning/p51-closure.json',
                'censusStudy': 'planning/p51-animset-census.json',
            },
            'runtimeClaimsMade': False,
        },
        {
            'id': 'P5.1-scene-anims-absent-in-stock',
            'phase': 'P5',
            'scope': 'P5.1',
            'status': 'closed',
            'state': 'absent-characterized',
            'title': 'Scene-referenced .anims targets absent in stock (17,320 characterized across all scene copies)',
            'summary': (
                f"{population['allSceneReferencedMissingAnims']:,} of the {population['allSceneReferencedAnimsKeys']:,} distinct .anims keys referenced by all scene copies have no provider in stock 2.51 "
                f"({round(100.0 * population['allSceneReferencedMissingAnims'] / population['allSceneReferencedAnimsKeys'], 1)}%): "
                f"{population['sceneReferencedMissingAnims']:,} of {population['sceneReferencedAnimsKeys']:,} named-scene keys plus {population['unnamedSceneOnlyMissingAnims']} keys referenced only by {population['unnamedScenes']} unnamed scene copies; {population['allSceneReferencedExistingSets']:,} "
                'exist. The absent population is fully characterized against the classification layer in '
                f"planning/p51-closure.json: priority {absent_review.get('priority', 0):,} (including all {population['unnamedSceneOnlyMissingAnims']} unnamed-only keys), explained {absent_review.get('explained', 0):,}, mixed "
                f"{absent_review.get('mixed', 0):,}, all kind {absent_kinds}, including {absent_twin_covered:,} keys with a confirmed covered localized twin. No provider was "
                'created and these keys are absent negative evidence, not unjoined existing sets.'
            ),
            'evidence': {
                'population': population,
                'allScenes': p51_closure.get('allScenes'),
                'unnamedSceneOnlyMissing': p51_census.get('unnamedSceneOnlyMissing'),
                'absentCharacterization': {
                    'keys': p51_closure['absent'].get('keys'),
                    'namedKeys': p51_closure['absent'].get('namedKeys'),
                    'unnamedOnlyKeys': p51_closure['absent'].get('unnamedOnlyKeys'),
                    'unclassified': p51_closure['absent'].get('unclassified'),
                    'reviewDistribution': p51_closure['absent'].get('reviewDistribution'),
                    'kindDistribution': p51_closure['absent'].get('kindDistribution'),
                    'lipsyncTwinCoverage': p51_closure['absent'].get('lipsyncTwinCoverage'),
                },
                'closureStudy': 'planning/p51-closure.json',
            },
            'runtimeClaimsMade': False,
        },
    ]
    open_p5_items = []

    checks = evaluate_exit_checks(
        build_checks, positive_control, clip_control, cover_context, unresolved_context,
    )
    all_passed = all(c['passed'] for c in checks.values())
    runtime_claims_made = checks['unresolvedSelectionRulesAndRuntimeExplicit']['runtimeClaimsMade']

    locations_table = []
    for i, g in enumerate(build_gaps['stock251'], 1):
        locations_table.append({
            'index': i,
            'source': g.get('source'),
            'ownerKey': g.get('key'),
            'targetKey': g.get('target'),
            'targetPath': vendor_paths.get(g.get('target')),
            'chunk': g.get('chunk'),
            'buffer': g.get('buffer'),
            'obj': g.get('obj'),
            'offset': g.get('offset'),
            'field': g.get('field'),
            'slot': g.get('slot'),
        })

    effects = p5a['p5_3_effectBindings']
    selector = p5a['p5_4_selectorSeparation']
    behavior = p5a['p5_2_behaviorSelection']
    clip = p5k['p5_1_motionExposure']['clipIndex']
    doc = {
        'schema': 'edgedb.p5-exit.2',
        'phase': 'P5',
        'status': 'passed-offline' if all_passed else 'incomplete',
        'allChecksPassed': all_passed,
        'scope': 'Five scoped offline exit checks. P5.1-P5.5 and Phase 5 are complete within the offline scope; all P5-scope seam items are closed: P5.1-graph-ownership (mis-scoped), P5.1-animset-population-coverage (population-census: all 3,509 existing scene-referenced sets decoded) and P5.1-scene-anims-absent-in-stock (absent-characterized: 17,320 keys absent across all scene copies: 17,315 named-scene + 5 unnamed-only). No P5-scope items remain open, and the P5 × P6 scene-to-animation-event join is complete (`seam.joinComplete = true`, zero remaining).',
        'generation': meta['generation'],
        'exeSha256': EXE_SHA,
        'sources': sources,
        'builds': build_checks,
        'gapsIdenticalAcrossBuilds': gaps_identical,
        'positiveEventControl': positive_control,
        'exitChecks': checks,
        'openItems': open_p5_items,
        'closedItems': closed_p5_items,
        'locations': locations_table,
        'summary': {
            'p5_1_missingAnims': p5k['p5_1_motionExposure']['totalMissingAnims'],
            'p5_1_censusSets': census_counts['sets'],
            'p5_1_censusPairs': census_counts['distinctPairs'],
            'p5_1_censusEvents': census_counts['events'],
            'p5_1_censusSceneEdges': census_counts['sceneEdgeRows'],
            'p5_1_joinComplete': join_seam['joinComplete'],
            'p5_1_sceneReferencedAnimsKeys': population['sceneReferencedAnimsKeys'],
            'p5_1_sceneReferencedExistingSets': population['sceneReferencedExistingSets'],
            'p5_1_sceneReferencedMissingAnims': population['sceneReferencedMissingAnims'],
            'p5_1_allSceneReferencedAnimsKeys': population['allSceneReferencedAnimsKeys'],
            'p5_1_allSceneReferencedExistingSets': population['allSceneReferencedExistingSets'],
            'p5_1_allSceneReferencedMissingAnims': population['allSceneReferencedMissingAnims'],
            'p5_1_unnamedSceneOnlyMissingAnims': population['unnamedSceneOnlyMissingAnims'],
            'p5_1_indexedSetsSceneReferenced': population['indexedSetsSceneReferenced'],
            'p5_1_samples': len(p5k.get('crossActorDirectSamples') or []),
            'p5_1_indexedPairs': clip['pairs'],
            'p5_1_eventRecords': clip['eventRecords'],
            'p5_1_indexedEventsWithStartFrame': clip['eventsWithStartFrame'],
            'p5_1_indexedEventsWithDurationFrames': clip['eventsWithDurationFrames'],
            'p5_1_caseReports': len(selector.get('caseReports') or []),
            'p5_2_behaviorResources': behavior['totalResources'],
            'p5_2_wrapperVariables': len((behavior.get('wrapperSelection') or {}).get('matches') or []),
            'p5_2_overrideRows': (behavior.get('wrapperSelection') or {}).get('wrapperOverrideRows', 0),
            'p5_3_effectBindings': effects['totalEffects'],
            'p5_3_priorityEffects': effects.get('byReview', {}).get('priority', 0),
            'p5_3_mixedKerenzikovControls': effects.get('byReview', {}).get('mixed', 0),
            'p5_3_kerenzikovEventLinks': len((effects.get('kerenzikov') or {}).get('links') or []),
            'p5_3_indexEffectEvents': len((effects.get('indexEventTracks') or {}).get('effectEvents') or []),
            'p5_4_selectorBuckets': len(selector['buckets']),
            'p5_4_totalAnims': selector['totalAnims'],
            'p5_4_dimensions': len(selector.get('dimensions') or {}),
            'p5_4_conflicts': len(selector.get('conflicts') or []),
            'p5_5_vendorTargets': len(vendor_targets),
            'p5_5_referenceLocations': len(locations_table),
            'p5_1_recoveryPairsWithDerivedFps': recovery['p5_1_smartObjectCr2w']['pairsWithDerivedFps'],
            'p5_1_recoveryPairsWithTags': recovery['p5_1_smartObjectCr2w']['pairsWithTags'],
            'p5_2_recoveryEdges': recovery['p5_2_behaviorHosts']['edgeCount'],
            'p5_2_recoveryUniqueHosts': recovery['p5_2_behaviorHosts']['uniqueHostCount'],
            'p5_2_recoveryBindingChunks': recovery['p5_2_behaviorHosts']['bindingChunkCount'],
            'p5_3_recoveryEdges': recovery['p5_3_effectHosts']['edgeCount'],
            'p5_3_recoveryHosts': recovery['p5_3_effectHosts']['uniqueHostCount'],
        },
        'runtimeClaimsMade': runtime_claims_made,
    }
    return doc


def render_md(doc):
    c = doc['exitChecks']
    s = doc['summary']
    rep = c['reproduce14LocationsFor12TargetsPerBuild']
    neg = c['clipLabelAloneCannotEstablishEffect']['negativeControl']
    cover = c['coverRecordAndMissingCsvKeptSeparate']['context']
    unresolved = c['unresolvedSelectionRulesAndRuntimeExplicit']
    decoded = unresolved.get('decodedTiming') or {}
    lines = [
        '# Phase 5 Scoped Offline Exit Report',
        '',
        f"**Scoped check status:** `{doc['status']}` (`allChecksPassed: {str(doc['allChecksPassed']).lower()}` for the five scoped checks).",
        '**Phase status:** Phase 5 is complete by owner direction. P5.1–P5.5 evidence and the five scoped exit checks are complete within the declared offline scope; all P5-scope seam items are closed (`P5.1-graph-ownership` mis-scoped, `P5.1-animset-population-coverage` population-census with the full decoded census of all 3,509 existing scene-referenced sets, `P5.1-scene-anims-absent-in-stock` absent-characterized) and no P5-scope items remain open. The P5 × P6 scene-to-animation-event join is complete (`seam.joinComplete = true`, zero remaining).',
        '**Scope:** Offline static verification across stock PC `2.5` (`stock25`) and `2.51` (`stock251`). No live game launch, debugger, or save access.',
        '',
        '## Exit Checks',
        '',
        '| Check | Passed | Evidence |',
        '| --- | --- | --- |',
    ]
    lines.append(
        f"| Reproduce all {rep['expectedLocationsPerBuild']} locations for {rep['expectedTargetsPerBuild']} absent vendor targets per build | `{rep['passed']}` | `stock25`: {doc['builds']['stock25']['locationCount']} locs / {doc['builds']['stock25']['distinctTargetCount']} targets; `stock251`: {doc['builds']['stock251']['locationCount']} locs / {doc['builds']['stock251']['distinctTargetCount']} targets; identical={doc['gapsIdenticalAcrossBuilds']} |"
    )
    pc = doc['positiveEventControl']
    pcs = pc.get('coveredControlScan') or {}
    ntb = pcs.get('noTargetBreakdown') or {}
    sg = c['positiveEventControlPresentTarget'].get('scanGate') or {}
    lines.append(
        f"| Event with present target as positive control | `{c['positiveEventControlPresentTarget']['passed']}` | requested `{pc['key']}` (present={pc.get('requestedKeyPresentInProviders')}) -> resolved `{pc.get('resolvedTargetKey')}` present in `stock251.providers` (`sid={pc.get('resolvedTargetSid')}`, `ordinal={pc.get('resolvedTargetOrdinal')}`, events={pc['eventCount']}); population gate on {pcs.get('total', 0):,} event-linked `covered-control` rows: {pcs.get('resolvedPresent', 0):,} present (min {sg.get('minResolvedPresent', 0):,}), {pcs.get('resolvedAbsent', 0):,} absent (required `0`), {pcs.get('noTarget', 0):,} no-target (`{ntb.get('sceneMissOutOfRangeRevisedComparison', 0)}` scene-revision `sceneMiss`/`outOfRange`, `{ntb.get('voiceMissDifferentSupplied', 0)}` `voiceMiss`/`differentSupplied`, `{ntb.get('other', 0)}` other) |"
    )
    lines.append(
        f"| Matching clip label alone cannot establish effect request | `{c['clipLabelAloneCannotEstablishEffect']['passed']}` | all {neg.get('checkedKerenzikovControls')} Kerenzikov controls (`{neg.get('study')}`) have explicit `effectDescs` bindings and match particle `ruid={((neg.get('particleTrack') or {}).get('ruid'))}` (`{((neg.get('particleTrack') or {}).get('key'))}`, `incomingEdges={((neg.get('particleTrack') or {}).get('incomingEdges'))}`, `packageImports={((neg.get('particleTrack') or {}).get('packageImports'))}`); native selector proof (`checkedInstructions={((neg.get('nativeSelectorProof') or {}).get('checkedInstructions'))}`, `ruidInSelectorFields={((neg.get('nativeSelectorProof') or {}).get('ruidInSelectorFields'))}`) |"
    )
    lines.append(
        f"| Cover record path and missing CSV kept separate (regression pin) | `{c['coverRecordAndMissingCsvKeptSeparate']['passed']}` | `{cover.get('missingCsvKey')}` `{cover.get('study')}`: regression pin `{cover.get('coverRows')}` cover rows / `{cover.get('primaryControllers')}` controllers, `{cover.get('exoControllers')}` exo / `{cover.get('exoCoverRows')}` rows. The CSV is missing and separate from the cover record database. |"
    )
    lines.append(
        f"| Unresolved selection rules & runtime behavior explicit | `{c['unresolvedSelectionRulesAndRuntimeExplicit']['passed']}` | `runtimeClaimsMade: {str(unresolved.get('runtimeClaimsMade')).lower()}`; `{unresolved.get('runtimeObservedTrueCount')}` runtime-observed flags true; `{unresolved.get('documentedRules')}` rules documented; timing limits explicit: `{str(unresolved.get('timingLimitsExplicit')).lower()}`; decoded `{decoded.get('indexedPairs')}` pairs / `{decoded.get('eventRecords')}` events with raw startFrame/durationFrames; frame rate decoded: `{str(decoded.get('frameRateDecoded')).lower()}`; probabilities decoded: `{str(decoded.get('probabilitiesDecoded')).lower()}`. |"
    )
    lines.extend([
        '',
        '## P5-Scope Items (No Open Items)',
        '',
    ])
    for item in doc.get('openItems') or []:
        lines.append(
            f"- **`{item['id']}`** (`{item['status']}` / `{item['state']}`, scope `{item['scope']}`): {item['summary']}"
        )
    if not (doc.get('openItems') or []):
        lines.append('- No P5-scope items remain open.')
    for item in doc.get('closedItems') or []:
        lines.append(
            f"- Closed: **`{item['id']}`** (`{item['status']}` / `{item['state']}`, scope `{item['scope']}`): {item['summary']}"
        )
    lines.append(
        "- Cross-phase closed item (P6 scope): `P6-indirect-scene-reachability` (indirect-route-run) — the indirect scene reachability route has been run (`docs/P6_INDIRECT_REACH.md`); on the earlier 30-set sample the workspot route recovered 1 set (`av_militech_wyvern.anims`, +4 pairs, +8 events) and the entity-template route has no scene entry point. With the full decoded census, all 3,509 existing scene-referenced sets join directly via scene import edges (`seam.joinComplete = true`, 43,801 edges, 35,604 pairs, 86,659 events, zero remaining; see `planning/p6-anim-join.json`), and 17,320 absent scene-referenced keys across all scene copies (17,315 named + 5 unnamed-only) remain absent evidence."
    )
    lines.extend([
        '',
        '## Phase 5 Offline Summary',
        '',
        f"- **P5.1 · Motion index and exposure:** `{s['p5_1_missingAnims']:,}` missing `.anims` exposure summary plus an offline index of all `{s['p5_1_indexedPairs']}` decoded smart-object pairs and `{s['p5_1_eventRecords']:,}` linked event records across 30 animsets (`planning/p5-motion-index.json`, `planning/p5-kickoff.json`, `artifacts/P5Motion.html`). The full decoded census (`planning/p51-animset-census.json`, `docs/P51_ANIMSET_CENSUS.md`) covers all `{s['p5_1_censusSets']:,}` existing scene-referenced sets: `{s['p5_1_censusPairs']:,}` distinct animation pairs and `{s['p5_1_censusEvents']:,}` event records across `{s['p5_1_censusSceneEdges']:,}` scene import edge rows. The absent `.anims` files have no local provider and are not indexed as clips. Named scenes reference `{s['p5_1_sceneReferencedAnimsKeys']:,}` distinct `.anims` keys: `{s['p5_1_sceneReferencedExistingSets']:,}` exist in stock and `{s['p5_1_sceneReferencedMissingAnims']:,}` are absent; all scene copies reference `{s['p5_1_allSceneReferencedAnimsKeys']:,}` keys: `{s['p5_1_allSceneReferencedExistingSets']:,}` exist and `{s['p5_1_allSceneReferencedMissingAnims']:,}` are absent (including `{s['p5_1_unnamedSceneOnlyMissingAnims']}` unnamed-scene-only keys); only `{s['p5_1_indexedSetsSceneReferenced']}` of the 30 indexed smart-object sets are scene-referenced. `{s['p5_1_indexedEventsWithStartFrame']:,}` indexed events keep a raw startFrame and `{s['p5_1_indexedEventsWithDurationFrames']:,}` keep raw durationFrames. `--check` validates the tracked index; rebuilding from source needs the local `artifacts/animation-semantics.json` detail, which is not in the handoff ZIP.",
        f"- **P5.2 · Behavior and host inventory:** `{s['p5_2_behaviorResources']}` missing workspot/rig/behavior/CSV resources classified, with `{s['p5_2_wrapperVariables']}` wrapper variables, `{s['p5_2_overrideRows']}` override rows, an Oda three-action trace with weight values `[0.0, 1.0]`, and `114` cover rows for `1966` primary controllers (`planning/p5-analysis.json`, `artifacts/P5Analysis.html`).",
        f"- **P5.3 · Effect inventory:** `{s['p5_3_effectBindings']}` missing `.effect` IDs: `{s['p5_3_priorityEffects']}` priority and `{s['p5_3_mixedKerenzikovControls']}` mixed Kerenzikov vendor controls. All `{s['p5_3_kerenzikovEventLinks']}` Kerenzikov `events[0]` records link to explicit effect names and descriptors; `{s['p5_3_indexEffectEvents']}` generic effect events in the motion index have no missing-effect descriptor links.",
        f"- **P5.4 · Selectors and cases:** `{s['p5_4_selectorBuckets']}` disjoint buckets covering all `{s['p5_4_totalAnims']:,}` missing `.anims` IDs, `{s['p5_4_dimensions']}` independent selector dimensions, `{s['p5_4_conflicts']}` conflict rows and `{s['p5_1_caseReports']}` per-case uncertainty reports.",
        f"- **P5.5 · Vendor controls:** `{s['p5_5_vendorTargets']}` vendor targets across `{s['p5_5_referenceLocations']}` exact reference locations in both `stock25` and `stock251`.",
        '',
        '## Work-Package Scope',
        '',
        '- **P5.5 is complete offline.** The vendor targets, reference locations and positive event control are verified in `planning/p5-exit.json`.',
        f"- **P5.1 evidence is complete within the offline scope; all three P5-scope items are closed and no P5-scope items remain open.** It indexes all {s['p5_1_indexedPairs']} decoded smart-object pairs (rig/set/source identity, clips, event tracks, raw startFrame/durationFrames and raw timeline duration, alternatives, workspots and priorities, digests) and {s['p5_1_eventRecords']:,} event records, and the full decoded census covers all {s['p5_1_censusSets']:,} existing scene-referenced sets ({s['p5_1_censusPairs']:,} pairs, {s['p5_1_censusEvents']:,} events, {s['p5_1_censusSceneEdges']:,} scene edges). The {s['p5_1_missingAnims']:,} missing `.anims` files remain an exposure summary because they have no local provider. Frame rate is derived for {s['p5_1_recoveryPairsWithDerivedFps']}/{s['p5_1_indexedPairs']} smart-object pairs in planning/p5-recovery.json, explicit tags appear on {s['p5_1_recoveryPairsWithTags']}/{s['p5_1_indexedPairs']} pairs, and sync slots are absent in the checked sets. Raw event payload bytes remain unobserved offline. **Closed P5-scope item `P5.1-graph-ownership` (mis-scoped):** `animAnimGraph` is a pose graph with no animset-typed property or property path (none of 21 `animAnimSet`-typed properties across 20 classes; 0 of 47 reachable classes, with the full class list and traversal rule in `planning/p5-recovery.json` `animGraphSchemaProof`), so decoding all 533 graphs yields zero animset ownership and the 483 zero-import copies are expected. **Closed P5-scope item `P5.1-animset-population-coverage` (population-census):** all 3,509 existing scene-referenced sets decoded in `planning/p51-animset-census.json` (35,605 entries, 35,604 distinct pairs, 86,659 events; `docs/P51_ANIMSET_CENSUS.md`). **Closed P5-scope item `P5.1-scene-anims-absent-in-stock` (absent-characterized):** 17,320 of 20,829 scene-referenced `.anims` keys across all scene copies have no provider (17,315 named-scene of 20,824 + 5 unnamed-only); all 17,320 are classified (priority 9,819, explained 4,141, mixed 3,360; 4,601 covered localized twins) in `planning/p51-closure.json` and remain absent negative evidence. No P5-scope items remain open; the P5 × P6 scene join is complete (`seam.joinComplete = true`, zero remaining) in `planning/p6-anim-join.json`.",
        f"- **P5.2 is complete within the offline scope.** It classifies {s['p5_2_behaviorResources']} missing resources, retains {s['p5_2_wrapperVariables']} wrapper variables and {s['p5_2_overrideRows']} override rows, traces the three Oda wrapper actions and weight values 1/0, records the cover database counts, and represents alternatives and stored priorities (60 varying pairs). The {s['p5_2_recoveryEdges']} shipped incoming edges across {s['p5_2_recoveryUniqueHosts']} hosts with {s['p5_2_recoveryBindingChunks']} binding chunks are recovered; full AI action/action-data, locomotion, equipment constraints, combat roles, weighted probabilities and runtime selection remain unobserved offline.",
        f"- **P5.3 is complete within the offline scope.** It classifies {s['p5_3_effectBindings']} missing `.effect` IDs and links all {s['p5_3_kerenzikovEventLinks']} Kerenzikov `events[0]` records to effect names, explicit descriptors and the unnumbered particle comparison asset. All {s['p5_3_recoveryEdges']} shipped incoming edges across {s['p5_3_recoveryHosts']} decoded hosts are recovered; start/stop event-to-sound links and per-target material parameters are absent in those hosts, and runtime playback remains unobserved offline.",
        f"- **P5.4 is complete within the offline scope.** It maps existing selector tiers to {s['p5_4_selectorBuckets']} buckets and separates {s['p5_4_dimensions']} dimensions (body type field absence, scene, controller host, rig, active set/state, override alternatives, facial, voice and lipsync) with {s['p5_4_conflicts']} conflict rows and {s['p5_1_caseReports']} per-case uncertainty reports. A stored body-type selector field was not found; per-dimension status is one absent-unobserved, one offline-resolved-scoped and seven partially-resolved offline; runtime fallback precedence remains unobserved.",
        '- **Scoped deliverable status.** The motion and event inspector (`artifacts/P5Motion.html`), behavior/effect/selector reader (`artifacts/P5Analysis.html`), cross-links and eight per-case uncertainty reports are implemented offline for the scoped evidence. A whole-game runtime behavior trace and weighted-probability selection remain outside the offline scope.',
        '',
        '## Unresolved Selection Rules & Limits',
        '',
    ])
    for rule in unresolved.get('rules') or []:
        lines.append(f"- {rule['summary']} Status: `{rule['status']}`.")
    lines.extend([
        '',
        f"## Reproducing Vendor Reference Locations ({len(doc['locations'])} / {len(doc['locations'])})",
        '',
        '| # | Source | Owner | Target | Field | Offset | Slot |',
        '| --- | --- | --- | --- | --- | --- | --- |',
    ])
    for loc in doc['locations']:
        lines.append(
            f"| {loc['index']} | `{loc['source']}` | `{loc['ownerKey']}` | `{loc['targetKey']}` | `{loc['field']}` | `{loc['offset']}` | `{loc['slot']}` |"
        )
    lines.append('')
    return '\n'.join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check', action='store_true')
    p.add_argument(
        '--verify-native',
        action='store_true',
        help='Replay tools/re_dodges.py native() byte assertions directly against the pinned 2.51 executable',
    )
    args = p.parse_args()
    doc = build()
    native_verified = None
    if args.verify_native:
        from tools.re_dodges import native as verify_re_dodges_native  # noqa: PLC0415
        live_native = verify_re_dodges_native()
        saved_native = load('re-dodges')['native']
        need(live_native == saved_native, 'Live 2.51 PE native() output differs from planning/re-dodges.json')
        native_verified = live_native['checkedInstructions']
    blob = (json.dumps(doc, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    md = render_md(doc).encode('utf-8')
    if args.check:
        need(OUT.is_file() and OUT.read_bytes() == blob, 'Rebuild ' + OUT.name)
        need(DOC.is_file() and DOC.read_bytes() == md, 'Rebuild ' + DOC.name)
        out = {
            'ok': True,
            'status': doc['status'],
            'allChecksPassed': doc['allChecksPassed'],
            'gapsIdenticalAcrossBuilds': doc['gapsIdenticalAcrossBuilds'],
        }
        if native_verified is not None:
            out['nativeInstructionsVerified'] = native_verified
        print(json.dumps(out))
        return
    OUT.write_bytes(blob)
    DOC.write_bytes(md)
    out = {
        'wrote': [str(OUT), str(DOC)],
        'status': doc['status'],
        'allChecksPassed': doc['allChecksPassed'],
        'gapsIdenticalAcrossBuilds': doc['gapsIdenticalAcrossBuilds'],
    }
    if native_verified is not None:
        out['nativeInstructionsVerified'] = native_verified
    print(json.dumps(out))


if __name__ == '__main__':
    main()
