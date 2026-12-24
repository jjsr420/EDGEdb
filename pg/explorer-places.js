'use strict';
/* EDGEdb EDB Explorer — scenes and world sectors (lists + on-demand detail views). */

function titleExtHTML(path, fallback) {
  const sp = splitPath(path || '');
  const base = sp.base || fallback || '';
  const dot = base.lastIndexOf('.');
  return dot > 0 ? `${esc(base.slice(0, dot))}<span class="ext">${esc(base.slice(dot))}</span>` : esc(base);
}
function categoryTag(cat) {
  const c = String(cat || '');
  const tone = c === 'Exterior' ? 'c' : c === 'Interior' ? 'y' : c === 'Navigation' ? 'g' : c === 'Quest' ? 'r' : c === 'AlwaysLoaded' ? 'c' : 'dim';
  return `<span class="tag ${tone}">${esc(c || '—')}</span>`;
}

/* ---------- Scenes ---------- */

async function renderScenes(route, token, stale) {
  const q = (route.params.get('path') || '').trim();
  const page = parsePage(route.params.get('page'));
  const LIMIT = 30;
  document.title = 'Scenes · EDGEdb EDB Explorer';
  showLoading(listSkeleton());
  const data = await api(apiUrl('/api/scenes', { path: q, limit: LIMIT, offset: (page - 1) * LIMIT }));
  if (stale()) return;
  const rows = data.scenes || [];
  const total = Number(data.total || 0);
  const totalPages = Math.max(1, Math.ceil(total / LIMIT));
  const head = pageHead({
    kicker: 'Decoded scenes / P6 evidence',
    title: 'Scenes.',
    lede: 'Scripted conversations and cutscenes found in shipped files, with their chunk counts and the quest nodes that call them. Open a row for its scene dossier.',
    aside: `<span class="tag g">${fmt(total)} scene rows</span>`,
  });
  const form = `<form class="filter-form" data-form="scenes-filter">
    <input class="input" type="text" name="path" value="${esc(q)}" placeholder="Filter by scene path — try q305 or radio" aria-label="Filter scenes by path" spellcheck="false" style="flex:1 1 260px">
    <button class="btn ghost sm" type="submit">Filter</button>
    ${q ? '<a class="chip" href="#/scenes">Reset</a>' : ''}
  </form>`;
  let body;
  if (!rows.length) {
    const pastEnd = page > totalPages && total > 0;
    body = `<div class="toolbar">${form}</div><div class="result-line"><span>${q ? `No scenes matched “<b>${esc(q)}</b>”` : 'No scene rows recorded'}</span></div>` + (pastEnd
      ? emptyState('That page is past the end.', `There are ${fmt(totalPages)} page${totalPages === 1 ? '' : 's'} for this view.`, `<a class="btn btn-y sm" href="${routeUrl('scenes', { path: q, page: totalPages })}">Go to last page</a><a class="btn ghost sm" href="${routeUrl('scenes', { path: q })}">First page</a>`)
      : emptyState('No scenes found.', q ? `No scene path contains “${q}”. Try a shorter fragment such as q305, radio or .scene.` : 'The scenes table is empty.', `<a class="btn btn-y sm" href="#/scenes">Clear filter</a><a class="btn ghost sm" href="#/search?q=q305">Search the archive</a>`));
  } else {
    const table = `<div class="table-wrap"><table class="data-table">
      <thead><tr><th>Scene path</th><th class="num">Chunks</th><th class="num hide-sm">Entry</th><th class="num hide-sm">Exit</th><th class="hide-sm">Key</th><th></th></tr></thead>
      <tbody>${rows.map((s) => {
        const sp = splitPath(s.path || '');
        const href = sceneHref(s.k);
        return `<tr data-href="${href}"><td><a class="path" href="${href}"><span class="base">${esc(sp.base || s.path || s.k)}</span><span class="dir">${esc(sp.dir)}</span></a></td><td class="num">${fmt(s.chunks)}</td><td class="num hide-sm">${fmt(s.entry_points)}</td><td class="num hide-sm">${fmt(s.exit_points)}</td><td class="hide-sm"><span class="key-cell">${esc(s.k)}</span></td><td class="go-col" aria-hidden="true">→</td></tr>`;
      }).join('')}</tbody>
    </table>${pagerHTML({ total, limit: LIMIT, page, shownCount: rows.length, hrefFor: (p) => routeUrl('scenes', { path: q, page: p }) })}</div>`;
    body = `<div class="toolbar">${form}</div><div class="result-line"><span>${q ? `Scene paths containing “<b>${esc(q)}</b>”` : 'All decoded scene rows'}</span><span>Ordered by archive source and ordinal</span></div>${table}`;
  }
  setView(head + body);
}

