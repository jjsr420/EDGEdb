"""Run the P6 indirect scene -> .anims reachability study (routes W/E/S) on stock251.

Reads the stock251 catalog SQLite, .local/p6/scenes.sqlite, planning/p5-motion-index.json
and .local/types/types.sqlite strictly read-only.
Writes planning/p6-indirect-reach.json and docs/P6_INDIRECT_REACH.md.

Counting convention (matches tools/p6_anim_join.py): names are deduped into a k -> last
name dict and extension tests run on that dict; edge counts are raw catalog edge rows
(no SQL name joins, which duplicate rows because `names` holds multiple rows per key).
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p6_indirect_reach import (  # noqa: E402
    EXPECTED_NEW_SET_KEY,
    EXPECTED_NEW_SET_NAME,
    EXPECTED_POPULATION,
    TYPES_SOURCE,
    validate_indirect_reach,
)
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
OUT_JSON = PLAN / 'p6-indirect-reach.json'
OUT_MD = ROOT / 'docs' / 'P6_INDIRECT_REACH.md'
SCENES_DB = HOME / 'p6' / 'scenes.sqlite'
CAT = 'stock251'
NEW_SET_KEY = EXPECTED_NEW_SET_KEY


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def lower_name(names, key):
    n = names.get(key)
    return n.lower() if n else ''


def compute():
    need(SCENES_DB.exists(), f'Missing {SCENES_DB}; run tools/p6_scenes.py first')
    p5_mot = json.loads((PLAN / 'p5-motion-index.json').read_bytes())
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    pairs_by_set = {}
    for p in p5_mot['pairs']:
        pairs_by_set.setdefault(p['set'], []).append(p)

    dbfile = current(HOME, CAT)
    with closing(open_readonly(SCENES_DB)) as sdb, closing(open_readonly(dbfile)) as db:
        named = [
            r['k'] for r in sdb.execute(
                "SELECT DISTINCT k FROM scenes WHERE path IS NOT NULL AND path != ''"
            )
        ]
        scene_paths = {
            r['k']: r['path'] for r in sdb.execute(
                "SELECT DISTINCT k, path FROM scenes WHERE path IS NOT NULL AND path != ''"
            )
        }
        named_set = set(named)
        names = {r['k']: r['name'] for r in db.execute('SELECT k, name FROM names')}
        anims_named = {k for k, name in names.items() if (name or '').lower().endswith('.anims')}
        provider_keys = {r[0] for r in db.execute('SELECT DISTINCT k FROM providers')}

        # Population: direct scene -> .anims targets (must reproduce the P5.1 study).
        marks = ','.join('?' * len(named))
        scene_targets = set()
        sw_edges = 0
        sw_pairs = set()
        hosts = set()
        se_edges = 0
        ss_edges = 0
        nested = set()
        for src, dst in db.execute(f'SELECT src, dst FROM edges WHERE src IN ({marks})', tuple(named)):
            nl = lower_name(names, dst)
            if dst in anims_named:
                scene_targets.add(dst)
            if nl.endswith('.workspot'):
                sw_edges += 1
                sw_pairs.add((src, dst))
                hosts.add(dst)
            elif nl.endswith('.ent'):
                se_edges += 1
            elif nl.endswith('.scene'):
                ss_edges += 1
                nested.add(dst)
        population = {
            'namedScenes': len(named),
            'sceneReferencedAnimsKeys': len(scene_targets),
            'sceneReferencedExistingSets': len(scene_targets & provider_keys),
            'sceneReferencedMissingAnims': len(scene_targets - provider_keys),
        }
        for key, value in EXPECTED_POPULATION.items():
            need(population[key] == value, f'Population drift for {key}: {population[key]} != {value}')

        # Route W second hop: edges from the scene-hosted workspots.
        host_list = sorted(hosts)
        wa_edges = 0
        route_w_targets = set()
        wyvern_hosts = set()
        for i in range(0, len(host_list), 400):
            chunk = tuple(host_list[i:i + 400])
            m = ','.join('?' * len(chunk))
            for src, dst in db.execute(f'SELECT src, dst FROM edges WHERE src IN ({m})', chunk):
                if dst in anims_named:
                    wa_edges += 1
                    route_w_targets.add(dst)
                    if dst == NEW_SET_KEY:
                        wyvern_hosts.add(src)
        route_w = {
            'sceneWorkspotEdges': sw_edges,
            'distinctSceneWorkspotPairs': len(sw_pairs),
            'distinctHosts': len(hosts),
            'workspotAnimEdgesFromHosts': wa_edges,
            'distinctTargets': len(route_w_targets),
            'overlapWithSceneReferenced': len(route_w_targets & scene_targets),
            'indirectOnlyKeys': len(route_w_targets - scene_targets),
            'indirectOnlyExisting': len((route_w_targets - scene_targets) & provider_keys),
            'indirectOnlyMissing': len((route_w_targets - scene_targets) - provider_keys),
        }

        # Route E + global second-hop totals from one full catalog scan.
        ent_anim_edges = 0
        global_ws_anim_edges = 0
        for src, dst in db.execute('SELECT src, dst FROM edges'):
            if dst in anims_named:
                nl = lower_name(names, src)
                if nl.endswith('.ent'):
                    ent_anim_edges += 1
                elif nl.endswith('.workspot'):
                    global_ws_anim_edges += 1
        route_e = {
            'sceneEntityEdges': se_edges,
            'entityAnimEdges': ent_anim_edges,
            'globalWorkspotAnimEdges': global_ws_anim_edges,
        }

        route_s = {
            'sceneSceneEdges': ss_edges,
            'distinctNestedSceneTargets': len(nested),
        }

        # P5.1 indexed sets reachability
        indexed_sets = set(pairs_by_set)
        indirect_reachable = indexed_sets & route_w_targets
        direct_sets = indexed_sets & scene_targets
        new_sets = indirect_reachable - direct_sets
        new_pairs = sum(len(pairs_by_set[s]) for s in new_sets)
        new_events = sum(
            len((p.get('timeline') or {}).get('events') or [])
            for s in new_sets for p in pairs_by_set[s]
        )
        total_pairs = len(p5_mot['pairs'])
        total_events = sum(
            len((p.get('timeline') or {}).get('events') or []) for ps in pairs_by_set.values() for p in ps
        )
        p5_join = {
            'indexedSets': len(indexed_sets),
            'indirectReachableSets': len(indirect_reachable),
            'newSetsVsDirect': len(new_sets),
            'newPairs': new_pairs,
            'newEvents': new_events,
            'combinedSets': len(direct_sets) + len(new_sets),
            'combinedPairs': 80 + new_pairs,
            'combinedEvents': 593 + new_events,
            'remainingSets': len(indexed_sets) - len(direct_sets) - len(new_sets),
            'remainingPairs': total_pairs - 80 - new_pairs,
            'remainingEvents': total_events - 593 - new_events,
        }

        # New-set identity + example chains
        new_set = None
        example_chains = []
        if new_sets:
            need(len(new_sets) == 1, f'Expected exactly 1 new set, got {len(new_sets)}')
            key = next(iter(new_sets))
            new_set = {'key': key, 'name': names.get(key), 'pairCount': new_pairs, 'eventCount': new_events}
            need(new_set['name'] == EXPECTED_NEW_SET_NAME, f'New set name drift: {new_set["name"]}')
            for host in sorted(wyvern_hosts):
                for (src,) in db.execute('SELECT DISTINCT src FROM edges WHERE dst=?', (host,)):
                    if src in named_set:
                        example_chains.append({
                            'sceneKey': src,
                            'scenePath': scene_paths.get(src),
                            'hostKey': host,
                            'hostPath': names.get(host),
                            'newSetKey': NEW_SET_KEY,
                            'newSetName': EXPECTED_NEW_SET_NAME,
                        })
        need(example_chains, 'No example chain found for the recovered set')

        # Typed-property proof from the live schema sqlite
        types_db = ROOT / TYPES_SOURCE
        need(types_db.exists(), f'Missing {TYPES_SOURCE}')
        with closing(open_readonly(types_db)) as tdb:
            owners = [
                r[0] for r in tdb.execute(
                    "SELECT DISTINCT owner FROM properties WHERE target='animAnimSet' ORDER BY owner"
                )
            ]
            owner_count = tdb.execute(
                "SELECT COUNT(DISTINCT owner) FROM properties WHERE target='animAnimSet'"
            ).fetchone()[0]
            prop_count = tdb.execute(
                "SELECT COUNT(*) FROM properties WHERE target='animAnimSet'"
            ).fetchone()[0]
        typed_proof = {
            'source': TYPES_SOURCE,
            'ownerCount': owner_count,
            'propertyCount': prop_count,
            'owners': owners,
            'routeHostsHaveTypedAnimsetField': False,
            'note': (
                'workWorkspotResource and entEntityTemplate own no animAnimSet-typed property, so the '
                'second hops of routes W and E are generic imports, not typed animation selection fields.'
            ),
        }

    report = {
        'schema': 'edgedb.indirect-reach.1',
        'phase': 'P6',
        'package': 'P6.2',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'runtimeClaimsMade': False,
        'population': population,
        'routeWorkspot': route_w,
        'routeEntity': route_e,
        'routeSubscene': route_s,
        'p5Join': p5_join,
        'newSet': new_set,
        'exampleChains': example_chains,
        'typedPropertyProof': typed_proof,
    }
    return report


def render_markdown(report):
    pop = report['population']
    w = report['routeWorkspot']
    e = report['routeEntity']
    s = report['routeSubscene']
    p5 = report['p5Join']
    ns = report['newSet']
    lines = [
        '# P6 — Indirect Scene → `.anims` Reachability (Offline)',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`).",
        '- Question: can named scenes reach `.anims` sets **indirectly** — through `workWorkspotResource` hosts, `entEntityTemplate` hosts or nested scenes — beyond the direct scene → `.anims` typed imports of the P5 × P6 join?',
        '- Sources: stock251 catalog import edges, `.local/p6/scenes.sqlite`, `planning/p5-motion-index.json`, `.local/types/types.sqlite`. `runtimeClaimsMade = false`.',
        '- Counting convention: names deduped into a k → last-name dict, extensions tested there; edge counts are raw catalog rows (SQL name joins duplicate rows because `names` holds multiple rows per key).',
        '',
        '## Result',
        '',
        f"- **On the earlier 30-set smart-object sample, the workspot route recovers exactly 1 of the 25 sets the direct join misses**: `{ns['name']}` (`{ns['key']}`), adding {ns['pairCount']} pairs and {ns['eventCount']} events.",
        f"- Combined scene coverage on that 30-set sample becomes **{p5['combinedSets']} of {p5['indexedSets']} sets, {p5['combinedPairs']} of 622 pairs, {p5['combinedEvents']:,} of 3,952 events**; {p5['remainingSets']} sets, {p5['remainingPairs']} pairs and {p5['remainingEvents']:,} events stay unreachable from named scenes via import edges on that sample.",
        '- **Current status:** superseded for population coverage by the full decoded census of all 3,509 existing scene-referenced sets (`docs/P51_ANIMSET_CENSUS.md`, `planning/p51-animset-census.json`): every existing scene-referenced set joins directly through scene import edges (`seam.joinComplete = true`, zero remaining; 35,604 pairs, 86,659 events). The other 17,320 scene-referenced `.anims` keys across all scene copies (17,315 named-scene + 5 unnamed-only) have no stock provider and remain absent negative evidence. This study remains the closed `P6-indirect-scene-reachability` route record.',
        f"- **The entity-template route has no scene entry point**: named scenes hold **{e['sceneEntityEdges']}** `→ .ent` import edges, while {e['entityAnimEdges']:,} `entEntityTemplate → .anims` edges exist elsewhere in the graph. Unreachable from scenes by construction.",
        f"- The nested-scene route adds nothing by construction: a nested scene's own `.anims` imports are already inside the {pop['sceneReferencedAnimsKeys']:,}-key scene-referenced population ({s['sceneSceneEdges']} scene → scene edges, {s['distinctNestedSceneTargets']} distinct nested targets).",
        f"- Neither second hop is a typed animation selection field: `{TYPES_SOURCE}` shows {report['typedPropertyProof']['propertyCount']} `animAnimSet`-typed properties across {report['typedPropertyProof']['ownerCount']} classes, and neither `workWorkspotResource` nor `entEntityTemplate` is an owner. Reachability through these routes is import-exposure evidence, not selection evidence.",
        '',
        '## Population (recomputed, matches the P5.1 study)',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Named scenes | {pop['namedScenes']:,} |",
        f"| Scene-referenced `.anims` keys | {pop['sceneReferencedAnimsKeys']:,} |",
        f"| …existing in stock | {pop['sceneReferencedExistingSets']:,} |",
        f"| …absent in stock | {pop['sceneReferencedMissingAnims']:,} |",
        '',
        '## Route W — scene → workspot → `.anims`',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Named scene → `.workspot` edges (raw rows) | {w['sceneWorkspotEdges']:,} |",
        f"| Distinct scene → workspot pairs | {w['distinctSceneWorkspotPairs']:,} |",
        f"| Distinct workspot hosts | {w['distinctHosts']:,} |",
        f"| Host → `.anims` edges from those hosts | {w['workspotAnimEdgesFromHosts']:,} |",
        f"| Distinct `.anims` targets | {w['distinctTargets']:,} |",
        f"| Already scene-referenced | {w['overlapWithSceneReferenced']:,} |",
        f"| Indirect-only keys | {w['indirectOnlyKeys']:,} ({w['indirectOnlyExisting']:,} existing, {w['indirectOnlyMissing']} missing) |",
        '',
        '## Route E — scene → entity template → `.anims`',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Named scene → `.ent` edges | {e['sceneEntityEdges']:,} |",
        f"| `entEntityTemplate → .anims` edges in the graph | {e['entityAnimEdges']:,} |",
        f"| `workWorkspotResource → .anims` edges in the graph | {e['globalWorkspotAnimEdges']:,} |",
        '',
        '## Route S — scene → nested scene → `.anims`',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Named scene → `.scene` edges | {s['sceneSceneEdges']:,} |",
        f"| Distinct nested scene targets | {s['distinctNestedSceneTargets']:,} |",
        '',
        '## P5.1 indexed-set join after the indirect route',
        '',
        '| Metric | Direct join | Indirect adds | Combined |',
        '| --- | ---: | ---: | ---: |',
        f"| Sets | 5 | {p5['newSetsVsDirect']} | {p5['combinedSets']} of {p5['indexedSets']} |",
        f"| Pairs | 80 | {p5['newPairs']} | {p5['combinedPairs']} of 622 |",
        f"| Events | 593 | {p5['newEvents']} | {p5['combinedEvents']:,} of 3,952 |",
        '',
        '## Example chain (the recovered set)',
        '',
    ]
    for chain in report['exampleChains']:
        lines.append(
            f"- `{chain['scenePath']}` → `{chain['hostPath']}` → `{chain['newSetName']}`"
        )
    lines += [
        '',
        '## Limits',
        '',
        '- Reachability is computed over stored import edges of the stock251 catalog only; dynamic construction, gameplay selection and playback remain unobserved.',
        '- The workspot route is generic (no typed animset field on `workWorkspotResource`), so a reached `.anims` set is exposure evidence, not a selection claim.',
        '- Entity templates do import `.anims` in stock, but no scene imports an entity template, so the template route cannot extend scene reachability through import edges.',
        '- Deeper chains (template → template, workspot → workspot) were not followed; the direct scene join and these two-hop routes bound the studied paths.',
        '- No runtime claim is made; `runtimeClaimsMade = false`.',
        '',
    ]
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description='Build or verify the P6 indirect reachability study.')
    ap.add_argument('--check', action='store_true', help='Recompute and compare without writing.')
    args = ap.parse_args()
    report = compute()
    validate_indirect_reach(report)
    json_bytes = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    md_bytes = render_markdown(report).encode('utf-8')
    if args.check:
        if not OUT_JSON.exists() or not OUT_MD.exists():
            raise SystemExit('Missing planning/p6-indirect-reach.json or docs/P6_INDIRECT_REACH.md')
        if OUT_JSON.read_bytes() != json_bytes:
            raise SystemExit('planning/p6-indirect-reach.json drift detected')
        if OUT_MD.read_bytes() != md_bytes:
            raise SystemExit('docs/P6_INDIRECT_REACH.md drift detected')
    else:
        OUT_JSON.write_bytes(json_bytes)
        OUT_MD.write_bytes(md_bytes)
    print(json.dumps({
        'ok': True,
        'newSets': report['p5Join']['newSetsVsDirect'],
        'combinedSets': report['p5Join']['combinedSets'],
        'combinedPairs': report['p5Join']['combinedPairs'],
        'combinedEvents': report['p5Join']['combinedEvents'],
    }))


if __name__ == '__main__':
    main()
