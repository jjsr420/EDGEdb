// EDGEdb API smoke test. Run while api.mjs is serving: node test-api.mjs
// Checks every route returns 200 with plausible payload shapes.
const BASE = `http://127.0.0.1:${process.env.EDGEDB_API_PORT ?? 8787}`;
let failures = 0;
async function check(name, path, validate, expectStatus = 200) {
  try {
    const r = await fetch(BASE + path);
    const body = await r.json();
    if (r.status !== expectStatus) throw new Error(`status ${r.status} (wanted ${expectStatus}): ${JSON.stringify(body).slice(0, 200)}`);
    if (validate) {
      const problem = validate(body);
      if (problem) throw new Error(`shape: ${problem}`);
    }
    console.log(`OK   ${name} ${path}`);
  } catch (err) {
    failures++;
    console.log(`FAIL ${name} ${path}: ${err.message}`);
  }
}

await check('health', '/health', (b) => (b.ok === true ? null : 'ok!=true'));
await check('catalogs', '/api/catalogs', (b) => (b.catalogs?.length >= 1 ? null : 'no catalogs'));
await check('stats', '/api/stats', (b) => (b.stats?.length >= 5 ? null : 'too few stats rows'));
await check('names-like', '/api/names?like=q305&limit=5', (b) => (b.names?.length >= 1 && b.total > 0 ? null : 'no names'));
await check('names-key', '/api/names?key=depot:10000071048653421945', (b) => (b.names?.length === 1 ? null : 'expected exactly 1'));
await check('classifications-list', '/api/classifications?limit=5', (b) => (b.classifications?.length === 5 && b.total >= 5 ? null : 'no classification rows'));
await check('classifications-review', '/api/classifications?review=explained&limit=5',
  (b) => (b.classifications?.length >= 1 && b.classifications.every((r) => r.review === 'explained') ? null : 'no explained rows'));
await check('classifications-closed-field', '/api/classifications?limit=5',
  (b) => (b.classifications?.length >= 1 && b.classifications.every((r) => typeof r.closed === 'boolean') ? null : 'closed field missing'));
await check('classifications-closed-detail', '/api/classifications/depot:5026849515228053457',
  (b) => (Array.isArray(b.evidence?.flags) && b.evidence.flags.includes('closed')
    && Array.isArray(b.evidence?.studies) && b.evidence.studies.includes('owner-close-2026-12-23') ? null : 'closed evidence missing'));
