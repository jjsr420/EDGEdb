"""Build and check Phase 6.1 quest control-flow index (.local/p6/quests.sqlite).

Scans all decoded questQuestResource and questQuestPhaseResource entries in stock PC 2.51.
Writes .local/p6/quests.sqlite, planning/p6-quests.json, and docs/P6_QUESTS.md.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p6_quests import (  # noqa: E402
    QUEST_SCHEMA,
    is_node_class,
    parse_bool_int,
    parse_int,
    render_quests_markdown,
)
from edgedb.storage import HOME, current, open_readonly  # noqa: E402
from edgedb.structures import Objects  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p6-quests.json'
DOC = ROOT / 'docs' / 'P6_QUESTS.md'
SQLITE_OUT = HOME / 'p6' / 'quests.sqlite'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def _summarize_db(qdb, snap, gen):
    r_tot = qdb.execute(
        'SELECT count(*), coalesce(sum(graphs),0), coalesce(sum(nodes),0), coalesce(sum(sockets),0), '
        'coalesce(sum(connections),0), coalesce(sum(facts_set),0), coalesce(sum(facts_cond),0), '
        'coalesce(sum(scene_calls),0), coalesce(sum(phase_calls),0) FROM resources'
    ).fetchone()
    by_root = {
        r[0]: r[1]
        for r in qdb.execute('SELECT root, count(*) FROM resources GROUP BY root ORDER BY root')
    }
    distinct_scenes = qdb.execute(
        "SELECT count(DISTINCT target_key) FROM nodes WHERE target_kind='scene' AND target_key IS NOT NULL"
    ).fetchone()[0]
    multi_call_site = qdb.execute(
        "SELECT count(*) FROM (SELECT target_key FROM nodes WHERE target_kind='scene' AND target_key IS NOT NULL "
        "GROUP BY target_key HAVING count(*) >= 2)"
    ).fetchone()[0]
    multi_node_id = qdb.execute(
        "SELECT count(*) FROM (SELECT target_key FROM nodes WHERE target_kind='scene' AND target_key IS NOT NULL "
        "GROUP BY target_key HAVING count(DISTINCT node_id) >= 2)"
    ).fetchone()[0]
    multi_resource = qdb.execute(
        "SELECT count(*) FROM (SELECT target_key FROM nodes WHERE target_kind='scene' AND target_key IS NOT NULL "
        "GROUP BY target_key HAVING count(DISTINCT sid || ':' || ordinal) >= 2)"
    ).fetchone()[0]
    top_nodes = [
        [r[0], r[1]]
        for r in qdb.execute(
            'SELECT class, count(*) AS c FROM nodes GROUP BY class ORDER BY c DESC, class ASC LIMIT 20'
        )
    ]
    cmp_types = [
        [r[0] or '(default:Equal)', r[1]]
        for r in qdb.execute(
            "SELECT comparison, count(*) AS c FROM facts WHERE role='condition' "
            "GROUP BY comparison ORDER BY c DESC, comparison ASC"
        )
    ]
    return {
        'schema': 1,
        'phase': 'P6',
        'package': 'P6.1',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'counts': {
            'resources': r_tot[0],
            'questQuestResource': by_root.get('questQuestResource', 0),
            'questQuestPhaseResource': by_root.get('questQuestPhaseResource', 0),
            'graphs': r_tot[1],
            'nodes': r_tot[2],
            'sockets': r_tot[3],
            'connections': r_tot[4],
            'factsSet': r_tot[5],
            'factsCondition': r_tot[6],
            'sceneCalls': r_tot[7],
            'phaseCalls': r_tot[8],
            'distinctSceneTargets': distinct_scenes,
            'multiCallSiteSceneTargets': multi_call_site,
            'multiCallerNodeIdSceneTargets': multi_node_id,
            'multiCallerResourceSceneTargets': multi_resource,
        },
        'topNodeClasses': top_nodes,
        'factComparisonTypes': cmp_types,
        'runtimeClaimsMade': False,
    }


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

    with closing(open_readonly(dbfile)) as db, closing(open_readonly(ix_path)) as ix, closing(sqlite3.connect(tmp_db)) as qdb:
        qdb.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;')
        qdb.executescript(QUEST_SCHEMA)
        target_shas = {
            r[0]: r[1]
            for r in ix.execute(
                "SELECT sha, root FROM records WHERE root IN ('questQuestResource', 'questQuestPhaseResource')"
            )
        }
        insp_rows = [
            (r[0], r[1], r[2], r[3], target_shas[r[3]])
            for r in db.execute("SELECT sid, ordinal, k, sha FROM inspections WHERE status='decoded' ORDER BY sid, ordinal")
            if r[3] in target_shas
        ]

        names_cache = {}
        for sid, ord_, key, sha, root_cls in insp_rows:
            if key not in names_cache:
                nm = db.execute('SELECT name FROM names WHERE k=? LIMIT 1', (key,)).fetchone()
                names_cache[key] = nm[0] if nm else None
            path = names_cache[key]
            imports = {
                pos: dst
                for pos, dst in db.execute(
                    "SELECT pos, dst FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h'",
                    (key, sid, ord_),
                )
            }
            o = Objects(folder, ix, {'sha': sha})
            socket_owner = {}
            graphs = 0
            nodes_rows = []
            sockets_rows = []
            conns_rows = []
            facts_rows = []
            scene_calls = 0
            phase_calls = 0

            for ci, obj in enumerate(o.objects):
                cls = obj[0]
                if cls == 'questGraphDefinition':
                    graphs += 1
                elif is_node_class(cls):
                    node_id = None
                    sock_count = 0
                    target_key = None
                    target_kind = None
                    for r in o.fields(ci):
                        fp, kind, val, imp_idx = r[0], r[4], r[5], r[6]
                        if fp == 'id' and kind == 'scalar':
                            node_id = parse_int(val)
                        elif fp.startswith('sockets[') and kind == 'handle':
                            sock_count += 1
                            socket_owner[imp_idx] = ci
                        elif cls == 'questSceneNodeDefinition' and fp == 'sceneFile' and kind == 'import':
                            target_key = imports.get(imp_idx)
                            target_kind = 'scene'
                        elif cls == 'questPhaseNodeDefinition' and fp == 'phaseResource' and kind == 'import':
                            target_key = imports.get(imp_idx)
                            target_kind = 'phase'
                    if target_kind == 'scene' and target_key is not None:
                        scene_calls += 1
                    elif target_kind == 'phase' and target_key is not None:
                        phase_calls += 1
                    nodes_rows.append((sid, ord_, ci, cls, node_id, sock_count, target_key, target_kind))
                elif cls == 'graphGraphConnectionDefinition':
                    src_c = None
                    dst_c = None
                    for r in o.fields(ci):
                        if r[0] == 'source' and r[4] == 'handle':
                            src_c = r[6]
                        elif r[0] == 'destination' and r[4] == 'handle':
                            dst_c = r[6]
                    conns_rows.append((sid, ord_, ci, src_c, dst_c))
                elif cls == 'questSetVar_NodeType':
                    fname = None
                    val_i = None
                    exact = None
                    for r in o.fields(ci):
                        if r[0] == 'factName':
                            fname = r[5]
                        elif r[0] == 'value':
                            val_i = parse_int(r[5])
                        elif r[0] == 'setExactValue':
                            exact = parse_bool_int(r[5])
                    facts_rows.append((sid, ord_, ci, 'set', fname, None, val_i, exact))
                elif cls == 'questVarComparison_ConditionType':
                    fname = None
                    val_i = None
                    cmp_t = None
                    for r in o.fields(ci):
                        if r[0] == 'factName':
                            fname = r[5]
                        elif r[0] == 'value':
                            val_i = parse_int(r[5])
                        elif r[0] == 'comparisonType':
                            cmp_t = r[5]
                    facts_rows.append((sid, ord_, ci, 'condition', fname, cmp_t, val_i, None))

            for ci, obj in enumerate(o.objects):
                if obj[0] != 'questSocketDefinition':
                    continue
                sname = None
                stype = None
                for r in o.fields(ci):
                    if r[0] == 'name':
                        sname = r[5]
                    elif r[0] == 'type':
                        stype = r[5]
                sockets_rows.append((sid, ord_, ci, socket_owner.get(ci), sname, stype))

            f_set = sum(1 for r in facts_rows if r[3] == 'set')
            f_cond = sum(1 for r in facts_rows if r[3] == 'condition')
            qdb.execute(
                'INSERT INTO resources VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (sid, ord_, key, path, root_cls, sha, len(o.objects), graphs,
                 len(nodes_rows), len(sockets_rows), len(conns_rows),
                 f_set, f_cond, scene_calls, phase_calls),
            )
            if nodes_rows:
                qdb.executemany('INSERT INTO nodes VALUES (?,?,?,?,?,?,?,?)', nodes_rows)
            if sockets_rows:
                qdb.executemany('INSERT INTO sockets VALUES (?,?,?,?,?,?)', sockets_rows)
            if conns_rows:
                qdb.executemany('INSERT INTO connections VALUES (?,?,?,?,?)', conns_rows)
            if facts_rows:
                qdb.executemany('INSERT INTO facts VALUES (?,?,?,?,?,?,?,?)', facts_rows)

        qdb.commit()
        summary = _summarize_db(qdb, snap, gen)

    tmp_db.replace(SQLITE_OUT)
    return summary


def check():
    need(SQLITE_OUT.exists(), f'Missing {SQLITE_OUT}')
    need(OUT.exists(), f'Missing {OUT}')
    need(DOC.exists(), f'Missing {DOC}')
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    with closing(open_readonly(SQLITE_OUT)) as qdb:
        summary = _summarize_db(qdb, snap, gen)
    raw_json = (json.dumps(summary, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_quests_markdown(summary).encode('utf-8')
    need(OUT.read_bytes() == raw_json, f'{OUT} is out of date')
    need(DOC.read_bytes() == raw_md, f'{DOC} is out of date')
    return summary


def main():
    ap = argparse.ArgumentParser(description='Build or check P6.1 quest control-flow index.')
    ap.add_argument('--check', action='store_true', help='Verify SQLite, JSON and markdown without modifying files.')
    args = ap.parse_args()
    if args.check:
        summary = check()
    else:
        summary = build()
        OUT.write_bytes((json.dumps(summary, indent=2, sort_keys=False) + '\n').encode('utf-8'))
        DOC.write_bytes(render_quests_markdown(summary).encode('utf-8'))
    print(json.dumps({'ok': True, **summary['counts']}))


if __name__ == '__main__':
    main()
