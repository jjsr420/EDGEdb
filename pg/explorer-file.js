'use strict';
/* EDGEdb EDB Explorer — file dossier view. */

let texturePreviewUrl = null;
function clearTexturePreviewUrl() {
  if (texturePreviewUrl) {
    URL.revokeObjectURL(texturePreviewUrl);
    texturePreviewUrl = null;
  }
}

function catalogLabel(c) { return CATALOG_LABEL[c] || c || '—'; }

function statusTone(status) {
  const v = String(status || '').toLowerCase();
  if (!v) return 'dim';
  if (/ok|present|valid|complete|clean|match|stored/.test(v)) return 'g';
  if (/missing|fail|error|bad|absent|broken/.test(v)) return 'r';
  return 'y';
}

function renderEdgeList(edges, dir, names, total, catalog) {
  const list = (edges || []).slice(0, 100);
  if (!list.length) return `<p class="empty-inline">No import edges recorded for this key in ${esc(catalogLabel(catalog))}${dir === 'out' ? ' going out' : ' coming in'}.</p>`;
  const rows = list.map((e) => {
    const other = dir === 'out' ? e.dst : e.src;
    const name = names[other] || '';
    const sp = splitPath(name);
    const title = sp.base || name || shortKey(other, 34);
    const meta = [`<span class="verb">${esc(e.verb || 'imports')}</span>`];
    if (e.label) meta.push(`<span>label ${esc(e.label)}</span>`);
    if (e.pos !== undefined && e.pos !== null && e.pos !== '') meta.push(`<span>pos ${esc(e.pos)}</span>`);
    return `<a class="edge-row" href="${fileHref(other, catalog)}" title="${esc(name ? name + ' · ' + other : other)}">
      <span class="edge-dir ${dir}" aria-hidden="true">${dir === 'out' ? '→' : '←'}</span>
      <span class="edge-main"><span class="en">${esc(title)}</span><span class="ek">${esc(other)}</span></span>
      <span class="edge-meta">${meta.join('')}</span>
    </a>`;
  }).join('');
  const more = Number(total) > list.length
    ? `<p class="edge-more-note">Showing first ${list.length} of ${fmt(total)} ${dir === 'out' ? 'outgoing' : 'incoming'} import edges. This view loads up to 100 per direction; the query console can go deeper.</p>`
    : '';
  return `<div class="edge-list">${rows}</div>${more}`;
}

function renderGraphSVG(graph, centerKey, centerName, catalog) {
  const nodes = Array.isArray(graph?.nodes) ? graph.nodes : [];
  if (nodes.length <= 1) return '';
  const center = nodes.find((n) => n.k === centerKey) || { k: centerKey, name: centerName || '', center: true, degree: 0 };
  const edges = Array.isArray(graph?.edges) ? graph.edges : [];
  const outSet = new Set(); const inSet = new Set();
  for (const e of edges) {
    if (e.src === centerKey) outSet.add(e.dst);
    if (e.dst === centerKey) inSet.add(e.src);
  }
  const others = nodes.filter((n) => n.k !== centerKey);
  const connected = others.filter((n) => outSet.has(n.k) || inSet.has(n.k));
  const candidates = connected.length ? connected : others;
  const shown = candidates.slice(0, 20);
  const W = 720, H = 400, cx = 360, cy = 194, rx = 260, ry = 140;
  const pos = new Map();
  shown.forEach((n, i) => {
    const angle = -Math.PI / 2 + (2 * Math.PI * i) / Math.max(1, shown.length);
    pos.set(n.k, { x: cx + Math.cos(angle) * rx, y: cy + Math.sin(angle) * ry });
  });
  const lines = shown.map((n) => {
    const p = pos.get(n.k);
    const both = outSet.has(n.k) && inSet.has(n.k);
    const cls = outSet.has(n.k) ? 'out' : inSet.has(n.k) ? 'in' : 'faint';
    return `<line class="g-edge ${cls}" x1="${cx}" y1="${cy}" x2="${p.x.toFixed(1)}" y2="${p.y.toFixed(1)}"/>${both ? '' : ''}`;
  }).join('');
  const nodeParts = shown.map((n) => {
    const p = pos.get(n.k);
    const sp = splitPath(n.name || '');
    const label = truncate(sp.base || n.name || 'unnamed', 16);
    const fullName = n.name || '(no readable name)';
    const stroke = outSet.has(n.k) ? '#fcee0a' : inSet.has(n.k) ? '#19f3ff' : '#8a93a8';
    return `<a href="${esc(fileHref(n.k, catalog))}" aria-label="${esc(fullName)}"><title>${esc(fullName + ' · ' + n.k + ' · degree ' + (n.degree ?? 0))}</title><circle class="g-node-shape" cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="5.5" fill="#10131b" stroke="${stroke}" stroke-width="1.6"/><text class="g-label" x="${p.x.toFixed(1)}" y="${(p.y + 20).toFixed(1)}">${esc(label)}</text></a>`;
  }).join('');
  const centerLabel = truncate(splitPath(centerName || center.name || '').base || 'this key', 17);
  const centerNode = `<a href="${esc(fileHref(centerKey, catalog))}" aria-label="Current key"><title>${esc((center.name || centerName || 'Current key') + ' · ' + centerKey)}</title><rect class="g-node-shape" x="${cx - 76}" y="${cy - 18}" width="152" height="36" fill="#fcee0a" stroke="#fcee0a" stroke-width="1"/><text class="g-center-label" x="${cx}" y="${cy + 3.5}">${esc(centerLabel)}</text></a>`;
  const capped = Boolean(graph?.truncated?.nodes || graph?.truncated?.edges);
  const note = `Showing ${shown.length} of ${candidates.length} direct neighbor${candidates.length === 1 ? '' : 's'}${capped ? ' · graph capped' : ''} · click a node to open its dossier`;
  return `<div class="graph-wrap"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Radial map of direct connections"><g>${lines}</g><g>${nodeParts}${centerNode}</g></svg><div class="graph-legend"><span><i class="gl-out"></i>points to</span><span><i class="gl-in"></i>referenced by</span><span class="gl-note">${esc(note)}</span></div></div>`;
}

