// EDGEdb JavaScript API: read-only HTTP interface over the PostgreSQL import.
// Node 24+, dependencies: pg only. Credentials from env (no secrets in files):
//   EDGEDB_PGHOST/PGPORT/PGUSER/PGDATABASE/PGPASSWORD, EDGEDB_API_PORT (default 8787).
// Run: node api.mjs   (loopback only by default)
import { Pool } from 'pg';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { join, dirname } from 'node:path';
import { createGraph, GRAPH_CATALOGS, GRAPH_FAMILIES } from './graph.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
// Explorer assets: one HTML template plus static CSS/JS/font files (no build step, no per-entity files).
const EXPLORER_ASSETS = new Map([
  ['/site.css', ['site.css', 'text/css; charset=utf-8']],
  ['/app.css', ['app.css', 'text/css; charset=utf-8']],
  ['/docs.css', ['docs.css', 'text/css; charset=utf-8']],
  ['/assets/brand/icon.png', ['icon-edgemodders.png', 'image/png']],
  ['/graph', ['graph.html', 'text/html; charset=utf-8']],
  ['/graph.js', ['graph.js', 'text/javascript; charset=utf-8']],
  ['/heatmap', ['heatmap.html', 'text/html; charset=utf-8']],
  ['/heatmap.js', ['heatmap.js', 'text/javascript; charset=utf-8']],
  ['/docs.html', ['docs.html', 'text/html; charset=utf-8']],
  ['/docs-explorer.html', ['docs-explorer.html', 'text/html; charset=utf-8']],
  ['/docs-keys.html', ['docs-keys.html', 'text/html; charset=utf-8']],
  ['/docs-data.html', ['docs-data.html', 'text/html; charset=utf-8']],
  ['/docs-api.html', ['docs-api.html', 'text/html; charset=utf-8']],
  ['/docs-recipes.html', ['docs-recipes.html', 'text/html; charset=utf-8']],
  ['/docs-ai.html', ['docs-ai.html', 'text/html; charset=utf-8']],
  ['/explorer-core.js', ['explorer-core.js', 'text/javascript; charset=utf-8']],
  ['/explorer-home.js', ['explorer-home.js', 'text/javascript; charset=utf-8']],
  ['/explorer-file.js', ['explorer-file.js', 'text/javascript; charset=utf-8']],
  ['/explorer-places.js', ['explorer-places.js', 'text/javascript; charset=utf-8']],
  ['/explorer-quests.js', ['explorer-quests.js', 'text/javascript; charset=utf-8']],
  ['/explorer-records.js', ['explorer-records.js', 'text/javascript; charset=utf-8']],
  ['/explorer-library.js', ['explorer-library.js', 'text/javascript; charset=utf-8']],
]);

const cfg = {
  host: process.env.EDGEDB_PGHOST ?? 'localhost',
  port: Number(process.env.EDGEDB_PGPORT ?? 5432),
  user: process.env.EDGEDB_PGUSER ?? 'edgedb',
  database: process.env.EDGEDB_PGDATABASE ?? 'edgedb',
  password: process.env.EDGEDB_PGPASSWORD,
  application_name: 'edgedb-api',
};
const PORT = Number(process.env.EDGEDB_API_PORT ?? 8787);
const MAX_LIMIT = 500;

// Opt-in, local-only texture preview. Off unless explicitly enabled with a local game root.
const PREVIEW = {
  enabled: process.env.EDGEDB_PREVIEW === '1',
  gameRoot: (process.env.EDGEDB_GAME_ROOT ?? '').trim(),
  redbridge: (process.env.EDGEDB_REDBRIDGE ?? '').trim(),
  python: process.env.EDGEDB_PYTHON || (process.platform === 'win32' ? 'python.exe' : 'python3'),
  timeoutMs: Math.max(5000, Number(process.env.EDGEDB_PREVIEW_TIMEOUT_MS ?? 90000) || 90000),
  maxSourceBytes: 64 * 1024 * 1024,
  maxPngBytes: 32 * 1024 * 1024,
  maxDimension: 16384,
  formats: ['.xbm'],
};
const PREVIEW_STOCK_CATALOGS = new Set(['stock251', 'stock25']);
const PREVIEW_PROJECT_ROOT = dirname(HERE);
const PREVIEW_HELPER = join(PREVIEW_PROJECT_ROOT, 'tools', 'preview_texture.py');

if (!cfg.password) throw new Error('EDGEDB_PGPASSWORD is not set (pass it via env; no secrets in files)');

// Connection pool: the explorer fires parallel requests and global search runs several
// section queries at once. /api/sql still takes one dedicated connection for its transaction.
const pool = new Pool({
  ...cfg,
  max: Math.min(Math.max(Number(process.env.EDGEDB_PG_POOL ?? 6) || 6, 1), 20),
});
pool.on('error', (err) => { console.error('PostgreSQL idle client error:', err.message); });
const graph = createGraph(pool);
let defaultCatalog = 'stock251';

// These sections depend on optional study files. Check the manifest on each
// request so a running API can pick up an import without a restart.
const optionalTables = {
  records: ['s_p4_records.owner', 's_repair_record_names.applied', 's_repair_record_names.synth'],
  labels: ['s_p4_dictionary.label'],
  equipment: ['s_selection_equipment.definition'],
  scripts: ['s_p4_scripts.symbol', 's_p4_scripts.literal'],
  materials: ['s_materials.material', 's_materials.look', 's_materials.part'],
  repair_applied_names: ['s_repair_record_names.applied'],
  repair_synthesized_record: ['s_repair_record_names.synth'],
  repair_links: ['s_repair_record_names.link'],
};

async function availableSections() {
  const result = await pool.query("SELECT schema_name || '.' || table_name AS name FROM edb_struct_import");
  const loaded = new Set(result.rows.map(row => row.name));
  return name => !optionalTables[name] || optionalTables[name].every(table => loaded.has(table));
}

function json(res, status, body) {
  const buf = Buffer.from(JSON.stringify(body, null, 2));
  res.writeHead(status, {
    'content-type': 'application/json; charset=utf-8',
    'content-length': buf.length,
  });
  res.end(buf);
}

function parse(url) {
  const u = new URL(url, 'http://localhost');
  return { path: u.pathname, q: u.searchParams };
}

function paging(q, defLimit = 50) {
  let limit = Number(q.get('limit') ?? defLimit);
  let offset = Number(q.get('offset') ?? 0);
  if (!Number.isFinite(limit) || limit < 1) limit = defLimit;
  if (!Number.isFinite(offset) || offset < 0) offset = 0;
  return { limit: Math.min(limit, MAX_LIMIT), offset: Math.floor(offset) };
}

const ROUTES = [];
function route(method, pattern, handler) {
  // pattern like '/api/edges' or '/api/classifications/:key'
  const parts = pattern.split('/').filter(Boolean);
  ROUTES.push({ method, parts, handler });
}

function match(method, path) {
  const segs = path.split('/').filter(Boolean);
  for (const r of ROUTES) {
    if (r.method !== method || r.parts.length !== segs.length) continue;
    const params = {};
    let ok = true;
    for (let i = 0; i < segs.length; i++) {
      const p = r.parts[i];
      if (p.startsWith(':')) params[p.slice(1)] = decodeURIComponent(segs[i]);
      else if (p !== segs[i]) { ok = false; break; }
    }
    if (ok) return { handler: r.handler, params };
  }
  return null;
}

route('GET', '/health', async (req, res) => {
  const r = await pool.query('SELECT COUNT(*) n FROM edb_catalogs');
  json(res, 200, { ok: true, catalogs: Number(r.rows[0].n) });
});

route('GET', '/api/catalogs', async (req, res) => {
  const r = await pool.query(
    'SELECT catalog, snapshot, generation, build, release, edge_count, imported_at FROM edb_catalogs ORDER BY catalog');
  json(res, 200, { catalogs: r.rows });
});

let statsCache = null;
let statsCacheAt = 0;
const STATS_TTL_MS = 300000; // counts over 10M-row tables cost ~1.3s; the catalogue is read-only, so cache 5 minutes
async function computeStats() {
  const r = await pool.query(`
    SELECT 'names' t, catalog, COUNT(*) n FROM edb_names GROUP BY catalog
    UNION ALL SELECT 'edges', catalog, COUNT(*) FROM edb_edges GROUP BY catalog
    UNION ALL SELECT 'providers', catalog, COUNT(*) FROM edb_providers GROUP BY catalog
    UNION ALL SELECT 'inspections', catalog, COUNT(*) FROM edb_inspections GROUP BY catalog
    UNION ALL SELECT 'classifications', catalog, COUNT(*) FROM edb_classifications GROUP BY catalog
    ORDER BY 1, 2`);
  return { stats: r.rows.map((x) => ({ table: x.t, catalog: x.catalog, rows: Number(x.n) })) };
}
route('GET', '/api/stats', async (req, res) => {
  if (statsCache && Date.now() - statsCacheAt < STATS_TTL_MS) return json(res, 200, statsCache);
  const body = await computeStats();
  statsCache = body; statsCacheAt = Date.now();
  json(res, 200, body);
});

