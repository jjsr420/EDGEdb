// EDGEdb whole-database graph layer: map (file-type families), class (one family,
// top files + folder areas) and file (one key, in/out top neighbours).
// Read-only SQL over edb_names / edb_edges / edb_providers / edb_inspections /
// edb_classifications. Map and class payloads are cached in-process with
// stale-while-revalidate; the first map build takes ~15 s on stock251.

export const GRAPH_CATALOGS = ['stock251', 'stock25'];

// Family order is the display order on the map (large families first, 'other' last).
export const GRAPH_FAMILIES = [
  { id: 'textures',   label: 'Textures',    color: '#b18cff', exts: ['xbm', 'dds'] },
  { id: 'meshes',     label: 'Meshes',      color: '#19f3ff', exts: ['mesh', 'w2mesh'] },
  { id: 'world',      label: 'World',       color: '#ffb347', exts: ['streamingsector', 'streamingsector_inplace', 'streamingblock', 'world', 'cfoliage', 'navmesh', 'gidata', 'cminimap', 'envprobe', 'workspot'] },
  { id: 'audio',      label: 'Audio',       color: '#7ee787', exts: ['wem', 'bnk', 'bk2', 'opusinfo'] },
  { id: 'materials',  label: 'Materials',   color: '#ff5fd2', exts: ['mt', 'remt', 'mlsetup', 'mltemplate', 'mlmask', 'mi', 'matlib'] },
  { id: 'entities',   label: 'Entities',    color: '#ffd335', exts: ['ent'] },
  { id: 'data',       label: 'Data',        color: '#7ee7f2', exts: ['json', 'tweakdb', 'bin', 'csv', 'array'] },
  { id: 'animation',  label: 'Animation',   color: '#5aa9ff', exts: ['anims', 'animset', 'rig'] },
  { id: 'effects',    label: 'Effects',     color: '#ff8a5c', exts: ['effect', 'particle'] },
  { id: 'scenes',     label: 'Scenes',      color: '#e879f9', exts: ['scene', 'questphase', 'quest'] },
  { id: 'appearances',label: 'Appearances', color: '#f472b6', exts: ['app'] },
  { id: 'ui',         label: 'UI',          color: '#94a3b8', exts: [], prefix: 'ink' },
  { id: 'other',      label: 'Other',       color: '#64748b', exts: [] },
];

const FAMILY_BY_ID = new Map(GRAPH_FAMILIES.map((f) => [f.id, f]));
const EXT_TO_FAMILY = new Map();
for (const f of GRAPH_FAMILIES) for (const e of f.exts) EXT_TO_FAMILY.set(e, f.id);

export function graphFamilyOfExt(ext) {
  const x = String(ext ?? '').toLowerCase();
  if (x.startsWith('ink')) return 'ui';
  return EXT_TO_FAMILY.get(x) ?? 'other';
}

export function graphFamilyOfName(name) {
  const base = String(name ?? '').split('\\').pop().split('/').pop();
  const i = base.lastIndexOf('.');
  return graphFamilyOfExt(i >= 0 ? base.slice(i + 1) : '');
}

function extOfName(name) {
  const base = String(name ?? '').split('\\').pop().split('/').pop();
  const i = base.lastIndexOf('.');
  return i >= 0 ? base.slice(i + 1).toLowerCase() : '';
}

// SQL CASE for the extension families, generated from GRAPH_FAMILIES so the JS and
// SQL mappings cannot drift. 'ui' (ink* prefix) and 'other' are handled outside it.
const EXT_CASE_SQL = GRAPH_FAMILIES
  .filter((f) => f.exts.length)
  .map((f) => `WHEN ext IN (${f.exts.map((e) => `'${e}'`).join(',')}) THEN '${f.id}'`)
  .join(' ');

