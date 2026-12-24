// EDGEdb ETL: SQLite receipts -> PostgreSQL. Node 24+, zero native deps.
// Credentials come from the environment only (no secrets in files):
//   EDGEDB_PGHOST (default localhost), EDGEDB_PGPORT (5432),
//   EDGEDB_PGUSER (default edgedb), EDGEDB_PGDATABASE (default edgedb),
//   EDGEDB_PGPASSWORD (required).
// Usage: node etl.mjs [--catalog stock251] [--catalog stock25] [--skip-catalogs] [--skip-classifications] [--skip-p6] [--skip-p7]
import { DatabaseSync } from 'node:sqlite';
import { Client } from 'pg';
import { from as copyFrom } from 'pg-copy-streams';
import { readFileSync, existsSync } from 'node:fs';
import { importDocuments, importTypedExtras, importDeep, importStructures } from './etl-extras.mjs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const LOCAL = path.join(ROOT, '.local');
const PLAN = path.join(ROOT, 'planning');
const BATCH = Number(process.env.EDGEDB_ETL_BATCH ?? 2000);

const args = process.argv.slice(2);
const want = (flag) => args.includes(flag);
const catalogs = [];
for (let i = 0; i < args.length; i++) {
  if (args[i] === '--catalog') catalogs.push(args[i + 1]);
}
const runCatalogs = want('--skip-catalogs') ? [] : (catalogs.length ? catalogs : ['stock251', 'stock25']);
const runClassifications = !want('--skip-classifications');
const runP6 = !want('--skip-p6');
const runP7 = !want('--skip-p7');
const runDocs = want('--docs');
const runTyped = want('--typed');
const runDeep = want('--deep');
const runStructures = want('--structures');
const onlyStructures = runStructures || runDocs || runTyped || runDeep;

function pgConfig() {
  return {
    host: process.env.EDGEDB_PGHOST ?? 'localhost',
    port: Number(process.env.EDGEDB_PGPORT ?? 5432),
    user: process.env.EDGEDB_PGUSER ?? 'edgedb',
    database: process.env.EDGEDB_PGDATABASE ?? 'edgedb',
    password: process.env.EDGEDB_PGPASSWORD,
    application_name: 'edgedb-etl',
  };
}

function catalogFile(catalog) {
  const pointer = JSON.parse(readFileSync(path.join(LOCAL, `${catalog}.json`), 'utf8'));
  const snapshot = pointer.snapshot;
  if (!/^[0-9a-f]{64}$/.test(snapshot ?? '')) throw new Error(`${catalog}: bad snapshot in pointer file`);
  const file = path.join(LOCAL, `${catalog}-${snapshot}.sqlite`);
  if (!existsSync(file)) throw new Error(`missing catalog sqlite: ${file}`);
  return { file, snapshot };
}

const timer = Date.now();
const log = (m) => console.log(`[${((Date.now() - timer) / 1000).toFixed(1)}s] ${m}`);

function csvField(v) {
  if (v === null || v === undefined) return '\\N';
  let s = String(v);
  if (/[\\\t\n\r]/.test(s)) s = s.replace(/\\/g, '\\\\').replace(/\t/g, '\\t').replace(/\n/g, '\\n').replace(/\r/g, '\\r');
  return s;
}

async function copyTable(client, catalog, sqlite, table, srcTable, columns, sel, transform) {
  await client.query(`DELETE FROM ${table} WHERE catalog = $1`, [catalog]);
  const total = sqlite.prepare(`SELECT COUNT(*) c FROM ${srcTable}`).get().c;
  log(`${catalog}.${table}: ${total.toLocaleString()} rows`);
  if (total === 0) return 0;
  const stream = client.query(copyFrom(`COPY ${table} (${['catalog', ...columns].join(',')}) FROM STDIN`));
  let done = 0;
  const finish = new Promise((resolve, reject) => {
    stream.on('finish', resolve);
    stream.on('error', reject);
  });
  let buffer = '';
  let flushed = 0;
  const flush = () => new Promise((resolve) => stream.write(buffer, () => resolve()));
  for (const row of sqlite.prepare(`SELECT ${sel} FROM ${srcTable}`).iterate()) {
    const vals = transform ? transform(row) : row;
    buffer += catalog + '\t' + vals.map(csvField).join('\t') + '\n';
    done++;
    if (done % BATCH === 0) {
      await flush();
      flushed += buffer.length; buffer = '';
      if (done % 500000 === 0) log(`${catalog}.${table}: ${done.toLocaleString()}/${total.toLocaleString()}`);
    }
  }
  if (buffer) await flush();
  stream.end();
  await finish;
  return done;
}