await check('classifications-search', '/api/classifications?q=squadfencebase&limit=5', (b) => (b.total >= 1 ? null : 'no hits'));
await check('classification-detail', '/api/classifications/depot:10000071048653421945', (b) => (b.evidence ? null : 'no evidence'));
await check('classification-404', '/api/classifications/depot:1', (b) => (b.error ? null : 'expected error'), 404);
await check('scenes', '/api/scenes?path=q305&limit=5', (b) => (b.scenes?.length >= 1 ? null : 'no scenes'));
await check('scene-key', '/api/scenes/key/depot:15789958759251432283', (b) => (b.scene && Array.isArray(b.callers) ? null : 'missing scene/callers'));
await check('key-known-sections', '/api/key/depot:10000071048653421945?catalog=stock251', (b) => {
  const sec = (n) => (b.sections || []).find((s) => s.section === n)?.rows?.length || 0;
  return sec('names') >= 1 && sec('classification') >= 1 && sec('edges_in') >= 1 ? null : 'missing known key sections';
});
await check('key-usage-sections', '/api/key/depot:15789958759251432283?catalog=stock251', (b) => {
  const find = (n) => (b.sections || []).find((s) => s.section === n)?.rows || [];
  const scenes = find('scenes');
  const nodes = find('quest_nodes');
  if (!scenes.length) return 'missing scenes usage section';
  if (nodes.length && !('socket_count' in nodes[0])) return 'quest_nodes missing socket_count';
  return null;
});
await check('key-repair-links', '/api/key/depot:132529044491?catalog=stock251', (b) => {
  const links = (b.sections || []).find((s) => s.section === 'repair_links')?.rows || [];
  return links.length >= 1 && links[0].fromK && links[0].toName ? null : 'missing repair_links rows';
});
await check('key-repair-synth', '/api/key/depot:91068214685?catalog=stock251', (b) => {
  const synth = (b.sections || []).find((s) => s.section === 'repair_synthesized_record')?.rows || [];
  const links = (b.sections || []).find((s) => s.section === 'repair_links')?.rows || [];
  return synth.length >= 1 && links.length >= 1 ? null : 'missing synth or reverse repair links';
});
await check('edges-src', '/api/edges?src=depot:10425814565094767812&limit=10', (b) => (b.edges?.length >= 1 ? null : 'no edges'));
await check('providers', '/api/providers?limit=3', (b) => (b.providers?.length === 3 ? null : 'expected 3'));
await check('quests-target', '/api/quests/target/depot:15789958759251432283', (b) => (Array.isArray(b.nodes) ? null : 'no nodes array'));
await check('world-sector', '/api/world/sectors?limit=3', (b) => (b.sectors?.length >= 1 ? null : 'no sectors'));
await check('structures-index', '/api/structures', (b) => (b.schemas?.length >= 70 && b.totalRows > 95000000 ? null : 'expected 70+ schemas and >95M rows after the stage cleanup'));
await check('structures-schema', '/api/structures/s_materials', (b) => (b.tables?.length >= 5 ? null : 'too few tables'));
await check('structures-rows', '/api/structures/s_smart/catalogs', (b) => (b.rows?.length >= 1 && b.total >= 1 ? null : 'no rows'));
await check('structures-filter', '/api/structures/s_selection_equipment/pool?limit=5', (b) => (b.rows?.length >= 1 && b.columns?.length >= 1 ? null : 'no rows/columns'));
await check('structures-order', '/api/structures/s_impact/selection?order=idx&dir=desc&limit=3&cols=idx,name', (b) => (b.rows?.length >= 1 && b.columns?.join() === 'idx,name' ? null : 'order/cols failed'));
await check('structures-eq', '/api/structures/s_smart/catalogs?eq_catalog=stock251&limit=3', (b) => (b.rows?.length >= 1 && b.totalIsEstimate === false ? null : 'eq filter failed'));
await check('structures-404', '/api/structures/s_nope/nope', (b) => (b.error ? null : 'expected 404 error'), 404);
await check('structures-badcolumn', '/api/structures/s_smart/catalogs?eq_nope=x', (b) => (b.error ? null : 'expected 400 error'), 400);
await check('structures-like', '/api/structures/s_p4_context/metadata?limit=3', (b) => (Array.isArray(b.rows) && b.totalIsEstimate === false || b.totalIsEstimate === true ? null : 'bad shape'));
// --- Whole-database graph (map / class / file) ---
await check('graph-map', '/api/graph/map?catalog=stock251', (b) => {
  if (b.families?.length !== 13) return 'expected 13 families';
  if (!(b.totals?.links > 5000000) || b.totals.files !== b.families.reduce((s, f) => s + f.files, 0)) return 'bad totals';
  if (b.edges?.length < 50 || b.edges.reduce((s, e) => s + e.links, 0) !== b.totals.links) return 'edge sum mismatch';
  if (b.totals.loads + b.totals.embeds + b.totals.container + b.totals.other !== b.totals.links) return 'verb sum mismatch';
  return b.families.find((f) => f.id === 'meshes')?.files > 100000 ? null : 'meshes files missing';
});
await check('graph-map-bad-catalog', '/api/graph/map?catalog=nope', (b) => (b.error ? null : 'expected error'), 400);
await check('graph-class', '/api/graph/class/meshes?catalog=stock251', (b) => {
  if (b.items?.length !== 240 || b.shown !== 240 || !(b.inScope >= 240)) return 'bad class counts';
  if (!(b.areas?.length > 0) || !Array.isArray(b.targets) || !Array.isArray(b.sources)) return 'bad class shape';
  if (typeof b.edgesTruncated !== 'boolean' || b.edges.length > 800) return 'bad edges cap fields';
  return b.items.every((it) => it.k && it.area && Number.isInteger(it.links)) ? null : 'bad item shape';
});
const graphArea = 'base\\characters';
await check('graph-class-area', `/api/graph/class/meshes?catalog=stock251&area=${encodeURIComponent(graphArea)}`, (b) => {
  if (b.area !== graphArea) return 'area echo mismatch';
  if (!(b.inScope >= 1) || b.items.length !== Math.min(240, b.inScope)) return 'area count mismatch';
  return b.items.every((it) => it.area === graphArea) ? null : 'area filter leaked';
});
await check('graph-class-empty-area', '/api/graph/class/ui?catalog=stock251&area=no\\such\\area', (b) => {
  if (b.inScope !== 0 || b.shown !== 0 || b.items.length !== 0) return 'expected empty area';
  return b.areas?.length > 0 && typeof b.edgesTruncated === 'boolean' ? null : 'area list must stay for the whole family';
});
await check('graph-class-404', '/api/graph/class/nope', (b) => (b.error ? null : 'expected error'), 404);
await check('graph-class-nokey', '/api/graph/class', (b) => (b.error ? null : 'expected error'), 400);
await check('graph-file', '/api/graph/file/depot:12759058939834311037?catalog=stock251', (b) => {
  if (!b.name?.endsWith('l1_pants_06.app') || b.family !== 'appearances') return 'unexpected name/family';
  if (b.out?.links !== 16 || b.in?.links !== 2) return `unexpected link totals ${b.out?.links}/${b.in?.links}`;
  return b.out.top?.length === 12 && b.in.top?.length === Math.min(12, b.in.others) && b.key ? null : 'bad top neighbours';
});
await check('graph-file-hub', '/api/graph/file/depot:13202986303976309285?catalog=stock251', (b) =>
  (b.out?.links === 74289 && b.out.others > 70000 && b.out.top?.length === 12 ? null : 'hub links mismatch'));
