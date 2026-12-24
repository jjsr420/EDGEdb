"""Build and check Phase 7.1 world/block/sector index (.local/p7/world.sqlite).

Scans all decoded worldWorldListResource, worldStreamingWorld, worldStreamingBlock,
worldStreamingSector, and worldStreamingSectorInplaceContent entries in stock PC 2.51.
Writes .local/p7/world.sqlite, planning/p7-world.json, and docs/P7_WORLD.md.
"""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p7_world import (  # noqa: E402
    DESC_RE,
    VAR_RE,
    WORLD_SCHEMA,
    parse_float,
    parse_int,
    render_world_markdown,
)
from edgedb.storage import HOME, current, open_readonly  # noqa: E402
from edgedb.structures import Objects  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p7-world.json'
DOC = ROOT / 'docs' / 'P7_WORLD.md'
SQLITE_OUT = HOME / 'p7' / 'world.sqlite'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def _summarize_db(wdb, snap, gen):
    by_root = {r[0]: r[1] for r in wdb.execute('SELECT root, count(*) FROM worlds GROUP BY root')}
    blocks = wdb.execute('SELECT count(*) FROM blocks').fetchone()[0]
    descs = wdb.execute(
        'SELECT count(*), '
        'coalesce(sum(CASE WHEN min_x IS NOT NULL AND max_x IS NOT NULL AND min_y IS NOT NULL AND max_y IS NOT NULL AND min_z IS NOT NULL AND max_z IS NOT NULL THEN 1 ELSE 0 END), 0) '
        'FROM sector_descriptors'
    ).fetchone()
    variants = wdb.execute('SELECT count(*) FROM sector_variants').fetchone()[0]
    secs = wdb.execute(
        'SELECT count(*), count(DISTINCT k), '
        'coalesce(sum(CASE WHEN has_descriptor=1 THEN 1 ELSE 0 END), 0), '
        'coalesce(sum(nodes_count), 0), coalesce(sum(node_refs_count), 0) '
        'FROM sectors'
    ).fetchone()
    inplace = wdb.execute('SELECT count(*) FROM inplace_contents').fetchone()[0]
    cats = [
        [r[0] or '(none)', r[1]]
        for r in wdb.execute('SELECT category, count(*) AS c FROM sectors GROUP BY category ORDER BY c DESC, category ASC')
    ]
    top_nodes = [
        [r[0], r[1]]
        for r in wdb.execute('SELECT class, count FROM sector_node_classes ORDER BY count DESC, class ASC LIMIT 20')
    ]
    return {
        'schema': 1,
        'phase': 'P7',
        'package': 'P7.1',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'counts': {
            'worldWorldListResource': by_root.get('worldWorldListResource', 0),
            'worldStreamingWorld': by_root.get('worldStreamingWorld', 0),
            'blocks': blocks,
            'sectorDescriptors': descs[0],
            'descriptorsWithBounds': descs[1],
            'descriptorsMissingBounds': descs[0] - descs[1],
            'sectorVariants': variants,
            'sectors': secs[0],
            'distinctSectorKeys': secs[1],
            'sectorsWithDescriptor': secs[2],
            'sectorsWithoutDescriptor': secs[0] - secs[2],
            'totalNodesArrayLen': secs[3],
            'totalNodeRefsArrayLen': secs[4],
            'inplaceContents': inplace,
        },
        'sectorCategories': cats,
        'topNodeClasses': top_nodes,
        'runtimeClaimsMade': False,
    }


def _name_lookup(db, cache, key):
    if key not in cache:
        nm = db.execute('SELECT name FROM names WHERE k=? LIMIT 1', (key,)).fetchone()
        cache[key] = nm[0] if nm else None
    return cache[key]