route('GET', '/api/names', async (req, res, { q }) => {
  const { limit, offset } = paging(q);
  const catalog = q.get('catalog') ?? defaultCatalog;
  const like = (q.get('like') ?? '').trim();
  const key = q.get('key');
  const params = [catalog];
  let where = 'catalog = $1';
  let orderBy = ' ORDER BY k, name';
  let rowParams = params;
  if (key) { params.push(key); where += ` AND k = $${params.length}`; }
  if (like) {
    // Same word split as /api/search: every word must appear in the name.
    const { tokens, phrase } = searchQuery(like);
    where += ` AND ${tokenMatch('name', tokens, params)}`;
    rowParams = [...params, phrase];
    orderBy = ` ORDER BY CASE WHEN ${searchNormSQL('name')} LIKE $${rowParams.length} ESCAPE '!' THEN 0 ELSE 1 END, k, name`;
  }
  const total = await pool.query(`SELECT COUNT(*) n FROM edb_names WHERE ${where}`, params);
  const rows = await pool.query(
    `SELECT k, name, origin FROM edb_names WHERE ${where}${orderBy} LIMIT ${limit} OFFSET ${offset}`, rowParams);
  json(res, 200, { catalog, total: Number(total.rows[0].n), limit, offset, names: rows.rows });
});

route('GET', '/api/edges', async (req, res, { q }) => {
  const { limit, offset } = paging(q);
  const catalog = q.get('catalog') ?? defaultCatalog;
  const src = q.get('src');
  const dst = q.get('dst');
  if (!src && !dst) return json(res, 400, { error: 'provide src= or dst= (depot: key)' });
  const params = [catalog];
  let where = 'catalog = $1';
  if (src) { params.push(src); where += ` AND src = $${params.length}`; }
  if (dst) { params.push(dst); where += ` AND dst = $${params.length}`; }
  const total = await pool.query(`SELECT COUNT(*) n FROM edb_edges WHERE ${where}`, params);
  const rows = await pool.query(
    `SELECT src, dst, sid, ordinal, pos, label, verb, location FROM edb_edges WHERE ${where}
     ORDER BY sid, ordinal, pos LIMIT ${limit} OFFSET ${offset}`, params);
  json(res, 200, { catalog, query: { src, dst }, total: Number(total.rows[0].n), limit, offset, edges: rows.rows });
});

route('GET', '/api/providers', async (req, res, { q }) => {
  const { limit, offset } = paging(q, 100);
  const catalog = q.get('catalog') ?? defaultCatalog;
  const key = q.get('key');
  const params = [catalog];
  let where = 'catalog = $1';
  if (key) { params.push(key); where += ` AND k = $${params.length}`; }
  const total = await pool.query(`SELECT COUNT(*) n FROM edb_providers WHERE ${where}`, params);
  const rows = await pool.query(
    `SELECT k, sid, ordinal, digest, stored_size, raw_size FROM edb_providers WHERE ${where}
     ORDER BY k, sid, ordinal LIMIT ${limit} OFFSET ${offset}`, params);
  json(res, 200, { catalog, key, total: Number(total.rows[0].n), limit, offset, providers: rows.rows });
});

route('GET', '/api/inspections', async (req, res, { q }) => {
  const { limit, offset } = paging(q, 100);
  const catalog = q.get('catalog') ?? defaultCatalog;
  const key = q.get('key');
  const status = q.get('status');
  const params = [catalog];
  let where = 'catalog = $1';
  if (key) { params.push(key); where += ` AND k = $${params.length}`; }
  if (status) { params.push(status); where += ` AND status = $${params.length}`; }
  const total = await pool.query(`SELECT COUNT(*) n FROM edb_inspections WHERE ${where}`, params);
  const rows = await pool.query(
    `SELECT sid, ordinal, k, status, kind, version, flags, imports FROM edb_inspections WHERE ${where}
     ORDER BY sid, ordinal LIMIT ${limit} OFFSET ${offset}`, params);
  json(res, 200, { catalog, total: Number(total.rows[0].n), limit, offset, inspections: rows.rows });
});

route('GET', '/api/sources', async (req, res, { q }) => {
  const catalog = q.get('catalog') ?? defaultCatalog;
  const rows = await pool.query(
    'SELECT id, name, stamp, header, size, total, distinct_ids FROM edb_sources WHERE catalog=$1 ORDER BY id', [catalog]);
  json(res, 200, { catalog, sources: rows.rows });
});

route('GET', '/api/classifications', async (req, res, { q }) => {
  const { limit, offset } = paging(q, 50);
  const catalog = q.get('catalog') ?? defaultCatalog;
  const params = [catalog];
  let where = 'catalog = $1';
  for (const col of ['review', 'kind', 'data_type']) {
    const v = q.get(col);
    if (v) { params.push(v); where += ` AND ${col} = $${params.length}`; }
  }
  const search = (q.get('q') ?? '').trim();
  let orderBy = ' ORDER BY key';
  let rowParams = params;
  if (search) {
    // Same word split as /api/search, across the gap key, path, explanation and evidence text.
    const { tokens, phrase } = searchQuery(search);
    where += ` AND ${classificationMatch(tokens, params)}`;
    rowParams = [...params, phrase];
    orderBy = ` ORDER BY CASE WHEN ${CLASSIFICATION_NORM} LIKE $${rowParams.length} ESCAPE '!' THEN 0 ELSE 1 END, key`;
  }
  const total = await pool.query(`SELECT COUNT(*) n FROM edb_classifications WHERE ${where}`, params);
  const rows = await pool.query(
    `SELECT key, review, kind, data_type, explanation,
            COALESCE(evidence->'flags' ? 'closed', false) AS closed
     FROM edb_classifications WHERE ${where}${orderBy}
     LIMIT ${limit} OFFSET ${offset}`, rowParams);
  json(res, 200, { catalog, total: Number(total.rows[0].n), limit, offset, classifications: rows.rows });
});

route('GET', '/api/classifications/:key', async (req, res, { params, q }) => {
  const catalog = q.get('catalog') ?? defaultCatalog;
  const r = await pool.query(
    'SELECT key, review, kind, data_type, explanation, evidence FROM edb_classifications WHERE catalog=$1 AND key=$2',
    [catalog, params.key]);
  if (!r.rows.length) return json(res, 404, { error: 'not found', key: params.key, catalog });
  json(res, 200, r.rows[0]);
});

route('GET', '/api/scenes', async (req, res, { q }) => {
  const { limit, offset } = paging(q, 50);
  const k = q.get('k');
  const pathLike = (q.get('path') ?? '').trim();
  const params = [];
  let where = 'TRUE';
  let orderBy = ' ORDER BY sid, ordinal';
  let rowParams = params;
  if (k) { params.push(k); where += ` AND k = $${params.length}`; }
  if (pathLike) {
    const { tokens, phrase } = searchQuery(pathLike);
    where += ` AND ${tokenMatch('path', tokens, params)}`;
    rowParams = [...params, phrase];
    orderBy = ` ORDER BY CASE WHEN ${searchNormSQL('path')} LIKE $${rowParams.length} ESCAPE '!' THEN 0 ELSE 1 END, sid, ordinal`;
  }
  const total = await pool.query(`SELECT COUNT(*) n FROM edb_scenes WHERE ${where}`, params);
  const rows = await pool.query(
    `SELECT sid, ordinal, k, path, chunks, entry_points, exit_points FROM edb_scenes WHERE ${where}${orderBy}
     LIMIT ${limit} OFFSET ${offset}`, rowParams);
  json(res, 200, { total: Number(total.rows[0].n), limit, offset, scenes: rows.rows });
});

route('GET', '/api/scenes/key/:k', async (req, res, { params }) => {
  const scene = await pool.query(
    'SELECT sid, ordinal, k, path, sha, chunks, entry_points, exit_points FROM edb_scenes WHERE k=$1', [params.k]);
  if (!scene.rows.length) return json(res, 404, { error: 'not found', key: params.k });
  const callers = await pool.query(
    'SELECT caller_sid, caller_ordinal, caller_chunk, caller_node_id, caller_path, socket_count FROM edb_scene_callers WHERE scene_key=$1',
    [params.k]);
  json(res, 200, { scene: scene.rows[0], callers: callers.rows });
});

route('GET', '/api/quests/resources', async (req, res, { q }) => {
  const { limit, offset } = paging(q, 50);
  const k = q.get('k');
  const params = [];
  let where = 'TRUE';
  if (k) { params.push(k); where += ` AND k = $${params.length}`; }
  const rows = await pool.query(
    `SELECT sid, ordinal, k, path, root, chunks, graphs FROM edb_quest_resources WHERE ${where}
     ORDER BY sid, ordinal LIMIT ${limit} OFFSET ${offset}`, params);
  json(res, 200, { resources: rows.rows });
});

