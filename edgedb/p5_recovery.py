"""Pure helpers and invariants for offline P5.1-P5.4 recovery reports."""
from collections import Counter

EXPECTED_EFFECT_TARGETS = 14
EXPECTED_EFFECT_EDGES = 33
EXPECTED_EFFECT_HOSTS = 30
EXPECTED_SMART_PAIRS = 622
EXPECTED_SMART_ANIMSETS = 30
EXPECTED_ANIMGRAPH_LAYOUTS = 502
EXPECTED_ANIMGRAPH_COPIES = 533
EXPECTED_ANIMGRAPH_DISTINCT_KEYS = 526
EXPECTED_ANIMGRAPH_ZERO_IMPORT_COPIES = 483
EXPECTED_ANIMGRAPH_WITH_IMPORT_COPIES = 50
EXPECTED_ANIMGRAPH_IMPORTS_TOTAL = 114
EXPECTED_ANIMSET_TYPED_PROPERTIES = 21
EXPECTED_ANIMSET_TYPED_CLASSES = 20
EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES = (
    'Bool', 'C2dArray', 'CName', 'Color', 'ECookingPlatform', 'Float', 'Int16', 'Int32',
    'QsTransform', 'Quaternion', 'String', 'Uint32', 'Uint8', 'Vector3', 'Vector4',
    'animAnimDatabaseCollectionEntry', 'animAnimFeatureEntry', 'animAnimGraph',
    'animAnimNode_Base', 'animAnimNode_Root', 'animAnimVariableBool', 'animAnimVariableContainer',
    'animAnimVariableFloat', 'animAnimVariableInt', 'animAnimVariableQuaternion',
    'animAnimVariableTransform', 'animAnimVariableVector', 'animFloatTrackInfo',
    'animGenericAnimDatabase', 'animGenericAnimDatabase_AnimationData',
    'animGenericAnimDatabase_DatabaseRow', 'animIRigIkSetup', 'animPoseInfoLogger',
    'animPoseInfoLoggerEntry', 'animPoseLink', 'animRig', 'animRigPart', 'animRigPartBone',
    'animRigPartBoneTree', 'animRigRetarget', 'animTransformIndex', 'animTransformMask',
    'physicsRagdollBodyInfo', 'physicsRagdollBodyNames', 'physicsRagdollBodyPartE',
    'physicsRagdollShapeType', 'redTagList',
)
EXPECTED_ANIMGRAPH_REACHABLE_CLASSES = len(EXPECTED_ANIMGRAPH_REACHABLE_CLASS_NAMES)
EXPECTED_DIMENSIONS = 9
EXPECTED_BEHAVIOR_RESOURCES = 53
EXPECTED_BEHAVIOR_EDGES = 124


def derive_fps(num_frames, duration):
    """Derive effective FPS from decoded animBuffer numFrames and duration."""
    if num_frames is None or duration is None:
        return None
    nfi = int(num_frames)
    durf = float(duration)
    if nfi <= 1 or durf <= 0.0:
        return None
    return round((nfi - 1) / durf, 1)


