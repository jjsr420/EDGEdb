'use strict';
/* EDGEdb EDB Explorer — core: constants, formatting, API access, shared UI and search. */

const view = document.getElementById('view');
const topSearch = document.getElementById('topSearch');
const topSearchWrap = document.getElementById('topSearchWrap');
const searchDrop = document.getElementById('searchDrop');
const drawerRoot = document.getElementById('drawerRoot');
const toastEl = document.getElementById('toast');

const CATALOG_LABEL = { stock251: 'Stock 2.51', stock25: 'Stock 2.5' };
const REVIEWS = ['priority', 'mixed', 'unexplained', 'explained'];
const REVIEW_META = {
  priority: { label: 'Priority', desc: 'Evidence points to a likely cause. Needs a decision.' },
  mixed: { label: 'Mixed', desc: 'Some evidence fits; part of the story is still missing.' },
  unexplained: { label: 'Unexplained', desc: 'Nothing recorded yet explains this entry.' },
  explained: { label: 'Explained', desc: 'Evidence accounts for the entry, or the owner closed it with the evidence on record.' },
};
const SECTOR_CATEGORIES = ['Exterior', 'Interior', 'Navigation', 'Quest', 'AlwaysLoaded'];

const SVG_OPEN = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">';
const ico = {
  search: SVG_OPEN + '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l5 5"/></svg>',
  copy: SVG_OPEN + '<rect x="8" y="8" width="11" height="11"/><path d="M5 16V5h11"/></svg>',
  file: SVG_OPEN + '<path d="M6 2.5h8l4 4v15H6z"/><path d="M14 2.5v4h4"/><path d="M9 12h6M9 16h6"/></svg>',
  scene: SVG_OPEN + '<rect x="3" y="5" width="18" height="14"/><path d="M8 5v14M16 5v14M3 10h18M3 14h18"/></svg>',
  world: SVG_OPEN + '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/></svg>',
  quest: SVG_OPEN + '<path d="M6 3h9l3 3v15H6z"/><path d="M9 10l1.6 1.6L13.5 9M9 15.5h6"/></svg>',
  record: SVG_OPEN + '<ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/><path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6"/></svg>',
  radar: SVG_OPEN + '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><path d="M12 12l6-6"/></svg>',
};

/* ---------- Formatting ---------- */

const NF = new Intl.NumberFormat('en-US');
function fmt(n) {
  if (n === null || n === undefined || n === '') return '—';
  const num = Number(n);
  return Number.isFinite(num) ? NF.format(num) : String(n);
}
function fmtCompact(n) {
  if (n === null || n === undefined || n === '') return '—';
  const num = Number(n);
  if (!Number.isFinite(num)) return String(n);
  const abs = Math.abs(num);
  const trim = (v) => v.toFixed(2).replace(/\.?0+$/, '');
  if (abs >= 1e9) return trim(num / 1e9) + 'B';
  if (abs >= 1e6) return trim(num / 1e6) + 'M';
  if (abs >= 1e4) return trim(num / 1e3) + 'K';
  return fmt(num);
}
function fmtBytes(n) {
  const num = Number(n);
  if (!Number.isFinite(num) || num <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let v = num; let i = 0;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return (i === 0 || v >= 100 ? v.toFixed(0) : v.toFixed(1)) + ' ' + units[i];
}
function fmtDate(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }).format(d);
}
function shortHash(s, len = 12) {
  const v = String(s ?? '');
  if (!v) return '—';
  return v.length > len ? v.slice(0, len) + '…' : v;
}
function shortKey(k, max = 34) {
  const s = String(k ?? '');
  if (s.length <= max) return s;
  const tail = Math.max(6, Math.min(10, max - 12));
  return s.slice(0, Math.max(6, max - tail - 1)) + '…' + s.slice(-tail);
}
function truncate(s, max) {
  const v = String(s ?? '');
  return v.length > max ? v.slice(0, Math.max(1, max - 1)) + '…' : v;
}
function splitPath(p) {
  const s = String(p ?? '');
  const i = Math.max(s.lastIndexOf('\\'), s.lastIndexOf('/'));
  return i < 0 ? { base: s, dir: '' } : { base: s.slice(i + 1), dir: s.slice(0, i) };
}
function basename(p) { return splitPath(p).base; }
function extOf(name) {
  const b = splitPath(name).base;
  const i = b.lastIndexOf('.');
  return i > 0 ? b.slice(i + 1).toLowerCase() : '';
}
function parsePage(v) {
  const n = Number.parseInt(v || '1', 10);
  return Number.isFinite(n) && n > 0 ? n : 1;
}
function reviewLabel(r) { return REVIEW_META[r]?.label || (r ? r[0].toUpperCase() + r.slice(1) : 'Unknown'); }
function reviewClass(r) { return REVIEW_META[r] ? 'review-' + r : 'dim'; }
function reviewTone(r) { return r === 'priority' ? 'r' : r === 'mixed' ? 'y' : r === 'explained' ? 'g' : 'c'; }
function reviewToneClass(r) { const t = reviewTone(r); return t === 'r' ? 'r' : t === 'y' ? 'y' : t === 'g' ? 'g' : ''; }
function entryClosed(cls, ev) {
  if (cls && cls.closed === true) return true;
  const flags = ev && ev.flags;
  return Array.isArray(flags) ? flags.includes('closed') : Boolean(flags && typeof flags === 'object' && flags.closed);
}
function normalizeEvidence(ev) {
  if (ev && typeof ev === 'object' && !Array.isArray(ev)) return ev;
  if (typeof ev === 'string' && ev.trim()) {
    try { const p = JSON.parse(ev); if (p && typeof p === 'object' && !Array.isArray(p)) return p; } catch { /* plain text */ }
    return { note: ev };
  }
  return {};
}