route('GET', '/api/quests/target/:key', async (req, res, { params }) => {
  const { limit, offset } = paging(new URLSearchParams(), 100);
  const nodes = await pool.query(
    `SELECT sid, ordinal, chunk, class, node_id, socket_count, target_kind FROM edb_quest_nodes WHERE target_key=$1
     ORDER BY sid, ordinal LIMIT ${limit} OFFSET ${offset}`, [params.key]);
  json(res, 200, { key: params.key, total: nodes.rows.length, nodes: nodes.rows });
});

route('GET', '/api/world/sectors', async (req, res, { q }) => {
  const { limit, offset } = paging(q, 50);
  const k = q.get('k');
  const params = [];
  let where = 'TRUE';
  if (k) { params.push(k); where += ` AND k = $${params.length}`; }
  const rows = await pool.query(
    `SELECT sid, ordinal, k, path, chunks, category, version FROM edb_world_sectors WHERE ${where}
     ORDER BY sid, ordinal LIMIT ${limit} OFFSET ${offset}`, params);
  json(res, 200, { sectors: rows.rows });
});

route('GET', '/api/world/sector/:k', async (req, res, { params }) => {
  const sector = await pool.query(
    'SELECT sid, ordinal, k, path, sha, chunks, category, version FROM edb_world_sectors WHERE k=$1', [params.k]);
  if (!sector.rows.length) return json(res, 404, { error: 'not found', key: params.k });
  const descs = await pool.query(
    'SELECT block_sid, block_ordinal, desc_idx, category, block_grid_cell, num_node_ranges, variant_count FROM edb_world_sector_descriptors WHERE sector_key=$1',
    [params.k]);
  const variants = await pool.query(
    'SELECT block_sid, block_ordinal, desc_idx, var_idx, node_ref, variant_id, name FROM edb_world_sector_variants WHERE sector_key=$1 LIMIT 200',
    [params.k]);
  json(res, 200, { sector: sector.rows[0], descriptors: descs.rows, variantsSample: variants.rows });
});

// --- Structures (per-file schemas s_*, imported from the 83 SQLite structure dumps) ---

const IDENT = /^[a-z0-9_]+$/;

async function assertStructTable(schema, table) {
  if (!IDENT.test(schema) || !IDENT.test(table)) throw Object.assign(new Error('invalid identifier'), { status: 400 });
  const known = await pool.query(
    'SELECT 1 FROM edb_struct_import WHERE schema_name=$1 AND table_name=$2 LIMIT 1', [schema, table]);
  if (!known.rows.length) throw Object.assign(new Error('unknown structure table'), { status: 404, schema, table });
}

const TABLE_OPS = { eq: '=', ne: '<>', lt: '<', gt: '>', lte: '<=', gte: '>=', like: 'LIKE' };
const TABLE_FILTER_RE = /^(eq|ne|lt|gt|lte|gte|like)_(.+)$/;
const TEXT_COLUMN_TYPES = new Set(['text', 'character varying', 'character', 'jsonb', 'json']);

async function structColumnInfo(schema, table) {
  const r = await pool.query(
    `SELECT column_name, data_type FROM information_schema.columns
     WHERE table_schema=$1 AND table_name=$2 ORDER BY ordinal_position`, [schema, table]);
  return {
    columns: r.rows.map((x) => x.column_name),
    textColumns: r.rows.filter((x) => TEXT_COLUMN_TYPES.has(x.data_type)).map((x) => x.column_name),
  };
}

// Shared page/filter/search implementation for /api/table/:schema/:table and
// /api/structures/:schema/:table. like_col= values use the same word split as search:
// all words must appear in that column (case-insensitive; % and _ are literal).
// q=term searches every text/json column of the table with the same rules.
async function sendTablePage(res, schema, table, q) {
  const { columns: cols, textColumns } = await structColumnInfo(schema, table);
  if (!cols.length) return json(res, 404, { error: 'unknown table', schema, table });
  const { limit, offset } = paging(q, 100);
  const want = (q.get('cols') ?? '').split(',').map((s) => s.trim()).filter(Boolean);
  const projection = want.length && want.every((c) => cols.includes(c)) ? want : cols;
  const params_ = [];
  let where = 'TRUE';
  for (const [rawKey, value] of q.entries()) {
    const m = TABLE_FILTER_RE.exec(rawKey);
    if (!m) continue;
    const [, op, col] = m;
    if (!cols.includes(col)) return json(res, 400, { error: 'unknown column', column: col, columns: cols });
    if (op === 'like') {
      const { tokens } = searchQuery(value);
      const words = tokens.length ? tokens : [String(value).trim().toLowerCase()];
      where += ` AND ${tokenMatch(`"${col}"::text`, words, params_)}`;
    } else {
      params_.push(value);
      where += ` AND "${col}" ${TABLE_OPS[op]} $${params_.length}`;
    }
  }
  const qTerm = (q.get('q') ?? '').trim();
  let hayExpr = '';
  if (qTerm) {
    if (qTerm.length < 2) return json(res, 400, { error: 'q must be at least 2 characters' });
    if (!textColumns.length) {
      return json(res, 400, { error: 'this table has no text columns to search', schema, table });
    }
    const { tokens } = searchQuery(qTerm);
    // Lower every text column once per row into one space-joined string, then require each
    // word once. OFFSET 0 stops PostgreSQL from flattening the subquery and repeating
    // lower(col::text) for every word; on edb_documents a 4-word q drops from ~13 s to ~4 s.
    hayExpr = `concat_ws(' ', ${textColumns.map((c) => `lower("${c}"::text)`).join(', ')})`;
    for (const t of tokens) {
      params_.push(searchLike(t));
      where += ` AND __edb_hay LIKE $${params_.length} ESCAPE '!'`;
    }
  }
  const orderCol = q.get('order');
  let orderBy = '';
  if (orderCol) {
    if (!cols.includes(orderCol)) return json(res, 400, { error: 'unknown column', column: orderCol, columns: cols });
    const dir = (q.get('dir') ?? 'asc').toLowerCase() === 'desc' ? 'DESC' : 'ASC';
    orderBy = ` ORDER BY "${orderCol}" ${dir}`;
  }
  const filters = params_.length > 0;
  const tableFrom = `"${schema}"."${table}"`;
  const fromSql = qTerm ? `(SELECT *, ${hayExpr} AS __edb_hay FROM ${tableFrom} OFFSET 0) t` : tableFrom;
  const projSql = projection.map((c) => `"${c}"`).join(', ');
  let total;
  let result;
  if (filters) {
    // One scan: COUNT(*) OVER () returns the filtered total along with the page rows.
    result = await pool.query(
      `SELECT ${projSql}, COUNT(*) OVER () AS __edb_total FROM ${fromSql}
       WHERE ${where}${orderBy} LIMIT ${limit} OFFSET ${offset}`, params_);
    if (result.rows.length) {
      total = Number(result.rows[0].__edb_total);
      for (const row of result.rows) delete row.__edb_total;
    } else if (offset > 0) {
      // Empty page past the first: count separately so the pager stays correct.
      total = Number((await pool.query(
        `SELECT COUNT(*) n FROM ${fromSql} WHERE ${where}`, params_)).rows[0].n);
    } else {
      total = 0;
    }
  } else {
    result = await pool.query(
      `SELECT ${projSql} FROM ${fromSql} WHERE ${where}${orderBy} LIMIT ${limit} OFFSET ${offset}`, params_);
    const est = await pool.query(
      'SELECT reltuples::bigint n FROM pg_class WHERE oid=$1::regclass', [tableFrom]);
    total = Number(est.rows[0]?.n ?? 0);
    if (total <= 0) {
      // reltuples < 0 (never analyzed) or 0 (stale stats from before the rows landed):
      // fall back to an exact count.
      total = Number((await pool.query(`SELECT COUNT(*) n FROM ${tableFrom}`)).rows[0].n);
    }
  }
  const rows = result;
  // Auto-resolve raw numeric record ids to human-readable names so structure pages are
  // readable without manual joins. Known id->name sources: the P4 TweakDB dictionary
  // (3.68M labels), the equipment definition table (name + kind) and depot: keys in
  // edb_names. Resolution is per page (<= 2000 distinct values), never mutates rows.
  let resolved = {};
  try {
    const vals = new Set();
    outer:
    for (const row of rows.rows) {
      for (const c of projection) {
        const v = row[c];
        if (typeof v === 'string' && /^\d{4,}$/.test(v)) vals.add(v);
        else if (typeof v === 'string' && v.startsWith('depot:')) vals.add(v);
        if (vals.size >= 2000) break outer;
      }
    }
    if (vals.size) {
      const arr = [...vals];
      const marks = arr.map((_, i) => `$${i + 1}`).join(',');
      const nameOf = new Map();
      const available = await availableSections();
      const dict = available('labels') && await pool.query(
        `SELECT k, name FROM s_p4_dictionary.label WHERE k IN (${marks})`, arr).catch(() => null);
      if (dict) for (const r of dict.rows) nameOf.set(r.k, r.name);
      const def = available('equipment') && await pool.query(
        `SELECT k, name, kind FROM s_selection_equipment.definition WHERE k IN (${marks})`, arr).catch(() => null);
      if (def) for (const r of def.rows) if (!nameOf.has(r.k)) nameOf.set(r.k, r.name + (r.kind ? ` (${r.kind})` : ''));
      const depotVals = arr.filter((v) => v.startsWith('depot:'));
      if (depotVals.length) {
        const dm = depotVals.map((_, i) => `$${i + 1}`).join(',');
        const en = await pool.query(
          `SELECT DISTINCT k, name FROM edb_names WHERE k IN (${dm})`, depotVals).catch(() => null);
        if (en) for (const r of en.rows) if (!nameOf.has(r.k)) nameOf.set(r.k, r.name);
      }
      resolved = Object.fromEntries(nameOf);
    }
  } catch { /* resolution is best-effort */ }
  json(res, 200, {
    schema, table, columns: projection, availableColumns: cols, textColumns,
    total, totalIsEstimate: !filters, limit, offset, rows: rows.rows, resolved,
  });
}