def summarize_dimension_resolution(selector):
    """Build per-dimension resolution records for all 9 separated dimensions."""
    dims = selector['dimensions']
    if len(dims) != EXPECTED_DIMENSIONS:
        raise ValueError(f'Expected {EXPECTED_DIMENSIONS} selector dimensions, got {len(dims)}')

    specs = [
        (
            'bodyType',
            'absent-unobserved',
            'No explicit bodyType field exists in classify-anims, trace-anims-selection, or p5-motion-index.',
            {'explicitBodyTypeField': dims['bodyType']['explicitBodyTypeField']},
            'Runtime character/body-type selection is unobserved offline.',
        ),
        (
            'sceneSelection',
            'partially-resolved',
            'Scene vs non-scene IDs, actor/player role counts, and static flags are separated from stock tables.',
            {
                'sceneIds': dims['sceneSelection']['sceneIds'],
                'nonSceneIds': dims['sceneSelection']['nonSceneIds'],
                'actorRows': dims['sceneSelection']['actorRows'],
                'mappedRoles': dims['sceneSelection']['mappedRoles'],
            },
            'Live quest/scene branch evaluation is unobserved offline.',
        ),
        (
            'controllerHost',
            'partially-resolved',
            'Non-scene animation host classes (components, variables, workspots, setup/map/drone IDs) are mapped.',
            {
                'components': dims['controllerHost']['components'],
                'setupIds': dims['controllerHost']['setupIds'],
                'workspotIds': dims['controllerHost']['workspotIds'],
                'variableIds': dims['controllerHost']['variableIds'],
            },
            'Runtime component activation and live state-machine host ownership are unobserved offline.',
        ),
        (
            'rigSelection',
            'partially-resolved',
            'Rig name groups, competing groups, rig comparisons, and P5.5 facial target pairs are counted.',
            {
                'rigNameGroups': dims['rigSelection']['rigNameGroups'],
                'competingGroups': dims['rigSelection']['competingGroups'],
                'unresolvedRigGroups': dims['rigSelection']['unresolvedRigGroups'],
                'rigComparisons': dims['rigSelection']['rigComparisons'],
            },
            'Runtime rig fallback order inside unshipped .anims sets is unobserved offline.',
        ),
        (
            'activeSetState',
            'partially-resolved',
            'Animation sets, empty sets, competing groups, explicit priorities, and graph variable counts are indexed.',
            {
                'animationSets': dims['activeSetState']['animationSets'],
                'emptySets': dims['activeSetState']['emptySets'],
                'competingGroups': dims['activeSetState']['competingGroups'],
                'explicitPackagePriorities': dims['activeSetState']['explicitPackagePriorities'],
                'explicitWorkspotPriorities': dims['activeSetState']['explicitWorkspotPriorities'],
                'variablesInGraphs': dims['activeSetState']['variablesInGraphs'],
            },
            'Live active-set stacking and runtime variable values are unobserved offline.',
        ),
        (
            'sceneOverrideAlternatives',
            'partially-resolved',
            'Pairs with alternatives, coexisting clips, workspots, and variable priority ranges are indexed.',
            {
                'pairsWithAlternatives': dims['sceneOverrideAlternatives']['pairsWithAlternatives'],
                'pairsWithCoexisting': dims['sceneOverrideAlternatives']['pairsWithCoexisting'],
                'pairsWithWorkspots': dims['sceneOverrideAlternatives']['pairsWithWorkspots'],
                'pairsWithVaryingPriority': dims['sceneOverrideAlternatives']['pairsWithVaryingPriority'],
            },
            'Which competing override wins at runtime is unobserved offline.',
        ),
        (
            'facialAnimation',
            'offline-resolved-scoped',
            'The two P5.5 facial animation targets and their shipped peer bindings are pinned directly.',
            {
                'targetCount': len(dims['facialAnimation']['rows']),
                'keys': [row['key'] for row in dims['facialAnimation']['rows']],
            },
            'In-game facial blend playback is outside offline scope.',
        ),
        (
            'voiceSelection',
            'partially-resolved',
            'Voice-miss, scene-miss, present-uses, absent-uses, and map entries are separated across 23,342 actor rows.',
            {
                'ids': dims['voiceSelection']['counts']['ids'],
                'actorRows': dims['voiceSelection']['counts']['actorRows'],
                'sceneMiss': dims['voiceSelection']['counts']['sceneMiss'],
                'voiceMiss': dims['voiceSelection']['counts']['voiceMiss'],
                'presentUses': dims['voiceSelection']['counts']['presentUses'],
                'absentUses': dims['voiceSelection']['counts']['absentUses'],
            },
            'Runtime locale/voiceover bank dispatch is unobserved offline.',
        ),
        (
            'lipsyncSelection',
            'partially-resolved',
            'Lipsync twin coverage across all 17,520 IDs is classified (covered, covered+revision, revision, no-twin, not-scene-request, unmapped-twin).',
            {
                'ids': dims['lipsyncSelection']['totals']['ids'],
                'withTwin': dims['lipsyncSelection']['totals']['withTwin'],
                'withTwinInMap': dims['lipsyncSelection']['totals']['withTwinInMap'],
                'classes': dims['lipsyncSelection']['totals']['classes'],
            },
            'Runtime lipsync fallback when a twin is unmapped or revised is unobserved offline.',
        ),
    ]

    rows = []
    status_counts = Counter()
    for name, status, summary, evidence, limit in specs:
        status_counts[status] += 1
        rows.append({
            'dimension': name,
            'status': status,
            'summary': summary,
            'evidence': evidence,
            'remainingLimit': limit,
        })
    return {
        'dimensionCount': len(rows),
        'statusCounts': dict(sorted(status_counts.items())),
        'dimensions': rows,
        'runtimeClaimsMade': False,
    }