function renderUsageHTML({ scenes, sectors, questRes, questNodes }) {
  if (!scenes.length && !sectors.length && !questRes.length && !questNodes.length) {
    return '<p class="empty-inline">Not recorded as a scene, world sector, quest phase or quest target in the decoded tables.</p>';
  }
  const cards = [];
  const limit = 6;
  if (scenes.length) {
    const rows = scenes.slice(0, limit).map((s) => {
      const sp = splitPath(s.path || '');
      return `<a class="usage-link" href="${sceneHref(s.k)}">${esc(sp.base || s.path || s.k)}<small>${esc(s.k)} · ${esc(s.chunks ?? '—')} chunks · ${esc(s.entry_points ?? '—')} entry</small></a>`;
    }).join('');
    cards.push(`<div class="usage-card"><div class="uc-head">Scenes <span>${fmt(scenes.length)}</span></div>${rows}${scenes.length > limit ? `<div class="more">+${fmt(scenes.length - limit)} more scene row${scenes.length - limit === 1 ? '' : 's'}</div>` : ''}</div>`);
  }
  if (sectors.length) {
    const rows = sectors.slice(0, limit).map((s) => {
      const sp = splitPath(s.path || '');
      return `<a class="usage-link" href="${sectorHref(s.k)}">${esc(sp.base || s.path || s.k)}<small>${esc(s.k)} · ${esc(s.category || 'sector')} · ${esc(s.chunks ?? '—')} chunks</small></a>`;
    }).join('');
    cards.push(`<div class="usage-card"><div class="uc-head">World sectors <span>${fmt(sectors.length)}</span></div>${rows}${sectors.length > limit ? `<div class="more">+${fmt(sectors.length - limit)} more sector row${sectors.length - limit === 1 ? '' : 's'}</div>` : ''}</div>`);
  }
  if (questRes.length) {
    const rows = questRes.slice(0, limit).map((q) => {
      const sp = splitPath(q.path || '');
      return `<a class="usage-link" href="${questHref(q.k)}">${esc(sp.base || q.path || q.k)}<small>${esc(q.k)} · ${esc(q.root || 'quest')} · ${esc(q.chunks ?? '—')} chunks</small></a>`;
    }).join('');
    cards.push(`<div class="usage-card"><div class="uc-head">Quest phases <span>${fmt(questRes.length)}</span></div>${rows}${questRes.length > limit ? `<div class="more">+${fmt(questRes.length - limit)} more quest row${questRes.length - limit === 1 ? '' : 's'}</div>` : ''}</div>`);
  }
  if (questNodes.length) {
    const rows = questNodes.slice(0, limit).map((n) => `<div class="usage-link">node ${esc(n.node_id ?? '—')} · ${esc(n.class || 'quest node')}<small>chunk ${esc(n.chunk ?? '—')} · ${esc(n.socket_count ?? 0)} socket${Number(n.socket_count) === 1 ? '' : 's'}${n.target_kind ? ' · target ' + esc(n.target_kind) : ''}</small></div>`).join('');
    cards.push(`<div class="usage-card"><div class="uc-head">Quest targets <span>${fmt(questNodes.length)}${questNodes.length >= 50 ? '+' : ''}</span></div>${rows}${questNodes.length > limit ? `<div class="more">API returns the first 50 targeting nodes; showing ${limit}.</div>` : ''}</div>`);
  }
  return `<div class="usage-grid">${cards.join('')}</div>`;
}

