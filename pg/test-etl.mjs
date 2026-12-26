// Isolated SQLite/JSON fixtures and a COPY sink. No game or PostgreSQL process.
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createHash } from 'node:crypto';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import path from 'node:path';
import { Writable } from 'node:stream';
import { options, withInputs, load } from './etl.mjs';
import { predictionRows, readJson } from './etl-extras.mjs';

function fixture(t) {
  const root = mkdtempSync(path.join(import.meta.dirname, '.etl-fixture-'));
  t.after(() => {
    assert.equal(path.dirname(root), import.meta.dirname);
    assert.match(path.basename(root), /^\.etl-fixture-/);
    rmSync(root, { recursive: true, force: true });
  });
  for (const dir of ['.local/deep', '.local/structures', 'planning'])
    mkdirSync(path.join(root, dir), { recursive: true });
  return root;
}

function ledger(root, catalog) {
  const dir = path.join(root, '.local', 'deep');
  const file = path.join(dir, catalog + '-' + 'b'.repeat(64) + '.sqlite');
  writeFileSync(path.join(dir, catalog + '-' + 'a'.repeat(64) + '.sqlite'), 'stale ledger');
  const db = new DatabaseSync(file);
  db.exec(`CREATE TABLE result(sid,ordinal,k,status,kind,version,flags,imports,embedded,reason,sha);
    INSERT INTO result VALUES(1,0,'file','decoded','CR2W',195,1,1,5,'why','content-hash');
    CREATE TABLE links(sid,ordinal,pos,dst,byte,flags,className,path,owners);
    INSERT INTO links VALUES(1,0,0,'target',32,1,'class','path','owner-list');
    CREATE TABLE progress(sid,next,idx);
    INSERT INTO progress VALUES(1,1,'index-hash');`);
  db.close();
  return createHash('sha256').update(readFileSync(file)).digest('hex');
}

function catalog(root, id, overrides = {}) {
  const dir = path.join(root, '.local');
  const snapshot = 'c'.repeat(64);
  const info = {
    id, snapshot, kind: 'stock', build: id === 'stock251' ? '3.0.5832351' : '3.0.5813403',
    rows: 1, sources: 1, edges: 1, deep: { checked: 1, imports: 1, ledger: ledger(root, id) },
    ...overrides,
  };
  writeFileSync(path.join(dir, id + '.json'), JSON.stringify({ schema: 1, snapshot }));
  const file = path.join(dir, id + '-' + snapshot + '.sqlite');
  const db = new DatabaseSync(file);
  db.exec(`CREATE TABLE meta(k,v);
    CREATE TABLE names(k,name,origin);
    INSERT INTO names VALUES('file','line'||char(10)||'two','origin');
    CREATE TABLE providers(k,sid,ordinal,digest,storedSize,rawSize,segLo,segHi);
    INSERT INTO providers VALUES('file',1,0,'digest',111,222,0,1);
    CREATE TABLE inspections(sid,ordinal,k,status,kind,version,flags,imports);
    INSERT INTO inspections VALUES(1,0,'file','decoded','CR2W',195,1,1);
    CREATE TABLE sources(id,name,stamp,header,idx,size,total,distinctIds);
    INSERT INTO sources VALUES(1,'archive','stamp','header','idx',9223372036854775807,1,1);
    CREATE TABLE edges(src,dst,sid,ordinal,pos,label,verb,location);
    INSERT INTO edges VALUES('file','target',1,0,0,'h','imports','header');`);
  db.prepare("INSERT INTO meta VALUES('info',?)").run(JSON.stringify(info));
  db.close();
  return file;
}

function sink() {
  const queries = [];
  const copies = {};
  return {
    queries, copies,
    query(sql, args) {
      if (typeof sql === 'string') {
        queries.push([sql, args]);
        if (sql.startsWith('SELECT to_regclass')) return Promise.resolve({ rows: [{ target: null }] });
        return Promise.resolve({ rows: [] });
      }
      const table = sql.text.split(' ')[1];
      copies[table] ??= '';
      return new Writable({
        write(chunk, _, done) { copies[table] += chunk.toString(); done(); },
      });
    },
  };
}