def render_markdown(report):
    """Render concise human-readable markdown for docs/P5_RECOVERY.md."""
    p51 = report['p5_1_smartObjectCr2w']
    p52 = report['p5_2_behaviorHosts']
    p53 = report['p5_3_effectHosts']
    p54 = report['p5_4_dimensionResolution']

    lines = [
        '# Phase 5 Offline Recovery (`P5.1`–`P5.4`)',
        '',
        'Strictly offline read-only extraction from pinned stock PC `2.51` (`' + report['catalog'] + '`, snapshot `' + report['snapshot'][:12] + '...`).',
        'Built from decoded stock data without a live run; no save access and no mods. No runtime claims. Phase 5 is complete by owner direction.',
        '',
        '## P5.3 — 14 Non-Kerenzikov Priority `.effect` Hosts',
        '',
        f"- Targets: **{p53['targetCount']}** missing `.effect` IDs (`providers = 0` for all 14).",
        f"- Shipped incoming edges: **{p53['edgeCount']}** across **{p53['uniqueHostCount']}** unique decoded host resources (**{p53['bindingChunkCount']}** chunk-field bindings).",
        "- Direct internal `.effect` sound/material-parameter tracks: **absent-no-provider** (0/14 shipped).",
        '- Host-side fields actually recovered:',
    ]
    for cls, cnt in sorted(p53['bindingClasses'].items()):
        lines.append(f'  - `{cls}`: **{cnt}** binding(s)')
    lines += [
        f"- `entEffectDesc.compiledEffectInfo`: present on **{p53['entEffectDescWithCompiledInfo']}** chunks (`eventsSortedByRUID`, `placementInfos`, `placementTags`, `componentNames`, relative positions/rotations); zero sound or material-parameter fields.",
        "- `gameEffectSet`: `piercing_grenade_body_pierce_effect.es` `effects[0]` tag=`pierce`, executors=`VisualEffectAtInstigator` x2 + `HitReaction`; zero sound or material-parameter fields.",
        f"- `scnSceneResource`: `q110_08a_agent.scene` (+ 3 versions) `effectDefinitions[1]` → `effectInstances[1]`; separate `questAudioMixNodeType` signposts recorded as non-direct audio context (**{p53['sceneAudioMixSignpostCount']}** nodes in main scene).",
        "- `worldEffectNode`: only `debugName`, `sourcePrefabHash`, and `effect`; zero sound or material-parameter fields.",
        '',
        '## P5.1 — Smart-Object CR2W Recovery (622 Pairs)',
        '',
        f"- Unique decoded `.anims` hosts: **{p51['uniqueAnimsetCount']}** covering **{p51['pairCount']}** smart-object pairs.",
        f"- Derived frame rate `(numFrames - 1) / duration`: recovered on **{p51['pairsWithDerivedFps']} / {p51['pairCount']}** pairs (`30.0 fps`: {p51['fpsDistribution'].get('30.0', 0)} pairs).",
        f"- Explicit `animAnimation.tags`: present on **{p51['pairsWithTags']} / {p51['pairCount']}** pairs (tag counts: `{p51['tagCounts']}`).",
        '- Sync-slot chunk classes in those 30 animsets: **' + str(p51['syncChunkCount']) + '** (genuinely absent).',
        f"- Incoming host edges to the 30 `.anims` sets: **{p51['incomingHostEdgeCount']}** (`direct animAnimGraph hosts: {p51['directAnimGraphHostCount']}` — `{p51['incomingHostRootClasses']}`).",
        '- Structured `animAnimEvent_*` extra scalar payload fields recovered across the 30 animsets:',
    ]
    for cls, flds in sorted(p51['eventPayloadFields'].items()):
        if flds:
            lines.append(f'  - `{cls}`: `{flds}`')
    lines += [
        f"- Closed P5-scope item (`P5.1-graph-ownership`, `closed` / `mis-scoped`): `animAnimGraph` is a pose graph with no animset-typed property or property path. None of {p51['animGraphSchemaProof']['animSetTypedProperties']} `animAnimSet`-typed properties across {p51['animGraphSchemaProof']['animSetTypedClasses']} classes belongs to `animAnimGraph` or its {p51['animGraphSchemaProof']['animGraphReachableClasses']} reachable classes (live schema query; the full sorted class list and traversal rule are recorded in `animGraphSchemaProof`); the additional-anim-database path ends without an animset reference. Of {p51['animGraphImportEvidence']['copies']} decoded `animAnimGraph` copies ({p51['animGraphImportEvidence']['layouts']} layouts, {p51['animGraphImportEvidence']['distinctKeys']} distinct keys), {p51['animGraphImportEvidence']['copiesWithZeroImports']} have `imports = 0` and {p51['animGraphImportEvidence']['copiesWithImports']} carry {p51['animGraphImportEvidence']['importsTotal']} imports total; zero animset ownership is expected.",
        '- Closed P5-scope items (none open): `P5.1-animset-population-coverage` (`population-census`: full decoded census of all 3,509 existing scene-referenced sets — 35,605 entries, 35,604 distinct pairs, 86,659 events, 43,801 scene edges — in `planning/p51-animset-census.json` and `docs/P51_ANIMSET_CENSUS.md`; the 30-set/622-pair index above remains the smart-object sample) and `P5.1-scene-anims-absent-in-stock` (`absent-characterized`: 17,320 of 20,829 scene-referenced `.anims` keys across all scene copies have no provider — 17,315 named-scene of 20,824 + 5 unnamed-only — all classified in `planning/p51-closure.json`; absent negative evidence, not unjoined existing sets). The P5 × P6 scene join is complete (`seam.joinComplete = true`, zero remaining) in `planning/p6-anim-join.json`; see also `planning/p5-exit.json`.',
        '',
        '## P5.4 — Per-Dimension Resolution (9 Dimensions)',
        '',
        f"- Total dimensions: **{p54['dimensionCount']}** (`{p54['statusCounts']}`).",
        '',
        '| Dimension | Status | Offline Evidence |',
        '| --- | --- | --- |',
    ]
    for row in p54['dimensions']:
        lines.append(f"| `{row['dimension']}` | `{row['status']}` | {row['summary']} |")
    lines += [
        '',
        '## P5.2 — Behavior & AI Host Recovery (53 Resources)',
        '',
        f"- Missing resources: **{p52['resourceCount']}** (`providers = 0` for all {p52['missingResourceCount']}).",
        f"- Shipped incoming edges: **{p52['edgeCount']}** across **{p52['uniqueHostCount']}** unique hosts.",
        f"- Edge counts by category: `{p52['edgesByCategory']}`.",
        f"- Decoded host binding chunks: **{p52['bindingChunkCount']}** across **{p52['decodedEdgeCount']}** decoded edges (`{p52['bindingClasses']}`).",
        f"- Weight values observed in wrapper evidence: `{p52['weightedChoiceEvidence']['weightValuesObserved']}` (`probabilitiesDecoded = {p52['weightedChoiceEvidence']['probabilitiesDecoded']}`, `runtimeChoiceObserved = {p52['weightedChoiceEvidence']['runtimeChoiceObserved']}`).",
        '- Remaining limits: live AI equipment constraints, combat-role dispatch, and weighted-probability selection are unobserved offline.',
        '',
    ]
    return '\n'.join(lines)
