'use strict';
/* EDGEdb EDB Explorer — data library, drawer previews, routing, global events and boot. */

const TABLE_GROUPS = ['Catalogue', 'Scenes & quests', 'World', 'Data library', 'Analysis layers', 'Other'];
const TABLE_META = {
  edb_catalogs: { g: 'Catalogue', d: 'Build metadata and pinned snapshot pointers for each imported stock catalog.' },
  edb_meta: { g: 'Catalogue', d: 'Import metadata key/value rows.' },
  edb_sources: { g: 'Catalogue', d: 'Archive files that supply stored copies, with sizes, stamps and hashes.' },
  edb_names: { g: 'Catalogue', d: 'Readable names for keys, per catalog (more than one name per key is allowed).' },
  edb_providers: { g: 'Catalogue', d: 'Stored copies: which archive holds each key and where.' },
  edb_inspections: { g: 'Catalogue', d: 'Per-copy inspection results: status, kind, version and flags.' },
  edb_edges: { g: 'Catalogue', d: 'Import links: one key mentions another inside a stored copy.' },
  edb_classifications: { g: 'Catalogue', d: 'Explanation and evidence rows (stock 2.51).' },
  edb_struct_import: { g: 'Data library', d: 'Manifest of imported per-file structure schemas and their tables.' },
  edb_scenes: { g: 'Scenes & quests', d: 'Decoded .scene resources with chunk, entry and exit counts.' },
  edb_scene_callers: { g: 'Scenes & quests', d: 'Quest nodes that call each scene, with socket counts and caller paths.' },
  edb_quest_resources: { g: 'Scenes & quests', d: 'Decoded quest phase resources and their graph counts.' },
  edb_quest_nodes: { g: 'Scenes & quests', d: 'Nodes inside quest graphs, including the target key each selects.' },
  edb_quest_connections: { g: 'Scenes & quests', d: 'Connections between quest nodes and sockets.' },
  edb_quest_sockets: { g: 'Scenes & quests', d: 'Sockets on decoded quest nodes.' },
  edb_quest_facts: { g: 'Scenes & quests', d: 'Facts attached to decoded quest graphs.' },
  edb_worlds: { g: 'World', d: 'World-level records for the decoded streaming world study.' },
  edb_world_blocks: { g: 'World', d: 'Block records that group streaming sectors.' },
  edb_world_sectors: { g: 'World', d: 'Streaming sectors with category, version and chunk counts.' },
  edb_world_sector_descriptors: { g: 'World', d: 'Sector descriptors: grid cells, categories and variant counts.' },
  edb_world_sector_variants: { g: 'World', d: 'Variant rows referenced by sector descriptors.' },
  edb_world_inplace_contents: { g: 'World', d: 'In-place content summaries per sector.' },
  edb_world_sector_node_classes: { g: 'World', d: 'Node classes observed inside world sectors.' },
  edb_anim_join_edges: { g: 'Analysis layers', d: 'Joins between scenes and animation sets.' },
  edb_deep_links: { g: 'Analysis layers', d: 'Deep-link traversal rows behind the deep analysis.' },
  edb_deep_progress: { g: 'Analysis layers', d: 'Progress markers for deep analysis runs.' },
  edb_deep_result: { g: 'Analysis layers', d: 'Resolved deep-analysis result rows.' },
  edb_documents: { g: 'Analysis layers', d: 'Planning documents with full JSON bodies (large); search with q= or the search-page deep fallback.' },
  edb_p5_animsets: { g: 'Analysis layers', d: 'Animation sets in the P5 study.' },
  edb_p5_events: { g: 'Analysis layers', d: 'P5 animation events.' },
  edb_p5_pairs: { g: 'Analysis layers', d: 'P5 animation event pairs.' },
  edb_p8_predictions: { g: 'Analysis layers', d: 'P8 predictions recorded during verification.' },
};
function tableMeta(name) {
  return TABLE_META[name] || { g: 'Other', d: 'Core EDB table.' };
}

/* ---------- Drawer previews ---------- */

