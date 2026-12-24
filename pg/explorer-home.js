'use strict';
/* EDGEdb EDB Explorer — overview home and search page. */

function signalPanelHTML(ov) {
  const { counts, reviews, catalogs } = ov;
  const cat = catalogs.stock251 || {};
  const total = Math.max(1, Number(reviews.total) || 0);
  const stack = REVIEWS.map((r) => `<i class="seg-${r}" style="width:${((reviews[r] || 0) / total * 100).toFixed(2)}%"></i>`).join('');
  const legend = REVIEWS.map((r) => `<span><i class="lg-${r}" aria-hidden="true"></i>${REVIEW_META[r].label} ${fmt(reviews[r])}</span>`).join('');
  const imported = cat.imported_at ? fmtDate(cat.imported_at) : '';
  return `<aside class="signal-panel" aria-label="Live database pulse">
    <div class="signal-scan" aria-hidden="true"></div>
    <div class="signal-head"><span class="kicker">Live archive pulse</span><span class="tag g"><span class="dot" aria-hidden="true"></span>API live</span></div>
    <div class="signal-build">
      <div class="sb-label">Current build</div>
      <div class="sb-value">1.0 (Alpha)</div>
      <div class="sb-sub">stock251 · snapshot ${esc(shortHash(cat.snapshot, 14))}${imported ? ' · imported ' + esc(imported) : ''}</div>
    </div>
    <div class="signal-grid">
      <div class="sig-stat"><span class="sv">${fmt(counts.copies251)}</span><span class="sl">Stored copies</span></div>
      <div class="sig-stat"><span class="sv c">${fmt(counts.edges251)}</span><span class="sl">Import links</span></div>
      <div class="sig-stat"><span class="sv y" title="${esc(fmt(counts.structureRows))} rows">${fmtCompact(counts.structureRows)}</span><span class="sl">Structure rows</span></div>
    </div>
    <div class="signal-foot"><span><b>${fmt(counts.scenes)}</b> scenes</span><span><b>${fmt(counts.sectors)}</b> sectors</span><span><b>${fmt(counts.quests)}</b> quest phases</span></div>
  </aside>`;
}

