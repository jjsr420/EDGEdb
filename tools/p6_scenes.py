"""Build and check Phase 6.2 scene index (.local/p6/scenes.sqlite).

Scans all decoded scnSceneResource entries in stock PC 2.51, preserves distinct caller
sockets from .local/p6/quests.sqlite, and joins P5 evidence where available.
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

from edgedb.p6_scenes import (  # noqa: E402
    SCENE_SCHEMA,
    parse_array_len,
    render_scenes_markdown,
)
from edgedb.storage import HOME, current, open_readonly  # noqa: E402
from edgedb.structures import Objects  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p6-scenes.json'
DOC = ROOT / 'docs' / 'P6_SCENES.md'
QUESTS_DB = HOME / 'p6' / 'quests.sqlite'
SQLITE_OUT = HOME / 'p6' / 'scenes.sqlite'
CAT = 'stock251'

ROOT_ARRAY_FIELDS = (
    'entryPoints',
    'exitPoints',
    'actors',
    'playerActors',
    'props',
    'effectDefinitions',
    'effectInstances',
    'interruptionScenarios',
)


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def _summarize_db(db, sdb, snap, gen, p5_join):
    tot = sdb.execute(
        'SELECT count(*), count(DISTINCT k), coalesce(sum(entry_points),0), coalesce(sum(exit_points),0), '
        'coalesce(sum(actors),0), coalesce(sum(player_actors),0), coalesce(sum(props),0), '
        'coalesce(sum(effect_defs),0), coalesce(sum(effect_instances),0), '
        'coalesce(sum(interruption_scenarios),0), coalesce(sum(choice_nodes),0), '
        'coalesce(sum(section_nodes),0), coalesce(sum(dialog_events),0), coalesce(sum(quest_nodes),0), '
        'coalesce(sum(CASE WHEN caller_count=0 THEN 1 ELSE 0 END),0), '
        'coalesce(sum(CASE WHEN caller_count>0 THEN 1 ELSE 0 END),0) FROM scenes'
    ).fetchone()
    distinct_with_callers = sdb.execute(
        'SELECT count(DISTINCT k) FROM scenes WHERE caller_count > 0'
    ).fetchone()[0]
    distinct_without_callers = sdb.execute(
        'SELECT count(DISTINCT k) FROM scenes WHERE caller_count = 0'
    ).fetchone()[0]
    dup_with_callers = [
        {
            'sceneKey': r[0],
            'rows': [
                {'sid': rr[0], 'ordinal': rr[1], 'path': rr[2], 'callerCount': rr[3]}
                for rr in sdb.execute(
                    'SELECT sid, ordinal, path, caller_count FROM scenes WHERE k=? ORDER BY sid, ordinal',
                    (r[0],),
                )
            ],
        }
        for r in sdb.execute(
            'SELECT k FROM scenes GROUP BY k '
            'HAVING count(*) > 1 AND sum(CASE WHEN caller_count>0 THEN 1 ELSE 0 END) > 0 '
            'ORDER BY k'
        )
    ]
    caller_links = sdb.execute('SELECT count(*) FROM callers').fetchone()[0]
    multi_call_site = sdb.execute(
        'SELECT count(*) FROM (SELECT scene_key FROM callers GROUP BY scene_key HAVING count(*) >= 2)'
    ).fetchone()[0]
    multi_node_id = sdb.execute(
        'SELECT count(*) FROM (SELECT scene_key FROM callers GROUP BY scene_key HAVING count(DISTINCT caller_node_id) >= 2)'
    ).fetchone()[0]
    multi_resource = sdb.execute(
        "SELECT count(*) FROM (SELECT scene_key FROM callers GROUP BY scene_key HAVING count(DISTINCT caller_sid || ':' || caller_ordinal) >= 2)"
    ).fetchone()[0]
    called_counts = {
        r[0]: r[1]
        for r in sdb.execute('SELECT scene_key, count(*) FROM callers GROUP BY scene_key ORDER BY scene_key')
    }
    decoded_keys = {r[0] for r in sdb.execute('SELECT DISTINCT k FROM scenes')}
    unresolved_rows = []
    for uk in sorted(set(called_counts) - decoded_keys):
        prov = db.execute('SELECT count(*) FROM providers WHERE k=?', (uk,)).fetchone()[0]
        nm = db.execute('SELECT name FROM names WHERE k=? LIMIT 1', (uk,)).fetchone()
        unresolved_rows.append({
            'sceneKey': uk,
            'name': nm[0] if nm else None,
            'providers': prov,
            'callerCount': called_counts[uk],
        })
    return {
        'schema': 1,
        'phase': 'P6',
        'package': 'P6.2',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'counts': {
            'scenes': tot[0],
            'distinctSceneKeys': tot[1],
            'entryPoints': tot[2],
            'exitPoints': tot[3],
            'actors': tot[4],
            'playerActors': tot[5],
            'props': tot[6],
            'effectDefinitions': tot[7],
            'effectInstances': tot[8],
            'interruptionScenarios': tot[9],
            'choiceNodes': tot[10],
            'sectionNodes': tot[11],
            'dialogEvents': tot[12],
            'questNodes': tot[13],
            'callerLinks': caller_links,
            'calledDistinctSceneKeys': len(called_counts),
            'resolvedSceneTargets': len(called_counts) - len(unresolved_rows),
            'unresolvedSceneTargets': len(unresolved_rows),
            'multiCallSiteSceneTargets': multi_call_site,
            'multiCallerNodeIdSceneTargets': multi_node_id,
            'multiCallerResourceSceneTargets': multi_resource,
            'sceneRowsWithQuestCallers': tot[15],
            'sceneRowsWithoutQuestCallers': tot[14],
            'distinctSceneKeysWithQuestCallers': distinct_with_callers,
            'distinctSceneKeysWithoutQuestCallers': distinct_without_callers,
        },
        'duplicateSceneKeysWithCallers': dup_with_callers,
        'unresolvedSceneTargets': unresolved_rows,
        'p5Join': p5_join,
        'runtimeClaimsMade': False,
    }


def _compute_p5_join(db, sdb):
    p5_rec = json.loads((PLAN / 'p5-recovery.json').read_bytes())
    p5_mot = json.loads((PLAN / 'p5-motion-index.json').read_bytes())
    scene_effect_hosts = sorted({
        h['src']
        for t in p5_rec['p5_3_effectHosts']['targets']
        if t['category'] == 'scene-effect-definition'
        for h in t['hosts']
    })
    matched = 0
    for sk in scene_effect_hosts:
        if sdb.execute('SELECT 1 FROM scenes WHERE k=? LIMIT 1', (sk,)).fetchone():
            matched += 1
    scene_keys = {r[0] for r in sdb.execute('SELECT DISTINCT k FROM scenes')}
    smart_sets = {p['set'] for p in p5_mot['pairs']}
    anim_imports = 0
    for ss in sorted(smart_sets):
        for (src,) in db.execute('SELECT src FROM edges WHERE dst=?', (ss,)):
            if src in scene_keys:
                anim_imports += 1
    return {
        'effectHostSceneKeysTotal': len(scene_effect_hosts),
        'effectHostSceneKeysMatched': matched,
        'smartAnimsetImportsFromScenes': anim_imports,
    }


def build():
    need(QUESTS_DB.exists(), f'Missing {QUESTS_DB}; run tools/p6_quests.py first')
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

    with closing(open_readonly(dbfile)) as db, closing(open_readonly(ix_path)) as ix, \
            closing(open_readonly(QUESTS_DB)) as qdb, closing(sqlite3.connect(tmp_db)) as sdb:
        sdb.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;')
        sdb.executescript(SCENE_SCHEMA)

        # Pull all distinct caller links from P6.1 quests.sqlite
        callers_by_scene = Counter()
        caller_rows = []
        for scene_key, csid, cord, cchunk, cid, cpath, scnt in qdb.execute(
            "SELECT n.target_key, n.sid, n.ordinal, n.chunk, n.node_id, r.path, n.socket_count "
            "FROM nodes n JOIN resources r ON r.sid=n.sid AND r.ordinal=n.ordinal "
            "WHERE n.target_kind='scene' AND n.target_key IS NOT NULL "
            "ORDER BY n.target_key, n.sid, n.ordinal, n.chunk"
        ):
            callers_by_scene[scene_key] += 1
            caller_rows.append((scene_key, csid, cord, cchunk, cid, cpath, scnt))
        if caller_rows:
            sdb.executemany('INSERT INTO callers VALUES (?,?,?,?,?,?,?)', caller_rows)

        target_shas = {
            r[0] for r in ix.execute("SELECT sha FROM records WHERE root='scnSceneResource'")
        }
        insp_rows = [
            (r[0], r[1], r[2], r[3])
            for r in db.execute("SELECT sid, ordinal, k, sha FROM inspections WHERE status='decoded' ORDER BY sid, ordinal")
            if r[3] in target_shas
        ]

        names_cache = {}
        scene_rows = []
        for sid, ord_, key, sha in insp_rows:
            if key not in names_cache:
                nm = db.execute('SELECT name FROM names WHERE k=? LIMIT 1', (key,)).fetchone()
                names_cache[key] = nm[0] if nm else None
            o = Objects(folder, ix, {'sha': sha})
            rcounts = {f: 0 for f in ROOT_ARRAY_FIELDS}
            for r in o.fields(0):
                if r[0] in rcounts and r[4] == 'array':
                    rcounts[r[0]] = parse_array_len(r[5])
            choices = 0
            sections = 0
            dialogs = 0
            qnodes = 0
            for obj in o.objects:
                cls = obj[0]
                if cls == 'scnChoiceNode':
                    choices += 1
                elif cls == 'scnSectionNode':
                    sections += 1
                elif cls == 'scnDialogLineEvent':
                    dialogs += 1
                elif cls == 'scnQuestNode':
                    qnodes += 1
            scene_rows.append((
                sid, ord_, key, names_cache[key], sha, len(o.objects),
                rcounts['entryPoints'], rcounts['exitPoints'],
                rcounts['actors'], rcounts['playerActors'], rcounts['props'],
                rcounts['effectDefinitions'], rcounts['effectInstances'],
                rcounts['interruptionScenarios'],
                choices, sections, dialogs, qnodes,
                callers_by_scene.get(key, 0),
            ))
        sdb.executemany('INSERT INTO scenes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', scene_rows)
        sdb.commit()
        p5_join = _compute_p5_join(db, sdb)
        summary = _summarize_db(db, sdb, snap, gen, p5_join)

    tmp_db.replace(SQLITE_OUT)
    return summary


def check():
    need(SQLITE_OUT.exists(), f'Missing {SQLITE_OUT}')
    need(OUT.exists(), f'Missing {OUT}')
    need(DOC.exists(), f'Missing {DOC}')
    dbfile = current(HOME, CAT)
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    with closing(open_readonly(dbfile)) as db, closing(open_readonly(SQLITE_OUT)) as sdb:
        p5_join = _compute_p5_join(db, sdb)
        summary = _summarize_db(db, sdb, snap, gen, p5_join)
    raw_json = (json.dumps(summary, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_scenes_markdown(summary).encode('utf-8')
    need(OUT.read_bytes() == raw_json, f'{OUT} is out of date')
    need(DOC.read_bytes() == raw_md, f'{DOC} is out of date')
    return summary


def main():
    ap = argparse.ArgumentParser(description='Build or check P6.2 scene index.')
    ap.add_argument('--check', action='store_true', help='Verify SQLite, JSON and markdown without modifying files.')
    args = ap.parse_args()
    if args.check:
        summary = check()
    else:
        summary = build()
        OUT.write_bytes((json.dumps(summary, indent=2, sort_keys=False) + '\n').encode('utf-8'))
        DOC.write_bytes(render_scenes_markdown(summary).encode('utf-8'))
    print(json.dumps({'ok': True, **summary['counts'], 'p5Join': summary['p5Join']}))


if __name__ == '__main__':
    main()
