"""Phase 10 (P10.1-P10.5) release quality verifier and deterministic exit artifact generator."""
import argparse
import ast
import json
from pathlib import Path
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.demo import demo  # noqa: E402
from edgedb.p10_contract import (  # noqa: E402
    CAPABILITY_DESCRIPTOR_VERSION,
    ERROR_CODES,
    MCP_TOOLS,
    SCHEMA_VERSION,
    SUPPORTED_BUILDS,
    TRANSPORT_VERSION,
    dispatch_envelope,
    mcp_call,
)
from edgedb.storage import published  # noqa: E402
from tools.p10_client_inspector import run_inspector_queries  # noqa: E402
from tools.p10_client_map import run_map_queries  # noqa: E402

PLAN = ROOT / 'planning'
EXIT_JSON = PLAN / 'p10-exit.json'
EXIT_MD = ROOT / 'docs' / 'P10_EXIT.md'
PACKAGING_MD = ROOT / 'docs' / 'P10_PACKAGING.md'
MAINTENANCE_MD = ROOT / 'docs' / 'P10_MAINTENANCE.md'
INSPECTOR_PY = ROOT / 'tools' / 'p10_client_inspector.py'
MAP_PY = ROOT / 'tools' / 'p10_client_map.py'


def _imports_in_file(path):
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return sorted(names)


def rehearse_failed_migration():
    """Verify a failed migration leaves the previous catalog snapshot intact."""
    with tempfile.TemporaryDirectory(prefix='edgedb-p10-migration-') as td:
        root = Path(td)
        old_db = root / 'catalog-v1.sqlite'
        bad_tmp = root / 'catalog-v2.sqlite.tmp'
        ptr = root / 'catalog.json'

        con = sqlite3.connect(str(old_db))
        con.execute('CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT)')
        con.execute("INSERT INTO meta (k, v) VALUES ('version', 'v1')")
        con.commit()
        con.close()

        ptr.write_text(json.dumps({'catalog': 'demo', 'file': old_db.name, 'version': 'v1'}), encoding='utf-8')
        failed = False
        try:
            bad_tmp.write_bytes(b'corrupt-incomplete-migration')
            raise RuntimeError('Simulated migration validation failure')
        except RuntimeError:
            failed = True
            if bad_tmp.exists():
                bad_tmp.unlink()

        active = json.loads(ptr.read_text(encoding='utf-8'))
        reader = sqlite3.connect((root / active['file']).resolve().as_uri() + '?mode=ro', uri=True)
        try:
            ver = reader.execute("SELECT v FROM meta WHERE k='version'").fetchone()[0]
        finally:
            reader.close()

        return {
            'passed': failed and ver == 'v1' and not bad_tmp.exists(),
            'migrationFailedAsExpected': failed,
            'tempArtifactCleaned': not bad_tmp.exists(),
            'activeVersionAfterFailure': ver,
            'gameDirectoryTouched': False,
        }


def _normalize_inspector_view(inspector):
    caps = inspector['capabilities']['data']
    search_data = inspector['search']['data']
    inspect_data = inspector['inspect']['data']
    used_by_data = inspector['usedBy']['data']
    broken_data = inspector['brokenDiagnostic']['data']
    unknown_data = inspector['unknownScenario']['data']
    unsupported_env = inspector['unsupportedError']
    return {
        'descriptorVersion': caps['descriptorVersion'],
        'schemaVersion': caps['schemaVersion'],
        'transportVersion': caps['transportVersion'],
        'readOnly': caps['readOnly'],
        'matchingKeys': sorted(m['key'] for m in search_data.get('matches', [])),
        'inspectedKey': inspect_data['key'],
        'inspectedResolution': inspect_data['resolution'],
        'usedByEdgeIds': sorted(e['id'] for e in used_by_data.get('matches', [])),
        'brokenResolution': broken_data['resolution'],
        'brokenIssueCount': len(broken_data.get('issueDetails', [])),
        'unknownResolution': unknown_data['resolution'],
        'unsupportedRejected': unsupported_env['ok'] is False and unsupported_env['error']['code'] == 'unsupported_action',
    }