function renderHomeHTML(ov) {
  const { counts, reviews, catalogs, stats } = ov;
  const cat = catalogs.stock251 || {};
  const cat25 = catalogs.stock25 || {};

  const trails = [
    { tone: 'c', icon: ico.file, title: 'Files & resources', href: '#/search', count: fmt(counts.copies251), unit: 'stored copies · stock 2.51', desc: 'Start with a name, then see every stored copy, the files it points at and what references it.' },
    { tone: 'g', icon: ico.scene, title: 'Scenes', href: '#/scenes', count: fmt(counts.scenes), unit: 'scene rows', desc: 'Decoded conversation and cutscene resources, plus the quest nodes that call them.' },
    { tone: 'c', icon: ico.world, title: 'World sectors', href: '#/world', count: fmt(counts.sectors), unit: 'streaming sectors', desc: 'City streaming sectors by category, with descriptors, grid cells and variant samples.' },
    { tone: 'y', icon: ico.quest, title: 'Quests', href: '#/quests', count: fmt(counts.quests), unit: 'quest phase resources', desc: 'Quest phase graphs and the targets their nodes point at, with names resolved.' },
    { tone: 'y', icon: ico.record, title: 'Records', href: '#/records', count: fmt(counts.records), unit: 'base-edition records', desc: 'TweakDB records by name and kind. Open one for its editions, fields and references.' },
    { tone: 'a', icon: ico.radar, title: 'Data library', href: '#/library', count: fmt(counts.tables), unit: 'tables', desc: 'Every decoded table in the database, searchable and filterable, with live row counts.' },
  ];
  const trailCards = trails.map((t, i) => `<a class="trail tone-${t.tone}" href="${t.href}">
      <div class="trail-top"><span class="trail-icon">${t.icon}</span><span class="trail-idx">${String(i + 1).padStart(2, '0')} / 06</span></div>
      <h3>${esc(t.title)}</h3>
      <p>${esc(t.desc)}</p>
      <div class="trail-foot"><span class="trail-metric"><span class="trail-count">${t.count}</span><span class="trail-unit">${esc(t.unit)}</span></span><span class="trail-arrow" aria-hidden="true">→</span></div>
    </a>`).join('');

  const row = (label, sub, a, b, text = false) => {
    let delta = '';
    if (!text && Number.isFinite(Number(a)) && Number.isFinite(Number(b))) {
      const d = Number(b) - Number(a);
      if (d > 0) delta = `<span class="delta">+${fmt(d)}</span>`;
    }
    return `<tr><td class="metric">${esc(label)}${sub ? `<small>${esc(sub)}</small>` : ''}</td><td class="num">${text ? esc(a ?? '—') : fmt(a)}</td><td class="num current">${text ? esc(b ?? '—') : fmt(b)}${delta}</td></tr>`;
  };
  const compareRows = [
    row('Build', '', cat25.build || '—', cat.build || '—', true),
    row('Snapshot', 'pinned evidence pointer', shortHash(cat25.snapshot, 12), shortHash(cat.snapshot, 12), true),
    row('Named entries', 'edb_names rows', stats.names?.stock25, stats.names?.stock251),
    row('Stored copies', 'edb_inspections rows', stats.inspections?.stock25, stats.inspections?.stock251),
    row('Import links', 'edb_edges rows', stats.edges?.stock25, stats.edges?.stock251),
  ].join('');

  const scaleRows = [
    ['Data tables', `${fmt(counts.coreTables)} core · ${fmt(counts.structureTables)} structure`, fmt(counts.tables)],
    ['Structure schemas', `${fmt(counts.structureFiles)} manifest sources`, fmt(counts.structureSchemas)],
    ['Structure rows', 'imported SQLite structure dumps', fmtCompact(counts.structureRows), fmt(counts.structureRows)],
    ['Quest nodes', 'decoded P6 node rows', fmtCompact(counts.questNodes), fmt(counts.questNodes)],
    ['Record owners', 'TweakDB owner rows, all editions', fmtCompact(counts.recordRows), fmt(counts.recordRows)],
  ].map(([label, sub, value, full]) => `<div class="scale-row"><span>${esc(label)}<small class="muted" style="display:block;font-size:13px;line-height:1.3">${esc(sub)}</small></span><b class="c"${full ? ` title="${esc(full)}"` : ''}>${value}</b></div>`).join('');

  return `<section class="hero">
    <div class="hero-copy">
      <div class="hero-eyebrow"><span class="signal-pip" aria-hidden="true"></span>EDGEdb database · shipped-file evidence</div>
      <h1 class="hero-title"><span class="line">Explore</span><span class="line"><span class="edb">EDB</span><span class="dot">.</span></span></h1>
      <p class="hero-lede">A guided way into the shipped files of Cyberpunk 2077. Start with a name, follow what it points to, or open any table in the data library.</p>
      <form class="hero-search" data-form="search" role="search" autocomplete="off">
        ${ico.search}
        <input name="q" type="text" inputmode="search" placeholder="Search files, records, labels, explanations, scenes, quests…" aria-label="Search EDB" spellcheck="false">
        <button class="btn btn-y" type="submit">Search <span aria-hidden="true">→</span></button>
      </form>
      <div class="hero-quick"><span class="quick-label">Try</span>${['katana', 'q305', 'Arasaka Tower', 'CanAskToFollow'].map((q) => `<button class="chip" type="button" data-search-chip="${esc(q)}">${esc(q)}</button>`).join('')}</div>
      <div class="hero-meta"><span><b>Read-only</b> window</span><span><b>${fmt(counts.copies251)}</b> stored copies in stock 2.51</span><span><b>On demand</b> — no generated pages</span></div>
    </div>
    ${signalPanelHTML(ov)}
  </section>

  <section class="sec" aria-labelledby="trailsTitle">
    <div class="sec-head"><div><div class="kicker">01 / Choose a trail</div><h2 id="trailsTitle">What do you want to follow?</h2></div><p class="sec-aside">Six ways in. Each opens live views over the same database; nothing is pre-built per entity.</p></div>
    <div class="trail-grid">${trailCards}</div>
  </section>

  <section class="sec" aria-labelledby="compareTitle">
    <div class="sec-head"><div><div class="kicker">03 / Provenance</div><h2 id="compareTitle">Two builds, side by side.</h2></div><p class="sec-aside">Stock 2.51 is the default for search and decoded tables. Counts come from live API queries; large table totals may be planner estimates. <a href="#/library">Browse the data library →</a></p></div>
    <div class="compare-wrap">
      <div class="table-wrap"><table class="compare-table">
        <thead><tr><th>Metric</th><th class="num">Stock 2.5</th><th class="num current">Stock 2.51 · current</th></tr></thead>
        <tbody>${compareRows}</tbody>
      </table></div>
      <div class="panel rule scale-card">
        <div><div class="kicker">Database footprint</div><h3 style="font-size:24px;margin-top:7px">Everything in one place.</h3></div>
        <div class="scale-list">${scaleRows}</div>
        <p class="panel-note">Decoded tables and raw structure dumps share one read-only API. <a href="#/library">Open the data library →</a></p>
      </div>
    </div>
  </section>

  <section class="sec" aria-labelledby="notesTitle">
    <div class="sec-head"><div><div class="kicker">04 / Field notes</div><h2 id="notesTitle">How to read this place.</h2></div></div>
    <div class="notes-grid">
      <div class="note-card"><h3>Read-only by design</h3><p>The explorer only calls GET routes. The query console's SQL endpoint accepts SELECT or WITH inside a read-only transaction.</p></div>
      <div class="note-card"><h3>On demand, never pre-built</h3><p>One template renders every view in your browser from live queries. No per-entity HTML files are written to disk.</p></div>
      <div class="note-card"><h3>Evidence, not runtime</h3><p>Counts describe files on disk. A missing mention is a question for investigation, not proof that the game misbehaves.</p></div>
    </div>
  </section>`;
}

