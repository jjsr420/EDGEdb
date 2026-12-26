// Read-only smoke checks for one or both loaded stock catalogs. No fixed game IDs.
import assert from 'node:assert/strict';

const base = `http://127.0.0.1:${process.env.EDGEDB_API_PORT ?? 8787}`;
async function get(path, params = {}) {
  const url = new URL(path, base);
  url.search = new URLSearchParams(params);
  const res = await fetch(url, { signal: AbortSignal.timeout(120000) });
  assert.equal(res.status, 200, `${path} returned HTTP ${res.status}`);
  return res.json();
}

const health = await get('/health');
assert.equal(health.ok, true);
const { catalogs } = await get('/api/catalogs');
assert.ok(catalogs.length, 'No catalogs loaded');
assert.equal(catalogs.length, health.catalogs);
const { stats } = await get('/api/stats');
assert.equal((await get('/api/providers', { limit: 1 })).catalog,
  catalogs.some(c => c.catalog === 'stock251') ? 'stock251' : catalogs[0].catalog);

for (const { catalog, snapshot, edge_count } of catalogs) {
  assert.match(snapshot, /^[a-f0-9]{64}$/);
  const rows = table => stats.find(s => s.catalog === catalog && s.table === table)?.rows ?? 0;
  assert.ok(rows('providers') > 0 && rows('edges') > 0, `${catalog} missing core data`);
  assert.equal(rows('edges'), Number(edge_count));
  assert.equal(rows('providers'), rows('inspections'));

  // Pick a source with a stored import, then check the same occurrence in reverse.
  const { inspections } = await get('/api/inspections', { catalog, status: 'decoded', limit: 500 });
  const source = inspections.find(row => Number(row.imports) > 0)?.k;
  assert.ok(source, 'No decoded resource with imports in the sample');
  const { providers } = await get('/api/providers', { catalog, key: source });
  assert.ok(providers.length && providers.every(row => row.k === source));
  const { edges } = await get('/api/edges', { catalog, src: source, limit: 1 });
  assert.equal(edges[0]?.src, source);
  const same = await get('/api/edges', { catalog, src: source, dst: edges[0].dst, limit: 1 });
  assert.equal(same.edges[0]?.dst, edges[0].dst);
  const detail = await get('/api/key/' + encodeURIComponent(source), { catalog });
  assert.equal(detail.catalog, catalog);
  for (const name of ['providers', 'inspections', 'edges_out'])
    assert.ok(detail.sections.find(s => s.section === name)?.rows.length, `Missing ${name} section`);

  const { names } = await get('/api/names', { catalog, limit: 10 });
  const word = names.flatMap(row => row.name?.match(/[a-z0-9]{2,}/gi) ?? [])
    .sort((a, b) => b.length - a.length)[0]?.toLowerCase();
  const search = await get('/api/search', { catalog, q: word ?? source, per: 3 });
  assert.equal(search.catalog, catalog);
  for (const section of search.sections)
    assert.equal(section.error, undefined, `${section.section} search failed: ${section.error}`);
  const hits = search.sections.find(s => s.section === 'names');
  assert.ok(hits, 'Missing names section');
  if (word) assert.ok(hits.rows.some(row => row.name.toLowerCase().includes(word)), 'No expected name match');
  console.log(`PASS ${catalog}: ${rows('providers')} providers, ${rows('edges')} links, key and search`);
}
console.log('ALL PASS');