async function importCatalog(client, catalog) {
  const { file, snapshot } = catalogFile(catalog);
  log(`importing ${catalog} from ${path.basename(file)}`);
  const lite = new DatabaseSync(file, { readOnly: true });
  const metaRows = lite.prepare('SELECT k, v FROM meta').all();
  const meta = Object.fromEntries(metaRows.map((r) => [r.k, r.v]));

  // The source `meta` table holds free-form k/v rows (signature, info JSON with build/
  // edges/... inside). Store every row verbatim in edb_meta, and derive the catalog
  // fields from the info JSON — meta.build / meta.generation do not exist as keys.
  await client.query('DELETE FROM edb_meta WHERE catalog=$1', [catalog]);
  for (const r of metaRows) {
    await client.query('INSERT INTO edb_meta (catalog, k, v) VALUES ($1,$2,$3)', [catalog, r.k, r.v]);
  }
  let info = {};
  try { info = JSON.parse(meta.info ?? '{}'); } catch { /* keep empty */ }
  await client.query(
    `INSERT INTO edb_catalogs (catalog, snapshot, generation, build, release, edge_count)
     VALUES ($1,$2,$3,$4,$5,$6)
     ON CONFLICT (catalog) DO UPDATE SET snapshot=EXCLUDED.snapshot, generation=EXCLUDED.generation,
       build=EXCLUDED.build, release=EXCLUDED.release, edge_count=EXCLUDED.edge_count, imported_at=now()`,
    [catalog, snapshot, info.generation ?? null, info.build ?? null, info.release ?? null, null],
  );

  await copyTable(client, catalog, lite, 'edb_names', 'names', ['k', 'name', 'origin'],
    'k, name, origin', (r) => [r.k, r.name, r.origin]);
  await copyTable(client, catalog, lite, 'edb_providers', 'providers',
    ['k', 'sid', 'ordinal', 'digest', 'stored_size', 'raw_size', 'seg_lo', 'seg_hi'],
    'k, sid, ordinal, digest, storedSize, rawSize, segLo, segHi',
    (r) => [r.k, r.sid, r.ordinal, r.digest, r.storedSize, r.rawSize, r.segLo, r.segHi]);
  await copyTable(client, catalog, lite, 'edb_inspections', 'inspections',
    ['sid', 'ordinal', 'k', 'status', 'kind', 'version', 'flags', 'imports'],
    'sid, ordinal, k, status, kind, version, flags, imports',
    (r) => [r.sid, r.ordinal, r.k, r.status, r.kind, r.version, r.flags, r.imports]);
  await copyTable(client, catalog, lite, 'edb_sources', 'sources',
    ['id', 'name', 'stamp', 'header', 'idx', 'size', 'total', 'distinct_ids'],
    'id, name, stamp, header, idx, size, total, distinctIds',
    (r) => [r.id, r.name, r.stamp, r.header, r.idx, r.size, r.total, r.distinctIds]);
  await copyTable(client, catalog, lite, 'edb_edges', 'edges',
    ['src', 'dst', 'sid', 'ordinal', 'pos', 'label', 'verb', 'location'],
    'src, dst, sid, ordinal, pos, label, verb, location',
    (r) => [r.src, r.dst, r.sid, r.ordinal, r.pos, r.label, r.verb, r.location]);

  const edgeCount = lite.prepare('SELECT COUNT(*) c FROM edges').get().c;
  await client.query('UPDATE edb_catalogs SET edge_count=$2 WHERE catalog=$1', [catalog, edgeCount]);
  lite.close();
  log(`${catalog} done`);
}

async function copyRows(client, dstTable, columns, rows) {
  const stream = client.query(copyFrom(`COPY ${dstTable} (${columns.join(',')}) FROM STDIN`));
  const finish = new Promise((resolve, reject) => {
    stream.on('finish', resolve);
    stream.on('error', reject);
  });
  let buffer = '';
  let done = 0;
  for (const vals of rows) {
    buffer += vals.map(csvField).join('\t') + '\n';
    done++;
    if (done % BATCH === 0) {
      await new Promise((r) => stream.write(buffer, () => r()));
      buffer = '';
    }
  }
  if (buffer) await new Promise((r) => stream.write(buffer, () => r()));
  stream.end();
  await finish;
  return done;
}