async function importFixture(root, ...args) {
  const db = sink();
  await withInputs(root, options(args), (jobs, opts) => load(db, jobs, opts));
  return db;
}

async function rejectBeforeConnection(root, args, pattern) {
  await assert.rejects(withInputs(root, options(args), () => assert.fail('unexpected connection')), pattern);
}

test('one or both core catalogs, exact int64 and text escaping, no study reports needed', async t => {
  const root = fixture(t);
  catalog(root, 'stock251');
  const one = await importFixture(root, '--core-only', '--catalog', 'stock251');
  assert.match(one.queries[1][0], /pg_advisory_xact_lock/);
  assert.equal(one.copies.edb_names, 'stock251\tfile\tline\\ntwo\torigin\n');
  assert.match(one.copies.edb_sources, /9223372036854775807/);
  assert.equal(one.copies.edb_classifications, undefined);
  assert.equal(one.queries.at(-1)[0], 'COMMIT');
  catalog(root, 'stock25');
  const both = await importFixture(root, '--core-only');
  assert.deepEqual(both.copies.edb_edges.trim().split('\n').map(s => s.split('\t')[0]), ['stock251', 'stock25']);
  await rejectBeforeConnection(root, [], /classifications\.json/);
});

test('missing, empty, inventory-only, stale or inconsistent catalogs fail before writes', async t => {
  const args = ['--core-only', '--catalog', 'stock251'];
  const root = fixture(t);
  await rejectBeforeConnection(root, args, /stock251\.json/);
  const file = catalog(root, 'stock251', { deep: null });
  await rejectBeforeConnection(root, args, /deepen/);
  writeFileSync(file, '');
  await rejectBeforeConnection(root, args, /empty SQLite/);
  const stale = fixture(t);
  catalog(stale, 'stock251', { snapshot: '0'.repeat(64) });
  await rejectBeforeConnection(stale, args, /metadata/);
  const mismatched = fixture(t);
  catalog(mismatched, 'stock251', { build: '3.0.5813403' });
  await rejectBeforeConnection(mismatched, args, /Wrong game build/);
  const broken = fixture(t);
  catalog(broken, 'stock251', { edges: 2 });
  await rejectBeforeConnection(broken, args, /edges has 1 rows/);
});

test('deep selects the pinned file and preserves embedded, reason, sha and owners', async t => {
  const root = fixture(t);
  catalog(root, 'stock251');
  const one = await importFixture(root, '--deep', '--catalog', 'stock251');
  assert.match(one.copies.edb_deep_result, /\t5\twhy\tcontent-hash\n$/);
  assert.match(one.copies.edb_deep_links, /\towner-list\n$/);
  for (const [sql, args] of one.queries.filter(([q]) => q.startsWith('DELETE FROM'))) {
    assert.match(sql, /WHERE catalog=\$1/);
    assert.deepEqual(args, ['stock251']);
  }
  await rejectBeforeConnection(root, ['--deep'], /stock25\.json/);
  writeFileSync(path.join(root, '.local/deep/stock251-' + 'b'.repeat(64) + '.sqlite'), 'changed');
  await rejectBeforeConnection(root, ['--deep', '--catalog', 'stock251'], /No matching deep ledger/);
});

