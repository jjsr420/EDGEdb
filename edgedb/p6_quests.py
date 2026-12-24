"""Pure helpers for Phase 6.1 quest control-flow indexing."""

QUEST_SCHEMA = """
CREATE TABLE IF NOT EXISTS resources (
    sid INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    k TEXT NOT NULL,
    path TEXT,
    root TEXT NOT NULL,
    sha TEXT NOT NULL,
    chunks INTEGER NOT NULL,
    graphs INTEGER NOT NULL,
    nodes INTEGER NOT NULL,
    sockets INTEGER NOT NULL,
    connections INTEGER NOT NULL,
    facts_set INTEGER NOT NULL,
    facts_cond INTEGER NOT NULL,
    scene_calls INTEGER NOT NULL,
    phase_calls INTEGER NOT NULL,
    PRIMARY KEY (sid, ordinal)
);
CREATE TABLE IF NOT EXISTS nodes (
    sid INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    chunk INTEGER NOT NULL,
    class TEXT NOT NULL,
    node_id INTEGER,
    socket_count INTEGER NOT NULL,
    target_key TEXT,
    target_kind TEXT,
    PRIMARY KEY (sid, ordinal, chunk)
);
CREATE TABLE IF NOT EXISTS sockets (
    sid INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    chunk INTEGER NOT NULL,
    owner_chunk INTEGER,
    name TEXT,
    socket_type TEXT,
    PRIMARY KEY (sid, ordinal, chunk)
);
CREATE TABLE IF NOT EXISTS connections (
    sid INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    chunk INTEGER NOT NULL,
    src_socket_chunk INTEGER,
    dst_socket_chunk INTEGER,
    PRIMARY KEY (sid, ordinal, chunk)
);
CREATE TABLE IF NOT EXISTS facts (
    sid INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    chunk INTEGER NOT NULL,
    role TEXT NOT NULL,
    fact_name TEXT,
    comparison TEXT,
    value INTEGER,
    set_exact INTEGER,
    PRIMARY KEY (sid, ordinal, chunk)
);
CREATE INDEX IF NOT EXISTS idx_nodes_target ON nodes(target_kind, target_key);
CREATE INDEX IF NOT EXISTS idx_facts_name ON facts(fact_name);
CREATE INDEX IF NOT EXISTS idx_conns_dst ON connections(sid, ordinal, dst_socket_chunk);
"""


def parse_int(val, default=None):
    if val is None:
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def parse_bool_int(val):
    if val is None:
        return None
    if isinstance(val, bool):
        return 1 if val else 0
    s = str(val).strip().lower()
    if s in ('true', '1'):
        return 1
    if s in ('false', '0'):
        return 0
    return None


def is_node_class(cls):
    return cls.endswith('NodeDefinition') and cls.startswith('quest')


def render_quests_markdown(summary):
    lines = [
        '# Phase 6.1 — Quest Control-Flow Index',
        '',
        f"- Catalog: `{summary['catalog']}` (snapshot `{summary['snapshot'][:12]}...`, generation `{summary['generation'][:12]}...`).",
        "- Local SQLite index: `.local/p6/quests.sqlite` (read-only inputs; `runtimeClaimsMade = false`).",
        '',
        '## Coverage Totals',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| `questQuestResource` indexed | {summary['counts']['questQuestResource']:,} |",
        f"| `questQuestPhaseResource` indexed | {summary['counts']['questQuestPhaseResource']:,} |",
        f"| Total quest/phase resources | {summary['counts']['resources']:,} |",
        f"| `questGraphDefinition` chunks | {summary['counts']['graphs']:,} |",
        f"| Quest node chunks (`quest*NodeDefinition`) | {summary['counts']['nodes']:,} |",
        f"| Socket chunks (`questSocketDefinition`) | {summary['counts']['sockets']:,} |",
        f"| Connection chunks (`graphGraphConnectionDefinition`) | {summary['counts']['connections']:,} |",
        f"| Fact setters (`questSetVar_NodeType`) | {summary['counts']['factsSet']:,} |",
        f"| Fact conditions (`questVarComparison_ConditionType`) | {summary['counts']['factsCondition']:,} |",
        f"| Scene call nodes (`questSceneNodeDefinition` with `sceneFile` import) | {summary['counts']['sceneCalls']:,} |",
        f"| Phase call nodes (`questPhaseNodeDefinition` with `phaseResource` import) | {summary['counts']['phaseCalls']:,} |",
        f"| Distinct scene targets called | {summary['counts']['distinctSceneTargets']:,} |",
        f"| Scene targets with **2+** distinct call sites (`sid, ordinal, chunk`) | {summary['counts']['multiCallSiteSceneTargets']:,} |",
        f"| Scene targets with **2+** distinct `node_id` values | {summary['counts']['multiCallerNodeIdSceneTargets']:,} |",
        f"| Scene targets with **2+** distinct caller resources (`sid, ordinal`) | {summary['counts']['multiCallerResourceSceneTargets']:,} |",
        '',
        '## Top Quest Node Classes',
        '',
        '| Node Class | Count |',
        '| --- | ---: |',
    ]
    for cls, cnt in summary['topNodeClasses']:
        lines.append(f'| `{cls}` | {cnt:,} |')
    lines += [
        '',
        '## Top Fact Comparison Types',
        '',
        '| Comparison | Count |',
        '| --- | ---: |',
    ]
    for cmp_name, cnt in summary['factComparisonTypes']:
        lines.append(f'| `{cmp_name}` | {cnt:,} |')
    lines.append('')
    return '\n'.join(lines)
