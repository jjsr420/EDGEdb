"""Pure helpers for Phase 7.4 activation rules and explicit P6 route join."""


def classify_link_evidence(has_explicit_edge, is_spatially_nearby):
    """Keep explicit import/reference evidence strictly separate from proximity."""
    if has_explicit_edge:
        return 'explicit-edge'
    if is_spatially_nearby:
        return 'proximity-only'
    return 'none'


def is_layer_discoverable(variant_count, category):
    """Conditionally disabled or toggled sector layers remain discoverable offline."""
    return bool(variant_count > 0 or category in ('Quest', 'Interior', 'AlwaysLoaded', 'Exterior', 'Navigation'))


def render_activation_markdown(report):
    c = report['counts']
    j = report['explicitP6Join']
    lines = [
        '# Phase 7.4 — Activation Rules & Explicit P6 Route Join (Offline)',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`).",
        '- Strict rule: only explicit CR2W import/reference edges count as links; spatial proximity is never promoted to a causal link (`runtimeClaimsMade = false`).',
        '',
        '## Streaming Category Breakdown (`sector_descriptors`)',
        '',
        '| Category | Descriptor Count | Share |',
        '| --- | ---: | ---: |',
    ]
    total_desc = c['sectorDescriptors'] or 1
    for cat, cnt in report['descriptorCategories']:
        lines.append(f'| `{cat}` | {cnt:,} | {100.0 * cnt / total_desc:.1f}% |')
    lines += [
        '',
        '## Conditional / Layer Variants (`sector_variants`)',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Total variant rows | {c['sectorVariants']:,} |",
        f"| Distinct sector keys with variants | {c['distinctVariantSectorKeys']:,} |",
        f"| Distinct variant names | {c['distinctVariantNames']:,} |",
        f"| Distinct `variant_id` values | {c['distinctVariantIds']:,} |",
        f"| Distinct `node_ref` targets | {c['distinctVariantNodeRefs']:,} |",
        '',
        '### Top 10 Variant Names',
        '',
        '| Name | Count |',
        '| --- | ---: |',
    ]
    for nm, cnt in report['topVariantNames']:
        lines.append(f'| `{nm}` | {cnt:,} |')
    lines += [
        '',
        '## Explicit P6 ↔ P7 Import/Reference Join',
        '',
        '| Direction | Edge Rows | Distinct `(src, dst)` Pairs | Distinct P7 Keys | Distinct P6 Keys |',
        '| --- | ---: | ---: | ---: | ---: |',
        f"| `quest -> p7` | {j['questToP7Edges']:,} | {j['questToP7Pairs']:,} | {j['questToP7DistinctP7']:,} | {j['questToP7DistinctQ']:,} |",
        f"| `scene -> p7` | {j['sceneToP7Edges']:,} | {j['sceneToP7Pairs']:,} | {j['sceneToP7DistinctP7']:,} | {j['sceneToP7DistinctSc']:,} |",
        f"| `p7 -> quest` | {j['p7ToQuestEdges']:,} | {j['p7ToQuestPairs']:,} | {j['p7ToQuestDistinctP7']:,} | {j['p7ToQuestDistinctQ']:,} |",
        f"| `p7 -> scene` | {j['p7ToSceneEdges']:,} | {j['p7ToScenePairs']:,} | {j['p7ToSceneDistinctP7']:,} | {j['p7ToSceneDistinctSc']:,} |",
        '',
        f"- Among distinct P6 scenes imported directly by P7 resources: **{j['p7ToSceneWithQuestCallers']:,}** also have at least one P6 quest caller (joining P7 world/sector assets → P6 scene → P6 quest caller).",
        '',
        '## Sample Explicit `p7 -> scene` Links',
        '',
        '| P7 Resource Key | Scene Key | Scene Path | Has Quest Caller |',
        '| --- | --- | --- | --- |',
    ]
    for row in report['sampleExplicitSceneLinks']:
        lines.append(
            f"| `{row['p7Key']}` | `{row['sceneKey']}` | `{row['scenePath'] or ''}` | `{'yes' if row['hasQuestCaller'] else 'no'}` |"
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