let drawerSeq = 0;
let drawerReturnFocus = null;
function drawerFocusables() {
  const drawer = drawerRoot?.querySelector('.drawer');
  if (!drawer) return [];
  return [...drawer.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])')].filter((el) => el.getClientRects().length > 0);
}
function closeDrawer() {
  if (!drawerRoot || !drawerRoot.firstChild) return;
  drawerSeq++;
  drawerRoot.innerHTML = '';
  document.body.style.overflow = '';
  const back = drawerReturnFocus; drawerReturnFocus = null;
  if (back && back.isConnected && typeof back.focus === 'function') back.focus({ preventScroll: true });
}
function drawerCellHTML(value, resolved) {
  if (value === null || value === undefined) return '<td class="null">null</td>';
  if (typeof value === 'object') {
    const s = JSON.stringify(value);
    const short = s.length > 500 ? s.slice(0, 500) + '…' : s;
    return `<td class="wrap" title="${esc(short)}">${esc(short)}</td>`;
  }
  const raw = String(value);
  if (raw === '') return '<td class="null">—</td>';
  if (resolved && Object.prototype.hasOwnProperty.call(resolved, raw)) {
    return `<td class="wrap" title="${esc(raw)}"><span class="resolved">${esc(resolved[raw])}</span><span class="raw-id">${esc(raw)}</span></td>`;
  }
  const shown = raw.length > 500 ? raw.slice(0, 500) + '…' : raw;
  return `<td${raw.length > 48 ? ' class="wrap"' : ''} title="${esc(raw.length > 300 ? raw.slice(0, 300) + '…' : raw)}">${esc(shown)}</td>`;
}
function renderDrawerContent(schema, table, data, apiHref) {
  const drawer = drawerRoot.querySelector('.drawer');
  if (!drawer) return;
  const columns = data.columns || [];
  const rows = data.rows || [];
  const available = data.availableColumns || columns;
  const meta = drawer.querySelector('.dh-meta');
  if (meta) meta.innerHTML = `<span>${fmt(data.total)}${data.totalIsEstimate ? '≈' : ''} rows</span><span>·</span><span>${columns.length} of ${available.length} columns</span><span>·</span><span>preview ${rows.length} row${rows.length === 1 ? '' : 's'}</span>`;
  const thead = columns.map((c) => `<th>${esc(c)}</th>`).join('');
  const tbody = rows.length
    ? rows.map((r) => `<tr>${columns.map((c) => drawerCellHTML(r[c], data.resolved)).join('')}</tr>`).join('')
    : `<tr><td colspan="${Math.max(1, columns.length)}" style="padding:20px;color:var(--dim);white-space:normal">This table has no rows.</td></tr>`;
  const resolvedCount = data.resolved ? Object.keys(data.resolved).length : 0;
  const body = drawer.querySelector('.drawer-body');
  if (!body) return;
  const fullName = `${schema}.${table}`;
  body.innerHTML = `<div class="btn-row" style="margin-bottom:12px">
      <button class="btn ghost xs" type="button" data-copy="${esc(fullName)}">Copy table name</button>
      <a class="btn ghost xs" href="${esc(tableHref(schema, table))}">Open table view →</a>
      <a class="btn ghost xs" href="/console">Open query console ↗</a>
      <a class="btn ghost xs" href="${esc(apiHref)}" target="_blank" rel="noopener">Table JSON ↗</a>
      ${resolvedCount ? `<span class="tag c" style="margin-left:auto">${fmt(resolvedCount)} id${resolvedCount === 1 ? '' : 's'} resolved</span>` : ''}
    </div>
    <div class="drawer-preview-wrap"><table><thead><tr>${thead}</tr></thead><tbody>${tbody}</tbody></table></div>
    <p class="drawer-note">Preview shows the first ${rows.length} row${rows.length === 1 ? '' : 's'}${data.totalIsEstimate ? ' (total is a planner estimate)' : ''}. Resolved values show the readable name above the stored id. Open the table view to search every text column with the same word matching, or use the query console for filters, ordering and SQL.</p>`;
}
async function openTableDrawer(schema, table) {
  const seq = ++drawerSeq;
  if (!drawerRoot.firstChild) drawerReturnFocus = document.activeElement instanceof HTMLElement && document.activeElement !== document.body ? document.activeElement : null;
  drawerRoot.innerHTML = `<div class="drawer-backdrop" data-drawer-backdrop>
    <aside class="drawer" role="dialog" aria-modal="true" aria-label="${esc(schema + '.' + table)} preview">
      <div class="drawer-head">
        <div class="dh-title"><div class="kicker">Table preview</div><h2>${esc(schema)}.<span class="txt-y">${esc(table)}</span></h2><div class="dh-meta"><span>Loading first rows…</span></div></div>
        <button class="icon-btn" type="button" data-drawer-close aria-label="Close table preview" title="Close">✕</button>
      </div>
      <div class="drawer-body"><div class="loading-block"><div class="skel skel-line w40"></div><div class="skel skel-line"></div><div class="skel skel-line"></div><div class="skel" style="height:160px"></div></div></div>
    </aside>
  </div>`;
  document.body.style.overflow = 'hidden';
  drawerRoot.querySelector('[data-drawer-close]')?.focus({ preventScroll: true });
  const url = apiUrl(`/api/table/${encodeURIComponent(schema)}/${encodeURIComponent(table)}`, { limit: 30 });
  try {
    const data = await api(url);
    if (seq !== drawerSeq) return;
    renderDrawerContent(schema, table, data, url);
  } catch (err) {
    if (seq !== drawerSeq) return;
    const body = drawerRoot.querySelector('.drawer-body');
    if (!body) return;
    body.innerHTML = `<div class="error-state"><h3>Could not preview this table</h3><p>${esc(err.message)}</p><div class="btn-row"><button class="btn btn-y sm" type="button" data-drawer-close>Close</button><a class="btn ghost sm" href="/console">Open console</a></div></div>`;
  }
}

