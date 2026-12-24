"""Pure helpers for Phase 7.2 shared-infrastructure support matrix."""

INFRA_RULES = (
    ('geometry', ('Mesh', 'Geometry', 'Building', 'Proxy', 'Occluder', 'Decal')),
    ('terrain', ('Terrain', 'Heightfield')),
    ('vegetation', ('Foliage', 'Grass', 'Tree', 'Vegetation')),
    ('collision', ('Collision', 'Physics', 'StaticArea', 'TriggerArea', 'NullArea', 'KillTrigger')),
    ('navigation', ('Nav', 'Locomotion', 'OffMesh', 'Path')),
    ('lighting', ('Light', 'Env', 'ReflectionProbe', 'Fog', 'Sky', 'DistantGI')),
    ('audio', ('Acoustic', 'Audio', 'Sound', 'Ambient', 'Reverb')),
    ('roads_traffic', ('Road', 'Traffic', 'Lane', 'Spline', 'Crosswalk', 'Bridge')),
    ('population_spawners', ('Population', 'Community', 'Crowd', 'Spawn', 'AISpot', 'Workspot', 'Guard', 'Encounter', 'Device', 'Entity', 'Vehicle')),
    ('prefabs_effects', ('Prefab', 'Effect', 'Particle', 'Bink', 'Video', 'Animation')),
)


def classify_node_domain(cls_name):
    """Classify a CR2W world node class into a ROADMAP P7.2 infrastructure domain."""
    for domain, tokens in INFRA_RULES:
        for tok in tokens:
            if tok in cls_name:
                return domain
    return 'other'


def render_infra_markdown(report):
    c = report['counts']
    lines = [
        '# Phase 7.2 — Shared Infrastructure Support Matrix (Offline)',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`).",
        "- Derived from `.local/p7/world.sqlite` (`sector_node_classes`) and `planning/p7-kickoff.json` (`rootCounts`); `runtimeClaimsMade = false`.",
        '',
        '## Domain Support Matrix',
        '',
        '| Domain | Distinct Node Classes | Total Chunks | Share of Chunks | Top Classes |',
        '| --- | ---: | ---: | ---: | --- |',
    ]
    total_chunks = c['totalSectorNodeChunks'] or 1
    for row in report['domains']:
        pct = 100.0 * row['chunkCount'] / total_chunks
        tops = ', '.join(f"`{cls}` ({cnt:,})" for cls, cnt in row['topClasses'])
        lines.append(f"| `{row['domain']}` | {row['classCount']:,} | {row['chunkCount']:,} | {pct:.1f}% | {tops} |")
    lines += [
        '',
        '## Descriptor vs Decoded Sector Reconciliation',
        '',
        f"- Block descriptors referencing a sector key: **{c['descriptorsTotal']:,}** (**{c['distinctDescribedSectorKeys']:,}** distinct keys).",
        f"- Distinct decoded `worldStreamingSector` keys: **{c['distinctDecodedSectorKeys']:,}** (**{c['decodedSectorRows']:,}** decoded rows).",
        f"- Described sector keys resolved to a decoded sector: **{c['resolvedDescribedKeys']:,}**.",
        f"- Described sector keys **unresolved** (`providers = 0` or undecoded): **{c['unresolvedDescribedKeys']:,}**.",
        '',
        '## Limits',
        '',
    ]
    for lim in report['limits']:
        lines.append(f'- {lim}')
    lines.append('')
    return '\n'.join(lines)