def build():
    dbfile = current(HOME, CAT)
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    folder = HOME / 'structures' / gen
    ix_path = folder / 'index.sqlite'

    SQLITE_OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp_db = SQLITE_OUT.with_suffix('.sqlite.tmp')
    if tmp_db.exists():
        tmp_db.unlink()

    target_roots = (
        'worldWorldListResource',
        'worldStreamingWorld',
        'worldStreamingBlock',
        'worldStreamingSector',
        'worldStreamingSectorInplaceContent',
    )
    with closing(open_readonly(dbfile)) as db, closing(open_readonly(ix_path)) as ix, closing(sqlite3.connect(tmp_db)) as wdb:
        wdb.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;')
        wdb.executescript(WORLD_SCHEMA)

        target_shas = {
            r[0]: r[1]
            for r in ix.execute(
                f"SELECT sha, root FROM records WHERE root IN ({','.join('?' * len(target_roots))})",
                target_roots,
            )
        }
        names_cache = {}
        described_keys = set()
        node_class_counts = Counter()

        insp_by_root = {r: [] for r in target_roots}
        for sid, ord_, key, sha in db.execute(
            "SELECT sid, ordinal, k, sha FROM inspections WHERE status='decoded' ORDER BY sid, ordinal"
        ):
            rc = target_shas.get(sha)
            if rc:
                insp_by_root[rc].append((sid, ord_, key, sha))

        # 1. Worlds & world list
        for rc in ('worldWorldListResource', 'worldStreamingWorld'):
            for sid, ord_, key, sha in insp_by_root[rc]:
                path = _name_lookup(db, names_cache, key)
                o = Objects(folder, ix, {'sha': sha})
                ver = None
                bmin = [None, None, None]
                bmax = [None, None, None]
                for r in o.fields(0):
                    fp, val = r[0], r[5]
                    if fp == 'version':
                        ver = parse_int(val)
                    elif fp == 'worldBoundingBox.Min.X':
                        bmin[0] = parse_float(val)
                    elif fp == 'worldBoundingBox.Min.Y':
                        bmin[1] = parse_float(val)
                    elif fp == 'worldBoundingBox.Min.Z':
                        bmin[2] = parse_float(val)
                    elif fp == 'worldBoundingBox.Max.X':
                        bmax[0] = parse_float(val)
                    elif fp == 'worldBoundingBox.Max.Y':
                        bmax[1] = parse_float(val)
                    elif fp == 'worldBoundingBox.Max.Z':
                        bmax[2] = parse_float(val)
                wdb.execute(
                    'INSERT INTO worlds VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (sid, ord_, key, path, rc, sha, ver, bmin[0], bmin[1], bmin[2], bmax[0], bmax[1], bmax[2]),
                )

        # 2. Streaming blocks + descriptors + conditional variants
        for sid, ord_, key, sha in insp_by_root['worldStreamingBlock']:
            path = _name_lookup(db, names_cache, key)
            imports = {
                pos: dst
                for pos, dst in db.execute(
                    "SELECT pos, dst FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h'",
                    (key, sid, ord_),
                )
            }
            o = Objects(folder, ix, {'sha': sha})
            grid_cell = None
            descs = {}
            vars_by_desc = {}
            for r in o.fields(0):
                fp, kind, val, imp_idx = r[0], r[4], r[5], r[6]
                if fp == 'index.rldGridCell':
                    grid_cell = parse_int(val)
                    continue
                md = DESC_RE.match(fp)
                if not md:
                    continue
                di = int(md.group(1))
                sub = md.group(2)
                d = descs.get(di)
                if d is None:
                    d = {
                        'sector_key': None, 'category': None, 'block_grid_cell': None,
                        'num_node_ranges': None,
                        'min_x': None, 'min_y': None, 'min_z': None,
                        'max_x': None, 'max_y': None, 'max_z': None,
                    }
                    descs[di] = d
                if sub == 'data' and kind == 'import':
                    sk = imports.get(imp_idx)
                    d['sector_key'] = sk
                    if sk is not None:
                        described_keys.add(sk)
                elif sub == 'category':
                    d['category'] = val
                elif sub == 'blockIndex.rldGridCell':
                    d['block_grid_cell'] = parse_int(val)
                elif sub == 'numNodeRanges':
                    d['num_node_ranges'] = parse_int(val)
                elif sub == 'streamingBox.Min.X':
                    d['min_x'] = parse_float(val)
                elif sub == 'streamingBox.Min.Y':
                    d['min_y'] = parse_float(val)
                elif sub == 'streamingBox.Min.Z':
                    d['min_z'] = parse_float(val)
                elif sub == 'streamingBox.Max.X':
                    d['max_x'] = parse_float(val)
                elif sub == 'streamingBox.Max.Y':
                    d['max_y'] = parse_float(val)
                elif sub == 'streamingBox.Max.Z':
                    d['max_z'] = parse_float(val)
                else:
                    mv = VAR_RE.match(sub)
                    if mv:
                        vi = int(mv.group(1))
                        vf = mv.group(2)
                        vmap = vars_by_desc.setdefault(di, {})
                        v = vmap.setdefault(vi, {'node_ref': None, 'variant_id': None, 'name': None, 'range_index': None})
                        if vf == 'nodeRef':
                            v['node_ref'] = val
                        elif vf == 'variantId':
                            v['variant_id'] = parse_int(val)
                        elif vf == 'name':
                            v['name'] = val
                        elif vf == 'rangeIndex':
                            v['range_index'] = parse_int(val)

            wdb.execute(
                'INSERT INTO blocks VALUES (?,?,?,?,?,?,?)',
                (sid, ord_, key, path, sha, grid_cell, len(descs)),
            )
            desc_rows = []
            var_rows = []
            for di in sorted(descs):
                d = descs[di]
                vmap = vars_by_desc.get(di, {})
                desc_rows.append((
                    sid, ord_, di, d['sector_key'], d['category'], d['block_grid_cell'],
                    d['num_node_ranges'], len(vmap),
                    d['min_x'], d['min_y'], d['min_z'],
                    d['max_x'], d['max_y'], d['max_z'],
                ))
                for vi in sorted(vmap):
                    v = vmap[vi]
                    var_rows.append((
                        sid, ord_, di, vi, d['sector_key'],
                        v['node_ref'], v['variant_id'], v['name'], v['range_index'],
                    ))
            if desc_rows:
                wdb.executemany('INSERT INTO sector_descriptors VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', desc_rows)
            if var_rows:
                wdb.executemany('INSERT INTO sector_variants VALUES (?,?,?,?,?,?,?,?,?)', var_rows)

        # 3. Streaming sectors (all 47,988)
        sec_rows = []
        for sid, ord_, key, sha in insp_by_root['worldStreamingSector']:
            path = _name_lookup(db, names_cache, key)
            o = Objects(folder, ix, {'sha': sha})
            cat = None
            ver = None
            nodes_cnt = 0
            nrefs_cnt = 0
            vidx_cnt = 0
            for r in o.fields(0):
                fp, kind, val = r[0], r[4], r[5]
                if fp == 'category':
                    cat = val
                elif fp == 'version':
                    ver = parse_int(val)
                elif fp == 'nodes' and kind == 'array':
                    nodes_cnt = parse_int(val, 0)
                elif fp == 'nodeRefs' and kind == 'array':
                    nrefs_cnt = parse_int(val, 0)
                elif fp == 'variantIndices' and kind == 'array':
                    vidx_cnt = parse_int(val, 0)
            for obj in o.objects[1:]:
                node_class_counts[obj[0]] += 1
            sec_rows.append((
                sid, ord_, key, path, sha, len(o.objects), cat, ver,
                nodes_cnt, nrefs_cnt, vidx_cnt, 1 if key in described_keys else 0,
            ))
            if len(sec_rows) >= 5000:
                wdb.executemany('INSERT INTO sectors VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', sec_rows)
                sec_rows.clear()
        if sec_rows:
            wdb.executemany('INSERT INTO sectors VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', sec_rows)

        wdb.executemany(
            'INSERT INTO sector_node_classes VALUES (?,?)',
            sorted(node_class_counts.items(), key=lambda kv: (-kv[1], kv[0])),
        )

        # 4. Inplace content (all 7,324)
        inp_rows = []
        for sid, ord_, key, sha in insp_by_root['worldStreamingSectorInplaceContent']:
            path = _name_lookup(db, names_cache, key)
            o = Objects(folder, ix, {'sha': sha})
            iref_cnt = 0
            for r in o.fields(0):
                if r[0] == 'inplaceResources' and r[4] == 'array':
                    iref_cnt = parse_int(r[5], 0)
            inp_rows.append((sid, ord_, key, path, sha, iref_cnt))
            if len(inp_rows) >= 5000:
                wdb.executemany('INSERT INTO inplace_contents VALUES (?,?,?,?,?,?)', inp_rows)
                inp_rows.clear()
        if inp_rows:
            wdb.executemany('INSERT INTO inplace_contents VALUES (?,?,?,?,?,?)', inp_rows)

        wdb.commit()
        summary = _summarize_db(wdb, snap, gen)

    tmp_db.replace(SQLITE_OUT)
    return summary


def check():
    need(SQLITE_OUT.exists(), f'Missing {SQLITE_OUT}')
    need(OUT.exists(), f'Missing {OUT}')
    need(DOC.exists(), f'Missing {DOC}')
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    with closing(open_readonly(SQLITE_OUT)) as wdb:
        summary = _summarize_db(wdb, snap, gen)
    raw_json = (json.dumps(summary, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_world_markdown(summary).encode('utf-8')
    need(OUT.read_bytes() == raw_json, f'{OUT} is out of date')
    need(DOC.read_bytes() == raw_md, f'{DOC} is out of date')
    return summary


def main():
    ap = argparse.ArgumentParser(description='Build or check P7.1 world/block/sector index.')
    ap.add_argument('--check', action='store_true', help='Verify SQLite, JSON and markdown without modifying files.')
    args = ap.parse_args()
    if args.check:
        summary = check()
    else:
        summary = build()
        OUT.write_bytes((json.dumps(summary, indent=2, sort_keys=False) + '\n').encode('utf-8'))
        DOC.write_bytes(render_world_markdown(summary).encode('utf-8'))
    print(json.dumps({'ok': True, **summary['counts']}))


if __name__ == '__main__':
    main()
