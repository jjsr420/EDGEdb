"""Pure helpers for the complete Phase 5/6 scene-to-animation-event join."""
from collections import Counter

from .p5_exit import EXPECTED_SCENE_ANIMSET_POPULATION
from .p5_recovery import (
    EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES,
    EXPECTED_ANIMGRAPH_REACHABLE_CLASSES,
    EXPECTED_ANIMSET_TYPED_CLASSES,
    EXPECTED_ANIMSET_TYPED_PROPERTIES,
)
from .p6_indirect_reach import EXPECTED_NEW_SET_KEY, EXPECTED_NEW_SET_NAME, EXPECTED_P5_JOIN

REQUIRED_SEAM_CHECKS = (
    'joinCompleteIsTrue',
    'directCountsRecomputedFromRows',
    'p5ScopeCorrectionRecorded',
    'indirectSceneReachabilityClosedRecorded',
    'incomingHostEvidenceMatchesRecovery',
    'runtimeClaimsStayFalse',
)
SEAM_OPEN_ITEMS: dict[str, tuple[str, str, str, str]] = {}
SEAM_CLOSED_ITEMS = {
    'P5.1-graph-ownership': ('P5', 'P5.1', 'closed', 'mis-scoped'),
    'P5.1-animset-population-coverage': ('P5', 'P5.1', 'closed', 'population-census'),
    'P5.1-scene-anims-absent-in-stock': ('P5', 'P5.1', 'closed', 'absent-characterized'),
    'P6-indirect-scene-reachability': ('P6', 'P6.2', 'closed', 'indirect-route-run'),
}
DIRECT_COUNT_KEYS = {
    'sceneImportEdges': 'edges',
    'distinctScenes': 'distinctScenes',
    'scenesWithQuestCallers': 'scenesWithQuestCallers',
    'animsets': 'distinctAnimsets',
    'totalAnimsets': 'totalP5Animsets',
    'pairs': 'matchedPairs',
    'totalPairs': 'totalP5Pairs',
    'events': 'matchedEvents',
    'totalEvents': 'totalP5Events',
}
EXPECTED_JOIN_COUNTS = {
    'edges': 43801,
    'distinctScenes': 2940,
    'scenesWithQuestCallers': 1218,
    'distinctAnimsets': 3509,
    'totalP5Animsets': 3509,
    'matchedPairs': 35604,
    'totalP5Pairs': 35604,
    'matchedEvents': 86659,
    'totalP5Events': 86659,
    'distinctEventTypes': 20,
}
EXPECTED_POPULATION_FIELDS = {
    'sceneEdgeRowsToExistingSets': 43793,
    'distinctSceneSetRefsToExistingSets': 42456,
    'allSceneEdgeRowsToExistingSets': 43801,
    'unnamedSceneEdgeRowsToExistingSets': 8,
    'allDistinctScenesReferencingExistingSets': 2940,
    'allDistinctSceneSetRefsToExistingSets': 42464,
    'distinctScenesReferencingExistingSets': 2938,
    'scenesWithQuestCallersReferencingExistingSets': 1218,
}
EXPECTED_ABSENT_REVIEW = {'priority': 9819, 'explained': 4141, 'mixed': 3360}
EVENT_ROW_KEYS = frozenset({'index', 'type', 'name', 'startFrame', 'durationFrames', 'chunk', 'offset'})
PAIR_ROW_KEYS = frozenset({
    'pair', 'animsetKey', 'animsetName', 'animation', 'derivedFps', 'duration',
    'entryCount', 'eventCount', 'events',
})
ANIMSET_ROW_KEYS = frozenset({
    'animsetKey', 'animsetName', 'sha', 'rigKey', 'rigName', 'pairCount',
    'eventCount', 'sceneEdgeCount', 'sceneCount',
})
EDGE_ROW_KEYS = frozenset({
    'sceneKey', 'scenePath', 'sceneSid', 'sceneOrdinal', 'edgePos', 'edgeLabel',
    'callerCount', 'animsetKey', 'animsetName', 'pairCount', 'eventCount',
})
REQUIRED_POPULATION_KEYS = frozenset({
    'namedScenes', 'unnamedScenes', 'scenesReferencingAnims', 'scenesReferencingMissingAnims',
    'sceneReferencedAnimsKeys', 'sceneReferencedExistingSets', 'sceneReferencedMissingAnims',
    'distinctScenesReferencingExistingSets', 'scenesWithQuestCallersReferencingExistingSets',
    'sceneEdgeRowsToExistingSets', 'distinctSceneSetRefsToExistingSets',
    'allSceneEdgeRowsToExistingSets', 'unnamedSceneEdgeRowsToExistingSets',
    'allDistinctScenesReferencingExistingSets', 'allDistinctSceneSetRefsToExistingSets',
    'allSceneReferencedAnimsKeys', 'allSceneReferencedExistingSets',
    'allSceneReferencedMissingAnims', 'unnamedSceneOnlyMissingAnims',
})


