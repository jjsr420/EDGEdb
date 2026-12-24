'use strict';
/* EDGEdb EDB Explorer — TweakDB record list and record detail views. */

const RECORD_EDITION_FALLBACK = {
  '0': { cat: 'stock25', edition: 'base', file: 'tweakdb.bin' },
  '1': { cat: 'stock25', edition: 'ep1', file: 'tweakdb_ep1.bin' },
  '2': { cat: 'stock251', edition: 'base', file: 'tweakdb.bin' },
  '3': { cat: 'stock251', edition: 'ep1', file: 'tweakdb_ep1.bin' },
};

function recordRefHTML(rawId, resolved) {
  if (rawId === null || rawId === undefined || rawId === '') return '<span class="muted">—</span>';
  const s = String(rawId);
  const name = resolved?.[s] || '';
  const isDepot = s.startsWith('depot:');
  const isNumeric = /^\d{4,}$/.test(s);
  const display = name ? (isDepot ? (splitPath(name).base || name) : name) : (isDepot ? shortKey(s, 30) : 'Record ' + s);
  const href = isDepot ? fileHref(s) : isNumeric ? recordHref(s) : '';
  const titleAttr = name ? ` title="${esc(name)}"` : '';
  const main = href ? `<a class="entity-link" href="${href}"${titleAttr}>${esc(display)}</a>` : `<span${titleAttr}>${esc(display)}</span>`;
  const sub = name ? `<span class="subtle" style="display:block;font:400 11px/1.4 var(--mono);color:var(--dim);overflow-wrap:anywhere">${esc(s)}</span>` : '';
  return main + sub;
}

async function renderRecords(route, token, stale) {
  const q = (route.params.get('q') || '').trim();
  const page = parsePage(route.params.get('page'));
  const LIMIT = 30;
  document.title = 'Records · EDGEdb EDB Explorer';
  showLoading(listSkeleton());
  const params = { eq_s: 0, cols: 'k,kind,name,at,n,extra', order: 'name', dir: 'asc', limit: LIMIT, offset: (page - 1) * LIMIT };
  if (q) params.like_name = q;
  const data = await api(apiUrl('/api/table/s_p4_records/owner', params));
  if (stale()) return;
  const rows = data.rows || [];
  const total = Number(data.total || 0);
  const totalPages = Math.max(1, Math.ceil(total / LIMIT));
  const approximate = Boolean(data.totalIsEstimate) && !q;
  const head = pageHead({
    kicker: 'TweakDB records / Base edition index',
    title: 'Records.',
    lede: 'TweakDB record owners by name and kind. Open one to see its cached editions, fields and resolved references. This list shows base-edition records (s=0); the detail view shows all editions.',
    aside: `<span class="tag y">${fmt(total)}${approximate ? '≈' : ''} records</span><span class="tag dim">base edition · s=0</span>`,
  });
  const form = `<form class="filter-form" data-form="records-filter">
    <input class="input" type="text" name="q" value="${esc(q)}" placeholder="Filter records by name — try Katana or Oda.Hurt" aria-label="Filter records by name" spellcheck="false" style="flex:1 1 260px">
    <button class="btn ghost sm" type="submit">Filter</button>
    ${q ? '<a class="chip" href="#/records">Reset</a>' : ''}
  </form>`;
  const examples = `<div class="search-examples" style="margin-bottom:12px"><span class="quick-label">Examples</span>${['Katana', 'Oda.Hurt', 'Ability', 'Query.'].map((term) => `<a class="chip" href="${routeUrl('records', { q: term })}">${esc(term)}</a>`).join('')}</div>`;
  let body;
  if (!rows.length) {
    const pastEnd = page > totalPages && total > 0;
    body = `<div class="toolbar">${form}</div>${examples}<div class="result-line"><span>${q ? `No records matched “<b>${esc(q)}</b>”` : 'No record owner rows recorded'}</span></div>` + (pastEnd
      ? emptyState('That page is past the end.', `There are ${fmt(totalPages)} page${totalPages === 1 ? '' : 's'} for this view.`, `<a class="btn btn-y sm" href="${routeUrl('records', { q, page: totalPages })}">Go to last page</a><a class="btn ghost sm" href="${routeUrl('records', { q })}">First page</a>`)
      : emptyState('No records found.', q ? `No record name contains “${q}”. Try a shorter fragment such as Katana, Oda or Perk.` : 'The record owner table is empty.', `<a class="btn btn-y sm" href="#/records">Clear filter</a><a class="btn ghost sm" href="#/library">Open data library</a>`));
  } else {
    const table = `<div class="table-wrap"><table class="data-table">
      <thead><tr><th>Record name</th><th>Kind</th><th class="hide-sm">Record id</th><th class="num">Fields</th><th class="num hide-sm">Extra</th><th></th></tr></thead>
      <tbody>${rows.map((r) => {
        const href = recordHref(r.k);
        return `<tr data-href="${href}"><td><a class="entity-link" href="${href}">${esc(r.name || 'Unnamed record')}</a></td><td><span class="tag c">${esc(r.kind || 'unknown')}</span></td><td class="hide-sm"><span class="key-cell">${esc(r.k)}</span></td><td class="num">${fmt(r.n)}</td><td class="num hide-sm">${esc(r.extra ?? '—')}</td><td class="go-col" aria-hidden="true">→</td></tr>`;
      }).join('')}</tbody>
    </table>${pagerHTML({ total, limit: LIMIT, page, shownCount: rows.length, approximate, hrefFor: (p) => routeUrl('records', { q, page: p }) })}</div>`;
    body = `<div class="toolbar">${form}</div>${examples}<div class="result-line"><span>${q ? `Record names containing “<b>${esc(q)}</b>”` : 'Base-edition record owners, ordered by name'}</span><span>${approximate ? 'Unfiltered total is a planner estimate' : 'Filtered totals are exact'} · rows are unique per base-edition record</span></div>${table}`;
  }
  setView(head + body);
}