await check('graph-file-404', '/api/graph/file/depot:1?catalog=stock251', (b) => (b.error ? null : 'expected error'), 404);
await check('graph-file-bad-catalog', '/api/graph/file/depot:1?catalog=nope', (b) => (b.error ? null : 'expected error'), 400);
await check('graph-file-nokey', '/api/graph/file', (b) => (b.error ? null : 'expected error'), 400);
await check('graph-bfs-still-routed', '/api/graph/depot:12759058939834311037?catalog=stock251&depth=1', (b) =>
  (Array.isArray(b.nodes) && b.nodes.length >= 2 && Array.isArray(b.edges) ? null : 'old /api/graph/:key route broken'));
async function checkHtml(name, path, marker) {
  try {
    const r = await fetch(BASE + path);
    const html = await r.text();
    if (r.status !== 200 || !html.includes(marker)) throw new Error(`status ${r.status}, marker "${marker}" missing`);
    console.log(`OK   ${name} ${path}`);
  } catch (err) {
    failures++; console.log(`FAIL ${name} ${path}: ${err.message}`);
  }
}
await checkHtml('explorer-home', '/', 'EDGEdb EDB Explorer');
await checkHtml('explorer-alias', '/explore', 'EDGEdb EDB Explorer');
await checkHtml('console-legacy', '/console', 'EDGEdb Console');
await checkHtml('console-ui-alias', '/ui', 'EDGEdb Console');
await checkHtml('docs-page', '/docs.html', 'EDGEdb documentation');
await check('graphql-gone-get', '/graphql', (b) => (b.error ? null : 'expected 404 error'), 404);
await check('graphql-gone-file', '/graphql.html', (b) => (b.error ? null : 'expected 404 error'), 404);
try {
  const r = await fetch(BASE + '/graphql', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ query: '{__typename}' }) });
  if (r.status !== 404) throw new Error(`status ${r.status} (wanted 404)`);
  console.log('OK   graphql-gone-post /graphql');
} catch (err) { failures++; console.log(`FAIL graphql-gone-post /graphql: ${err.message}`); }
for (const asset of ['/app.css', '/site.css', '/docs.css', '/assets/brand/icon.png', '/docs.html', '/docs-explorer.html', '/docs-keys.html', '/docs-data.html', '/docs-api.html', '/docs-recipes.html', '/docs-ai.html', '/explorer-core.js', '/explorer-home.js', '/explorer-file.js', '/explorer-places.js', '/explorer-quests.js', '/explorer-records.js', '/explorer-library.js', '/graph', '/graph.js', '/heatmap', '/heatmap.js', '/llms.txt', '/openapi.json']) {
  try {
    const r = await fetch(BASE + asset);
    const text = await r.text();
    if (r.status !== 200 || !text.trim()) throw new Error(`status ${r.status}`);
    console.log(`OK   explorer-asset ${asset}`);
  } catch (err) {
    failures++; console.log(`FAIL explorer-asset ${asset}: ${err.message}`);
  }
}