// --- Universal table browser: any table in 'public' (edb_*) or s_* schemas ---

function validSchema(schema) {
  return schema === 'public' || /^s_[a-z0-9_]+$/.test(schema);
}

// Public tables declared by pg/schema.sql and pg/schema-extras.sql (the explorer's own
// core schema). Other public tables are not part of the explorer and stay out of the
// catalogue, so a foreign or leftover migration cannot flood the library.
const CORE_TABLES = [
  'edb_anim_join_edges', 'edb_catalogs', 'edb_classifications', 'edb_deep_links',
  'edb_deep_progress', 'edb_deep_result', 'edb_documents', 'edb_edges',
  'edb_inspections', 'edb_meta', 'edb_names', 'edb_p5_animsets', 'edb_p5_events',
  'edb_p5_pairs', 'edb_p8_predictions', 'edb_providers', 'edb_quest_connections',
  'edb_quest_facts', 'edb_quest_nodes', 'edb_quest_resources', 'edb_quest_sockets',
  'edb_scene_callers', 'edb_scenes', 'edb_sources', 'edb_struct_import',
  'edb_world_blocks', 'edb_world_inplace_contents', 'edb_world_sector_descriptors',
  'edb_world_sector_node_classes', 'edb_world_sector_variants', 'edb_world_sectors',
  'edb_worlds',
];

route('GET', '/api/heatmap', async (req, res) => {
  // The whole database as one layout feed: every user table with its planner
  // row estimate and on-disk size, grouped by schema.
  const r = await pool.query(`
    SELECT n.nspname AS schema, c.relname AS table,
           GREATEST(c.reltuples::bigint, 0) AS rows,
           pg_total_relation_size(c.oid) AS bytes
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind = 'r'
      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
      AND n.nspname NOT LIKE 'pg_toast%'
    ORDER BY 1, 2`);
  const schemas = new Map();
  let totalRows = 0, totalBytes = 0, totalTables = 0;
  for (const row of r.rows) {
    if (!schemas.has(row.schema)) schemas.set(row.schema, { schema: row.schema, tables: [], rows: 0, bytes: 0 });
    const s = schemas.get(row.schema);
    const rows = Number(row.rows), bytes = Number(row.bytes);
    s.tables.push({ table: row.table, rows, bytes });
    s.rows += rows; s.bytes += bytes; totalRows += rows; totalBytes += bytes; totalTables++;
  }
  json(res, 200, {
    generatedAt: new Date().toISOString(),
    note: 'row counts are PostgreSQL planner estimates (pg_class.reltuples); sizes are pg_total_relation_size',
    totals: { tables: totalTables, rows: totalRows, bytes: totalBytes },
    schemas: [...schemas.values()],
  });
});

route('GET', '/api/tables', async (req, res) => {
  const r = await pool.query(`
    SELECT n.nspname schema, c.relname table, c.reltuples::bigint rows
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind = 'r'
      AND ((n.nspname = 'public' AND c.relname = ANY($1::text[])) OR left(n.nspname, 2) = 's_')
      AND has_table_privilege(c.oid, 'SELECT')
    ORDER BY n.nspname, c.relname`, [CORE_TABLES]);
  const prov = await pool.query(
    `SELECT schema_name, table_name, src_file, bytes, rows FROM edb_struct_import`);
  const srcByFull = new Map(prov.rows.map((x) => [x.schema_name + '.' + x.table_name, x]));
  const tables = [];
  for (const x of r.rows) {
    // The structure manifest contains exact COPY counts, including empty
    // studies. A fresh restore has no planner estimates yet. Recounting all
    // 100M+ study rows here can time out the first library request.
    const p = srcByFull.get(x.schema + '.' + x.table);
    let rows = Number(p?.rows ?? x.rows);
    if (p?.rows == null && rows <= 0) {
      // Planner estimate is 0: either truly empty, never analyzed, or stats frozen before
      // rows landed (exactly what happened to edb_meta). Exact-count so the catalogue
      // never shows an empty number for a table that has data.
      try {
        rows = Number((await pool.query(
          `SELECT COUNT(*) n FROM "${x.schema}"."${x.table}"`)).rows[0].n);
      } catch {
        continue; // unreadable or vanished table: leave it out of the catalogue
      }
    }
    tables.push({
      schema: x.schema, table: x.table,
      rows,
      group: x.schema === 'public' ? 'core' : 'structures',
      srcFile: p?.src_file ?? null,
      bytes: p ? Number(p.bytes) : null,
      stage: p ? /\.stage\.sqlite$/.test(p.src_file) : false,
    });
  }
  json(res, 200, { tables });
});

route('GET', '/api/table/:schema/:table', async (req, res, { params, q }) => {
  const { schema, table } = params;
  if (!IDENT.test(schema) || !IDENT.test(table) || !validSchema(schema)) {
    return json(res, 400, { error: 'invalid identifier' });
  }
  await sendTablePage(res, schema, table, q);
});

// --- Whole-database graph: family map (level 0), family class view (level 1), file view (level 2) ---

function graphCatalog(q) {
  const catalog = q.get('catalog') ?? defaultCatalog;
  return GRAPH_CATALOGS.includes(catalog) ? catalog : null;
}

route('GET', '/api/graph/map', async (req, res, { q }) => {
  const catalog = graphCatalog(q);
  if (!catalog) return json(res, 400, { error: `catalog must be one of ${GRAPH_CATALOGS.join(', ')}` });
  json(res, 200, await graph.getMap(catalog));
});

// Missing path parameters must not fall through to the legacy /api/graph/:key BFS route.
route('GET', '/api/graph/class', (req, res) => json(res, 400, { error: 'provide a family: /api/graph/class/:family' }));
route('GET', '/api/graph/file', (req, res) => json(res, 400, { error: 'provide a key: /api/graph/file/:key' }));

route('GET', '/api/graph/class/:family', async (req, res, { params, q }) => {
  const catalog = graphCatalog(q);
  if (!catalog) return json(res, 400, { error: `catalog must be one of ${GRAPH_CATALOGS.join(', ')}` });
  const family = params.family;
  if (!GRAPH_FAMILIES.some((f) => f.id === family)) {
    return json(res, 404, { error: 'unknown family', family, families: GRAPH_FAMILIES.map((f) => f.id) });
  }
  const area = (q.get('area') ?? '').slice(0, 200);
  json(res, 200, await graph.getClass(catalog, family, area));
});

route('GET', '/api/graph/file/:key', async (req, res, { params, q }) => {
  const catalog = graphCatalog(q);
  if (!catalog) return json(res, 400, { error: `catalog must be one of ${GRAPH_CATALOGS.join(', ')}` });
  const body = await graph.getFile(catalog, params.key);
  if (!body) return json(res, 404, { error: 'unknown key', key: params.key, catalog });
  json(res, 200, body);
});

// --- Connection graph: BFS neighborhood over import edges ---

route('GET', '/api/graph/:key', async (req, res, { params, q }) => {
  const key = params.key;
  const catalog = q.get('catalog') ?? defaultCatalog;
  const depth = Math.min(Math.max(Number(q.get('depth') ?? 1) || 1, 1), 3);
  const maxNodes = Math.min(Number(q.get('maxNodes') ?? 300) || 300, 600);
  const maxEdges = Math.min(Number(q.get('maxEdges') ?? 900) || 900, 2000);
  const nodes = new Map([[key, { k: key, degree: 0 }]]);
  const edges = [];
  let frontier = [key];
  for (let hop = 0; hop < depth && frontier.length; hop++) {
    const r = await pool.query(
      `SELECT src, dst, sid, ordinal, pos, label, verb FROM edb_edges
       WHERE catalog=$1 AND (src = ANY($2::text[]) OR dst = ANY($2::text[]))
       LIMIT $3`, [catalog, frontier, Math.max(0, maxEdges * 2 - edges.length)]);
    const nextFrontier = [];
    for (const e of r.rows) {
      if (edges.length >= maxEdges) break;
      edges.push({ src: e.src, dst: e.dst, sid: e.sid, ordinal: e.ordinal, pos: e.pos, label: e.label, verb: e.verb });
      for (const k of [e.src, e.dst]) {
        if (!nodes.has(k)) {
          if (nodes.size >= maxNodes) continue;
          nodes.set(k, { k, degree: 0 });
          nextFrontier.push(k);
        }
      }
    }
    frontier = nextFrontier.slice(0, maxNodes);
  }
  for (const e of edges) {
    const a = nodes.get(e.src);
    const b = nodes.get(e.dst);
    if (a) a.degree++;
    if (b) b.degree++;
  }
  const keys = [...nodes.keys()];
  const names = await pool.query(
    'SELECT k, name FROM edb_names WHERE catalog=$1 AND k = ANY($2::text[])', [catalog, keys]);
  const byKey = new Map(names.rows.map((x) => [x.k, x.name]));
  const nodeRows = [...nodes.values()].map((n) => {
    const name = byKey.get(n.k) ?? '';
    const ext = name.includes('.') ? name.split('.').pop().toLowerCase() : '(record)';
    return { k: n.k, name, ext, degree: n.degree, center: n.k === key };
  });
  json(res, 200, {
    key, catalog, depth,
    nodes: nodeRows,
    edges,
    truncated: { nodes: nodeRows.length >= maxNodes, edges: edges.length >= maxEdges },
  });
});