// One row per key: its smallest name and the extension of that name. MATERIALIZED is
// required: inlining this CTE makes the planner re-scan edb_names for every edge join.
const F_CTE = `f AS MATERIALIZED (
  SELECT k, name, ext,
    CASE WHEN ext LIKE 'ink%' THEN 'ui' ${EXT_CASE_SQL} ELSE 'other' END AS fam
  FROM (
    SELECT k, min(name) AS name,
           lower(coalesce(substring(min(name) from '\\.([^.\\\\/]+)$'), '')) AS ext
    FROM edb_names WHERE catalog = $1 GROUP BY k
  ) s
)`;

// Folder area of a name: "first\\second" for game paths, '(root)' otherwise.
const AREA_SQL = `CASE WHEN position(chr(92) in name) > 0
  THEN split_part(name, chr(92), 1) || chr(92) || split_part(name, chr(92), 2)
  ELSE '(root)' END`;

const VERB_COUNTS = `count(*)::bigint AS links,
  count(*) FILTER (WHERE e.verb = 'imports')::bigint AS loads,
  count(*) FILTER (WHERE e.verb IN ('embeds', 'embedded'))::bigint AS embeds,
  count(*) FILTER (WHERE e.verb = 'container-entry')::bigint AS container,
  count(*) FILTER (WHERE e.verb IS NULL OR e.verb NOT IN ('imports', 'embeds', 'embedded', 'container-entry'))::bigint AS other`;

const num = (v) => (v == null ? 0 : Number(v));
const TTL_MS = 15 * 60 * 1000;
const MAX_CACHE = 32; // least-recently-used entries kept in process; area-filtered class views cannot grow it without bound
const TOP_FILES = 240;
const TOP_NEIGHBOURS = 12;