function renderRepairHTML(sections) {
  const applied = sections.repair_applied_names || [];
  const synth = sections.repair_synthesized_record || [];
  const links = sections.repair_links || [];
  if (!applied.length && !synth.length && !links.length) return '';
  const blocks = [];
  if (applied.length) {
    blocks.push(`<div class="mini-heading">Applied names (${fmt(applied.length)})</div>${applied.slice(0, 20).map((r) => `<div class="copy-row"><div class="cr-top"><span class="cr-archive">${esc(r.name || r.k || 'applied name')}</span><span class="tag-row">${r.kind ? `<span class="tag c">${esc(r.kind)}</span>` : ''}${r.cat ? `<span class="tag dim">${esc(r.cat)}${r.edition ? ' · ' + esc(r.edition) : ''}</span>` : ''}</span></div><div class="cr-meta">${r.basis ? 'basis: ' + esc(r.basis) : ''}${r.evidence ? ' · evidence recorded' : ''}</div></div>`).join('')}`);
  }
  if (synth.length) {
    blocks.push(`<div class="mini-heading">Synthesized record (${fmt(synth.length)})</div>${synth.map((r) => `<div class="copy-row"><div class="cr-top"><span class="cr-archive">${esc(r.name || r.k || 'synthesized record')}</span>${r.kind ? `<span class="tag c">${esc(r.kind)}</span>` : ''}</div><div class="cr-meta">${r.basis ? 'basis: ' + esc(r.basis) : ''}</div></div>`).join('')}`);
  }
  if (links.length) {
    blocks.push(`<div class="mini-heading">Repaired links (${fmt(links.length)})</div>${links.slice(0, 20).map((r) => `<div class="copy-row"><div class="cr-top"><span class="cr-archive">${esc(r.fromName || 'record ' + r.fromK)} <span class="txt-c">→</span> ${esc(r.field || 'field')}</span><span class="tag dim">${esc(r.cat || '')}${r.edition ? ' · ' + esc(r.edition) : ''}</span></div><div class="cr-meta">target: ${esc(r.toName || 'record ' + r.toK)}${r.flat ? ' · flat ' + esc(r.flat) : ''}</div></div>`).join('')}`);
  }
  return `<section class="panel"><div class="panel-title"><h2>Repair layer</h2><span class="kicker plain">owner-verified repairs</span></div>${blocks.join('')}</section>`;
}