test('P8 imports real field names, rejects a mislabeled claim and keeps typed extras separate', async t => {
  const root = fixture(t);
  const pins = { catalog: 'stock251', snapshot: 'c'.repeat(64), generation: 'd'.repeat(64) };
  const doc = {
    ...pins,
    schema: 'edgedb.p8-exit.1', liveSessionId: 'session-a', allChecksPassed: true,
    counts: { totalPredictions: 2, runtimeClaimsMadeCount: 1 },
    predictions: [
      { id: 'p1', kind: 'probe', label: 'observed', runtimeClaimMade: true, sessionId: 'session-a' },
      { id: 'p2', kind: 'probe', label: 'unobserved', runtimeClaimMade: false, sessionId: null },
    ],
  };
  writeFileSync(path.join(root, 'planning/p8-exit.json'), JSON.stringify(doc));
  const db = await importFixture(root, '--p8');
  assert.match(db.copies.edb_p8_predictions, /observed\ttrue\tsession-a\t/);
  assert.match(db.copies.edb_p8_predictions, /unobserved\tfalse\t\\N\t/);
  await rejectBeforeConnection(root, ['--typed'], /p5-motion-index/);
  writeFileSync(path.join(root, 'planning/p5-motion-index.json'), JSON.stringify({
    ...pins,
    pairs: [{ set: 'one', setName: 'A', pair: 0, animation: 'walk',
      timeline: { duration: 1, events: [{ index: 0, type: 'contact' }] } }],
  }));
  await rejectBeforeConnection(root, ['--typed'], /p6-anim-join/);
  writeFileSync(path.join(root, 'planning/p6-anim-join.json'), JSON.stringify({
    ...pins,
    edges: [{ sceneKey: 'scene', animsetKey: 'one', sceneSid: 1, edgePos: 3 }],
  }));
  const typed = await importFixture(root, '--typed');
  assert.equal(typed.copies.edb_p8_predictions, db.copies.edb_p8_predictions);
  assert.equal(typed.copies.edb_p5_animsets, 'one\tA\t1\t1\t1\n');
  assert.match(typed.copies.edb_p5_events, /^0\t0\tcontact/);
  doc.predictions[0].label = 'unobserved';
  assert.throws(() => predictionRows(doc), /Invalid/);
  doc.predictions[0].label = 'observed';
  doc.predictions[0].sessionId = null;
  assert.throws(() => predictionRows(doc), /Invalid/);
});

test('empty, malformed or incomplete optional inputs fail before connecting', async t => {
  const root = fixture(t);
  await rejectBeforeConnection(root, ['--docs'], /No planning JSON/);
  writeFileSync(path.join(root, 'planning/bad.json'), '{');
  await rejectBeforeConnection(root, ['--docs'], /bad\.json/);
  writeFileSync(path.join(root, '.local/structures/empty.sqlite'), '');
  await rejectBeforeConnection(root, ['--structures'], /empty SQLite/);
  assert.throws(() => options(['--core-only', '--docs']), /one mode/);
  assert.throws(() => options(['--catalog', '../x']), /stock25/);
  assert.throws(() => options(['--core-onyl']), /Unknown option/);
});

test('partial structures manifest imports only missing tables without dropping existing ones', async t => {
  const root = fixture(t);
  writeFileSync(path.join(root, '.local/structures/partial.impact.stage.sqlite'), 'unfinished');
  writeFileSync(path.join(root, '.local/structures/stock251-' + 'a'.repeat(64) + '.sqlite'), '');
  const file = path.join(root, '.local/structures/study.sqlite');
  const lite = new DatabaseSync(file);
  lite.exec('CREATE TABLE existing(k); CREATE TABLE new_table(k); INSERT INTO new_table VALUES(19);');
  lite.close();
  const db = sink();
  const query = db.query;
  db.query = (sql, args) => {
    if (typeof sql === 'string' && sql.includes('FROM edb_struct_import'))
      return { rows: [{ table_name: 'existing', src_file: 'study.sqlite', bytes: readFileSync(file).length, present: true }] };
    if (typeof sql === 'string' && sql.startsWith('SELECT to_regclass')) return { rows: [{ target: null }] };
    return query(sql, args);
  };
  await withInputs(root, options(['--structures']), jobs => load(db, jobs));
  assert.equal(db.copies['"s_study"."new_table"'], '19\n');
  assert.equal(db.copies['"s_study"."existing"'], undefined);
  assert.ok(!db.queries.some(([sql]) => sql.includes('DROP TABLE')));
});