async function postSql(name, body, expectOk, validate) {
  const r = await fetch(BASE + '/api/sql', {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
  });
  const b = await r.json();
  const ok = expectOk ? r.status === 200 : r.status === 400;
  const shape = validate && expectOk ? validate(b) : (expectOk ? null : (b.error ? null : 'expected error field'));
  if (ok && !shape) console.log(`OK   ${name}`);
  else { failures++; console.log(`FAIL ${name}: status ${r.status} ${JSON.stringify(b).slice(0, 120)}`); }
}
await postSql('sql-select', { sql: 'SELECT COUNT(*) AS n FROM edb_names' }, true,
  (b) => (b.rows?.length === 1 && Number(b.rows[0].n) > 0 ? null : 'bad count'));
await postSql('sql-cte', { sql: 'WITH t AS (SELECT 1 AS x) SELECT x FROM t' }, true,
  (b) => (b.rows?.[0]?.x === 1 ? null : 'bad cte result'));
await postSql('sql-reject-delete', { sql: 'DELETE FROM edb_names' }, false);
await postSql('sql-reject-insert', { sql: "INSERT INTO edb_names VALUES (1)" }, false);
await postSql('sql-reject-ddl', { sql: 'CREATE TABLE x(a int)' }, false);
await postSql('sql-reject-multi', { sql: 'SELECT 1; DROP TABLE edb_names' }, false);
await check('graph-depth1', '/api/graph/depot:10425814565094767812?depth=1',
  (b) => (b.nodes?.length >= 2 && b.edges?.length >= 1 && b.nodes[0].center === true ? null : 'bad graph'));
await check('graph-depth2', '/api/graph/depot:10425814565094767812?depth=2',
  (b) => (b.nodes?.length >= 10 && b.edges?.length >= 10 ? null : 'depth-2 too small'));
await check('graph-404-key', '/api/graph/depot:1?depth=1',
  (b) => (b.nodes?.length === 1 && b.edges?.length === 0 ? null : 'isolated key should return single node'));
await check('path-missing-args', '/api/path?from=depot:1', (b) => (b.error ? null : 'expected 400'), 400);
await check('path-same-key', '/api/path?from=depot:1&to=depot:1', (b) => (b.error ? null : 'expected 400'), 400);
await check('search-short', '/api/search?q=q', (b) => (b.error ? null : 'expected 400'), 400);
await check('search-normalized', '/api/search?q=Arasaka%20Tower&per=25', (b) => {
  const failed = (b.sections || []).find((s) => s.error);
  if (failed) return `section ${failed.section} failed: ${failed.error}`;
  const sec = (n) => (b.sections || []).find((s) => s.section === n)?.rows || [];
  const names = sec('names');
  const records = sec('records');
  const quests = sec('quest_resources');
  if (!names.length) return 'expected Arasaka Tower file names';
  if (!names.some((r) => /arasaka[_ ]?tower/i.test(r.name))) return 'names missing Arasaka Tower matches';
  if (!records.some((r) => /ArasakaTower|arasaka_tower/i.test(r.name))) return 'records missing Arasaka Tower matches';
  if (!quests.length) return 'expected Arasaka Tower quest phases';
  return null;
});
await check('search-underscore', '/api/search?q=Arasaka_Tower&per=5', (b) => {
  const sec = (n) => (b.sections || []).find((s) => s.section === n)?.rows || [];
  return sec('names').length && sec('records').length ? null : 'underscore query should match like spaces';
});
await check('search-clamped-per', '/api/search?q=Arasaka&per=-5',
  (b) => ((b.sections || []).some((s) => s.rows?.length) ? null : 'negative per should clamp'));
const searchRows = (b, name) => (b.sections || []).find((s) => s.section === name)?.rows || [];
await check('search-labels', '/api/search?q=CanAskToFollowOrder&per=5',
  (b) => (searchRows(b, 'labels').some((r) => /CanAskToFollowOrder/i.test(r.name || '')) ? null : 'labels missing CanAskToFollowOrder'));
await check('search-scripts', '/api/search?q=RegisterToHUDManagerTask&per=5',
  (b) => (searchRows(b, 'scripts').some((r) => r.name === 'RegisterToHUDManagerTask') ? null : 'scripts missing RegisterToHUDManagerTask'));
