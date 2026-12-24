"""Build and check Phase 7.3 spatial lookup report.

Reads .local/p7/world.sqlite and stock251 read-only.
Writes planning/p7-spatial.json and docs/P7_SPATIAL.md.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p7_spatial import (  # noqa: E402
    query_bounds,
    query_missing_bounds,
    query_point,
    render_spatial_markdown,
)
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p7-spatial.json'
DOC = ROOT / 'docs' / 'P7_SPATIAL.md'
WORLD_DB = HOME / 'p7' / 'world.sqlite'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def build():
    need(WORLD_DB.exists(), f'Missing {WORLD_DB}; run tools/p7_world.py first')
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    dbfile = current(HOME, CAT)

    with closing(open_readonly(WORLD_DB)) as wdb, closing(open_readonly(dbfile)) as db:
        with_bounds = wdb.execute(
            'SELECT count(*) FROM sector_descriptors '
            'WHERE min_x IS NOT NULL AND min_y IS NOT NULL AND min_z IS NOT NULL '
            'AND max_x IS NOT NULL AND max_y IS NOT NULL AND max_z IS NOT NULL'
        ).fetchone()[0]
        missing = query_missing_bounds(wdb)
        cross_x0 = wdb.execute(
            'SELECT count(*) FROM sector_descriptors WHERE min_x < 0 AND max_x > 0'
        ).fetchone()[0]
        cross_y0 = wdb.execute(
            'SELECT count(*) FROM sector_descriptors WHERE min_y < 0 AND max_y > 0'
        ).fetchone()[0]

        # Pick deterministic real witness point at center of first descriptor
        first_desc = wdb.execute(
            'SELECT sector_key, min_x, min_y, min_z, max_x, max_y, max_z '
            'FROM sector_descriptors ORDER BY block_sid, block_ordinal, desc_idx LIMIT 1'
        ).fetchone()
        need(first_desc is not None, 'No descriptors in world.sqlite')
        cx = round((first_desc[1] + first_desc[4]) / 2.0, 3)
        cy = round((first_desc[2] + first_desc[5]) / 2.0, 3)
        cz = round((first_desc[3] + first_desc[6]) / 2.0, 3)
        pt_hits = query_point(wdb, cx, cy, cz, limit=200)
        bx_hits = query_bounds(wdb, cx - 50.0, cy - 50.0, cz - 50.0, cx + 50.0, cy + 50.0, cz + 50.0, limit=500)

        # Find a real shared .mesh imported by multiple sectors (deterministic scan)
        sector_keys = {r[0] for r in wdb.execute('SELECT DISTINCT k FROM sectors')}
        shared_key = None
        shared_name = None
        shared_edges = 0
        shared_sectors = 0
        catalog_edges = 0
        catalog_sources = 0
        cand_secs = wdb.execute(
            'SELECT k, sid, ordinal FROM sectors WHERE nodes_count >= 5 ORDER BY sid, ordinal LIMIT 100'
        ).fetchall()
        for sk, sid, ord_ in cand_secs:
            cand_dsts = [
                r[0]
                for r in db.execute(
                    "SELECT dst FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h' ORDER BY pos LIMIT 50",
                    (sk, sid, ord_),
                )
            ]
            for dst in cand_dsts:
                nm = db.execute('SELECT name FROM names WHERE k=? LIMIT 1', (dst,)).fetchone()
                if not nm or not nm[0].lower().endswith('.mesh'):
                    continue
                srcs = [r[0] for r in db.execute('SELECT src FROM edges WHERE dst=?', (dst,))]
                sec_srcs = [s for s in srcs if s in sector_keys]
                if len(set(sec_srcs)) >= 2:
                    shared_key = dst
                    shared_name = nm[0]
                    shared_edges = len(sec_srcs)
                    shared_sectors = len(set(sec_srcs))
                    catalog_edges = len(srcs)
                    catalog_sources = len(set(srcs))
                    break
            if shared_key is not None:
                break
        need(shared_key is not None, 'No multi-sector shared .mesh witness found')

    return {
        'schema': 1,
        'phase': 'P7',
        'package': 'P7.3',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'runtimeClaimsMade': False,
        'counts': {
            'descriptorsWithBounds': with_bounds,
            'descriptorsMissingBounds': len(missing),
            'descriptorsCrossingX0': cross_x0,
            'descriptorsCrossingY0': cross_y0,
        },
        'pointQueryWitness': {
            'x': cx,
            'y': cy,
            'z': cz,
            'matchCount': len(pt_hits),
            'sampleSectorKey': first_desc[0],
        },
        'boundsQueryWitness': {
            'minX': round(cx - 50.0, 3),
            'minY': round(cy - 50.0, 3),
            'minZ': round(cz - 50.0, 3),
            'maxX': round(cx + 50.0, 3),
            'maxY': round(cy + 50.0, 3),
            'maxZ': round(cz + 50.0, 3),
            'matchCount': len(bx_hits),
        },
        'sharedAssetWitness': {
            'assetKey': shared_key,
            'assetName': shared_name,
            'distinctImportingSectors': shared_sectors,
            'sectorEdgeOccurrences': shared_edges,
            'catalogEdgeOccurrences': catalog_edges,
            'catalogDistinctSources': catalog_sources,
            'nonSectorSourceCount': catalog_sources - shared_sectors,
        },
    }


def main():
    ap = argparse.ArgumentParser(description='Build or check P7.3 spatial lookup report.')
    ap.add_argument('--check', action='store_true', help='Verify JSON and markdown match live world.sqlite.')
    args = ap.parse_args()
    report = build()
    raw_json = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_spatial_markdown(report).encode('utf-8')
    if args.check:
        need(OUT.exists(), f'Missing {OUT}')
        need(DOC.exists(), f'Missing {DOC}')
        need(OUT.read_bytes() == raw_json, f'{OUT} is out of date')
        need(DOC.read_bytes() == raw_md, f'{DOC} is out of date')
    else:
        OUT.write_bytes(raw_json)
        DOC.write_bytes(raw_md)
    print(json.dumps({
        'ok': True,
        **report['counts'],
        'pointMatches': report['pointQueryWitness']['matchCount'],
        'boundsMatches': report['boundsQueryWitness']['matchCount'],
        'sharedAssetSectors': report['sharedAssetWitness']['distinctImportingSectors'],
    }))


if __name__ == '__main__':
    main()