def _pct(part, total):
    return f"{(100.0 * part / total):.1f}%" if total else 'n/a'


def _validate_item_group(seam, group_name, expected_map, expected_status):
    entries = seam.get(group_name)
    if not isinstance(entries, list):
        raise ValueError(f'seam.{group_name} must be a list')
    if not entries and expected_map:
        raise ValueError(f'seam.{group_name} must list the expected seam items')
    by_id = {}
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError(f'Invalid seam {group_name} item')
        if item.get('status') != expected_status:
            raise ValueError(f'Every seam {group_name} item must have status {expected_status}')
        if item.get('runtimeClaimsMade') is not False:
            raise ValueError('Seam items must make no runtime claims')
        for key in ('id', 'phase', 'scope', 'title', 'summary'):
            if not isinstance(item.get(key), str) or not item.get(key).strip():
                raise ValueError('Seam item missing ' + key)
        evidence = item.get('evidence')
        if not isinstance(evidence, dict) or not evidence:
            raise ValueError('Seam item evidence must be a non-empty object')
        item_id = item.get('id')
        if item_id in by_id:
            raise ValueError('Duplicate seam item id ' + item_id)
        by_id[item_id] = item
    for item_id, (phase, scope, status, state) in expected_map.items():
        item = by_id.get(item_id)
        if not item:
            raise ValueError(f'Missing seam item {item_id}')
        if (item.get('phase'), item.get('scope'), item.get('status'), item.get('state')) != (phase, scope, status, state):
            raise ValueError(f'Seam item {item_id} must be {phase}/{scope}/{status}/{state}')
    extra = sorted(set(by_id) - set(expected_map))
    if extra:
        raise ValueError(f'Unexpected seam {group_name}: ' + ', '.join(extra))


def _validate_schema_proof(closed_items):
    item = next((entry for entry in closed_items if entry.get('id') == 'P5.1-graph-ownership'), None)
    if item is None:
        raise ValueError('Missing closed P5.1-graph-ownership record')
    evidence = item.get('evidence')
    proof = evidence.get('schemaProof')
    source = '.local/types/types.sqlite'
    if not isinstance(proof, dict):
        raise ValueError('Closed graph-ownership item missing schemaProof')
    if evidence.get('schemaSource') != source or proof.get('source') != source:
        raise ValueError('Seam schemaProof source must be ' + source)
    expected = {
        'animSetTypedProperties': EXPECTED_ANIMSET_TYPED_PROPERTIES,
        'animSetTypedClasses': EXPECTED_ANIMSET_TYPED_CLASSES,
        'animGraphReachableClasses': EXPECTED_ANIMGRAPH_REACHABLE_CLASSES,
        'animGraphReachableClassNames': list(EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES),
        'animGraphHasAnimSetProperty': False,
        'propertyPathExists': False,
    }
    for key, value in expected.items():
        if proof.get(key) != value:
            raise ValueError(f'Seam schemaProof.{key} drift')
        if key != 'animGraphReachableClassNames' and evidence.get(key) != value:
            raise ValueError(f'Seam closed-item evidence.{key} does not match schemaProof')
    note = proof.get('note')
    if not isinstance(note, str) or 'including inherited properties via type_defs.parent' not in note:
        raise ValueError('Seam schemaProof.note must state the inherited-property traversal rule')