/* ---------- Escaping ---------- */

const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
function esc(v) {
  if (v === null || v === undefined) return '';
  return String(v).replace(/[&<>"']/g, (c) => ESC_MAP[c]);
}

/* ---------- Routes & links ---------- */

function apiUrl(path, params = {}) {
  const usp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue;
    usp.set(k, String(v));
  }
  const s = usp.toString();
  return path + (s ? '?' + s : '');
}
function routeUrl(path, params = {}) {
  const usp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue;
    if (k === 'page' && Number(v) <= 1) continue;
    usp.set(k, String(v));
  }
  const s = usp.toString();
  return '#/' + path + (s ? '?' + s : '');
}
const fileHref = (key, catalog) => `#/file/${encodeURIComponent(key)}${catalog && catalog !== 'stock251' ? '?catalog=' + encodeURIComponent(catalog) : ''}`;
const classificationsHref = (key) => routeUrl('table/public/edb_classifications', key ? { eq_key: key } : {});
const entryHref = (key) => classificationsHref(key);
const sceneHref = (key) => `#/scene/${encodeURIComponent(key)}`;
const sectorHref = (key) => `#/sector/${encodeURIComponent(key)}`;
const questHref = (key) => `#/quest/${encodeURIComponent(key)}`;
const recordHref = (k) => `#/record/${encodeURIComponent(k)}`;
const tableHref = (schema, table, params = {}) => routeUrl('table/' + encodeURIComponent(schema) + '/' + encodeURIComponent(table), params);
function parseRoute() {
  const raw = (location.hash || '#/').replace(/^#/, '') || '/';
  const qi = raw.indexOf('?');
  const pathPart = qi >= 0 ? raw.slice(0, qi) : raw;
  const queryPart = qi >= 0 ? raw.slice(qi + 1) : '';
  const segs = pathPart.split('/').filter(Boolean).map((s) => { try { return decodeURIComponent(s); } catch { return s; } });
  return { name: segs[0] || 'home', segs, params: new URLSearchParams(queryPart), raw };
}

/* ---------- API ---------- */

async function api(path) {
  let res;
  try {
    res = await fetch(path, { headers: { accept: 'application/json' } });
  } catch (err) {
    const e = new Error('Could not reach the local API. Check that api.mjs is running.');
    e.cause = err; throw e;
  }
  const text = await res.text();
  let data = null;
  if (text) { try { data = JSON.parse(text); } catch { data = null; } }
  if (!res.ok) {
    const e = new Error(data?.error || `Request failed (${res.status})`);
    e.status = res.status; throw e;
  }
  return data;
}

const cache = { catalogMeta: null, catalogMetaPromise: null, sources: {}, reviewCounts: null, overview: null, overviewPromise: null };

async function getCatalogMeta() {
  if (cache.catalogMeta) return cache.catalogMeta;
  if (!cache.catalogMetaPromise) {
    cache.catalogMetaPromise = api('/api/catalogs').then((d) => {
      const map = {};
      for (const c of d.catalogs || []) map[c.catalog] = c;
      cache.catalogMeta = map; cache.catalogMetaPromise = null; return map;
    }).catch((err) => { cache.catalogMetaPromise = null; throw err; });
  }
  return cache.catalogMetaPromise;
}
async function getSources(catalog) {
  if (!cache.sources[catalog]) {
    cache.sources[catalog] = api(`/api/sources?catalog=${encodeURIComponent(catalog)}`)
      .then((d) => { const m = {}; for (const s of d.sources || []) m[String(s.id)] = s; return m; })
      .catch(() => ({}));
  }
  return cache.sources[catalog];
}
async function getReviewCounts(force = false) {
  if (cache.reviewCounts && !force) return cache.reviewCounts;
  const vals = await Promise.all(REVIEWS.map((r) => api(`/api/classifications?review=${r}&limit=1`).then((d) => Number(d.total ?? 0))));
  const out = {};
  REVIEWS.forEach((r, i) => { out[r] = vals[i]; });
  out.total = vals.reduce((a, b) => a + b, 0);
  out.open = out.priority + out.mixed + out.unexplained;
  cache.reviewCounts = out;
  return out;
}
async function getOverview(force = false) {
  if (cache.overview && !force) return cache.overview;
  if (cache.overviewPromise && !force) return cache.overviewPromise;
  cache.overviewPromise = (async () => {
    const safe = (p) => api(p).catch(() => null);
    const [catalogs, statsResp, tablesResp, structuresResp, sceneResp, sectorTable, questTable, recordsResp, reviews] = await Promise.all([
      getCatalogMeta(),
      api('/api/stats'),
      api('/api/tables'),
      safe('/api/structures'),
      safe('/api/scenes?limit=1&path='),
      safe('/api/table/public/edb_world_sectors?limit=1&cols=k'),
      safe('/api/table/public/edb_quest_resources?limit=1&cols=k'),
      safe('/api/table/s_p4_records/owner?eq_s=0&limit=1&cols=k'),
      getReviewCounts(),
    ]);
    const stats = {};
    for (const row of statsResp.stats || []) { (stats[row.table] ||= {})[row.catalog] = Number(row.rows); }
    const tables = tablesResp.tables || [];
    const tableMap = {};
    for (const t of tables) tableMap[t.schema + '.' + t.table] = t;
    const coreTables = tables.filter((t) => t.group === 'core');
    const structureTables = tables.filter((t) => t.group === 'structures');
    const counts = {
      copies251: stats.inspections?.stock251 ?? null,
      providers251: stats.providers?.stock251 ?? null,
      names251: stats.names?.stock251 ?? null,
      edges251: stats.edges?.stock251 ?? null,
      classifications: stats.classifications?.stock251 ?? reviews.total,
      scenes: sceneResp?.total ?? tableMap['public.edb_scenes']?.rows ?? null,
      sectors: sectorTable?.total ?? tableMap['public.edb_world_sectors']?.rows ?? null,
      quests: questTable?.total ?? tableMap['public.edb_quest_resources']?.rows ?? null,
      questNodes: tableMap['public.edb_quest_nodes']?.rows ?? null,
      records: recordsResp?.total ?? null,
      recordRows: tableMap['s_p4_records.owner']?.rows ?? null,
      tables: tables.length || null,
      coreTables: coreTables.length || null,
      structureTables: structureTables.length || null,
      structureRows: structuresResp ? Number(structuresResp.totalRows) || 0 : null,
      structureSchemas: structuresResp ? (structuresResp.schemas || []).length : null,
      structureFiles: structuresResp ? Number(structuresResp.files) || 0 : null,
    };
    const ov = { catalogs, stats, counts, reviews, tables, tableMap, structures: structuresResp };
    cache.overview = ov; cache.overviewPromise = null;
    return ov;
  })().catch((err) => { cache.overviewPromise = null; throw err; });
  return cache.overviewPromise;
}

/* ---------- Shared UI pieces ---------- */

function setView(html) {
  view.setAttribute('aria-busy', 'false');
  view.innerHTML = `<div class="view-enter">${html}</div>`;
}
function showLoading(html) {
  view.setAttribute('aria-busy', 'true');
  view.innerHTML = html;
}
function homeSkeleton() {
  return `<div class="page-loading" role="status" aria-label="Loading overview">
    <div class="skel skel-line w25" style="height:11px;margin-bottom:18px"></div>
    <div class="skel" style="height:116px;max-width:720px;margin-bottom:18px"></div>
    <div class="skel skel-line" style="height:22px;max-width:600px;margin-bottom:10px"></div>
    <div class="skel skel-line w60" style="height:22px;margin-bottom:26px"></div>
    <div class="skel-grid"><div class="skel skel-card"></div><div class="skel skel-card"></div><div class="skel skel-card"></div><div class="skel skel-card"></div></div>
    <div class="skel skel-panel" style="margin-top:22px"></div>
  </div>`;
}
function listSkeleton() {
  return `<div class="page-loading" role="status" aria-label="Loading">
    <div class="skel skel-line w25" style="height:11px;margin-bottom:14px"></div>
    <div class="skel pl-head"></div><div class="skel pl-sub"></div>
    <div class="skel" style="height:44px;max-width:720px;margin-bottom:18px"></div>
    <div class="loading-block"><div class="skel" style="height:54px"></div><div class="skel" style="height:54px"></div><div class="skel" style="height:54px"></div><div class="skel" style="height:54px"></div><div class="skel" style="height:54px"></div><div class="skel" style="height:54px"></div></div>
  </div>`;
}
function pageHead({ kicker = '', title, lede = '', aside = '', crumb = '' }) {
  return `<section class="page-head"><div class="page-copy">${crumb}${kicker ? `<div class="kicker">${kicker}</div>` : ''}<h1>${title}</h1>${lede ? `<p class="lede">${lede}</p>` : ''}</div>${aside ? `<div class="head-side">${aside}</div>` : ''}</section><div class="head-rule"></div>`;
}
function crumbs(items) {
  return `<nav class="crumbs" aria-label="Breadcrumb">${items.map((it, i) => `${i ? '<span class="sep" aria-hidden="true">/</span>' : ''}${it.href ? `<a href="${it.href}">${esc(it.label)}</a>` : `<span>${esc(it.label)}</span>`}`).join('')}</nav>`;
}
function flagTone(f) {
  const s = String(f).toLowerCase();
  if (/risk|missing|absent|fail|broken|error|unresolved/.test(s)) return 'r';
  if (/conditional|inferred|unverified|mixed|partial|guess/.test(s)) return 'y';
  if (/present|supplied|resolved|explained|ok|healthy/.test(s)) return 'g';
  return 'c';
}
function flagTags(flags) {
  const arr = Array.isArray(flags) ? flags : (flags === null || flags === undefined || flags === '' ? [] : [flags]);
  return arr.map((f) => `<span class="tag ${flagTone(f)}">${esc(f)}</span>`).join(' ');
}
function keyPill(key) {
  return `<span class="key-pill"><code>${esc(key)}</code><button class="icon-btn" type="button" data-copy="${esc(key)}" aria-label="Copy key" title="Copy key">${ico.copy}</button></span>`;
}
function rawDetails(title, obj, links = []) {
  const linkHtml = links.length ? `<div class="raw-links">${links.map((l) => `<a href="${esc(l.href)}" target="_blank" rel="noopener">${esc(l.label)}</a>`).join('')}</div>` : '';
  return `<details class="raw"><summary>${esc(title)}</summary><pre class="code">${esc(JSON.stringify(obj, null, 2))}</pre>${linkHtml}</details>`;
}
function loadingPanel(text) {
  return `<div class="panel loading-block" role="status" aria-live="polite"><div class="skel skel-line w40"></div><div class="skel skel-line"></div><div class="skel skel-line"></div><div class="skel skel-line w60"></div><p class="subtle" style="margin:4px 0 0">${esc(text || 'Loading…')}</p></div>`;
}
function emptyState(title, message, actions = '') {
  return `<div class="empty-state"><div class="es-icon">${ico.radar}</div><h2>${esc(title)}</h2><p>${esc(message)}</p>${actions ? `<div class="btn-row">${actions}</div>` : ''}</div>`;
}
function errorPanel(err, extra = '') {
  return `<div class="error-state" role="alert"><h3>Could not load this view</h3><p>${esc(err?.message || 'Unknown error')}</p>${extra ? `<p class="subtle">${esc(extra)}</p>` : ''}<div class="btn-row"><button class="btn btn-y sm" type="button" data-retry>Try again</button><a class="btn ghost sm" href="/health" target="_blank" rel="noopener">API health ↗</a></div></div>`;
}
function renderError(err) {
  document.title = 'Signal interrupted · EDGEdb EDB Explorer';
  setView(`${pageHead({ kicker: 'Connection problem', title: 'Signal interrupted.', lede: 'The explorer could not load data from the local API.' })}${errorPanel(err, 'Check that api.mjs is running on this address, then try again.')}`);
}
function pagerHTML({ total, limit, page, shownCount, hrefFor, approximate = false }) {
  const totalPages = Math.max(1, Math.ceil(Number(total || 0) / limit));
  const from = Number(total) ? (page - 1) * limit + 1 : 0;
  const to = Number(total) ? Math.min(Number(total), from + Math.max(0, shownCount) - 1) : 0;
  const prev = page > 1 ? `<a class="btn ghost sm" href="${hrefFor(page - 1)}">← Prev</a>` : `<span class="btn ghost sm" aria-disabled="true" style="opacity:.35;pointer-events:none">← Prev</span>`;
  const next = page < totalPages ? `<a class="btn ghost sm" href="${hrefFor(page + 1)}">Next →</a>` : `<span class="btn ghost sm" aria-disabled="true" style="opacity:.35;pointer-events:none">Next →</span>`;
  return `<div class="pager"><span>Showing ${fmt(from)}–${fmt(to)} of ${fmt(total)}${approximate ? ' (approx.)' : ''}</span><div class="pager-btns">${prev}<span class="page-of">Page ${fmt(page)} / ${fmt(totalPages)}</span>${next}</div></div>`;
}

/* ---------- Toast & copy ---------- */

let toastTimer = null;
function toast(msg) {
  if (!toastEl) return;
  toastEl.textContent = msg;
  toastEl.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.remove('show'), 1900);
}
async function copyText(text) {
  try {
    await navigator.clipboard.writeText(String(text));
    toast('Copied to clipboard');
  } catch {
    const ta = document.createElement('textarea');
    ta.value = String(text); ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); toast('Copied to clipboard'); }
    catch { toast('Copy failed'); }
    ta.remove();
  }
}

