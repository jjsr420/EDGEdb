"""Pure helpers for Phase 6.2 scene and caller-socket indexing."""

SCENE_SCHEMA = """
CREATE TABLE IF NOT EXISTS scenes (
    sid INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    k TEXT NOT NULL,
    path TEXT,
    sha TEXT NOT NULL,
    chunks INTEGER NOT NULL,
    entry_points INTEGER NOT NULL,
    exit_points INTEGER NOT NULL,
    actors INTEGER NOT NULL,
    player_actors INTEGER NOT NULL,
    props INTEGER NOT NULL,
    effect_defs INTEGER NOT NULL,
    effect_instances INTEGER NOT NULL,
    interruption_scenarios INTEGER NOT NULL,
    choice_nodes INTEGER NOT NULL,
    section_nodes INTEGER NOT NULL,
    dialog_events INTEGER NOT NULL,
    quest_nodes INTEGER NOT NULL,
    caller_count INTEGER NOT NULL,
    PRIMARY KEY (sid, ordinal)
);
CREATE TABLE IF NOT EXISTS callers (
    scene_key TEXT NOT NULL,
    caller_sid INTEGER NOT NULL,
    caller_ordinal INTEGER NOT NULL,
    caller_chunk INTEGER NOT NULL,
    caller_node_id INTEGER,
    caller_path TEXT,
    socket_count INTEGER NOT NULL,
    PRIMARY KEY (scene_key, caller_sid, caller_ordinal, caller_chunk)
);
CREATE INDEX IF NOT EXISTS idx_scenes_k ON scenes(k);
CREATE INDEX IF NOT EXISTS idx_callers_scene ON callers(scene_key);
"""


def parse_array_len(val):
    if val is None:
        return 0
    try:
        return int(val)
    except (TypeError, ValueError):
        return 0


def render_scenes_markdown(summary):
    c = summary['counts']
    p5 = summary['p5Join']
    lines = [
        '# Phase 6.2 — Scene & Caller-Socket Index',
        '',
        f"- Catalog: `{summary['catalog']}` (snapshot `{summary['snapshot'][:12]}...`, generation `{summary['generation'][:12]}...`).",
        "- Local SQLite index: `.local/p6/scenes.sqlite` joined against `.local/p6/quests.sqlite` (`runtimeClaimsMade = false`).",
        '',
        '## Coverage Totals',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| `scnSceneResource` indexed | {c['scenes']:,} |",
        f"| Distinct scene keys | {c['distinctSceneKeys']:,} |",
        f"| Entry points | {c['entryPoints']:,} |",
        f"| Exit points | {c['exitPoints']:,} |",
        f"| Actor slots | {c['actors']:,} |",
        f"| Player actor slots | {c['playerActors']:,} |",
        f"| Prop slots | {c['props']:,} |",
        f"| Effect definitions | {c['effectDefinitions']:,} |",
        f"| Effect instances | {c['effectInstances']:,} |",
        f"| Interruption scenarios | {c['interruptionScenarios']:,} |",
        f"| `scnChoiceNode` chunks | {c['choiceNodes']:,} |",
        f"| `scnSectionNode` chunks | {c['sectionNodes']:,} |",
        f"| `scnDialogLineEvent` chunks | {c['dialogEvents']:,} |",
        f"| `scnQuestNode` chunks | {c['questNodes']:,} |",
        f"| P6.1 caller links preserved | {c['callerLinks']:,} |",
        f"| Distinct scene keys called by P6.1 | {c['calledDistinctSceneKeys']:,} |",
        f"| Called scene keys resolved to decoded `scnSceneResource` | {c['resolvedSceneTargets']:,} |",
        f"| Called scene keys **unresolved** (`providers = 0` in stock 2.51) | {c['unresolvedSceneTargets']:,} |",
        f"| Scene targets with **2+** distinct call sites (`sid, ordinal, chunk`) | {c['multiCallSiteSceneTargets']:,} |",
        f"| Scene targets with **2+** distinct `caller_node_id` values | {c['multiCallerNodeIdSceneTargets']:,} |",
        f"| Scene targets with **2+** distinct caller resources (`sid, ordinal`) | {c['multiCallerResourceSceneTargets']:,} |",
        f"| Decoded scene **rows** with P6.1 direct quest callers | {c['sceneRowsWithQuestCallers']:,} |",
        f"| Decoded scene **rows** with **0** P6.1 direct quest callers | {c['sceneRowsWithoutQuestCallers']:,} |",
        f"| Distinct decoded scene **keys** with P6.1 direct quest callers | {c['distinctSceneKeysWithQuestCallers']:,} |",
        f"| Distinct decoded scene **keys** with **0** P6.1 direct quest callers | {c['distinctSceneKeysWithoutQuestCallers']:,} |",
        '',
        '## Duplicate Scene Keys With Callers',
        '',
    ]
    if summary['duplicateSceneKeysWithCallers']:
        for item in summary['duplicateSceneKeysWithCallers']:
            locs = ', '.join(f"`sid={r['sid']}, ordinal={r['ordinal']}` (`caller_count={r['callerCount']}`)" for r in item['rows'])
            lines.append(f"- `{item['sceneKey']}`: {locs} (explains why row count exceeds distinct key count by 1).")
    else:
        lines.append('- None.')
    lines += [
        '',
        f"## Unresolved Scene Targets ({c['unresolvedSceneTargets']})",
        '',
        '| Scene Key | Name | Providers | Caller Sites |',
        '| --- | --- | ---: | ---: |',
    ]
    for row in summary['unresolvedSceneTargets']:
        nm = f"`{row['name']}`" if row['name'] else '(unnamed)'
        lines.append(f"| `{row['sceneKey']}` | {nm} | {row['providers']} | {row['callerCount']} |")
    lines += [
        '',
        '## P5 Evidence Join',
        '',
        f"- P5.3 priority scene-effect host scenes joined: **{p5['effectHostSceneKeysMatched']}** (`{p5['effectHostSceneKeysTotal']}` total).",
        f"- P5.1 smart-object `.anims` sets referenced directly by indexed scenes: **{p5['smartAnimsetImportsFromScenes']}**.",
        '',
    ]
    return '\n'.join(lines)