async function renderScene(route, token, stale) {
  const key = route.segs[1] || '';
  const enc = encodeURIComponent(key);
  document.title = `Scene ${shortKey(key, 24)} · EDGEdb EDB Explorer`;
  showLoading(listSkeleton());
  if (!key) {
    setView(pageHead({ kicker: 'Scenes', title: 'No scene key given.', lede: 'Choose a scene from the index.' }) + emptyState('No scene key', 'This link does not include a scene key.', '<a class="btn btn-y sm" href="#/scenes">Open scenes</a>'));
    return;
  }
  let data;
  try {
    data = await api(`/api/scenes/key/${enc}`);
  } catch (err) {
    if (stale()) return;
    if (err.status === 404) {
      setView(pageHead({ kicker: 'Scenes / Not found', title: 'Scene not found.', lede: 'No decoded scene row exists for this key.' }) + emptyState('No scene for this key', `The scenes table has no row for ${key}. The key may still have a file dossier.`, `<a class="btn btn-y sm" href="${fileHref(key)}">Open file dossier →</a><a class="btn ghost sm" href="#/scenes">← Scenes</a>`));
      return;
    }
    throw err;
  }
  if (stale()) return;
  const scene = data.scene;
  const callers = data.callers || [];
  const sp = splitPath(scene.path || '');
  const callerCards = callers.map((c) => `<div class="caller-card">
    <div class="cc-top"><span class="tag c">node ${esc(c.caller_node_id ?? '—')}</span><span class="tag dim">${fmt(c.socket_count)} socket${Number(c.socket_count) === 1 ? '' : 's'}</span><span class="tag dim">chunk ${esc(c.caller_chunk ?? '—')}</span></div>
    <div class="cc-path">${esc(c.caller_path || '(no caller path recorded)')}</div>
    <div class="cc-meta">caller source ${esc(c.caller_sid ?? '—')}:${esc(c.caller_ordinal ?? '—')}</div>
  </div>`).join('');
  const html = `<div class="entity-head">
    ${crumbs([{ label: 'Overview', href: '#/' }, { label: 'Scenes', href: '#/scenes' }, { label: sp.base || shortKey(key, 24) }])}
    <div class="entity-top">
      <div class="entity-title-wrap">
        <div class="entity-meta"><span class="tag g">Scene</span><span class="tag dim">source ${esc(scene.sid ?? '—')}:${esc(scene.ordinal ?? '—')}</span><span class="tag dim">${esc(scene.chunks ?? '—')} chunks</span></div>
        <h1 class="entity-title">${titleExtHTML(scene.path, key)}</h1>
        <div class="entity-sub">${esc(scene.path || '')}</div>
        <div class="key-line">${keyPill(scene.k)}</div>
      </div>
      <div class="entity-actions"><a class="btn btn-y sm" href="${fileHref(scene.k)}">Open file dossier →</a><button class="btn ghost sm" type="button" data-copy="${esc(scene.k)}">Copy key</button><a class="btn ghost sm" href="#/scenes">← Scenes</a></div>
    </div>
    <div class="head-rule" style="margin-top:20px"></div>
  </div>
  <div class="stat-grid">
    <div class="stat g"><span class="v">${fmt(scene.chunks)}</span><span class="l">Chunks</span><span class="sub">resource chunks in the scene</span></div>
    <div class="stat c"><span class="v">${fmt(scene.entry_points)}</span><span class="l">Entry points</span><span class="sub">recorded entry points</span></div>
    <div class="stat y"><span class="v">${fmt(scene.exit_points)}</span><span class="l">Exit points</span><span class="sub">recorded exit points</span></div>
    <div class="stat ${callers.length ? 'r' : ''}"><span class="v">${fmt(callers.length)}</span><span class="l">Quest callers</span><span class="sub">quest nodes that call this scene</span></div>
  </div>
  <div class="detail-grid">
    <div class="vstack">
      <section class="panel rule">
        <div class="panel-title"><h2>Scene identity</h2><span class="kicker plain">decoded from .scene</span></div>
        <div class="scene-path" style="margin-bottom:14px">${esc(scene.path || '(no path recorded)')}</div>
        <dl class="kv">
          <dt>Key</dt><dd class="mono">${esc(scene.k)}</dd>
          <dt>Archive source</dt><dd class="mono">${esc(scene.sid ?? '—')}:${esc(scene.ordinal ?? '—')}</dd>
          <dt>Chunks</dt><dd>${fmt(scene.chunks)}</dd>
          <dt>Entry / exit</dt><dd>${fmt(scene.entry_points)} entry · ${fmt(scene.exit_points)} exit</dd>
          ${scene.sha ? `<dt>SHA-256</dt><dd class="mono">${esc(scene.sha)}</dd>` : ''}
        </dl>
      </section>
      <section class="panel">
        <div class="panel-title"><h2>Called by quest nodes</h2><span class="kicker plain">${fmt(callers.length)} caller${callers.length === 1 ? '' : 's'}</span></div>
        ${callers.length ? `<div class="caller-grid">${callerCards}</div>` : '<p class="empty-inline">No quest callers are recorded for this scene in edb_scene_callers. It may still be referenced through the import graph; see the file dossier.</p>'}
      </section>
      ${rawDetails('Raw scene JSON', { scene, callers }, [{ label: 'Scene JSON ↗', href: `/api/scenes/key/${enc}` }, { label: 'Key JSON ↗', href: `/api/key/${enc}?catalog=stock251` }])}
    </div>
    <aside class="vstack">
      <section class="panel rule side-card">
        <div class="kicker">Reading this scene</div>
        <h3 style="margin-top:8px">What calls it, and what it may point at.</h3>
        <p class="method-note">Scenes are decoded from <code>.scene</code> resources. A scene can be called by one or more quest nodes; each caller path, node id and socket count is recorded in <code>edb_scene_callers</code>.</p>
        <div class="btn-row" style="margin-top:12px"><a class="btn btn-y sm" href="${fileHref(scene.k)}">Open file dossier →</a></div>
      </section>
      <section class="panel side-card">
        <h3>At a glance</h3>
        <dl class="kv" style="margin-top:10px">
          <dt>Folder</dt><dd class="mono">${esc(sp.dir || '—')}</dd>
          <dt>File</dt><dd class="mono">${esc(sp.base || '—')}</dd>
          <dt>Chunks</dt><dd>${fmt(scene.chunks)}</dd>
          <dt>Callers</dt><dd>${fmt(callers.length)}</dd>
        </dl>
      </section>
      <section class="panel side-card">
        <h3>On-demand record</h3>
        <p class="method-note">This view reads <code>/api/scenes/key/${esc(enc)}</code> and nothing is pre-generated.</p>
        <div class="btn-row" style="margin-top:11px"><a class="btn ghost xs" href="${esc(`/api/scenes/key/${enc}`)}" target="_blank" rel="noopener">Scene JSON ↗</a><a class="btn ghost xs" href="#/scenes">Scenes index</a></div>
      </section>
    </aside>
  </div>`;
  setView(html);
}

