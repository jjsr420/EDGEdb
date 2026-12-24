"""Pure helpers for Phase 5 offline analysis: P5.2 (behavior), P5.3 (effects), P5.4 (selectors)."""

BEHAVIOR_KINDS = ('workspot', 'rig', 'behavior', 'csv')
COVER_CSV_KEY = 'depot:628304274119368619'
EXPECTED_SELECTOR_BUCKETS = (
    'non-scene-or-other',
    'scene-cross-actor-direct',
    'scene-direct-miss-confirmed-revision',
    'scene-direct-miss-no-twin',
    'scene-direct-miss-twin-unconfirmed',
    'scene-mapped-covered',
)


def classify_effect_binding(path, roles, is_kerenzikov=False):
    """Assign a clear, role-based P5.3 category to a missing .effect resource."""
    p = (path or '').lower()
    if is_kerenzikov or 'kerenzikov' in p:
        return 'kerenzikov-vendor-control'
    role_set = set(roles or ())
    if 'scnSceneResource.effectDefinitions[].effect' in role_set:
        return 'scene-effect-definition'
    if 'gameEffectExecutor_VisualEffectAtInstigator.effect' in role_set:
        return 'gameplay-effect-executor'
    if 'worldEffectNode.effect' in role_set:
        return 'world-effect-node'
    if 'entEffectDesc.effect' in role_set:
        return 'entity-effect-desc'
    return 'effect-other'


def classify_behavior_item(kind, key, roles):
    """Assign a P5.2 category for workspot, rig, behavior, or anim-database csv items."""
    if kind == 'csv' and key == COVER_CSV_KEY:
        return 'cover-action-csv-separate'
    if kind == 'csv':
        return 'anim-database-csv'
    if kind == 'behavior':
        return 'ai-behavior-tree'
    if kind == 'workspot':
        return 'ai-action-workspot'
    if kind == 'rig':
        role_set = set(roles or ())
        if 'workWorkspotTree.finalAnimsets[].rig' in role_set:
            return 'workspot-rig'
        return 'animset-rig'
    return 'other-behavior'


def classify_selector_bucket(anim_row, trace_row):
    """Classify one missing .anims entry into a P5.4 selector-separation bucket."""
    tier = (trace_row or {}).get('tier')
    if tier == 'non-scene-or-other':
        return 'non-scene-or-other'
    if tier == 'covered-control':
        return 'scene-mapped-covered'
    if tier in (
        'cross-actor-direct',
        'direct-miss-confirmed-revision',
        'direct-miss-twin-unconfirmed',
        'direct-miss-no-twin',
    ):
        return 'scene-' + tier
    if (anim_row or {}).get('bindings') is None:
        return 'non-scene-or-other'
    return 'scene-unbucketed'


def summarize_lookup_pattern(lookup):
    """Summarize the lookup dictionary on a classify-anims entry into a compact label."""
    if not lookup:
        return 'none'
    keys = sorted(k for k, v in lookup.items() if v)
    return '+'.join(keys) if keys else 'none'


def summarize_local_on_miss(local_on_miss):
    """Summarize the localOnMiss dictionary into a compact branch label."""
    if not local_on_miss:
        return 'none'
    keys = sorted(k for k, v in local_on_miss.items() if v)
    return '+'.join(keys) if keys else 'none'