/* ---------- Data library ---------- */

async function renderLibrary(route, token, stale) {
  document.title = 'Data library · EDGEdb EDB Explorer';
  showLoading(listSkeleton());
  const [tablesResp, structuresResp] = await Promise.all([
    api('/api/tables'),
    api('/api/structures').catch(() => null),
  ]);
  if (stale()) return;
  const tables = tablesResp.tables || [];
  const core = tables.filter((t) => t.group === 'core');
  const structures = structuresResp?.schemas || [];
  const state = { tab: 'core', q: '', expanded: null, schemaCache: {} };

  const head = pageHead({
    kicker: 'Data library / Tables & structures',
    title: 'Library.',
    lede: 'A catalogue of the tables behind the explorer: core edb_* tables and the per-file structure dumps imported into s_* schemas. Peek at rows without leaving the page, or open the query console for filters and SQL.',
    aside: `<span class="tag c">${fmt(core.length)} core tables</span>${structuresResp ? `<span class="tag y">${fmt(structures.length)} structure schemas</span>` : '<span class="tag dim">structures unavailable</span>'}`,
  });
  const toolbar = `<div class="lib-toolbar">
    <div class="tabs" role="tablist" aria-label="Library section">
      <button class="tab active" type="button" role="tab" aria-selected="true" data-lib-tab="core">Core tables <span class="n">${fmt(core.length)}</span></button>
      <button class="tab" type="button" role="tab" aria-selected="false" data-lib-tab="structures">Structure dumps <span class="n">${fmt(structures.length)}</span></button>
    </div>
    <div class="searchbox" style="max-width:420px"><input class="input" id="libSearch" type="text" placeholder="Filter tables and schemas…" aria-label="Filter library" spellcheck="false"></div>
  </div>
  <div class="result-line" id="libCount"></div>
  <div id="libBody"></div>`;
  setView(head + toolbar);
  const root = view.querySelector('.view-enter');
  const body = root.querySelector('#libBody');
  const countEl = root.querySelector('#libCount');
  const searchInput = root.querySelector('#libSearch');
  const schemaTablesHtml = (schema) => {
    const cached = state.schemaCache[schema];
    if (cached === 'loading') return '<div class="loading-note">Loading tables…</div>';
    if (cached && cached.__error) return `<div class="loading-note txt-r">${esc(cached.__error)}</div>`;
    if (!cached) return '<div class="loading-note">Open to load…</div>';
    if (!cached.length) return '<div class="loading-note">No tables recorded for this schema.</div>';
    return cached.map((t) => `<div class="schema-table-row"><button type="button" data-table-peek="${esc(schema + '.' + t.table)}" data-table-schema="${esc(schema)}" data-table-name="${esc(t.table)}" data-table-rows="${esc(t.rows)}">${esc(t.table)}</button><span class="rows">${fmt(t.rows)} rows</span></div>`).join('');
  };
  const paint = () => {
    if (!body.isConnected) return;
    root.querySelectorAll('[data-lib-tab]').forEach((btn) => {
      const on = btn.dataset.libTab === state.tab;
      btn.classList.toggle('active', on);
      btn.setAttribute('aria-selected', String(on));
    });
    const q = state.q.trim();
    const ql = q.toLowerCase();
    if (state.tab === 'core') {
      const filtered = core.filter((t) => { const meta = tableMeta(t.table); return !ql || t.table.toLowerCase().includes(ql) || meta.d.toLowerCase().includes(ql) || meta.g.toLowerCase().includes(ql); });
      countEl.textContent = `${fmt(filtered.length)} of ${fmt(core.length)} core tables${q ? ` matching “${q}”` : ''}`;
      if (!filtered.length) {
        body.innerHTML = emptyState('No tables match.', `No core table name, group or description contains “${q}”.`, '<button class="btn btn-y sm" type="button" data-lib-clear>Clear filter</button>');
        return;
      }
      const groups = new Map();
      for (const t of filtered) { const meta = tableMeta(t.table); if (!groups.has(meta.g)) groups.set(meta.g, []); groups.get(meta.g).push(t); }
      const order = [...TABLE_GROUPS, ...[...groups.keys()].filter((g) => !TABLE_GROUPS.includes(g))];
      let html = '<div class="table-wrap"><table class="data-table compact"><thead><tr><th>Table</th><th class="num">Rows</th><th></th></tr></thead><tbody>';
      for (const g of order) {
        const list = groups.get(g);
        if (!list) continue;
        list.sort((a, b) => a.table.localeCompare(b.table));
        html += `<tr><td colspan="3" style="padding:0;border-bottom:1px solid var(--line)"><div class="lib-group-label">${esc(g)} <span class="muted">· ${fmt(list.length)}</span></div></td></tr>`;
        for (const t of list) {
          const meta = tableMeta(t.table);
          const attrs = `data-table-peek="public.${esc(t.table)}" data-table-schema="public" data-table-name="${esc(t.table)}" data-table-rows="${esc(t.rows)}"`;
          html += `<tr ${attrs}><td><div class="lib-table-name"><button class="entity-link" type="button" ${attrs} style="background:none;border:0;padding:0;text-align:left;cursor:pointer"><code>${esc(t.table)}</code></button><small>${esc(meta.d)}</small></div></td><td class="num">${fmt(t.rows)}</td><td class="go-col" aria-hidden="true">→</td></tr>`;
        }
      }
      html += '</tbody></table></div><p class="panel-note">Row counts are approximate planner estimates where available; click a table to preview its first rows and open its table view to search all text columns, or open the query console for filters, ordering and SQL.</p>';
      body.innerHTML = html;
    } else {
      if (!structuresResp) {
        countEl.textContent = 'Structure manifest unavailable';
        body.innerHTML = '<div class="panel"><p class="empty-inline">The structure manifest endpoint (<code>/api/structures</code>) did not respond, so structure dumps cannot be listed here.</p><div class="btn-row" style="margin-top:10px"><button class="btn ghost sm" type="button" data-retry>Try again</button><a class="btn ghost sm" href="/console">Open console</a></div></div>';
        return;
      }
      const filtered = structures.filter((s) => !ql || s.schema.toLowerCase().includes(ql) || String(s.srcFile || '').toLowerCase().includes(ql));
      countEl.textContent = `${fmt(filtered.length)} of ${fmt(structures.length)} structure schemas${q ? ` matching “${q}”` : ''} · ${fmt(structuresResp.totalRows)} total rows`;
      if (!filtered.length) {
        body.innerHTML = emptyState('No structure schemas match.', `No schema name or source file contains “${q}”.`, '<button class="btn btn-y sm" type="button" data-lib-clear>Clear filter</button>');
        return;
      }
      let html = '<div class="panel plain" style="padding:0"><div class="lib-schema-list">';
      for (const s of filtered) {
        const expanded = state.expanded === s.schema;
        html += `<button type="button" class="schema-row" data-schema="${esc(s.schema)}" aria-expanded="${expanded}"><span class="sr-caret" aria-hidden="true">${expanded ? '▾' : '▸'}</span><span class="sr-main"><code>${esc(s.schema)}</code><small>${esc(s.srcFile || 'source file not recorded')}</small></span><span class="sr-stats"><span>${fmt(s.tables)} table${Number(s.tables) === 1 ? '' : 's'}</span><span>${fmt(s.rows)} rows</span><span>${fmtBytes(s.bytes)}</span></span></button><div class="schema-tables" data-schema-tables="${esc(s.schema)}"${expanded ? '' : ' hidden'}>${expanded ? schemaTablesHtml(s.schema) : ''}</div>`;
      }
      html += '</div></div><p class="panel-note">Structure dumps come from per-file SQLite caches imported into PostgreSQL. Expand a schema to list its tables; click a table to preview its first rows with numeric ids resolved to readable names, or open its table view to search the rows.</p>';
      body.innerHTML = html;
    }
  };
  root.querySelectorAll('[data-lib-tab]').forEach((btn) => btn.addEventListener('click', () => {
    state.tab = btn.dataset.libTab; state.expanded = null; paint();
  }));
  searchInput.addEventListener('input', () => {
    state.q = searchInput.value; state.expanded = null; paint();
  });
  body.addEventListener('click', async (e) => {
    if (e.target.closest('[data-lib-clear]')) {
      searchInput.value = ''; state.q = ''; state.expanded = null; paint(); searchInput.focus(); return;
    }
    const schemaBtn = e.target.closest('[data-schema]');
    if (!schemaBtn) return;
    const schema = schemaBtn.dataset.schema;
    const open = state.expanded !== schema;
    state.expanded = open ? schema : null;
    const refocus = () => { const el = [...body.querySelectorAll('[data-schema]')].find((b) => b.dataset.schema === schema); if (el && el.isConnected) el.focus({ preventScroll: true }); };
    if (open && !state.schemaCache[schema]) {
      state.schemaCache[schema] = 'loading';
      paint();
      try {
        const d = await api(`/api/structures/${encodeURIComponent(schema)}`);
        state.schemaCache[schema] = d.tables || [];
      } catch (err) {
        state.schemaCache[schema] = { __error: err.message };
      }
      if (!searchInput.isConnected) return;
      paint(); refocus();
    } else {
      paint(); refocus();
    }
  });
  paint();
}

