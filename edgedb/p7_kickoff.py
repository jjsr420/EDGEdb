"""Pure helpers for Phase 7 kickoff inventory and planning."""

WORLD_ROOT_SQL = (
    "root LIKE 'world%' OR root LIKE 'CWorld%' OR root LIKE '%Sector%' OR root LIKE '%Streaming%' "
    "OR root LIKE '%Nav%' OR root LIKE '%Terrain%' OR root LIKE '%Foliage%' OR root LIKE '%Collision%' "
    "OR root LIKE '%Traffic%' OR root LIKE '%Road%'"
)


def _pct(part, total):
    return f"{(100.0 * part / total):.1f}%" if total else 'n/a'


def render_p7_kickoff_markdown(report):
    c = report['counts']
    seam = report['seam']
    direct = seam['directCounts']
    remaining = seam['remaining']
    lines = [
        '# Phase 7 Kickoff — World, Streaming & Spatial Queries (Offline)',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`).",
        f"- Status: **`{report['status']}`** (`runtimeClaimsMade = {report['runtimeClaimsMade']}`).",
        '- Dependencies satisfied: **P3** (structures) and **P4** (gameplay conditions) are complete; **P6** quest/scene indexes are available offline for `P7.4` joins.',
        '',
        '## Stock PC `2.51` World / Streaming / Spatial Census',
        '',
        f"- Matched decoded root classes: **{c['matchedRootClasses']}**",
        f"- Total matched decoded entries: **{c['totalMatchedDecoded']:,}**",
        '',
        '| Root Class | Decoded Entries |',
        '| --- | ---: |',
    ]
    for root_cls, cnt in report['rootCounts']:
        lines.append(f'| `{root_cls}` | {cnt:,} |')
    lines += [
        '',
        '## Planned Work Packages (`P7.1`–`P7.5`)',
        '',
        '- **P7.1 — Model physical placement:** Index `worldWorldListResource`, `worldStreamingWorld`, `worldStreamingBlock`, and `worldStreamingSector` / `worldStreamingSectorInplaceContent` hierarchy and transforms (`.local/p7/world.sqlite`).',
        '- **P7.2 — Trace shared infrastructure:** Support matrix across geometry, terrain, foliage, collision, navigation, acoustic zones, effects, prefabs, environment, and traffic resources.',
        '- **P7.3 — Spatial lookup:** Point/bounds/neighborhood queries over indexed placements and bounds; preserve cross-sector instances and entries with missing coordinates.',
        '- **P7.4 — Link activation rules:** Annotate streaming/distance/restriction/quest rules where stored and join P6 routes by explicit evidence (keeping spatial overlap separate).',
        '- **P7.5 — Independent client demo & exit checks:** Verify nested transforms, boundary-crossing placement, shared-asset instance accounting, proximity-only triggers, and discoverable disabled layers.',
        '',
        f"## P5 × P6 Seam Status (`joinComplete: {str(seam['joinComplete']).lower()}`)",
        '',
        f"- Direct scene import join ([animation join](P6_ANIM_JOIN.md), `planning/p6-anim-join.json`) covers **{direct['animsets']:,} of {direct['totalAnimsets']:,}** sets ({_pct(direct['animsets'], direct['totalAnimsets'])}), **{direct['pairs']:,} of {direct['totalPairs']:,}** pairs ({_pct(direct['pairs'], direct['totalPairs'])}), and **{direct['events']:,} of {direct['totalEvents']:,}** events ({_pct(direct['events'], direct['totalEvents'])}).",
        f"- Remaining outside the direct join: **{remaining['animsets']} sets**, **{remaining['pairs']} pairs**, **{remaining['events']:,} events**. The join is **{'complete' if seam['joinComplete'] else 'not complete'}** (`joinComplete = {str(seam['joinComplete']).lower()}`); {seam['checksPassed']} of {seam['checksTotal']} seam checks pass (`allChecksPassed = {str(seam['allChecksPassed']).lower()}`). 17,320 scene-referenced `.anims` keys absent in stock across all scene copies (17,315 named-scene + 5 unnamed-only) remain absent negative evidence.",
    ]
    for item in seam['openItems']:
        lines.append(
            f"- **Open {item['phase']}-scope item `{item['id']}`** (`{item['status']}` / `{item['state']}`, scope `{item['scope']}`): {item['summary']}"
        )
    for item in seam.get('closedItems') or []:
        lines.append(
            f"- **Closed {item['phase']}-scope item `{item['id']}`** (`{item['status']}` / `{item['state']}`, scope `{item['scope']}`): {item['summary']}"
        )
    lines.append('')
    return '\n'.join(lines)
