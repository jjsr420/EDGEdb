"""Pure constants and validators for the P6 indirect scene -> .anims reachability study.

Routes studied (stock251, import edges only, runtimeClaimsMade = false):
- W: named scene -> workWorkspotResource (.workspot) -> animAnimSet (.anims)
- E: named scene -> entEntityTemplate (.ent) -> .anims  (entry-point existence check)
- S: named scene -> scnSceneResource (.scene) -> .anims (nested scenes)

Typed-property proof comes from `.local/types/types.sqlite`: the animset-typed property
owners must exclude workWorkspotResource and entEntityTemplate, so both second hops are
generic imports, not typed animation selection fields.
"""

EXPECTED_POPULATION = {
    'namedScenes': 8612,
    'sceneReferencedAnimsKeys': 20824,
    'sceneReferencedExistingSets': 3509,
    'sceneReferencedMissingAnims': 17315,
}

EXPECTED_ROUTE_WORKSPOT = {
    'sceneWorkspotEdges': 44402,
    'distinctSceneWorkspotPairs': 22201,
    'distinctHosts': 2484,
    'workspotAnimEdgesFromHosts': 46118,
    'distinctTargets': 2517,
    'overlapWithSceneReferenced': 1868,
    'indirectOnlyKeys': 649,
    'indirectOnlyExisting': 648,
    'indirectOnlyMissing': 1,
}

EXPECTED_ROUTE_ENTITY = {
    'sceneEntityEdges': 0,
    'entityAnimEdges': 207800,
    'globalWorkspotAnimEdges': 99152,
}

EXPECTED_ROUTE_SUBSCENE = {
    'sceneSceneEdges': 1479,
    'distinctNestedSceneTargets': 906,
}

EXPECTED_P5_JOIN = {
    'indexedSets': 30,
    'indirectReachableSets': 5,
    'newSetsVsDirect': 1,
    'newPairs': 4,
    'newEvents': 8,
    'combinedSets': 6,
    'combinedPairs': 84,
    'combinedEvents': 601,
    'remainingSets': 24,
    'remainingPairs': 538,
    'remainingEvents': 3351,
}

# The one set the indirect route recovers beyond the direct scene join.
EXPECTED_NEW_SET_KEY = 'depot:8239717494808580561'
EXPECTED_NEW_SET_NAME = 'base\\animations\\vehicle\\special\\v_militech_wyvern\\av_militech_wyvern.anims'

TYPED_OWNERS_EXCLUDED = ('workWorkspotResource', 'entEntityTemplate')
TYPES_SOURCE = '.local/types/types.sqlite'


def validate_indirect_reach(report):
    """Fail unless the indirect reachability report is internally consistent and pinned."""
    if report.get('schema') != 'edgedb.indirect-reach.1':
        raise ValueError('indirect-reach schema mismatch')
    if report.get('runtimeClaimsMade') is not False:
        raise ValueError('indirect-reach must make no runtime claims')
    for key, value in EXPECTED_POPULATION.items():
        if report.get('population', {}).get(key) != value:
            raise ValueError(f'population.{key} drift: {report.get("population", {}).get(key)} != {value}')
    for key, value in EXPECTED_ROUTE_WORKSPOT.items():
        if report.get('routeWorkspot', {}).get(key) != value:
            raise ValueError(f'routeWorkspot.{key} drift')
    for key, value in EXPECTED_ROUTE_ENTITY.items():
        if report.get('routeEntity', {}).get(key) != value:
            raise ValueError(f'routeEntity.{key} drift')
    for key, value in EXPECTED_ROUTE_SUBSCENE.items():
        if report.get('routeSubscene', {}).get(key) != value:
            raise ValueError(f'routeSubscene.{key} drift')
    for key, value in EXPECTED_P5_JOIN.items():
        if report.get('p5Join', {}).get(key) != value:
            raise ValueError(f'p5Join.{key} drift')
    route_w = report['routeWorkspot']
    if route_w['overlapWithSceneReferenced'] + route_w['indirectOnlyKeys'] != route_w['distinctTargets']:
        raise ValueError('workspot route targets must split into overlap + indirect-only')
    if route_w['indirectOnlyExisting'] + route_w['indirectOnlyMissing'] != route_w['indirectOnlyKeys']:
        raise ValueError('indirect-only keys must split into existing + missing')
    p5 = report['p5Join']
    if p5['combinedSets'] != 5 + p5['newSetsVsDirect']:
        raise ValueError('combined sets must equal direct 5 plus new sets')
    if p5['combinedPairs'] != 80 + p5['newPairs']:
        raise ValueError('combined pairs must equal direct 80 plus new pairs')
    if p5['combinedEvents'] != 593 + p5['newEvents']:
        raise ValueError('combined events must equal direct 593 plus new events')
    if p5['remainingSets'] != p5['indexedSets'] - p5['combinedSets']:
        raise ValueError('remaining sets must equal 30 minus combined sets')
    if p5['remainingPairs'] != 622 - p5['combinedPairs']:
        raise ValueError('remaining pairs must equal 622 minus combined pairs')
    if p5['remainingEvents'] != 3952 - p5['combinedEvents']:
        raise ValueError('remaining events must equal 3,952 minus combined events')
    new_set = report.get('newSet') or {}
    if new_set.get('key') != EXPECTED_NEW_SET_KEY or new_set.get('name') != EXPECTED_NEW_SET_NAME:
        raise ValueError('newSet identity drift')
    typed = report.get('typedPropertyProof') or {}
    if typed.get('source') != TYPES_SOURCE:
        raise ValueError('typedPropertyProof.source drift')
    if typed.get('ownerCount') != 20 or typed.get('propertyCount') != 21:
        raise ValueError('typedPropertyProof counts drift (expected 20 owners / 21 properties)')
    for owner in TYPED_OWNERS_EXCLUDED:
        if owner in (typed.get('owners') or []):
            raise ValueError(f'{owner} must not be an animset-typed property owner')
    chains = report.get('exampleChains')
    if not isinstance(chains, list) or not chains:
        raise ValueError('exampleChains must list at least the wyvern chain')
    for chain in chains:
        if chain.get('newSetKey') != EXPECTED_NEW_SET_KEY:
            raise ValueError('exampleChains must reference the recovered set')
        for key in ('scenePath', 'hostPath', 'hostKey', 'sceneKey'):
            if not isinstance(chain.get(key), str) or not chain.get(key).strip():
                raise ValueError('exampleChain missing ' + key)
    return report