function archiveCopiesHTML(providers, inspections, sourcesByCat, selectedCatalog) {
  const other = selectedCatalog === 'stock25' ? 'stock251' : 'stock25';
  const inspMap = new Map();
  for (const i of inspections) {
    const k = `${i.catalog}|${i.sid}|${i.ordinal}`;
    if (!inspMap.has(k)) inspMap.set(k, i);
  }
  return [selectedCatalog, other].map((cat) => {
    const rows = providers.filter((p) => p.catalog === cat);
    const shown = rows.slice(0, 12);
    let body;
    if (!rows.length) {
      body = '<p class="empty-inline">No stored copy in this build.</p>';
    } else {
      body = shown.map((p) => {
        const insp = inspMap.get(`${p.catalog}|${p.sid}|${p.ordinal}`);
        const src = sourcesByCat[cat]?.[String(p.sid)];
        const archive = src?.name || `archive #${p.sid}`;
        const status = insp?.status || '';
        const sizes = [];
        if (p.raw_size) sizes.push(fmtBytes(p.raw_size));
        if (p.stored_size && p.stored_size !== p.raw_size) sizes.push('stored ' + fmtBytes(p.stored_size));
        return `<div class="copy-row">
          <div class="cr-top"><span class="cr-archive" title="${esc(archive)}">${esc(basename(archive))}</span>${status ? `<span class="tag ${statusTone(status)}">${esc(status)}</span>` : ''}</div>
          <div class="cr-meta">sid <b>${esc(p.sid)}:${esc(p.ordinal)}</b>${insp?.kind ? ` · kind <b>${esc(insp.kind)}</b>` : ''}${sizes.length ? ' · ' + esc(sizes.join(' / ')) : ''}</div>
          ${insp ? `<div class="cr-meta">inspection${insp.version ? ' v' + esc(insp.version) : ''}${insp.flags ? ' · flags ' + esc(insp.flags) : ''}${insp.imports !== undefined && insp.imports !== null ? ' · imports ' + esc(insp.imports) : ''}</div>` : ''}
        </div>`;
      }).join('') + (rows.length > shown.length ? `<p class="edge-more-note">Showing ${shown.length} of ${fmt(rows.length)} copies in this build.</p>` : '');
    }
    return `<div class="copy-group"><div class="copy-group-head"><span>${esc(catalogLabel(cat))}</span><span>${fmt(rows.length)} cop${rows.length === 1 ? 'y' : 'ies'}</span></div>${body}</div>`;
  }).join('');
}

function fileClassificationHTML(cls) {
  if (!cls) {
    return `<section class="panel"><div class="panel-title"><h2>Status</h2><span class="kicker plain">stock 2.51</span></div><p class="empty-inline"></p></section>`;
  }
  const ev = normalizeEvidence(cls.evidence);
  const flags = ev.flags !== undefined && (!Array.isArray(ev.flags) || ev.flags.length)
    ? `<div class="cls-foot"><span class="subtle">Evidence flags</span>${flagTags(ev.flags)}</div>` : '';
  return `<section class="panel status-card cls-${esc(cls.review)}">
    <div class="panel-title"><div class="kicker">stock 2.51</div><a class="btn ghost xs" href="${entryHref(cls.key)}">Details →</a></div>
    <div class="cls-top"><span class="tag ${reviewClass(cls.review)}">${esc(reviewLabel(cls.review))}</span>${entryClosed(cls, ev) ? '<span class="tag solid-g">closed</span>' : ''}<span class="tag c">${esc(cls.kind || 'unknown kind')}</span>${cls.data_type ? `<span class="tag y">${esc(cls.data_type)}</span>` : ''}</div>
    <p class="cls-ex">${esc(cls.explanation || 'No explanation text is recorded for this entry.')}</p>
    ${flags}
  </section>`;
}

function renderFileMissing(key, catalog) {
  setView(`<div class="entity-head">
    ${crumbs([{ label: 'Overview', href: '#/' }, { label: 'File dossier' }])}
    <div class="entity-top">
      <div class="entity-title-wrap">
        <div class="entity-meta"><span class="tag y">File dossier</span><span class="tag dim">${esc(catalogLabel(catalog))}</span></div>
        <h1 class="entity-title">Unnamed key</h1>
        <div class="key-line">${keyPill(key)}</div>
      </div>
      <div class="entity-actions"><a class="btn ghost sm" href="#/search">Search files</a><a class="btn ghost sm" href="#/library">Data library</a></div>
    </div>
    <div class="head-rule" style="margin-top:20px"></div>
  </div>
  ${emptyState('No record for this key', 'Neither the catalogue tables returned anything for this key. Check the key, or search for a name instead.', '<a class="btn btn-y sm" href="#/search">Search the archive</a><a class="btn ghost sm" href="#/">Back to overview</a>')}`);
}

