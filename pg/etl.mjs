// EDGEdb ETL. Every requested source is checked before a PostgreSQL connection is opened.
import { DatabaseSync } from 'node:sqlite';
import { parseArgs } from 'node:util';
import { readFileSync, statSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';
import {
  copyRowsStream, deepFile, deepTables, documentJob, log, readJson,
  structureJob, typedJob,
} from './etl-extras.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_ROOT = path.resolve(HERE, '..');
const BUILDS = { stock251: '3.0.5832351', stock25: '3.0.5813403' };
const STOCK = Object.keys(BUILDS);
const HELP = `Usage: node pg/etl.mjs [--check] [--catalog stock251] [--catalog stock25]
  --all          Full rebuild in a fresh target. Both stock catalogs, both deep
                 ledgers, classifications, P6, P7 and all extras are required.
  --core-only    Import only the selected deepened catalogs (default both).
  No mode flag   Import catalogs, classifications, P6 and P7. To omit layers use
                 --skip-catalogs, --skip-classifications, --skip-p6, --skip-p7.
  Extras only    Combine --docs, --typed (P5 + P6 join + P8), --p8, --deep,
                 --structures. --catalog can restrict --deep.
  --check        Validate selected local inputs without connecting to PostgreSQL.
Use EDGEDB_DATA_ROOT for a directory containing .local/ and planning/.
See pg/README.md for the PostgreSQL environment variables.`;

export function options(argv) {
  const flags = ['help', 'check', 'all', 'core-only', 'skip-catalogs', 'skip-classifications',
    'skip-p6', 'skip-p7', 'docs', 'typed', 'p8', 'deep', 'structures'];
  const { values: v } = parseArgs({ args: argv, options: {
    ...Object.fromEntries(flags.map(name => [name, { type: 'boolean' }])),
    catalog: { type: 'string', multiple: true },
  } });
  const catalogs = [...new Set(v.catalog ?? STOCK)];
  if (catalogs.some(c => !STOCK.includes(c))) throw Error('Use --catalog stock25 or --catalog stock251.');
  const extras = v.docs || v.typed || v.p8 || v.deep || v.structures;
  const skips = flags.some(name => name.startsWith('skip-') && v[name]);
  if (v.all && (v.catalog || extras || skips || v['core-only']))
    throw Error('--all requires both catalogs and all layers. Only --check can be combined with it.');
  if ((extras && v['core-only']) || ((extras || v['core-only']) && skips))
    throw Error('Select one mode: --core-only, regular import with optional --skip-* flags, or extras.');
  if (v.catalog && (v['skip-catalogs'] || (extras && !v.deep)))
    throw Error('--catalog selects core catalogs or --deep ledgers only.');
  const regular = !v['core-only'] && !extras;
  return {
    all: v.all,
    catalogs: !extras && !v['skip-catalogs'] ? catalogs : [],
    classifications: regular && !v['skip-classifications'],
    p6: regular && !v['skip-p6'], p7: regular && !v['skip-p7'],
    docs: v.all || v.docs, typed: v.all || v.typed, p8: v.p8, structures: v.all || v.structures,
    deep: v.all || v.deep ? catalogs : [], check: v.check, help: v.help,
  };
}

// Each mapping is [source, destination, SQLite projection, optional PostgreSQL names].
// Keep the actual SELECT and the validated projection identical.
const CORE = [
  ['names', 'edb_names', 'k,name,origin'],
  ['providers', 'edb_providers', 'k,sid,ordinal,digest,storedSize,rawSize,segLo,segHi',
    'k,sid,ordinal,digest,stored_size,raw_size,seg_lo,seg_hi'],
  ['inspections', 'edb_inspections', 'sid,ordinal,k,status,kind,version,flags,imports'],
  ['sources', 'edb_sources', 'id,name,stamp,header,idx,size,total,distinctIds',
    'id,name,stamp,header,idx,size,total,distinct_ids'],
  ['edges', 'edb_edges', 'src,dst,sid,ordinal,pos,label,verb,location'],
];
const SCENES = [
  ['scenes', 'edb_scenes', 'sid,ordinal,k,path,sha,chunks,entry_points,exit_points'],
  ['callers', 'edb_scene_callers', 'scene_key,caller_sid,caller_ordinal,caller_chunk,caller_node_id,caller_path,socket_count'],
];
const QUESTS = [
  ['resources', 'edb_quest_resources', 'sid,ordinal,k,path,root,sha,chunks,graphs'],
  ['nodes', 'edb_quest_nodes', 'sid,ordinal,chunk,class,node_id,socket_count,target_key,target_kind'],
  ['connections', 'edb_quest_connections', 'sid,ordinal,chunk,src_socket_chunk,dst_socket_chunk'],
  ['sockets', 'edb_quest_sockets', 'sid,ordinal,chunk,owner_chunk,name,socket_type'],
  ['facts', 'edb_quest_facts', 'sid,ordinal,chunk,role,fact_name,comparison,value,set_exact'],
];
const WORLD = [
  ['worlds', 'edb_worlds', 'sid,ordinal,k,path,root,sha,version,min_x'],
  ['blocks', 'edb_world_blocks', 'sid,ordinal,k,path,sha,grid_cell,descriptor_count'],
  ['sectors', 'edb_world_sectors', 'sid,ordinal,k,path,sha,chunks,category,version'],
  ['sector_descriptors', 'edb_world_sector_descriptors', 'block_sid,block_ordinal,desc_idx,sector_key,category,block_grid_cell,num_node_ranges,variant_count'],
  ['sector_variants', 'edb_world_sector_variants', 'block_sid,block_ordinal,desc_idx,var_idx,sector_key,node_ref,variant_id,name'],
  ['inplace_contents', 'edb_world_inplace_contents', 'sid,ordinal,k,path,sha,inplace_resources_count'],
  ['sector_node_classes', 'edb_world_sector_node_classes', 'class,count'],
];

function tableJob(db, mappings, catalog, expected = {}) {
  const tables = mappings.map(([source, target, projection, names = projection]) => {
    const stmt = db.prepare(`SELECT ${projection} FROM ${source}`);
    stmt.setReadBigInts(true);
    stmt.setReturnArrays(true);
    const n = db.prepare(`SELECT COUNT(*) AS n FROM ${source}`).get().n;
    if (expected[source] !== undefined && expected[source] !== n)
      throw Error(`${source} has ${n} rows, expected ${expected[source]}.`);
    if (n === 0 && source !== 'names' && expected[source] !== 0)
      throw Error(`No rows in ${source}. Finish generating the study before importing it.`);
    const columns = names.split(',');
    if (catalog) columns.unshift('catalog');
    return { target, columns, stmt, n };
  });
  return async client => {
    for (const { target, columns, stmt, n } of tables) {
      if (catalog) await client.query(`DELETE FROM ${target} WHERE catalog=$1`, [catalog]);
      else await client.query(`DELETE FROM ${target}`);
      const rows = (function* () {
        for (const row of stmt.iterate()) yield catalog ? [catalog, ...row] : row;
      })();
      const count = await copyRowsStream(client, target, columns, rows);
      if (count !== n) throw Error(`${target} row count changed during import`);
      log(`${catalog ? catalog + '.' : ''}${target}: ${count.toLocaleString()} rows`);
    }
  };
}

function catalogJob(db, catalog, info, meta) {
  const copy = tableJob(db, CORE, catalog, {
    providers: info.rows, inspections: info.deep.checked, edges: info.edges, sources: info.sources,
  });
  const profiles = readJson(path.join(DEFAULT_ROOT, 'edgedb', 'game-builds.json'));
  const release = info.release ?? profiles[info.build]?.release ?? null;
  return async client => {
    await client.query('DELETE FROM edb_meta WHERE catalog=$1', [catalog]);
    for (const { k, v } of meta)
      await client.query('INSERT INTO edb_meta (catalog,k,v) VALUES ($1,$2,$3)', [catalog, k, v]);
    await client.query(
      `INSERT INTO edb_catalogs (catalog, snapshot, generation, build, release, edge_count)
       VALUES ($1,$2,$3,$4,$5,$6)
       ON CONFLICT (catalog) DO UPDATE SET snapshot=EXCLUDED.snapshot, generation=EXCLUDED.generation,
         build=EXCLUDED.build, release=EXCLUDED.release, edge_count=EXCLUDED.edge_count, imported_at=now()`,
      [catalog, info.snapshot, info.generation ?? null, info.build, release, info.edges]);
    await copy(client);
  };
}

function classificationJob(data, snapshot) {
  if (data.catalog !== 'stock251' || !data.resources?.length || !data.records?.length ||
      (snapshot && snapshot !== data.snapshot))
    throw Error('Invalid or mismatched classifications.json. Use --core-only for a fresh catalog.');
  const rows = [];
  const seen = new Set();
  for (const [kind, items] of [['resource', data.resources], ['record', data.records]]) {
    for (const r of items) {
      if (!r.key || seen.has(r.key)) throw Error('Missing or duplicate key in classifications.json');
      seen.add(r.key);
      rows.push([data.catalog, r.key, r.review, r.kind, kind, r.reason, JSON.stringify(r)]);
    }
  }
  return async client => {
    await client.query('DELETE FROM edb_classifications WHERE catalog=$1', [data.catalog]);
    await copyRowsStream(client, 'edb_classifications',
      ['catalog', 'key', 'review', 'kind', 'data_type', 'explanation', 'evidence'], rows);
    log(`classifications: ${rows.length} rows`);
  };
}

// Keep each SQLite read transaction open from validation through the last copied row.
export async function withInputs(root, opts, run) {
  const local = path.join(root, '.local');
  const plan = path.join(root, 'planning');
  const databases = [];
  const jobs = [];
  function open(file, immutable = false) {
    if (!statSync(file, { throwIfNoEntry: false })?.size) throw Error(`Missing or empty SQLite file: ${file}`);
    const db = new DatabaseSync(immutable ? pathToFileURL(file).href + '?immutable=1' : file, { readOnly: true });
    databases.push(db);
    db.exec('BEGIN');
    return db;
  }
  try {
    let stock251;
    for (const catalog of new Set([...opts.catalogs, ...opts.deep])) {
      const pointer = path.join(local, catalog + '.json');
      const { snapshot, schema } = readJson(pointer);
      if (schema !== 1 || !/^[0-9a-f]{64}$/.test(snapshot)) throw Error(`Invalid catalog pointer: ${pointer}`);
      const file = path.join(local, `${catalog}-${snapshot}.sqlite`);
      const db = open(file);
      const meta = db.prepare('SELECT k,v FROM meta').all();
      const info = JSON.parse(meta.find(row => row.k === 'info')?.v ?? 'null');
      if (info?.snapshot !== snapshot || info.id !== catalog || info.kind !== 'stock')
        throw Error(`Catalog metadata does not match ${pointer}`);
      if (info.build !== BUILDS[catalog])
        throw Error(`Wrong game build for ${catalog}: expected ${BUILDS[catalog]}, got ${info.build}`);
      if (!info.deep || info.rows !== info.deep.checked || !(info.rows > 0) || !(info.edges >= 0))
        throw Error(`Run python -m edgedb deepen ${catalog} <game-root> before importing ${file}`);
      if (catalog === 'stock251') stock251 = snapshot;
      log(`checking ${catalog}: ${snapshot}`);
      if (opts.catalogs.includes(catalog)) jobs.push(catalogJob(db, catalog, info, meta));
      if (opts.deep.includes(catalog)) {
        const ledger = await deepFile(local, catalog, info.deep.ledger);
        jobs.push(tableJob(open(ledger), deepTables, catalog,
          { result: info.deep.checked, links: info.deep.imports, progress: info.sources }));
      }
    }
    let classifications;
    if (opts.classifications) {
      classifications = readJson(path.join(plan, 'classifications.json'), true);
      jobs.push(classificationJob(classifications, stock251));
    }
    if (opts.p6) {
      jobs.push(tableJob(open(path.join(local, 'p6', 'scenes.sqlite')), SCENES));
      jobs.push(tableJob(open(path.join(local, 'p6', 'quests.sqlite')), QUESTS));
    }
    if (opts.p7) jobs.push(tableJob(open(path.join(local, 'p7', 'world.sqlite')), WORLD));
    if (opts.docs) jobs.push(documentJob(plan));
    if (opts.typed || opts.p8) jobs.push(typedJob(plan, { p8Only: !opts.typed, classifications }));
    if (opts.structures) jobs.push(await structureJob(local, open));
    if (!jobs.length) throw Error('No layers selected for import.');
    await run(jobs, opts);
  } finally {
    for (const db of databases) db.close();
  }
}

export async function load(client, jobs, { all = false } = {}) {
  await client.query('BEGIN');
  try {
    // A second loader must not interleave its DELETE/COPY with this one.
    await client.query("SELECT pg_advisory_xact_lock(hashtext('edgedb.etl'))");
    await client.query('SET LOCAL search_path TO public');
    if (all) {
      const existing = await client.query(`SELECT schemaname, tablename FROM pg_catalog.pg_tables
        WHERE (schemaname='public' AND left(tablename,4)='edb_') OR left(schemaname,2)='s_' LIMIT 1`);
      if (existing.rows.length)
        throw Error('--all requires a fresh target. Existing EDGEdb or structure tables found.');
    }
    // Keep primary keys in place. Build new secondary indexes in bulk after
    // COPY without dropping or changing existing indexes on partial reloads.
    const indexes = [];
    for (const sql of ['schema.sql', 'schema-extras.sql']) {
      const ddl = readFileSync(path.join(HERE, sql), 'utf8');
      await client.query(ddl.replace(/^CREATE INDEX IF NOT EXISTS [^;]+;/gm, statement => {
        indexes.push(statement);
        return '';
      }));
    }
    for (const job of jobs) await job(client);
    for (const statement of indexes) {
      log('Ensuring index ' + statement.split(/\s+/)[5]);
      await client.query(statement);
    }
    await client.query('COMMIT');
  } catch (err) {
    await client.query('ROLLBACK');
    throw err;
  }
}

async function main() {
  const opts = options(process.argv.slice(2));
  if (opts.help) return console.log(HELP);
  const root = path.resolve(process.env.EDGEDB_DATA_ROOT || DEFAULT_ROOT);
  let prepared = false;
  try {
    await withInputs(root, opts, async jobs => {
      prepared = true;
      if (opts.check) return log('Input checks passed. PostgreSQL was not contacted.');
      if (!process.env.EDGEDB_PGPASSWORD) throw Error('Set EDGEDB_PGPASSWORD in the environment.');
      const { Client } = await import('pg');
      const client = new Client({
        host: process.env.EDGEDB_PGHOST ?? 'localhost',
        port: Number(process.env.EDGEDB_PGPORT ?? 5432),
        user: process.env.EDGEDB_PGUSER ?? 'edgedb',
        database: process.env.EDGEDB_PGDATABASE ?? 'edgedb',
        password: process.env.EDGEDB_PGPASSWORD,
        application_name: 'edgedb-etl',
      });
      await client.connect();
      try {
        await load(client, jobs, opts);
        log('ETL complete');
      } finally {
        await client.end();
      }
    });
  } catch (err) {
    if (!prepared) throw Error(`${err.message}\nNo PostgreSQL changes made. Build the selected inputs under ${root}. ` +
      'For a single published catalog, run node pg/etl.mjs --core-only --catalog stock251 --check. See pg/README.md.');
    throw err;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href)
  main().catch(err => { console.error('ETL FAILED:', err.message); process.exitCode = 1; });
