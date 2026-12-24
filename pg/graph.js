'use strict';
/* EDGEdb graph — whole-database map on canvas, no libraries.
 *
 * Files tab
 *   Level 0  map   13 file-type families and the real link counts between them.
 *   Level 1  class one family: top 240 files by links, clustered by folder area,
 *                   with in/out family anchors taken from the map data.
 *   Level 2  file  one key: right = files it loads, left = files that load it
 *                   (top 12 each side) plus "+N more" pills for the rest.
 * Data tab
 *   the 32 core tables + 6 lookup tables and the joins between them.
 *
 * State lives in the query string: /graph?tab=&cat=&verb=&view=&family=&area=&key=&table=
 * The drawing runs on demand only (camera change, hover, resize); there is no
 * animation loop and no physics simulation. All layouts are deterministic.
 */

(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const CATALOGS = ['stock251', 'stock25'];
  const CAT_LABEL = { stock251: 'Stock 2.51', stock25: 'Stock 2.5' };
  const VERBS = [
    { id: 'all', label: 'All links', color: '#8fa3c0' },
    { id: 'loads', label: 'Loads', color: '#19f3ff' },
    { id: 'embeds', label: 'Embeds', color: '#fcee0a' },
    { id: 'container', label: 'Container', color: '#ff8a5c' },
    { id: 'other', label: 'Other', color: '#8a93a8' },
  ];
  const VERB_BY_ID = new Map(VERBS.map((v) => [v.id, v]));
  const FALLBACK_COLOR = '#64748b';
  const MONO = '"JetBrains Mono", "Consolas", monospace';
  const BODY = '"Rajdhani", "Segoe UI", sans-serif';
  const DISPLAY = '"Chakra Petch", "Arial Narrow", sans-serif';
  const TOP_FILES = 240;

  /* ---------- Data tab: clusters, descriptions, joins ---------- */

  const DATA_CLUSTERS = [
    { id: 'files', label: 'Files & links', color: '#19f3ff', tables: [
      ['public', 'edb_catalogs'], ['public', 'edb_sources'], ['public', 'edb_names'], ['public', 'edb_providers'],
      ['public', 'edb_inspections'], ['public', 'edb_edges'], ['public', 'edb_meta'] ] },
    { id: 'explanations', label: 'Explanations', color: '#fcee0a', tables: [['public', 'edb_classifications']] },
    { id: 'scenes', label: 'Scenes', color: '#ff5fd2', tables: [['public', 'edb_scenes'], ['public', 'edb_scene_callers']] },
    { id: 'quests', label: 'Quests', color: '#ffb347', tables: [
      ['public', 'edb_quest_resources'], ['public', 'edb_quest_nodes'], ['public', 'edb_quest_facts'],
      ['public', 'edb_quest_sockets'], ['public', 'edb_quest_connections'] ] },
    { id: 'world', label: 'World', color: '#5dffa1', tables: [
      ['public', 'edb_worlds'], ['public', 'edb_world_blocks'], ['public', 'edb_world_sectors'],
      ['public', 'edb_world_sector_descriptors'], ['public', 'edb_world_sector_variants'],
      ['public', 'edb_world_inplace_contents'], ['public', 'edb_world_sector_node_classes'] ] },
    { id: 'motion', label: 'Motion & deep analysis', color: '#b18cff', tables: [
      ['public', 'edb_p5_animsets'], ['public', 'edb_p5_pairs'], ['public', 'edb_p5_events'],
      ['public', 'edb_anim_join_edges'], ['public', 'edb_p8_predictions'], ['public', 'edb_deep_result'],
      ['public', 'edb_deep_links'], ['public', 'edb_deep_progress'] ] },
    { id: 'documents', label: 'Documents', color: '#8a93a8', tables: [['public', 'edb_documents'], ['public', 'edb_struct_import']] },
    { id: 'lookups', label: 'Lookup tables', color: '#7ee7f2', tables: [
      ['s_p4_records', 'owner'], ['s_p4_dictionary', 'label'], ['s_p4_scripts', 'symbol'],
      ['s_materials', 'material'], ['s_selection_equipment', 'definition'], ['s_repair_record_names', 'applied'] ] },
  ];

  const DATA_DESC = {
    'public.edb_catalogs': 'One row per imported catalog build (stock251, stock25).',
    'public.edb_sources': 'Archive source files per catalog (sid, name, size).',
    'public.edb_names': 'Key to file name. A key can carry more than one name.',
    'public.edb_providers': 'Archive copies of a key: digest, stored size, raw size.',
    'public.edb_inspections': 'Per-key inspection result: kind, status, version, flags.',
    'public.edb_edges': 'Recorded links between keys (src, dst) with verb, label and position.',
    'public.edb_meta': 'Small key/value facts about a catalog.',
    'public.edb_classifications': 'Explanations: review state, kind, data type, evidence.',
    'public.edb_scenes': 'Decoded scene files with chunk and entry/exit counts.',
    'public.edb_scene_callers': 'Files that call a scene, by caller sid and ordinal.',
    'public.edb_quest_resources': 'Decoded quest resources (sid, ordinal, key, graph counts).',
    'public.edb_quest_nodes': 'Quest graph nodes with class, socket count and target key.',
    'public.edb_quest_facts': 'Quest conditions and facts attached to a resource.',
    'public.edb_quest_sockets': 'Sockets on quest nodes (input/output names).',
    'public.edb_quest_connections': 'Edges between quest sockets.',
    'public.edb_worlds': 'Decoded world (.world) files.',
    'public.edb_world_blocks': 'Streaming blocks inside worlds (grid cell, descriptor count).',
    'public.edb_world_sectors': 'Streaming sectors (category, chunks, version).',
    'public.edb_world_sector_descriptors': 'Sector descriptors inside streaming blocks.',
    'public.edb_world_sector_variants': 'Descriptor variants with node refs and names.',
    'public.edb_world_inplace_contents': 'In-place world contents per resource.',
    'public.edb_world_sector_node_classes': 'Node class counts across world sectors.',
    'public.edb_p5_animsets': 'Animation sets decoded from the motion index.',
    'public.edb_p5_pairs': 'Animation pairs inside a set.',
    'public.edb_p5_events': 'Animation events inside a pair (type, name, frame).',
    'public.edb_anim_join_edges': 'Scene to animation-set edges from the motion join study.',
    'public.edb_p8_predictions': 'Predictions from the exit study with runtime claims.',
    'public.edb_deep_result': 'Deep per-key inspection results.',
    'public.edb_deep_links': 'Deep links found inside resources.',
    'public.edb_deep_progress': 'Deep study progress markers per source.',
    'public.edb_documents': 'Planning documents stored as JSONB.',
    'public.edb_struct_import': 'Manifest of imported structure schemas and tables.',
    's_p4_records.owner': 'TweakDB record owners (base edition) by record id.',
    's_p4_dictionary.label': 'TweakDB label lookup by record id.',
    's_p4_scripts.symbol': 'Script symbols with owner, signature and source.',
    's_materials.material': 'Material entries with name, kind, slot and owner.',
    's_selection_equipment.definition': 'Equipment selection definitions by record id.',
    's_repair_record_names.applied': 'Applied repaired record names with basis and evidence.',
  };

  // [from, to, join condition] — table ids are "schema.table".
  const DATA_JOINS = [
    ['public.edb_catalogs', 'public.edb_sources', 'catalog'],
    ['public.edb_catalogs', 'public.edb_names', 'catalog'],
    ['public.edb_catalogs', 'public.edb_edges', 'catalog'],
    ['public.edb_catalogs', 'public.edb_meta', 'catalog'],
    ['public.edb_sources', 'public.edb_providers', 'sid'],
    ['public.edb_sources', 'public.edb_inspections', 'sid'],
    ['public.edb_sources', 'public.edb_edges', 'sid'],
    ['public.edb_names', 'public.edb_providers', 'catalog, k'],
    ['public.edb_names', 'public.edb_inspections', 'catalog, k'],
    ['public.edb_edges', 'public.edb_names', 'catalog, src / dst'],
    ['public.edb_classifications', 'public.edb_names', 'catalog, key'],
    ['public.edb_classifications', 'public.edb_edges', 'catalog, key (src / dst)'],
    ['public.edb_classifications', 's_p4_records.owner', "key = 'tdb:' || k"],
    ['public.edb_scenes', 'public.edb_scene_callers', 'k = scene_key'],
    ['public.edb_quest_resources', 'public.edb_quest_nodes', 'sid, ordinal'],
    ['public.edb_quest_resources', 'public.edb_quest_sockets', 'sid, ordinal'],
    ['public.edb_quest_resources', 'public.edb_quest_connections', 'sid, ordinal'],
    ['public.edb_quest_resources', 'public.edb_quest_facts', 'sid, ordinal'],
    ['public.edb_quest_resources', 'public.edb_names', 'k'],
    ['public.edb_quest_nodes', 'public.edb_names', 'target_key = k'],
    ['public.edb_worlds', 'public.edb_world_blocks', 'sid, ordinal'],
    ['public.edb_worlds', 'public.edb_world_sectors', 'sid, ordinal'],
    ['public.edb_worlds', 'public.edb_world_inplace_contents', 'sid, ordinal'],
    ['public.edb_world_blocks', 'public.edb_world_sector_descriptors', 'sid, ordinal = block_sid, block_ordinal'],
    ['public.edb_world_blocks', 'public.edb_world_sector_variants', 'sid, ordinal = block_sid, block_ordinal'],
    ['public.edb_world_sector_descriptors', 'public.edb_world_sector_variants', 'block_sid, block_ordinal, desc_idx'],
    ['public.edb_world_sector_descriptors', 'public.edb_world_sectors', 'sector_key = k'],
    ['public.edb_world_sectors', 'public.edb_names', 'k'],
    ['public.edb_p5_animsets', 'public.edb_p5_pairs', 'set_key'],
    ['public.edb_p5_pairs', 'public.edb_p5_events', 'pair'],
    ['public.edb_p5_animsets', 'public.edb_anim_join_edges', 'set_key = animset_key'],
    ['public.edb_anim_join_edges', 'public.edb_scenes', 'scene_key = k'],
    ['public.edb_deep_result', 'public.edb_deep_links', 'catalog, sid, ordinal'],
    ['public.edb_deep_result', 'public.edb_deep_progress', 'catalog, sid'],
    ['public.edb_deep_result', 'public.edb_names', 'catalog, k'],
    ['s_p4_records.owner', 's_p4_dictionary.label', 'k'],
    ['s_p4_records.owner', 's_selection_equipment.definition', 'k'],
    ['s_p4_records.owner', 's_repair_record_names.applied', 'k'],
    ['s_p4_records.owner', 's_p4_scripts.symbol', 'k = owner'],
    ['s_p4_records.owner', 's_materials.material', 'k = owner'],
  ];

  /* ---------- DOM handles ---------- */

  const shell = $('gmapShell');
  const navstack = document.querySelector('.navstack');
  const stage = $('gmapStage');
  const canvas = $('gmapCanvas');
  const ctx = canvas.getContext('2d');
  const tipEl = $('gmapTip');
  const statusEl = $('gmapStatus');
  const sideEl = $('gmapSide');
  const crumbsEl = $('gmapCrumbs');
  const chipsEl = $('gmapChips');
  const legendEl = $('gmapLegend');
  const headingEl = $('gmapHeading');
  const searchEl = $('gmapSearch');
  const resultsEl = $('gmapResults');
  const backBtn = $('gmapBack');
  const fitBtn = $('gmapFit');
  const zoomInBtn = $('gmapZoomIn');
  const zoomOutBtn = $('gmapZoomOut');

  /* ---------- small helpers ---------- */

  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = (n) => Number(n ?? 0).toLocaleString('en-US');
  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  function fmtCompact(n) {
    const v = Number(n ?? 0);
    if (v >= 1e9) return (v / 1e9).toFixed(v >= 1e10 ? 1 : 2) + 'B';
    if (v >= 1e6) return (v / 1e6).toFixed(v >= 1e7 ? 1 : 2) + 'M';
    if (v >= 1e4) return (v / 1e3).toFixed(1) + 'K';
    return fmt(v);
  }
  function fmtBytes(b) {
    const v = Number(b ?? 0);
    if (!v) return '0 B';
    if (v >= 1e9) return (v / 1e9).toFixed(1) + ' GB';
    if (v >= 1e6) return (v / 1e6).toFixed(1) + ' MB';
    if (v >= 1e3) return (v / 1e3).toFixed(1) + ' KB';
    return v + ' B';
  }
  function baseName(name) {
    const s = String(name ?? '');
    return s.split('\\').pop().split('/').pop() || s;
  }
  function truncate(str, n) {
    const s = String(str ?? '');
    return s.length > n ? s.slice(0, n - 1) + '…' : s;
  }
  function hexToRgb(hex) {
    const h = String(hex || '').replace('#', '');
    const v = h.length === 3 ? h.split('').map((c) => c + c).join('') : h.padEnd(6, '0');
    return [parseInt(v.slice(0, 2), 16) || 0, parseInt(v.slice(2, 4), 16) || 0, parseInt(v.slice(4, 6), 16) || 0];
  }
  function rgba(hex, a) {
    const [r, g, b] = hexToRgb(hex);
    return `rgba(${r},${g},${b},${a})`;
  }
  function mixHex(a, b, t = 0.5) {
    const A = hexToRgb(a), B = hexToRgb(b);
    const c = A.map((v, i) => Math.round(v + (B[i] - v) * t));
    return `rgb(${c[0]},${c[1]},${c[2]})`;
  }
  function verbColorFor(id) {
    return (VERB_BY_ID.get(id) || VERB_BY_ID.get('all')).color;
  }
  function dominantVerb(n) {
    let best = 'loads', bestV = -1;
    for (const k of ['loads', 'embeds', 'container', 'other']) {
      const v = Number(n?.[k] ?? 0);
      if (v > bestV) { bestV = v; best = k; }
    }
    return bestV > 0 ? best : 'loads';
  }

  /* ---------- state & URL ---------- */

  const state = { tab: 'files', cat: 'stock251', verb: 'all', view: 'map', family: null, area: null, key: null, table: null };
  let sel = null;          // selected scene node id
  let edgeFocus = null;    // 'out' | 'in' | null (file view: show edges table block)
  let payload = null;      // data for the current view
  let loadError = null;
  let loading = false;
  let renderSeq = 0;

  function parseUrl() {
    const p = new URLSearchParams(location.search);
    const tab = p.get('tab') === 'data' ? 'data' : 'files';
    const cat = CATALOGS.includes(p.get('cat')) ? p.get('cat') : CATALOGS[0];
    const verb = VERB_BY_ID.has(p.get('verb')) ? p.get('verb') : 'all';
    let view = 'map', family = null, area = null, key = null, table = null;
    if (tab === 'files') {
      const v = p.get('view');
      if (v === 'class' && p.get('family')) { view = 'class'; family = p.get('family'); area = p.get('area') || null; }
      else if (v === 'file' && p.get('key')) { view = 'file'; key = p.get('key'); }
    } else {
      table = p.get('table') || null;
    }
    return { tab, cat, verb, view, family, area, key, table };
  }

  function urlFor() {
    const p = new URLSearchParams();
    if (state.cat !== 'stock251') p.set('cat', state.cat);
    if (state.tab === 'data') {
      p.set('tab', 'data');
      if (state.table) p.set('table', state.table);
    } else {
      if (state.verb !== 'all') p.set('verb', state.verb);
      if (state.view === 'class' && state.family) {
        p.set('view', 'class'); p.set('family', state.family);
        if (state.area) p.set('area', state.area);
      } else if (state.view === 'file' && state.key) {
        p.set('view', 'file'); p.set('key', state.key);
      }
    }
    const qs = p.toString();
    return '/graph' + (qs ? '?' + qs : '');
  }

  function go(patch, { replace = false } = {}) {
    const before = { view: state.view, family: state.family, area: state.area, key: state.key, tab: state.tab, cat: state.cat, table: state.table };
    Object.assign(state, patch);
    if (state.tab === 'files') {
      if (state.view === 'map') { state.family = null; state.area = null; state.key = null; }
      else if (state.view === 'class') {
        if (!state.family) state.view = 'map';
        state.key = null;
      } else if (state.view === 'file') {
        if (!state.key) state.view = 'map';
        state.family = null; state.area = null;
      }
    }
    if (state.tab === 'files') state.table = null;
    const changed = ['view', 'family', 'area', 'key', 'tab', 'cat', 'table'].some((k) => before[k] !== state[k]);
    if (changed) { sel = null; edgeFocus = null; }
    const url = urlFor();
    try {
      const cur = location.pathname + location.search;
      if (url !== cur) {
        if (replace) history.replaceState({ graph: 1 }, '', url);
        else history.pushState({ graph: 1 }, '', url);
      }
    } catch { /* file:// or sandboxed: state still works */ }
    render();
  }

  /* ---------- API fetches with small caches ---------- */

  const mapCache = new Map();     // cat -> { promise, data, error }
  const classCache = new Map();   // `${cat}|${family}|${area}` -> { promise, data, error }
  const fileCache = new Map();    // `${cat}|${key}` -> { promise, data, error }
  let dataCache = null;           // { promise, data, error }

  async function getJson(url) {
    const r = await fetch(url, { headers: { accept: 'application/json' } });
    let body = null;
    try { body = await r.json(); } catch { /* non-JSON error page */ }
    return { ok: r.ok, status: r.status, body };
  }

  function cachedFetch(cache, key, url) {
    let entry = cache.get(key);
    if (!entry) {
      entry = { data: null, error: null, promise: null };
      cache.set(key, entry);
    }
    if (entry.data || entry.error) return Promise.resolve(entry);
    if (!entry.promise) {
      entry.promise = getJson(url).then((r) => {
        if (r.ok) entry.data = r.body;
        else entry.error = r.body?.error || `Request failed (HTTP ${r.status})`;
      }).catch((err) => {
        entry.error = err?.message || 'Network error';
      }).finally(() => { entry.promise = null; });
    }
    return entry.promise.then(() => entry);
  }

  const getMap = (cat) => cachedFetch(mapCache, cat, `/api/graph/map?catalog=${encodeURIComponent(cat)}`);
  const getClass = (cat, family, area) => cachedFetch(classCache, `${cat}|${family}|${area || ''}`,
    `/api/graph/class/${encodeURIComponent(family)}?catalog=${encodeURIComponent(cat)}${area ? '&area=' + encodeURIComponent(area) : ''}`);
  const getFile = (cat, key) => cachedFetch(fileCache, `${cat}|${key}`,
    `/api/graph/file/${encodeURIComponent(key)}?catalog=${encodeURIComponent(cat)}`);

  function getDataTables() {
    if (dataCache?.data || dataCache?.error) return Promise.resolve(dataCache);
    if (!dataCache) {
      dataCache = { data: null, error: null, promise: null };
    }
    if (!dataCache.promise) {
      dataCache.promise = (async () => {
        const [tRes, hRes] = await Promise.all([
          getJson('/api/tables'),
          getJson('/api/heatmap').catch(() => null),
        ]);
        if (!tRes.ok) throw new Error(tRes.body?.error || `Tables request failed (HTTP ${tRes.status})`);
        const pgBytes = new Map();
        if (hRes && hRes.ok) {
          for (const s of hRes.body.schemas || []) for (const t of s.tables || []) pgBytes.set(`${s.schema}.${t.table}`, t.bytes);
        }
        const tables = new Map();
        for (const t of tRes.body.tables || []) {
          const id = `${t.schema}.${t.table}`;
          tables.set(id, { ...t, id, pgBytes: pgBytes.get(id) ?? null });
        }
        dataCache.data = { tables };
      })().catch((err) => {
        dataCache.error = err?.message || 'Network error';
      }).finally(() => { dataCache.promise = null; });
    }
    return dataCache.promise.then(() => dataCache);
  }

  function mapFamily(cat, id) {
    const m = mapCache.get(cat)?.data;
    return m?.families?.find((f) => f.id === id) || null;
  }
  function familyLabel(cat, id) { return mapFamily(cat, id)?.label || id || ''; }
  function familyColor(cat, id) { return mapFamily(cat, id)?.color || FALLBACK_COLOR; }

  /* ---------- search ---------- */

  const searchState = { open: false, items: [], active: -1, seq: 0, timer: null, q: '' };

  function searchItemsFor(q, tables) {
    const term = q.trim().toLowerCase();
    const items = [];
    if (!term) return items;
    // Families (current catalog map), matched on label or id
    const map = mapCache.get(state.cat)?.data;
    if (map && state.tab === 'files') {
      for (const f of map.families) {
        if (f.label.toLowerCase().includes(term) || f.id.includes(term)) {
          items.push({ kind: 'family', label: f.label, sub: `${fmtCompact(f.files)} files`, color: f.color, family: f.id });
        }
      }
    }
    // Tables (loaded once the Data tab was opened, or let the server list match below)
    if (tables) {
      for (const t of tables.values()) {
        const short = t.table;
        const full = t.id;
        if (short.toLowerCase().includes(term) || full.toLowerCase().includes(term)) {
          items.push({ kind: 'table', label: full, sub: 'table', table: t.id });
        }
      }
    }
    return items.slice(0, 6);
  }

  function renderResults() {
    if (!searchState.open || !searchState.q) { closeResults(); return; }
    const items = searchState.items;
    if (!items.length) {
      if (searchState.loading) {
        resultsEl.innerHTML = `<div class="gr-empty">Searching files…</div>`;
      } else {
        resultsEl.innerHTML = `<div class="gr-empty">No match. Try a file name, a family, a table, or paste a key such as depot:12759058939834311037.</div>`;
      }
    } else {
      let html = '';
      let lastKind = '';
      items.forEach((it, i) => {
        if (it.kind !== lastKind) {
          lastKind = it.kind;
          const title = it.kind === 'family' ? 'File type' : it.kind === 'table' ? 'Table'
            : it.kind === 'key' ? 'Raw key' : it.kind === 'search' ? 'Files in the index' : 'File';
          html += `<div class="gr-head">${title}</div>`;
        }
        const dot = it.color ? `<span class="gr-dot" style="background:${esc(it.color)}"></span>` : '';
        html += `<button type="button" role="option" class="gr-item${i === searchState.active ? ' active' : ''}" data-si="${i}" aria-selected="${i === searchState.active}">${dot}<span class="gr-main">${esc(it.label)}</span><span class="gr-sub">${esc(it.sub || '')}</span></button>`;
      });
      if (searchState.loading) html += `<div class="gr-head">Searching files…</div>`;
      resultsEl.innerHTML = html;
    }
    resultsEl.hidden = false;
    searchEl.setAttribute('aria-expanded', 'true');
    searchState.open = true;
    const active = resultsEl.querySelector('.gr-item.active');
    if (active) active.scrollIntoView({ block: 'nearest' });
  }

  function closeResults() {
    resultsEl.hidden = true;
    resultsEl.innerHTML = '';
    searchEl.setAttribute('aria-expanded', 'false');
    searchState.open = false;
    searchState.active = -1;
  }

  function openSearchItem(it) {
    if (!it) return;
    closeResults();
    searchEl.value = '';
    searchEl.blur();
    if (it.kind === 'family') go({ tab: 'files', view: 'class', family: it.family, area: null });
    else if (it.kind === 'table') go({ tab: 'data', table: it.table });
    else if (it.k && (it.kind === 'search' || it.kind === 'file' || it.kind === 'key')) go({ tab: 'files', view: 'file', key: it.k });
  }

  function runSearch() {
    const q = searchEl.value.trim();
    searchState.q = q;
    searchState.active = -1;
    if (!q) { closeResults(); return; }
    const seq = ++searchState.seq;
    const rawKey = /^[A-Za-z][A-Za-z0-9_.-]*:\S+$/.test(q);
    const tables = dataCache?.data?.tables || null;
    const local = searchItemsFor(q, tables);
    if (rawKey) local.unshift({ kind: 'key', label: q, sub: 'open this key', color: '#19f3ff', k: q });
    searchState.items = local;
    searchState.loading = !rawKey && q.length >= 2 && state.tab === 'files';
    searchState.open = true;
    renderResults();
    if (q.length < 2 || state.tab !== 'files') { searchState.loading = false; renderResults(); return; }
    getJson(`/api/search?q=${encodeURIComponent(q)}&per=8&catalog=${encodeURIComponent(state.cat)}`).then((r) => {
      if (seq !== searchState.seq) return;
      searchState.loading = false;
      if (r.ok) {
        const sec = (r.body.sections || []).find((s) => s.section === 'names');
        const hits = (sec?.rows || []).map((x) => ({
          kind: 'search', label: x.name || x.k, sub: baseName(x.name || x.k).split('.').pop() || 'file',
          color: '#19f3ff', k: x.k,
        }));
        // raw key stays first; drop duplicate names
        const seen = new Set(searchState.items.filter((i) => i.kind !== 'key').map((i) => i.k));
        const merged = searchState.items.concat(hits.filter((x) => !seen.has(x.k)));
        searchState.items = merged.slice(0, 14);
      }
      if (searchState.open && searchState.q === q) renderResults();
    }).catch(() => {
      if (seq === searchState.seq) { searchState.loading = false; if (searchState.open) renderResults(); }
    });
  }

  /* ---------- scene builders (deterministic layouts) ---------- */

  const view = { x: 0, y: 0, k: 1 };
  const size = { w: 0, h: 0, dpr: 1 };
  let scene = null;
  let lastSceneKey = '';
  let userMoved = false;

  function boundsOf(nodes, extra = []) {
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    const add = (x, y, hx, hy) => {
      if (x - hx < minX) minX = x - hx;
      if (x + hx > maxX) maxX = x + hx;
      if (y - hy < minY) minY = y - hy;
      if (y + hy > maxY) maxY = y + hy;
    };
    for (const n of nodes) {
      if (n.fixed) add(n.x, n.y, (n.w || 40) / 2, (n.h || 24) / 2);
      else add(n.x, n.y, n.r, n.r);
    }
    for (const p of extra) add(p.x, p.y, 6, 6);
    if (!Number.isFinite(minX)) { minX = -120; maxX = 120; minY = -120; maxY = 120; }
    return { minX, maxX, minY, maxY };
  }

  function shortArea(name) {
    return String(name || '(root)');
  }

  function shortTable(id) {
    return String(id || '').replace(/^public\./, '');
  }

  function buildMapScene(map, verb) {
    const fams = map.families;
    const n = Math.max(1, fams.length);
    const maxFiles = Math.max(1, ...fams.map((f) => f.files));
    const Rx = 470, Ry = 330;
    const nodes = [], byId = new Map(), labels = [], edges = [];
    fams.forEach((f, i) => {
      const ang = -Math.PI / 2 + (i * Math.PI * 2) / n;
      const x = Math.cos(ang) * Rx, y = Math.sin(ang) * Ry;
      const r = clamp(11 + 34 * Math.sqrt(Math.max(0, f.files) / maxFiles), 11, 47);
      const node = { id: 'fam:' + f.id, type: 'family', shape: 'circle', x, y, r, color: f.color, data: f };
      nodes.push(node); byId.set(node.id, node);
      labels.push({
        node, place: 'below', py: 13, text: f.label, sub: `${fmtCompact(f.files)} files`,
        size: 14, weight: 700, family: DISPLAY, color: '#e3e6ee', subColor: '#8a93a8', subSize: 10,
        align: 'center', prio: 50, maxW: 140, nid: node.id,
      });
    });
    for (const e of map.edges) {
      const w = verb === 'all' ? e.links : Number(e[verb] || 0);
      if (w <= 0) continue;
      const a = byId.get('fam:' + e.src), b = byId.get('fam:' + e.dst);
      if (!a || !b) continue;
      edges.push({
        a, b, w, self: e.src === e.dst,
        color: verb === 'all' ? mixHex(a.color, b.color, 0.5) : verbColorFor(verb),
        baseAlpha: verb === 'all' ? 0.5 : 0.72,
        curve: 0.13, arrow: true, data: e, type: 'family', eid: `${e.src}>${e.dst}`,
      });
    }
    return {
      kind: 'map', key: `map|${map.catalog}|${verb}`, nodes, byId, edges, labels,
      bounds: boundsOf(nodes), fitPad: { x: 62, y: 62 }, minK: 0.2, maxK: 1.3,
    };
  }

  function buildClassScene(p, verb) {
    const items = p.items || [];
    const areasMeta = new Map((p.areas || []).map((a) => [a.area, a.files]));
    const groups = new Map();
    for (const it of items) {
      const a = it.area || '(root)';
      if (!groups.has(a)) groups.set(a, []);
      groups.get(a).push(it);
    }
    const areaNames = [...groups.keys()].sort((a, b) =>
      (areasMeta.get(b) || 0) - (areasMeta.get(a) || 0) || a.localeCompare(b));
    const A = areaNames.length;
    const Rx = A <= 4 ? 290 : 430, Ry = A <= 4 ? 215 : 330;
    const nodes = [], byId = new Map(), labels = [], edges = [];
    const famColor = p.color || familyColor(p.catalog, p.family);
    const clusters = new Map();

    if (A === 1) {
      const count = groups.get(areaNames[0]).length;
      clusters.set(areaNames[0], { x: 0, y: 0, r: clamp(24 + 11 * Math.sqrt(count), 34, 200) });
    } else if (A > 1) {
      areaNames.forEach((name, i) => {
        const ang = -Math.PI / 2 + (i * Math.PI * 2) / A;
        const count = groups.get(name).length;
        clusters.set(name, {
          x: Math.cos(ang) * Rx, y: Math.sin(ang) * Ry,
          r: clamp(14 + 9 * Math.sqrt(count), 24, 116),
        });
      });
    }

    const itemNodes = [];
    for (const name of areaNames) {
      const c = clusters.get(name);
      const list = groups.get(name).slice().sort((a, b) => b.links - a.links || a.name.localeCompare(b.name));
      list.forEach((it, j) => {
        const ang = j * 2.399963 + (name.length % 7);
        const rr = list.length <= 1 ? 0 : c.r * Math.sqrt((j + 0.4) / list.length);
        const x = c.x + Math.cos(ang) * rr, y = c.y + Math.sin(ang) * rr;
        const r = 4.2 + Math.min(10, Math.sqrt(Math.max(0, it.links)) * 0.62);
        const node = { id: 'file:' + it.k, type: 'item', shape: 'circle', x, y, r, color: famColor, data: it };
        nodes.push(node); byId.set(node.id, node); itemNodes.push(node);
      });
      if (A > 1) {
        labels.push({
          x: c.x, y: c.y, text: truncate(shortArea(name), 26).toUpperCase(),
          size: 10, weight: 500, family: MONO, color: '#8a93a8', align: 'center',
          dy: -12, worldDy: -c.r, prio: 30, maxW: 170, areaLabel: name,
        });
      }
    }

    for (const e of p.edges || []) {
      const w = verb === 'all' ? e.links : Number(e[verb] || 0);
      if (w <= 0) continue;
      const a = byId.get('file:' + e.src), b = byId.get('file:' + e.dst);
      if (!a || !b || a === b) continue;
      edges.push({
        a, b, w, color: verb === 'all' ? famColor : verbColorFor(verb),
        baseAlpha: verb === 'all' ? 0.15 : 0.28, curve: 0.13, arrow: false,
        data: e, type: 'internal', eid: `${e.src}>${e.dst}`,
      });
    }

    // Anchors: sources (families that load this family) on the left, targets on the right.
    const anchorX = Rx + 252;
    const anchorNodes = [];
    function addAnchors(list, dir) {
      const n = list.length;
      if (!n) return;
      const spacing = n <= 1 ? 0 : clamp(600 / (n - 1), 48, 104);
      list.forEach((e, i) => {
        const y = (i - (n - 1) / 2) * spacing;
        const color = e.color || familyColor(p.catalog, e.family);
        const node = {
          id: `anchor:${dir}:${e.family}`, type: 'anchor', shape: 'anchor', fixed: true,
          x: dir === 'out' ? anchorX : -anchorX, y, w: 186, h: 34, color,
          data: { ...e, dir }, dir, family: e.family,
        };
        nodes.push(node); byId.set(node.id, node); anchorNodes.push(node);
        // Ribbons run from the anchor box edge to the family ring (or to the single cluster).
        let mx, my;
        if (A === 1) {
          const c0 = clusters.get(areaNames[0]);
          const d0 = Math.hypot(node.x, y) || 1;
          mx = c0.x + (node.x / d0) * c0.r;
          my = c0.y + (y / d0) * c0.r * 0.8;
        } else {
          const phi = Math.asin(clamp(y / (Ry * 1.08), -0.93, 0.93));
          mx = (dir === 'out' ? 1 : -1) * Rx * Math.cos(phi);
          my = Ry * Math.sin(phi);
        }
        const innerX = node.x - Math.sign(node.x) * (node.w / 2 - 6);
        const start = dir === 'out' ? { x: mx, y: my } : { x: innerX, y };
        const end = dir === 'out' ? { x: innerX, y } : { x: mx, y: my };
        const ax = start.x, ay = start.y, bx = end.x, by = end.y;
        const cxp = (ax + bx) / 2, cyp = (ay + by) / 2;
        const ddx = bx - ax, ddy = by - ay;
        const off = 0.12 * (y >= 0 ? 1 : -1);
        const cx = cxp - ddy * off, cy = cyp + ddx * off;
        edges.push({
          ax, ay, cx, cy, bx, by, w: Number(e.links) || 1, color,
          baseAlpha: 0.34, type: 'anchor', anchor: node, dir, data: e,
        });
      });
    }
    addAnchors(p.sources || [], 'in');
    addAnchors(p.targets || [], 'out');

    return {
      kind: 'class', key: `class|${p.catalog}|${p.family}|${p.area || ''}|${verb}|${p.inScope}|${p.shown}`,
      nodes, byId, edges, labels, clusters, areaNames, itemNodes, anchorNodes, A, Rx, Ry,
      bounds: boundsOf(nodes), fitPad: { x: 24, y: 24 }, minK: 0.2, maxK: 1.15,
    };
  }

  function buildFileScene(p) {
    const nodes = [], byId = new Map(), labels = [], edges = [];
    const outTop = p.out.top || [], inTop = p.in.top || [];
    const spacing = 60, X = 350;
    const narrow = size.w > 0 && size.w < 760;
    const tight = narrow && size.h > 0 && size.h < 560;
    const center = { id: 'center', type: 'center', shape: 'center', fixed: true, x: 0, y: 0, w: 264, h: 46, color: '#fcee0a', data: p };
    nodes.push(center); byId.set(center.id, center);
    const colY = (i, n) => (i - (n - 1) / 2) * spacing;

    function addSide(list, dir) {
      const sx = dir === 'out' ? X : -X;
      list.forEach((nb, i) => {
        const r = 6 + Math.min(10, Math.log10(Number(nb.links || 0) + 1) * 3.3);
        const node = {
          id: 'file:' + nb.k, type: 'neighbour', shape: 'circle', x: sx, y: colY(i, list.length),
          r, color: familyColor(p.catalog, nb.family), data: { ...nb, dir }, dir,
        };
        nodes.push(node); byId.set(node.id, node);
        edges.push({
          a: dir === 'out' ? center : node, b: dir === 'out' ? node : center, w: Number(nb.links) || 1,
          color: verbColorFor(dominantVerb(nb)), curve: dir === 'out' ? 0.06 : -0.06, arrow: true,
          data: nb, type: 'neighbour', dir, eid: `${dir}:${nb.k}`,
        });
        labels.push({
          node, place: narrow ? 'below' : (dir === 'out' ? 'right' : 'left'),
          px: narrow ? 0 : 9, py: narrow ? 8 : -13,
          text: baseName(nb.name) || nb.k,
          sub: tight ? '' : `${fmt(nb.links)} link${Number(nb.links) === 1 ? '' : 's'} · ${familyLabel(p.catalog, nb.family)}`,
          size: narrow ? 11 : 13, weight: 600, family: BODY, color: '#e3e6ee', subColor: '#8a93a8', subSize: 10,
          align: narrow ? 'center' : (dir === 'out' ? 'left' : 'right'), prio: 70, nbid: node.id,
          maxW: narrow ? Math.max(110, Math.min(168, Math.round((size.w || 360) / 2 - 24))) : 190,
        });
      });
      const side = p[dir];
      const extra = Number(side.others || 0) - list.length;
      if (extra > 0) {
        const py = list.length ? colY(list.length - 1, list.length) + 64 : 0;
        const pill = {
          id: 'pill:' + dir, type: 'pill', shape: 'pill', fixed: true, x: sx, y: py, w: 162, h: 28,
          color: '#19f3ff', data: { dir, side, extra }, dir,
        };
        nodes.push(pill); byId.set(pill.id, pill);
      }
    }
    addSide(outTop, 'out');
    addSide(inTop, 'in');
    // keep both columns and the column headers inside the fitted bounds, even when one side is empty
    const hdrY = colY(0, Math.max(outTop.length, inTop.length)) - 46;
    const extras = [{ x: X, y: hdrY }, { x: -X, y: hdrY }, { x: X + 90, y: 0 }, { x: -X - 90, y: 0 }];
    return {
      kind: 'file', key: `file|${p.catalog}|${p.key}|${narrow ? 'n' : 'w'}${tight ? 't' : ''}`,
      nodes, byId, edges, labels, colY, spacing, X,
      bounds: boundsOf(nodes, extras), fitPad: { x: 232, y: 44 }, minK: 0.18, maxK: 1.0,
    };
  }

  function buildDataScene(data) {
    const tables = data.tables;
    const nodes = [], byId = new Map(), labels = [], edges = [];
    const rows = [DATA_CLUSTERS.slice(0, 4), DATA_CLUSTERS.slice(4)];
    const compact = size.w > 0 && size.w < 700; // phones: fit-all turns the map into a minimap; keep only cluster titles
    const colW = 300, rowGap = compact ? 58 : 46, headH = 42, rowH = 46, boxW = 252, tableW = 236, tableH = 36;
    let y0 = 0;
    for (const rowCl of rows) {
      const maxN = Math.max(1, ...rowCl.map((c) => c.tables.length));
      rowCl.forEach((cl, ci) => {
        const x0 = ci * colW;
        const n = cl.tables.length;
        const hgt = headH + n * rowH + 6;
        const cx = x0 + boxW / 2;
        const box = {
          id: 'cluster:' + cl.id, type: 'cluster', shape: 'box', fixed: true,
          x: cx, y: y0 + hgt / 2, w: boxW, h: hgt, color: cl.color, data: cl,
        };
        nodes.push(box); byId.set(box.id, box);
        if (compact) {
          labels.push({
            node: box, place: 'above', pxW: -box.w / 2 + 2, py: 4,
            text: truncate(cl.label.toUpperCase(), 22), sub: '',
            size: 10, weight: 700, family: DISPLAY, color: cl.color,
            align: 'left', prio: 64, maxW: 200, boxId: box.id,
          });
        } else {
          labels.push({
            node: box, place: 'inside', pxW: -box.w / 2 + 11, pyW: -box.h / 2 + 8,
            text: cl.label.toUpperCase(), sub: `${n} table${n === 1 ? '' : 's'}`,
            size: 11, weight: 700, family: DISPLAY, color: cl.color, subColor: '#8a93a8', subSize: 9,
            align: 'left', prio: 64, maxW: boxW - 24, boxId: box.id,
          });
        }
        cl.tables.forEach(([schema, table], j) => {
          const tid = `${schema}.${table}`;
          const t = tables.get(tid) || null;
          const ty = y0 + headH + rowH * j + rowH / 2 - 2;
          const node = {
            id: 'table:' + tid, type: 'table', shape: 'box', fixed: true,
            x: cx, y: ty, w: tableW, h: tableH, color: cl.color, cluster: cl.id,
            data: { tid, t, cl },
          };
          nodes.push(node); byId.set(node.id, node);
          if (compact) return;
          labels.push({
            node, place: 'inside', pxW: -tableW / 2 + 12, pyW: -7, text: truncate(shortTable(tid), 26),
            size: 11, weight: 500, family: MONO, color: '#e3e6ee', align: 'left', prio: 42,
            maxW: tableW - 86, tid, nid: node.id,
          });
          labels.push({
            node, place: 'inside', pxW: tableW / 2 - 8, pyW: -6, text: t ? fmtCompact(t.rows) : '—',
            size: 10, weight: 500, family: MONO, color: '#8a93a8', align: 'right', prio: 41,
            maxW: 60, tid, nid: node.id,
          });
        });
      });
      y0 += headH + maxN * rowH + 6 + rowGap;
    }
    let ji = 0;
    for (const [from, to, cond] of DATA_JOINS) {
      const a = byId.get('table:' + from), b = byId.get('table:' + to);
      if (!a || !b) continue;
      const sameCol = Math.abs(a.x - b.x) < 1;
      const sign = ji % 2 === 0 ? 1 : -1;
      edges.push({
        a, b, w: 1, color: '#19f3ff', baseAlpha: 0.2,
        curve: sameCol ? 0 : 0.09 * sign, bowX: sameCol ? 58 : 0, arrow: false,
        data: { from, to, cond }, type: 'join', eid: `${from}>${to}`, ji,
      });
      ji++;
    }
    return {
      kind: 'data', key: `data|${data.tables.size}|${compact ? 'c' : 'w'}`, compact, nodes, byId, edges, labels,
      bounds: boundsOf(nodes), fitPad: { x: 26, y: 26 }, minK: 0.16, maxK: 1.25,
    };
  }

  function buildScene() {
    if (state.tab === 'data') return buildDataScene(payload);
    if (state.view === 'class') return buildClassScene(payload, state.verb);
    if (state.view === 'file') return buildFileScene(payload);
    return buildMapScene(payload, state.verb);
  }

  /* ---------- drawing ---------- */

  const TAU = Math.PI * 2;
  let hover = null;           // { kind: 'node', node } | { kind: 'edge', edge }
  const pointer = { x: 0, y: 0 };

  function toScreen(wx, wy) {
    return { x: (wx - view.x) * view.k + size.w / 2, y: (wy - view.y) * view.k + size.h / 2 };
  }
  function toWorld(sx, sy) {
    return { x: (sx - size.w / 2) / view.k + view.x, y: (sy - size.h / 2) / view.k + view.y };
  }
  function roundRect(c, x, y, w, h, r) {
    const rr = Math.max(0, Math.min(r, w / 2, h / 2));
    c.beginPath();
    c.moveTo(x + rr, y);
    c.lineTo(x + w - rr, y);
    c.quadraticCurveTo(x + w, y, x + w, y + rr);
    c.lineTo(x + w, y + h - rr);
    c.quadraticCurveTo(x + w, y + h, x + w - rr, y + h);
    c.lineTo(x + rr, y + h);
    c.quadraticCurveTo(x, y + h, x, y + h - rr);
    c.lineTo(x, y + rr);
    c.quadraticCurveTo(x, y, x + rr, y);
    c.closePath();
  }
  function quadTangent(ax, ay, cx, cy, bx, by, t) {
    return Math.atan2(2 * (1 - t) * (cy - ay) + 2 * t * (by - cy), 2 * (1 - t) * (cx - ax) + 2 * t * (bx - cx));
  }
  function arrowHead(c, x, y, ang, sz, color) {
    c.save();
    c.translate(x, y);
    c.rotate(ang);
    c.beginPath();
    c.moveTo(0, 0);
    c.lineTo(-sz, -sz * 0.52);
    c.lineTo(-sz * 0.7, 0);
    c.lineTo(-sz, sz * 0.52);
    c.closePath();
    c.fillStyle = color;
    c.fill();
    c.restore();
  }
  function trimBox(px, py, tx, ty, hw, hh) {
    const dx = tx - px, dy = ty - py;
    if (!dx && !dy) return { x: px, y: py };
    const sx = dx !== 0 ? hw / Math.abs(dx) : Infinity;
    const sy = dy !== 0 ? hh / Math.abs(dy) : Infinity;
    const s = Math.min(sx, sy);
    return { x: px + dx * s, y: py + dy * s };
  }
  function curveGeom(e) {
    if (e.type === 'anchor') {
      return { a: { x: e.ax, y: e.ay }, c: { x: e.cx, y: e.cy }, b: { x: e.bx, y: e.by } };
    }
    const A = e.a, B = e.b;
    let cxp = (A.x + B.x) / 2, cyp = (A.y + B.y) / 2;
    const dx = B.x - A.x, dy = B.y - A.y;
    const len = Math.hypot(dx, dy) || 1;
    const off = (e.curve || 0) * len;
    let cx = cxp - (dy / len) * off, cy = cyp + (dx / len) * off;
    if (e.bowX) { cx += e.bowX; cy = cyp; }
    const C = { x: cx, y: cy };
    let a = { x: A.x, y: A.y }, b = { x: B.x, y: B.y };
    const trimA = (n, P, Q) => {
      if (n.shape === 'center') return trimBox(n.x, n.y, Q.x, Q.y, n.w / 2, n.h / 2);
      if (n.fixed) return { x: n.x, y: n.y };
      const d = Math.hypot(Q.x - n.x, Q.y - n.y) || 1;
      return { x: n.x + ((Q.x - n.x) / d) * n.r, y: n.y + ((Q.y - n.y) / d) * n.r };
    };
    a = trimA(A, C, C);
    b = trimA(B, C, C);
    return { a, c: C, b };
  }

  function labelScreen(lb) {
    if (lb.node) {
      const n = lb.node;
      const ns = toScreen(n.x, n.y);
      const half = (n.fixed ? n.w / 2 : n.r) * view.k;
      switch (lb.place) {
        case 'inside':
          return { sx: ns.x + (lb.pxW || 0) * view.k, sy: ns.y + (lb.pyW || 0) * view.k, align: lb.align || 'left' };
        case 'right':
          return { sx: ns.x + half + (lb.px ?? 8), sy: ns.y + (lb.py ?? 0), align: 'left' };
        case 'left':
          return { sx: ns.x - half - (lb.px ?? 8), sy: ns.y + (lb.py ?? 0), align: 'right' };
        case 'below':
          return { sx: ns.x + (lb.px ?? 0), sy: ns.y + half + (lb.py ?? 10), align: 'center' };
        case 'above':
          return { sx: ns.x + (lb.pxW || 0) * view.k, sy: ns.y - (n.fixed ? (n.h || 24) / 2 : n.r) * view.k - (lb.py ?? 6), align: lb.align || 'left' };
        default:
          return { sx: ns.x, sy: ns.y, align: lb.align || 'center' };
      }
    }
    const p = toScreen(lb.x, lb.y);
    return {
      sx: p.x + (lb.dx || 0) + (lb.worldDx || 0) * view.k,
      sy: p.y + (lb.dy || 0) + (lb.worldDy || 0) * view.k,
      align: lb.align || 'center',
    };
  }

  function focusSets() {
    const selNode = sel && scene ? scene.byId.get(sel) : null;
    const hovNode = hover?.kind === 'node' ? hover.node : null;
    const hovEdge = hover?.kind === 'edge' ? hover.edge : null;
    const activeNode = hovNode || selNode;
    const hotEdges = new Set();
    const lit = new Set();
    if (activeNode) lit.add(activeNode);
    if (hovEdge) hotEdges.add(hovEdge);
    if (scene) {
      for (const n of [hovNode, selNode]) {
        if (!n) continue;
        for (const e of scene.edges) {
          if (e.type === 'anchor') {
            if (e.anchor === n) { hotEdges.add(e); lit.add(e.anchor); }
          } else if (e.a === n || e.b === n) {
            hotEdges.add(e);
            if (e.a.type !== 'cluster') lit.add(e.a);
            if (e.b.type !== 'cluster') lit.add(e.b);
          }
        }
      }
    }
    if (hovEdge && hovEdge.type !== 'anchor') { lit.add(hovEdge.a); lit.add(hovEdge.b); }
    return { selNode, hovNode, hovEdge, activeNode, hotEdges, lit };
  }

  function draw() {
    if (!size.w || !size.h) return;
    const W = size.w, H = size.h, dpr = size.dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    if (!scene) return;
    const f = focusSets();
    ctx.save();
    ctx.setTransform(dpr * view.k, 0, 0, dpr * view.k, dpr * (W / 2 - view.x * view.k), dpr * (H / 2 - view.y * view.k));
    drawWorld(f);
    ctx.restore();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    drawScreen(f);
  }

  function drawWorld(f) {
    const k = view.k;
    const { nodes, edges } = scene;
    const { selNode, hovNode, activeNode, hovEdge, hotEdges } = f;
    const hasFocus = !!activeNode || !!hovEdge;

    // family ring guide (class view): anchors connect to this ring, clusters sit on it
    if (scene.kind === 'class' && scene.A > 1) {
      ctx.save();
      ctx.strokeStyle = 'rgba(138,147,168,.22)';
      ctx.lineWidth = 1.2 / k;
      ctx.setLineDash([5 / k, 6 / k]);
      ctx.beginPath();
      ctx.ellipse(0, 0, scene.Rx, scene.Ry, 0, 0, TAU);
      ctx.stroke();
      ctx.restore();
    }

    // edges: dim set first, hot set on top
    for (const pass of [0, 1]) {
      for (const e of edges) {
        const hot = hotEdges.has(e);
        if ((pass === 1) !== hot) continue;
        let alpha = e.baseAlpha ?? 0.4;
        let width;
        let arrow = !!e.arrow;
        if (e.type === 'anchor') {
          width = clamp(1 + Math.log10(e.w + 1) * 1.15, 1.2, 8);
          if (hot) { alpha = 0.95; width *= 1.35; }
          else if (hovEdge) alpha = 0.1;
          else if (activeNode && activeNode.type === 'anchor') alpha = 0.08;
        } else if (e.type === 'internal') {
          width = clamp(0.7 + Math.log10(e.w + 1) * 0.95, 0.8, 5.5);
          if (hot) { alpha = 0.9; arrow = true; width += 0.8; }
          else if (hasFocus) alpha = 0.03;
        } else if (e.type === 'family') {
          width = clamp(0.9 + Math.log10(e.w + 1) * 1.0, 1, 8);
          if (hot) { alpha = 0.95; width *= 1.55; }
          else if (hasFocus) alpha = 0.06;
        } else if (e.type === 'neighbour') {
          width = clamp(1.2 + Math.log10(e.w + 1) * 1.5, 1.4, 6.2);
          if (hot) alpha = 1;
          else if (hasFocus) alpha = 0.16;
        } else { // join
          width = hot ? 2.1 : 0.9;
          alpha = hot ? 0.95 : (hasFocus ? 0.045 : 0.16);
          arrow = hot;
        }
        if (e.self) {
          const a = e.a;
          const ang = Math.atan2(a.y, a.x) || 0;
          const lx = a.x + Math.cos(ang) * (a.r + 14), ly = a.y + Math.sin(ang) * (a.r + 14);
          ctx.globalAlpha = alpha;
          ctx.strokeStyle = e.color;
          ctx.lineWidth = width * 0.85;
          ctx.beginPath();
          ctx.arc(lx, ly, 9.5, 0, TAU);
          ctx.stroke();
          ctx.globalAlpha = 1;
          continue;
        }
        const g = curveGeom(e);
        ctx.globalAlpha = alpha;
        ctx.strokeStyle = e.color;
        ctx.lineWidth = width;
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(g.a.x, g.a.y);
        ctx.quadraticCurveTo(g.c.x, g.c.y, g.b.x, g.b.y);
        ctx.stroke();
        if (arrow) {
          const ang = quadTangent(g.a.x, g.a.y, g.c.x, g.c.y, g.b.x, g.b.y, 1);
          const sz = (e.type === 'family' ? 6 + Math.min(5, Math.log10(e.w + 1) * 1.4) : 6.5) * (hot ? 1.15 : 1);
          arrowHead(ctx, g.b.x, g.b.y, ang, sz, e.color);
        }
        ctx.globalAlpha = 1;
      }
    }

    // nodes
    for (const n of nodes) {
      const focused = n === hovNode || n === selNode || (n.type === 'pill' && edgeFocus === n.dir);
      const dim = hasFocus && !f.lit.has(n) && n.type !== 'pill' && n.type !== 'cluster';
      ctx.globalAlpha = dim ? (n.type === 'family' ? 0.62 : 0.34) : 1;
      if (n.shape === 'circle') {
        if (focused) {
          ctx.globalAlpha = dim ? 0.5 : 1;
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.r + 5, 0, TAU);
          ctx.fillStyle = rgba(n.color, 0.22);
          ctx.fill();
        }
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r, 0, TAU);
        ctx.fillStyle = n.color;
        ctx.fill();
        ctx.lineWidth = (focused ? 2.4 : 1.1) / k;
        ctx.strokeStyle = focused ? '#fcee0a' : 'rgba(8,9,13,.85)';
        ctx.stroke();
      } else if (n.shape === 'box') {
        const isCluster = n.type === 'cluster';
        roundRect(ctx, n.x - n.w / 2, n.y - n.h / 2, n.w, n.h, isCluster ? 8 : 5);
        ctx.fillStyle = isCluster ? 'rgba(13,16,24,.94)' : '#182030';
        ctx.fill();
        ctx.lineWidth = (focused ? 2.2 : 1) / k;
        ctx.strokeStyle = focused ? '#fcee0a' : (isCluster ? rgba(n.color, 0.5) : (n.type === 'table' && selNode && selNode !== n ? '#262c3d' : '#33405a'));
        ctx.stroke();
        if (n.type === 'table') {
          ctx.fillStyle = n.color;
          const bw = Math.max(2.5 / k, 2);
          roundRect(ctx, n.x - n.w / 2 + 3, n.y - n.h / 2 + 5, bw, n.h - 10, bw / 2);
          ctx.fill();
        } else if (isCluster) {
          ctx.fillStyle = n.color;
          ctx.fillRect(n.x - n.w / 2 + 8, n.y - n.h / 2, n.w - 16, Math.max(2 / k, 1.6));
        }
      } else if (n.shape === 'center') {
        roundRect(ctx, n.x - n.w / 2, n.y - n.h / 2, n.w, n.h, 7);
        ctx.fillStyle = '#fcee0a';
        ctx.fill();
        ctx.lineWidth = (focused ? 2.6 : 1.2) / k;
        ctx.strokeStyle = focused ? '#ffffff' : '#08090d';
        ctx.stroke();
      } else if (n.shape === 'anchor') {
        roundRect(ctx, n.x - n.w / 2, n.y - n.h / 2, n.w, n.h, 6);
        ctx.fillStyle = '#10131b';
        ctx.fill();
        ctx.lineWidth = (focused ? 2.2 : 1.2) / k;
        ctx.strokeStyle = focused ? '#fcee0a' : rgba(n.color, 0.75);
        ctx.stroke();
        ctx.fillStyle = n.color;
        ctx.beginPath();
        ctx.arc(n.x - n.w / 2 + 12, n.y, 4.2, 0, TAU);
        ctx.fill();
      } else if (n.shape === 'pill') {
        roundRect(ctx, n.x - n.w / 2, n.y - n.h / 2, n.w, n.h, n.h / 2);
        ctx.fillStyle = focused ? 'rgba(252,238,10,.14)' : 'rgba(25,243,255,.08)';
        ctx.fill();
        ctx.lineWidth = (focused ? 1.8 : 1.2) / k;
        ctx.strokeStyle = focused ? '#fcee0a' : '#19f3ff';
        if (!focused) ctx.setLineDash([5 / k, 4 / k]);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      ctx.globalAlpha = 1;
    }
  }
  function drawScreen(f) {
    const W = size.w, H = size.h, k = view.k, dpr = size.dpr;
    const { activeNode, hovNode, selNode, hotEdges } = f;
    if (!scene) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.textBaseline = 'alphabetic';

    // watermark for the class view (center stays free when there are several area clusters)
    if (scene.kind === 'class' && scene.A > 1 && payload) {
      const c = toScreen(0, 0);
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.font = `700 30px ${DISPLAY}`;
      ctx.fillStyle = 'rgba(227,230,238,.12)';
      ctx.fillText(String(payload.label || '').toUpperCase(), c.x, c.y - 8);
      ctx.font = `500 11px ${MONO}`;
      ctx.fillStyle = 'rgba(138,147,168,.62)';
      const sub = `${fmt(payload.inScope)} ${payload.inScope === 1 ? 'file' : 'files'} in scope · top ${fmt(payload.shown)} shown${payload.selfLinks ? ' · ' + fmtCompact(payload.selfLinks) + ' internal links' : ''}`;
      ctx.fillText(fitText(sub, Math.min(W - 16, 340)), c.x, c.y + 14);
      ctx.textBaseline = 'alphabetic';
    }

    // text inside fixed-shape nodes: anchors, pills, center
    for (const n of scene.nodes) {
      const focused = n === hovNode || n === selNode || (n.type === 'pill' && edgeFocus === n.dir);
      if (n.shape === 'anchor') {
        const bw = n.w * k, bh = n.h * k;
        if (bw < 78 || bh < 15) continue;
        const ns = toScreen(n.x, n.y);
        const e = n.data;
        ctx.font = `600 12px ${BODY}`;
        const nameMax = Math.max(20, bw - 32 - 42);
        ctx.fillStyle = focused ? '#fcee0a' : '#e3e6ee';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(fitText(e.label || e.family, nameMax), ns.x - bw / 2 + 21, ns.y + 0.5);
        ctx.font = `500 10px ${MONO}`;
        ctx.fillStyle = '#8a93a8';
        ctx.textAlign = 'right';
        ctx.fillText(fmtCompact(e.links), ns.x + bw / 2 - 8, ns.y + 0.5);
        ctx.textBaseline = 'alphabetic';
      } else if (n.shape === 'pill') {
        const bw = n.w * k, bh = n.h * k;
        if (bw < 40 || bh < 12) continue;
        const ns = toScreen(n.x, n.y);
        ctx.font = `600 ${clamp(11 * (bh / 22), 8, 11).toFixed(1)}px ${MONO}`;
        ctx.fillStyle = focused ? '#fcee0a' : '#19f3ff';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(fitText(`+${fmt(n.data.extra)} more`, Math.max(30, bw - 12)), ns.x, ns.y + 0.5);
        ctx.textBaseline = 'alphabetic';
      } else if (n.shape === 'center') {
        const ns = toScreen(n.x, n.y);
        const maxW = Math.max(60, n.w * k - 18);
        const fs = clamp(46 * k * 0.44, 9, 13.5);
        ctx.font = `700 ${fs.toFixed(1)}px ${BODY}`;
        ctx.fillStyle = '#08090d';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(fitText(baseName(n.data.name) || n.data.key, maxW), ns.x, ns.y + 0.6);
        ctx.textBaseline = 'alphabetic';
      }
    }

    // label candidates: scene labels (boosted when lit) + dynamic labels for the focused file item
    const candidates = [];
    for (const lb of scene.labels) {
      const c = { ...lb };
      if (lb.nid) {
        if (activeNode && lb.nid === activeNode.id) { c.prio = (c.prio || 20) + 120; c.color = '#fcee0a'; }
        else if (f.lit.has(scene.byId.get(lb.nid))) { c.prio = (c.prio || 20) + 70; c.color = '#ffffff'; }
      }
      if (lb.tid && activeNode) {
        const own = 'table:' + lb.tid;
        const touches = activeNode.id === own || hotEdges.size && [...hotEdges].some((e) => e.a && (e.a.id === own || e.b.id === own));
        if (activeNode.id === own) { c.prio = (c.prio || 40) + 120; c.color = '#fcee0a'; }
        else if (touches) { c.prio = (c.prio || 40) + 60; c.color = '#ffffff'; }
      }
      if (lb.areaLabel && payload && payload.area && lb.areaLabel === payload.area) { c.color = '#fcee0a'; c.prio = 58; }
      if (scene.kind === 'data' && c.prio > 100) {
        // keep the boosted labels readable at low zoom: allow a wider box
        c.maxWWorld = c.maxWWorld != null ? c.maxWWorld : (c.maxW || 120);
      }
      candidates.push(c);
    }
    if (scene.kind === 'class' && activeNode && activeNode.type === 'item') {
      const it = activeNode.data;
      candidates.push({
        node: activeNode, place: 'below', px: 0, py: 8, text: baseName(it.name) || it.k,
        sub: `${fmt(it.links)} ${it.links === 1 ? 'link' : 'links'} · out ${fmt(it.out)} · in ${fmt(it.in)} · ${it.area}`,
        size: 12, weight: 700, family: BODY, color: '#fcee0a', subColor: '#c3c9d8', subSize: 10,
        prio: 200, maxW: 260,
      });
      for (const id of f.lit) {
        const n = scene.byId.get(id);
        if (!n || n === activeNode || n.type !== 'item') continue;
        candidates.push({
          node: n, place: 'below', px: 0, py: 6, text: baseName(n.data.name) || n.data.k,
          size: 11, weight: 600, family: MONO, color: '#ffffff', prio: 160, maxW: 200,
        });
      }
    }
    if (scene.kind === 'class' && activeNode && activeNode.type === 'anchor') {
      // emphasise the ribbon target family name near the cluster
      const a = activeNode.data;
      candidates.push({
        x: activeNode.x, y: activeNode.y, dx: activeNode.dir === 'out' ? -96 : 96, dy: 0,
        text: activeNode.dir === 'out' ? `loads into ${a.label}` : `loaded by ${a.label}`,
        size: 11, weight: 600, family: MONO, color: '#fcee0a', align: activeNode.dir === 'out' ? 'right' : 'left',
        prio: 170, maxW: 180,
      });
    }
    if (scene.kind === 'file') {
      // section headers
      const outTop = payload.out.top || [], inTop = payload.in.top || [];
      const maxN = Math.max(outTop.length, inTop.length, 1);
      const headerY = scene.colY(0, maxN) - 46;
      const rx = payload.out, ix = payload.in;
      drawFreeText('→ LOADS', scene.X, headerY, 'center', `600 10px ${MONO}`, '#19f3ff');
      drawFreeText('← LOADED BY', -scene.X, headerY, 'center', `600 10px ${MONO}`, '#ff8a5c');
      if (!outTop.length) drawFreeText('no recorded links out', scene.X, 0, 'center', `500 11px ${MONO}`, '#8a93a8');
      if (!inTop.length) drawFreeText('no recorded links in', -scene.X, 0, 'center', `500 11px ${MONO}`, '#8a93a8');
      // neighbour labels are part of scene.labels
      if (rx.others > outTop.length && outTop.length === 0) drawFreeText(`+${fmt(rx.others - outTop.length)} more`, scene.X, 24, 'center', `500 11px ${MONO}`, '#19f3ff');
      if (ix.others > inTop.length && inTop.length === 0) drawFreeText(`+${fmt(ix.others - inTop.length)} more`, -scene.X, 24, 'center', `500 11px ${MONO}`, '#19f3ff');
    }

    candidates.sort((a, b) => (b.prio || 0) - (a.prio || 0));
    const placed = [];
    for (const c of candidates) drawLabel(c, placed, W, H);

    // compact data minimap (phones): name only the selected table
    if (scene.kind === 'data' && scene.compact && sel) {
      const n = scene.byId.get(sel);
      if (n && n.type === 'table') {
        const p = toScreen(n.x, n.y);
        const maxW = Math.max(40, n.w * view.k - 6);
        ctx.font = `600 10px ${MONO}`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        const label = fitText(shortTable(n.data.tid), maxW);
        ctx.lineWidth = 3;
        ctx.strokeStyle = 'rgba(8,9,13,.92)';
        ctx.strokeText(label, p.x, p.y);
        ctx.fillStyle = '#fcee0a';
        ctx.fillText(label, p.x, p.y);
        ctx.textAlign = 'left';
        ctx.textBaseline = 'alphabetic';
      }
    }
  }

  function fitText(text, maxW) {
    let t = String(text ?? '');
    if (ctx.measureText(t).width <= maxW) return t;
    while (t.length > 1 && ctx.measureText(t + '…').width > maxW) t = t.slice(0, -1);
    return t + '…';
  }

  function drawFreeText(text, wx, wy, align, font, color) {
    const p = toScreen(wx, wy);
    ctx.font = font;
    ctx.fillStyle = color;
    ctx.textAlign = align;
    ctx.textBaseline = 'middle';
    ctx.fillText(text, p.x, p.y);
    ctx.textBaseline = 'alphabetic';
  }

  function overlap(a, b) {
    return !(a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y);
  }

  function drawLabel(lb, placed, W, H) {
    const pos = labelScreen(lb);
    const size = lb.size || 12;
    const subSize = lb.subSize || 10;
    const maxW = lb.maxWWorld != null ? Math.max(28, lb.maxWWorld * view.k) : (lb.maxW || 0);
    const weight = lb.weight || 500;
    const fam = lb.family || BODY;
    // width of main line
    ctx.font = `${weight} ${size}px ${fam}`;
    let text = String(lb.text ?? '');
    let tw = ctx.measureText(text).width;
    if (maxW && tw > maxW) {
      while (text.length > 1 && ctx.measureText(text + '…').width > maxW) text = text.slice(0, -1);
      text += '…';
      tw = ctx.measureText(text).width;
    }
    let sub = '';
    let sw = 0;
    if (lb.sub) {
      ctx.font = `${weight >= 700 ? 500 : 400} ${subSize}px ${fam === BODY || fam === DISPLAY ? MONO : fam}`;
      sub = String(lb.sub);
      sw = ctx.measureText(sub).width;
      if (maxW && sw > maxW) {
        while (sub.length > 1 && ctx.measureText(sub + '…').width > maxW) sub = sub.slice(0, -1);
        sub += '…';
        sw = ctx.measureText(sub).width;
      }
    }
    const blockW = Math.max(tw, sw);
    let x = pos.sx;
    if (pos.align === 'center') x -= blockW / 2;
    else if (pos.align === 'right') x -= blockW;
    const y = pos.sy;
    const totalH = size + (sub ? subSize + 3 : 0);
    const box = { x: x - 3, y: y - 2, w: blockW + 6, h: totalH + 4 };
    if (box.x < 2 || box.y < 2 || box.x + box.w > W - 2 || box.y + box.h > H - 2) return false;
    for (const b of placed) if (overlap(box, b)) return false;
    placed.push(box);
    ctx.textBaseline = 'alphabetic';
    ctx.textAlign = 'left';
    ctx.font = `${weight} ${size}px ${fam}`;
    ctx.lineWidth = 3;
    ctx.strokeStyle = 'rgba(8,9,13,.85)';
    ctx.strokeText(text, x, y + size - 1);
    ctx.fillStyle = lb.color || '#e3e6ee';
    ctx.fillText(text, x, y + size - 1);
    if (sub) {
      ctx.font = `400 ${subSize}px ${fam === BODY || fam === DISPLAY ? MONO : fam}`;
      ctx.strokeText(sub, x, y + size + subSize + 1);
      ctx.fillStyle = lb.subColor || '#8a93a8';
      ctx.fillText(sub, x, y + size + subSize + 1);
    }
    return true;
  }

  /* ---------- hit testing ---------- */

  function hitTest(sx, sy) {
    if (!scene) return null;
    const k = view.k;
    let best = null;
    let bestScore = Infinity;
    for (const n of scene.nodes) {
      const p = toScreen(n.x, n.y);
      if (n.fixed) {
        const hw = (n.w * k) / 2, hh = (n.h * k) / 2;
        if (Math.abs(sx - p.x) <= hw + 2 && Math.abs(sy - p.y) <= hh + 2) {
          const score = n.w * n.h * (n.type === 'cluster' ? 50 : 1); // small boxes win over clusters
          if (score < bestScore) { best = { kind: 'node', node: n }; bestScore = score; }
        }
      } else {
        const rr = n.r * k + 5;
        const d = Math.hypot(sx - p.x, sy - p.y);
        if (d <= rr) {
          const score = d - rr; // nearest circle wins
          if (best && best.node.fixed) continue;
          if (score < bestScore) { best = { kind: 'node', node: n }; bestScore = score; }
        }
      }
    }
    if (best) return best;
    const activeNode = (hover?.kind === 'node' ? hover.node : null) || (sel ? scene.byId.get(sel) : null);
    for (const e of scene.edges) {
      if (e.self) continue;
      if (e.type === 'join') {
        if (!activeNode || !(e.a === activeNode || e.b === activeNode)) continue;
      } else if (e.type !== 'family' && e.type !== 'internal') continue;
      const g = curveGeom(e);
      const A = toScreen(g.a.x, g.a.y), C = toScreen(g.c.x, g.c.y), B = toScreen(g.b.x, g.b.y);
      for (let i = 2; i <= 11; i++) {
        const t = i / 13, u = 1 - t;
        const x = u * u * A.x + 2 * u * t * C.x + t * t * B.x;
        const y = u * u * A.y + 2 * u * t * C.y + t * t * B.y;
        if (Math.hypot(sx - x, sy - y) <= 7) return { kind: 'edge', edge: e };
      }
    }
    return null;
  }

  function sameHit(a, b) {
    if (a === b) return true;
    if (!a || !b || a.kind !== b.kind) return false;
    return a.kind === 'node' ? a.node === b.node : a.edge === b.edge;
  }

  /* ---------- side panel ---------- */

  const stat = (value, label) => `<div class="s-stat"><b>${value}</b><span>${esc(label)}</span></div>`;

  function explorerFileHref(key, cat) {
    return '/#/file/' + encodeURIComponent(key) + (cat && cat !== 'stock251' ? '?catalog=' + encodeURIComponent(cat) : '');
  }
  function explorerTableHref(tid) {
    const i = tid.indexOf('.');
    return '/#/table/' + encodeURIComponent(tid.slice(0, i)) + '/' + encodeURIComponent(tid.slice(i + 1));
  }
  function breakdownText(n) {
    const parts = [];
    for (const k of ['loads', 'embeds', 'container', 'other']) {
      if (Number(n[k]) > 0) parts.push(`${k} ${fmtCompact(n[k])}`);
    }
    return parts.join(' · ');
  }
  function famOpenBtn(cat, familyId) {
    const lab = familyLabel(cat, familyId);
    return `<button type="button" class="s-open" data-open-class="${esc(familyId)}" title="Open ${esc(lab)} class view" aria-label="Open ${esc(lab)} class view">→</button>`;
  }
  function famSelRow(cat, familyId, num, open = true) {
    const lab = familyLabel(cat, familyId);
    const col = familyColor(cat, familyId);
    return `<li class="s-rowline"><button type="button" class="s-row" data-sel="fam:${esc(familyId)}" title="Select ${esc(lab)}"><span class="sr-dot" style="background:${esc(col)}"></span><span class="sr-name">${esc(lab)}</span><span class="sr-num">${esc(num)}</span></button>${open ? famOpenBtn(cat, familyId) : ''}</li>`;
  }

  function mapSideHtml(map) {
    const fam = sel && sel.startsWith('fam:') ? map.families.find((f) => 'fam:' + f.id === sel) : null;
    if (fam) {
      const outs = map.edges.filter((e) => e.src === fam.id && e.dst !== fam.id).sort((a, b) => b.links - a.links);
      const ins = map.edges.filter((e) => e.dst === fam.id && e.src !== fam.id).sort((a, b) => b.links - a.links);
      return `
        <div class="s-kicker"><span class="s-dot" style="background:${esc(fam.color)}"></span>File type</div>
        <h2>${esc(fam.label)}</h2>
        <div class="s-sub">${esc(CAT_LABEL[map.catalog] || map.catalog)} · ${map.families.length} file types</div>
        <div class="s-stats">
          ${stat(fmt(fam.files), 'files')}
          ${stat(fmtCompact(fam.out), 'links out')}
          ${stat(fmtCompact(fam.in), 'links in')}
          ${stat(fmtCompact(fam.self), 'internal links')}
        </div>
        <div class="s-actions">
          <button type="button" class="btn btn-y sm" data-open-class="${esc(fam.id)}">Open class view →</button>
          <button type="button" class="btn ghost sm" data-map>← Whole map</button>
        </div>
        <h3 class="sh">Loads into <span>${outs.length} file type${outs.length === 1 ? '' : 's'}</span></h3>
        ${outs.length ? `<ul class="s-list">${outs.slice(0, 8).map((e) => famSelRow(map.catalog, e.dst, fmtCompact(e.links))).join('')}</ul>` : '<p class="s-note">No recorded links from this file type into other file types.</p>'}
        ${outs.length > 8 ? `<p class="s-note">Top 8 of ${outs.length}. Open the class view for the full list.</p>` : ''}
        <h3 class="sh">Loaded by <span>${ins.length} file type${ins.length === 1 ? '' : 's'}</span></h3>
        ${ins.length ? `<ul class="s-list">${ins.slice(0, 8).map((e) => famSelRow(map.catalog, e.src, fmtCompact(e.links))).join('')}</ul>` : '<p class="s-note">No recorded links from other file types into this one.</p>'}
        <p class="s-note">Double-click a dot on the map to open this file type's top files, or use the button above. A loop beside a dot marks links inside the same file type.</p>`;
    }
    const totals = map.totals;
    const fams = map.families.slice().sort((a, b) => b.files - a.files);
    const topEdges = map.edges.slice(0, 8);
    return `
      <div class="s-kicker">EDGEdb / Graph · ${esc(CAT_LABEL[map.catalog] || map.catalog)}</div>
      <h2>Whole database</h2>
      <div class="s-sub">${fmt(map.edges.length)} file-type pairs · built ${esc(new Date(map.generatedAt).toLocaleString())}</div>
      <div class="s-stats">
        ${stat(fmtCompact(totals.files), 'files')}
        ${stat(fmtCompact(totals.links), 'links')}
        ${stat(fmtCompact(totals.loads), 'loads')}
        ${stat(fmtCompact(totals.embeds), 'embeds')}
        ${stat(fmtCompact(totals.container), 'container')}
        ${stat(fmtCompact(totals.other), 'other links')}
      </div>
      <h3 class="sh">File types <span>by files</span></h3>
      <ul class="s-list">${fams.map((f) => famSelRow(map.catalog, f.id, fmt(f.files))).join('')}</ul>
      <h3 class="sh">Strongest links <span>between file types</span></h3>
      <ul class="s-list">${topEdges.map((e) => `<li class="s-rowline"><button type="button" class="s-row" data-open-class="${esc(e.src)}" title="Open ${esc(familyLabel(map.catalog, e.src))} class view"><span class="sr-dot" style="background:${esc(familyColor(map.catalog, e.src))}"></span><span class="sr-name">${esc(familyLabel(map.catalog, e.src))} → ${esc(familyLabel(map.catalog, e.dst))}</span><span class="sr-num">${fmtCompact(e.links)}</span></button></li>`).join('')}</ul>
      <p class="s-note">Click a dot to select its file type. Double-click a dot to list its top ${TOP_FILES} files by link count, grouped by folder area.</p>`;
  }

  function classSideHtml(p) {
    const famLabel = p.label || familyLabel(p.catalog, p.family);
    const selItem = sel && sel.startsWith('file:') ? p.items.find((it) => it.k === sel.slice(5)) : null;
    let selAnchor = null;
    if (sel && sel.startsWith('anchor:')) {
      const rest = sel.slice(7);
      const i = rest.indexOf(':');
      const dir = rest.slice(0, i), fam = rest.slice(i + 1);
      const e = (dir === 'out' ? p.targets : p.sources).find((x) => x.family === fam);
      if (e) selAnchor = { ...e, dir };
    }
    let html = `
      <div class="s-kicker"><span class="s-dot" style="background:${esc(p.color)}"></span>File type${p.area ? ' · area filter' : ''}</div>
      <h2>${esc(p.area || famLabel)}</h2>
      <div class="s-sub">${esc(famLabel)} · top ${TOP_FILES} files by links · ${esc(CAT_LABEL[p.catalog] || p.catalog)}</div>
      <div class="s-stats">
        ${stat(fmt(p.familyFiles), 'files in type')}
        ${stat(fmt(p.inScope), 'in scope')}
        ${stat(fmt(p.shown), 'shown')}
        ${stat(fmtCompact(p.selfLinks), 'internal links')}
      </div>
      <div class="s-actions">
        <button type="button" class="btn ghost sm" data-map>← Whole map</button>
        ${p.area ? '<button type="button" class="btn ghost sm" data-clear-area>Show all areas</button>' : ''}
      </div>`;
    if (selItem) {
      html += `<div class="s-block">
        <div class="s-kicker dim">Selected file</div>
        <p class="s-name">${esc(selItem.name || '(no name recorded)')}</p>
        <span class="s-key">${esc(selItem.k)}</span>
        <div class="s-tags"><span class="tag c">${fmt(selItem.out)} out</span><span class="tag c">${fmt(selItem.in)} in</span><span class="tag dim">${esc(selItem.area)}</span></div>
        <div class="s-actions">
          <button type="button" class="btn btn-y sm" data-open-file="${esc(selItem.k)}">Open file view →</button>
          <a class="btn ghost sm" href="${esc(explorerFileHref(selItem.k, p.catalog))}">Explorer ↗</a>
        </div>
      </div>`;
    }
    if (selAnchor) {
      const lab = selAnchor.label || familyLabel(p.catalog, selAnchor.family);
      const fm = mapFamily(p.catalog, selAnchor.family);
      html += `<div class="s-block">
        <div class="s-kicker dim">${selAnchor.dir === 'out' ? 'This file type loads into' : 'Loaded by'}</div>
        <h2 style="font-size:18px"><span class="s-dot" style="background:${esc(selAnchor.color || familyColor(p.catalog, selAnchor.family))};display:inline-block;margin-right:6px"></span>${esc(lab)}</h2>
        <div class="s-stats">
          ${stat(fmtCompact(selAnchor.links), 'links')}
          ${stat(fmtCompact(selAnchor.loads), 'loads')}
          ${stat(fmtCompact(selAnchor.embeds), 'embeds')}
          ${stat(fmtCompact(selAnchor.container), 'container')}
          ${stat(fmtCompact(selAnchor.other), 'other')}
          ${stat(fm ? fmt(fm.files) : '—', 'files in type')}
        </div>
        <div class="s-actions">
          <button type="button" class="btn btn-y sm" data-open-class="${esc(selAnchor.family)}">Open ${esc(lab)} →</button>
          <button type="button" class="btn ghost sm" data-clear-sel>Close</button>
        </div>
      </div>`;
    }
    if (p.shown === 0) {
      html += '<p class="s-note">No files in this file type are in this folder area. Pick another area below or show all areas.</p>';
    } else {
      html += `<h3 class="sh">Top files <span>by links</span></h3>
        <ul class="s-list">${p.items.slice(0, 10).map((it) => `<li class="s-rowline"><button type="button" class="s-row" data-sel="file:${esc(it.k)}" title="${esc(it.name || it.k)}"><span class="sr-name">${esc(baseName(it.name) || it.k)}</span><span class="sr-num">${fmt(it.links)}</span></button><button type="button" class="s-open" data-open-file="${esc(it.k)}" title="Open file view" aria-label="Open file view">→</button></li>`).join('')}</ul>
        ${p.items.length > 10 ? `<p class="s-note">Top 10 of ${fmt(p.shown)} drawn files. Click any dot on the map or use the search box for the rest.</p>` : ''}`;
    }
    // folder areas always list the whole file type, so an empty area filter is never a dead end
    html += `<h3 class="sh">Folder areas <span>${p.areas.length} in ${esc(famLabel)} · click to filter</span></h3>`;
    if (p.areas.length) {
      html += `<ul class="s-list">${p.areas.slice(0, 12).map((a) => `<li class="s-rowline"><button type="button" class="s-row" data-area="${esc(a.area)}" title="Show only ${esc(a.area)}"><span class="sr-name">${esc(a.area)}</span><span class="sr-num">${fmt(a.files)}</span></button></li>`).join('')}</ul>`;
      if (p.areas.length > 12) html += `<p class="s-note">Top 12 of ${p.areas.length} folder areas in the whole file type. Click one to filter the top ${TOP_FILES} to that area.</p>`;
    } else {
      html += '<p class="s-note">No folder areas recorded.</p>';
    }
    if (p.edgesTruncated) html += `<p class="s-note">Only the top ${fmt(p.edges.length)} internal links between drawn files are shown.</p>`;
    const anchorRow = (e, dir) => {
      const lab = e.label || familyLabel(p.catalog, e.family);
      const col = e.color || familyColor(p.catalog, e.family);
      return `<li class="s-rowline"><button type="button" class="s-row" data-anchor="${dir}:${esc(e.family)}" title="Select ribbon"><span class="sr-dot" style="background:${esc(col)}"></span><span class="sr-name">${esc(lab)}</span><span class="sr-num">${fmtCompact(e.links)}</span></button><button type="button" class="s-open" data-open-class="${esc(e.family)}" title="Open ${esc(lab)} class view" aria-label="Open ${esc(lab)} class view">→</button></li>`;
    };
    html += `<h3 class="sh">Loads into <span>${p.targets.length} file type${p.targets.length === 1 ? '' : 's'}</span></h3>`;
    html += p.targets.length ? `<ul class="s-list">${p.targets.map((e) => anchorRow(e, 'out')).join('')}</ul>` : `<p class="s-note">No recorded links from ${esc(famLabel)} into other file types.</p>`;
    html += `<h3 class="sh">Loaded by <span>${p.sources.length} file type${p.sources.length === 1 ? '' : 's'}</span></h3>`;
    html += p.sources.length ? `<ul class="s-list">${p.sources.map((e) => anchorRow(e, 'in')).join('')}</ul>` : `<p class="s-note">No recorded links from other file types into ${esc(famLabel)}.</p>`;
    html += `<p class="s-note">Each dot is one file, sized by its link count and grouped by folder area. Lines are links between the drawn files${p.selfLinks ? `; ${fmtCompact(p.selfLinks)} links stay inside ${esc(famLabel)}` : ''}. Right-side anchors are file types ${esc(famLabel)} loads into; left-side anchors load ${esc(famLabel)}. Click an anchor for its breakdown, double-click it to open that file type.</p>`;
    return html;
  }

  function edgeTableHtml(side, dir) {
    const top = side.top || [];
    const more = Math.max(0, Number(side.others || 0) - top.length);
    const label = dir === 'out' ? 'Files it loads' : 'Files that load it';
    let html = `<div class="s-block${edgeFocus === dir ? ' flash' : ''}" id="edges-${dir}">
      <h3 class="sh">${label} <span>${fmt(side.others)} ${side.others === 1 ? 'file' : 'files'} · ${fmt(side.links)} ${side.links === 1 ? 'link' : 'links'}</span></h3>`;
    if (!side.links) {
      return html + `<p class="s-note">No recorded links ${dir === 'out' ? 'out of' : 'into'} this key.</p></div>`;
    }
    html += '<table class="s-edges"><thead><tr><th>File</th><th>Links</th></tr></thead><tbody>';
    for (const nb of top) {
      const nm = nb.name ? baseName(nb.name) : nb.k;
      html += `<tr><td><button type="button" class="edge-link" data-open-file="${esc(nb.k)}" title="${esc(nb.name || nb.k)}">${esc(nm)}</button><span class="edge-key">${esc(nb.name || nb.k)}</span>${breakdownText(nb) ? `<span class="edge-key">${esc(breakdownText(nb))}</span>` : ''}</td><td class="n">${fmt(nb.links)}</td></tr>`;
    }
    html += '</tbody></table>';
    html += `<p class="s-note">${more > 0 ? `Top ${top.length} shown; ${fmt(more)} more file${more === 1 ? '' : 's'} not shown. ` : ''}${fmt(side.loads)} loads · ${fmt(side.embeds)} embeds · ${fmt(side.container)} container · ${fmt(side.other)} other.</p></div>`;
    return html;
  }

  function fileSideHtml(p) {
    const famLabel = familyLabel(p.catalog, p.family);
    const cls = p.classification;
    const tags = cls ? `<div class="s-tags"><span class="tag ${cls.closed ? 'r' : cls.review === 'explained' ? 'g' : 'y'}">${esc(cls.review || 'unreviewed')}</span>${cls.closed ? '<span class="tag r">closed</span>' : ''}${cls.kind ? `<span class="tag dim">${esc(cls.kind)}</span>` : ''}${cls.dataType ? `<span class="tag dim">${esc(cls.dataType)}</span>` : ''}</div>` : '';
    return `
      <div class="s-kicker"><span class="s-dot" style="background:${esc(familyColor(p.catalog, p.family))}"></span>File · ${esc(famLabel)}${p.ext ? ' · ' + esc(p.ext) : ''}</div>
      <h2 title="${esc(p.name || p.key)}">${esc(baseName(p.name) || p.key)}</h2>
      ${p.name ? `<p class="s-name">${esc(p.name)}</p>` : ''}
      <span class="s-key">${esc(p.key)}</span>
      ${tags}
      <div class="s-actions">
        <a class="btn btn-y sm" href="${esc(explorerFileHref(p.key, p.catalog))}">Open in explorer ↗</a>
        <button type="button" class="btn ghost sm" data-open-class="${esc(p.family)}">${esc(famLabel)} class →</button>
      </div>
      <div class="s-stats">
        ${stat(fmt(p.out.others), 'files it loads')}
        ${stat(fmt(p.out.links), 'links out')}
        ${stat(fmt(p.in.others), 'files that load it')}
        ${stat(fmt(p.in.links), 'links in')}
        ${stat(fmt(p.copies), 'archive copies')}
        ${stat(fmtBytes(p.storedBytes), 'stored size')}
      </div>
      ${cls && cls.explanation ? `<h3 class="sh">Explanation</h3><p class="s-note">${esc(cls.explanation)}</p>` : ''}
      ${edgeTableHtml(p.out, 'out')}
      ${edgeTableHtml(p.in, 'in')}
      <p class="s-note">${p.names > 1 ? `This key has ${fmt(p.names)} names; the one shown is the first alphabetically. ` : ''}The drawing shows the top 12 files on each side. Click a file on the drawing to open it${p.kind ? `. Inspection kind: ${esc(p.kind)}.` : '.'}</p>`;
  }

  function dataSideHtml() {
    const tables = dataCache?.data?.tables || new Map();
    let tid = sel && sel.startsWith('table:') ? sel.slice(6) : null;
    if (tid && !tables.has(tid)) tid = null;
    if (tid) {
      const t = tables.get(tid);
      let cl = null;
      for (const c of DATA_CLUSTERS) if (c.tables.some(([s, n]) => `${s}.${n}` === tid)) cl = c;
      const bytes = t.pgBytes ?? t.bytes ?? null;
      const joins = DATA_JOINS.filter(([a, b]) => a === tid || b === tid);
      const rows = joins.map(([a, b, cond]) => {
        const other = a === tid ? b : a;
        const dir = a === tid ? '→' : '←';
        return `<li class="s-rowline"><button type="button" class="s-row" data-table="${esc(other)}" title="Show ${esc(other)}"><span class="sr-name">${dir} ${esc(shortTable(other))}</span><span class="sr-num">${esc(cond)}</span></button></li>`;
      });
      return `
        <div class="s-kicker"><span class="s-dot" style="background:${esc(cl?.color || '#8a93a8')}"></span>Table${cl ? ' · ' + esc(cl.label) : ''}</div>
        <h2>${esc(shortTable(tid))}</h2>
        <span class="s-key">${esc(tid)}</span>
        <p class="s-note">${esc(DATA_DESC[tid] || '')}</p>
        <div class="s-stats">
          ${stat(fmt(t.rows), 'rows (estimate)')}
          ${stat(bytes != null ? fmtBytes(bytes) : '—', 'on disk')}
          ${stat(t.group === 'core' ? 'core' : 'lookup', 'group')}
          ${stat(String(joins.length), 'joins')}
        </div>
        ${t.srcFile ? `<p class="s-note">Source: <span class="mono">${esc(t.srcFile)}</span></p>` : ''}
        <div class="s-actions">
          <a class="btn btn-y sm" href="${esc(explorerTableHref(tid))}">Open table view ↗</a>
          <button type="button" class="btn ghost sm" data-table-clear>All tables</button>
        </div>
        <h3 class="sh">Joins <span>${joins.length}</span></h3>
        ${joins.length ? `<ul class="s-list">${rows.join('')}</ul>` : '<p class="s-note">This table has no recorded join to another table here.</p>'}
        <p class="s-note">→ means this table's key is used by the other table; ← means the other table is used here. Click a join to select that table on the map.</p>`;
    }
    let core = 0, lookup = 0, totalRows = 0, totalBytes = 0;
    for (const c of DATA_CLUSTERS) for (const [s, n] of c.tables) {
      const t = tables.get(`${s}.${n}`);
      if (t?.group === 'core') core++; else lookup++;
      if (t) { totalRows += Number(t.rows || 0); totalBytes += Number(t.pgBytes ?? t.bytes ?? 0); }
    }
    const clusters = DATA_CLUSTERS.map((cl) => {
      const rows = cl.tables.map(([s, n]) => {
        const id = `${s}.${n}`;
        const t = tables.get(id);
        return `<li class="s-rowline"><button type="button" class="s-row" data-table="${esc(id)}" title="${esc(DATA_DESC[id] || id)}"><span class="sr-dot" style="background:${esc(cl.color)}"></span><span class="sr-name">${esc(shortTable(id))}</span><span class="sr-num">${t ? fmtCompact(t.rows) : '—'}</span></button></li>`;
      }).join('');
      return `<h3 class="sh">${esc(cl.label)} <span>${cl.tables.length} table${cl.tables.length === 1 ? '' : 's'}</span></h3><ul class="s-list">${rows}</ul>`;
    }).join('');
    return `
      <div class="s-kicker">EDGEdb / Data map</div>
      <h2>Tables behind the graph</h2>
      <div class="s-sub">${core} core tables · ${lookup} lookup tables · ${DATA_JOINS.length} joins · ${esc(CAT_LABEL[state.cat] || state.cat)} files map</div>
      <div class="s-stats">
        ${stat(fmt(core + lookup), 'tables')}
        ${stat(fmtCompact(totalRows), 'rows (est.)')}
        ${stat(fmtBytes(totalBytes), 'on disk')}
        ${stat(String(DATA_JOINS.length), 'joins')}
      </div>
      <p class="s-note">The file map is built from six core tables: names, edges, providers, inspections, sources and catalogs. The other core tables hold decoded scenes, quests, world data, motion studies, documents and explanations. Six lookup tables carry TweakDB names, scripts and materials. Row counts are planner estimates. Click a table for its detail and joins.</p>
      ${clusters}`;
  }

  let loadingText = 'Loading…';
  function renderSide() {
    if (loading) { sideEl.innerHTML = `<div class="s-loading">${esc(loadingText)}</div>`; return; }
    if (loadError) {
      sideEl.innerHTML = `<div class="s-err"><div class="s-kicker dim">Graph</div><h2>Could not load</h2><p>${esc(loadError)}</p><button type="button" class="btn ghost sm" data-retry>Try again</button></div>`;
      return;
    }
    if (!payload) { sideEl.innerHTML = ''; return; }
    if (state.tab === 'data') sideEl.innerHTML = dataSideHtml();
    else if (state.view === 'class') sideEl.innerHTML = classSideHtml(payload);
    else if (state.view === 'file') sideEl.innerHTML = fileSideHtml(payload);
    else sideEl.innerHTML = mapSideHtml(payload);
  }

  /* ---------- tooltip ---------- */

  function tipRows(rows) {
    return rows.map(([k, v]) => `<div class="tt-row"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join('');
  }
  function breakdownRows(o) {
    return [['Links', fmt(o.links)], ['Loads', fmt(o.loads)], ['Embeds', fmt(o.embeds)], ['Container', fmt(o.container)], ['Other', fmt(o.other)]];
  }
  function snapName(key) {
    const n = scene?.byId.get('file:' + key);
    return n?.data?.name ? baseName(n.data.name) : key;
  }
  function tipHtml() {
    if (!hover || !scene) return '';
    if (hover.kind === 'edge') {
      const e = hover.edge;
      if (e.type === 'join') {
        return `<div class="tt-title">${esc(shortTable(e.data.from))} → ${esc(shortTable(e.data.to))}</div><div class="tt-sub">join on ${esc(e.data.cond)}</div>`;
      }
      if (e.type === 'family') {
        const a = e.a.data, b = e.b.data;
        return `<div class="tt-title">${esc(a.label)} → ${esc(b.label)}</div><div class="tt-sub">${e.a === e.b ? 'links inside this file type' : 'links between file types'}</div>${tipRows(breakdownRows(e.data))}`;
      }
      if (e.type === 'internal') {
        return `<div class="tt-title">${esc(snapName(e.data.src))} → ${esc(snapName(e.data.dst))}</div><div class="tt-sub">link between these two files</div>${tipRows(breakdownRows(e.data))}`;
      }
      if (e.type === 'neighbour') {
        const nb = e.data;
        const out = e.dir === 'out';
        return `<div class="tt-title">${out ? 'This file → ' + esc(baseName(nb.name) || nb.k) : esc(baseName(nb.name) || nb.k) + ' → this file'}</div><div class="tt-sub">${esc(nb.name || nb.k)}</div>${tipRows(breakdownRows(nb))}`;
      }
    }
    const n = hover.node;
    if (n.type === 'family') {
      const f = n.data;
      return `<div class="tt-title">${esc(f.label)}</div><div class="tt-sub">${fmt(f.files)} files</div>${tipRows([['Links out', fmtCompact(f.out)], ['Links in', fmtCompact(f.in)], ['Internal', fmtCompact(f.self)]])}`;
    }
    if (n.type === 'item') {
      const it = n.data;
      return `<div class="tt-title">${esc(baseName(it.name) || it.k)}</div><div class="tt-sub">${esc(it.name || it.k)}</div>${tipRows([['Out', fmt(it.out)], ['In', fmt(it.in)], ['Links', fmt(it.links)], ['Area', it.area]])}`;
    }
    if (n.type === 'anchor') {
      const e = n.data;
      return `<div class="tt-title">${esc(e.label || e.family)}</div><div class="tt-sub">${e.dir === 'out' ? 'This file type loads into it' : 'It loads this file type'} · click for details, double-click to open</div>${tipRows(breakdownRows(e))}`;
    }
    if (n.type === 'neighbour') {
      const nb = n.data;
      return `<div class="tt-title">${esc(baseName(nb.name) || nb.k)}</div><div class="tt-sub">${esc(nb.name || nb.k)}</div>${tipRows(breakdownRows(nb))}<div class="tt-sub">Click to open this file</div>`;
    }
    if (n.type === 'center') {
      const p = n.data;
      return `<div class="tt-title">${esc(p.name || p.key)}</div><div class="tt-sub">${esc(p.key)}</div>${tipRows([['Links out', fmt(p.out.links)], ['Links in', fmt(p.in.links)]])}`;
    }
    if (n.type === 'pill') {
      const side = payload?.[n.dir] || {};
      return `<div class="tt-title">+${fmt(n.data.extra)} more file${n.data.extra === 1 ? '' : 's'}</div><div class="tt-sub">${fmt(side.others)} files and ${fmt(side.links)} links in total. Click to open the connections table.</div>`;
    }
    if (n.type === 'table') {
      const { tid, t } = n.data;
      return `<div class="tt-title">${esc(tid)}</div><div class="tt-sub">${esc(DATA_DESC[tid] || '')}</div>${t ? tipRows([['Rows (est.)', fmt(t.rows)], ['On disk', fmtBytes(t.pgBytes ?? t.bytes ?? 0)]]) : ''}<div class="tt-sub">Click for detail and joins</div>`;
    }
    if (n.type === 'cluster') {
      return `<div class="tt-title">${esc(n.data.label)}</div><div class="tt-sub">${n.data.tables.length} tables</div>`;
    }
    return '';
  }

  function positionTip() {
    if (tipEl.hidden) return;
    const tw = tipEl.offsetWidth, th = tipEl.offsetHeight;
    let x = pointer.x + 16, y = pointer.y + 16;
    if (x + tw > size.w - 8) x = pointer.x - tw - 14;
    if (y + th > size.h - 8) y = pointer.y - th - 14;
    tipEl.style.left = clamp(x, 6, Math.max(6, size.w - tw - 6)) + 'px';
    tipEl.style.top = clamp(y, 6, Math.max(6, size.h - th - 6)) + 'px';
  }
  function renderTip() {
    const html = tipHtml();
    if (!html) { closeTip(); return; }
    tipEl.innerHTML = html;
    tipEl.hidden = false;
    positionTip();
  }
  function closeTip() {
    tipEl.hidden = true;
    tipEl.innerHTML = '';
  }
  function setHover(hit) {
    if (sameHit(hit, hover)) { if (hit) { renderTip(); } return; }
    hover = hit;
    canvas.classList.toggle('pointing', !!hit);
    renderTip();
    draw();
  }

  /* ---------- crumbs, chips, legend, status ---------- */

  function renderCrumbs() {
    if (state.tab === 'data') {
      const tid = sel && sel.startsWith('table:') ? sel.slice(6) : null;
      crumbsEl.innerHTML = '<span class="crumb-now">Data tables</span>' + (tid ? `<span class="crumb-sep">/</span><span class="crumb-now">${esc(shortTable(tid))}</span>` : '');
      return;
    }
    const parts = [];
    if (state.view === 'map') {
      parts.push(`<span class="crumb-now">${esc(CAT_LABEL[state.cat])} · all files</span>`);
    } else if (state.view === 'class' && state.family) {
      parts.push('<button type="button" class="crumb" data-crumb="map">All files</button>');
      parts.push('<span class="crumb-sep">/</span>');
      const label = familyLabel(state.cat, state.family);
      if (state.area) {
        parts.push(`<button type="button" class="crumb" data-crumb="class">${esc(label)}</button>`);
        parts.push('<span class="crumb-sep">/</span>');
        parts.push(`<span class="crumb-area">${esc(state.area)}<button type="button" data-crumb="clear-area" aria-label="Clear area filter" title="Clear area filter">×</button></span>`);
      } else {
        parts.push(`<span class="crumb-now">${esc(label)}</span>`);
      }
    } else if (state.view === 'file') {
      parts.push('<button type="button" class="crumb" data-crumb="map">All files</button>');
      const fam = payload?.family;
      if (fam) {
        parts.push('<span class="crumb-sep">/</span>');
        parts.push(`<button type="button" class="crumb" data-crumb="family" data-family="${esc(fam)}">${esc(familyLabel(state.cat, fam))}</button>`);
      }
      parts.push('<span class="crumb-sep">/</span>');
      const nm = payload?.name ? baseName(payload.name) : state.key;
      parts.push(`<span class="crumb-now" title="${esc(payload?.name || state.key)}">${esc(truncate(nm, 34))}</span>`);
    }
    crumbsEl.innerHTML = parts.join('');
  }

  function renderChips() {
    const show = state.tab === 'files' && state.view !== 'file';
    chipsEl.innerHTML = '';
    chipsEl.hidden = !show;
    if (!show) return;
    const map = mapCache.get(state.cat)?.data || null;
    for (const v of VERBS) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'chip';
      btn.dataset.verb = v.id;
      btn.setAttribute('aria-pressed', state.verb === v.id ? 'true' : 'false');
      const count = map ? (v.id === 'all' ? map.totals.links : map.totals[v.id]) : null;
      btn.innerHTML = `<span class="cdot" style="background:${v.color}"></span>${esc(v.label)}${count != null ? `<span class="cn">${fmtCompact(count)}</span>` : ''}`;
      chipsEl.appendChild(btn);
    }
  }

  function renderLegend() {
    if (state.tab === 'data') {
      legendEl.innerHTML = '<span><i style="background:#19f3ff;border-radius:0"></i>line = join on matching keys</span><span>click a table for detail</span>';
    } else if (state.view === 'file') {
      legendEl.innerHTML = VERBS.slice(1).map((v) => `<span><i style="background:${v.color}"></i>${v.label.toLowerCase()}</span>`).join('') + '<span>line colour = main link type</span>';
    } else if (state.view === 'class') {
      legendEl.innerHTML = VERBS.slice(1).map((v) => `<span><i style="background:${v.color}"></i>${v.label.toLowerCase()}</span>`).join('') + '<span>click a file to select</span>';
    } else {
      legendEl.innerHTML = '<span>dot size = files</span><span>line width = links</span><span>click to select · double-click to open</span>';
    }
  }

  function setStatus(text, isErr = false) {
    if (!text) { statusEl.hidden = true; statusEl.textContent = ''; statusEl.classList.remove('err'); return; }
    statusEl.hidden = false;
    statusEl.textContent = text;
    statusEl.classList.toggle('err', isErr);
  }

  /* ---------- render pipeline ---------- */

  function syncChrome() {
    document.querySelectorAll('.gmap-seg [data-cat]').forEach((b) => b.classList.toggle('active', b.dataset.cat === state.cat));
    document.querySelectorAll('.gmap-seg [data-tab]').forEach((b) => {
      const on = b.dataset.tab === state.tab;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    const canBack = state.tab === 'data' ? !!sel : state.view !== 'map';
    backBtn.disabled = !canBack;
    backBtn.style.opacity = canBack ? '' : '.4';
  }

  function updateHeading() {
    if (state.tab === 'data') {
      headingEl.textContent = 'Data map';
      document.title = 'Data · Graph · EDGEdb';
    } else if (state.view === 'class') {
      const l = familyLabel(state.cat, state.family) || 'File type';
      headingEl.textContent = l;
      document.title = `${l} · Graph · EDGEdb`;
    } else if (state.view === 'file') {
      const nm = truncate(baseName(payload?.name || '') || payload?.key || state.key || 'File', 26);
      headingEl.textContent = nm;
      document.title = `${nm} · Graph · EDGEdb`;
    } else {
      headingEl.textContent = 'Database map';
      document.title = 'Graph · EDGEdb';
    }
  }

  function loadingMessage() {
    if (state.tab === 'data') return 'Loading tables and joins…';
    const mapEntry = mapCache.get(state.cat);
    if (!mapEntry?.data) {
      return state.cat === 'stock251'
        ? 'Building the Stock 2.51 map…'
        : 'Building the Stock 2.5 map. The first load takes about 15 seconds…';
    }
    if (state.view === 'class') return `Loading ${familyLabel(state.cat, state.family) || 'file type'} top files…`;
    if (state.view === 'file') return 'Loading file links…';
    return 'Loading map…';
  }

  function statusText() {
    if (state.tab === 'data') {
      const n = DATA_CLUSTERS.reduce((s, c) => s + c.tables.length, 0);
      return `${n} tables (32 core + 6 lookups) · ${DATA_JOINS.length} joins · click a table for detail`;
    }
    if (state.view === 'class' && payload) {
      return `${fmt(payload.inScope)} ${payload.inScope === 1 ? 'file' : 'files'} in scope · top ${fmt(payload.shown)} drawn${payload.area ? ' · area: ' + payload.area : ''}`;
    }
    if (state.view === 'file' && payload) {
      const oN = payload.out.others, iN = payload.in.others;
      return `${fmt(oN)} ${oN === 1 ? 'file' : 'files'} loaded (${fmt(payload.out.links)} ${payload.out.links === 1 ? 'link' : 'links'}) · ${fmt(iN)} ${iN === 1 ? 'file' : 'files'} ${iN === 1 ? 'loads' : 'load'} it (${fmt(payload.in.links)} ${payload.in.links === 1 ? 'link' : 'links'})`;
    }
    if (payload?.totals) {
      return `${fmtCompact(payload.totals.files)} files · ${fmtCompact(payload.totals.links)} links · ${payload.edges.length} file-type pairs`;
    }
    return '';
  }

  function scrollSideBlock(dir) {
    const el = sideEl.querySelector('#edges-' + dir);
    if (el) el.scrollIntoView({ block: 'nearest' });
  }

  function fitView() {
    if (!scene || !size.w || !size.h) { draw(); return; }
    const b = scene.bounds;
    const bw = Math.max(1, b.maxX - b.minX), bh = Math.max(1, b.maxY - b.minY);
    let padX = scene.fitPad?.x ?? 44, padY = scene.fitPad?.y ?? 44;
    if (scene.kind === 'file' && size.w < 760) { padX = 14; padY = 34; }
    const k = clamp(Math.min((size.w - padX * 2) / bw, (size.h - padY * 2) / bh), scene.minK ?? 0.16, scene.maxK ?? 1.4);
    view.k = k;
    view.x = (b.minX + b.maxX) / 2;
    view.y = (b.minY + b.maxY) / 2;
    userMoved = false;
    draw();
  }

  async function finishRender(seq) {
    if (seq !== renderSeq) return;
    loading = false;
    loadError = null;
    scene = buildScene();
    const same = scene.key === lastSceneKey;
    if (!same) { lastSceneKey = scene.key; userMoved = false; }
    if (sel && !scene.byId.has(sel)) sel = null;
    if (!userMoved) fitView(); else draw();
    updateHeading();
    renderCrumbs();
    renderLegend();
    renderChips();
    renderSide();
    syncChrome();
    setStatus(statusText(), false);
    if (edgeFocus) scrollSideBlock(edgeFocus);
  }

  async function render() {
    const seq = ++renderSeq;
    hover = null;
    closeTip();
    loading = true;
    loadError = null;
    loadingText = loadingMessage();
    syncChrome();
    updateHeading();
    renderCrumbs();
    renderLegend();
    renderChips();
    renderSide();
    setStatus(loadingText, false);
    try {
      if (state.tab === 'data') {
        const entry = await getDataTables();
        if (seq !== renderSeq) return;
        if (entry.error) throw new Error(entry.error);
        payload = entry.data;
        await finishRender(seq);
        return;
      }
      const mapEntry = await getMap(state.cat);
      if (seq !== renderSeq) return;
      if (mapEntry.error) throw new Error(mapEntry.error);
      const map = mapEntry.data;
      if (state.view === 'class') {
        renderChips();
        const entry = await getClass(state.cat, state.family, state.area);
        if (seq !== renderSeq) return;
        if (entry.error) throw new Error(entry.error);
        payload = entry.data;
      } else if (state.view === 'file') {
        const entry = await getFile(state.cat, state.key);
        if (seq !== renderSeq) return;
        if (entry.error) throw new Error(entry.error);
        payload = entry.data;
      } else {
        payload = map;
      }
      await finishRender(seq);
    } catch (err) {
      if (seq !== renderSeq) return;
      loading = false;
      payload = null;
      loadError = err?.message || 'Unknown error';
      scene = null;
      lastSceneKey = '';
      setStatus(loadError, true);
      updateHeading();
      renderCrumbs();
      renderLegend();
      renderChips();
      renderSide();
      syncChrome();
      draw();
    }
  }

  function retry() {
    if (state.tab === 'data') dataCache = null;
    for (const cache of [mapCache, classCache, fileCache]) {
      for (const [k, v] of cache) if (v.error) cache.delete(k);
    }
    render();
  }

  function goUp() {
    if (state.tab === 'data') {
      if (sel) { sel = null; renderSide(); renderCrumbs(); syncChrome(); draw(); }
      return;
    }
    if (state.view === 'file') {
      const fam = payload?.family;
      if (fam) go({ view: 'class', family: fam, area: null });
      else go({ view: 'map' });
    } else if (state.view === 'class') {
      if (state.area) go({ view: 'class', family: state.family, area: null });
      else go({ view: 'map' });
    }
  }

  function selectNode(id) {
    sel = sel === id ? null : id;
    edgeFocus = null;
    syncChrome();
    renderSide();
    renderCrumbs();
    draw();
  }

  /* ---------- canvas interaction ---------- */

  const drag = { down: false, moved: false, x0: 0, y0: 0, lx: 0, ly: 0, id: null };

  function handleClick(hit) {
    if (!hit) {
      if (sel) { sel = null; edgeFocus = null; syncChrome(); renderSide(); renderCrumbs(); draw(); }
      return;
    }
    if (hit.kind === 'edge') return;
    const n = hit.node;
    if (n.type === 'neighbour') { go({ tab: 'files', view: 'file', key: n.data.k }); return; }
    if (n.type === 'pill') {
      edgeFocus = edgeFocus === n.dir ? null : n.dir;
      renderSide();
      draw();
      if (edgeFocus) scrollSideBlock(edgeFocus);
      return;
    }
    if (n.type === 'cluster') return;
    selectNode(n.id);
  }

  function bindCanvas() {
    canvas.addEventListener('pointerdown', (e) => {
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      drag.down = true; drag.moved = false;
      drag.x0 = drag.lx = e.clientX; drag.y0 = drag.ly = e.clientY;
      drag.id = e.pointerId;
      try { canvas.setPointerCapture(e.pointerId); } catch { /* ignore */ }
    });
    canvas.addEventListener('pointermove', (e) => {
      const rect = canvas.getBoundingClientRect();
      pointer.x = e.clientX - rect.left;
      pointer.y = e.clientY - rect.top;
      if (drag.down) {
        if (!drag.moved && Math.hypot(e.clientX - drag.x0, e.clientY - drag.y0) > 4) {
          drag.moved = true;
          canvas.classList.add('dragging');
          setHover(null);
          closeTip();
        }
        if (drag.moved) {
          view.x -= (e.clientX - drag.lx) / view.k;
          view.y -= (e.clientY - drag.ly) / view.k;
          userMoved = true;
          drag.lx = e.clientX; drag.ly = e.clientY;
          draw();
        }
        return;
      }
      if (e.pointerType === 'touch') return;
      setHover(hitTest(pointer.x, pointer.y));
    });
    function endDrag(e) {
      if (!drag.down) return;
      const wasDrag = drag.moved;
      drag.down = false; drag.moved = false; drag.id = null;
      canvas.classList.remove('dragging');
      try { canvas.releasePointerCapture(e.pointerId); } catch { /* ignore */ }
      if (wasDrag) return;
      const rect = canvas.getBoundingClientRect();
      handleClick(hitTest(e.clientX - rect.left, e.clientY - rect.top));
    }
    canvas.addEventListener('pointerup', endDrag);
    canvas.addEventListener('pointercancel', () => { drag.down = false; drag.moved = false; canvas.classList.remove('dragging'); });
    canvas.addEventListener('pointerleave', () => { if (!drag.down) { setHover(null); closeTip(); } });
    canvas.addEventListener('dblclick', (e) => {
      const rect = canvas.getBoundingClientRect();
      const hit = hitTest(e.clientX - rect.left, e.clientY - rect.top);
      if (!hit || hit.kind !== 'node') return;
      const n = hit.node;
      if (n.type === 'family') go({ tab: 'files', view: 'class', family: n.data.id, area: null });
      else if (n.type === 'anchor') go({ tab: 'files', view: 'class', family: n.family, area: null });
      else if (n.type === 'item' || n.type === 'neighbour') go({ tab: 'files', view: 'file', key: n.data.k });
      else if (n.type === 'pill') {
        edgeFocus = n.dir; renderSide(); draw(); scrollSideBlock(edgeFocus);
      }
    });
    canvas.addEventListener('wheel', (e) => {
      e.preventDefault();
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left, my = e.clientY - rect.top;
      const before = toWorld(mx, my);
      const unit = e.deltaMode === 1 ? 18 : 1;
      const factor = Math.exp(-e.deltaY * unit * 0.0014);
      zoomAt(mx, my, before, factor);
    }, { passive: false });
  }

  function zoomAt(mx, my, before, factor) {
    view.k = clamp(view.k * factor, 0.12, 6);
    view.x = before.x - (mx - size.w / 2) / view.k;
    view.y = before.y - (my - size.h / 2) / view.k;
    userMoved = true;
    hover = null;
    closeTip();
    canvas.classList.remove('pointing');
    draw();
  }
  function zoomCenter(factor) {
    zoomAt(size.w / 2, size.h / 2, { x: view.x, y: view.y }, factor);
  }

  function resize() {
    const r = stage.getBoundingClientRect();
    const w = Math.max(1, Math.round(r.width)), h = Math.max(1, Math.round(r.height));
    const dpr = Math.min(2.5, window.devicePixelRatio || 1);
    if (w === size.w && h === size.h && dpr === size.dpr) return;
    size.w = w; size.h = h; size.dpr = dpr;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    if (scene && payload) {
      scene = buildScene();
      if (!userMoved) fitView(); else draw();
    } else {
      draw();
    }
  }

  function syncNavHeight() {
    if (navstack) shell.style.setProperty('--navh', navstack.offsetHeight + 'px');
  }

  /* ---------- DOM events ---------- */

  function bindUi() {
    document.querySelectorAll('.gmap-seg [data-cat]').forEach((b) => b.addEventListener('click', () => {
      if (state.cat !== b.dataset.cat) go({ cat: b.dataset.cat });
    }));
    document.querySelectorAll('.gmap-seg [data-tab]').forEach((b) => b.addEventListener('click', () => {
      const tab = b.dataset.tab;
      if (tab === state.tab) return;
      go({ tab });
    }));
    backBtn.addEventListener('click', goUp);
    fitBtn.addEventListener('click', () => fitView());
    zoomInBtn.addEventListener('click', () => zoomCenter(1.3));
    zoomOutBtn.addEventListener('click', () => zoomCenter(1 / 1.3));

    crumbsEl.addEventListener('click', (ev) => {
      const b = ev.target.closest('[data-crumb]');
      if (!b) return;
      const what = b.dataset.crumb;
      if (what === 'map') go({ tab: 'files', view: 'map' });
      else if (what === 'class') go({ tab: 'files', view: 'class', family: state.family, area: null });
      else if (what === 'family') go({ tab: 'files', view: 'class', family: b.dataset.family, area: null });
      else if (what === 'clear-area') go({ tab: 'files', view: 'class', family: state.family, area: null });
    });

    chipsEl.addEventListener('click', (ev) => {
      const b = ev.target.closest('[data-verb]');
      if (!b || b.dataset.verb === state.verb) return;
      go({ verb: b.dataset.verb });
    });

    sideEl.addEventListener('click', (ev) => {
      const btn = ev.target.closest('button, a');
      if (!btn || !sideEl.contains(btn)) return;
      const d = btn.dataset;
      if (d.sel) { selectNode(d.sel); return; }
      if (d.openClass) { go({ tab: 'files', view: 'class', family: d.openClass, area: null }); return; }
      if (d.openFile) { go({ tab: 'files', view: 'file', key: d.openFile }); return; }
      if ('area' in d) { go({ tab: 'files', view: 'class', family: state.family, area: d.area }); return; }
      if ('clearArea' in d) { go({ tab: 'files', view: 'class', family: state.family, area: null }); return; }
      if ('map' in d) { go({ tab: 'files', view: 'map' }); return; }
      if (d.anchor) {
        const i = d.anchor.indexOf(':');
        selectNode(`anchor:${d.anchor.slice(0, i)}:${d.anchor.slice(i + 1)}`);
        return;
      }
      if (d.table) { selectNode('table:' + d.table); return; }
      if ('tableClear' in d || 'clearSel' in d) {
        sel = null; edgeFocus = null; syncChrome(); renderSide(); renderCrumbs(); draw();
        return;
      }
      if ('retry' in d) { retry(); return; }
    });

    /* search box */
    searchEl.addEventListener('input', () => {
      clearTimeout(searchState.timer);
      searchState.timer = setTimeout(runSearch, 180);
    });
    searchEl.addEventListener('focus', () => { if (searchEl.value.trim()) runSearch(); });
    searchEl.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        if (!searchState.open) runSearch();
        if (!searchState.items.length) return;
        e.preventDefault();
        const n = searchState.items.length;
        searchState.active = e.key === 'ArrowDown'
          ? (searchState.active + 1) % n
          : (searchState.active - 1 + n) % n;
        renderResults();
      } else if (e.key === 'Enter') {
        e.preventDefault();
        clearTimeout(searchState.timer);
        const q = searchEl.value.trim();
        if (!q) return;
        if (!searchState.open || searchState.q !== q) {
          runSearch();
          if (/^[A-Za-z][A-Za-z0-9_.-]*:\S+$/.test(q) && searchState.items.length) openSearchItem(searchState.items[0]);
          return;
        }
        const it = searchState.items[searchState.active] || searchState.items[0];
        if (it) openSearchItem(it);
        else if (q) { closeResults(); location.href = '/#/search?q=' + encodeURIComponent(q); }
      } else if (e.key === 'Escape') {
        closeResults();
        searchEl.blur();
      }
    });
    resultsEl.addEventListener('mousedown', (e) => {
      const it = e.target.closest('[data-si]');
      if (!it) return;
      e.preventDefault();
      openSearchItem(searchState.items[Number(it.dataset.si)]);
    });
    document.addEventListener('click', (e) => {
      if (!e.target.closest('.gmap-search-wrap')) closeResults();
    });
    document.addEventListener('keydown', (e) => {
      const t = e.target;
      const tag = (t && t.tagName || '').toLowerCase();
      const typing = tag === 'input' || tag === 'textarea' || tag === 'select' || (t && t.isContentEditable);
      if (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault();
        searchEl.focus();
        searchEl.select();
      } else if (e.key === 'Escape' && !typing) {
        if (sel) { sel = null; edgeFocus = null; syncChrome(); renderSide(); renderCrumbs(); draw(); }
        else if (hover) setHover(null);
      }
    });

    window.addEventListener('popstate', () => {
      const next = parseUrl();
      Object.assign(state, next);
      sel = next.tab === 'data' && next.table ? 'table:' + next.table : null;
      edgeFocus = null;
      render();
    });
    window.addEventListener('resize', syncNavHeight);
  }

  function init() {
    Object.assign(state, parseUrl());
    if (state.tab === 'data' && state.table) sel = 'table:' + state.table;
    syncNavHeight();
    bindUi();
    bindCanvas();
    if (window.ResizeObserver) {
      new ResizeObserver(syncNavHeight).observe(navstack);
      new ResizeObserver(() => resize()).observe(stage);
    } else {
      window.addEventListener('resize', () => resize());
    }
    resize();
    render();
    // preload the table list so the search box can match tables from any view (deferred: do not compete with the first scene)
    setTimeout(() => { if (!dataCache) getDataTables().catch(() => {}); }, 2500);
  }

  init();
})();

