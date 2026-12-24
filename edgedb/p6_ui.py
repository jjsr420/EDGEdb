"""Pure helpers for Phase 6.4 UI, journal, atlas, and style traceability."""

UI_ROOTS = (
    'inkWidgetLibraryResource',
    'inkTextureAtlas',
    'inkStyleResource',
    'gameJournalResource',
)


def render_ui_markdown(report):
    c = report['counts']
    lines = [
        '# Phase 6.4 — UI, Journal, Atlas & Style Traceability',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`).",
        f"- Strictly offline scan across all **{c['totalResources']:,}** decoded UI/journal resources (`runtimeClaimsMade = false`).",
        '',
        '## Coverage Totals',
        '',
        '| Resource Class | Decoded Entries |',
        '| --- | ---: |',
        f"| `inkWidgetLibraryResource` | {c['inkWidgetLibraryResource']:,} |",
        f"| `inkTextureAtlas` | {c['inkTextureAtlas']:,} |",
        f"| `inkStyleResource` | {c['inkStyleResource']:,} |",
        f"| `gameJournalResource` | {c['gameJournalResource']:,} |",
        f"| **Total** | **{c['totalResources']:,}** |",
        '',
        '## Extracted Structure Counts',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Widget library items (`libraryItems`) | {c['libraryItems']:,} |",
        f"| `inkTextureSlot` chunks | {c['textureSlots']:,} |",
        f"| `inkTextureAtlas` parts (`slots[*].parts`) | {c['atlasParts']:,} |",
        f"| `inkStyle` entries (`styles`) | {c['styles']:,} |",
        f"| `gameJournalEntry` / subclass chunks | {c['journalEntryChunks']:,} |",
        f"| Outgoing import edges from UI/journal resources | {c['outgoingImportEdges']:,} |",
        '',
        '## Sample Traceable Atlas Part',
        '',
    ]
    ex = report['atlasPartSample']
    if ex:
        lines.append(
            f"- `{ex['atlasPath']}` (`{ex['atlasKey']}`, `sid={ex['sid']}`, `ordinal={ex['ordinal']}`) "
            f"→ part `{ex['partName']}` (chunk `{ex['chunk']}`)"
        )
    else:
        lines.append('- None recorded.')
    lines.append('')
    return '\n'.join(lines)