function texturePreviewHTML({ key, catalog, textureName, copies, status }) {
  if (!textureName || !copies) return '';
  const enabled = Boolean(status?.enabled);
  const limits = status?.limits || {};
  const maxSource = Number(limits.maxSourceBytes) || 64 * 1024 * 1024;
  const maxPng = Number(limits.maxPngBytes) || 32 * 1024 * 1024;
  const maxDim = Number(limits.maxDimension) || 16384;
  let body;
  if (!enabled) {
    const reason = status
      ? (status.reason || 'Texture preview is off for this local API process.')
      : 'Texture preview status is unavailable. Restart api.mjs so it serves /api/preview.';
    body = `<p class="tp-note">${esc(reason)}</p>
      <p class="tp-note">Start <code>api.mjs</code> with <code>EDGEDB_PREVIEW=1</code> and <code>EDGEDB_GAME_ROOT</code> set to the matching local game folder, then reload this page.</p>`;
  } else {
    body = `<div class="tp-actions">
        <button class="btn btn-y sm" type="button" id="tpShow" data-tp-show>Show texture</button>
        <span class="tp-hint">Decoded on this computer with the local REDbridge runtime. Nothing is uploaded or saved.</span>
      </div>
      <div class="tp-stage" id="tpStage" hidden></div>
      <p class="tp-error" id="tpError" role="alert" hidden></p>
      <div class="tp-meta" id="tpMeta" hidden></div>
      <p class="panel-note">Reads one stored archive copy, checks the archive hashes and builds a PNG on demand. Limits: ${esc(fmtBytes(maxSource))} source, ${esc(fmtBytes(maxPng))} PNG, ${esc(fmt(maxDim))} px per side. The game files stay read-only.</p>`;
  }
  return `<section class="panel texture-panel" id="texturePanel" data-preview-key="${esc(key)}" data-preview-catalog="${esc(catalog)}" data-preview-name="${esc(textureName)}">
    <div class="panel-title"><h2>Texture preview</h2><span class="kicker plain">${esc(basename(textureName))} · ${fmt(copies)} cop${copies === 1 ? 'y' : 'ies'}</span></div>
    ${body}
  </section>`;
}

function wireTexturePreview(key, catalog) {
  const panel = document.getElementById('texturePanel');
  if (!panel) return;
  const button = panel.querySelector('[data-tp-show]');
  const stage = panel.querySelector('#tpStage');
  const errorEl = panel.querySelector('#tpError');
  const metaEl = panel.querySelector('#tpMeta');
  if (!button || !stage || !errorEl || !metaEl) return;
  const textureName = panel.dataset.previewName || 'texture';
  button.addEventListener('click', async () => {
    clearTexturePreviewUrl();
    button.disabled = true;
    button.textContent = 'Decoding texture…';
    errorEl.hidden = true;
    errorEl.textContent = '';
    metaEl.hidden = true;
    metaEl.textContent = '';
    stage.hidden = false;
    stage.innerHTML = '<p class="tp-loading">Reading the stored copy and decoding it on this computer…</p>';
    try {
      const res = await fetch(`/api/preview/${encodeURIComponent(key)}?catalog=${encodeURIComponent(catalog)}`, {
        headers: { accept: 'image/png' }, cache: 'no-store',
      });
      if (!res.ok) {
        let message = `Texture preview failed (${res.status}).`;
        try {
          const data = await res.json();
          if (data?.error) message = data.error;
        } catch { /* keep the status message */ }
        throw new Error(message);
      }
      const type = res.headers.get('content-type') || '';
      if (!type.startsWith('image/png')) throw new Error('The local API did not return a PNG image.');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      texturePreviewUrl = url;
      const img = new Image();
      img.className = 'tp-image';
      img.alt = `Decoded texture preview: ${basename(textureName)}`;
      img.decoding = 'async';
      img.src = url;
      await new Promise((resolve, reject) => {
        img.onload = resolve;
        img.onerror = () => reject(new Error('The browser could not display the returned PNG image.'));
      });
      if (!stage.isConnected) { clearTexturePreviewUrl(); return; }
      stage.innerHTML = '';
      stage.appendChild(img);
      const archive = res.headers.get('x-edgedb-preview-archive') || '';
      const copy = res.headers.get('x-edgedb-preview-copy') || '';
      const copies = Number(res.headers.get('x-edgedb-preview-copies') || 1);
      const dims = res.headers.get('x-edgedb-preview-dimensions') || '';
      const sourceBytes = Number(res.headers.get('x-edgedb-preview-source-bytes') || 0);
      const digest = res.headers.get('x-edgedb-preview-sha1') || '';
      const decoder = res.headers.get('x-edgedb-preview-decoder') || '';
      const bits = [];
      if (archive) bits.push(`<b>${esc(archive)}</b>${copy ? ` · copy ${esc(copy)}${copies > 1 ? ` of ${copies}` : ''}` : ''}`);
      if (dims) bits.push(`${esc(dims)} px · PNG ${esc(fmtBytes(blob.size))}${sourceBytes ? ` · source ${esc(fmtBytes(sourceBytes))}` : ''}`);
      if (digest) bits.push(`source SHA-1 ${esc(shortHash(digest, 16))}`);
      if (decoder) bits.push(esc(decoder));
      metaEl.innerHTML = bits.join('<br>');
      metaEl.hidden = false;
      button.disabled = false;
      button.textContent = 'Reload texture';
    } catch (err) {
      clearTexturePreviewUrl();
      stage.hidden = true;
      stage.innerHTML = '';
      errorEl.hidden = false;
      errorEl.textContent = err?.message || 'Texture preview failed.';
      button.disabled = false;
      button.textContent = 'Try again';
    }
  });
}