/* ---------- Table view: any core or structure table, with word search ---------- */

const TABLE_VIEW_FILTER_RE = /^(eq|ne|lt|gt|lte|gte|like)_/;

async function renderTable(route, token, stale) {
  const schema = route.segs[1] || '';
  const table = route.segs[2] || '';
  if (!schema || !table) {
    document.title = 'Table · EDGEdb EDB Explorer';
    setView(pageHead({ kicker: 'Data library / Table view', title: 'No table given.', lede: 'Choose a table from the data library.' }) + emptyState('No table named', 'This link does not name a schema and table.', '<a class="btn btn-y sm" href="#/library">Open data library</a>'));
    return;
  }
  const q = (route.params.get('q') || '').trim();
  const page = parsePage(route.params.get('page'));
  const LIMIT = 50;
  document.title = `${table} · EDGEdb EDB Explorer`;
  showLoading(listSkeleton());
  const keep = [...route.params.entries()].filter(([k, v]) => v !== '' && k !== 'page' && k !== 'q' && (TABLE_VIEW_FILTER_RE.test(k) || k === 'order' || k === 'dir'));
  const usp = new URLSearchParams();
  usp.set('limit', String(LIMIT));
  usp.set('offset', String((page - 1) * LIMIT));
  if (q) usp.set('q', q);
  for (const [k, v] of keep) usp.append(k, v);
  const base = `#/table/${encodeURIComponent(schema)}/${encodeURIComponent(table)}`;
  const apiHref = `/api/table/${encodeURIComponent(schema)}/${encodeURIComponent(table)}?${usp.toString()}`;
  let data;
  try {
    data = await api(apiHref);
  } catch (err) {
    if (stale()) return;
    if (err.status === 400 || err.status === 404) {
      setView(pageHead({ kicker: 'Data library / Table view', title: err.status === 404 ? 'Table not found.' : 'This table view could not run.', lede: `The table ${esc(schema)}.${esc(table)} did not load.` }) + emptyState(err.status === 404 ? 'No such table' : 'Request rejected', err.message, '<a class="btn btn-y sm" href="#/library">Open data library</a>'));
      return;
    }
    throw err;
  }
  if (stale()) return;
  const cols = data.columns || [];
  const rows = data.rows || [];
  const total = Number(data.total || 0);
  const totalPages = Math.max(1, Math.ceil(total / LIMIT));
  const textCols = data.textColumns || [];
  const meta = schema === 'public' ? { g: tableMeta(table).g, d: tableMeta(table).d } : { g: 'Structure dump', d: `Imported structure table from ${schema}.` };
  const hrefFor = (p) => {
    const u = new URLSearchParams();
    for (const [k, v] of keep) u.append(k, v);
    if (q) u.set('q', q);
    if (p > 1) u.set('page', String(p));
    const s = u.toString();
    return base + (s ? '?' + s : '');
  };
  const activeFilters = keep.filter(([k]) => TABLE_VIEW_FILTER_RE.test(k));
  const filterChips = activeFilters.length
    ? `<div class="tag-row" style="margin-bottom:12px" aria-label="Active filters">${activeFilters.map(([k, v]) => `<span class="tag c">${esc(k)} = ${esc(truncate(v, 60))}</span>`).join('')}<a class="chip" href="${base}${q ? '?q=' + encodeURIComponent(q) : ''}">Clear filters</a></div>`
    : '';
  const form = `<form class="filter-form" data-form="table-filter" data-schema="${esc(schema)}" data-table="${esc(table)}">
    <input class="input" type="text" name="q" value="${esc(q)}" placeholder="Search all text columns — try a name or word" aria-label="Search this table" spellcheck="false" style="flex:1 1 260px">
    <button class="btn ghost sm" type="submit">Search table</button>
    ${q || activeFilters.length ? `<a class="chip" href="${base}">Reset</a>` : ''}
  </form>`;
  const head = pageHead({
    crumb: crumbs([{ label: 'Overview', href: '#/' }, { label: 'Library', href: '#/library' }, { label: `${schema}.${table}` }]),
    kicker: `Data library / ${meta.g}`,
    title: esc(table),
    lede: esc(meta.d),
    aside: `<span class="tag c">${fmt(total)}${data.totalIsEstimate ? '≈' : ''} rows</span><span class="tag dim">${cols.length} columns</span>`,
  });
  let body;
  if (!rows.length) {
    const pastEnd = page > totalPages && total > 0;
    body = `${filterChips}<div class="toolbar">${form}</div>` + (pastEnd
      ? emptyState('That page is past the end.', `There are ${fmt(totalPages)} page${totalPages === 1 ? '' : 's'} for this view.`, `<a class="btn btn-y sm" href="${hrefFor(totalPages)}">Go to last page</a><a class="btn ghost sm" href="${hrefFor(1)}">First page</a>`)
      : total > 0 && (q || activeFilters.length)
        ? emptyState('No rows match.', `No row in ${schema}.${table} matched this search. Words match in any order across ${fmt(textCols.length)} text column${textCols.length === 1 ? '' : 's'}${q ? ` (“${q}”)` : ''}.`, `<a class="btn btn-y sm" href="${base}">Clear search</a><a class="btn ghost sm" href="#/library">Data library</a>`)
        : emptyState('This table has no rows.', 'The table exists but contains no rows.', '<a class="btn btn-y sm" href="#/library">Data library</a>'));
  } else {
    const thead = cols.map((c) => `<th>${esc(c)}</th>`).join('');
    const tbody = rows.map((r) => `<tr>${cols.map((c) => drawerCellHTML(r[c], data.resolved)).join('')}</tr>`).join('');
    const resolvedCount = data.resolved ? Object.keys(data.resolved).length : 0;
    body = `${filterChips}<div class="toolbar">${form}<span class="tag dim">${resolvedCount ? `${fmt(resolvedCount)} ids resolved · ` : ''}${q ? `text search: ${fmt(textCols.length)} columns` : 'paged rows'}</span></div>
      <div class="table-wrap"><table class="data-table compact"><thead><tr>${thead}</tr></thead><tbody>${tbody}</tbody></table></div>
      ${pagerHTML({ total, limit: LIMIT, page, shownCount: rows.length, approximate: Boolean(data.totalIsEstimate), hrefFor })}
      <p class="panel-note">${q ? `Search matches every word across the table's ${fmt(textCols.length)} text and JSON columns; % and _ are literal. ` : ''}Cells are cut at 500 characters. Numeric ids and depot: keys resolve to readable names where the dictionary knows them. <a href="${esc(apiHref)}" target="_blank" rel="noopener">Table JSON ↗</a></p>`;
  }
  setView(head + body);
}

