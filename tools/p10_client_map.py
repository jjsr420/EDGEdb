"""P10.2 independent sample client B: region/map viewer.

Written directly against the raw edgedb.service.dispatch() contract without
importing edgedb.p10_contract, EdgedbClient, or tools/p10_client_inspector.py.
Uses a distinct query mix (broad search + local filter, cursor-paginated edge
traversal at limit=1, and direct ValueError handling).
"""
from edgedb.service import dispatch


def _collect_edges(paths, action, catalog, key, scenario):
    edges = []
    cursor = 0
    while True:
        page = dispatch(
            paths,
            action,
            {'catalog': catalog, 'key': key, 'limit': 1, 'cursor': cursor, 'scenario': scenario},
        )
        edges.extend(page.get('matches', []))
        next_cursor = page.get('nextCursor')
        if next_cursor is None:
            break
        cursor = next_cursor
    return edges


def run_map_queries(paths, catalog='demo', scenario='sport'):
    caps = dispatch(paths, 'capabilities', {})

    # Different query shape: pull the full synthetic catalog page and filter locally.
    full_page = dispatch(paths, 'search', {'catalog': catalog, 'q': '', 'limit': 50, 'scenario': scenario})
    local_sport_matches = sorted(
        m['key']
        for m in full_page.get('matches', [])
        if 'sport' in ((m.get('key') or '') + ' ' + (m.get('name') or '')).lower()
    )

    node = dispatch(paths, 'inspect', {'catalog': catalog, 'key': 'material:sport', 'scenario': scenario})
    # Different traversal shape: cursor-paginated edge walking with limit=1.
    used_by_edges = _collect_edges(paths, 'usedBy', catalog, 'material:sport', scenario)
    uses_edges = _collect_edges(paths, 'uses', catalog, 'material:sport', scenario)

    broken = dispatch(paths, 'inspect', {'catalog': catalog, 'key': 'event:broken', 'scenario': scenario})
    unknown = dispatch(paths, 'inspect', {'catalog': catalog, 'key': 'effect:missing', 'scenario': 'unknown'})

    unsupported_rejected = False
    unsupported_message = ''
    try:
        dispatch(paths, 'deleteCatalog', {'catalog': catalog})
    except ValueError as exc:
        unsupported_rejected = True
        unsupported_message = str(exc)

    return {
        'client': 'region-map-viewer',
        'transport': 'raw-service-dispatch',
        'normalized': {
            'descriptorVersion': caps['descriptorVersion'],
            'schemaVersion': caps['schemaVersion'],
            'transportVersion': caps['transportVersion'],
            'readOnly': caps['readOnly'],
            'matchingKeys': local_sport_matches,
            'inspectedKey': node['key'],
            'inspectedResolution': node['resolution'],
            'usedByEdgeIds': sorted(e['id'] for e in used_by_edges),
            'brokenResolution': broken['resolution'],
            'brokenIssueCount': len(broken.get('issueDetails', [])),
            'unknownResolution': unknown['resolution'],
            'unsupportedRejected': unsupported_rejected,
        },
        'rawExtras': {
            'usesEdgeIds': sorted(e['id'] for e in uses_edges),
            'totalCatalogMatchesScanned': len(full_page.get('matches', [])),
            'unsupportedMessage': unsupported_message,
        },
    }
