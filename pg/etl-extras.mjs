// Additional import layers. Each job prepares its inputs before any PostgreSQL writes.
import { createHash } from 'node:crypto';
import { createReadStream, readFileSync, readdirSync, statSync } from 'node:fs';
import path from 'node:path';
import { pipeline } from 'node:stream/promises';

const timer = Date.now();
export const log = m => console.log(`[${((Date.now() - timer) / 1000).toFixed(1)}s] ${m}`);

export function readJson(file, preserveIntegers = false) {
  try {
    const raw = readFileSync(file, 'utf8');
    if (!preserveIntegers) return JSON.parse(raw);
    return JSON.parse(raw, (_, v, context) =>
      Number.isInteger(v) && !Number.isSafeInteger(v) && /^-?\d+$/.test(context.source)
        ? JSON.rawJSON(context.source) : v);
  } catch (err) {
    throw Error(`Cannot read ${file} (${err.message})`);
  }
}

function csvField(v) {
  if (v === null || v === undefined) return '\\N';
  // COPY text unescapes one backslash before bytea parses its hex literal.
  if (v instanceof Uint8Array) return '\\\\x' + Buffer.from(v.buffer, v.byteOffset, v.byteLength).toString('hex');
  const s = String(v);
  return /[\\\t\n\r]/.test(s)
    ? s.replace(/\\/g, '\\\\').replace(/\t/g, '\\t').replace(/\n/g, '\\n').replace(/\r/g, '\\r')
    : s;
}

// COPY text preserves integer precision, tabs and backslashes. A failed source
// iterator must abort COPY too, or a ROLLBACK can wait behind an open stream.
export async function copyRowsStream(client, target, columns, rows) {
  const batch = Number(process.env.EDGEDB_ETL_BATCH ?? 2000);
  const { from: copyFrom } = await import('pg-copy-streams');
  const stream = client.query(copyFrom(`COPY ${target} (${columns.join(',')}) FROM STDIN`));
  let n = 0;
  function* chunks() {
    let buffer = '';
    for (const values of rows) {
      buffer += values.map(csvField).join('\t') + '\n';
      ++n;
      if (n % 500000 === 0) log('Streaming ' + target + ': ' + n.toLocaleString() + ' rows');
      if (n % batch === 0 || buffer.length >= (1 << 20)) {
        yield buffer;
        buffer = '';
      }
    }
    if (buffer) yield buffer;
  }
  await pipeline(chunks(), stream);
  if (stream.rowCount !== undefined && stream.rowCount !== n)
    throw Error(`${target}: PostgreSQL accepted ${stream.rowCount} of ${n} rows`);
  return n;
}

export const deepTables = [
  ['result', 'edb_deep_result', 'sid,ordinal,k,status,kind,version,flags,imports,embedded,reason,sha'],
  ['links', 'edb_deep_links', 'sid,ordinal,pos,dst,byte,flags,className,path,owners',
    'sid,ordinal,pos,dst,byte,flags,class_name,path,owners'],
  ['progress', 'edb_deep_progress', 'sid,next,idx'],
];

async function sha256(file) {
  const hash = createHash('sha256');
  for await (const chunk of createReadStream(file, { highWaterMark: 4 * 1024 * 1024 })) hash.update(chunk);
  return hash.digest('hex');
}

// Python names a ledger by its input identity, then pins the digest of the
// finished SQLite file in the published catalog. These are different hashes.
export async function deepFile(local, catalog, digest) {
  if (!/^[0-9a-f]{64}$/.test(digest)) throw Error(`Missing deep ledger digest for ${catalog}`);
  const dir = path.join(local, 'deep');
  const names = readdirSync(dir).filter(name => name.startsWith(catalog + '-') &&
    /^[0-9a-f]{64}\.sqlite$/.test(name.slice(catalog.length + 1)));
  for (const name of names) {
    const file = path.join(dir, name);
    if (await sha256(file) === digest) return file;
  }
  throw Error(`No matching deep ledger for ${catalog} in ${dir} (SHA-256 ${digest}).`);
}

