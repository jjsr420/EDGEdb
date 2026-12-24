"""P10.2 independent sample client A: property inspector.

Never imports or reads tools/p10_client_map.py. Uses only edgedb.p10_contract.
"""
from edgedb.p10_contract import EdgedbClient


def run_inspector_queries(paths, catalog='demo', scenario='sport'):
    client = EdgedbClient(paths)
    caps = client.capabilities()
    search_res = client.search(catalog, q='sport', limit=10, scenario=scenario)
    inspect_res = client.inspect(catalog, key='material:sport', scenario=scenario)
    used_by_res = client.used_by(catalog, key='material:sport', scenario=scenario)
    broken_res = client.inspect(catalog, key='event:broken', scenario=scenario)
    unknown_res = client.inspect(catalog, key='effect:missing', scenario='unknown')
    unsupported_res = client.call('deleteCatalog', {'catalog': catalog})
    return {
        'client': 'property-inspector',
        'capabilities': caps,
        'search': search_res,
        'inspect': inspect_res,
        'usedBy': used_by_res,
        'brokenDiagnostic': broken_res,
        'unknownScenario': unknown_res,
        'unsupportedError': unsupported_res,
    }
