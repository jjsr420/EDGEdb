"""Shared population and wording for the stock 2.51 appearance reference trace."""

CLASSES = ('world-sector', 'tweakdb-character', 'menu-preset', 'unreferenced')
CLASS_NAMES = {
    'world-sector': 'Streaming-sector reachable',
    'tweakdb-character': 'Character-record reachable',
    'menu-preset': 'Main-menu preset',
    'unreferenced': 'Owner unreferenced',
}


def select_keys(missing, traces):
    """Return missing .app resources that have a classified import trace."""
    rows = missing.items() if isinstance(missing, dict) else ((x['key'], x) for x in missing)
    selected = {}
    for key, item in rows:
        if item['kind'] != 'app':
            continue
        trace = traces['byID'].get(key)
        if not trace or not trace['slots']:
            raise ValueError('Missing appearance trace for ' + key)
        selected[key] = item
    return selected


def _n(value, singular, plural=None):
    return f"{value:,} {'%s' % singular if value == 1 else (plural or singular + 's')}"


def _body(row):
    slots = _n(row['slots'], 'import slot')
    owners = _n(row['ownerKeys'], 'owner template', 'owner templates')
    fields = _n(row['fieldBindings'], 'field binding')
    if row['cls'] == 'menu-preset':
        presets = _n(row['ownerKeys'], 'preset')
        edges = _n(row['incomingEdges'], 'edge row')
        return (f"Stock gameuiCharacterCustomizationPreset presets directly reference this appearance in "
                f"headGroups[].customization[].resource fields: {slots} across {presets} ({fields}). "
                f"Archive links from base\\gameplay\\gui\\cp_2077.inkgamesettings reach "
                f"{row['incomingOwnerKeys']} of {row['ownerKeys']} presets ({edges}).")
    prefix = (f"Stock entity templates directly reference this appearance in appearances[].appearanceResource "
              f"fields: {slots} across {owners} ({fields}).")
    if row['appearanceEntries']:
        entries = (f" {row['matchingEntries']:,} of {row['appearanceEntries']:,} appearance entries in those "
                   f"templates target it.")
    else:
        entries = ''
    if row['reachable']:
        if row['incomingOwnerKeys']:
            edges = _n(row['incomingEdges'], 'edge row')
            tail = (f" {row['incomingOwnerKeys']} of {row['ownerKeys']} owner templates have incoming archive "
                    f"links from streaming sectors ({edges}).")
        else:
            refs = _n(row['tdbRefs'], 'resource reference')
            tail = (f" TweakDB Character records reference {row['tdbOwnerKeys']} of those templates at {refs}.")
        return prefix + entries + tail
    return prefix + entries + ' No stored archive edge or TweakDB record reaches those owner templates.'


def _legacy_note(row):
    return ('Legacy appearance file under to_be_removed. '
            if '\\to_be_removed\\' in (row.get('path') or '').lower() else '')


def classification_reason(row):
    """Return the classification reason for one missing appearance resource."""
    tail = ('The referencing owner and selected appearance must load for a request.'
            if row['reachable'] else
            'This is stored direct-field exposure only; owner loading and selected appearance remain unproven.')
    return _legacy_note(row) + _body(row) + ' ' + tail


def reference_summary(row):
    """Return the evidence behavior summary and focus for one missing appearance resource."""
    tail = ('The active owner, runtime activation and visible outcome remain unverified.'
            if row['reachable'] else
            'This is stored direct-field exposure only; runtime loading and visible outcome remain unverified.')
    return _legacy_note(row) + _body(row) + ' ' + tail
