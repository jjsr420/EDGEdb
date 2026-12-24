'use strict';
/* EDGEdb EDB Explorer — quest phase list and quest detail views. */

function questTargetHTML(n, resolved) {
  const raw = n.target_key;
  if (raw === null || raw === undefined || raw === '') return '<span class="muted">—</span>';
  const s = String(raw);
  const name = resolved?.[s] || '';
  const isDepot = s.startsWith('depot:');
  const isNumeric = /^\d{4,}$/.test(s);
  const display = name ? (isDepot ? (splitPath(name).base || name) : name) : (isDepot ? shortKey(s, 30) : 'Record ' + s);
  const href = isDepot ? fileHref(s) : isNumeric ? recordHref(s) : '';
  const sub = name ? `<span class="subtle" style="display:block;font:400 11px/1.4 var(--mono);color:var(--dim);overflow-wrap:anywhere">${esc(s)}</span>` : '';
  return (href ? `<a class="entity-link" href="${href}">${esc(display)}</a>` : `<span>${esc(display)}</span>`) + sub;
}

async function renderQuests(route, token, stale) {
  const q = (route.params.get('path') || '').trim();
  const page = parsePage(route.params.get('page'));
  const LIMIT = 30;
  document.title = 'Quests · EDGEdb EDB Explorer';
  showLoading(listSkeleton());
  const params = { cols: 'sid,ordinal,k,path,root,chunks,graphs', order: 'path', dir: 'asc', limit: LIMIT, offset: (page - 1) * LIMIT };
  if (q) params.like_path = q;
  const data = await api(apiUrl('/api/table/public/edb_quest_resources', params));
  if (stale()) return;
  const rows = data.rows || [];
  const total = Number(data.total || 0);
  const totalPages = Math.max(1, Math.ceil(total / LIMIT));
  const approximate = Boolean(data.totalIsEstimate) && !q;
  const head = pageHead({
    kicker: 'Quest phases / P6 evidence',
    title: 'Quests.',
    lede: 'Quest phase resources, their graph and chunk counts, and the files their nodes point at. Open a phase to inspect its first nodes with names resolved.',
    aside: `<span class="tag y">${fmt(total)}${approximate ? '≈' : ''} quest phases</span>`,
  });
  const form = `<form class="filter-form" data-form="quests-filter">
    <input class="input" type="text" name="path" value="${esc(q)}" placeholder="Filter by quest path — try sq023, main_quests or .questphase" aria-label="Filter quests by path" spellcheck="false" style="flex:1 1 260px">
    <button class="btn ghost sm" type="submit">Filter</button>
    ${q ? '<a class="chip" href="#/quests">Reset</a>' : ''}
  </form>`;
  let body;
  if (!rows.length) {
    const pastEnd = page > totalPages && total > 0;
    body = `<div class="toolbar">${form}</div><div class="result-line"><span>${q ? `No quest phases matched “<b>${esc(q)}</b>”` : 'No quest phase rows recorded'}</span></div>` + (pastEnd
      ? emptyState('That page is past the end.', `There are ${fmt(totalPages)} page${totalPages === 1 ? '' : 's'} for this filter.`, `<a class="btn btn-y sm" href="${routeUrl('quests', { path: q, page: totalPages })}">Go to last page</a><a class="btn ghost sm" href="${routeUrl('quests', { path: q })}">First page</a>`)
      : emptyState('No quest phases found.', q ? `No quest path contains “${q}”. Try a shorter fragment such as sq023, q305 or .questphase.` : 'The quest resources table is empty.', `<a class="btn btn-y sm" href="#/quests">Clear filter</a><a class="btn ghost sm" href="#/search?q=sq023">Search the archive</a>`));
  } else {
    const table = `<div class="table-wrap"><table class="data-table">
      <thead><tr><th>Quest phase path</th><th>Root class</th><th class="num">Chunks</th><th class="num hide-sm">Graphs</th><th class="hide-sm">Key</th><th></th></tr></thead>
      <tbody>${rows.map((s) => {
        const sp = splitPath(s.path || '');
        const href = questHref(s.k);
        return `<tr data-href="${href}"><td><a class="path" href="${href}"><span class="base">${esc(sp.base || s.path || s.k)}</span><span class="dir">${esc(sp.dir)}</span></a></td><td><span class="tag c">${esc(s.root || 'quest')}</span></td><td class="num">${fmt(s.chunks)}</td><td class="num hide-sm">${fmt(s.graphs)}</td><td class="hide-sm"><span class="key-cell">${esc(s.k)}</span></td><td class="go-col" aria-hidden="true">→</td></tr>`;
      }).join('')}</tbody>
    </table>${pagerHTML({ total, limit: LIMIT, page, shownCount: rows.length, approximate, hrefFor: (p) => routeUrl('quests', { path: q, page: p }) })}</div>`;
    body = `<div class="toolbar">${form}</div><div class="result-line"><span>${q ? `Quest paths containing “<b>${esc(q)}</b>”` : 'All decoded quest phase resources, ordered by path'}</span><span>${approximate ? 'Unfiltered total is a planner estimate' : 'Filtered totals are exact'}</span></div>${table}`;
  }
  setView(head + body);
}

