// "Everything" import phases for the EDGEdb PostgreSQL load: document store,
// typed extras (P5/P5xP6/P8), the deep study, and a generic structures importer.
// Imported by etl.mjs.
import { DatabaseSync } from 'node:sqlite';
import { readFileSync, readdirSync, statSync, existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const PLAN = path.join(ROOT, 'planning');
const LOCAL = path.join(ROOT, '.local');

const timer = Date.now();
export const log = (m) => console.log(`[${((Date.now() - timer) / 1000).toFixed(1)}s] ${m}`);

export function csvField(v) {
  if (v === null || v === undefined) return '\\N';
  let s = String(v);
  if (/[\\\t\n\r]/.test(s)) {
    s = s.replace(/\\/g, '\\\\').replace(/\t/g, '\\t').replace(/\n/g, '\\n').replace(/\r/g, '\\r');
  }
  return s;
}

// Batched multi-row INSERT fallback when no COPY stream is available.
export async function batchInsert(client, insertSql, rows, size = 1000) {
  for (let i = 0; i < rows.length; i += size) {
    const chunk = rows.slice(i, i + size);
    const values = [];
    const params = [];
    for (const r of chunk) {
      const base = params.length;
      values.push(`(${r.map((_, j) => `$${base + j + 1}`).join(',')})`);
      params.push(...r);
    }
    await client.query(`${insertSql} VALUES ${values.join(',')}`, params);
  }
}

const IDENT_SAFE = /^[a-z_][a-z0-9_]*$/;

function sampleType(lite, table, col) {
  const stmt = lite.prepare(`SELECT "${col}" AS v FROM "${table}" WHERE "${col}" IS NOT NULL LIMIT 100`);
  if (typeof stmt.setReadBigInts === 'function') stmt.setReadBigInts(true);
  const rows = stmt.all();
  if (!rows.length) return 'text';
  const vals = rows.map((r) => r.v);
  if (vals.every((v) => typeof v === 'bigint'
      || (typeof v === 'number' && Number.isInteger(v) && Number.isSafeInteger(v)))) return 'bigint';
  if (vals.every((v) => typeof v === 'number')) return 'double precision';
  return 'text';
}

// Read all rows of a table with int64 values kept exact (BigInt -> text), so node:sqlite
// never throws 'Value is too large to be represented as a JavaScript number'.
function* normalizedRows(lite, table, cols) {
  const stmt = lite.prepare(`SELECT * FROM "${table}"`);
  if (typeof stmt.setReadBigInts === 'function') stmt.setReadBigInts(true);
  for (const row of stmt.iterate()) {
    yield cols.map((c) => {
      const v = row[c.name];
      return typeof v === 'bigint' ? v.toString() : (v ?? null);
    });
  }
}

export async function copyRowsStream(client, target, columns, rowIterator, label) {
  const { from: copyFrom } = await import('pg-copy-streams');
  const stream = client.query(copyFrom(`COPY ${target} (${columns.join(',')}) FROM STDIN`));
  const finish = new Promise((resolve, reject) => {
    stream.on('finish', resolve);
    stream.on('error', reject);
  });
  let buffer = '';
  let done = 0;
  // Flush by size (1 MB) as well as by row count: tables with very wide rows would
  // otherwise build a buffer past V8's max string length ('Invalid string length').
  for (const vals of rowIterator) {
    buffer += vals.map(csvField).join('\t') + '\n';
    done++;
    if (done % 2000 === 0 || buffer.length >= (1 << 20)) {
      await new Promise((r) => stream.write(buffer, () => r()));
      buffer = '';
    }
  }
  if (buffer) await new Promise((r) => stream.write(buffer, () => r()));
  stream.end();
  await finish;
  if (label) log(label);
  return done;
}

export async function importDocuments(client) {
  await client.query('DELETE FROM edb_documents');
  const files = readdirSync(PLAN).filter((f) => f.endsWith('.json')).sort();
  log(`documents: ${files.length} planning JSON files`);
  let n = 0;
  for (const f of files) {
    const full = path.join(PLAN, f);
    const bytes = statSync(full).size;
    const raw = readFileSync(full, 'utf8');
    const doc = f.replace(/\.json$/, '');
    await client.query(
      'INSERT INTO edb_documents (doc, path, bytes, content) VALUES ($1,$2,$3,$4)',
      [doc, path.relative(ROOT, full), bytes, raw],
    );
    if (++n % 20 === 0) log(`documents: ${n}/${files.length}`);
  }
  log(`documents: ${files.length} loaded`);
}

export async function importTypedExtras(client) {
  await client.query('DELETE FROM edb_p5_animsets');
  await client.query('DELETE FROM edb_p5_pairs');
  await client.query('DELETE FROM edb_p5_events');
  await client.query('DELETE FROM edb_anim_join_edges');
  await client.query('DELETE FROM edb_p8_predictions');
  const mot = JSON.parse(readFileSync(path.join(PLAN, 'p5-motion-index.json'), 'utf8'));
  const pairsBySet = new Map();
  for (const p of mot['pairs']) {
    if (!pairsBySet.has(p['set'])) pairsBySet.set(p['set'], []);
    pairsBySet.get(p['set']).push(p);
  }
  let evTotal = 0;
  const pairRows = [];
  const eventRows = [];
  const setRows = [];
  for (const [ss, plist] of pairsBySet) {
    let sEvents = 0;
    for (const p of plist) {
      const evs = (p.timeline && p.timeline.events) || [];
      sEvents += evs.length;
      pairRows.push([ss, p.pair, p.animation ?? null, p.timeline?.duration ?? null, evs.length]);
      for (const ev of evs) {
        eventRows.push([p.pair, ev.index ?? null, ev.type ?? null, ev.name ?? null,
          ev.startFrame ?? null, ev.durationFrames ?? null, ev.chunk ?? null,
          ev.offset != null ? String(ev.offset) : null]);
      }
    }
    setRows.push([ss, plist[0]?.setName ?? null, plist.length, sEvents,
      Math.max(...plist.map((p) => p.sceneEdgeCount ?? 0))]);
  }
  await copyRowsStream(client, 'edb_p5_animsets',
    ['"set_key"', '"set_name"', '"pair_count"', '"event_count"', '"scene_edge_count"'], setRows);
  await copyRowsStream(client, 'edb_p5_pairs',
    ['"set_key"', '"pair"', '"animation"', '"duration"', '"event_count"'], pairRows);
  await copyRowsStream(client, 'edb_p5_events',
    ['"pair"', '"idx"', '"type"', '"name"', '"start_frame"', '"duration_frames"', '"chunk"', '"offset_text"'], eventRows);
  evTotal = eventRows.length;
  log(`p5: ${pairsBySet.size} animsets, ${pairRows.length.toLocaleString()} pairs, ${evTotal.toLocaleString()} events`);

  const join = JSON.parse(readFileSync(path.join(PLAN, 'p6-anim-join.json'), 'utf8'));
  const edgeRows = (join['edges'] ?? []).map((e) => [
    e.sceneKey, e.scenePath, e.sceneSid, e.sceneOrdinal, e.edgePos, e.edgeLabel,
    e.callerCount, e.animsetKey, e.animsetName, e.pairCount, e.eventCount,
  ]);
  await copyRowsStream(client, 'edb_anim_join_edges',
    ['"scene_key"', '"scene_path"', '"scene_sid"', '"scene_ordinal"', '"edge_pos"', '"edge_label"',
     '"caller_count"', '"animset_key"', '"animset_name"', '"pair_count"', '"event_count"'], edgeRows);
  log(`anim join: ${edgeRows.length.toLocaleString()} edges`);

  const p8 = JSON.parse(readFileSync(path.join(PLAN, 'p8-exit.json'), 'utf8'));
  const predRows = (p8['predictions'] ?? []).map((pr) => [
    pr.id, pr.kind ?? null, pr.label ?? null, pr.runtimeClaim === true, pr.session ?? null, JSON.stringify(pr),
  ]);
  await copyRowsStream(client, 'edb_p8_predictions',
    ['"id"', '"kind"', '"label"', '"runtime_claim"', '"session"', '"prediction"'], predRows);
  log(`p8: ${predRows.length} predictions`);
}

const DEEP_SUFFIX = {
  stock25: '03af6e11ad8e8023581e0defee748d0c640be9e7e445bf52fd0679012bb0a22a',
  stock251: '14ff471600c33ff52a1e7aede655c271960f88be73a7e41c71566fb8856f7cdf',
};

export async function importDeep(client) {
  await client.query('DELETE FROM edb_deep_result');
  await client.query('DELETE FROM edb_deep_links');
  await client.query('DELETE FROM edb_deep_progress');
  for (const catalog of ['stock25', 'stock251']) {
    const deepFile = path.join(LOCAL, 'deep', `${catalog}-${DEEP_SUFFIX[catalog]}.sqlite`);
    if (!existsSync(deepFile)) { log(`deep: no sqlite for ${catalog}, skipped`); continue; }
    const lite = new DatabaseSync(deepFile, { readOnly: true });
    await copyRowsStream(client, 'edb_deep_result',
      ['catalog', 'sid', 'ordinal', 'k', 'status', 'kind', 'version', 'flags', 'imports', 'embedded', 'reason', 'sha'],
      (function* () {
        for (const row of lite.prepare('SELECT sid, ordinal, k, status, kind, version, flags, imports FROM result').iterate())
          yield [catalog, row.sid, row.ordinal, row.k, row.status, row.kind, row.version, row.flags, row.imports, row.embedded, row.reason, row.sha];
      })());
    await copyRowsStream(client, 'edb_deep_links',
      ['catalog', 'sid', 'ordinal', 'pos', 'dst', 'byte', 'flags', 'class_name', 'path', 'owners'],
      (function* () {
        for (const row of lite.prepare('SELECT sid, ordinal, pos, dst, byte, flags, className, path FROM links').iterate())
          yield [catalog, row.sid, row.ordinal, row.pos, row.dst, row.byte, row.flags, row.className, row.path, row.owners];
      })());
    await copyRowsStream(client, 'edb_deep_progress',
      ['catalog', 'sid', 'next', 'idx'],
      (function* () {
        for (const row of lite.prepare('SELECT sid, next, idx FROM progress').iterate())
          yield [catalog, row.sid, row.next, row.idx];
      })());
    lite.close();
    log(`deep ${catalog} done`);
  }
}

export async function importStructures(client) {
  const dir = path.join(LOCAL, 'structures');
  const files = readdirSync(dir).filter((f) => f.endsWith('.sqlite')).sort();
  log(`structures: ${files.length} sqlite files`);
  for (const f of files) {
    const base = f.replace(/\.sqlite$/, '');
    let schema = 's_' + base.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '');
    if (!IDENT_SAFE.test(schema)) {
      let h = 7;
      for (const ch of base) h = (h * 31 + ch.charCodeAt(0)) | 0;
      schema = 's_import_' + Math.abs(h);
    }
    // PostgreSQL identifiers are limited to 63 bytes; a longer schema name would be
    // silently truncated on CREATE while the manifest kept the full name. Shorten
    // deterministically (filename hash suffix) so re-imports land on the same name.
    if (schema.length > 63) {
      let h = 7;
      for (const ch of base) h = (h * 31 + ch.charCodeAt(0)) | 0;
      schema = schema.slice(0, 54) + '_' + Math.abs(h).toString(36).padStart(7, '0');
    }
    const already = await client.query(
      'SELECT COUNT(*) n FROM edb_struct_import WHERE schema_name=$1', [schema]);
    if (Number(already.rows[0].n) > 0) { log(`structures.${schema}: already imported, skipping`); continue; }
    const full = path.join(dir, f);
    const srcBytes = statSync(full).size;
    const lite = new DatabaseSync(full, { readOnly: true });
    await client.query(`CREATE SCHEMA IF NOT EXISTS "${schema}"`);
    const tables = lite.prepare(
      "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").all();
    for (const { name: table } of tables) {
      const pragma = lite.prepare(`PRAGMA table_info("${table}")`).all();
      if (!pragma.length) continue;
      // Import ladder: inferred types + COPY, inferred types + batched, all-text + COPY,
      // all-text + batched. A mixed-type column (int in the sample, float later) downgrades
      // to text instead of failing the whole import.
      const attempts = [
        { text: false, copy: true },
        { text: false, copy: false },
        { text: true, copy: true },
        { text: true, copy: false },
      ];
      let n = 0;
      let done = false;
      let lastErr = null;
      for (const attempt of attempts) {
        const cols = pragma.map((c) => ({
          name: c.name,
          type: attempt.text ? 'text' : sampleType(lite, table, c.name),
        }));
        try {
          await client.query(`DROP TABLE IF EXISTS "${schema}"."${table}" CASCADE`);
          const colDefs = cols.map((c) => `"${c.name}" ${c.type}`).join(', ');
          await client.query(`CREATE TABLE "${schema}"."${table}" (${colDefs})`);
          if (attempt.copy) {
            n = await copyRowsStream(client, `"${schema}"."${table}"`,
              cols.map((c) => `"${c.name}"`), normalizedRows(lite, table, cols));
          } else {
            const rows = [...normalizedRows(lite, table, cols)];
            await batchInsert(client,
              `INSERT INTO "${schema}"."${table}" (${cols.map((c) => `"${c.name}"`).join(',')})`,
              rows, 500);
            n = rows.length;
          }
          done = true;
          break;
        } catch (err) {
          lastErr = err;
          log(`structures.${schema}.${table}: attempt text=${attempt.text} copy=${attempt.copy}`
            + ` failed (${String(err.message).split('\n')[0]}), descending ladder`);
        }
      }
      if (!done) {
        throw new Error(`structures.${schema}.${table}: all import attempts failed: ${lastErr}`);
      }
      await client.query(
        'INSERT INTO edb_struct_import (schema_name, table_name, src_file, rows, bytes) VALUES ($1,$2,$3,$4,$5)',
        [schema, table, f, n, srcBytes]);
      log(`structures.${schema}.${table}: ${n.toLocaleString()} rows`);
    }
    lite.close();
  }
  // Id->name indexes for the API's auto-resolution of raw record ids.
  await client.query('CREATE INDEX IF NOT EXISTS edb_idx_p4dict_label_k ON s_p4_dictionary.label (k)').catch(() => {});
  await client.query('CREATE INDEX IF NOT EXISTS edb_idx_seldef_k ON s_selection_equipment.definition (k)').catch(() => {});
  log('structures import complete');
}
