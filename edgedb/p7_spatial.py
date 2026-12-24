"""Pure spatial query and transform helpers for Phase 7.3."""
import math


def box_contains_point(box, x, y, z):
    return (
        box[0] <= x <= box[3]
        and box[1] <= y <= box[4]
        and box[2] <= z <= box[5]
    )


def boxes_intersect(a, b):
    return (
        a[0] <= b[3] and a[3] >= b[0]
        and a[1] <= b[4] and a[4] >= b[1]
        and a[2] <= b[5] and a[5] >= b[2]
    )


def box_crosses_plane_x(box, x_plane):
    return box[0] < x_plane < box[3]


def compose_translation_scale_yaw(parent, local):
    """Compose a nested (tx, ty, tz, scale, yaw_deg) transform deterministically.

    Applies parent translation + scaled/rotated local translation.
    """
    px, py, pz, ps, pyaw = parent
    lx, ly, lz, ls, lyaw = local
    rad = math.radians(pyaw)
    ca, sa = math.cos(rad), math.sin(rad)
    rx = (lx * ca - ly * sa) * ps
    ry = (lx * sa + ly * ca) * ps
    rz = lz * ps
    return (
        round(px + rx, 6),
        round(py + ry, 6),
        round(pz + rz, 6),
        round(ps * ls, 6),
        round((pyaw + lyaw) % 360.0, 6),
    )


def query_point(wdb, x, y, z, limit=50):
    rows = wdb.execute(
        'SELECT block_sid, block_ordinal, desc_idx, sector_key, category, '
        'min_x, min_y, min_z, max_x, max_y, max_z '
        'FROM sector_descriptors '
        'WHERE min_x <= ? AND max_x >= ? AND min_y <= ? AND max_y >= ? AND min_z <= ? AND max_z >= ? '
        'ORDER BY block_sid, block_ordinal, desc_idx LIMIT ?',
        (x, x, y, y, z, z, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def query_bounds(wdb, min_x, min_y, min_z, max_x, max_y, max_z, limit=50):
    rows = wdb.execute(
        'SELECT block_sid, block_ordinal, desc_idx, sector_key, category, '
        'min_x, min_y, min_z, max_x, max_y, max_z '
        'FROM sector_descriptors '
        'WHERE min_x <= ? AND max_x >= ? AND min_y <= ? AND max_y >= ? AND min_z <= ? AND max_z >= ? '
        'ORDER BY block_sid, block_ordinal, desc_idx LIMIT ?',
        (max_x, min_x, max_y, min_y, max_z, min_z, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def query_missing_bounds(wdb):
    rows = wdb.execute(
        'SELECT block_sid, block_ordinal, desc_idx, sector_key, category '
        'FROM sector_descriptors '
        'WHERE min_x IS NULL OR min_y IS NULL OR min_z IS NULL '
        'OR max_x IS NULL OR max_y IS NULL OR max_z IS NULL '
        'ORDER BY block_sid, block_ordinal, desc_idx'
    ).fetchall()
    return [dict(r) for r in rows]


def render_spatial_markdown(report):
    c = report['counts']
    pw = report['pointQueryWitness']
    bw = report['boundsQueryWitness']
    sw = report['sharedAssetWitness']
    lines = [
        '# Phase 7.3 — Spatial Lookup & Shared-Asset Instances (Offline)',
        '',
        f"- Catalog: `{report['catalog']}` (snapshot `{report['snapshot'][:12]}...`, generation `{report['generation'][:12]}...`).",
        "- Queries run directly against `.local/p7/world.sqlite` and `stock251` read-only (`runtimeClaimsMade = false`).",
        '',
        '## Spatial Index Coverage',
        '',
        '| Metric | Count |',
        '| --- | ---: |',
        f"| Indexed descriptors with 3D bounds | {c['descriptorsWithBounds']:,} |",
        f"| Indexed descriptors missing 3D bounds (still searchable) | {c['descriptorsMissingBounds']:,} |",
        f"| Descriptors crossing origin plane `X = 0` | {c['descriptorsCrossingX0']:,} |",
        f"| Descriptors crossing origin plane `Y = 0` | {c['descriptorsCrossingY0']:,} |",
        '',
        '## Live Query Witnesses',
        '',
        f"- **Point query** at `({pw['x']}, {pw['y']}, {pw['z']})`: matched **{pw['matchCount']}** overlapping sector descriptors (first: `{pw['sampleSectorKey']}`).",
        f"- **Bounds query** (`±50 m` cube around witness point): matched **{bw['matchCount']}** sector descriptors.",
        f"- **Shared-asset reverse lookup** (`{sw['assetKey']}`, `{sw['assetName']}`): referenced by **{sw['distinctImportingSectors']:,}** distinct streaming-sector keys (**{sw['sectorEdgeOccurrences']:,}** sector edge occurrences; catalog total is **{sw['catalogEdgeOccurrences']:,}** edge occurrences across **{sw['catalogDistinctSources']:,}** distinct sources, excluding **{sw['nonSectorSourceCount']:,}** non-sector source).",
        '',
    ]
    return '\n'.join(lines)