/* ---------- Search helpers (overlay + search page) ---------- */

// Word splitting lives on the server (searchQuery in api.mjs); filter views send the raw
// value once as like_<col>= and the server splits it.

const SEARCH_SECTIONS = [
  { key: 'names', label: 'Files & names', icon: 'file' },
  { key: 'records', label: 'TweakDB records', icon: 'record' },
  { key: 'labels', label: 'TweakDB labels', icon: 'record' },
  { key: 'scripts', label: 'Script symbols & literals', icon: 'file' },
  { key: 'materials', label: 'Materials, looks & parts', icon: 'scene' },
  { key: 'classifications', label: 'Explanations', icon: 'radar' },
  { key: 'scenes', label: 'Scenes', icon: 'scene' },
  { key: 'world_sectors', label: 'World sectors & variants', icon: 'world' },
  { key: 'quest_resources', label: 'Quest phases, facts & sockets', icon: 'quest' },
  { key: 'documents', label: 'Planning documents', icon: 'file' },
];
function searchHit(section, r) {
  if (section === 'names') {
    const sp = splitPath(r.name || '');
    return {
      href: fileHref(r.k),
      title: sp.base || r.name || 'Unnamed file',
      sub: (sp.dir ? sp.dir + '\\' : '') + r.k,
      tags: '<span class="tag c">file</span>',
    };
  }
  if (section === 'records') {
    return {
      href: recordHref(r.k),
      title: r.name || 'Record ' + r.k,
      sub: `${r.kind || 'record'} · ${r.k}`,
      tags: '<span class="tag y">record</span>',
    };
  }
  if (section === 'labels') {
    return {
      href: tableHref('s_p4_dictionary', 'label', { eq_k: r.k }),
      title: r.name || 'Label ' + r.k,
      sub: `TweakDB label · ${r.k}`,
      tags: '<span class="tag y">label</span>',
    };
  }
  if (section === 'scripts') {
    const tbl = r.tbl === 'literal' ? 'literal' : 'symbol';
    return {
      href: tableHref('s_p4_scripts', tbl, { like_name: r.name || '' }),
      title: r.name || '(unnamed)',
      sub: `${r.kind || 'symbol'}${r.owner ? ' · ' + r.owner : ''} · s_p4_scripts.${tbl}`,
      tags: `<span class="tag c">${esc(tbl)}</span>`,
    };
  }
  if (section === 'materials') {
    const tbl = ['look', 'material', 'part'].includes(r.tbl) ? r.tbl : 'material';
    return {
      href: tableHref('s_materials', tbl, { like_name: r.name || '' }),
      title: r.name || '(unnamed)',
      sub: `s_materials.${tbl}`,
      tags: `<span class="tag ${tbl === 'look' ? 'y' : tbl === 'part' ? 'g' : 'c'}">${esc(tbl)}</span>`,
    };
  }
  if (section === 'documents') {
    const isText = r.hit === 'content';
    return {
      href: tableHref('public', 'edb_documents', { eq_doc: r.doc || '' }),
      title: r.doc || 'Document',
      sub: isText && r.snippet ? `…${r.snippet}…` : `${r.path || ''}${r.bytes !== undefined ? ' · ' + fmtBytes(r.bytes) : ''}`,
      tags: isText ? '<span class="tag y">text match</span>' : '<span class="tag c">document</span>',
    };
  }
  if (section === 'classifications') {
    return {
      href: entryHref(r.key),
      title: r.snippet || r.explanation || r.key,
      sub: r.key,
      tags: `<span class="tag ${reviewClass(r.review)}">${esc(reviewLabel(r.review))}</span>${r.kind ? `<span class="tag c">${esc(r.kind)}</span>` : ''}`,
    };
  }
  if (section === 'scenes') {
    const sp = splitPath(r.path || '');
    return {
      href: sceneHref(r.k),
      title: sp.base || r.path || r.k,
      sub: (sp.dir ? sp.dir + '\\' : '') + r.k + (r.chunks !== undefined && r.chunks !== null ? ' · ' + r.chunks + ' chunks' : ''),
      tags: '<span class="tag g">scene</span>',
    };
  }
  if (section === 'world_sectors') {
    const sp = splitPath(r.path || '');
    return {
      href: sectorHref(r.k),
      title: sp.base || r.path || r.k,
      sub: (sp.dir ? sp.dir + '\\' : '') + r.k + (r.hit ? ' · variant ' + r.hit : ''),
      tags: r.category ? `<span class="tag y">${esc(r.category)}</span>` : '<span class="tag c">sector</span>',
    };
  }
  if (section === 'quest_resources') {
    const sp = splitPath(r.path || '');
    return {
      href: questHref(r.k),
      title: sp.base || r.path || r.k,
      sub: (sp.dir ? sp.dir + '\\' : '') + r.k + (r.root ? ' · ' + r.root : '') + (r.hit ? ' · matched ' + r.hit : ''),
      tags: '<span class="tag y">quest</span>',
    };
  }
  return { href: '#/', title: r.name || r.key || r.k || 'Result', sub: '', tags: '' };
}
function searchDropHTML(data, q) {
  const sections = data.sections || [];
  const groups = [];
  for (const meta of SEARCH_SECTIONS) {
    const sec = sections.find((s) => s.section === meta.key);
    if (!sec || !sec.rows?.length) continue;
    const rows = sec.rows.map((r) => {
      const h = searchHit(meta.key, r);
      return `<a class="sd-hit" href="${h.href}"><span class="ico">${ico[meta.icon]}</span><span class="txt"><span class="t">${esc(h.title)}</span><span class="s">${esc(h.sub)}</span></span><span class="go" aria-hidden="true">→</span></a>`;
    }).join('');
    groups.push(`<div class="sd-group"><div class="sd-label">${esc(meta.label)} <span>${sec.more ? 'top matches' : fmt(sec.rows.length)}</span></div>${rows}</div>`);
  }
  if (!groups.length) {
    return `<div class="sd-top"><span>Search results</span><b>${esc(q)}</b></div><div class="sd-msg">No matches yet. Try a shorter word or a key fragment.</div>`;
  }
  return `<div class="sd-top"><span>Search results</span><b>${esc(q)}</b></div>${groups.join('')}<div class="sd-foot"><span>Across files, records, labels, scripts, materials, explanations, scenes, sectors, quests &amp; documents</span><a href="${esc(routeUrl('search', { q }))}">All results →</a></div>`;
}

