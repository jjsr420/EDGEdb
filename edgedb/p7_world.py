"""Pure helpers for Phase 7.1 world, block, and streaming-sector indexing."""
import re

WORLD_SCHEMA = """
CREATE TABLE IF NOT EXISTS worlds (
    sid INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    k TEXT NOT NULL,
    path TEXT,
    root TEXT NOT NULL,
    sha TEXT NOT NULL,
    version INTEGER,
    min_x REAL, min_y REAL, min_z REAL,
    max_x REAL, max_y REAL, max_z REAL,
    PRIMARY KEY (sid, ordinal)
);
CREATE TABLE IF NOT EXISTS blocks (
    sid INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    k TEXT NOT NULL,
    path TEXT,
    sha TEXT NOT NULL,
    grid_cell INTEGER,
    descriptor_count INTEGER NOT NULL,
    PRIMARY KEY (sid, ordinal)
);
CREATE TABLE IF NOT EXISTS sector_descriptors (
    block_sid INTEGER NOT NULL,
    block_ordinal INTEGER NOT NULL,
    desc_idx INTEGER NOT NULL,
    sector_key TEXT,
    category TEXT,
    block_grid_cell INTEGER,
    num_node_ranges INTEGER,
    variant_count INTEGER NOT NULL,
    min_x REAL, min_y REAL, min_z REAL,
    max_x REAL, max_y REAL, max_z REAL,
    PRIMARY KEY (block_sid, block_ordinal, desc_idx)
);
CREATE TABLE IF NOT EXISTS sector_variants (
    block_sid INTEGER NOT NULL,
    block_ordinal INTEGER NOT NULL,
    desc_idx INTEGER NOT NULL,
    var_idx INTEGER NOT NULL,
    sector_key TEXT,
    node_ref TEXT,
    variant_id INTEGER,
    name TEXT,
    range_index INTEGER,
    PRIMARY KEY (block_sid, block_ordinal, desc_idx, var_idx)
);
CREATE TABLE IF NOT EXISTS sectors (
    sid INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    k TEXT NOT NULL,
    path TEXT,
    sha TEXT NOT NULL,
    chunks INTEGER NOT NULL,
    category TEXT,
    version INTEGER,
    nodes_count INTEGER NOT NULL,
    node_refs_count INTEGER NOT NULL,
    variant_indices_count INTEGER NOT NULL,
    has_descriptor INTEGER NOT NULL,
    PRIMARY KEY (sid, ordinal)
);
CREATE TABLE IF NOT EXISTS sector_node_classes (
    class TEXT PRIMARY KEY,
    count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS inplace_contents (
    sid INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    k TEXT NOT NULL,
    path TEXT,
    sha TEXT NOT NULL,
    inplace_resources_count INTEGER NOT NULL,
    PRIMARY KEY (sid, ordinal)
);
CREATE INDEX IF NOT EXISTS idx_desc_sector_key ON sector_descriptors(sector_key);
CREATE INDEX IF NOT EXISTS idx_desc_bounds ON sector_descriptors(min_x, max_x, min_y, max_y);
CREATE INDEX IF NOT EXISTS idx_var_sector_key ON sector_variants(sector_key);
CREATE INDEX IF NOT EXISTS idx_var_name ON sector_variants(name);
CREATE INDEX IF NOT EXISTS idx_sectors_k ON sectors(k);
CREATE INDEX IF NOT EXISTS idx_sectors_cat ON sectors(category);
"""

DESC_RE = re.compile(r'^descriptors\[(\d+)\]\.(.+)$')
VAR_RE = re.compile(r'^variants\[(\d+)\]\.(.+)$')


def parse_int(val, default=None):
    if val is None:
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def parse_float(val, default=None):
    if val is None:
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def render_world_markdown(summary):
    c = summary['counts']
    lines = [
        '# Phase 7.1 — World, Block & Streaming-Sector Index',
        '',
        f"- Catalog: `{summary['catalog']}` (snapshot `{summary['snapshot'][:12]}...`, generation `{summary['generation'][:12]}...`).",
        "- Local SQLite index: `.local/p7/world.sqlite` (read-only inputs; `runtimeClaimsMade = false`).",
        '',
        '## Coverage Totals',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| `worldWorldListResource` indexed | {c['worldWorldListResource']:,} |",
        f"| `worldStreamingWorld` indexed | {c['worldStreamingWorld']:,} |",
        f"| `worldStreamingBlock` indexed | {c['blocks']:,} |",
        f"| Block sector descriptors | {c['sectorDescriptors']:,} |",
        f"| Descriptors with 3D `streamingBox` bounds | {c['descriptorsWithBounds']:,} |",
        f"| Descriptors missing 3D bounds | {c['descriptorsMissingBounds']:,} |",
        f"| Conditional/layer `variants` rows | {c['sectorVariants']:,} |",
        f"| `worldStreamingSector` rows indexed | {c['sectors']:,} |",
        f"| Distinct decoded sector keys | {c['distinctSectorKeys']:,} |",
        f"| Decoded sector rows matched to a block descriptor | {c['sectorsWithDescriptor']:,} |",
        f"| Decoded sector rows **without** a block descriptor | {c['sectorsWithoutDescriptor']:,} |",
        f"| Total `nodes` array count across sectors | {c['totalNodesArrayLen']:,} |",
        f"| Total `nodeRefs` array count across sectors | {c['totalNodeRefsArrayLen']:,} |",
        f"| `worldStreamingSectorInplaceContent` indexed | {c['inplaceContents']:,} |",
        '',
        '## Sector Categories (Decoded Sectors)',
        '',
        '| Category | Count |',
        '| --- | ---: |',
    ]
    for cat, cnt in summary['sectorCategories']:
        lines.append(f'| `{cat}` | {cnt:,} |')
    lines += [
        '',
        '## Top 20 Node Classes Inside `worldStreamingSector`',
        '',
        '| Node Class | Chunk Count |',
        '| --- | ---: |',
    ]
    for cls, cnt in summary['topNodeClasses']:
        lines.append(f'| `{cls}` | {cnt:,} |')
    lines.append('')
    return '\n'.join(lines)