async function importClassifications(client) {
  const data = JSON.parse(readFileSync(path.join(PLAN, 'classifications.json'), 'utf8'));
  await client.query('DELETE FROM edb_classifications');
  const insert = `INSERT INTO edb_classifications (catalog, key, review, kind, data_type, explanation, evidence)
    VALUES ($1,$2,$3,$4,$5,$6,$7)
    ON CONFLICT (catalog, key) DO UPDATE SET review=EXCLUDED.review, kind=EXCLUDED.kind,
      data_type=EXCLUDED.data_type, explanation=EXCLUDED.explanation, evidence=EXCLUDED.evidence`;
  const rows = [
    ...data.resources.map((r) => [r, 'resource']),
    ...data.records.map((r) => [r, 'record']),
  ];
  log(`classifications: ${rows.length.toLocaleString()} entries (${data.catalog})`);
  await copyRows(client, 'edb_classifications',
    ['catalog', 'key', 'review', 'kind', 'data_type', 'explanation', 'evidence'],
    (function* () {
      for (const [r, kind] of rows) {
        yield [data.catalog, r.key, r.review ?? null, r.kind ?? null, kind, r.reason ?? null, JSON.stringify(r)];
      }
    })());
  log(`classifications done`);
}

async function importP6(client) {
  const sceneMaps = [
    ['scenes', 'edb_scenes', ['sid', 'ordinal', 'k', 'path', 'sha', 'chunks', 'entry_points', 'exit_points'],
      'sid, ordinal, k, path, sha, chunks, entry_points, exit_points'],
    ['callers', 'edb_scene_callers', ['scene_key', 'caller_sid', 'caller_ordinal', 'caller_chunk', 'caller_node_id', 'caller_path', 'socket_count'],
      'scene_key, caller_sid, caller_ordinal, caller_chunk, caller_node_id, caller_path, socket_count'],
  ];
  const questMaps = [
    ['resources', 'edb_quest_resources', ['sid', 'ordinal', 'k', 'path', 'root', 'sha', 'chunks', 'graphs'],
      'sid, ordinal, k, path, root, sha, chunks, graphs'],
    ['nodes', 'edb_quest_nodes', ['sid', 'ordinal', 'chunk', 'class', 'node_id', 'socket_count', 'target_key', 'target_kind'],
      'sid, ordinal, chunk, class, node_id, socket_count, target_key, target_kind'],
    ['connections', 'edb_quest_connections', ['sid', 'ordinal', 'chunk', 'src_socket_chunk', 'dst_socket_chunk'],
      'sid, ordinal, chunk, src_socket_chunk, dst_socket_chunk'],
    ['sockets', 'edb_quest_sockets', ['sid', 'ordinal', 'chunk', 'owner_chunk', 'name', 'socket_type'],
      'sid, ordinal, chunk, owner_chunk, name, socket_type'],
    ['facts', 'edb_quest_facts', ['sid', 'ordinal', 'chunk', 'role', 'fact_name', 'comparison', 'value', 'set_exact'],
      'sid, ordinal, chunk, role, fact_name, comparison, value, set_exact'],
  ];
  const jobs = [
    [path.join(LOCAL, 'p6', 'scenes.sqlite'), sceneMaps],
    [path.join(LOCAL, 'p6', 'quests.sqlite'), questMaps],
  ];
  for (const [file, maps] of jobs) {
    const lite = new DatabaseSync(file, { readOnly: true });
    for (const [srcTable, dstTable, cols, sel] of maps) {
      await client.query(`DELETE FROM ${dstTable}`);
      const n = await copyRows(client, dstTable, cols,
        (function* () {
          for (const row of lite.prepare(`SELECT ${sel} FROM ${srcTable}`).iterate()) yield cols.map((c) => row[c]);
        })());
      log(`p6.${dstTable}: ${n.toLocaleString()} rows`);
    }
    lite.close();
  }
}