/* ---------- World sectors ---------- */

async function renderWorld(route, token, stale) {
  const category = (route.params.get('category') || '').trim();
  const q = (route.params.get('path') || '').trim();
  const page = parsePage(route.params.get('page'));
  const LIMIT = 30;
  document.title = 'World sectors · EDGEdb EDB Explorer';
  showLoading(listSkeleton());
  const params = { cols: 'sid,ordinal,k,path,chunks,category,version', order: 'path', dir: 'asc', limit: LIMIT, offset: (page - 1) * LIMIT };
  if (q) params.like_path = q;
  if (category) params.eq_category = category;
  const data = await api(apiUrl('/api/table/public/edb_world_sectors', params));
  if (stale()) return;
  const rows = data.rows || [];
  const total = Number(data.total || 0);
  const totalPages = Math.max(1, Math.ceil(total / LIMIT));
  const approximate = Boolean(data.totalIsEstimate) && !q && !category;
  const cats = [...SECTOR_CATEGORIES];
  if (category && !cats.includes(category)) cats.push(category);
  const chips = `<div class="tag-row" style="margin-bottom:14px" aria-label="Filter sectors by category">
    <a class="chip${!category ? ' active' : ''}" href="${routeUrl('world', { path: q })}">All categories</a>
    ${cats.map((c) => `<a class="chip${category === c ? ' active' : ''}" href="${routeUrl('world', { category: c, path: q })}">${esc(c)}</a>`).join('')}
  </div>`;
  const head = pageHead({
    kicker: 'World sectors / P7 evidence',
    title: 'World sectors.',
    lede: 'Streaming sectors that make up the city, grouped by category and ordered by path. Open a sector for its grid-cell descriptors and variant sample.',
    aside: `<span class="tag y">${fmt(total)}${approximate ? '≈' : ''} sector rows</span>`,
  });
  const form = `<form class="filter-form" data-form="world-filter">
    <input type="hidden" name="category" value="${esc(category)}">
    <input class="input" type="text" name="path" value="${esc(q)}" placeholder="Filter by sector path — try q305, exterior or main_menu" aria-label="Filter sectors by path" spellcheck="false" style="flex:1 1 260px">
    <button class="btn ghost sm" type="submit">Filter</button>
    ${q || category ? '<a class="chip" href="#/world">Reset</a>' : ''}
  </form>`;
  let body;
  if (!rows.length) {
    const pastEnd = page > totalPages && total > 0;
    body = `${chips}<div class="toolbar">${form}</div><div class="result-line"><span>${q || category ? 'No sectors matched these filters' : 'No sector rows recorded'}</span></div>` + (pastEnd
      ? emptyState('That page is past the end.', `There are ${fmt(totalPages)} page${totalPages === 1 ? '' : 's'} for this filter.`, `<a class="btn btn-y sm" href="${routeUrl('world', { category, path: q, page: totalPages })}">Go to last page</a><a class="btn ghost sm" href="${routeUrl('world', { category, path: q })}">First page</a>`)
      : emptyState('No sectors found.', q || category ? 'Try another category, a shorter path fragment, or clear the filters.' : 'The world sectors table is empty.', `<a class="btn btn-y sm" href="#/world">Reset sector filters</a><a class="btn ghost sm" href="#/search?q=exterior">Search the archive</a>`));
  } else {
    const table = `<div class="table-wrap"><table class="data-table">
      <thead><tr><th>Sector path</th><th>Category</th><th class="num hide-sm">Version</th><th class="num">Chunks</th><th class="hide-sm">Key</th><th></th></tr></thead>
      <tbody>${rows.map((s) => {
        const sp = splitPath(s.path || '');
        const href = sectorHref(s.k);
        return `<tr data-href="${href}"><td><a class="path" href="${href}"><span class="base">${esc(sp.base || s.path || s.k)}</span><span class="dir">${esc(sp.dir)}</span></a></td><td>${categoryTag(s.category)}</td><td class="num hide-sm">${esc(s.version ?? '—')}</td><td class="num">${fmt(s.chunks)}</td><td class="hide-sm"><span class="key-cell">${esc(s.k)}</span></td><td class="go-col" aria-hidden="true">→</td></tr>`;
      }).join('')}</tbody>
    </table>${pagerHTML({ total, limit: LIMIT, page, shownCount: rows.length, approximate, hrefFor: (p) => routeUrl('world', { category, path: q, page: p }) })}</div>`;
    body = `${chips}<div class="toolbar">${form}</div><div class="result-line"><span>${q || category ? 'Sectors matching the current filters' : 'All streaming sectors, ordered by path'}</span><span>${category ? 'Category: <b>' + esc(category) + '</b>' : 'All categories'}${approximate ? ' · total is an unfiltered planner estimate' : ''}</span></div>${table}`;
  }
  setView(head + body);
}