test('unexpected import failure rolls back the whole request', async () => {
  const db = sink();
  await assert.rejects(load(db, [
    client => client.query('DELETE FROM edb_documents'),
    () => { throw Error('row rejected'); },
  ]), /row rejected/);
  assert.equal(db.queries[0][0], 'BEGIN');
  assert.equal(db.queries.at(-1)[0], 'ROLLBACK');
  assert.ok(!db.queries.some(([sql]) => sql === 'COMMIT'));
});

test('--all selects both catalogs, deep and every study, rejects missing and conflicting inputs', async t => {
  const opts = options(['--all', '--check']);
  assert.deepEqual(opts.catalogs, ['stock251', 'stock25']);
  assert.deepEqual(opts.deep, opts.catalogs);
  for (const layer of ['all', 'classifications', 'p6', 'p7', 'docs', 'typed', 'structures', 'check'])
    assert.equal(opts[layer], true, layer);
  for (const args of [['--catalog', 'stock251'], ['--core-only'], ['--skip-p6'], ['--docs']])
    assert.throws(() => options(['--all', ...args]), /--all/);
  const root = fixture(t);
  catalog(root, 'stock251');
  await rejectBeforeConnection(root, ['--all'], /stock25\.json/);
  catalog(root, 'stock25');
  await rejectBeforeConnection(root, ['--all'], /classifications\.json/);
});

test('--all refuses an occupied destination before creating any tables and defers secondary indexes', async () => {
  const db = sink();
  const query = db.query;
  db.query = (sql, args) => sql.includes('pg_catalog.pg_tables')
    ? { rows: [{ schemaname: 'public', tablename: 'edb_names' }] } : query(sql, args);
  const jobs = [client => client.query('COPY fixture')];
  await assert.rejects(load(db, jobs, options(['--all'])), /fresh target/);
  assert.ok(!db.queries.some(([sql]) => /CREATE TABLE|COPY fixture/.test(sql)));
  assert.equal(db.queries.at(-1)[0], 'ROLLBACK');
  const fresh = sink();
  await load(fresh, jobs, options(['--all']));
  const statements = fresh.queries.map(([q]) => q);
  const firstIndex = statements.findIndex(q => q.includes('CREATE INDEX'));
  assert.ok(firstIndex > statements.indexOf('COPY fixture'));
  assert.equal(statements.at(-1), 'COMMIT');
});