export function documentJob(plan) {
  const files = readdirSync(plan).filter(f => f.endsWith('.json')).sort();
  if (!files.length) throw Error(`No planning JSON found in ${plan}`);
  log(`checking ${files.length} planning documents`);
  for (const file of files) readJson(path.join(plan, file));
  return async client => {
    await client.query('DELETE FROM edb_documents');
    for (const file of files) {
      const raw = readFileSync(path.join(plan, file), 'utf8');
      try {
        await client.query(
          'INSERT INTO edb_documents (doc,path,bytes,content) VALUES ($1,$2,$3,$4)',
          [path.basename(file, '.json'), path.posix.join('planning', file), Buffer.byteLength(raw), raw]);
      } catch (err) {
        throw Error(`${file}: ${err.message}`);
      }
    }
    log(`documents: ${files.length} loaded`);
  };
}

export function predictionRows(doc) {
  const rows = doc?.predictions;
  const labels = new Set(['observed', 'contradicted', 'unobserved', 'dropped', 'unmapped']);
  if (doc?.schema !== 'edgedb.p8-exit.1' || doc.allChecksPassed !== true ||
      !doc.catalog || !/^[a-f0-9]{64}$/.test(doc.snapshot) || !/^[a-f0-9]{64}$/.test(doc.generation) ||
      !Array.isArray(rows) || !rows.length || rows.length !== doc.counts?.totalPredictions ||
      rows.filter(p => p.runtimeClaimMade).length !== doc.counts.runtimeClaimsMadeCount)
    throw Error('p8-exit.json failed schema, check status or count validation.');
  const ids = new Set();
  return rows.map(p => {
    const claimed = p.label === 'observed' || p.label === 'contradicted';
    if (!p.id || !p.kind || ids.has(p.id) || !labels.has(p.label) || p.runtimeClaimMade !== claimed ||
        !(p.sessionId === null || (typeof p.sessionId === 'string' && p.sessionId)) ||
        (claimed && (!p.sessionId || p.sessionId !== doc.liveSessionId)))
      throw Error(`Invalid or duplicate prediction in p8-exit.json: ${p.id}`);
    ids.add(p.id);
    return [p.id, p.kind, p.label, p.runtimeClaimMade, p.sessionId, JSON.stringify(p)];
  });
}

export function typedJob(plan, { p8Only = false, classifications } = {}) {
  const p8 = readJson(path.join(plan, 'p8-exit.json'), true);
  if (classifications && ['catalog', 'snapshot', 'generation'].some(k => p8[k] !== classifications[k]))
    throw Error('Mismatched classifications and P8 study inputs.');
  const imports = [['edb_p8_predictions', 'id,kind,label,runtime_claim,session,prediction', predictionRows(p8)]];
  if (!p8Only) {
    const mot = readJson(path.join(plan, 'p5-motion-index.json'));
    const join = readJson(path.join(plan, 'p6-anim-join.json'));
    if (!Array.isArray(mot.pairs) || !mot.pairs.length || !Array.isArray(join.edges) || !join.edges.length ||
        ![mot, join].every(doc => doc.snapshot === p8.snapshot && doc.generation === p8.generation && doc.catalog === p8.catalog))
      throw Error('Missing rows or mismatched P5, P6 and P8 inputs.');
    const sets = new Map();
    const pairs = [];
    const events = [];
    const edgeCounts = new Map();
    const edges = join.edges.map(e => {
      if (!e.sceneKey || !e.animsetKey) throw Error('Invalid p6-anim-join.json edge');
      edgeCounts.set(e.animsetKey, (edgeCounts.get(e.animsetKey) ?? 0) + 1);
      return [e.sceneKey, e.scenePath, e.sceneSid, e.sceneOrdinal, e.edgePos, e.edgeLabel,
        e.callerCount, e.animsetKey, e.animsetName, e.pairCount, e.eventCount];
    });
    for (const p of mot.pairs) {
      if (!p.set || p.pair == null || !Array.isArray(p.timeline?.events))
        throw Error('Invalid p5-motion-index.json pair');
      if (!sets.has(p.set)) sets.set(p.set, [p.set, p.setName, 0, 0, edgeCounts.get(p.set) ?? 0]);
      const set = sets.get(p.set);
      set[2]++;
      set[3] += p.timeline.events.length;
      pairs.push([p.set, p.pair, p.animation, p.timeline.duration, p.timeline.events.length]);
      for (const ev of p.timeline.events)
        events.push([p.pair, ev.index, ev.type, ev.name, ev.startFrame, ev.durationFrames, ev.chunk, ev.offset]);
    }
    imports.push(
      ['edb_p5_animsets', 'set_key,set_name,pair_count,event_count,scene_edge_count', sets.values()],
      ['edb_p5_pairs', 'set_key,pair,animation,duration,event_count', pairs],
      ['edb_p5_events', 'pair,idx,type,name,start_frame,duration_frames,chunk,offset_text', events],
      ['edb_anim_join_edges', 'scene_key,scene_path,scene_sid,scene_ordinal,edge_pos,edge_label,caller_count,animset_key,animset_name,pair_count,event_count', edges]);
  }
  return async client => {
    for (const [table, columns, rows] of imports) {
      await client.query(`DELETE FROM ${table}`);
      const n = await copyRowsStream(client, table, columns.split(','), rows);
      log(`${table}: ${n} rows`);
    }
  };
}