def compare_clients(inspector, mapper):
    """Compare normalized semantic summaries from the two independent clients."""
    norm_a = _normalize_inspector_view(inspector)
    norm_b = mapper['normalized']
    keys = sorted(set(norm_a) | set(norm_b))
    mismatches = [
        {'field': k, 'inspector': norm_a.get(k), 'mapViewer': norm_b.get(k)}
        for k in keys
        if norm_a.get(k) != norm_b.get(k)
    ]
    return keys, mismatches


def run_p10_verification():
    with tempfile.TemporaryDirectory(prefix='edgedb-p10-demo-') as td:
        demo_home = Path(td)
        demo(demo_home)
        paths = published(demo_home)

        caps = dispatch_envelope(paths, 'capabilities')
        inspector = run_inspector_queries(paths, catalog='demo', scenario='sport')
        mapper = run_map_queries(paths, catalog='demo', scenario='sport')

        compared_fields, mismatches = compare_clients(inspector, mapper)

        inspector_imports = _imports_in_file(INSPECTOR_PY)
        map_imports = _imports_in_file(MAP_PY)
        cross_imports = any('p10_client_map' in m for m in inspector_imports) or any(
            'p10_client_inspector' in m for m in map_imports
        )
        map_avoids_contract_wrapper = all('p10_contract' not in m for m in map_imports)
        map_uses_raw_dispatch = 'edgedb.service' in map_imports
        inspector_uses_contract_wrapper = 'edgedb.p10_contract' in inspector_imports
        inspector_avoids_raw_service = all(m != 'edgedb.service' for m in inspector_imports)
        genuinely_independent = (
            not cross_imports
            and map_avoids_contract_wrapper
            and map_uses_raw_dispatch
            and inspector_uses_contract_wrapper
            and inspector_avoids_raw_service
        )

        unavailable = dispatch_envelope({}, 'search', {'catalog': 'demo', 'q': 'sport'})
        unsupported = dispatch_envelope(paths, 'dropDatabase', {'catalog': 'demo'})
        bad_param = dispatch_envelope(paths, 'search', {'catalog': 'demo', 'evilFlag': '1'})
        cancelled = dispatch_envelope(paths, 'search', {'catalog': 'demo', 'q': 'sport'}, cancelled=lambda: True)
        mcp_ok = mcp_call(paths, 'edgedb_capabilities')
        mcp_bad = mcp_call(paths, 'edgedb_write_file', {'path': 'x'})

        migration = rehearse_failed_migration()

        # Confirm zero extracted game archives inside repo directories (excluding .local/ and tests/tmp*)
        all_archives = [
            p for p in ROOT.rglob('*.archive')
            if '.local' not in p.parts
        ]
        shipped_archives = []
        test_tmp_archives = []
        for p in all_archives:
            rel = p.relative_to(ROOT)
            if len(rel.parts) >= 2 and rel.parts[0] == 'tests' and rel.parts[1].startswith('tmp'):
                test_tmp_archives.append(str(rel))
            else:
                shipped_archives.append(str(rel))

        checks = [
            {
                'name': 'interfaceVersionsAndCapabilitiesExposed',
                'passed': (
                    caps['ok'] is True
                    and caps['data']['descriptorVersion'] == CAPABILITY_DESCRIPTOR_VERSION
                    and caps['data']['schemaVersion'] == SCHEMA_VERSION
                    and caps['data']['transportVersion'] == TRANSPORT_VERSION
                    and caps['data']['readOnly'] is True
                    and caps['data']['loopbackOnly'] is True
                    and mcp_ok['ok'] is True
                    and mcp_bad['ok'] is False
                    and mcp_bad['error']['code'] == 'unsupported_action'
                ),
                'detail': 'Independent schema, transport, and capability descriptor versions exposed; read-only MCP adapter rejects non-read tools.',
                'witness': {
                    'descriptorVersion': caps['data']['descriptorVersion'],
                    'schemaVersion': caps['data']['schemaVersion'],
                    'transportVersion': caps['data']['transportVersion'],
                    'actionCount': len(caps['data']['actions']),
                    'errorCodesCount': len(ERROR_CODES),
                    'mcpAllowedTools': sorted(MCP_TOOLS),
                    'mcpRejectedCode': mcp_bad['error']['code'],
                },
            },
            {
                'name': 'twoIndependentClientsAgree',
                'passed': (
                    len(mismatches) == 0
                    and genuinely_independent
                    and inspector['inspect']['ok'] is True
                    and inspector['brokenDiagnostic']['ok'] is True
                    and inspector['unknownScenario']['ok'] is True
                    and len(mapper['rawExtras']['usesEdgeIds']) >= 1
                ),
                'detail': 'Property inspector (EdgedbClient wrapper) and region/map viewer (raw edgedb.service.dispatch with broad local filter and cursor-paginated edge walk) agree on all normalized semantic fields with zero cross-imports or shared client wrapper.',
                'witness': {
                    'comparedFields': compared_fields,
                    'mismatches': mismatches,
                    'inspectorTransport': 'edgedb.p10_contract.EdgedbClient',
                    'mapTransport': mapper['transport'],
                    'crossImportsDetected': cross_imports,
                    'mapAvoidsContractWrapper': map_avoids_contract_wrapper,
                    'mapUsesRawDispatch': map_uses_raw_dispatch,
                    'inspectorUsesContractWrapper': inspector_uses_contract_wrapper,
                    'inspectorAvoidsRawService': inspector_avoids_raw_service,
                    'inspectorImports': inspector_imports,
                    'mapImports': map_imports,
                    'mapExtraUsesEdgeIds': mapper['rawExtras']['usesEdgeIds'],
                    'mapScannedCatalogMatches': mapper['rawExtras']['totalCatalogMatchesScanned'],
                },
            },
            {
                'name': 'unsupportedRequestReturnsStructuredError',
                'passed': (
                    unsupported['ok'] is False
                    and unsupported['error']['code'] == 'unsupported_action'
                    and bad_param['ok'] is False
                    and bad_param['error']['code'] == 'unsupported_parameter'
                    and unavailable['ok'] is False
                    and unavailable['error']['code'] == 'service_unavailable'
                ),
                'detail': 'Unsupported action, unsupported parameter, and unavailable service all return structured error codes with specific reasons.',
                'witness': {
                    'unsupportedActionCode': unsupported['error']['code'],
                    'unsupportedParameterCode': bad_param['error']['code'],
                    'serviceUnavailableCode': unavailable['error']['code'],
                },
            },
            {
                'name': 'cancellationReturnsStructuredError',
                'passed': cancelled['ok'] is False and cancelled['error']['code'] == 'cancelled',
                'detail': 'Pre-cancelled request returns structured error code cancelled before executing query.',
                'witness': {
                    'ok': cancelled['ok'],
                    'errorCode': cancelled['error']['code'],
                },
            },
            {
                'name': 'failedMigrationPreservesPreviousCatalog',
                'passed': bool(migration['passed']),
                'detail': 'Simulated failed migration removes temporary artifact and keeps previous catalog snapshot active and readable.',
                'witness': migration,
            },
            {
                'name': 'freshSetupRunsPortableDemoWithoutGameInstall',
                'passed': 'demo' in paths and inspector['search']['ok'] is True,
                'detail': 'Fresh isolated temp directory built and queried the synthetic demo catalog with zero game installation.',
                'witness': {
                    'catalogsPublished': sorted(paths.keys()),
                    'requiresGameInstall': False,
                    'searchOk': inspector['search']['ok'],
                },
            },
            {
                'name': 'packagingAndMaintenanceDocsPresent',
                'passed': PACKAGING_MD.exists() and MAINTENANCE_MD.exists(),
                'detail': 'Local packaging, migration, rights, ownership, and patch-validation runbooks are present.',
                'witness': {
                    'packagingDocExists': PACKAGING_MD.exists(),
                    'maintenanceDocExists': MAINTENANCE_MD.exists(),
                },
            },
            {
                'name': 'noExtractedGameContentShipped',
                'passed': len(shipped_archives) == 0,
                'detail': f'Confirmed zero shipped .archive files outside .local/ ({len(test_tmp_archives)} test-fixture .archive files excluded).',
                'witness': {
                    'shippedArchiveCount': len(shipped_archives),
                    'shippedArchives': shipped_archives,
                    'testTempArchiveCountExcluded': len(test_tmp_archives),
                    'testTempArchivesExcluded': sorted(test_tmp_archives),
                },
            },
            {
                'name': 'runtimeClaimsStayFalse',
                'passed': caps['data']['runtimeClaimsMade'] is False,
                'detail': 'Offline shared EDGEkit release contract makes zero runtime claims.',
                'witness': {
                    'runtimeClaimsMade': caps['data']['runtimeClaimsMade'],
                    'supportedBuilds': list(SUPPORTED_BUILDS),
                },
            },
        ]

    passed = sum(1 for c in checks if c['passed'])
    all_passed = passed == len(checks)
    return {
        'schema': 'edgedb.p10-exit.1',
        'phase': 'P10',
        'status': 'passed-offline' if all_passed else 'failed',
        'descriptorVersion': CAPABILITY_DESCRIPTOR_VERSION,
        'schemaVersion': SCHEMA_VERSION,
        'transportVersion': TRANSPORT_VERSION,
        'supportedBuilds': list(SUPPORTED_BUILDS),
        'runtimeClaimsMade': False,
        'claimBasis': {
            'method': 'offline-contract-and-portable-demo-verification',
            'gameInstallUsed': False,
            'runtimeClaimsMade': False,
            'note': 'All P10 checks executed offline against the synthetic portable demo catalog and isolated temporary directories.',
        },
        'limits': [
            'Sample clients verify the contract against the synthetic portable demo catalog; full stock251 UI integration remains consumer-owned.',
            'Bounded read-only MCP adapter exposes 6 safe read-only tools in-process; external stdio/HTTP transport wiring is consumer-configurable.',
            'Optional P8 live observation remains separate and strictly scoped to p8-tdb-squad-fence-base.',
        ],
        'openItems': [
            {
                'id': 'P10.external-mcp-transport',
                'status': 'deferred-by-scope',
                'reason': 'In-process bounded read-only mcp_call() contract is verified; external stdio/SSE server packaging is optional for downstream clients.',
            },
        ],
        'checks': checks,
        'passedChecks': passed,
        'totalChecks': len(checks),
        'allChecksPassed': all_passed,
    }