async function renderQuest(route, token, stale) {
  const key = route.segs[1] || '';
  const enc = encodeURIComponent(key);
  document.title = `Quest ${shortKey(key, 24)} · EDGEdb EDB Explorer`;
  showLoading(listSkeleton());
  if (!key) {
    setView(pageHead({ kicker: 'Quests', title: 'No quest key given.', lede: 'Choose a quest phase from the index.' }) + emptyState('No quest key', 'This link does not include a quest phase key.', '<a class="btn btn-y sm" href="#/quests">Open quests</a>'));
    return;
  }
  const resData = await api(`/api/quests/resources?k=${enc}`);
  if (stale()) return;
  const res = (resData.resources || []).find((r) => r.k === key) || (resData.resources || [])[0];
  if (!res) {
    setView(pageHead({ kicker: 'Quests / Not found', title: 'Quest phase not found.', lede: 'No decoded quest resource exists for this key.' }) + emptyState('No quest phase for this key', `The quest resources table has no row for ${key}. The key may still have a file dossier.`, `<a class="btn btn-y sm" href="${fileHref(key)}">Open file dossier →</a><a class="btn ghost sm" href="#/quests">← Quests</a>`));
    return;
  }
  const nodesUrl = apiUrl('/api/table/public/edb_quest_nodes', { eq_sid: res.sid, eq_ordinal: res.ordinal, cols: 'chunk,class,node_id,socket_count,target_key,target_kind', order: 'node_id', dir: 'asc', limit: 100, offset: 0 });
  const targetPromise = api(`/api/quests/target/${enc}`).catch(() => null);
  let nodesData = null; let nodesErr = null;
  try { nodesData = await api(nodesUrl); } catch (err) { nodesErr = err; }
  const targetData = await targetPromise;
  if (stale()) return;

  const nodes = nodesData?.rows || [];
  const resolved = nodesData?.resolved || {};
  const nodeTotal = Number(nodesData?.total ?? nodes.length);
  const targetNodes = targetData?.nodes || [];
  const sp = splitPath(res.path || '');
  const nodeRows = nodes.map((n) => `<tr>
    <td class="num">${esc(n.chunk ?? '—')}</td>
    <td><code class="break" style="font-size:12px;color:var(--label)">${esc(n.class || '—')}</code></td>
    <td class="num"><span class="pill-num">${esc(n.node_id ?? '—')}</span></td>
    <td class="num">${fmt(n.socket_count)}</td>
    <td>${questTargetHTML(n, resolved)}</td>
    <td>${n.target_kind ? `<span class="tag dim">${esc(n.target_kind)}</span>` : '<span class="muted">—</span>'}</td>
  </tr>`).join('');
  const targetRows = targetNodes.map((n) => `<tr>
    <td><code class="break" style="font-size:12px;color:var(--label)">${esc(n.class || '—')}</code></td>
    <td class="num"><span class="pill-num">${esc(n.node_id ?? '—')}</span></td>
    <td class="num">${esc(n.chunk ?? '—')}</td>
    <td class="num">${fmt(n.socket_count)}</td>
    <td>${n.target_kind ? `<span class="tag dim">${esc(n.target_kind)}</span>` : '<span class="muted">—</span>'}</td>
    <td class="num hide-sm">${esc(n.sid ?? '—')}:${esc(n.ordinal ?? '—')}</td>
  </tr>`).join('');

  const nodesPanel = `<section class="panel rule">
    <div class="panel-title"><h2>Quest nodes</h2><span class="kicker plain">${nodesData ? `${fmt(nodeTotal)} node${nodeTotal === 1 ? '' : 's'} · first ${Math.min(nodes.length, 100)} shown` : 'source graph'}</span></div>
    ${nodesErr ? `<div class="error-state"><h3>Could not load quest nodes</h3><p>${esc(nodesErr.message)}</p></div>` : nodes.length
      ? `<div class="table-wrap plain scroll-y"><table class="data-table compact"><thead><tr><th class="num">Chunk</th><th>Node class</th><th class="num">Node id</th><th class="num">Sockets</th><th>Target</th><th>Target kind</th></tr></thead><tbody>${nodeRows}</tbody></table></div><p class="panel-note">${nodeTotal > nodes.length ? `Showing the first ${nodes.length} of ${fmt(nodeTotal)} nodes ordered by node id.` : `${fmt(nodeTotal)} node${nodeTotal === 1 ? '' : 's'} in this source graph, ordered by node id.`} Targets in <code>depot:</code> form open a file dossier; numeric record targets open a record view when present. Names are resolved by the API.</p>`
      : '<p class="empty-inline">No nodes are recorded for this quest phase in the selected source graph.</p>'}
  </section>`;

  const targetPanel = `<section class="panel">
    <div class="panel-title"><h2>Referenced as a target</h2><span class="kicker plain">${targetNodes.length ? `${fmt(targetNodes.length)} node${targetNodes.length === 1 ? '' : 's'} · first 100 returned` : 'reverse lookup'}</span></div>
    ${targetNodes.length
      ? `<div class="table-wrap plain scroll-y"><table class="data-table compact"><thead><tr><th>Node class</th><th class="num">Node id</th><th class="num">Chunk</th><th class="num">Sockets</th><th>Target kind</th><th class="num hide-sm">Source</th></tr></thead><tbody>${targetRows}</tbody></table></div><p class="panel-note">Quest nodes elsewhere whose target key is this quest phase.</p>`
      : '<p class="empty-inline">No quest nodes outside this view target this resource key.</p>'}
  </section>`;

  const html = `<div class="entity-head">
    ${crumbs([{ label: 'Overview', href: '#/' }, { label: 'Quests', href: '#/quests' }, { label: sp.base || shortKey(key, 24) }])}
    <div class="entity-top">
      <div class="entity-title-wrap">
        <div class="entity-meta"><span class="tag y">Quest phase</span><span class="tag c">${esc(res.root || 'quest')}</span><span class="tag dim">source ${esc(res.sid ?? '—')}:${esc(res.ordinal ?? '—')}</span><span class="tag dim">${fmt(res.chunks)} chunks</span></div>
        <h1 class="entity-title">${titleExtHTML(res.path, key)}</h1>
        <div class="entity-sub">${esc(res.path || '')}</div>
        <div class="key-line">${keyPill(res.k)}</div>
      </div>
      <div class="entity-actions"><a class="btn btn-y sm" href="${fileHref(res.k)}">Open file dossier →</a><button class="btn ghost sm" type="button" data-copy="${esc(res.k)}">Copy key</button><a class="btn ghost sm" href="#/quests">← Quests</a></div>
    </div>
    <div class="head-rule" style="margin-top:20px"></div>
  </div>
  <div class="stat-grid">
    <div class="stat y"><span class="v">${fmt(nodeTotal)}</span><span class="l">Quest nodes</span><span class="sub">in source ${esc(res.sid ?? '—')}:${esc(res.ordinal ?? '—')}</span></div>
    <div class="stat c"><span class="v">${fmt(res.chunks)}</span><span class="l">Chunks</span><span class="sub">resource chunks in the phase</span></div>
    <div class="stat g"><span class="v">${fmt(res.graphs)}</span><span class="l">Graphs</span><span class="sub">decoded quest graphs</span></div>
    <div class="stat r"><span class="v">${fmt(targetNodes.length)}</span><span class="l">Nodes targeting it</span><span class="sub">first 100 returned by reverse lookup</span></div>
  </div>
  <div class="detail-grid">
    <div class="vstack">
      ${nodesPanel}
      ${targetPanel}
      ${rawDetails('Raw quest sample', { resource: res, nodes: nodes.slice(0, 12), targetNodes: targetNodes.slice(0, 12), nodeTotal }, [
        { label: 'Resource JSON ↗', href: `/api/quests/resources?k=${enc}` },
        { label: 'Nodes table JSON ↗', href: nodesUrl },
        { label: 'Targets JSON ↗', href: `/api/quests/target/${enc}` },
      ])}
    </div>
    <aside class="vstack">
      <section class="panel rule side-card">
        <div class="kicker">Reading this quest phase</div>
        <h3 style="margin-top:8px">${esc(sp.base || 'Quest phase resource')}</h3>
        <p class="method-note">Quest phases are decoded from <code>.questphase</code> resources. Each node belongs to a chunk and may select a target key. This page reads the first 100 nodes for this resource's source graph, then resolves target names through the API's name and dictionary lookup.</p>
        <div class="btn-row" style="margin-top:12px"><a class="btn btn-y sm" href="${fileHref(res.k)}">Open file dossier →</a></div>
      </section>
      <section class="panel side-card">
        <h3>At a glance</h3>
        <dl class="kv" style="margin-top:10px">
          <dt>Folder</dt><dd class="mono">${esc(sp.dir || '—')}</dd>
          <dt>File</dt><dd class="mono">${esc(sp.base || '—')}</dd>
          <dt>Root class</dt><dd class="mono">${esc(res.root || '—')}</dd>
          <dt>Chunks / graphs</dt><dd>${fmt(res.chunks)} / ${fmt(res.graphs)}</dd>
          <dt>Source</dt><dd class="mono">${esc(res.sid ?? '—')}:${esc(res.ordinal ?? '—')}</dd>
        </dl>
      </section>
      <section class="panel side-card">
        <h3>On-demand record</h3>
        <p class="method-note">This view reads quest resource and node rows when opened. No HTML file was generated for it.</p>
        <div class="btn-row" style="margin-top:11px"><a class="btn ghost xs" href="${esc(`/api/quests/resources?k=${enc}`)}" target="_blank" rel="noopener">Resource JSON ↗</a><a class="btn ghost xs" href="#/quests">Quests index</a></div>
      </section>
    </aside>
  </div>`;
  setView(html);
}
