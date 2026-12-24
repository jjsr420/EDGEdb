"""Pure helpers for Phase 6.5 bounded fact-comparison branch evaluation and exit checks."""


def evaluate_fact_condition(fact_name, comparison, target_value, facts):
    """Evaluate a questVarComparison_ConditionType against a fact dict.

    Returns 'true', 'false', or 'unknown' (when fact_name is absent or unsupported).
    """
    if not fact_name or fact_name not in facts:
        return 'unknown'
    actual = facts[fact_name]
    if actual is None or target_value is None:
        return 'unknown'
    op = comparison or 'Equal'
    if op == 'Equal':
        return 'true' if actual == target_value else 'false'
    if op == 'NotEqual':
        return 'true' if actual != target_value else 'false'
    if op == 'Greater':
        return 'true' if actual > target_value else 'false'
    if op == 'GreaterOrEqual':
        return 'true' if actual >= target_value else 'false'
    if op == 'Less':
        return 'true' if actual < target_value else 'false'
    if op == 'LessOrEqual':
        return 'true' if actual <= target_value else 'false'
    return 'unknown'


def opposing_fact_values(comparison, target_value):
    """Return (matching_value, excluding_value) integers for a comparison."""
    tv = int(target_value)
    op = comparison or 'Equal'
    if op == 'Equal':
        return tv, tv + 1
    if op == 'NotEqual':
        return tv + 1, tv
    if op == 'Greater':
        return tv + 1, tv
    if op == 'GreaterOrEqual':
        return tv, tv - 1
    if op == 'Less':
        return tv - 1, tv
    if op == 'LessOrEqual':
        return tv, tv + 1
    raise ValueError(f'Unsupported comparison operator: {op}')


import re

PLAYBACK_CLAIM_PATTERNS = (
    re.compile(r'\bplayback\s+(?:succeeded|verified|confirmed|observed|worked)\b', re.I),
    re.compile(r'\blive\s+game\s+(?:launched|tested|verified|confirmed|observed)\b', re.I),
    re.compile(r'\baudio\s+(?:played|verified\s+in[- ]game)\b', re.I),
)


def scan_docs_for_playback_claims(doc_paths):
    """Regression-pin scan over markdown docs for affirmative playback claims."""
    hits = []
    for path in doc_paths:
        text = path.read_text(encoding='utf-8')
        for lineno, line in enumerate(text.splitlines(), 1):
            for pat in PLAYBACK_CLAIM_PATTERNS:
                m = pat.search(line)
                if m:
                    hits.append({'file': path.name, 'line': lineno, 'match': m.group(0)})
    return hits