await check('search-scripts-token-order', '/api/search?q=task%20register%20manager%20HUD&per=10',
  (b) => (searchRows(b, 'scripts').some((r) => /RegisterToHUDManager/i.test(r.name || '')) ? null : 'word-order search failed'));
await check('search-all-editions', '/api/search?q=BountyReward.bounty_ep1_q302_jacob_inline1&per=5',
  (b) => (searchRows(b, 'records').some((r) => r.name === 'BountyReward.bounty_ep1_q302_jacob_inline1') ? null : 'EP1-only record missing'));
await check('search-scenes', '/api/search?q=preacher%20chat%20029&per=5',
  (b) => (searchRows(b, 'scenes').some((r) => /preacher_chat_029/i.test(r.path || '')) ? null : 'scene path match missing'));
await check('search-quest-fact', '/api/search?q=ch05_just_ads_ad&per=5',
  (b) => (searchRows(b, 'quest_resources').some((r) => r.hit === 'ch05_just_ads_ad') ? null : 'quest fact match missing'));
await check('search-world-variant', '/api/search?q=q201_dinner_pointcloud&per=5',
  (b) => (searchRows(b, 'world_sectors').some((r) => r.hit === 'q201_dinner_pointcloud') ? null : 'sector variant match missing'));
await check('search-materials', '/api/search?q=holo_jacket&per=5',
  (b) => (searchRows(b, 'materials').some((r) => r.name === 'holo_jacket') ? null : 'material name missing'));
await check('search-documents', '/api/search?q=phase4&per=5',
  (b) => (searchRows(b, 'documents').some((r) => r.doc === 'phase4') ? null : 'document title missing'));
await check('search-doc-body-not-fast', '/api/search?q=readBackCityClips&per=5', (b) => {
  const docs = (b.sections || []).find((s) => s.section === 'documents');
  return (docs?.rows || []).length === 0 && !docs?.contentSearch ? null : 'fast search should not scan document bodies';
});
await check('search-deep-doc-body', '/api/search?q=readBackCityClips&per=5&deep=1', (b) => {
  const docs = (b.sections || []).find((s) => s.section === 'documents');
  return docs?.contentSearch === true && docs.rows.some((r) => r.hit === 'content') ? null : 'deep document body match missing';
});
await check('search-classifications', '/api/search?q=photo-mode%20sweep&per=5',
  (b) => (searchRows(b, 'classifications').length >= 1 ? null : 'classification hits missing'));
await check('classifications-normalized', '/api/classifications?q=ArasakaTower&limit=3',
  (b) => (b.total >= 1 && b.classifications?.length >= 1 ? null : 'camelCase gap search failed'));
await check('classifications-spaces', '/api/classifications?q=Arasaka%20Tower&limit=3',
  (b) => (b.total >= 1 && b.classifications?.length >= 1 ? null : 'space gap search failed'));
await check('names-normalized', '/api/names?like=ArasakaTower&limit=3',
  (b) => (b.total >= 1 && b.names?.length >= 1 ? null : 'camelCase name search failed'));
await check('scenes-normalized', '/api/scenes?path=preacher%20chat%20029&limit=3',
  (b) => (b.total >= 1 && b.scenes?.length >= 1 ? null : 'normalized scene path search failed'));
await check('table-like-normalized', '/api/table/s_p4_records/owner?eq_s=0&like_name=Arasaka%20Tower&limit=5',
  (b) => (b.total >= 5 && b.rows?.length >= 5 ? null : 'space query should match camelCase record names'));
await check('table-q-search', '/api/table/s_p4_scripts/literal?q=RegisterToHUDManagerTask&limit=3',
  (b) => (b.rows?.length >= 1 && b.rows.some((r) => /RegisterToHUDManagerTask/.test(r.name || '')) ? null : 'table q search failed'));
await check('table-q-json-column', '/api/table/public/edb_classifications?q=squadfencebase&limit=3',
  (b) => (b.rows?.length >= 1 && b.total >= 1 ? null : 'table q on json columns failed'));
await check('table-q-short', '/api/table/public/edb_names?q=x', (b) => (b.error ? null : 'expected 400'), 400);
await check('table-q-no-text', '/api/table/public/edb_quest_connections?q=test', (b) => (b.error ? null : 'expected 400'), 400);
await check('structures-q-search', '/api/structures/s_p4_scripts/literal?q=RegisterToHUDManagerTask&limit=3',
  (b) => (b.rows?.length >= 1 ? null : 'structures q search failed'));