async function renderFile(route, token, stale) {
  const key = route.segs[1] || '';
  const catalog = route.params.get('catalog') === 'stock25' ? 'stock25' : 'stock251';
  const enc = encodeURIComponent(key);
  document.title = `${shortKey(key, 36)} · File dossier · EDGEdb EDB Explorer`;
  clearTexturePreviewUrl();
  showLoading(listSkeleton());
  if (!key) {
    setView(pageHead({ kicker: 'File dossier', title: 'No key given.', lede: 'Choose a file from search or a search result.' }) + emptyState('No key', 'This link does not include a depot key.', '<a class="btn btn-y sm" href="#/search">Search the archive</a>'));
    return;
  }
  const safe = (p) => api(p).catch(() => null);
  const [data, graph, outData, inData, src251, src25, previewState] = await Promise.all([
    api(`/api/key/${enc}?catalog=${catalog}`),
    safe(`/api/graph/${enc}?catalog=${catalog}&depth=1&maxEdges=160&maxNodes=160`),
    safe(`/api/edges?src=${enc}&catalog=${encodeURIComponent(catalog)}&limit=100`),
    safe(`/api/edges?dst=${enc}&catalog=${encodeURIComponent(catalog)}&limit=100`),
    getSources('stock251'),
    getSources('stock25'),
    safe('/api/preview'),
  ]);
  if (stale()) return;

  const sections = {};
  for (const s of data.sections || []) sections[s.section] = s.rows || [];
  if (!Object.keys(sections).some((k) => (sections[k] || []).length)) {
    renderFileMissing(key, catalog);
    return;
  }
  const rows = (name) => sections[name] || [];
  const names = rows('names');
  const providers = rows('providers');
  const inspections = rows('inspections');
  const primary = names.find((n) => n.catalog === catalog) || names.find((n) => n.catalog === 'stock251') || names[0] || null;
  const primaryName = primary?.name || '';
  const sp = splitPath(primaryName);
  const prov251 = providers.filter((p) => p.catalog === 'stock251');
  const prov25 = providers.filter((p) => p.catalog === 'stock25');
  const provSel = catalog === 'stock25' ? prov25 : prov251;
  const clsRows = rows('classification');
  const cls = clsRows.find((r) => r.catalog === 'stock251') || clsRows[0] || null;
  const fallbackOut = rows('edges_out').filter((e) => e.catalog === catalog);
  const fallbackIn = rows('edges_in').filter((e) => e.catalog === catalog);
  const edgesOut = outData?.edges || fallbackOut;
  const edgesIn = inData?.edges || fallbackIn;
  const edgesOutTotal = Number(outData?.total ?? edgesOut.length);
  const edgesInTotal = Number(inData?.total ?? edgesIn.length);
  const graphNames = {};
  for (const n of graph?.nodes || []) if (n.name && n.k !== key) graphNames[n.k] = n.name;
  const scenes = rows('scenes');
  const sectors = rows('world_sectors');
  const questRes = rows('quest_resources');
  const questNodes = rows('quest_nodes');
  const usageCount = scenes.length + sectors.length + questRes.length + questNodes.length;
  const usageBits = [];
  if (scenes.length) usageBits.push(`${fmt(scenes.length)} scene${scenes.length === 1 ? '' : 's'}`);
  if (sectors.length) usageBits.push(`${fmt(sectors.length)} sector${sectors.length === 1 ? '' : 's'}`);
  if (questRes.length) usageBits.push(`${fmt(questRes.length)} quest phase${questRes.length === 1 ? '' : 's'}`);
  if (questNodes.length) usageBits.push(`${fmt(questNodes.length)} quest target${questNodes.length === 1 ? '' : 's'}`);
  const usageSummary = usageBits.join(' · ') || 'no decoded uses recorded';

  const base = sp.base || (primaryName ? primaryName : 'Unnamed key');
  const dot = base.lastIndexOf('.');
  const titleHTML = primaryName
    ? (dot > 0 ? `${esc(base.slice(0, dot))}<span class="ext">${esc(base.slice(dot))}</span>` : esc(base))
    : 'Unnamed key';
  const ext = primaryName ? extOf(primaryName) : '';
  const catalogNames = names.filter((n) => n.catalog === catalog);
  const textureName = (catalogNames.find((n) => extOf(n.name) === 'xbm') || {}).name || '';
  const texturePanel = texturePreviewHTML({ key, catalog, textureName, copies: provSel.length, status: previewState });
  const copyBadge = provSel.length
    ? `<span class="tag g"><span class="dot" aria-hidden="true"></span>Stored in ${esc(catalogLabel(catalog))}</span>`
    : `<span class="tag r">Missing from ${esc(catalogLabel(catalog))}</span>`;
  const clsBadge = cls ? `<span class="tag ${reviewClass(cls.review)}">${esc(reviewLabel(cls.review))}${cls.kind ? ' · ' + esc(cls.kind) : ''}</span>` : '';
  const toggle = `<div class="tabs" role="group" aria-label="Build"><a class="tab${catalog === 'stock251' ? ' active' : ''}" href="${fileHref(key, 'stock251')}"${catalog === 'stock251' ? ' aria-current="true"' : ''}>Stock 2.51</a><a class="tab${catalog === 'stock25' ? ' active' : ''}" href="${fileHref(key, 'stock25')}"${catalog === 'stock25' ? ' aria-current="true"' : ''}>Stock 2.5</a></div>`;

  const statsHtml = `<div class="stat-grid">
    <div class="stat ${provSel.length ? 'c' : 'r'}"><span class="v">${fmt(provSel.length)}</span><span class="l">Archive copies · ${esc(catalogLabel(catalog))}</span><span class="sub">stock 2.51: ${fmt(prov251.length)} · stock 2.5: ${fmt(prov25.length)}</span></div>
    <div class="stat y"><span class="v">${fmt(edgesOutTotal)}</span><span class="l">Points to</span><span class="sub">${edgesOutTotal > edgesOut.length ? `first ${edgesOut.length} listed below` : 'import edges in this build'}</span></div>
    <div class="stat c"><span class="v">${fmt(edgesInTotal)}</span><span class="l">Referenced by</span><span class="sub">${edgesInTotal > edgesIn.length ? `first ${edgesIn.length} listed below` : 'import edges in this build'}</span></div>
    <div class="stat ${cls ? reviewToneClass(cls.review) : ''}"><span class="v small">${cls ? esc(reviewLabel(cls.review)) : '—'}</span><span class="l">Status</span><span class="sub">${cls ? esc(String(cls.kind || 'unknown') + (cls.data_type ? ' · ' + cls.data_type : '')) : 'no explanation row in stock 2.51'}</span></div>
    <div class="stat g"><span class="v">${fmt(usageCount)}</span><span class="l">Decoded uses</span><span class="sub">${esc(usageSummary)}</span></div>
  </div>`;

  const graphPanel = graph && (graph.nodes || []).length > 1
    ? `<section class="panel"><div class="panel-title"><h2>Local connections</h2><span class="kicker plain">${esc(catalogLabel(catalog))} · depth 1</span></div>${renderGraphSVG(graph, key, primaryName, catalog)}</section>`
    : '';
  const connectionsPanel = `<section class="panel">
    <div class="panel-title"><h2>Connections</h2><span class="kicker plain">${esc(catalogLabel(catalog))} import graph · up to 100 per direction</span></div>
    <div class="tabs edge-tabs" role="tablist" aria-label="Connection direction">
      <button class="tab active" type="button" role="tab" aria-selected="true" data-edge-tab="out">Points to <span class="n">${fmt(edgesOutTotal)}</span></button>
      <button class="tab" type="button" role="tab" aria-selected="false" data-edge-tab="in">Referenced by <span class="n">${fmt(edgesInTotal)}</span></button>
    </div>
    <div class="edge-pane active" id="edgePaneOut" role="tabpanel">${renderEdgeList(edgesOut, 'out', graphNames, edgesOutTotal, catalog)}</div>
    <div class="edge-pane" id="edgePaneIn" role="tabpanel">${renderEdgeList(edgesIn, 'in', graphNames, edgesInTotal, catalog)}</div>
  </section>`;
  const usagePanel = `<section class="panel"><div class="panel-title"><h2>Where it appears</h2><span class="kicker plain">decoded P6 / P7 tables</span></div>${renderUsageHTML({ scenes, sectors, questRes, questNodes })}</section>`;
  const repairHtml = renderRepairHTML(sections);
  const rawPanel = `<section class="panel"><div class="panel-title"><h2>Raw record</h2><span class="kicker plain">from /api/key</span></div>${rawDetails('Raw JSON for this key', data, [
    { label: 'Key JSON ↗', href: `/api/key/${enc}?catalog=${catalog}` },
    { label: 'Graph JSON ↗', href: `/api/graph/${enc}?catalog=${catalog}&depth=1` },
    { label: 'Outgoing edges JSON ↗', href: `/api/edges?src=${enc}&catalog=${catalog}&limit=100` },
    { label: 'Incoming edges JSON ↗', href: `/api/edges?dst=${enc}&catalog=${catalog}&limit=100` },
  ])}</section>`;

  const sortedNames = [...names].sort((a, b) => Number(b.catalog === catalog) - Number(a.catalog === catalog));
  const namesHtml = sortedNames.length
    ? sortedNames.map((n) => `<div class="name-row"><div class="nr-name">${esc(n.name || '(no name text)')}</div><div class="nr-meta"><span class="tag ${n.catalog === catalog ? 'c' : 'dim'}">${esc(catalogLabel(n.catalog))}</span>${n.origin ? `<span>${esc(n.origin)}</span>` : ''}</div></div>`).join('')
    : '<p class="empty-inline">No readable name is recorded in either build.</p>';

  const html = `<div class="entity-head">
    ${crumbs([{ label: 'Overview', href: '#/' }, { label: 'File dossier' }, { label: shortKey(key, 28) }])}
    <div class="entity-top">
      <div class="entity-title-wrap">
        <div class="entity-meta"><span class="tag y">File dossier</span>${copyBadge}${clsBadge}${ext ? `<span class="tag dim">.${esc(ext)}</span>` : ''}</div>
        <h1 class="entity-title">${titleHTML}</h1>
        <div class="entity-sub">${primaryName ? esc(primaryName) : 'No readable name is recorded in either build.'}</div>
        <div class="key-line">${keyPill(key)}</div>
      </div>
      <div class="entity-actions">
        ${toggle}
        ${cls ? `<a class="btn btn-y sm" href="${entryHref(key)}">Details →</a>` : ''}
        <button class="btn ghost sm" type="button" data-copy="${esc(key)}">Copy key</button>
      </div>
    </div>
  </div>
  <div class="head-rule"></div>
  ${statsHtml}
  <div class="file-layout">
    <div class="vstack">
      ${texturePanel}
      ${fileClassificationHTML(cls)}
      ${graphPanel}
      ${connectionsPanel}
      ${usagePanel}
      ${repairHtml}
      ${rawPanel}
    </div>
    <aside class="vstack">
      <section class="panel side-card">
        <div class="panel-title"><h3>Known names</h3><span class="kicker plain">${fmt(names.length)}</span></div>
        ${namesHtml}
      </section>
      <section class="panel side-card">
        <div class="panel-title"><h3>Archive copies</h3><span class="kicker plain">providers + inspections</span></div>
        ${archiveCopiesHTML(providers, inspections, { stock251: src251, stock25: src25 }, catalog)}
        <p class="panel-note">Archive names come from <code>/api/sources</code>; copy rows combine providers and inspections for this key.</p>
      </section>
      <section class="panel side-card">
        <h3>On-demand record</h3>
        <p class="method-note">Read fresh from <code>/api/key/${esc(enc)}?catalog=${esc(catalog)}</code>. Copies also combine providers, inspections and sources.</p>
        <div class="btn-row" style="margin-top:11px">
          <a class="btn ghost xs" href="${esc(`/api/key/${enc}?catalog=${catalog}`)}" target="_blank" rel="noopener">Key JSON ↗</a>
          <a class="btn ghost xs" href="${esc(`/api/graph/${enc}?catalog=${catalog}&depth=1`)}" target="_blank" rel="noopener">Graph JSON ↗</a>
          <a class="btn ghost xs" href="/console">Console ↗</a>
        </div>
      </section>
    </aside>
  </div>`;
  setView(html);
  wireTexturePreview(key, catalog);
}

window.addEventListener('hashchange', () => {
  if (parseRoute().name !== 'file') clearTexturePreviewUrl();
});
