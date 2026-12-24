"""Build the P5.1 closure studies: the scene-referenced animset population/edge census and
the absent-in-stock characterization. Complements the full decoded animation census in
tools/p51_animset_census.py; no animgraph decode.

Reads stock251 catalog SQLite, .local/p6/scenes.sqlite and planning/classifications.json
strictly read-only. Writes planning/p51-closure.json and docs/P51_CLOSURE.md.
"""
import argparse
import json
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.animset_population import scan_scene_anims  # noqa: E402
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
OUT_JSON = PLAN / 'p51-closure.json'
OUT_MD = ROOT / 'docs' / 'P51_CLOSURE.md'
SCENES_DB = HOME / 'p6' / 'scenes.sqlite'
CAT = 'stock251'

EXPECTED = {
    'namedScenes': 8612,
    'sceneReferencedAnimsKeys': 20824,
    'existing': 3509,
    'missing': 17315,
}
EXPECTED_ALL_SCENES = {
    'sceneKeys': 8614,
    'unnamedSceneCopies': 2,
    'sceneReferencedAnimsKeys': 20829,
    'existing': 3509,
    'missing': 17320,
    'namedMissing': 17315,
    'unnamedOnlyMissing': 5,
}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def compute():
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    cls = json.loads((PLAN / 'classifications.json').read_bytes())
    cls_by_key = {r['key']: r for r in cls['resources']}

    dbfile = current(HOME, CAT)
    with closing(open_readonly(SCENES_DB)) as sdb, closing(open_readonly(dbfile)) as db:
        provider_rows = {
            r['k']: {'sid': r['sid'], 'ordinal': r['ordinal']} for r in db.execute(
                'SELECT k, MIN(sid) sid, MIN(ordinal) ordinal FROM providers GROUP BY k')}
        scan = scan_scene_anims(sdb, db)
        names = scan['names']
        scene_targets = scan['namedTargets']
        all_scene_targets = scan['allTargets']
        missing_named = scan['missing']
        missing_all = scan['allMissing']
        unnamed_only_missing = scan['unnamedOnlyMissing']
        all_scene_edges = Counter(row[1] for row in scan['allEdges'])
        all_scene_refs = defaultdict(set)
        for row in scan['allEdges']:
            all_scene_refs[row[1]].add(row[0])

        # full-graph incoming hosts per anims key, by host extension class
        host_edges = Counter()
        for src, dst in db.execute('SELECT src, dst FROM edges WHERE dst IN (SELECT k FROM names WHERE lower(name) LIKE ?)',
                                   ('%.anims',)):
            nl = (names.get(src) or '').lower()
            ext = nl.rsplit('.', 1)[-1] if '.' in nl else '(unnamed)'
            host_edges[ext] += 1

        population = {
            'namedScenes': len(scan['namedSceneKeys']),
            'sceneReferencedAnimsKeys': len(scene_targets),
            'existing': len(scan['existing']),
            'missing': len(missing_named),
        }
        for key, value in EXPECTED.items():
            need(population[key] == value, f'Population drift for {key}: {population[key]} != {value}')
        all_scenes = {
            'sceneKeys': len(scan['allSceneKeys']),
            'unnamedSceneCopies': len(scan['unnamedSceneKeys']),
            'sceneReferencedAnimsKeys': len(all_scene_targets),
            'existing': len(scan['allExisting']),
            'missing': len(missing_all),
            'namedMissing': len(missing_named),
            'unnamedOnlyMissing': len(unnamed_only_missing),
        }
        for key, value in EXPECTED_ALL_SCENES.items():
            need(all_scenes[key] == value, f'All-scene population drift for {key}: {all_scenes[key]} != {value}')

        # Study A: census of the existing scene-referenced population across all scene copies (3,509)
        census_rows = []
        for k in sorted(scan['allExisting']):
            pr = provider_rows.get(k) or {}
            census_rows.append({
                'key': k,
                'name': names.get(k),
                'sceneEdges': all_scene_edges.get(k, 0),
                'scenes': len(all_scene_refs.get(k, ())),
                'providers': 1,
                'providerSid': pr.get('sid'),
            })
        scene_counts = sorted(r['scenes'] for r in census_rows)
        edge_counts = sorted(r['sceneEdges'] for r in census_rows)

        def pct(sorted_vals, p):
            if not sorted_vals:
                return 0
            idx = min(len(sorted_vals) - 1, max(0, int(len(sorted_vals) * p)))
            return sorted_vals[idx]

        census = {
            'sets': len(census_rows),
            'sceneEdgeTotal': sum(r['sceneEdges'] for r in census_rows),
            'sceneRefTotal': sum(r['scenes'] for r in census_rows),
            'scenesPerSetMedian': pct(scene_counts, 0.5),
            'scenesPerSetP90': pct(scene_counts, 0.9),
            'scenesPerSetMax': scene_counts[-1] if scene_counts else 0,
            'edgesPerSetMedian': pct(edge_counts, 0.5),
            'edgesPerSetP90': pct(edge_counts, 0.9),
            'edgesPerSetMax': edge_counts[-1] if edge_counts else 0,
            'setsWithOneScene': sum(1 for c in scene_counts if c == 1),
            'setsWithTenPlusScenes': sum(1 for c in scene_counts if c >= 10),
            'topReferenced': sorted(census_rows, key=lambda r: (-r['scenes'], r['name']))[:20],
        }

        # Study B: characterization of the absent population across all scene copies (17,320)
        absent_rows = []
        review_dist = Counter()
        kind_dist = Counter()
        twin_dist = Counter()
        unclassified = 0
        for k in sorted(missing_all):
            row = cls_by_key.get(k)
            scenes_n = len(all_scene_refs.get(k, ()))
            if row is None:
                unclassified += 1
                review_dist['(no classification row)'] += 1
            else:
                review_dist[row.get('review') or '(none)'] += 1
                kind_dist[row.get('kind') or '(none)'] += 1
                twin = row.get('lipsyncTwin')
                if isinstance(twin, dict):
                    twin_dist[twin.get('cls') or '(none)'] += 1
                else:
                    twin_dist['(no lipsyncTwin field)'] += 1
            absent_rows.append({
                'key': k,
                'name': names.get(k),
                'scenes': scenes_n,
                'sceneEdges': all_scene_edges.get(k, 0),
                'review': (row or {}).get('review'),
                'lipsyncTwin': ((row or {}).get('lipsyncTwin') or {}).get('cls') if isinstance((row or {}).get('lipsyncTwin'), dict) else None,
            })
        absent = {
            'keys': len(absent_rows),
            'namedKeys': len(missing_named),
            'unnamedOnlyKeys': len(unnamed_only_missing),
            'unclassified': unclassified,
            'reviewDistribution': dict(sorted(review_dist.items(), key=lambda kv: -kv[1])),
            'kindDistribution': dict(sorted(kind_dist.items(), key=lambda kv: -kv[1])),
            'lipsyncTwinCoverage': dict(sorted(twin_dist.items(), key=lambda kv: -kv[1])),
            'scenesPerKeyMedian': pct(sorted(r['scenes'] for r in absent_rows), 0.5),
            'scenesPerKeyP90': pct(sorted(r['scenes'] for r in absent_rows), 0.9),
            'scenesPerKeyMax': max((r['scenes'] for r in absent_rows), default=0),
            'mostReferencedAbsent': sorted(absent_rows, key=lambda r: (-r['scenes'], r['name']))[:20],
        }

        host_totals = dict(sorted(host_edges.items(), key=lambda kv: -kv[1])[:12])

    report = {
        'schema': 'edgedb.p51-closure.1',
        'phase': 'P5',
        'package': 'P5.1-closure',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'runtimeClaimsMade': False,
        'population': population,
        'allScenes': all_scenes,
        'census': census,
        'absent': absent,
        'incomingHostEdgesByExtension': host_totals,
        'limits': [
            'Population/edge-level study over stored import edges of stock251; no animgraph decode, no runtime observation. The full animation decode of all 3,509 existing scene-referenced sets (35,605 entries, 35,604 distinct pairs, 86,659 events) is in planning/p51-animset-census.json and docs/P51_ANIMSET_CENSUS.md.',
            f"Named-scene population: {population['sceneReferencedAnimsKeys']:,} .anims keys ({population['existing']:,} existing, {population['missing']:,} missing). All distinct scene keys in scenes.sqlite ({population['namedScenes']:,} named + {all_scenes['unnamedSceneCopies']} unnamed) give {all_scenes['sceneReferencedAnimsKeys']:,} keys ({all_scenes['existing']:,} existing, {all_scenes['missing']:,} missing); the {absent['unnamedOnlyKeys']} unnamed-scene-only missing keys are included in the absent characterization.",
            'Census describes which existing scene-referenced animsets exist, how scenes reference them and which other host classes import them; it does not prove which animation plays.',
            'Absent characterization joins the classifications layer (review, kind, lipsyncTwin coverage); it does not create providers and does not force review states.',
            'No runtime claim is made; runtimeClaimsMade = false.',
        ],
    }
    return report