await check('table-like-repeated', '/api/table/s_p4_records/owner?eq_s=0&like_name=arasaka&like_name=tower&limit=25&order=name',
  (b) => (b.rows?.length >= 5 && b.rows.some((r) => /ArasakaTower|arasaka_tower/i.test(r.name)) ? null : 'repeated like filter failed'));
await check('table-like-literal', '/api/table/s_p4_records/owner?eq_s=0&like_name=%25&limit=3',
  (b) => (b.total === 0 && b.rows?.length === 0 ? null : 'wildcard should match literally'));
const importedCounts = new Map();
await check('tables-import-counts', '/api/table/public/edb_struct_import?limit=500', (b) => {
  for (const row of b.rows || [])
    importedCounts.set(row.schema_name + '.' + row.table_name, Number(row.rows));
  if (importedCounts.size < 300) return 'missing structure counts';
});
await check('tables-index', '/api/tables', (b) => {
  const tables = b.tables || [];
  const core = tables.filter((t) => t.group === 'core');
  const structures = tables.filter((t) => t.group === 'structures');
  if (core.length !== 32) return `expected 32 canonical core tables, got ${core.length}`;
  if (structures.length < 300) return `expected 300+ structure tables, got ${structures.length}`;
  const listed = new Map(structures.map(t => [t.schema + '.' + t.table, t.rows]));
  for (const [table, count] of importedCounts)
    if (listed.get(table) !== count) return `structure count mismatch for ${table}`;
  if (core.length + structures.length !== tables.length) return 'unexpected table group in index';
  if (!core.every((t) => t.schema === 'public' && /^edb_/.test(t.table))) return 'core entry outside public.edb_*';
  if (!core.some((t) => t.table === 'edb_classifications') || !core.some((t) => t.table === 'edb_names')) return 'canonical tables missing';
  if (tables.some((t) => /^edb_(struct_|stock)/.test(t.table) && t.table !== 'edb_struct_import')) return 'migration side tables leaked into /api/tables';
  return null;
});
await check('table-generic', '/api/table/public/edb_scenes?limit=3',
  (b) => (b.rows?.length === 3 && b.total >= 8000 ? null : 'bad generic table rows'));
await check('ui-records-owner', '/api/table/s_p4_records/owner?eq_s=0&limit=3&order=name',
  (b) => (b.rows?.length === 3 && b.rows.every((r) => 'name' in r && 'k' in r) && b.total >= 3 ? null : 'bad records owner rows'));
await check('ui-record-source', '/api/table/s_p4_records/source?limit=10&cols=s,cat,edition,file',
  (b) => (b.rows?.length >= 2 && b.columns?.join() === 's,cat,edition,file' ? null : 'bad record source rows'));
await check('ui-records-supplement', '/api/table/s_p4_records/supplement?limit=2',
  (b) => (b.rows?.length === 2 && b.resolved && typeof b.resolved === 'object' ? null : 'bad supplement rows'));
await check('ui-quest-nodes', '/api/table/public/edb_quest_nodes?limit=2&cols=chunk,class,node_id,socket_count,target_key,target_kind&order=node_id&dir=asc',
  (b) => (b.rows?.length === 2 && b.columns?.includes('socket_count') ? null : 'bad quest nodes rows'));
await check('ui-world-sectors', '/api/table/public/edb_world_sectors?limit=1&cols=k',
  (b) => (b.total > 0 && b.rows?.length === 1 && 'k' in b.rows[0] ? null : 'bad world sectors total'));
await check('ui-quest-resources', '/api/table/public/edb_quest_resources?limit=1&cols=k',
  (b) => (b.total > 0 && b.rows?.length === 1 && 'k' in b.rows[0] ? null : 'bad quest resources total'));
await check('table-resolve', '/api/table/s_selection_equipment/reference?like_field=equipArea&limit=5',
  (b) => (b.rows?.length === 5 && b.resolved && Object.keys(b.resolved).length >= 5
    && Object.values(b.resolved).some((v) => /^Items\.|^EquipmentArea\./.test(v)) ? null : 'resolution failed'));
await check('table-like-case-insensitive', '/api/table/s_p4_dictionary/label?like_name=CanAskToFollow&limit=3',
  (b) => (b.rows?.length === 3 ? null : 'case-insensitive like failed'));
