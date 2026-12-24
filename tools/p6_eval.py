"""Build and check Phase 6.5 bounded branch evaluator & exit report.

Reads .local/p6/quests.sqlite, .local/p6/scenes.sqlite, planning/p6-*.json, and
stock251 SQLite strictly read-only. Writes planning/p6-exit.json and docs/P6_EXIT.md.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p6_eval import (  # noqa: E402
    evaluate_fact_condition,
    opposing_fact_values,
    render_exit_markdown,
    scan_docs_for_playback_claims,
)
from edgedb.p6_presentation import classify_dialogue_availability  # noqa: E402
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p6-exit.json'
DOC = ROOT / 'docs' / 'P6_EXIT.md'
QUESTS_DB = HOME / 'p6' / 'quests.sqlite'
SCENES_DB = HOME / 'p6' / 'scenes.sqlite'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def build():
    for p in (QUESTS_DB, SCENES_DB):
        need(p.exists(), f'Missing {p}')
    kickoff = json.loads((PLAN / 'p6-kickoff.json').read_bytes())
    quests = json.loads((PLAN / 'p6-quests.json').read_bytes())
    scenes = json.loads((PLAN / 'p6-scenes.json').read_bytes())
    pres = json.loads((PLAN / 'p6-presentation.json').read_bytes())
    ui = json.loads((PLAN / 'p6-ui.json').read_bytes())
    anim_join = json.loads((PLAN / 'p6-anim-join.json').read_bytes())
    seam = anim_join.get('seam') or {}
    seam_checks = seam.get('checks') or []
    need(
        seam.get('joinComplete') is True
        and seam.get('allChecksPassed') is True
        and bool(seam_checks)
        and all(isinstance(chk, dict) and chk.get('passed') is True for chk in seam_checks)
        and anim_join.get('runtimeClaimsMade') is False,
        'p6-anim-join seam must be joinComplete=true with all checks passed',
    )
    seam_items = seam.get('openItems') or []
    need(seam_items == [], 'p6-anim-join seam must record no open items after full closure')
    p6_closed = next(
        (item for item in (seam.get('closedItems') or []) if isinstance(item, dict) and item.get('phase') == 'P6'),
        None,
    )
    need(
        p6_closed is not None and p6_closed.get('status') == 'closed' and p6_closed.get('state') == 'indirect-route-run',
        'p6-anim-join seam must record the closed P6-scope indirect reachability item',
    )
    need(
        not any(isinstance(item, dict) and item.get('phase') == 'P6' for item in seam_items),
        'p6-anim-join seam must not keep an open P6-scope item',
    )
    p5_open_ids = [
        item.get('id') for item in seam_items if isinstance(item, dict) and item.get('phase') == 'P5'
    ]
    need(p5_open_ids == [], 'p6-anim-join seam must record no open P5.1 items')
    closed_p5_ids = [
        item.get('id') for item in seam.get('closedItems') or []
        if isinstance(item, dict) and item.get('phase') == 'P5'
    ]
    need(sorted(closed_p5_ids) == [
        'P5.1-animset-population-coverage', 'P5.1-graph-ownership', 'P5.1-scene-anims-absent-in-stock',
    ], 'p6-anim-join seam must record all three P5.1 items as closed')
    closed_by_id = {
        item.get('id'): item for item in seam.get('closedItems') or [] if isinstance(item, dict)
    }
    need(
        closed_by_id['P5.1-graph-ownership'].get('state') == 'mis-scoped'
        and closed_by_id['P5.1-animset-population-coverage'].get('state') == 'population-census'
        and closed_by_id['P5.1-scene-anims-absent-in-stock'].get('state') == 'absent-characterized',
        'p6-anim-join seam P5.1 closed-item states drifted',
    )
    direct_counts = seam.get('directCounts') or {}
    remaining = seam.get('remaining') or {}
    need(
        direct_counts.get('animsets') == 3509 and direct_counts.get('totalAnimsets') == 3509
        and direct_counts.get('pairs') == 35604 and direct_counts.get('totalPairs') == 35604
        and direct_counts.get('events') == 86659 and direct_counts.get('totalEvents') == 86659
        and remaining == {'animsets': 0, 'pairs': 0, 'events': 0},
        'p6-anim-join seam must carry the complete 3,509-set decoded join counts with zero remaining',
    )

    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    dbfile = current(HOME, CAT)

    with closing(open_readonly(SCENES_DB)) as sdb, closing(open_readonly(QUESTS_DB)) as qdb, closing(open_readonly(dbfile)) as db:
        # Check 1: Two caller sockets to the same scene remain distinct
        multi_scene = sdb.execute(
            'SELECT scene_key, count(*) AS c FROM callers GROUP BY scene_key HAVING c >= 2 '
            'ORDER BY scene_key LIMIT 1'
        ).fetchone()
        need(multi_scene is not None, 'No shared scene found in scenes.sqlite')
        caller_rows = [
            {
                'callerSid': r[0],
                'callerOrdinal': r[1],
                'callerChunk': r[2],
                'callerNodeId': r[3],
                'callerPath': r[4],
                'socketCount': r[5],
            }
            for r in sdb.execute(
                'SELECT caller_sid, caller_ordinal, caller_chunk, caller_node_id, caller_path, socket_count '
                'FROM callers WHERE scene_key=? ORDER BY caller_sid, caller_ordinal, caller_chunk LIMIT 2',
                (multi_scene[0],),
            )
        ]
        sc = scenes['counts']
        c1_distinct = len({(r['callerSid'], r['callerOrdinal'], r['callerChunk']) for r in caller_rows}) == 2
        c1 = {
            'name': 'twoCallerSocketsRemainDistinct',
            'kind': 'check',
            'passed': bool(c1_distinct and sc['multiCallSiteSceneTargets'] > 0 and sc['multiCallerResourceSceneTargets'] > 0),
            'summary': (
                f"Scene `{multi_scene[0]}` keeps {len(caller_rows)} distinct caller nodes from 2 distinct caller resources "
                f"(totals: {sc['multiCallSiteSceneTargets']:,} ≥2 call sites, "
                f"{sc['multiCallerNodeIdSceneTargets']:,} ≥2 distinct node IDs, "
                f"{sc['multiCallerResourceSceneTargets']:,} ≥2 distinct caller resources)."
            ),
            'witness': {'sceneKey': multi_scene[0], 'callers': caller_rows},
        }

        # Check 2 & 3: Supplied fact excludes one route; removing it restores uncertainty
        cond_row = qdb.execute(
            "SELECT sid, ordinal, chunk, fact_name, comparison, value FROM facts "
            "WHERE role='condition' AND fact_name IS NOT NULL AND value IS NOT NULL "
            "ORDER BY sid, ordinal, chunk LIMIT 1"
        ).fetchone()
        need(cond_row is not None, 'No fact condition found in quests.sqlite')
        fsid, ford, fchunk, fname, fcmp, fval = cond_row
        match_val, excl_val = opposing_fact_values(fcmp, fval)
        eval_match = evaluate_fact_condition(fname, fcmp, fval, {fname: match_val})
        eval_excl = evaluate_fact_condition(fname, fcmp, fval, {fname: excl_val})
        eval_absent = evaluate_fact_condition(fname, fcmp, fval, {})

        c2 = {
            'name': 'suppliedFactExcludesOneRoute',
            'passed': (eval_match == 'true' and eval_excl == 'false'),
            'summary': (
                f"Fact `{fname}` ({fcmp or 'Equal'} {fval}) evaluates to `true` for `{match_val}` "
                f"and `false` for `{excl_val}` (excludes route)."
            ),
            'witness': {
                'sid': fsid,
                'ordinal': ford,
                'chunk': fchunk,
                'factName': fname,
                'comparison': fcmp or 'Equal',
                'targetValue': fval,
                'matchingValue': match_val,
                'excludingValue': excl_val,
                'evalMatch': eval_match,
                'evalExclude': eval_excl,
            },
        }
        c3 = {
            'name': 'removingFactRestoresUncertainty',
            'passed': (eval_absent == 'unknown'),
            'summary': f"Removing `{fname}` yields `{eval_absent}` (uncertainty restored).",
            'witness': {
                'factName': fname,
                'facts': {},
                'evalAbsent': eval_absent,
            },
        }

        # Check 4: Missing language pack distinguished from missing dialogue key (live DB check)
        w = pres['availabilityWitness']
        installed_voice = set(pres['installedVoiceLanguages'])
        real_row = db.execute(
            'SELECT 1 FROM providers WHERE k=? AND sid=? AND ordinal=?',
            (w['sampleKey'], w['sampleSid'], w['sampleOrdinal']),
        ).fetchone()
        absent_row = db.execute(
            'SELECT 1 FROM providers WHERE k=? AND sid IN (16, 42)',
            ('depot:0',),
        ).fetchone()
        live_keys = {'en': {w['sampleKey']} if real_row else set()}
        r_pres = classify_dialogue_availability(installed_voice, live_keys, 'en', w['sampleKey'])
        r_mkey = classify_dialogue_availability(installed_voice, live_keys, 'en', 'depot:0')
        r_mpack = classify_dialogue_availability(installed_voice, live_keys, 'ja', w['sampleKey'])
        c4 = {
            'name': 'missingLanguagePackDistinctFromMissingKey',
            'passed': (
                real_row is not None
                and absent_row is None
                and r_pres == 'present'
                and r_mkey == 'missing-dialogue-key'
                and r_mpack == 'missing-language-pack'
            ),
            'summary': (
                f"Live stock251 check: `en`+{w['sampleKey']} -> `{r_pres}`, "
                f"`en`+`depot:0` -> `{r_mkey}`, `ja`+{w['sampleKey']} -> `{r_mpack}`."
            ),
            'witness': {
                'enPresent': r_pres,
                'enMissingKey': r_mkey,
                'jaMissingPack': r_mpack,
            },
        }

    # Check 5 (regression-pin): runtimeClaimsMade = false flags + prose regex scan across P6 docs
    flags = {
        'p6-kickoff.json': kickoff.get('runtimeClaimsMade'),
        'p6-quests.json': quests.get('runtimeClaimsMade'),
        'p6-scenes.json': scenes.get('runtimeClaimsMade'),
        'p6-presentation.json': pres.get('runtimeClaimsMade'),
        'p6-ui.json': ui.get('runtimeClaimsMade'),
    }
    p6_docs = [
        ROOT / 'docs' / 'P6_KICKOFF.md',
        ROOT / 'docs' / 'P6_QUESTS.md',
        ROOT / 'docs' / 'P6_SCENES.md',
        ROOT / 'docs' / 'P6_PRESENTATION.md',
        ROOT / 'docs' / 'P6_UI.md',
    ]
    prose_hits = scan_docs_for_playback_claims(p6_docs)
    c5 = {
        'name': 'staticAnalysisMakesNoPlaybackClaim',
        'kind': 'regression-pin',
        'passed': all(v is False for v in flags.values()) and len(prose_hits) == 0,
        'summary': (
            'Regression-pin: all 5 upstream Phase 6 evidence JSONs carry `runtimeClaimsMade = false` '
            f"and regex prose scan across {len(p6_docs)} P6 docs found {len(prose_hits)} affirmative playback-claim hits "
            '(regression-pin only, not semantic proof).'
        ),
        'witness': {
            'flags': flags,
            'markdownFilesScanned': [p.name for p in p6_docs],
            'proseHits': prose_hits,
        },
    }

    checks = [c1, c2, c3, c4, c5]
    all_ok = all(c['passed'] for c in checks)

    return {
        'schema': 1,
        'phase': 'P6',
        'package': 'P6.5',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'status': 'passed-offline' if all_ok else 'failed',
        'allChecksPassed': all_ok,
        'runtimeClaimsMade': False,
        'checks': checks,
        'openItems': [],
        'closedItems': [p6_closed.get('id')],
        'seamStatus': {
            'source': 'planning/p6-anim-join.json',
            'joinComplete': seam.get('joinComplete'),
            'allChecksPassed': seam.get('allChecksPassed'),
            'checksPassed': sum(1 for chk in seam_checks if chk.get('passed')),
            'checksTotal': len(seam_checks),
            'directCounts': direct_counts,
            'remaining': remaining,
            'openP5ScopeItemIds': p5_open_ids,
            'closedP5ScopeItemIds': closed_p5_ids,
            'openP6ScopeItemIds': [],
            'closedP6ScopeItemIds': [p6_closed.get('id')],
            'runtimeClaimsMade': False,
        },
        'coverage': {
            'quests': quests['counts']['questQuestResource'],
            'questPhases': quests['counts']['questQuestPhaseResource'],
            'questNodes': quests['counts']['nodes'],
            'questConnections': quests['counts']['connections'],
            'scenes': sc['scenes'],
            'distinctSceneKeys': sc['distinctSceneKeys'],
            'callerLinks': sc['callerLinks'],
            'calledDistinctSceneKeys': sc['calledDistinctSceneKeys'],
            'resolvedSceneTargets': sc['resolvedSceneTargets'],
            'unresolvedSceneTargets': sc['unresolvedSceneTargets'],
            'multiCallSiteSceneTargets': sc['multiCallSiteSceneTargets'],
            'multiCallerNodeIdSceneTargets': sc['multiCallerNodeIdSceneTargets'],
            'multiCallerResourceSceneTargets': sc['multiCallerResourceSceneTargets'],
            'sceneRowsWithQuestCallers': sc['sceneRowsWithQuestCallers'],
            'sceneRowsWithoutQuestCallers': sc['sceneRowsWithoutQuestCallers'],
            'distinctSceneKeysWithQuestCallers': sc['distinctSceneKeysWithQuestCallers'],
            'distinctSceneKeysWithoutQuestCallers': sc['distinctSceneKeysWithoutQuestCallers'],
            'langArchives': pres['archiveCount'],
            'textProviders': pres['totalTextProviders'],
            'voiceProviders': pres['totalVoiceProviders'],
            'missingVoiceLanguages': len(pres['textLanguagesWithoutVoicePack']),
            'uiResources': ui['counts']['totalResources'],
            'atlasParts': ui['counts']['atlasParts'],
            'journalEntryChunks': ui['counts']['journalEntryChunks'],
        },
        'limits': [
            'Offline static analysis of stock PC 2.51: built without a live run; no save access, mods or playback assertions.',
            f"{sc['unresolvedSceneTargets']} of {sc['calledDistinctSceneKeys']:,} distinct scene targets called by quests have `providers = 0` in stock PC 2.51 (itemized in `planning/p6-scenes.json` and `docs/P6_SCENES.md`).",
            '1 duplicate decoded scene key has quest callers (`depot:3972557298831193486`, `sid=34`, `ordinal=9241/9242`), reconciling 1,961 scene rows vs 1,960 distinct keys with callers.',
            '18 of 19 installed text languages have no installed voice pack in this stock installation (optional storefront audio downloads; not an EDGEdb defect).',
            'Check 5 (`staticAnalysisMakesNoPlaybackClaim`) is a regression-pin (flag + regex scan), not a semantic proof over prose.',
            f"Closed P6-scope item `{p6_closed.get('id')}` (`{p6_closed.get('state')}`): the indirect scene reachability route has been run (docs/P6_INDIRECT_REACH.md); on the earlier 30-set sample the workspot route recovered 1 set (+4 pairs, +8 events) and the entity-template route had no scene entry point. The direct scene join (`seam.joinComplete = true`, `allChecksPassed = {str(seam.get('allChecksPassed')).lower()}`) now covers {direct_counts.get('animsets', 0)} of {direct_counts.get('totalAnimsets', 0)} sets, {direct_counts.get('pairs', 0)} of {direct_counts.get('totalPairs', 0)} pairs and {direct_counts.get('events', 0):,} of {direct_counts.get('totalEvents', 0):,} events using the full decoded census (planning/p51-animset-census.json); remaining sets, pairs and events are {remaining.get('animsets', 0)}, {remaining.get('pairs', 0)} and {remaining.get('events', 0)}. All 3,509 existing scene-referenced sets join directly; 17,315 scene-referenced `.anims` keys have no stock provider and remain absent negative evidence.",
            "Closed upstream P5-scope items: `P5.1-graph-ownership` (mis-scoped: `animAnimGraph` has no animset-typed property or property path), `P5.1-animset-population-coverage` (population-census: all 3,509 existing scene-referenced animsets decoded — 35,605 entries, 35,604 distinct pairs, 86,659 events, 43,801 scene edges) and `P5.1-scene-anims-absent-in-stock` (absent-characterized: 17,320 of 20,829 scene-referenced `.anims` keys across all scene copies absent in stock: 17,315 named-scene of 20,824 + 5 unnamed-only; all classified with no provider created); recorded in planning/p6-anim-join.json, planning/p51-animset-census.json and planning/p5-motion-index.json.",
            'Dynamic runtime fact side effects, live quest state transitions, and live audio/subtitle playback are outside offline scope.',
        ],
    }


def main():
    ap = argparse.ArgumentParser(description='Build or check Phase 6 exit report.')
    ap.add_argument('--check', action='store_true', help='Verify JSON and markdown match live SQLite indexes.')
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
        'ok': True,
        'status': report['status'],
        'allChecksPassed': report['allChecksPassed'],
        'checksPassed': sum(1 for c in report['checks'] if c['passed']),
        'checksTotal': len(report['checks']),
    }))


if __name__ == '__main__':
    main()