async function importP7(client) {
  const lite = new DatabaseSync(path.join(LOCAL, 'p7', 'world.sqlite'), { readOnly: true });
  const maps = [
    ['worlds', 'edb_worlds', ['sid', 'ordinal', 'k', 'path', 'root', 'sha', 'version', 'min_x'],
      'sid, ordinal, k, path, root, sha, version, min_x'],
    ['blocks', 'edb_world_blocks', ['sid', 'ordinal', 'k', 'path', 'sha', 'grid_cell', 'descriptor_count'],
      'sid, ordinal, k, path, sha, grid_cell, descriptor_count'],
    ['sectors', 'edb_world_sectors', ['sid', 'ordinal', 'k', 'path', 'sha', 'chunks', 'category', 'version'],
      'sid, ordinal, k, path, sha, chunks, category, version'],
    ['sector_descriptors', 'edb_world_sector_descriptors',
      ['block_sid', 'block_ordinal', 'desc_idx', 'sector_key', 'category', 'block_grid_cell', 'num_node_ranges', 'variant_count'],
      'block_sid, block_ordinal, desc_idx, sector_key, category, block_grid_cell, num_node_ranges, variant_count'],
    ['sector_variants', 'edb_world_sector_variants',
      ['block_sid', 'block_ordinal', 'desc_idx', 'var_idx', 'sector_key', 'node_ref', 'variant_id', 'name'],
      'block_sid, block_ordinal, desc_idx, var_idx, sector_key, node_ref, variant_id, name'],
    ['inplace_contents', 'edb_world_inplace_contents',
      ['sid', 'ordinal', 'k', 'path', 'sha', 'inplace_resources_count'],
      'sid, ordinal, k, path, sha, inplace_resources_count'],
    ['sector_node_classes', 'edb_world_sector_node_classes', ['class', 'count'], 'class, count'],
  ];
  for (const [src, dst, cols, sel] of maps) {
    await client.query(`DELETE FROM ${dst}`);
    const n = await copyRows(client, dst, cols,
      (function* () {
        for (const row of lite.prepare(`SELECT ${sel} FROM ${src}`).iterate()) yield cols.map((c) => row[c]);
      })());
    log(`p7.${dst}: ${n.toLocaleString()} rows`);
  }
  lite.close();
}

async function main() {
  const cfg = pgConfig();
  if (!cfg.password) throw new Error('EDGEDB_PGPASSWORD is not set (no secrets in files; pass it via env)');
  const client = new Client(cfg);
  await client.connect();
  log(`connected to ${cfg.host}:${cfg.port}/${cfg.database} as ${cfg.user}`);
  await client.query(readFileSync(path.join(ROOT, 'pg', 'schema.sql'), 'utf8'));
  await client.query(readFileSync(path.join(ROOT, 'pg', 'schema-extras.sql'), 'utf8'));
  log('schema applied');

  const summary = {};
  if (!onlyStructures) {
    for (const catalog of runCatalogs) summary[catalog] = await importCatalog(client, catalog);
    if (runClassifications) await importClassifications(client);
    if (runP6) await importP6(client);
    if (runP7) await importP7(client);
  }
  if (runDocs) await importDocuments(client);
  if (runTyped) await importTypedExtras(client);
  if (runDeep) await importDeep(client);
  if (runStructures) await importStructures(client);

  const counts = await client.query(`
    SELECT 'catalogs' t, COUNT(*) n FROM edb_catalogs
    UNION ALL SELECT 'names', COUNT(*) FROM edb_names
    UNION ALL SELECT 'edges', COUNT(*) FROM edb_edges
    UNION ALL SELECT 'providers', COUNT(*) FROM edb_providers
    UNION ALL SELECT 'inspections', COUNT(*) FROM edb_inspections
    UNION ALL SELECT 'classifications', COUNT(*) FROM edb_classifications
    UNION ALL SELECT 'scenes', COUNT(*) FROM edb_scenes
    UNION ALL SELECT 'quest_nodes', COUNT(*) FROM edb_quest_nodes
    UNION ALL SELECT 'world_sectors', COUNT(*) FROM edb_world_sectors
    ORDER BY 1`);
  for (const r of counts.rows) log(`${r.t}: ${Number(r.n).toLocaleString()}`);
  await client.end();
  log('ETL complete');
}

main().catch((err) => { console.error('ETL FAILED:', err.message); process.exit(1); });