// --- Path finder: up to 5 shortest import-edge paths between two keys (both directions) ---

route('GET', '/api/path', async (req, res, { q }) => {
  const from = q.get('from');
  const to = q.get('to');
  if (!from || !to) return json(res, 400, { error: 'provide from= and to= (depot: keys)' });
  if (from === to) return json(res, 400, { error: 'from and to are the same key' });
  const catalog = q.get('catalog') ?? defaultCatalog;
  const hops = Math.min(Math.max(Number(q.get('hops') ?? 3) || 3, 1), 4);
  try {
    const r = await pool.query(
      `WITH RECURSIVE fwd AS (
         SELECT $2::text AS node, ARRAY[$2::text] AS path, 0 AS depth
         UNION ALL
         SELECT e.dst, w.path || e.dst, w.depth + 1
         FROM fwd w JOIN edb_edges e ON e.src = w.node AND e.catalog = $1
         WHERE w.depth < $3 AND NOT e.dst = ANY(w.path)
       ),
       rev AS (
         SELECT $4::text AS node, ARRAY[$4::text] AS path, 0 AS depth
         UNION ALL
         SELECT e.src, w.path || e.src, w.depth + 1
         FROM rev w JOIN edb_edges e ON e.dst = w.node AND e.catalog = $1
         WHERE w.depth < $3 AND NOT e.src = ANY(w.path)
       )
       SELECT 'forward' dir, path FROM fwd WHERE node = $4
       UNION ALL
       SELECT 'reverse', path FROM rev WHERE node = $2
       LIMIT 5`, [catalog, from, hops, to]);
    const allKeys = new Set();
    for (const row of r.rows) for (const k of row.path) allKeys.add(k);
    const names = allKeys.size
      ? await pool.query('SELECT k, name FROM edb_names WHERE catalog=$1 AND k = ANY($2::text[])',
        [catalog, [...allKeys]])
      : { rows: [] };
    const byKey = new Map(names.rows.map((x) => [x.k, x.name]));
    json(res, 200, {
      from, to, catalog, hops,
      paths: r.rows.map((row) => ({
        direction: row.dir,
        path: row.path.map((k) => ({ k, name: byKey.get(k) ?? '' })),
      })),
    });
  } catch (err) {
    json(res, 400, { error: String(err.message).split('\n')[0] });
  }
});

// --- Search helpers: one word split for global search and for every filter route ---
// Spaces, underscores, hyphens and camelCase separate words. Every word must match, and
// matches of the whole normalized phrase sort first. User % and _ match literally.

const searchLikeEscape = (s) => String(s).replace(/[!%_]/g, '!$&');
const searchLike = (s) => `%${searchLikeEscape(s)}%`;
function searchQuery(term) {
  const raw = String(term || '').trim();
  const norm = raw
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .toLowerCase()
    .replace(/[\s_-]+/g, ' ')
    .trim();
  const found = [...new Set(norm.split(' ').filter(Boolean))];
  const tokens = found.length ? found : (raw ? [raw.toLowerCase()] : []);
  return { tokens, phrase: searchLike(tokens.join(' ')) };
}
// Phrase ranking normalization: split camelCase, lower-case, then treat underscores and
// hyphens as spaces. "ArasakaTower" and "arasaka_tower" both become "arasaka tower".
// Token filters use lower(col) first so cheap substring checks run before normalization.
function searchNormSQL(col) {
  return `replace(replace(lower(regexp_replace(coalesce(${col}, ''), '(?<=[a-z0-9])(?=[A-Z])', ' ', 'g')), '_', ' '), '-', ' ')`;
}
// Append one escaped LIKE parameter per word and return the ANDed condition.
function tokenMatch(col, tokens, params) {
  return tokens.map((t) => {
    params.push(searchLike(t));
    return `lower(${col}) LIKE $${params.length} ESCAPE '!'`;
  }).join(' AND ');
}
// Gap explanations, keys, paths and full evidence JSON all take part in gap search.
const CLASSIFICATION_TEXT_COLS = [
  "coalesce(key, '')",
  "coalesce(evidence->>'path', '')",
  "coalesce(explanation, '')",
  "coalesce(evidence::text, '')",
];
const CLASSIFICATION_NORM = `(${CLASSIFICATION_TEXT_COLS.map((c) => searchNormSQL(c)).join(" || ' ' || ")})`;
function classificationMatch(tokens, params) {
  return tokens.map((t) => {
    params.push(searchLike(t));
    const n = params.length;
    return '(' + CLASSIFICATION_TEXT_COLS.map((c) => `lower(${c}) LIKE $${n} ESCAPE '!'`).join(' OR ') + ')';
  }).join(' AND ');
}

// --- Global search: one box across every indexed text source in the database ---
// Sections: file names, TweakDB records (all editions) and labels, script symbols and
// literals, gap classifications, scenes, world sectors and variant names, quest phases
// plus their facts and socket names, materials/looks/parts, and planning documents.
// deep=1 (the full search page) also scans planning-document bodies when nothing else matched.