/* ---------- Router ---------- */

let routeToken = 0;
const NAV_FOR = { home: 'overview', search: 'files', file: 'files', scenes: 'scenes', scene: 'scenes', world: 'world', sector: 'world', quests: 'quests', quest: 'quests', records: 'records', record: 'records', library: 'library', table: 'library' };
function updateNavFade(nav) {
  if (!nav) return;
  const max = nav.scrollWidth - nav.clientWidth;
  if (max <= 1) { nav.removeAttribute('data-fade'); return; }
  const left = nav.scrollLeft > 2;
  const right = nav.scrollLeft < max - 2;
  if (left && right) nav.setAttribute('data-fade', 'both');
  else if (left) nav.setAttribute('data-fade', 'left');
  else nav.setAttribute('data-fade', 'right');
}
function setActiveNav(name) {
  const target = NAV_FOR[name] || '';
  const nav = document.getElementById('hudNav');
  let activeLink = null;
  document.querySelectorAll('#hudNav a').forEach((a) => {
    const on = a.dataset.nav === target;
    a.classList.toggle('active', on);
    if (on) { a.setAttribute('aria-current', 'page'); activeLink = a; } else a.removeAttribute('aria-current');
  });
  if (nav && activeLink && nav.scrollWidth > nav.clientWidth + 1) {
    const nr = nav.getBoundingClientRect();
    const ar = activeLink.getBoundingClientRect();
    if (ar.left < nr.left || ar.right > nr.right) {
      const delta = ar.left - nr.left - (nav.clientWidth - ar.width) / 2;
      nav.scrollLeft = Math.max(0, nav.scrollLeft + delta);
    }
  }
  updateNavFade(nav);
}
function navigate(hash) {
  if (location.hash === hash) renderRoute();
  else location.hash = hash;
}
function renderNotFound(route) {
  document.title = 'View not found · EDGEdb EDB Explorer';
  setView(pageHead({ kicker: '404 / Unknown view', title: 'Signal lost.', lede: `No explorer view matches “/${esc(route.segs.join('/'))}”.` }) + emptyState('Nothing here.', 'The link may be old or mistyped. Try the overview or search the archive instead.', '<a class="btn btn-y sm" href="#/">Back to overview</a><a class="btn ghost sm" href="#/search">Search the archive</a>'));
}
async function renderRoute() {
  const route = parseRoute();
  const token = ++routeToken;
  const stale = () => token !== routeToken;
  closeSearchDrop();
  closeDrawer();
  setActiveNav(route.name);
  window.scrollTo(0, 0);
  if (route.name === 'search') {
    if (document.activeElement !== topSearch) topSearch.value = (route.params.get('q') || '').trim();
  } else if (document.activeElement !== topSearch) {
    topSearch.value = '';
  }
  // Retired gap-register and classification-detail links land on the live explanations table.
  if (route.name === 'gaps') {
    navigate(classificationsHref());
    return;
  }
  if (route.name === 'gap' || route.name === 'classification') {
    navigate(classificationsHref(route.segs[1] || ''));
    return;
  }
  try {
    switch (route.name) {
      case 'home': await renderHome(route, token, stale); break;
      case 'search': await renderSearch(route, token, stale); break;
      case 'file': await renderFile(route, token, stale); break;
      case 'scenes': await renderScenes(route, token, stale); break;
      case 'scene': await renderScene(route, token, stale); break;
      case 'world': await renderWorld(route, token, stale); break;
      case 'sector': await renderSector(route, token, stale); break;
      case 'quests': await renderQuests(route, token, stale); break;
      case 'quest': await renderQuest(route, token, stale); break;
      case 'records': await renderRecords(route, token, stale); break;
      case 'record': await renderRecord(route, token, stale); break;
      case 'library': await renderLibrary(route, token, stale); break;
      case 'table': await renderTable(route, token, stale); break;
      default: renderNotFound(route); break;
    }
  } catch (err) {
    if (!stale()) {
      console.error('Explorer view failed:', err);
      renderError(err);
    }
  }
}

