"""Build and check Phase 7.5 exit report and independent-client demo.

Reads .local/p7/world.sqlite, stock251, planning/p7-*.json, and docs/P7_*.md read-only.
Writes planning/p7-exit.json and docs/P7_EXIT.md.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p7_activation import classify_link_evidence, is_layer_discoverable  # noqa: E402
from edgedb.p7_eval import render_exit_markdown, scan_docs_for_runtime_claims  # noqa: E402
from edgedb.p7_spatial import (  # noqa: E402
    box_crosses_plane_x,
    compose_translation_scale_yaw,
    query_bounds,
)
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
DOCS = ROOT / 'docs'
OUT = PLAN / 'p7-exit.json'
DOC = DOCS / 'P7_EXIT.md'
WORLD_DB = HOME / 'p7' / 'world.sqlite'
CAT = 'stock251'

UPSTREAM_JSONS = (
    'p7-kickoff.json',
    'p7-world.json',
    'p7-infra.json',
    'p7-spatial.json',
    'p7-activation.json',
)
UPSTREAM_DOCS = (
    'P7_KICKOFF.md',
    'P7_WORLD.md',
    'P7_INFRA.md',
    'P7_SPATIAL.md',
    'P7_ACTIVATION.md',
)


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def build():
    need(WORLD_DB.exists(), f'Missing {WORLD_DB}')
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']

    spatial = json.loads((PLAN / 'p7-spatial.json').read_bytes())
    sw = spatial['sharedAssetWitness']
    bw = spatial['boundsQueryWitness']

    with closing(open_readonly(WORLD_DB)) as wdb, closing(open_readonly(current(HOME, CAT))) as db:
        # Independent client 1: map client bounds query
        map_hits = query_bounds(
            wdb, bw['minX'], bw['minY'], bw['minZ'], bw['maxX'], bw['maxY'], bw['maxZ'], limit=500
        )
        # Independent client 2: resource client reverse-instance lookup
        sector_keys = {r[0] for r in wdb.execute('SELECT DISTINCT k FROM sectors')}
        raw_srcs = [r[0] for r in db.execute('SELECT src FROM edges WHERE dst=?', (sw['assetKey'],))]
        sec_srcs = [s for s in raw_srcs if s in sector_keys]
        dedup_secs = sorted(set(sec_srcs))

        # Check 1: hand-checked nested transform & boundary crossing
        xf_out = compose_translation_scale_yaw((10.0, 20.0, 0.0, 2.0, 90.0), (3.0, 0.0, 5.0, 1.5, 30.0))
        xf_ok = (xf_out == (10.0, 26.0, 10.0, 3.0, 120.0))
        cross_x0 = wdb.execute(
            'SELECT count(*) FROM sector_descriptors WHERE min_x < 0 AND max_x > 0'
        ).fetchone()[0]
        chk1_ok = xf_ok and box_crosses_plane_x((-5.0, 0.0, 0.0, 5.0, 1.0, 1.0), 0.0) and cross_x0 > 0

        # Check 2: shared asset reports each sector instance once
        chk2_ok = len(dedup_secs) == sw['distinctImportingSectors'] and len(dedup_secs) == len(set(dedup_secs)) and len(sec_srcs) >= len(dedup_secs)

        # Check 3: nearby trigger with no explicit link stays proximity-only
        chk3_ok = (
            classify_link_evidence(has_explicit_edge=False, is_spatially_nearby=True) == 'proximity-only'
            and classify_link_evidence(has_explicit_edge=True, is_spatially_nearby=True) == 'explicit-edge'
        )

        # Check 4: conditionally disabled layer remains discoverable
        var_row = wdb.execute(
            'SELECT d.sector_key, d.category, d.variant_count '
            'FROM sector_descriptors d WHERE d.variant_count > 0 '
            'ORDER BY d.block_sid, d.block_ordinal, d.desc_idx LIMIT 1'
        ).fetchone()
        chk4_ok = var_row is not None and is_layer_discoverable(var_row[2], var_row[1])

    # Check 5 (labeled regression-pin): runtimeClaimsMade = false flags + prose scan
    bad_flags = []
    for fn in UPSTREAM_JSONS:
        p = PLAN / fn
        need(p.exists(), f'Missing {p}')
        obj = json.loads(p.read_bytes())
        if obj.get('runtimeClaimsMade') is not False:
            bad_flags.append(fn)
    doc_texts = {fn: (DOCS / fn).read_text(encoding='utf-8') for fn in UPSTREAM_DOCS}
    prose_hits = scan_docs_for_runtime_claims(doc_texts)
    chk5_ok = (len(bad_flags) == 0 and len(prose_hits) == 0)

    checks = [
        {
            'name': 'nestedTransformAndBoundaryMatchFixture',
            'kind': 'exit-check',
            'passed': chk1_ok,
            'evidence': f'transform={list(xf_out)}; real descriptors crossing X=0: {cross_x0:,}',
        },
        {
            'name': 'sharedAssetReportsEachInstanceOnce',
            'kind': 'exit-check',
            'passed': chk2_ok,
            'evidence': f"`{sw['assetKey']}`: {len(dedup_secs):,} distinct sectors from {len(sec_srcs):,} edge rows",
        },
        {
            'name': 'nearbyTriggerWithoutLinkStaysProximity',
            'kind': 'exit-check',
            'passed': chk3_ok,
            'evidence': 'no-edge+nearby => `proximity-only`; edge+nearby => `explicit-edge`',
        },
        {
            'name': 'conditionallyDisabledLayerRemainsDiscoverable',
            'kind': 'exit-check',
            'passed': chk4_ok,
            'evidence': f"sector `{var_row[0]}` (`{var_row[1]}`, {var_row[2]} variants) remains indexed",
        },
        {
            'name': 'staticAnalysisMakesNoRuntimeStreamingClaim',
            'kind': 'regression-pin',
            'passed': chk5_ok,
            'evidence': f'runtimeClaimsMade=false across {len(UPSTREAM_JSONS)} JSONs; prose scan hits={len(prose_hits)} across {len(UPSTREAM_DOCS)} docs',
        },
    ]

    passed = sum(1 for c in checks if c['passed'])
    total = len(checks)
    return {
        'schema': 1,
        'phase': 'P7',
        'package': 'P7.5',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'status': 'passed-offline' if passed == total else 'failed',
        'allChecksPassed': passed == total,
        'passedChecks': passed,
        'totalChecks': total,
        'runtimeClaimsMade': False,
        'independentClients': {
            'mapClient': {
                'bounds': [bw['minX'], bw['minY'], bw['minZ'], bw['maxX'], bw['maxY'], bw['maxZ']],
                'matchedDescriptors': len(map_hits),
                'sampleSectorKey': map_hits[0]['sector_key'] if map_hits else None,
            },
            'resourceClient': {
                'assetKey': sw['assetKey'],
                'assetName': sw['assetName'],
                'distinctImportingSectors': len(dedup_secs),
                'sectorEdgeOccurrences': len(sec_srcs),
                'catalogEdgeOccurrences': len(raw_srcs),
                'catalogDistinctSources': len(set(raw_srcs)),
                'nonSectorSourceCount': len(set(raw_srcs)) - len(dedup_secs),
            },
        },
        'checks': checks,
        'proseScanHits': prose_hits,
    }


def main():
    ap = argparse.ArgumentParser(description='Build or check P7.5 exit report.')
    ap.add_argument('--check', action='store_true', help='Verify JSON and markdown without modifying files.')
    args = ap.parse_args()
    report = build()
    raw_json = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_exit_markdown(report).encode('utf-8')
    if args.check:
        need(OUT.exists(), f'Missing {OUT}')
        need(DOC.exists(), f'Missing {DOC}')
        need(OUT.read_bytes() == raw_json, f'{OUT} is out of date')
        need(DOC.read_bytes() == raw_md, f'{DOC} is out of date')
    else:
        OUT.write_bytes(raw_json)
        DOC.write_bytes(raw_md)
    print(json.dumps({
        'ok': report['passedChecks'] == report['totalChecks'],
        'status': report['status'],
        'passedChecks': report['passedChecks'],
        'totalChecks': report['totalChecks'],
    }))
    if report['passedChecks'] != report['totalChecks']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