export function createGraph(pool) {
  const cache = new Map();   // cacheKey -> { at, data }
  const pending = new Map(); // cacheKey -> Promise

  async function cached(key, compute, ttlMs = TTL_MS) {
    const hit = cache.get(key);
    if (hit) {
      cache.delete(key); cache.set(key, hit); // mark as most recently used
      if (Date.now() - hit.at > ttlMs && !pending.has(key)) {
        // stale-while-revalidate: return the stale copy now, refresh in the background
        refresh(key, compute, ttlMs).catch(() => {});
      }
      return hit.data;
    }
    return refresh(key, compute, ttlMs);
  }

  function refresh(key, compute, ttlMs) {
    if (pending.has(key)) return pending.get(key);
    const p = (async () => {
      const data = await compute();
      cache.delete(key);
      cache.set(key, { at: Date.now(), data });
      while (cache.size > MAX_CACHE) cache.delete(cache.keys().next().value);
      return data;
    })().finally(() => pending.delete(key));
    pending.set(key, p);
    return p;
  }

  /* ---------- level 0: whole-database map ---------- */

  async function computeMap(catalog) {
    const sql = `WITH ${F_CTE},
    edges AS (
      SELECT coalesce(a.fam, 'other') AS src, coalesce(b.fam, 'other') AS dst,
        count(*)::bigint AS links,
        count(*) FILTER (WHERE e.verb = 'imports')::bigint AS loads,
        count(*) FILTER (WHERE e.verb IN ('embeds', 'embedded'))::bigint AS embeds,
        count(*) FILTER (WHERE e.verb = 'container-entry')::bigint AS container,
        count(*) FILTER (WHERE e.verb IS NULL OR e.verb NOT IN ('imports', 'embeds', 'embedded', 'container-entry'))::bigint AS other
      FROM edb_edges e LEFT JOIN f a ON a.k = e.src LEFT JOIN f b ON b.k = e.dst
      WHERE e.catalog = $1
      GROUP BY 1, 2
    )
    SELECT 'node' AS kind, fam AS a, NULL::text AS b,
           files AS n, NULL::bigint AS n2, NULL::bigint AS n3, NULL::bigint AS n4, NULL::bigint AS n5
    FROM (SELECT fam, count(*)::bigint AS files FROM f GROUP BY 1) n
    UNION ALL
    SELECT 'edge', src, dst, links, loads, embeds, container, other FROM edges
    ORDER BY 1, 4 DESC`;
    const r = await pool.query(sql, [catalog]);
    const fam = new Map(GRAPH_FAMILIES.map((f) => [f.id, {
      id: f.id, label: f.label, color: f.color, files: 0, out: 0, in: 0, self: 0,
    }]));
    const edges = [];
    const totals = { files: 0, links: 0, loads: 0, embeds: 0, container: 0, other: 0 };
    for (const row of r.rows) {
      if (row.kind === 'node') {
        const f = fam.get(row.a);
        if (f) f.files = num(row.n);
      } else {
        const e = {
          src: row.a, dst: row.b,
          links: num(row.n), loads: num(row.n2), embeds: num(row.n3),
          container: num(row.n4), other: num(row.n5),
        };
        edges.push(e);
        totals.links += e.links;
        totals.loads += e.loads;
        totals.embeds += e.embeds;
        totals.container += e.container;
        totals.other += e.other;
      }
    }
    for (const f of fam.values()) totals.files += f.files;
    for (const e of edges) {
      const a = fam.get(e.src);
      const b = fam.get(e.dst);
      if (a) a.out += e.links;
      if (b) b.in += e.links;
      if (e.src === e.dst && a) a.self += e.links;
    }
    edges.sort((x, y) => y.links - x.links || x.src.localeCompare(y.src) || x.dst.localeCompare(y.dst));
    return {
      catalog,
      generatedAt: new Date().toISOString(),
      totals,
      families: [...fam.values()],
      edges,
    };
  }

  async function getMap(catalog) {
    return cached(`map:${catalog}`, () => computeMap(catalog));
  }

  /* ---------- level 1: one family ---------- */

  async function computeClass(catalog, family, area) {
    const sql = `WITH ${F_CTE},
    m AS MATERIALIZED (
      SELECT k, name, ext FROM f WHERE fam = $2 AND ($3::text = '' OR ${AREA_SQL} = $3::text)
    ),
    deg AS MATERIALIZED (
      SELECT k, sum(o)::int AS out_n, sum(i)::int AS in_n FROM (
        SELECT e.src AS k, 1 AS o, 0 AS i FROM edb_edges e JOIN m ON m.k = e.src WHERE e.catalog = $1
        UNION ALL
        SELECT e.dst, 0, 1 FROM edb_edges e JOIN m ON m.k = e.dst WHERE e.catalog = $1
      ) d GROUP BY k
    ),
    top AS MATERIALIZED (
      SELECT m.k, m.name, m.ext,
        coalesce(deg.out_n, 0) AS out, coalesce(deg.in_n, 0) AS inn,
        (coalesce(deg.out_n, 0) + coalesce(deg.in_n, 0)) AS links
      FROM m LEFT JOIN deg ON deg.k = m.k
      ORDER BY links DESC, m.name
      LIMIT ${TOP_FILES}
    ),
    areas AS MATERIALIZED (
      SELECT ${AREA_SQL} AS area, count(*)::bigint AS files FROM f WHERE fam = $2 GROUP BY 1
    ),
    edges AS MATERIALIZED (
      SELECT e.src, e.dst, ${VERB_COUNTS}
      FROM edb_edges e JOIN top a ON a.k = e.src JOIN top b ON b.k = e.dst
      WHERE e.catalog = $1
      GROUP BY 1, 2
      ORDER BY 3 DESC, 1, 2
      LIMIT 801
    )
    SELECT 'meta' AS kind, NULL::text AS a, NULL::text AS b,
      (SELECT count(*) FROM m)::bigint AS n, (SELECT count(*) FROM f WHERE fam = $2)::bigint AS n2,
      (SELECT count(*) FROM top)::bigint AS n3, NULL::bigint AS n4, NULL::bigint AS n5
    UNION ALL
    SELECT 'area', area, NULL, files, NULL::bigint, NULL::bigint, NULL::bigint, NULL::bigint FROM areas
    UNION ALL
    SELECT 'file', k, name, out, inn, NULL::bigint, NULL::bigint, NULL::bigint FROM top
    UNION ALL
    SELECT 'edge', src, dst, links, loads, embeds, container, other FROM edges`;
    const r = await pool.query(sql, [catalog, family, area]);
    let inScope = 0;
    let familyFiles = 0;
    const areas = [];
    const items = [];
    const edges = [];
    for (const row of r.rows) {
      if (row.kind === 'meta') {
        inScope = num(row.n); familyFiles = num(row.n2);
      } else if (row.kind === 'area') {
        areas.push({ area: row.a ?? '(root)', files: num(row.n) });
      } else if (row.kind === 'file') {
        items.push({
          k: row.a, name: row.b ?? '', ext: extOfName(row.b),
          out: num(row.n), in: num(row.n2), links: num(row.n) + num(row.n2),
          area: areaOfName(row.b),
        });
      } else {
        edges.push({
          src: row.a, dst: row.b, links: num(row.n), loads: num(row.n2),
          embeds: num(row.n3), container: num(row.n4), other: num(row.n5),
        });
      }
    }
    areas.sort((x, y) => y.files - x.files || x.area.localeCompare(y.area));
    const edgesTruncated = edges.length > 800;
    if (edgesTruncated) edges.length = 800;
    return { catalog, family, familyFiles, area, inScope, shown: items.length, areas, items, edges, edgesTruncated };
  }

  function areaOfName(name) {
    const s = String(name ?? '');
    const parts = s.split('\\');
    return parts.length > 1 ? `${parts[0]}\\${parts[1]}` : '(root)';
  }

  async function getClass(catalog, family, area) {
    const a = area || '';
    return cached(`class:${catalog}:${family}:${a}`, async () => {
      const [map, base] = await Promise.all([
        getMap(catalog),
        computeClass(catalog, family, a),
      ]);
      const f = FAMILY_BY_ID.get(family);
      const familyEdges = map.edges.filter((e) => e.src === family || e.dst === family);
      const targets = familyEdges.filter((e) => e.src === family && e.dst !== family)
        .map((e) => ({ family: e.dst, label: labelOf(e.dst), color: colorOf(e.dst), links: e.links, loads: e.loads, embeds: e.embeds, container: e.container, other: e.other }));
      const sources = familyEdges.filter((e) => e.dst === family && e.src !== family)
        .map((e) => ({ family: e.src, label: labelOf(e.src), color: colorOf(e.src), links: e.links, loads: e.loads, embeds: e.embeds, container: e.container, other: e.other }));
      const selfEdge = familyEdges.find((e) => e.src === family && e.dst === family);
      return {
        catalog, family, label: f?.label ?? family, color: f?.color ?? '#64748b',
        familyFiles: base.familyFiles,
        area: base.area || null,
        inScope: base.inScope, shown: base.shown,
        areas: base.areas, items: base.items, edges: base.edges, edgesTruncated: base.edgesTruncated,
        targets, sources, selfLinks: selfEdge?.links ?? 0,
      };
    });
  }

  function labelOf(id) { return FAMILY_BY_ID.get(id)?.label ?? id; }
  function colorOf(id) { return FAMILY_BY_ID.get(id)?.color ?? '#64748b'; }

  /* ---------- level 2: one file ---------- */

  async function neighbourSide(catalog, key, dir) {
    const col = dir === 'out' ? 'src' : 'dst';
    const other = dir === 'out' ? 'dst' : 'src';
    const [totalsR, topR] = await Promise.all([
      pool.query(
        `SELECT count(*)::bigint AS links, count(DISTINCT ${other})::int AS others,
           count(*) FILTER (WHERE verb = 'imports')::bigint AS loads,
           count(*) FILTER (WHERE verb IN ('embeds', 'embedded'))::bigint AS embeds,
           count(*) FILTER (WHERE verb = 'container-entry')::bigint AS container,
           count(*) FILTER (WHERE verb IS NULL OR verb NOT IN ('imports', 'embeds', 'embedded', 'container-entry'))::bigint AS other
         FROM edb_edges WHERE catalog = $1 AND ${col} = $2`, [catalog, key]),
      pool.query(
        `SELECT e.${other} AS k, ${VERB_COUNTS},
           (SELECT min(n.name) FROM edb_names n WHERE n.catalog = $1 AND n.k = e.${other}) AS name
         FROM edb_edges e
         WHERE e.catalog = $1 AND e.${col} = $2
         GROUP BY e.${other}
         ORDER BY links DESC, k
         LIMIT ${TOP_NEIGHBOURS}`, [catalog, key]),
    ]);
    const t = totalsR.rows[0] ?? {};
    const top = topR.rows.map((row) => ({
      k: row.k, name: row.name ?? '', ext: extOfName(row.name),
      family: graphFamilyOfName(row.name),
      links: num(row.links), loads: num(row.loads), embeds: num(row.embeds),
      container: num(row.container), other: num(row.other),
    }));
    return {
      links: num(t.links), others: num(t.others), loads: num(t.loads),
      embeds: num(t.embeds), container: num(t.container), other: num(t.other), top,
    };
  }

  async function getFile(catalog, key) {
    // Keys are opaque strings (depot:…, opus.audio:…); reject empty, over-long, or path-like values.
    if (!/^[^\s/\\]{1,160}$/.test(key)) return null;
    const [metaR, out, inn] = await Promise.all([
      pool.query(
        `SELECT
           (SELECT min(name) FROM edb_names WHERE catalog = $1 AND k = $2) AS name,
           (SELECT count(DISTINCT name) FROM edb_names WHERE catalog = $1 AND k = $2)::int AS names,
           (SELECT count(*) FROM edb_providers WHERE catalog = $1 AND k = $2)::int AS copies,
           (SELECT coalesce(sum(stored_size), 0) FROM edb_providers WHERE catalog = $1 AND k = $2)::bigint AS stored_bytes,
           (SELECT min(kind) FROM edb_inspections WHERE catalog = $1 AND k = $2) AS kind,
           c.review, c.kind AS class_kind, c.data_type,
           left(c.explanation, 600) AS explanation,
           coalesce((c.evidence -> 'flags') ? 'closed', false) AS closed
         FROM (SELECT 1) x
         LEFT JOIN edb_classifications c ON c.catalog = $1 AND c.key = $2`, [catalog, key]),
      neighbourSide(catalog, key, 'out'),
      neighbourSide(catalog, key, 'in'),
    ]);
    const m = metaR.rows[0] ?? {};
    if (!m.name && !num(m.copies) && !out.links && !inn.links) return null;
    const name = m.name ?? '';
    const ext = extOfName(name);
    return {
      catalog, key, name, names: num(m.names), ext,
      family: graphFamilyOfName(name),
      kind: m.kind ?? null,
      copies: num(m.copies),
      storedBytes: num(m.stored_bytes),
      classification: m.review ? {
        review: m.review, kind: m.class_kind ?? null, dataType: m.data_type ?? null,
        explanation: m.explanation ?? null, closed: m.closed === true,
      } : null,
      out, in: inn,
    };
  }

  /* ---------- startup warmup ---------- */

  function warm(catalog) {
    if (!GRAPH_CATALOGS.includes(catalog)) return Promise.resolve(null);
    return getMap(catalog).catch((err) => {
      console.error(`graph warm ${catalog} failed:`, err.message);
      return null;
    });
  }

  return { getMap, getClass, getFile, warm };
}