/* ---------- Global events ---------- */

function onDocumentClick(e) {
  if (searchIsOpen && !e.target.closest('#topSearchWrap')) closeSearchDrop();
  const skip = e.target.closest('[data-skip]');
  if (skip) {
    e.preventDefault();
    const target = document.getElementById('view');
    if (target) { target.focus({ preventScroll: true }); target.scrollIntoView({ block: 'start' }); }
    return;
  }
  const copyBtn = e.target.closest('[data-copy]');
  if (copyBtn) { e.preventDefault(); copyText(copyBtn.dataset.copy); return; }
  const chip = e.target.closest('[data-search-chip]');
  if (chip) { e.preventDefault(); topSearch.blur(); navigate(routeUrl('search', { q: chip.dataset.searchChip })); return; }
  if (e.target.closest('[data-drawer-close]')) { e.preventDefault(); closeDrawer(); return; }
  if (e.target.classList && e.target.classList.contains('drawer-backdrop')) { closeDrawer(); return; }
  const peek = e.target.closest('[data-table-peek]');
  if (peek) {
    e.preventDefault();
    openTableDrawer(peek.dataset.tableSchema, peek.dataset.tableName);
    return;
  }
  const edgeTab = e.target.closest('[data-edge-tab]');
  if (edgeTab) {
    const wrap = edgeTab.closest('.panel');
    if (!wrap) return;
    const dir = edgeTab.dataset.edgeTab;
    wrap.querySelectorAll('[data-edge-tab]').forEach((b) => {
      const on = b === edgeTab;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', String(on));
    });
    const outPane = wrap.querySelector('#edgePaneOut');
    const inPane = wrap.querySelector('#edgePaneIn');
    if (outPane) outPane.classList.toggle('active', dir === 'out');
    if (inPane) inPane.classList.toggle('active', dir === 'in');
    return;
  }
  if (e.target.closest('[data-retry]')) { e.preventDefault(); renderRoute(); return; }
  const hrefRow = e.target.closest('[data-href]');
  if (hrefRow && !e.target.closest('a,button,input,select,label')) {
    const href = hrefRow.dataset.href;
    if (href) navigate(href);
  }
}
function onDocumentSubmit(e) {
  const form = e.target.closest('form[data-form]');
  if (!form) return;
  e.preventDefault();
  const kind = form.dataset.form;
  const fd = new FormData(form);
  const val = (name) => String(fd.get(name) ?? '').trim();
  if (kind === 'search') {
    const q = val('q');
    if (q.length < 2) { toast('Type at least 2 characters to search'); form.querySelector('input[name="q"]')?.focus(); return; }
    navigate(routeUrl('search', { q }));
  } else if (kind === 'scenes-filter') {
    navigate(routeUrl('scenes', { path: val('path') }));
  } else if (kind === 'world-filter') {
    navigate(routeUrl('world', { category: val('category'), path: val('path') }));
  } else if (kind === 'quests-filter') {
    navigate(routeUrl('quests', { path: val('path') }));
  } else if (kind === 'records-filter') {
    navigate(routeUrl('records', { q: val('q') }));
  } else if (kind === 'table-filter') {
    navigate(tableHref(form.dataset.schema || '', form.dataset.table || '', { q: val('q') }));
  }
}
function onDocumentChange(e) {
  const el = e.target.closest('select[data-autosubmit]');
  if (!el) return;
  const form = el.closest('form');
  if (!form) return;
  if (typeof form.requestSubmit === 'function') form.requestSubmit();
  else form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
}
function onDocumentKeydown(e) {
  if (e.key === 'Escape') {
    if (drawerRoot.firstChild) { closeDrawer(); return; }
    if (searchIsOpen) { closeSearchDrop(); topSearch.blur(); return; }
  }
  if (e.key === 'Tab' && drawerRoot.firstChild) {
    const drawer = drawerRoot.querySelector('.drawer');
    if (!drawer) return;
    const focusables = drawerFocusables();
    if (!focusables.length) { e.preventDefault(); return; }
    const first = focusables[0]; const last = focusables[focusables.length - 1];
    const active = document.activeElement;
    if (e.shiftKey) {
      if (active === first || !drawer.contains(active)) { e.preventDefault(); last.focus(); }
    } else if (active === last || !drawer.contains(active)) { e.preventDefault(); first.focus(); }
    return;
  }
  if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    const t = e.target;
    const tag = (t?.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea' || tag === 'select' || t?.isContentEditable) return;
    e.preventDefault();
    topSearch.focus(); topSearch.select();
  }
}

function initExplorer() {
  bindTopSearch();
  document.addEventListener('click', onDocumentClick);
  document.addEventListener('submit', onDocumentSubmit);
  document.addEventListener('change', onDocumentChange);
  document.addEventListener('keydown', onDocumentKeydown);
  window.addEventListener('hashchange', () => renderRoute());
  const nav = document.getElementById('hudNav');
  if (nav) nav.addEventListener('scroll', () => updateNavFade(nav), { passive: true });
  window.addEventListener('resize', () => updateNavFade(nav), { passive: true });
  renderRoute();
}
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initExplorer);
else initExplorer();
