"""Pure helpers for Phase 7.5 exit checks and prose claim scanning."""
import re

RUNTIME_CLAIM_RE = re.compile(
    r'\b('
    r'loaded at runtime|streamed at runtime|rendered in[- ]game|'
    r'confirmed in[- ]game|observed in[- ]game|verified in[- ]game|'
    r'spawned in[- ]game|executes in[- ]game|ran in[- ]game'
    r')\b',
    re.IGNORECASE,
)


def scan_docs_for_runtime_claims(doc_texts):
    """Return list of (doc_name, line_no, matched_phrase) for prose runtime claims."""
    hits = []
    for name, text in sorted(doc_texts.items()):
        for idx, line in enumerate(text.splitlines(), start=1):
            for m in RUNTIME_CLAIM_RE.finditer(line):
                hits.append({'doc': name, 'line': idx, 'match': m.group(0)})
    return hits


def render_exit_markdown(report):
    c = report['checks']
    mc = report['independentClients']['mapClient']
    rc = report['independentClients']['resourceClient']
    lines = [
        '# Phase 7.5 — Exit Report (Offline)',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`).",
        f"- Status: **{report['status']}** (**{report['passedChecks']} / {report['totalChecks']}** checks passed; `runtimeClaimsMade = false`).",
        '',
        '## Exit Checks',
        '',
        '| # | Check | Kind | Result | Evidence |',
        '| ---: | --- | --- | --- | --- |',
    ]
    for i, chk in enumerate(c, start=1):
        res = 'PASS' if chk['passed'] else 'FAIL'
        lines.append(f"| {i} | `{chk['name']}` | `{chk['kind']}` | **{res}** | {chk['evidence']} |")
    lines += [
        '',
        '## Independent Client Demonstration',
        '',
        f"- **Map client (`region/bounds` query)** on `{mc['bounds']}`: returned **{mc['matchedDescriptors']:,}** overlapping sector descriptors (first: `{mc['sampleSectorKey']}`).",
        f"- **Resource client (`shared-asset` reverse lookup)** on `{rc['assetKey']}` (`{rc['assetName']}`): returned **{rc['distinctImportingSectors']:,}** distinct importing streaming-sector keys (**{rc['sectorEdgeOccurrences']:,}** sector edge occurrences; catalog total is **{rc['catalogEdgeOccurrences']:,}** edge occurrences across **{rc['catalogDistinctSources']:,}** distinct sources, excluding **{rc['nonSectorSourceCount']:,}** non-sector source).",
        '',
        '## Upstream Artifacts',
        '',
        '- `planning/p7-kickoff.json` / `docs/P7_KICKOFF.md`',
        '- `planning/p7-world.json` / `docs/P7_WORLD.md` / `.local/p7/world.sqlite`',
        '- `planning/p7-infra.json` / `docs/P7_INFRA.md`',
        '- `planning/p7-spatial.json` / `docs/P7_SPATIAL.md`',
        '- `planning/p7-activation.json` / `docs/P7_ACTIVATION.md`',
        '- `planning/p7-exit.json` / `docs/P7_EXIT.md`',
        '',
    ]
    return '\n'.join(lines)