function identifier(name) {
  if (!name || Buffer.byteLength(name) > 63) throw Error(`Unsupported PostgreSQL identifier: ${name}`);
  return '"' + name.replaceAll('"', '""') + '"';
}

function structureSchema(file) {
  const base = path.basename(file, '.sqlite');
  const schema = 's_' + base.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
  if (schema.length <= 63) return schema;
  let h = 7;
  for (const ch of base) h = (h * 31 + ch.charCodeAt(0)) | 0;
  return schema.slice(0, 54) + '_' + Math.abs(h).toString(36).padStart(7, '0');
}

function sampleType(db, table, col, type) {
  switch (type.toUpperCase()) {
    case 'BLOB': return 'bytea';
    case 'TEXT': return 'text';
    case 'REAL': return 'double precision';
  }
  // In SQLite an INTEGER declaration is only an affinity. The equipment
  // route's condition and unequip columns, for example, hold JSON arrays.
  // For declared integers, bound the read even if the entire column is
  // NULL. Only columns without a recognized type need a non-NULL search.
  const integer = /^(INT|INTEGER)$/i.test(type);
  const filter = integer ? '' : `WHERE ${col} IS NOT NULL`;
  const stmt = db.prepare(`SELECT typeof(${col}) AS t FROM ${table} ${filter} LIMIT 100`);
  const rows = stmt.all().filter(r => r.t !== 'null');
  if (!rows.length) return integer ? 'bigint' : 'text';
  if (rows.every(r => r.t === 'blob')) return 'bytea';
  if (rows.every(r => r.t === 'integer')) return 'bigint';
  if (rows.every(r => r.t === 'real')) return 'double precision';
  return 'text';
}

async function structureTable(client, schema, db, table, columns, types) {
  const target = identifier(schema) + '.' + identifier(table);
  const stmt = db.prepare(`SELECT ${columns.join(',')} FROM ${identifier(table)}`);
  stmt.setReadBigInts(true);
  stmt.setReturnArrays(true);
  // A mixed column can look numeric in the sample. Retry with text without
  // discarding the transaction or materializing the entire table in memory.
  for (const asText of [false, true]) {
    const defs = columns.map((col, i) => col + ' ' + (asText && types[i] !== 'bytea' ? 'text' : types[i]));
    await client.query('SAVEPOINT import_table');
    try {
      await client.query(`CREATE TABLE ${target} (${defs.join(',')})`);
      const n = await copyRowsStream(client, target, columns, stmt.iterate());
      await client.query('RELEASE SAVEPOINT import_table');
      return n;
    } catch (err) {
      if (asText || !['22P02', '22003'].includes(err.code)) throw err;
      await client.query('ROLLBACK TO SAVEPOINT import_table');
      await client.query('RELEASE SAVEPOINT import_table');
      log(`Retrying ${target} with text columns`);
    }
  }
}