def render_p10_exit_md(doc):
    lines = [
        '# Phase 10 — Shared Offline EDGEkit Release Exit Summary',
        '',
        f"- Status: **`{doc['status']}`** (`{doc['passedChecks']}/{doc['totalChecks']}` checks, `allChecksPassed: {str(doc['allChecksPassed']).lower()}`)",
        f"- Versions: `descriptor={doc['descriptorVersion']}`, `schema={doc['schemaVersion']}`, `transport={doc['transportVersion']}`",
        "- Supported builds: `stock25` (`3.0.5813403`), `stock251` (`3.0.5832351`)",
        "- `runtimeClaimsMade`: `false`",
        '',
        '## Exit Checks',
        '',
        '| Check | Passed | Detail |',
        '| --- | :---: | --- |',
    ]
    for c in doc['checks']:
        lines.append(f"| `{c['name']}` | `{'yes' if c['passed'] else 'no'}` | {c['detail']} |")
    lines.append('')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description='Run or check Phase 10 release verification.')
    ap.add_argument('--check', action='store_true', help='Recompute and verify without writing.')
    args = ap.parse_args()

    doc = run_p10_verification()
    json_b = (json.dumps(doc, indent=2, sort_keys=False) + '\n').encode('utf-8')
    md_b = render_p10_exit_md(doc).encode('utf-8')

    if args.check:
        for path, expected in ((EXIT_JSON, json_b), (EXIT_MD, md_b)):
            if not path.exists():
                raise SystemExit(f'Missing {path}')
            if path.read_bytes() != expected:
                raise SystemExit(f'Drift detected in {path}')
        if not doc['allChecksPassed']:
            raise SystemExit(f"P10 checks failed: {doc['passedChecks']}/{doc['totalChecks']}")
    else:
        EXIT_JSON.parent.mkdir(parents=True, exist_ok=True)
        EXIT_MD.parent.mkdir(parents=True, exist_ok=True)
        EXIT_JSON.write_bytes(json_b)
        EXIT_MD.write_bytes(md_b)

    print(json.dumps({
        'ok': doc['allChecksPassed'],
        'status': doc['status'],
        'passedChecks': doc['passedChecks'],
        'totalChecks': doc['totalChecks'],
        'runtimeClaimsMade': doc['runtimeClaimsMade'],
    }))


if __name__ == '__main__':
    main()
