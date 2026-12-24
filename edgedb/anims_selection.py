"""Shared classification logic for cross-actor animation selection & lip-sync fallback tiers."""


def classify_anim_exposure(ca_row, lt_row, cls_review):
    """Assign one mutually exclusive static exposure tier to a missing .anims ID."""
    lookup = ca_row.get('lookup') or {}
    local_on_miss = ca_row.get('localOnMiss') or {}
    present = int(lookup.get('presentUses', 0))
    diff_missing = int(local_on_miss.get('differentMissing', 0))
    same_missing = int(local_on_miss.get('sameMissing', 0))
    out_of_range = int(local_on_miss.get('outOfRange', 0))
    has_twin = bool(lt_row and lt_row.get('twin'))
    ver_ev = (lt_row or {}).get('versionEvidence') or 'none'

    if cls_review not in ('priority', 'mixed'):
        return 'covered-control'
    if int(ca_row.get('actors', 0)) == 0:
        return 'non-scene-or-other'
    if present > 0 and diff_missing > 0:
        return 'cross-actor-direct'
    if has_twin and ver_ev in ('revision-only', 'direct-and-revision'):
        return 'direct-miss-confirmed-revision'
    if has_twin:
        return 'direct-miss-twin-unconfirmed'
    if same_missing > 0 or diff_missing > 0 or out_of_range > 0 or (lookup.keys() - {'presentUses'}):
        return 'direct-miss-no-twin'
    return 'non-scene-or-other'


def foreign_collisions(ca_row):
    """Extract distinct (scene, actor, voice, localKey) collisions from bindings."""
    out = []
    seen = set()
    for b in ca_row.get('bindings') or ():
        if b.get('local') != 'differentMissing':
            continue
        sig = (b.get('scene'), b.get('actor'), b.get('voice'), b.get('localKey'))
        if sig in seen:
            continue
        seen.add(sig)
        out.append({
            'scene': b.get('scene'),
            'role': b.get('role'),
            'actor': b.get('actor'),
            'name': b.get('name'),
            'voice': b.get('voice'),
            'lookup': b.get('lookup'),
            'localKey': b.get('localKey'),
            'events': int(b.get('events', 0)),
        })
    return out
