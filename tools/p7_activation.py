"""Build and check Phase 7.4 activation rules and explicit P6 route join.

Reads .local/p7/world.sqlite, .local/p6/quests.sqlite, .local/p6/scenes.sqlite,
and stock251 read-only. Writes planning/p7-activation.json and docs/P7_ACTIVATION.md.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p7_activation import render_activation_markdown  # noqa: E402
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p7-activation.json'
DOC = ROOT / 'docs' / 'P7_ACTIVATION.md'
WORLD_DB = HOME / 'p7' / 'world.sqlite'
QUEST_DB = HOME / 'p6' / 'quests.sqlite'
SCENE_DB = HOME / 'p6' / 'scenes.sqlite'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def build():
    for p in (WORLD_DB, QUEST_DB, SCENE_DB):
        need(p.exists(), f'Missing {p}')
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']

    with closing(open_readonly(WORLD_DB)) as wdb, \
         closing(open_readonly(QUEST_DB)) as qdb, \
         closing(open_readonly(SCENE_DB)) as sdb, \
         closing(open_readonly(current(HOME, CAT))) as db:
        desc_total = wdb.execute('SELECT count(*) FROM sector_descriptors').fetchone()[0]
        desc_cats = [
            [r[0] or '(none)', r[1]]
            for r in wdb.execute(
                'SELECT category, count(*) AS c FROM sector_descriptors '
                'GROUP BY category ORDER BY c DESC, category ASC'
            )
        ]
        v_tot = wdb.execute(
            'SELECT count(*), count(DISTINCT sector_key), count(DISTINCT name), '
            'count(DISTINCT variant_id), count(DISTINCT node_ref) FROM sector_variants'
        ).fetchone()
        top_vars = [
            [r[0] if r[0] is not None else '(null)', r[1]]
            for r in wdb.execute(
                'SELECT name, count(*) AS c FROM sector_variants '
                'GROUP BY name ORDER BY c DESC, name ASC LIMIT 10'
            )
        ]

        q_keys = {r[0] for r in qdb.execute('SELECT DISTINCT k FROM resources')}
        sc_keys = {r[0] for r in sdb.execute('SELECT DISTINCT k FROM scenes')}
        sc_with_callers = {r[0] for r in sdb.execute('SELECT DISTINCT scene_key FROM callers')}
        sc_paths = {}
        for k, path in sdb.execute('SELECT k, path FROM scenes ORDER BY sid, ordinal'):
            if k not in sc_paths and path:
                sc_paths[k] = path

        p7_all = (
            {r[0] for r in wdb.execute('SELECT DISTINCT k FROM sectors')}
            | {r[0] for r in wdb.execute('SELECT DISTINCT k FROM blocks')}
            | {r[0] for r in wdb.execute('SELECT DISTINCT k FROM worlds')}
        )

        q_to_p7_pairs, sc_to_p7_pairs = set(), set()
        p7_to_q_pairs, p7_to_sc_pairs = set(), set()
        q_to_p7_edges = sc_to_p7_edges = 0
        p7_to_q_edges = p7_to_sc_edges = 0

        for src, dst in db.execute('SELECT src, dst FROM edges'):
            if dst in p7_all:
                if src in q_keys:
                    q_to_p7_pairs.add((src, dst))
                    q_to_p7_edges += 1
                if src in sc_keys:
                    sc_to_p7_pairs.add((src, dst))
                    sc_to_p7_edges += 1
            if src in p7_all:
                if dst in q_keys:
                    p7_to_q_pairs.add((src, dst))
                    p7_to_q_edges += 1
                if dst in sc_keys:
                    p7_to_sc_pairs.add((src, dst))
                    p7_to_sc_edges += 1

        p7_sc_distinct_sc = {d for _, d in p7_to_sc_pairs}
        sample_links = []
        for p7k, sck in sorted(p7_to_sc_pairs)[:10]:
            sample_links.append({
                'p7Key': p7k,
                'sceneKey': sck,
                'scenePath': sc_paths.get(sck),
                'hasQuestCaller': sck in sc_with_callers,
            })

    return {
        'schema': 1,
        'phase': 'P7',
        'package': 'P7.4',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'runtimeClaimsMade': False,
        'counts': {
            'sectorDescriptors': desc_total,
            'sectorVariants': v_tot[0],
            'distinctVariantSectorKeys': v_tot[1],
            'distinctVariantNames': v_tot[2],
            'distinctVariantIds': v_tot[3],
            'distinctVariantNodeRefs': v_tot[4],
        },
        'descriptorCategories': desc_cats,
        'topVariantNames': top_vars,
        'explicitP6Join': {
            'questToP7Edges': q_to_p7_edges,
            'questToP7Pairs': len(q_to_p7_pairs),
            'questToP7DistinctP7': len({d for _, d in q_to_p7_pairs}),
            'questToP7DistinctQ': len({s for s, _ in q_to_p7_pairs}),
            'sceneToP7Edges': sc_to_p7_edges,
            'sceneToP7Pairs': len(sc_to_p7_pairs),
            'sceneToP7DistinctP7': len({d for _, d in sc_to_p7_pairs}),
            'sceneToP7DistinctSc': len({s for s, _ in sc_to_p7_pairs}),
            'p7ToQuestEdges': p7_to_q_edges,
            'p7ToQuestPairs': len(p7_to_q_pairs),
            'p7ToQuestDistinctP7': len({s for s, _ in p7_to_q_pairs}),
            'p7ToQuestDistinctQ': len({d for _, d in p7_to_q_pairs}),
            'p7ToSceneEdges': p7_to_sc_edges,
            'p7ToScenePairs': len(p7_to_sc_pairs),
            'p7ToSceneDistinctP7': len({s for s, _ in p7_to_sc_pairs}),
            'p7ToSceneDistinctSc': len(p7_sc_distinct_sc),
            'p7ToSceneWithQuestCallers': len(p7_sc_distinct_sc & sc_with_callers),
        },
        'sampleExplicitSceneLinks': sample_links,
        'limits': [
            'Only direct CR2W import/reference edges are counted in `explicitP6Join`; indirect entity/device/workspot indirection is not expanded here.',
            'Spatial proximity between a trigger/sector and a quest/scene resource is never treated as a causal link.',
            'All 34,544 conditional `sector_variants` rows remain discoverable in `.local/p7/world.sqlite` regardless of runtime toggle state.',
        ],
    }


def main():
    ap = argparse.ArgumentParser(description='Build or check P7.4 activation rules & explicit P6 route join.')
    ap.add_argument('--check', action='store_true', help='Verify JSON and markdown match live indexes.')
    args = ap.parse_args()
    report = build()
    raw_json = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_activation_markdown(report).encode('utf-8')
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
        'p7ToSceneEdges': report['explicitP6Join']['p7ToSceneEdges'],
        'p7ToScenePairs': report['explicitP6Join']['p7ToScenePairs'],
        'p7ToSceneWithQuestCallers': report['explicitP6Join']['p7ToSceneWithQuestCallers'],
    }))


if __name__ == '__main__':
    main()