await check('bad-route', '/api/nope', (b) => (b.error ? null : 'expected 404 error'), 404);
await check('edges-no-args', '/api/edges?catalog=stock251', (b) => (b.error ? null : 'expected 400 error'), 400);

// --- Opt-in read-only texture preview ---
function previewShape(b) {
  if (typeof b.enabled !== 'boolean') return 'enabled is not boolean';
  if (!Array.isArray(b.formats) || !b.formats.includes('.xbm')) return 'formats missing .xbm';
  if (b.local !== true) return 'local is not true';
  if (b.enabled && b.reason !== null) return 'enabled preview must have a null reason';
  if (!b.enabled && (typeof b.reason !== 'string' || !b.reason.trim())) return 'disabled preview needs a reason';
  return null;
}
let previewInfo = null;
try {
  const r = await fetch(BASE + '/api/preview');
  const b = await r.json();
  if (r.status !== 200) throw new Error(`status ${r.status}: ${JSON.stringify(b).slice(0, 160)}`);
  const problem = previewShape(b);
  if (problem) throw new Error(`shape: ${problem}`);
  previewInfo = b;
  console.log(`OK   preview-status /api/preview (${b.enabled ? 'enabled' : 'disabled'})`);
} catch (err) {
  failures++;
  console.log(`FAIL preview-status /api/preview: ${err.message}`);
}
await check('preview-bad-key', '/api/preview/not-a-key',
  (b) => (b.error && b.code === 'bad_request' ? null : 'expected bad_request'), 400);
await check('preview-bad-catalog', '/api/preview/depot:17896987144635510260?catalog=not-a-catalog',
  (b) => (b.error && b.code === 'bad_request' ? null : 'expected bad_request'), 400);
try {
  const r = await fetch(`${BASE}/api/preview/depot:17896987144635510260`, {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: '{}',
  });
  const b = await r.json();
  if (r.status !== 404 || !b.error) throw new Error(`status ${r.status}: ${JSON.stringify(b).slice(0, 160)}`);
  console.log('OK   preview-post-not-allowed');
} catch (err) {
  failures++;
  console.log(`FAIL preview-post-not-allowed: ${err.message}`);
}
const previewXbmKey = 'depot:17896987144635510260';
const previewXbmPath = `/api/preview/${encodeURIComponent(previewXbmKey)}?catalog=stock251`;
if (previewInfo?.enabled) {
  try {
    const r = await fetch(BASE + previewXbmPath);
    const raw = Buffer.from(await r.arrayBuffer());
    if (r.status !== 200) throw new Error(`status ${r.status}: ${raw.toString('utf8').slice(0, 160)}`);
    const type = r.headers.get('content-type') || '';
    if (!type.startsWith('image/png')) throw new Error(`content-type ${type}`);
    if (raw.length < 24 || raw.subarray(0, 8).toString('hex') !== '89504e470d0a1a0a') throw new Error('invalid PNG signature');
    if ((r.headers.get('cache-control') || '') !== 'no-store') throw new Error('missing cache-control no-store');
    if ((r.headers.get('x-content-type-options') || '') !== 'nosniff') throw new Error('missing nosniff');
    for (const h of ['x-edgedb-preview-archive', 'x-edgedb-preview-copy', 'x-edgedb-preview-dimensions',
      'x-edgedb-preview-sha1', 'x-edgedb-preview-decoder']) {
      if (!r.headers.get(h)) throw new Error(`missing ${h}`);
    }
    console.log(`OK   preview-png ${previewXbmKey} (${raw.length} bytes)`);
  } catch (err) {
    failures++;
    console.log(`FAIL preview-png ${previewXbmKey}: ${err.message}`);
  }
  await check('preview-non-texture', '/api/preview/depot:10000071048653421945?catalog=stock251',
    (b) => (b.code === 'not_texture' ? null : 'expected not_texture'), 415);
  await check('preview-no-copy', '/api/preview/depot:10000091156986136612?catalog=stock251',
    (b) => (b.code === 'not_found' ? null : 'expected not_found'), 404);
} else if (previewInfo) {
  await check('preview-disabled', previewXbmPath,
    (b) => (b.code === 'preview_disabled' ? null : 'expected preview_disabled'), 501);
}

console.log(failures ? `${failures} FAILURES` : 'ALL PASS');
process.exit(failures ? 1 : 0);