def _validate_population(seam, counts):
    pop = seam.get('population')
    if not isinstance(pop, dict):
        raise ValueError('seam.population must be an object')
    missing = sorted(REQUIRED_POPULATION_KEYS - set(pop))
    if missing:
        raise ValueError('seam.population missing keys: ' + ', '.join(missing))
    for key, value in EXPECTED_SCENE_ANIMSET_POPULATION.items():
        if key in pop and pop[key] != value:
            raise ValueError(f'seam.population.{key} drift')
    for key, value in EXPECTED_POPULATION_FIELDS.items():
        if pop.get(key) != value:
            raise ValueError(f'seam.population.{key} drift')
    if (pop['sceneReferencedExistingSets'] != counts.get('distinctAnimsets')
            or pop['allSceneReferencedExistingSets'] != counts.get('distinctAnimsets')):
        raise ValueError('seam.population existing sets must match counts.distinctAnimsets')
    if pop['sceneReferencedAnimsKeys'] != pop['sceneReferencedExistingSets'] + pop['sceneReferencedMissingAnims']:
        raise ValueError('seam.population named key split drift')
    if pop['allSceneReferencedAnimsKeys'] != pop['allSceneReferencedExistingSets'] + pop['allSceneReferencedMissingAnims']:
        raise ValueError('seam.population all-scene key split drift')
    if pop['allSceneReferencedMissingAnims'] != pop['sceneReferencedMissingAnims'] + pop['unnamedSceneOnlyMissingAnims']:
        raise ValueError('seam.population missing key split drift')
    if pop['allSceneReferencedAnimsKeys'] != pop['sceneReferencedAnimsKeys'] + pop['unnamedSceneOnlyMissingAnims']:
        raise ValueError('seam.population unnamed-only keys must be absent')
    if (pop['allSceneEdgeRowsToExistingSets'] != counts.get('edges')
            or pop['allSceneEdgeRowsToExistingSets'] != pop['sceneEdgeRowsToExistingSets'] + pop['unnamedSceneEdgeRowsToExistingSets']):
        raise ValueError('seam.population edge row split drift')
    if pop['allDistinctScenesReferencingExistingSets'] != counts.get('distinctScenes'):
        raise ValueError('seam.population all-scene scenes must match counts.distinctScenes')
    if pop['scenesWithQuestCallersReferencingExistingSets'] != counts.get('scenesWithQuestCallers'):
        raise ValueError('seam.population quest-caller scenes must match counts.scenesWithQuestCallers')
    if pop['distinctSceneSetRefsToExistingSets'] > pop['allDistinctSceneSetRefsToExistingSets']:
        raise ValueError('seam.population named scene-set refs exceed all-scene refs')
    if pop['sceneEdgeRowsToExistingSets'] > pop['allSceneEdgeRowsToExistingSets']:
        raise ValueError('seam.population named edge rows exceed all-scene rows')