async function renderSector(route, token, stale) {
  const key = route.segs[1] || '';
  const enc = encodeURIComponent(key);
  document.title = `Sector ${shortKey(key, 24)} · EDGEdb EDB Explorer`;
  showLoading(listSkeleton());
  if (!key) {
    setView(pageHead({ kicker: 'World', title: 'No sector key given.', lede: 'Choose a sector from the world index.' }) + emptyState('No sector key', 'This link does not include a sector key.', '<a class="btn btn-y sm" href="#/world">Open world sectors</a>'));
    return;
  }
  let data;
  try {
    data = await api(`/api/world/sector/${enc}`);
  } catch (err) {
    if (stale()) return;
    if (err.status === 404) {
      setView(pageHead({ kicker: 'World / Not found', title: 'Sector not found.', lede: 'No streaming sector row exists for this key.' }) + emptyState('No sector for this key', `The world sectors table has no row for ${key}. The key may still have a file dossier.`, `<a class="btn btn-y sm" href="${fileHref(key)}">Open file dossier →</a><a class="btn ghost sm" href="#/world">← World sectors</a>`));
      return;
    }
    throw err;
  }
  if (stale()) return;
  const sector = data.sector;
  const descs = data.descriptors || [];
  const vars = data.variantsSample || [];
  const sp = splitPath(sector.path || '');
  const gridCells = new Set(descs.map((d) => d.block_grid_cell).filter((v) => v !== null && v !== undefined && v !== ''));
  const blocks = new Set(descs.map((d) => `${d.block_sid}:${d.block_ordinal}`));
  const descRows = descs.length
    ? descs.map((d) => `<tr><td><span class="mono">${esc(d.block_sid ?? '—')}:${esc(d.block_ordinal ?? '—')}</span></td><td><span class="pill-num">#${esc(d.desc_idx ?? '—')}</span></td><td>${categoryTag(d.category)}</td><td>${d.block_grid_cell !== null && d.block_grid_cell !== undefined ? `<span class="pill-num">${esc(d.block_grid_cell)}</span>` : '<span class="muted">—</span>'}</td><td class="num">${fmt(d.num_node_ranges)}</td><td class="num">${fmt(d.variant_count)}</td></tr>`).join('')
    : '';
  const varRows = vars.length
    ? vars.map((v) => `<tr><td><span class="entity-link">${esc(v.name || v.node_ref || '(unnamed variant)')}</span></td><td><span class="key-cell">${esc(v.node_ref ?? '—')}</span></td><td><span class="key-cell">${esc(v.variant_id ?? '—')}</span></td><td class="hide-sm"><span class="key-cell">${esc(v.block_sid ?? '—')}:${esc(v.block_ordinal ?? '—')} / ${esc(v.desc_idx ?? '—')} / ${esc(v.var_idx ?? '—')}</span></td></tr>`).join('')
    : '';
  const html = `<div class="entity-head">
    ${crumbs([{ label: 'Overview', href: '#/' }, { label: 'World sectors', href: '#/world' }, { label: sp.base || shortKey(key, 24) }])}
    <div class="entity-top">
      <div class="entity-title-wrap">
        <div class="entity-meta"><span class="tag c">Sector</span>${categoryTag(sector.category)}<span class="tag dim">version ${esc(sector.version ?? '—')}</span><span class="tag dim">source ${esc(sector.sid ?? '—')}:${esc(sector.ordinal ?? '—')}</span></div>
        <h1 class="entity-title">${titleExtHTML(sector.path, key)}</h1>
        <div class="entity-sub">${esc(sector.path || '')}</div>
        <div class="key-line">${keyPill(sector.k)}</div>
      </div>
      <div class="entity-actions"><a class="btn btn-y sm" href="${fileHref(sector.k)}">Open file dossier →</a><button class="btn ghost sm" type="button" data-copy="${esc(sector.k)}">Copy key</button><a class="btn ghost sm" href="#/world">← World sectors</a></div>
    </div>
    <div class="head-rule" style="margin-top:20px"></div>
  </div>
  <div class="stat-grid">
    <div class="stat c"><span class="v">${fmt(sector.chunks)}</span><span class="l">Chunks</span><span class="sub">streaming sector chunks</span></div>
    <div class="stat y"><span class="v">${fmt(descs.length)}</span><span class="l">Descriptors</span><span class="sub">sector descriptor rows</span></div>
    <div class="stat g"><span class="v">${fmt(gridCells.size)}</span><span class="l">Grid cells</span><span class="sub">distinct block grid cells</span></div>
    <div class="stat"><span class="v">${fmt(vars.length)}${vars.length >= 200 ? '+' : ''}</span><span class="l">Variant sample</span><span class="sub">${vars.length >= 200 ? 'capped at 200 by API' : 'rows returned in sample'}</span></div>
  </div>
  <div class="detail-grid">
    <div class="vstack">
      <section class="panel rule">
        <div class="panel-title"><h2>Sector descriptors</h2><span class="kicker plain">${fmt(descs.length)} row${descs.length === 1 ? '' : 's'} · ${fmt(blocks.size)} block${blocks.size === 1 ? '' : 's'}</span></div>
        ${descs.length ? `<div class="table-wrap plain"><table class="data-table compact"><thead><tr><th>Block</th><th>Descriptor</th><th>Category</th><th>Grid cell</th><th class="num">Node ranges</th><th class="num">Variants</th></tr></thead><tbody>${descRows}</tbody></table></div>` : '<p class="empty-inline">No sector descriptor rows are recorded for this sector.</p>'}
      </section>
      <section class="panel">
        <div class="panel-title"><h2>Variant sample</h2><span class="kicker plain">${fmt(vars.length)} row${vars.length === 1 ? '' : 's'}${vars.length >= 200 ? ' · capped by API' : ''}</span></div>
        ${vars.length ? `<div class="table-wrap plain scroll-y"><table class="data-table compact"><thead><tr><th>Variant name</th><th>Node reference</th><th>Variant id</th><th class="hide-sm">Block / descriptor / index</th></tr></thead><tbody>${varRows}</tbody></table></div><p class="panel-note">The API returns the first 200 variant rows for this sector. Counts above describe this sample, not necessarily the full variant table.</p>` : '<p class="empty-inline">No sector variants are recorded for this sector.</p>'}
      </section>
      ${rawDetails('Raw sector JSON', { sector, descriptors: descs, variantsSample: vars.slice(0, 20) }, [{ label: 'Sector JSON ↗', href: `/api/world/sector/${enc}` }, { label: 'Key JSON ↗', href: `/api/key/${enc}?catalog=stock251` }])}
    </div>
    <aside class="vstack">
      <section class="panel rule side-card">
        <div class="kicker">On the map</div>
        <h3 style="margin-top:8px">${esc(sp.base || 'Streaming sector')}</h3>
        <p class="method-note">Streaming sectors are decoded from the world study. Each descriptor names a block, a grid cell and how many node ranges or variants it carries. Use the file dossier to see whether this sector has a stored archive copy or references elsewhere.</p>
        <div class="btn-row" style="margin-top:12px"><a class="btn btn-y sm" href="${fileHref(sector.k)}">Open file dossier →</a></div>
      </section>
      <section class="panel side-card">
        <h3>At a glance</h3>
        <dl class="kv" style="margin-top:10px">
          <dt>Category</dt><dd>${categoryTag(sector.category)}</dd>
          <dt>Version</dt><dd>${esc(sector.version ?? '—')}</dd>
          <dt>Chunks</dt><dd>${fmt(sector.chunks)}</dd>
          <dt>Descriptors</dt><dd>${fmt(descs.length)}</dd>
          <dt>Blocks</dt><dd>${fmt(blocks.size)}</dd>
          ${sector.sha ? `<dt>SHA-256</dt><dd class="mono">${esc(sector.sha)}</dd>` : ''}
        </dl>
      </section>
      <section class="panel side-card">
        <h3>On-demand record</h3>
        <p class="method-note">This view reads <code>/api/world/sector/${esc(enc)}</code> when opened. No HTML file was generated for it.</p>
        <div class="btn-row" style="margin-top:11px"><a class="btn ghost xs" href="${esc(`/api/world/sector/${enc}`)}" target="_blank" rel="noopener">Sector JSON ↗</a><a class="btn ghost xs" href="#/world">World index</a></div>
      </section>
    </aside>
  </div>`;
  setView(html);
}