route('GET', '/api/search', async (req, res, { q }) => {
  const term = (q.get('q') ?? '').trim();
  if (term.length < 2) return json(res, 400, { error: 'query must be at least 2 characters' });
  const catalog = q.get('catalog') ?? defaultCatalog;
  const wantedPer = Math.trunc(Number(q.get('per') ?? 15));
  const per = Math.min(Math.max(Number.isFinite(wantedPer) && wantedPer > 0 ? wantedPer : 15, 1), 50);
  const deep = q.get('deep') === '1';
  const { tokens, phrase } = searchQuery(term);
  const out = { q: term, catalog, tokens, sections: [] };
  const available = await availableSections();
  const block = async (name, sql, params, map) => {
    if (!available(name)) {
      out.sections.push({ section: name, rows: [], unavailable: true });
      return;
    }
    try {
      const r = await pool.query(sql, params);
      out.sections.push({ section: name, rows: r.rows.map(map) });
    } catch (err) {
      console.error(`search section ${name} failed:`, err.message);
      // Keep the other sections; mark the failed one so callers and tests see it.
      out.sections.push({ section: name, rows: [], error: String(err.message).split('\n')[0] });
    }
  };

  // Files & names
  const nameParams = [catalog];
  const nameSql = tokenMatch('name', tokens, nameParams);
  nameParams.push(phrase);
  const nameRank = nameParams.length;

  // TweakDB records: every cached edition plus repaired and synthesized names, one row per id.
  const recParams = [];
  const recOwnerSql = tokenMatch('name', tokens, recParams);
  recParams.push(phrase);
  const recOwnerRank = recParams.length;
  const recAppliedSql = tokenMatch('name', tokens, recParams);
  recParams.push(phrase);
  const recAppliedRank = recParams.length;
  const recSynthSql = tokenMatch('name', tokens, recParams);
  recParams.push(phrase);
  const recSynthRank = recParams.length;

  // TweakDB dictionary labels
  const labelParams = [];
  const labelSql = tokenMatch('name', tokens, labelParams);
  labelParams.push(phrase);
  const labelRank = labelParams.length;

  // Script symbols and literals
  const scriptParams = [];
  const symSql = tokenMatch('name', tokens, scriptParams);
  scriptParams.push(phrase);
  const symRank = scriptParams.length;
  const litSql = tokenMatch('name', tokens, scriptParams);
  scriptParams.push(phrase);
  const litRank = scriptParams.length;

  // Materials, looks and parts (names only; the much larger atom table stays table-view only)
  const matParams = [];
  const matSql = [
    ['material', 's_materials.material'],
    ['look', 's_materials.look'],
    ['part', 's_materials.part'],
  ].map(([tbl, full]) => {
    const cond = tokenMatch('name', tokens, matParams);
    matParams.push(phrase);
    const rk = matParams.length;
    return `SELECT '${tbl}'::text AS tbl, name,
                   CASE WHEN ${searchNormSQL('name')} LIKE $${rk} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
            FROM ${full} WHERE name IS NOT NULL AND ${cond}`;
  }).join('\n  UNION ALL\n  ');

  // Gaps & explanations
  const clsParams = [catalog];
  const clsSql = classificationMatch(tokens, clsParams);
  clsParams.push(phrase);
  const clsRank = clsParams.length;

  // Scenes
  const sceneParams = [];
  const sceneSql = tokenMatch('path', tokens, sceneParams);
  sceneParams.push(phrase);
  const sceneRank = sceneParams.length;

  // World sectors: path or any variant name in the sector
  const wsParams = [];
  const wsPathSql = tokenMatch('s.path', tokens, wsParams);
  wsParams.push(phrase);
  const wsPathRank = wsParams.length;
  const wsVarSql = tokenMatch('v.name', tokens, wsParams);
  wsParams.push(phrase);
  const wsVarRank = wsParams.length;

  // Quest phases: path, fact names or socket names inside the phase graphs
  const questParams = [];
  const qPathSql = tokenMatch('r.path', tokens, questParams);
  questParams.push(phrase);
  const qPathRank = questParams.length;
  const qFactSql = tokenMatch('f.fact_name', tokens, questParams);
  questParams.push(phrase);
  const qFactRank = questParams.length;
  const qSockSql = tokenMatch('s.name', tokens, questParams);
  questParams.push(phrase);
  const qSockRank = questParams.length;

  // Planning documents: fast match on document name and path first
  const docParams = [];
  const docSql = tokens.map((t) => {
    docParams.push(searchLike(t));
    return `(lower(doc) LIKE $${docParams.length} ESCAPE '!' OR lower(path) LIKE $${docParams.length} ESCAPE '!')`;
  }).join(' AND ');

  await Promise.all([
    block('names',
      `SELECT k, name FROM (
         SELECT DISTINCT k, name,
           CASE WHEN ${searchNormSQL('name')} LIKE $${nameRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM edb_names
         WHERE catalog=$1 AND ${nameSql}
       ) s ORDER BY rnk, name LIMIT ${per + 1}`,
      nameParams, (x) => ({ k: x.k, name: x.name })),
    block('records',
      `SELECT k, max(kind) AS kind, (array_agg(name ORDER BY pri))[1] AS name FROM (
         SELECT k::text AS k, kind, name, s::int AS pri,
           CASE WHEN ${searchNormSQL('name')} LIKE $${recOwnerRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM s_p4_records.owner WHERE ${recOwnerSql}
         UNION ALL
         SELECT k::text AS k, kind, name, 1000 + s::int AS pri,
           CASE WHEN ${searchNormSQL('name')} LIKE $${recAppliedRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM s_repair_record_names.applied WHERE ${recAppliedSql}
         UNION ALL
         SELECT k::text AS k, kind, name, 9999 AS pri,
           CASE WHEN ${searchNormSQL('name')} LIKE $${recSynthRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM s_repair_record_names.synth WHERE ${recSynthSql}
       ) t GROUP BY k ORDER BY min(rnk), name LIMIT ${per + 1}`,
      recParams, (x) => x),
    block('labels',
      `SELECT k::text AS k, name FROM (
         SELECT k, name,
           CASE WHEN ${searchNormSQL('name')} LIKE $${labelRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM s_p4_dictionary.label WHERE ${labelSql}
       ) s ORDER BY rnk, name LIMIT ${per + 1}`,
      labelParams, (x) => x),
    block('scripts',
      `SELECT tbl, name, max(kind) AS kind, coalesce(max(owner), '') AS owner FROM (
         SELECT 'symbol'::text AS tbl, name, kind, coalesce(owner, '') AS owner,
           CASE WHEN ${searchNormSQL('name')} LIKE $${symRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM s_p4_scripts.symbol WHERE ${symSql}
         UNION ALL
         SELECT 'literal'::text AS tbl, name, kind, coalesce(key, '') AS owner,
           CASE WHEN ${searchNormSQL('name')} LIKE $${litRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM s_p4_scripts.literal WHERE ${litSql}
       ) t GROUP BY tbl, name ORDER BY min(rnk), name LIMIT ${per + 1}`,
      scriptParams, (x) => x),
    block('materials',
      `SELECT tbl, name FROM (${matSql}) t GROUP BY tbl, name ORDER BY min(rnk), name LIMIT ${per + 1}`,
      matParams, (x) => x),
    block('classifications',
      `SELECT key, review, kind, data_type, left(explanation, 120) snippet FROM edb_classifications
       WHERE catalog=$1 AND ${clsSql}
       ORDER BY CASE WHEN ${CLASSIFICATION_NORM} LIKE $${clsRank} ESCAPE '!' THEN 0 ELSE 1 END, key
       LIMIT ${per + 1}`,
      clsParams, (x) => x),
    block('scenes',
      `SELECT k, path, chunks FROM edb_scenes
       WHERE ${sceneSql}
       ORDER BY CASE WHEN ${searchNormSQL('path')} LIKE $${sceneRank} ESCAPE '!' THEN 0 ELSE 1 END, path
       LIMIT ${per + 1}`,
      sceneParams, (x) => x),
    block('world_sectors',
      `SELECT k, path, category, min(hit) AS hit FROM (
         SELECT s.k, s.path, s.category, NULL::text AS hit,
           CASE WHEN ${searchNormSQL('s.path')} LIKE $${wsPathRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM edb_world_sectors s WHERE ${wsPathSql}
         UNION ALL
         SELECT s.k, s.path, s.category, v.name AS hit,
           CASE WHEN ${searchNormSQL('v.name')} LIKE $${wsVarRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM edb_world_sector_variants v JOIN edb_world_sectors s ON s.k = v.sector_key
         WHERE v.name IS NOT NULL AND ${wsVarSql}
       ) t GROUP BY k, path, category ORDER BY min(rnk), path LIMIT ${per + 1}`,
      wsParams, (x) => x),
    block('quest_resources',
      `SELECT k, path, root, max(chunks) AS chunks, min(hit) AS hit FROM (
         SELECT r.k, r.path, r.root, r.chunks, NULL::text AS hit,
           CASE WHEN ${searchNormSQL('r.path')} LIKE $${qPathRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM edb_quest_resources r WHERE ${qPathSql}
         UNION ALL
         SELECT r.k, r.path, r.root, r.chunks, f.fact_name AS hit,
           CASE WHEN ${searchNormSQL('f.fact_name')} LIKE $${qFactRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM edb_quest_facts f JOIN edb_quest_resources r ON r.sid = f.sid AND r.ordinal = f.ordinal
         WHERE f.fact_name IS NOT NULL AND ${qFactSql}
         UNION ALL
         SELECT r.k, r.path, r.root, r.chunks, s.name AS hit,
           CASE WHEN ${searchNormSQL('s.name')} LIKE $${qSockRank} ESCAPE '!' THEN 0 ELSE 1 END AS rnk
         FROM edb_quest_sockets s JOIN edb_quest_resources r ON r.sid = s.sid AND r.ordinal = s.ordinal
         WHERE s.name IS NOT NULL AND ${qSockSql}
       ) t GROUP BY k, path, root ORDER BY min(rnk), path LIMIT ${per + 1}`,
      questParams, (x) => x),
    block('documents',
      `SELECT doc, path, bytes FROM edb_documents WHERE ${docSql} ORDER BY doc LIMIT ${per + 1}`,
      docParams, (x) => ({ doc: x.doc, path: x.path, bytes: Number(x.bytes), hit: 'title' })),
  ]);

  // Planning-document bodies are large (about 500 MB of JSON text). The full search page
  // asks for deep=1 and pays this scan only when every indexed section above came back empty.
  const anyRows = out.sections.some((s) => s.rows.length > 0);
  if (deep && !anyRows) {
    try {
      const contentParams = [];
      const contentSql = tokens.map((t) => {
        contentParams.push(searchLike(t));
        return `hay LIKE $${contentParams.length} ESCAPE '!'`;
      }).join(' AND ');
      contentParams.push(tokens[0]);
      const pos = contentParams.length;
      // MATERIALIZED keeps lower(content::text) to one evaluation per document; without it
      // PostgreSQL can recompute the 500 MB text once per token and blow up the scan time.
      const r = await pool.query(
        `WITH d AS MATERIALIZED (
           SELECT doc, path, bytes, lower(content::text) AS hay FROM edb_documents
         )
         SELECT doc, path, bytes,
                substring(hay FROM greatest(1, position($${pos} IN hay) - 60) FOR 180) AS snippet
         FROM d WHERE ${contentSql} ORDER BY doc LIMIT ${per + 1}`, contentParams);
      const rows = r.rows.map((x) => ({
        doc: x.doc, path: x.path, bytes: Number(x.bytes), hit: 'content', snippet: x.snippet,
      }));
      const docSec = out.sections.find((s) => s.section === 'documents');
      if (docSec) { docSec.rows = rows; docSec.contentSearch = true; }
      else out.sections.push({ section: 'documents', rows, contentSearch: true });
    } catch (err) {
      console.error('search deep document scan failed:', err.message);
      const docSec = out.sections.find((s) => s.section === 'documents');
      const error = String(err.message).split('\n')[0];
      if (docSec) docSec.error = error;
      else out.sections.push({ section: 'documents', rows: [], contentSearch: false, error });
    }
  }
  for (const s of out.sections) if (s.rows.length > per) { s.more = true; s.rows = s.rows.slice(0, per); }
  json(res, 200, out);
});