def _validate_rows(report):
    counts = report.get('counts') or {}
    animsets = report.get('animsets')
    if not isinstance(animsets, list) or len(animsets) != counts.get('distinctAnimsets'):
        raise ValueError('report.animsets must match counts.distinctAnimsets')
    sets_by_key = {}
    for row in animsets:
        if not isinstance(row, dict) or set(row) != ANIMSET_ROW_KEYS:
            raise ValueError('Invalid animset summary row')
        key = row['animsetKey']
        if not isinstance(key, str) or key in sets_by_key:
            raise ValueError('Duplicate or invalid animset summary key')
        sets_by_key[key] = row
    pairs = report.get('pairs')
    if not isinstance(pairs, list) or len(pairs) != counts.get('matchedPairs'):
        raise ValueError('report.pairs must match counts.matchedPairs')
    pair_ids = set()
    pair_counts = Counter()
    event_counts = Counter()
    type_counts = Counter()
    total_events = 0
    for row in pairs:
        if not isinstance(row, dict) or set(row) != PAIR_ROW_KEYS:
            raise ValueError('Invalid pair row')
        pid = row['pair']
        if not isinstance(pid, int) or isinstance(pid, bool) or pid in pair_ids:
            raise ValueError('Duplicate or invalid pair id')
        pair_ids.add(pid)
        key = row['animsetKey']
        if key not in sets_by_key:
            raise ValueError('Pair references an unknown animsetKey')
        if not isinstance(row['entryCount'], int) or row['entryCount'] < 1:
            raise ValueError('Pair entryCount must be positive')
        events = row['events']
        if (not isinstance(row['eventCount'], int) or not isinstance(events, list)
                or len(events) != row['eventCount']):
            raise ValueError('Pair events must match eventCount')
        for index, event in enumerate(events):
            if not isinstance(event, dict) or set(event) != EVENT_ROW_KEYS:
                raise ValueError('Invalid event row')
            if event['index'] != index:
                raise ValueError('Event rows must have sequential index values')
            if not isinstance(event['type'], str) or not event['type']:
                raise ValueError('Event row type must be a non-empty string')
            type_counts[event['type']] += 1
        pair_counts[key] += 1
        event_counts[key] += len(events)
        total_events += len(events)
    if total_events != counts.get('matchedEvents') or total_events != counts.get('totalP5Events'):
        raise ValueError('Pair event rows must sum to counts.matchedEvents')
    if sum(row['eventCount'] for row in pairs) != total_events:
        raise ValueError('Pair eventCount values must sum to pair event rows')
    edges = report.get('edges')
    if not isinstance(edges, list) or len(edges) != counts.get('edges'):
        raise ValueError('report.edges must match counts.edges')
    edge_counts = Counter()
    for row in edges:
        if not isinstance(row, dict) or set(row) != EDGE_ROW_KEYS:
            raise ValueError('Invalid edge row')
        key = row['animsetKey']
        if key not in sets_by_key:
            raise ValueError('Edge references an unknown animsetKey')
        if row['pairCount'] != sets_by_key[key]['pairCount'] or row['eventCount'] != sets_by_key[key]['eventCount']:
            raise ValueError('Edge pair/event counts must match the animset summary')
        edge_counts[key] += 1
    for key, row in sets_by_key.items():
        if row['pairCount'] != pair_counts.get(key, 0) or row['eventCount'] != event_counts.get(key, 0):
            raise ValueError('Animset summary pair/event counts must match pair rows')
        if row['sceneEdgeCount'] != edge_counts.get(key, 0):
            raise ValueError('Animset summary sceneEdgeCount must match edge rows')
    if (sum(row['pairCount'] for row in animsets) != counts.get('matchedPairs')
            or sum(row['eventCount'] for row in animsets) != counts.get('matchedEvents')
            or sum(row['sceneEdgeCount'] for row in animsets) != counts.get('edges')):
        raise ValueError('Animset summary totals must match counts')
    event_types = report.get('eventTypes')
    if not isinstance(event_types, list) or len(event_types) != counts.get('distinctEventTypes'):
        raise ValueError('report.eventTypes must match counts.distinctEventTypes')
    expected_types = [[name, count] for name, count in sorted(type_counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    if event_types != expected_types:
        raise ValueError('Event type breakdown must match pair event rows')


def _validate_closed_population_evidence(seam):
    pop = seam['population']
    by_id = {item.get('id'): item for item in seam['closedItems']}
    coverage = by_id.get('P5.1-animset-population-coverage') or {}
    if (coverage.get('evidence') or {}).get('population') != pop:
        raise ValueError('Closed population-coverage item must mirror seam.population')
    absent = by_id.get('P5.1-scene-anims-absent-in-stock') or {}
    evidence = absent.get('evidence') or {}
    if evidence.get('population') != pop:
        raise ValueError('Closed absent item must mirror seam.population')
    items = evidence.get('unnamedSceneOnlyMissing')
    if not isinstance(items, list) or len(items) != pop['unnamedSceneOnlyMissingAnims']:
        raise ValueError('Closed absent item must list every unnamed-scene-only missing key')
    seen = set()
    for row in items:
        if not isinstance(row, dict):
            raise ValueError('Invalid unnamed-scene-only missing record')
        key = row.get('key')
        if not isinstance(key, str) or not key.startswith('depot:') or key in seen:
            raise ValueError('Invalid or duplicate unnamed-scene-only missing key')
        seen.add(key)
        name = row.get('name')
        if not isinstance(name, str) or not name.lower().endswith('.anims'):
            raise ValueError('Unnamed-scene-only missing record must name an .anims path')
        scene_keys = row.get('sceneKeys')
        if (not isinstance(scene_keys, list) or len(scene_keys) != 1
                or not isinstance(scene_keys[0], str) or not scene_keys[0].startswith('depot:')):
            raise ValueError('Unnamed-scene-only missing record must have one unnamed scene key')
        if row.get('edgeRows') != 1:
            raise ValueError('Unnamed-scene-only missing record must record one edge row')
    character = evidence.get('absentCharacterization') or {}
    if (character.get('keys') != pop['allSceneReferencedMissingAnims']
            or character.get('namedKeys') != pop['sceneReferencedMissingAnims']
            or character.get('unnamedOnlyKeys') != pop['unnamedSceneOnlyMissingAnims']
            or character.get('unclassified') != 0):
        raise ValueError('Closed absent item characterization counts drift')
    review = character.get('reviewDistribution')
    if review != EXPECTED_ABSENT_REVIEW:
        raise ValueError('Closed absent item review distribution drift')
    if sum(review.values()) != character['keys']:
        raise ValueError('Closed absent item review distribution must sum to absent keys')


def validate_seam(report):
    """Fail unless the seam records a complete join with zero remaining and passing checks."""
    seam = report.get('seam')
    if not isinstance(seam, dict):
        raise ValueError('Missing seam block')
    if seam.get('joinComplete') is not True:
        raise ValueError('seam.joinComplete must be true after the full decoded census')
    if report.get('runtimeClaimsMade') is not False or seam.get('runtimeClaimsMade') is not False:
        raise ValueError('Seam and report must make no runtime claims')
    counts = report.get('counts') or {}
    if counts != EXPECTED_JOIN_COUNTS:
        raise ValueError('counts drift from the complete stock join')
    direct = seam.get('directCounts') or {}
    remaining = seam.get('remaining') or {}
    for seam_key, count_key in DIRECT_COUNT_KEYS.items():
        if direct.get(seam_key) != counts.get(count_key):
            raise ValueError(f'seam.directCounts.{seam_key} does not match counts.{count_key}')
    expected_remaining = {
        'animsets': counts.get('totalP5Animsets', 0) - counts.get('distinctAnimsets', 0),
        'pairs': counts.get('totalP5Pairs', 0) - counts.get('matchedPairs', 0),
        'events': counts.get('totalP5Events', 0) - counts.get('matchedEvents', 0),
    }
    if remaining != expected_remaining:
        raise ValueError('seam.remaining must equal totals minus joined counts')
    if remaining != {'animsets': 0, 'pairs': 0, 'events': 0}:
        raise ValueError('joinComplete=true requires zero remaining sets, pairs and events')
    _validate_population(seam, counts)
    _validate_rows(report)
    _validate_item_group(seam, 'openItems', SEAM_OPEN_ITEMS, 'open')
    _validate_item_group(seam, 'closedItems', SEAM_CLOSED_ITEMS, 'closed')
    _validate_schema_proof(seam['closedItems'])
    _validate_closed_population_evidence(seam)
    checks = seam.get('checks')
    if not isinstance(checks, list) or not checks:
        raise ValueError('seam.checks must not be empty')
    names = []
    for chk in checks:
        if not isinstance(chk, dict) or not chk.get('name'):
            raise ValueError('Invalid seam check entry')
        if chk.get('passed') is not True:
            raise ValueError('Seam check failed: ' + str(chk.get('name')))
        summary = chk.get('summary')
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError('Seam check missing summary: ' + str(chk.get('name')))
        names.append(chk['name'])
    if len(names) != len(set(names)):
        raise ValueError('Duplicate seam check name')
    missing = [name for name in REQUIRED_SEAM_CHECKS if name not in names]
    if missing:
        raise ValueError('Missing seam checks: ' + ', '.join(missing))
    extra = sorted(set(names) - set(REQUIRED_SEAM_CHECKS))
    if extra:
        raise ValueError('Unexpected seam checks: ' + ', '.join(extra))
    if seam.get('allChecksPassed') is not True:
        raise ValueError('seam.allChecksPassed must be true when every check passes')
    indirect = seam.get('indirectJoin')
    if not isinstance(indirect, dict):
        raise ValueError('seam.indirectJoin must record the indirect route study')
    expected_indirect = {
        'route': 'scene -> workspot -> anims (generic imports; no typed animset field on workWorkspotResource)',
        'study': 'planning/p6-indirect-reach.json',
        'newSetKey': EXPECTED_NEW_SET_KEY,
        'newSetName': EXPECTED_NEW_SET_NAME,
        **EXPECTED_P5_JOIN,
    }
    if indirect != expected_indirect:
        raise ValueError('seam.indirectJoin must equal the recorded 30-set indirect study values')
    return seam


def render_anim_join_markdown(report):
    c = report['counts']
    seam = report.get('seam') or {}
    direct = seam.get('directCounts') or {}
    remaining = seam.get('remaining') or {}
    closed_items = seam.get('closedItems') or []
    checks = seam.get('checks') or []
    host_classes = seam.get('incomingHostRootClasses') or {}
    population = seam.get('population') or {}
    lines = [
        '# P5 × P6 — Scene → Animation Event Join (Offline)',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`).",
        '- Joins named and unnamed scene resource edges (`.local/p6/scenes.sqlite`) to the full decoded census of every existing scene-referenced `.anims` set (`planning/p51-animset-census.json`), carrying every animation pair and every decoded event row (type, name, raw startFrame/durationFrames, chunk and offset) plus edge pair/event counts.',
        f"- **Seam status:** `joinComplete = {str(seam.get('joinComplete')).lower()}` — {len(seam.get('openItems') or [])} open items remain and {len(closed_items)} items are closed (`allChecksPassed = {str(seam.get('allChecksPassed')).lower()}`).",
        '',
        '## Summary',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Scene → existing `.anims` edge rows | {c['edges']:,} |",
        f"| Distinct scene copies importing an existing `.anims` set | {c['distinctScenes']:,} |",
        f"| Scenes with **1+** direct P6.1 quest callers | {c['scenesWithQuestCallers']:,} |",
        f"| Existing scene-referenced `.anims` sets joined | {c['distinctAnimsets']:,} of {c['totalP5Animsets']:,} ({_pct(c['distinctAnimsets'], c['totalP5Animsets'])}) |",
        f"| Decoded animation pairs joined | {c['matchedPairs']:,} of {c['totalP5Pairs']:,} ({_pct(c['matchedPairs'], c['totalP5Pairs'])}) |",
        f"| Decoded animation event records joined | {c['matchedEvents']:,} of {c['totalP5Events']:,} ({_pct(c['matchedEvents'], c['totalP5Events'])}) |",
        f"| Distinct event types | {c['distinctEventTypes']:,} |",
        '',
        '## Seam Status (`joinComplete: true`)',
        '',
        f"- `joinComplete`: `{str(seam.get('joinComplete')).lower()}`; `allChecksPassed`: `{str(seam.get('allChecksPassed')).lower()}`; `runtimeClaimsMade`: `{str(seam.get('runtimeClaimsMade')).lower()}`.",
        f"- Direct scene-import join: {direct.get('sceneImportEdges', 0):,} edges, {direct.get('distinctScenes', 0):,} scenes, {direct.get('scenesWithQuestCallers', 0):,} with quest callers, {direct.get('animsets', 0):,} of {direct.get('totalAnimsets', 0):,} sets, {direct.get('pairs', 0):,} of {direct.get('totalPairs', 0):,} pairs, {direct.get('events', 0):,} of {direct.get('totalEvents', 0):,} events.",
        f"- Remaining existing sets, pairs and events outside the join: {remaining.get('animsets', 0)}, {remaining.get('pairs', 0)}, {remaining.get('events', 0)}.",
    ]
    if population:
        lines.append(
            f"- Scene-referenced `.anims` keys absent in stock: {population.get('allSceneReferencedMissingAnims', 0):,} of "
            f"{population.get('allSceneReferencedAnimsKeys', 0):,} across all scene copies "
            f"({population.get('sceneReferencedMissingAnims', 0):,} of {population.get('sceneReferencedAnimsKeys', 0):,} "
            f"named-scene + {population.get('unnamedSceneOnlyMissingAnims', 0)} unnamed-scene-only); they have no provider "
            'and stay absent negative evidence, not unjoined existing sets.'
        )
    if host_classes:
        text = ', '.join(
            f"`{k}` {v:,}" for k, v in sorted(host_classes.items(), key=lambda kv: (-kv[1], kv[0]))
        )
        lines.append(f"- Incoming host roots to all {direct.get('totalAnimsets', 0):,} sets: {text}.")
    if closed_items:
        lines += ['', '### Closed Items', '']
        for item in closed_items:
            lines.append(
                f"- **{item.get('phase')}-scope · `{item.get('id')}`** (`{item.get('status')}` / `{item.get('state')}`, scope `{item.get('scope')}`): {item.get('title')}. {item.get('summary')}"
            )
    lines += [
        '',
        '### Seam Checks',
        '',
        '| Check | Passed | Evidence |',
        '| --- | :---: | --- |',
    ]
    for chk in checks:
        lines.append(f"| `{chk.get('name')}` | {'YES' if chk.get('passed') else 'NO'} | {chk.get('summary')} |")
    lines += [
        '',
        '## Event Type Breakdown (All Joined Pairs)',
        '',
        '| Event Type | Count |',
        '| --- | ---: |',
    ]
    for et, cnt in report['eventTypes']:
        lines.append(f'| `{et}` | {cnt:,} |')
    lines += [
        '',
        '## Top 25 Existing Sets by Scene References',
        '',
        '| Animset | Key | Pairs | Events | Scenes | Edge rows |',
        '| --- | --- | ---: | ---: | ---: | ---: |',
    ]
    for row in sorted(report['animsets'], key=lambda r: (-r.get('sceneCount', 0), r.get('animsetName') or '', r['animsetKey']))[:25]:
        lines.append(
            f"| `{row['animsetName']}` | `{row['animsetKey']}` | {row['pairCount']:,} | {row['eventCount']:,} | "
            f"{row.get('sceneCount', 0):,} | {row['sceneEdgeCount']:,} |"
        )
    lines += [
        '',
        '## Full Data',
        '',
        f"- All {c['distinctAnimsets']:,} joined sets and {c['edges']:,} scene edges are listed in `planning/p6-anim-join.json`.",
        f"- The complete decoded animation census is in `planning/p51-animset-census.json` ({c['totalP5Pairs']:,} pairs, {c['totalP5Events']:,} events) and explained in [P51_ANIMSET_CENSUS.md](P51_ANIMSET_CENSUS.md).",
        '',
        '## Limits',
        '',
    ]
    for lim in report['limits']:
        lines.append(f'- {lim}')
    lines.append('')
    return '\n'.join(lines)