test('--all streams both snapshots, both ledgers, all study projections and the document store in one transaction', async t => {
  const root = fixture(t);
  catalog(root, 'stock251');
  catalog(root, 'stock25');
  // P6 and P7 use the same projection names in SQLite and PostgreSQL.
  const schema = readFileSync(path.join(import.meta.dirname, 'schema.sql'), 'utf8');
  const tables = [...schema.matchAll(/CREATE TABLE IF NOT EXISTS (edb_(?:scene|quest|world)\w*) \(([^)]+)\)/g)];
  assert.equal(tables.length, 14);
  for (const [file, prefix] of [['p6/scenes', 'scene'], ['p6/quests', 'quest'], ['p7/world', 'world']]) {
    const target = path.join(root, '.local', file + '.sqlite');
    mkdirSync(path.dirname(target), { recursive: true });
    const db = new DatabaseSync(target);
    for (const [, table, columns] of tables) {
      if (!table.startsWith('edb_' + prefix)) continue;
      const name = table.replace(/^edb_(?:scene_|quest_|world_)?/, '');
      const values = columns.split(',').map(() => 1).join(',');
      db.exec(`CREATE TABLE ${name} (${columns}); INSERT INTO ${name} VALUES (${values});`);
    }
    db.close();
  }
  const study = new DatabaseSync(path.join(root, '.local/structures/small.sqlite'));
  study.exec('CREATE TABLE entries (ref TEXT); INSERT INTO entries VALUES (1)');
  study.close();
  const pins = { catalog: 'stock251', snapshot: 'c'.repeat(64), generation: 'd'.repeat(64) };
  const writeReport = (file, data) =>
    writeFileSync(path.join(root, 'planning', file + '.json'), JSON.stringify({ ...pins, ...data }));
  writeReport('classifications', { resources: [{ key: 'file' }], records: [{ key: 'record' }] });
  writeReport('p5-motion-index', { pairs: [{ set: 'one', pair: 0, timeline: { events: [{ index: 0 }] } }] });
  writeReport('p6-anim-join', { edges: [{ sceneKey: 'scene', animsetKey: 'one' }] });
  writeReport('p8-exit', {
    schema: 'edgedb.p8-exit.1', allChecksPassed: true,
    counts: { totalPredictions: 1, runtimeClaimsMadeCount: 0 },
    predictions: [{ id: 'one', kind: 'probe', label: 'unobserved', runtimeClaimMade: false, sessionId: null }],
  });
  const db = await importFixture(root, '--all');
  for (const name of ['edb_edges', 'edb_deep_result', 'edb_deep_links'])
    assert.deepEqual(db.copies[name].trim().split('\n').map(line => line.split('\t')[0]), ['stock251', 'stock25']);
  for (const name of [...tables.map(t => t[1]), 'edb_classifications', 'edb_p5_events',
    'edb_anim_join_edges', 'edb_p8_predictions', '"s_small"."entries"']) assert.ok(db.copies[name], name);
  assert.equal(db.queries.filter(([sql]) => sql.startsWith('INSERT INTO edb_documents')).length, 4);
  assert.equal(db.queries.filter(([sql]) => sql === 'COMMIT').length, 1);
  writeReport('classifications', { generation: 'f'.repeat(64), resources: [{ key: 'file' }], records: [{ key: 'record' }] });
  await rejectBeforeConnection(root, ['--all'], /Mismatched classifications/);
});

test('structures preserve binary, empty blobs, NULL, integer and real columns', async t => {
  const root = fixture(t);
  const lite = new DatabaseSync(path.join(root, '.local/structures/raw.sqlite'));
  lite.exec(`CREATE TABLE data (bytes BLOB, num INTEGER, x REAL, label TEXT);
    INSERT INTO data VALUES (x'00095cff', 9223372036854775807, 0.125, '001');
    INSERT INTO data VALUES (x'', NULL, NULL, NULL);
    INSERT INTO data VALUES (NULL, NULL, NULL, NULL);
    CREATE TABLE route (n INTEGER, condition INTEGER, unequip INTEGER, optional INTEGER);
    INSERT INTO route VALUES (42, '["269265175986"]', '[]', NULL);`);
  lite.close();
  const db = await importFixture(root, '--structures');
  assert.ok(db.queries.some(([sql]) => sql.includes('"bytes" bytea,"num" bigint,"x" double precision,"label" text')));
  assert.ok(db.queries.some(([sql]) => sql.includes('"n" bigint,"condition" text,"unequip" text,"optional" bigint')));
  assert.equal(db.copies['"s_raw"."data"'],
    '\\\\x00095cff\t9223372036854775807\t0.125\t001\n\\\\x\t\\N\t\\N\t\\N\n\\N\t\\N\t\\N\t\\N\n');
  writeFileSync(path.join(root, '.local/structures/5df5819d18a742a99a26dd2c883c9f56.impact.stage.sqlite'), 'partial');
  await rejectBeforeConnection(root, ['--structures'], /Unrecognized retained/);
});

test('document and reserialized evidence preserve unquoted large integers and quoted non-finite labels', async t => {
  const root = fixture(t);
  const raw = '{"id":18446744073709551615,"value":"+Infinity"}';
  const file = path.join(root, 'planning/records.json');
  writeFileSync(file, raw);
  assert.equal(JSON.stringify(readJson(file, true)), raw);
  const db = await importFixture(root, '--docs');
  const [, args] = db.queries.find(([sql]) => sql.startsWith('INSERT INTO edb_documents'));
  assert.deepEqual(args, ['records', 'planning/records.json', Buffer.byteLength(raw), raw]);
});