// --- Key detail: everything known about one depot key ---

route('GET', '/api/key/:key', async (req, res, { params, q }) => {
  const key = params.key;
  const catalog = q.get('catalog') ?? defaultCatalog;
  const out = { key, catalog, sections: [] };
  const available = await availableSections();
  const block = async (name, sql, params2, pick) => {
    if (!available(name)) return;
    try {
      const r = await pool.query(sql, params2);
      if (r.rows.length) out.sections.push({ section: name, rows: r.rows.map(pick) });
    } catch (err) {
      if (!optionalTables[name]) throw err;
      out.sections.push({ section: name, rows: [], error: String(err.message).split('\n')[0] });
    }
  };
  await Promise.all([
    block('names', 'SELECT catalog, k, name, origin FROM edb_names WHERE k=$1 ORDER BY catalog', [key], (x) => x),
    block('providers',
      'SELECT catalog, sid, ordinal, digest, stored_size, raw_size FROM edb_providers WHERE k=$1 ORDER BY catalog, sid',
      [key], (x) => x),
    block('inspections',
      'SELECT catalog, sid, ordinal, status, kind, version, flags, imports FROM edb_inspections WHERE k=$1 ORDER BY catalog, sid',
      [key], (x) => x),
    block('classification',
      'SELECT catalog, key, review, kind, data_type, explanation, evidence FROM edb_classifications WHERE key=$1',
      [key], (x) => x),
    block('edges_out',
      `SELECT catalog, src, dst, sid, ordinal, pos, label, verb FROM edb_edges WHERE src=$1
       ORDER BY catalog, sid, ordinal LIMIT 100`, [key], (x) => x),
    block('edges_in',
      `SELECT catalog, src, dst, sid, ordinal, pos, label, verb FROM edb_edges WHERE dst=$1
       ORDER BY catalog, sid, ordinal LIMIT 100`, [key], (x) => x),
    block('scenes', 'SELECT k, path, chunks, entry_points, exit_points FROM edb_scenes WHERE k=$1', [key], (x) => x),
    block('world_sectors', 'SELECT k, path, chunks, category FROM edb_world_sectors WHERE k=$1', [key], (x) => x),
    block('quest_resources', 'SELECT k, path, root, chunks FROM edb_quest_resources WHERE k=$1', [key], (x) => x),
    block('quest_nodes',
      'SELECT sid, ordinal, chunk, class, node_id, socket_count, target_kind FROM edb_quest_nodes WHERE target_key=$1 LIMIT 50',
      [key], (x) => x),
    block('repair_applied_names',
      `SELECT s, cat, edition, k, kind, name, basis, evidence FROM s_repair_record_names.applied WHERE k=$1
       ORDER BY cat, edition`, [key.replace(/^depot:/, '')], (x) => x),
    block('repair_synthesized_record',
      'SELECT k, name, kind, basis, evidence FROM s_repair_record_names.synth WHERE k=$1',
      [key.replace(/^depot:/, '')], (x) => x),
    block('repair_links',
      `SELECT cat, edition, "fromK", "fromName", field, idx, "toK", "toName", flat, evidence
       FROM s_repair_record_names.link WHERE "fromK"=$1 OR "toK"=$1 ORDER BY cat, edition`,
      [key.replace(/^depot:/, '')], (x) => x),
  ]);
  json(res, 200, out);
});

route('GET', '/api/structures', async (req, res) => {
  const r = await pool.query(`
    SELECT schema_name, COUNT(DISTINCT table_name) tables, SUM(rows) rows, MIN(bytes) bytes, MIN(src_file) src_file
    FROM edb_struct_import GROUP BY schema_name ORDER BY schema_name`);
  const totals = await pool.query('SELECT COUNT(*) files, SUM(rows) rows FROM edb_struct_import');
  json(res, 200, {
    files: Number(totals.rows[0].files),
    totalRows: Number(totals.rows[0].rows),
    schemas: r.rows.map((x) => ({
      schema: x.schema_name, tables: Number(x.tables), rows: Number(x.rows),
      bytes: Number(x.bytes), srcFile: x.src_file,
    })),
  });
});

route('GET', '/api/structures/:schema', async (req, res, { params }) => {
  const schema = params.schema;
  if (!IDENT.test(schema)) return json(res, 400, { error: 'invalid identifier' });
  const tables = await pool.query(
    `SELECT table_name, SUM(rows) rows FROM edb_struct_import WHERE schema_name=$1
     GROUP BY table_name ORDER BY table_name`, [schema]);
  if (!tables.rows.length) return json(res, 404, { error: 'unknown structure schema', schema });
  json(res, 200, { schema, tables: tables.rows.map((x) => ({ table: x.table_name, rows: Number(x.rows) })) });
});

route('GET', '/api/structures/:schema/:table', async (req, res, { params, q }) => {
  const { schema, table } = params;
  try {
    await assertStructTable(schema, table);
  } catch (err) {
    return json(res, err.status ?? 500, { error: err.message, schema, table });
  }
  await sendTablePage(res, schema, table, q);
});

// --- Opt-in local texture preview (read-only; stock .xbm only) ---

const PREVIEW_ERROR_STATUS = {
  bad_request: 400,
  not_texture: 415,
  not_found: 404,
  source_missing: 404,
  snapshot_mismatch: 409,
  source_changed: 409,
  digest_mismatch: 409,
  too_large: 413,
  decode_failed: 422,
  png_invalid: 422,
  decoder_missing: 503,
  decoder_mismatch: 503,
  decoder_failed: 503,
  game_root_missing: 503,
  game_root_invalid: 503,
  catalog_missing: 503,
  timeout: 504,
  helper_failed: 500,
  internal: 500,
};

function previewStatus() {
  if (!PREVIEW.enabled) {
    return {
      enabled: false,
      reason: 'Set EDGEDB_PREVIEW=1 to turn on on-demand texture preview.',
      formats: PREVIEW.formats,
      local: true,
    };
  }
  if (!PREVIEW.gameRoot) {
    return {
      enabled: false,
      reason: 'Set EDGEDB_GAME_ROOT to the local Cyberpunk 2077 game folder.',
      formats: PREVIEW.formats,
      local: true,
    };
  }
  return {
    enabled: true,
    reason: null,
    formats: PREVIEW.formats,
    local: true,
    limits: {
      maxSourceBytes: PREVIEW.maxSourceBytes,
      maxPngBytes: PREVIEW.maxPngBytes,
      maxDimension: PREVIEW.maxDimension,
      timeoutMs: PREVIEW.timeoutMs,
    },
  };
}

function previewJson(res, status, body) {
  res.setHeader('cache-control', 'no-store');
  res.setHeader('x-content-type-options', 'nosniff');
  json(res, status, body);
}

const previewHeader = (v) => String(v ?? '').replace(/[^\x20-\x7e]/g, '?').slice(0, 512);

function runPreviewHelper(key, catalog, outFile) {
  const args = [
    '-B', PREVIEW_HELPER, key, '--catalog', catalog, '--out', outFile,
    '--game-root', PREVIEW.gameRoot,
    '--bridge-timeout', String(Math.max(5, Math.floor(PREVIEW.timeoutMs / 1000) - 5)),
  ];
  if (PREVIEW.redbridge) args.push('--redbridge', PREVIEW.redbridge);
  return new Promise((resolve) => {
    let child;
    try {
      child = spawn(PREVIEW.python, args, {
        cwd: PREVIEW_PROJECT_ROOT,
        env: process.env,
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'pipe'],
      });
    } catch (err) {
      resolve({ error: err });
      return;
    }
    let stdout = '';
    let stderr = '';
    let timedOut = false;
    let finished = false;
    let timer = null;
    const finish = (value) => {
      if (finished) return;
      finished = true;
      if (timer) clearTimeout(timer);
      resolve(value);
    };
    timer = setTimeout(() => {
      timedOut = true;
      try { child.kill(); } catch { /* already exited */ }
    }, PREVIEW.timeoutMs);
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', (chunk) => { if (stdout.length < 65536) stdout += chunk.slice(0, 65536 - stdout.length); });
    child.stderr.on('data', (chunk) => { if (stderr.length < 16384) stderr += chunk.slice(0, 16384 - stderr.length); });
    child.on('error', (err) => finish({ error: err, timedOut }));
    child.on('close', (code, signal) => finish({ code, signal, stdout, stderr, timedOut }));
  });
}

route('GET', '/api/preview', async (req, res) => {
  previewJson(res, 200, previewStatus());
});