async function renderHome(route, token, stale) {
  document.title = 'Overview · EDGEdb EDB Explorer';
  showLoading(homeSkeleton());
  const ov = await getOverview();
  if (stale()) return;
  setView(renderHomeHTML(ov));
}

/* ---------- Search page ---------- */

function searchPageHeadHTML() {
  return `${pageHead({
    kicker: 'Files & resources / Search',
    title: 'Search the archive.',
    lede: 'One box across file names, TweakDB records and labels, script symbols, scenes, world sectors, quest phases, materials, explanations and planning documents. Start with a common word, a path fragment or part of a key. Spaces, underscores, hyphens and CamelCase are treated alike, and word order does not matter.',
    aside: '<span class="tag c">stock 2.51</span><a class="btn ghost sm" href="#/library">Data library →</a>',
  })}`;
}
function searchBoxHTML(q) {
  const examples = ['katana', 'q305', 'Arasaka Tower', 'CanAskToFollow', 'RegisterToHUDManagerTask', 'exterior', 'sq023'];
  return `<section class="search-hero-box cut">
    <form class="searchbox" data-form="search" role="search" autocomplete="off">
      <input class="input" type="text" inputmode="search" name="q" value="${esc(q)}" placeholder="Search files, records, labels, scripts, explanations, scenes, sectors, quests, materials, documents — try katana or q305" aria-label="Search EDB" spellcheck="false">
      <button class="btn btn-y sm" type="submit">Search →</button>
    </form>
    <div class="search-examples"><span class="quick-label">Examples</span>${examples.map((term) => `<a class="chip" href="${routeUrl('search', { q: term })}">${esc(term)}</a>`).join('')}</div>
  </section>`;
}
function searchStartHTML() {
  return `<div class="notes-grid" style="margin-top:18px">
    <div class="note-card"><h3>Looking for a file?</h3><p>Results put readable names first. Pick one to open its dossier: archive copies, import links and decoded uses in one place.</p><div class="btn-row" style="margin-top:11px"><a class="btn ghost xs" href="#/library">Browse data tables →</a></div></div>
    <div class="note-card"><h3>Looking for a word or a name?</h3><p>Records, TweakDB labels, script symbols, materials, sector variants, quest facts, explanation rows and planning documents share the same box. Every table can also be opened and searched in the <a href="#/library">data library</a>.</p><div class="btn-row" style="margin-top:11px"><a class="btn ghost xs" href="#/scenes">Scenes</a><a class="btn ghost xs" href="#/world">World</a><a class="btn ghost xs" href="#/quests">Quests</a><a class="btn ghost xs" href="#/records">Records</a></div></div>
  </div>`;
}