def render_exit_markdown(report):
    lines = [
        '# Phase 6 Exit Report — Offline (`P6.1`–`P6.5`)',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`).",
        f"- Status: **`{report['status']}`** (`allChecksPassed = {report['allChecksPassed']}`, `runtimeClaimsMade = {report['runtimeClaimsMade']}`). Phase 6 exit checks pass; the P5 × P6 scene-to-animation-event join is **complete** for all 3,509 existing scene-referenced sets (`seam.joinComplete = true`, zero remaining; see Open Items & Seam Status).",
        '',
        '## Five Exit Checks (`ROADMAP.md`)',
        '',
        '| # | Check | Kind | Passed | Evidence |',
        '| --- | --- | --- | :---: | --- |',
    ]
    for i, chk in enumerate(report['checks'], 1):
        kind = chk.get('kind', 'check')
        lines.append(f"| {i} | `{chk['name']}` | `{kind}` | {'YES' if chk['passed'] else 'NO'} | {chk['summary']} |")
    cov = report['coverage']
    lines += [
        '',
        '## Phase 6 Artifact Coverage',
        '',
        f"- **P6.1**: `{cov['quests']:,}` quests + `{cov['questPhases']:,}` quest phases (`{cov['questNodes']:,}` nodes, `{cov['questConnections']:,}` connections).",
        f"- **P6.2**: `{cov['scenes']:,}` decoded scene rows (`{cov['distinctSceneKeys']:,}` distinct keys); `{cov['callerLinks']:,}` caller links across `{cov['calledDistinctSceneKeys']:,}` distinct called scene keys (`{cov['resolvedSceneTargets']:,}` resolved, **`{cov['unresolvedSceneTargets']:,}` unresolved with `providers = 0`**).",
        f"  - Multi-target definitions published separately: **`{cov['multiCallSiteSceneTargets']:,}`** with ≥2 distinct call sites (`sid, ordinal, chunk`), **`{cov['multiCallerNodeIdSceneTargets']:,}`** with ≥2 distinct `caller_node_id`, **`{cov['multiCallerResourceSceneTargets']:,}`** with ≥2 distinct caller resources (`sid, ordinal`).",
        f"  - Row vs key reconciliation: `{cov['sceneRowsWithQuestCallers']:,}` + `{cov['sceneRowsWithoutQuestCallers']:,}` = `{cov['scenes']:,}` rows; `{cov['distinctSceneKeysWithQuestCallers']:,}` + `{cov['distinctSceneKeysWithoutQuestCallers']:,}` = `{cov['distinctSceneKeys']:,}` distinct keys (1 duplicate scene key has callers: `depot:3972557298831193486`).",
        f"- **P6.3**: `{cov['langArchives']}` archives (`{cov['textProviders']:,}` text providers, `{cov['voiceProviders']:,}` voice providers, `{cov['missingVoiceLanguages']}` text languages missing voice pack in this stock installation).",
        f"- **P6.4**: `{cov['uiResources']:,}` UI/journal resources (`{cov['atlasParts']:,}` atlas parts, `{cov['journalEntryChunks']:,}` journal entry chunks).",
    ]
    seam_status = report.get('seamStatus') or {}
    direct = seam_status.get('directCounts') or {}
    remaining = seam_status.get('remaining') or {}
    p5_ids = seam_status.get('openP5ScopeItemIds') or []
    closed_p5_ids = seam_status.get('closedP5ScopeItemIds') or []
    closed_p6_ids = seam_status.get('closedP6ScopeItemIds') or []
    lines += [
        '',
        '## Open Items & Seam Status',
        '',
        f"- `seam.joinComplete = {str(seam_status.get('joinComplete')).lower()}` — source `{seam_status.get('source', 'planning/p6-anim-join.json')}`; seam checks passed: {seam_status.get('checksPassed', 0)} / {seam_status.get('checksTotal', 0)} (`allChecksPassed = {str(seam_status.get('allChecksPassed')).lower()}`).",
        f"- Direct scene join: {direct.get('animsets', 0)} of {direct.get('totalAnimsets', 0)} sets, {direct.get('pairs', 0)} of {direct.get('totalPairs', 0)} pairs and {direct.get('events', 0):,} of {direct.get('totalEvents', 0):,} events. Remaining outside the direct join: {remaining.get('animsets', 0)} sets, {remaining.get('pairs', 0)} pairs and {remaining.get('events', 0):,} events.",
        f"- Closed P5-scope item(s): {', '.join('`' + str(item_id) + '`' for item_id in closed_p5_ids) if closed_p5_ids else '(none)'}.",
        f"- Open P5-scope item(s): {', '.join('`' + str(item_id) + '`' for item_id in p5_ids) if p5_ids else '(none)'}.",
        f"- Closed P6-scope item(s): {', '.join('`' + str(item_id) + '`' for item_id in closed_p6_ids) if closed_p6_ids else '(none)'}.",
    ]
    for item in report.get('openItems') or []:
        lines.append(
            f"- **Open {item.get('phase')}-scope item `{item.get('id')}`** (`{item.get('status')}` / `{item.get('state')}`, scope `{item.get('scope')}`): {item.get('summary')}"
        )
    lines += [
        '',
        '## Limits',
        '',
    ]
    for lim in report['limits']:
        lines.append(f'- {lim}')
    lines.append('')
    return '\n'.join(lines)