route('GET', '/api/preview/:key', async (req, res, { params, q }) => {
  const key = String(params.key ?? '');
  const catalog = q.get('catalog') ?? defaultCatalog;
  if (!/^depot:(0|[1-9][0-9]{0,19})$/.test(key) || BigInt(key.slice(6)) >= (1n << 64n)) {
    return previewJson(res, 400, {
      error: 'Expected one depot: key with a decimal unsigned 64-bit ID.', code: 'bad_request',
    });
  }
  if (!PREVIEW_STOCK_CATALOGS.has(catalog)) {
    return previewJson(res, 400, { error: 'catalog must be stock251 or stock25', code: 'bad_request' });
  }
  const status = previewStatus();
  if (!status.enabled) {
    return previewJson(res, 501, {
      error: status.reason, code: 'preview_disabled', enabled: false,
      formats: status.formats, local: true,
    });
  }
  let dir = null;
  try {
    dir = await mkdtemp(join(tmpdir(), 'edgedb-preview-'));
    const outFile = join(dir, 'preview.png');
    const result = await runPreviewHelper(key, catalog, outFile);
    if (result.timedOut) {
      return previewJson(res, 504, {
        error: 'The local texture preview took too long.', code: 'timeout', key, catalog,
      });
    }
    if (result.error) {
      console.error('Texture preview helper spawn failed:', result.error.message);
      const missing = result.error.code === 'ENOENT';
      return previewJson(res, missing ? 503 : 500, {
        error: missing
          ? 'The Python helper could not start. Set EDGEDB_PYTHON.'
          : 'The texture preview helper could not start.',
        code: missing ? 'python_missing' : 'helper_failed', key, catalog,
      });
    }
    let data = null;
    const text = String(result.stdout ?? '').trim();
    if (text) { try { data = JSON.parse(text); } catch { data = null; } }
    if (!data || data.ok !== true || result.code !== 0) {
      if (result.stderr) console.error('Texture preview helper stderr:', result.stderr.slice(-2000));
      const err = data && data.ok === false && data.error ? data.error : null;
      const code = err?.code || 'helper_failed';
      const statusCode = PREVIEW_ERROR_STATUS[code] ?? 500;
      return previewJson(res, statusCode, {
        error: err?.message || 'The texture preview helper failed.', code, key, catalog,
      });
    }
    let buf;
    try {
      buf = await readFile(outFile);
    } catch {
      return previewJson(res, 500, {
        error: 'The texture preview helper wrote no PNG file.', code: 'helper_failed', key, catalog,
      });
    }
    if (buf.length > PREVIEW.maxPngBytes) {
      return previewJson(res, 413, {
        error: 'The texture PNG exceeds the preview size limit.', code: 'too_large', key, catalog,
      });
    }
    const pngMagic = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
    if (buf.length < 24 || !buf.subarray(0, 8).equals(pngMagic)) {
      return previewJson(res, 422, {
        error: 'The texture preview helper wrote an invalid PNG file.', code: 'png_invalid', key, catalog,
      });
    }
    res.writeHead(200, {
      'content-type': 'image/png',
      'content-length': buf.length,
      'cache-control': 'no-store',
      'x-content-type-options': 'nosniff',
      'x-edgedb-preview-key': key,
      'x-edgedb-preview-catalog': catalog,
      'x-edgedb-preview-name': previewHeader(data.name),
      'x-edgedb-preview-archive': previewHeader(data.archive),
      'x-edgedb-preview-copy': `${Number(data.sid)}:${Number(data.ordinal)}`,
      'x-edgedb-preview-copies': String(Number(data.copies) || 1),
      'x-edgedb-preview-source-bytes': String(Number(data.rawBytes) || 0),
      'x-edgedb-preview-png-bytes': String(buf.length),
      'x-edgedb-preview-dimensions': `${Number(data.width)}x${Number(data.height)}`,
      'x-edgedb-preview-sha1': previewHeader(data.digest),
      'x-edgedb-preview-snapshot': previewHeader(data.snapshot),
      'x-edgedb-preview-decoder': previewHeader(data.decoder || 'REDbridge 0.24.0 / WolvenKit 10.0.0'),
    });
    res.end(buf);
  } catch (err) {
    console.error('Texture preview route failed:', err.message);
    return previewJson(res, 500, {
      error: 'The texture preview failed.', code: 'internal', key, catalog,
    });
  } finally {
    if (dir) {
      try { await rm(dir, { recursive: true, force: true }); } catch { /* temporary cleanup is best-effort */ }
    }
  }
});

// --- Read-only SQL console endpoint (SELECT/WITH only, hard read-only transaction) ---

route('POST', '/api/sql', async (req, res, _ctx, body) => {
  const sql = String(body?.sql ?? '').trim().replace(/;+$/, '');
  if (!sql) return json(res, 400, { error: 'empty query' });
  if (sql.includes(';')) return json(res, 400, { error: 'exactly one statement (no semicolons inside)' });
  if (!/^(select|with)\b/i.test(sql)) return json(res, 400, { error: 'only SELECT or WITH statements are allowed' });
  let c = null;
  try {
    c = await pool.connect();
    await c.query('BEGIN');
    await c.query('SET LOCAL transaction_read_only = on');
    await c.query("SET LOCAL statement_timeout = '30s'");
    let out = sql;
    const limit = Math.min(Number(body?.limit ?? 200) || 200, 2000);
    if (!/\blimit\b/i.test(out)) out += ` LIMIT ${limit}`;
    const r = await c.query(out);
    json(res, 200, {
      columns: r.fields.map((f) => f.name),
      rows: r.rows.slice(0, limit).map((row) => {
        const o = {};
        for (const f of r.fields) {
          const v = row[f.name];
          o[f.name] = typeof v === 'bigint' ? v.toString() : v;
        }
        return o;
      }),
      rowCount: r.rowCount,
      truncated: r.rows.length > limit ? r.rows.length : undefined,
    });
  } catch (err) {
    json(res, 400, { error: String(err.message).split('\n')[0] });
  } finally {
    if (c) {
      try { await c.query('ROLLBACK'); } catch { /* connection-level recovery */ }
      c.release();
    }
  }
});

async function handle(req, res) {
  const parsed = parse(req.url ?? '/');
  const found = match(req.method ?? 'GET', parsed.path);
  if (!found) return json(res, 404, { error: 'no such route', path: parsed.path });
  try {
    const body = (req.method ?? 'GET') === 'POST' ? await readBody(req) : undefined;
    await found.handler(req, res, { params: found.params, q: parsed.q }, body);
  } catch (err) {
    json(res, 500, { error: err.message });
  }
}

async function readBody(req) {
  const chunks = [];
  for await (const chunk of req) chunks.push(chunk);
  const raw = Buffer.concat(chunks).toString('utf8');
  if (!raw) return {};
  try { return JSON.parse(raw); } catch { return {}; }
}

function sendFile(res, file, type, missingMessage) {
  readFile(join(HERE, file)).then(
    (buf) => {
      res.writeHead(200, { 'content-type': type, 'content-length': buf.length, 'cache-control': 'no-cache' });
      res.end(buf);
    },
    () => json(res, 500, { error: missingMessage }),
  );
}

const server = createServer((req, res) => {
  const path = (req.url ?? '/').split('?')[0];
  if ((req.method ?? 'GET') === 'GET') {
    if (path === '/' || path === '/explore') {
      sendFile(res, 'explorer.html', 'text/html; charset=utf-8', 'explorer.html missing next to api.mjs');
      return;
    }
    if (path === '/console' || path === '/ui') {
      sendFile(res, 'console.html', 'text/html; charset=utf-8', 'console.html missing next to api.mjs');
      return;
    }
    const asset = EXPLORER_ASSETS.get(path);
    if (asset) {
      sendFile(res, asset[0], asset[1], `${asset[0]} missing next to api.mjs`);
      return;
    }
    if (path === '/llms.txt') {
      sendFile(res, 'llms.txt', 'text/plain; charset=utf-8', 'llms.txt missing next to api.mjs');
      return;
    }
    if (path === '/openapi.json') {
      sendFile(res, 'openapi.json', 'application/json; charset=utf-8', 'openapi.json missing next to api.mjs');
      return;
    }
  }
  handle(req, res).catch((e) => json(res, 500, { error: e.message }));
});

pool.query("SELECT catalog FROM edb_catalogs WHERE catalog IN ('stock25','stock251') ORDER BY catalog DESC").then(({ rows }) => {
  defaultCatalog = rows[0]?.catalog ?? 'stock251';
  server.listen(PORT, '127.0.0.1', () => console.log(`EDGEdb API listening on http://127.0.0.1:${PORT}`));
  // warm the stats cache in the background so the first visitor does not wait on the 10M-row COUNT
  computeStats().then((b) => { statsCache = b; statsCacheAt = Date.now(); }).catch(() => {});
  // warm the graph map (takes ~15 s on stock251) so the first /graph visitor does not wait
  if (rows.length) graph.warm(defaultCatalog);
}).catch((err) => {
  console.error('API failed to connect to PostgreSQL:', err.message);
  process.exit(1);
});