function searchSectionHTML(meta, sec) {
  const rows = sec.rows.map((r) => {
    const h = searchHit(meta.key, r);
    return `<a class="result-row" href="${h.href}"><span class="rr-arrow" aria-hidden="true">→</span><span class="rr-main"><span class="rr-title">${esc(h.title)}</span><span class="rr-sub">${esc(h.sub)}</span></span><span class="rr-side">${h.tags}</span></a>`;
  }).join('');
  const note = sec.more ? 'first 25 · refine to narrow' : fmt(sec.rows.length) + ' result' + (sec.rows.length === 1 ? '' : 's');
  return `<section class="panel result-section"><div class="result-section-head"><span class="rs-title">${ico[meta.icon]}${esc(meta.label)}</span><span class="rs-note">${note}</span></div>${rows}${sec.more ? '<div class="result-more">More matches exist in this group. Refine the query to narrow the list.</div>' : ''}</section>`;
}

async function renderSearch(route, token, stale) {
  const q = (route.params.get('q') || '').trim();
  document.title = q ? `Search: ${q} · EDGEdb EDB Explorer` : 'Search · EDGEdb EDB Explorer';
  if (document.activeElement !== topSearch) topSearch.value = q;
  const headHtml = searchPageHeadHTML() + searchBoxHTML(q);
  if (q.length < 2) {
    setView(headHtml + (q ? `<div class="panel" style="margin-top:16px"><p class="empty-inline">Type at least two characters to search across the archive.</p></div>` : searchStartHTML()));
    return;
  }
  showLoading(`<div class="view-enter">${headHtml}<div id="searchResults">${loadingPanel(`Searching for “${q}”…`)}</div></div>`);
  let data;
  try {
    data = await api(`/api/search?q=${encodeURIComponent(q)}&per=25&deep=1`);
  } catch (err) {
    if (stale()) return;
    view.setAttribute('aria-busy', 'false');
    const target = document.getElementById('searchResults');
    if (target) target.innerHTML = errorPanel(err);
    return;
  }
  if (stale()) return;
  const bySection = new Map();
  for (const s of data.sections || []) bySection.set(s.section, s);
  const found = [];
  for (const meta of SEARCH_SECTIONS) {
    const sec = bySection.get(meta.key);
    if (sec && Array.isArray(sec.rows) && sec.rows.length) found.push({ meta, sec });
  }
  const shown = found.reduce((a, f) => a + f.sec.rows.length, 0);
  const anyMore = found.some((f) => f.sec.more);
  const summary = shown ? `${fmt(shown)}${anyMore ? '+' : ''} match${shown === 1 ? '' : 'es'} in ${found.length} group${found.length === 1 ? '' : 's'}` : 'No matches';
  const sectionsHtml = found.map(({ meta, sec }) => searchSectionHTML(meta, sec)).join('');
  const resultsHtml = shown
    ? `<div class="result-line"><span>${summary} for “<b>${esc(q)}</b>”</span><span>Search covers names, records, labels, scripts, materials, explanations, scenes, sectors, quests and documents.</span></div><div class="search-results">${sectionsHtml}</div>`
    : `<div class="result-line"><span>${summary} for “<b>${esc(q)}</b>”</span></div>${emptyState('No matches in the archive', `Nothing matched “${q}” in file names, TweakDB records or labels, script symbols, explanations, scenes, sectors, quests, materials or planning-document names, paths and bodies. Try a shorter word or a different spelling. Spaces, underscores, hyphens and CamelCase are treated alike, and word order does not matter. Readable dialogue and localization text is not in this database.`, '<a class="btn btn-y sm" href="#/search">Clear search</a><a class="btn ghost sm" href="#/library">Browse data library</a>')}`;
  const target = document.getElementById('searchResults');
  if (!target) return;
  view.setAttribute('aria-busy', 'false');
  target.innerHTML = resultsHtml;
}