async function renderRecord(route, token, stale) {
  const k = route.segs[1] || '';
  const enc = encodeURIComponent(k);
  document.title = `Record ${shortKey(k, 24)} · EDGEdb EDB Explorer`;
  showLoading(listSkeleton());
  if (!k) {
    setView(pageHead({ kicker: 'Records', title: 'No record id given.', lede: 'Choose a record from the index.' }) + emptyState('No record id', 'This link does not include a TweakDB record id.', '<a class="btn btn-y sm" href="#/records">Open records</a>'));
    return;
  }
  const safe = (p) => api(p).catch((err) => ({ __error: err }));
  const ownerUrl = apiUrl('/api/table/s_p4_records/owner', { eq_k: k, limit: 20, cols: 's,k,kind,name,at,n,extra' });
  const outUrl = apiUrl('/api/table/s_p4_records/supplement', { eq_src: k, order: 'field', dir: 'asc', limit: 100 });
  const inUrl = apiUrl('/api/table/s_p4_records/supplement', { eq_dst: k, order: 'src', dir: 'asc', limit: 100 });
  const [ownerData, sourceRes, outRes, inRes] = await Promise.all([
    api(ownerUrl),
    safe('/api/table/s_p4_records/source?limit=10&cols=s,cat,edition,file'),
    safe(outUrl),
    safe(inUrl),
  ]);
  if (stale()) return;
  const ownerRows = [...(ownerData.rows || [])].sort((a, b) => Number(a.s) - Number(b.s));
  if (!ownerRows.length) {
    setView(pageHead({ kicker: 'Records / Not found', title: 'Record not found.', lede: 'No TweakDB owner row exists for this record id.' }) + emptyState('No record for this id', `The record owner table has no row for ${k}. The id may belong to a different table, or the link may be stale.`, '<a class="btn btn-y sm" href="#/records">← Records</a><a class="btn ghost sm" href="#/library">Data library</a>'));
    return;
  }
  const sourceRows = Array.isArray(sourceRes?.rows) ? sourceRes.rows : [];
  const sourceMap = new Map(sourceRows.map((r) => [String(r.s), r]));
  const editionInfo = (s) => {
    const key = String(s);
    const src = sourceMap.get(key) || RECORD_EDITION_FALLBACK[key] || {};
    return { cat: src.cat || '', edition: src.edition || '', file: src.file || 'tweakdb.bin', known: sourceMap.has(key) || Boolean(RECORD_EDITION_FALLBACK[key]) };
  };
  const editionLabel = (s) => {
    const e = editionInfo(s);
    const cat = e.cat ? catalogLabel(e.cat) : 'source ' + s;
    return cat + (e.edition ? ' · ' + String(e.edition).toUpperCase() : '');
  };

  const primary = ownerRows.find((r) => String(r.s) === '0') || ownerRows[0];
  const name = (ownerRows.find((r) => r.name) || {}).name || '';
  const kind = primary.kind || (ownerRows.find((r) => r.kind) || {}).kind || '';
  const sp = splitPath(name || '');
  const displayName = name ? (sp.base || name) : 'Unnamed record';

  const outErr = outRes?.__error || null;
  const outOk = !outErr;
  const outRows = outOk ? (outRes.rows || []) : [];
  const outTotal = outOk ? Number(outRes.total ?? outRows.length) : null;
  const outResolved = outOk ? (outRes.resolved || {}) : {};
  const inErr = inRes?.__error || null;
  const inOk = !inErr;
  const inRows = inOk ? (inRes.rows || []) : [];
  const inTotal = inOk ? Number(inRes.total ?? inRows.length) : null;
  const inResolved = inOk ? (inRes.resolved || {}) : {};

  const outHtml = outErr
    ? `<div class="error-state"><h3>Could not load outgoing fields</h3><p>${esc(outErr.message)}</p></div>`
    : outRows.length
      ? `<div class="table-wrap plain scroll-y"><table class="data-table compact"><thead><tr><th>Field</th><th class="num">Idx</th><th>Target value</th><th>Value record</th><th class="num hide-sm">s</th></tr></thead><tbody>${outRows.map((r) => `<tr><td><code>${esc(r.field || '—')}</code></td><td class="num">${r.idx === null || r.idx === undefined || r.idx === '' ? '—' : esc(r.idx)}</td><td>${recordRefHTML(r.dst, outResolved)}</td><td>${recordRefHTML(r.k, outResolved)}</td><td class="num hide-sm">${esc(r.s ?? '—')}</td></tr>`).join('')}</tbody></table></div><p class="panel-note">${outTotal > outRows.length ? `Showing the first ${outRows.length} of ${fmt(outTotal)} outgoing rows.` : `${fmt(outTotal)} outgoing row${outTotal === 1 ? '' : 's'} recorded.`} Values are resolved through the TweakDB dictionary and equipment tables where possible.</p>`
      : '<p class="empty-inline">No outgoing field or reference rows are recorded for this record in the supplement table.</p>';

  const inHtml = inErr
    ? `<div class="error-state"><h3>Could not load incoming references</h3><p>${esc(inErr.message)}</p></div>`
    : inRows.length
      ? `<div class="table-wrap plain scroll-y"><table class="data-table compact"><thead><tr><th>Source record</th><th>Field</th><th class="num">Idx</th><th>Value record</th><th class="num hide-sm">s</th></tr></thead><tbody>${inRows.map((r) => `<tr><td>${recordRefHTML(r.src, inResolved)}</td><td><code>${esc(r.field || '—')}</code></td><td class="num">${r.idx === null || r.idx === undefined || r.idx === '' ? '—' : esc(r.idx)}</td><td>${recordRefHTML(r.k, inResolved)}</td><td class="num hide-sm">${esc(r.s ?? '—')}</td></tr>`).join('')}</tbody></table></div><p class="panel-note">${inTotal > inRows.length ? `Showing the first ${inRows.length} of ${fmt(inTotal)} incoming rows.` : `${fmt(inTotal)} incoming row${inTotal === 1 ? '' : 's'} where this record is the destination.`}</p>`
      : '<p class="empty-inline">No incoming supplement rows use this record as their destination. Absence here does not mean nothing references it; other tables and import edges may still point at it.</p>';

  const editionRows = ownerRows.map((r) => {
    const info = editionInfo(r.s);
    const tone = info.cat === 'stock251' ? 'c' : info.cat === 'stock25' ? 'dim' : 'y';
    return `<tr><td><span class="tag ${tone}">${esc(editionLabel(r.s))}</span></td><td><code>${esc(info.file)}</code></td><td class="hide-sm"><span class="key-cell">s=${esc(r.s)}</span></td><td class="num">${esc(r.at ?? '—')}</td><td class="num">${fmt(r.n)}</td><td class="num hide-sm">${esc(r.extra ?? '—')}</td></tr>`;
  }).join('');

  const parts = name.split('.');
  let familyQ = '';
  if (name) {
    if (name.includes('_inline')) familyQ = name.split('_inline')[0];
    else if (parts.length > 2) familyQ = parts.slice(0, 2).join('.');
    else if (parts.length === 2) familyQ = parts[0];
    else familyQ = name;
  }
  const relatedBtn = familyQ ? `<a class="btn ghost sm" href="${routeUrl('records', { q: familyQ })}" title="${esc('Search records containing ' + familyQ)}">Related records</a>` : '';

  const html = `<div class="entity-head">
    ${crumbs([{ label: 'Overview', href: '#/' }, { label: 'Records', href: '#/records' }, { label: truncate(displayName, 34) }])}
    <div class="entity-top">
      <div class="entity-title-wrap">
        <div class="entity-meta"><span class="tag y">Record</span>${kind ? `<span class="tag c">${esc(kind)}</span>` : ''}<span class="tag dim">TweakDB owner</span><span class="tag dim">${fmt(ownerRows.length)} edition${ownerRows.length === 1 ? '' : 's'}</span></div>
        <h1 class="entity-title record-name">${esc(displayName)}</h1>
        <div class="entity-sub">${name ? esc(name) : 'This record has no readable name in the cached editions.'}</div>
        <div class="key-line">${keyPill(k)}</div>
      </div>
      <div class="entity-actions">${relatedBtn}<button class="btn ghost sm" type="button" data-copy="${esc(k)}">Copy id</button><a class="btn ghost sm" href="#/records">← Records</a></div>
    </div>
    <div class="head-rule" style="margin-top:20px"></div>
  </div>
  <div class="stat-grid">
    <div class="stat c"><span class="v small">${esc(kind || 'Unknown')}</span><span class="l">Record kind</span><span class="sub">owner kind from the TweakDB cache</span></div>
    <div class="stat y"><span class="v">${fmt(ownerRows.length)}</span><span class="l">Cached editions</span><span class="sub">stock 2.5 / 2.51 · base / EP1</span></div>
    <div class="stat c"><span class="v">${fmt(outTotal)}</span><span class="l">Outgoing fields</span><span class="sub">${outErr ? 'count not available' : outTotal > outRows.length ? `first ${outRows.length} listed below` : 'supplement rows from this record'}</span></div>
    <div class="stat g"><span class="v">${fmt(inTotal)}</span><span class="l">Incoming references</span><span class="sub">${inErr ? 'count not available' : inTotal > inRows.length ? `first ${inRows.length} listed below` : 'supplement rows ending here'}</span></div>
  </div>
  <div class="detail-grid">
    <div class="vstack">
      <section class="panel rule">
        <div class="panel-title"><h2>Editions &amp; owner rows</h2><span class="kicker plain">s_p4_records.owner</span></div>
        <div class="table-wrap plain"><table class="data-table compact">
          <thead><tr><th>Edition</th><th>Source file</th><th class="hide-sm">Code</th><th class="num">At</th><th class="num">Fields n</th><th class="num hide-sm">Extra</th></tr></thead>
          <tbody>${editionRows}</tbody>
        </table></div>
        <p class="panel-note">One owner row exists per cached edition that contains this record. Edition labels come from <code>s_p4_records.source</code>; <code>s</code> is the edition code stored on each row.</p>
      </section>
      <section class="panel">
        <div class="panel-title"><h2>Outgoing fields &amp; references</h2><span class="kicker plain">${outTotal === null ? 'supplement' : fmt(outTotal) + ' row' + (outTotal === 1 ? '' : 's')}</span></div>
        ${outHtml}
      </section>
      <section class="panel">
        <div class="panel-title"><h2>Referenced by</h2><span class="kicker plain">${inTotal === null ? 'supplement' : fmt(inTotal) + ' row' + (inTotal === 1 ? '' : 's')}</span></div>
        ${inHtml}
      </section>
      ${rawDetails('Raw record sample', { owner: ownerRows, outgoing: outRows.slice(0, 15), incoming: inRows.slice(0, 15) }, [
        { label: 'Owner JSON ↗', href: ownerUrl },
        { label: 'Outgoing JSON ↗', href: outUrl },
        { label: 'Incoming JSON ↗', href: inUrl },
      ])}
    </div>
    <aside class="vstack">
      <section class="panel rule side-card">
        <div class="kicker">Reading this record</div>
        <h3 style="margin-top:8px">One record, four cached editions.</h3>
        <p class="method-note">The owner table lists every TweakDB record in each cached edition. The supplement table stores flat fields and their references; the API resolves numeric ids to dictionary labels where it can. A record can exist here without appearing as a file in the depot catalogue.</p>
        <div class="btn-row" style="margin-top:12px">${relatedBtn}<a class="btn ghost sm" href="#/library">Data library</a></div>
      </section>
      <section class="panel side-card">
        <h3>At a glance</h3>
        <dl class="kv" style="margin-top:10px">
          <dt>Record id</dt><dd class="mono">${esc(k)}</dd>
          <dt>Kind</dt><dd>${esc(kind || '—')}</dd>
          <dt>Editions</dt><dd>${ownerRows.map((r) => `<span class="tag dim" style="margin:2px 3px 2px 0">${esc(editionLabel(r.s))}</span>`).join('')}</dd>
          <dt>Owner fields</dt><dd>${fmt(primary.n)}${primary.extra !== undefined && primary.extra !== null ? ' · extra ' + esc(primary.extra) : ''}</dd>
          ${primary.at !== undefined && primary.at !== null ? `<dt>Offset at</dt><dd class="mono">${esc(primary.at)}</dd>` : ''}
        </dl>
      </section>
      <section class="panel side-card">
        <h3>On-demand record</h3>
        <p class="method-note">This view reads owner, supplement and source rows from the live API when opened.</p>
        <div class="btn-row" style="margin-top:11px"><a class="btn ghost xs" href="${esc(ownerUrl)}" target="_blank" rel="noopener">Owner JSON ↗</a><a class="btn ghost xs" href="#/records">Records index</a></div>
      </section>
    </aside>
  </div>`;
  setView(html);
}