// The historical handoff retained this one unique impact extract after the
// redundant stages were removed. No in-progress writer output is accepted.
const RETAINED = '5df5819d18a742a99a26dd2c883c9f56.impact.stage.sqlite';
const RETAINED_SHA = '61e0f07576beea5809896cff86d01536c68f4b6a4d6ea1d3e17833c3bae47ea0';

export async function structureJob(local, open) {
  const dir = path.join(local, 'structures');
  const files = readdirSync(dir).filter(file => {
    if (file === RETAINED) return true;
    if (!file.endsWith('.sqlite')) return false;
    // Writers publish by renaming *.stage.sqlite. A stock snapshot belongs in
    // .local/, and a misplaced catalog must never be treated as a study schema.
    if (file.endsWith('.stage.sqlite') || /^stock251?-[a-f0-9]{64}\.sqlite$/.test(file)) {
      log('Skipping non-study file in structures: ' + file);
      return false;
    }
    return true;
  }).sort();
  log('Structure databases selected: ' + files.length);
  if (!files.length) throw Error(`No SQLite structures found in ${dir}`);
  if (files.includes(RETAINED) && await sha256(path.join(dir, RETAINED)) !== RETAINED_SHA)
    throw Error(`Unrecognized retained study: ${RETAINED}`);
  const schemas = new Set();
  const sources = files.map(file => {
    const schema = structureSchema(file);
    if (schemas.has(schema)) throw Error(`Duplicate structure schema ${schema}`);
    schemas.add(schema);
    const full = path.join(dir, file);
    const db = open(full, file === RETAINED);
    const tables = db.prepare(
      "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").all();
    if (!tables.length) throw Error(`No tables found in ${full}`);
    for (const table of tables) {
      const info = db.prepare(`PRAGMA table_info(${identifier(table.name)})`).all();
      table.columns = info.map(c => identifier(c.name));
      table.types = info.map((c, i) => sampleType(db, identifier(table.name), table.columns[i], c.type));
      if (!table.columns.length) throw Error(`Missing columns in ${file}: ${table.name}`);
    }
    return { db, file, schema, tables, bytes: statSync(full).size };
  });
  return async client => {
    for (const { db, file, schema, tables, bytes } of sources) {
      const result = await client.query(
        `SELECT table_name, src_file, bytes,
                to_regclass(format('%I.%I',schema_name,table_name)) IS NOT NULL AS present
           FROM edb_struct_import WHERE schema_name=$1`, [schema]);
      const done = new Set();
      for (const r of result.rows) {
        if (!r.present || r.src_file !== file || Number(r.bytes) !== bytes || !tables.some(t => t.name === r.table_name))
          throw Error(`Inconsistent structure manifest for ${schema}.${r.table_name}. Review the source and target before retrying.`);
        done.add(r.table_name);
      }
      await client.query(`CREATE SCHEMA IF NOT EXISTS ${identifier(schema)}`);
      for (const { name, columns, types } of tables) {
        if (done.has(name)) continue;
        const n = await structureTable(client, schema, db, name, columns, types);
        await client.query(
          'INSERT INTO edb_struct_import (schema_name,table_name,src_file,rows,bytes) VALUES ($1,$2,$3,$4,$5)',
          [schema, name, file, n, bytes]);
        log(`${schema}.${name}: ${n} rows`);
      }
    }
    for (const [table, index] of [['s_p4_dictionary.label', 'edb_idx_p4dict_label_k'],
      ['s_selection_equipment.definition', 'edb_idx_seldef_k']]) {
      if ((await client.query('SELECT to_regclass($1) AS target', [table])).rows[0].target)
        await client.query(`CREATE INDEX IF NOT EXISTS ${index} ON ${table} (k)`);
    }
  };
}