let searchSeq = 0;
let searchTimer = null;
let searchIsOpen = false;
function openSearchDrop() {
  searchDrop.hidden = false;
  searchIsOpen = true;
  topSearch.setAttribute('aria-expanded', 'true');
}
function closeSearchDrop() {
  if (!searchDrop.hidden) searchDrop.hidden = true;
  searchIsOpen = false;
  topSearch.setAttribute('aria-expanded', 'false');
}
async function runTopSearch(rawQ) {
  const q = String(rawQ || '').trim();
  const seq = ++searchSeq;
  if (q.length < 2) { closeSearchDrop(); topSearchWrap.classList.remove('busy'); return; }
  openSearchDrop();
  topSearchWrap.classList.add('busy');
  searchDrop.innerHTML = `<div class="sd-msg">Searching the archive for “${esc(q)}”…</div>`;
  try {
    const data = await api(`/api/search?q=${encodeURIComponent(q)}&per=5`);
    if (seq !== searchSeq) return;
    searchDrop.innerHTML = searchDropHTML(data, q);
  } catch (err) {
    if (seq !== searchSeq) return;
    searchDrop.innerHTML = `<div class="sd-msg error">${esc(err.message)}</div>`;
  } finally {
    if (seq === searchSeq) topSearchWrap.classList.remove('busy');
  }
}
function bindTopSearch() {
  if (!topSearch) return;
  topSearch.addEventListener('input', () => {
    clearTimeout(searchTimer);
    const q = topSearch.value.trim();
    if (q.length < 2) {
      searchSeq++; searchIsOpen && closeSearchDrop();
      topSearchWrap.classList.remove('busy');
      return;
    }
    searchTimer = setTimeout(() => runTopSearch(q), 230);
  });
  topSearch.addEventListener('focus', () => {
    const q = topSearch.value.trim();
    if (q.length >= 2 && searchDrop.hidden) runTopSearch(q);
  });
  topSearch.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      const q = topSearch.value.trim();
      if (q.length < 2) { toast('Type at least 2 characters to search'); return; }
      closeSearchDrop(); topSearch.blur();
      navigate(routeUrl('search', { q }));
    } else if (e.key === 'Escape') {
      closeSearchDrop(); topSearch.blur();
    }
  });
}