def render_markdown(report):
    pop = report['population']
    allp = report['allScenes']
    c = report['census']
    a = report['absent']
    h = report['incomingHostEdgesByExtension']
    lines = [
        '# P5.1 Closure — Animset Population Census & Absent-in-Stock Study (Offline)',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`).",
        '- Complements the full decoded animation census of all 3,509 existing scene-referenced sets (`planning/p51-animset-census.json`, [P51_ANIMSET_CENSUS.md](P51_ANIMSET_CENSUS.md): 35,605 entries, 35,604 distinct pairs, 86,659 events): this study gives the population/edge census and characterizes the absent-in-stock population against the classification layer.',
        '- Sources: stock251 catalog import edges, `.local/p6/scenes.sqlite`, `planning/classifications.json`. `runtimeClaimsMade = false`.',
        '',
        '## Population (recomputed, pinned)',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Named scenes | {pop['namedScenes']:,} |",
        f"| Named-scene-referenced `.anims` keys | {pop['sceneReferencedAnimsKeys']:,} |",
        f"| Existing in stock (census population) | {pop['existing']:,} |",
        f"| Absent in stock — named scenes | {pop['missing']:,} |",
        f"| All distinct scene keys (named + {allp['unnamedSceneCopies']} unnamed) | {allp['sceneKeys']:,} |",
        f"| All-scene-referenced `.anims` keys | {allp['sceneReferencedAnimsKeys']:,} |",
        f"| Existing in stock (all scene copies) | {allp['existing']:,} |",
        f"| Absent in stock — all scene copies (study population) | {allp['missing']:,} |",
        f"| …referenced only by unnamed scene copies | {allp['unnamedOnlyMissing']:,} |",
        '',
        '## Study A — census of the 3,509 existing scene-referenced animsets (all scene copies)',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Sets | {c['sets']:,} |",
        f"| Scene → anims edge rows touching them | {c['sceneEdgeTotal']:,} |",
        f"| Distinct (set, scene) references | {c['sceneRefTotal']:,} |",
        f"| Scenes per set — median / p90 / max | {c['scenesPerSetMedian']} / {c['scenesPerSetP90']} / {c['scenesPerSetMax']:,} |",
        f"| Edge rows per set — median / p90 / max | {c['edgesPerSetMedian']} / {c['edgesPerSetP90']} / {c['edgesPerSetMax']:,} |",
        f"| Sets referenced by exactly one scene | {c['setsWithOneScene']:,} |",
        f"| Sets referenced by 10+ scenes | {c['setsWithTenPlusScenes']:,} |",
        '',
        '### Top referenced sets (by distinct scenes)',
        '',
        '| Animset | Scenes | Edge rows |',
        '| --- | ---: | ---: |',
    ]
    for r in c['topReferenced']:
        lines.append(f"| `{r['name']}` | {r['scenes']:,} | {r['sceneEdges']:,} |")
    lines += [
        '',
        f"## Study B — the absent-in-stock population ({a['keys']:,} keys across all scene copies)",
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Keys | {a['keys']:,} |",
        f"| …from named scenes | {a['namedKeys']:,} |",
        f"| …referenced only by {allp['unnamedSceneCopies']} unnamed scene copies | {a['unnamedOnlyKeys']:,} |",
        f"| Without a classification row | {a['unclassified']:,} |",
        f"| Scenes per key — median / p90 / max | {a['scenesPerKeyMedian']} / {a['scenesPerKeyP90']} / {a['scenesPerKeyMax']:,} |",
        '',
        '### Review distribution (from the classification layer)',
        '',
        '| Review | Keys |',
        '| --- | ---: |',
    ]
    for k, v in a['reviewDistribution'].items():
        lines.append(f'| `{k}` | {v:,} |')
    lines += ['', '### Kind distribution', '', '| Kind | Keys |', '| --- | ---: |']
    for k, v in a['kindDistribution'].items():
        lines.append(f'| `{k}` | {v:,} |')
    lines += ['', '### Localized-twin coverage (lipsyncTwin.cls)', '', '| Twin class | Keys |', '| --- | ---: |']
    for k, v in a['lipsyncTwinCoverage'].items():
        lines.append(f'| `{k}` | {v:,} |')
    lines += [
        '',
        '### Most referenced absent keys (by distinct scenes)',
        '',
        '| Key | Name | Scenes | Review | Twin |',
        '| --- | --- | ---: | --- | --- |',
    ]
    for r in a['mostReferencedAbsent']:
        lines.append(
            f"| `{r['key']}` | `{r['name']}` | {r['scenes']:,} | {r['review'] or '—'} | {r['lipsyncTwin'] or '—'} |")
    lines += [
        '',
        '## Incoming `.anims` edge rows by host extension (whole graph)',
        '',
        '| Host extension | Edge rows |',
        '| --- | ---: |',
    ]
    for k, v in h.items():
        lines.append(f'| `.{k}` | {v:,} |')
    lines += ['', '## Limits', '']
    for lim in report['limits']:
        lines.append(f'- {lim}')
    lines.append('')
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description='Build or verify the P5.1 closure studies.')
    ap.add_argument('--check', action='store_true', help='Recompute and compare without writing.')
    args = ap.parse_args()
    report = compute()
    json_bytes = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    md_bytes = render_markdown(report).encode('utf-8')
    if args.check:
        if not OUT_JSON.exists() or not OUT_MD.exists():
            raise SystemExit('Missing planning/p51-closure.json or docs/P51_CLOSURE.md')
        if OUT_JSON.read_bytes() != json_bytes:
            raise SystemExit('planning/p51-closure.json drift detected')
        if OUT_MD.read_bytes() != md_bytes:
            raise SystemExit('docs/P51_CLOSURE.md drift detected')
    else:
        OUT_JSON.write_bytes(json_bytes)
        OUT_MD.write_bytes(md_bytes)
    print(json.dumps({
        'ok': True,
        'censusSets': report['census']['sets'],
        'absentKeys': report['absent']['keys'],
        'twinCovered': report['absent']['lipsyncTwinCoverage'].get('covered', 0),
    }))


if __name__ == '__main__':
    main()
