'use strict';
/* EDGEdb whole-database heatmap — squarified treemap of every table.
 * Area = share of the chosen metric (rows or on-disk bytes); color = heat on
 * the same log scale. Nested: schema rectangles contain their tables.
 * No dependencies.
 */

(() => {
  const canvas = document.getElementById('hcanvas');
  const ctx2d = canvas.getContext('2d');
  const tip = document.getElementById('hm-tip');
  const statsEl = document.getElementById('hm-stats');
  const btnRows = document.getElementById('hm-rows');
  const btnBytes = document.getElementById('hm-bytes');

  let data = null;        // /api/heatmap payload
  let metric = 'rows';    // 'rows' | 'bytes'
  let rects = [];         // table rects for hit-testing: {x,y,w,h,schema,table,rows,bytes,t}
  let schemaRects = [];   // schema rects
  let hoverRect = null;
  let dpr = 1;

  const fmt = (n) => n.toLocaleString('en-US');
  const fmtBytes = (b) => b >= 1e9 ? (b / 1e9).toFixed(1) + ' GB' : b >= 1e6 ? (b / 1e6).toFixed(1) + ' MB' : Math.round(b / 1024) + ' KB';

  /* ---------- squarified treemap (Bruls et al.) ---------- */

  function worst(row, length) {
    const sum = row.reduce((a, b) => a + b.value, 0);
    if (sum <= 0 || length <= 0) return Infinity;
    let w = 0;
    for (const it of row) {
      const thickness = (it.value / sum) * length;
      const depth = sum / length;
      if (thickness <= 0) return Infinity;
      w = Math.max(w, Math.max(thickness / depth, depth / thickness));
    }
    return w;
  }

  function squarify(items, x, y, w, h, out) {
    const sorted = items.filter((d) => d.value > 0).sort((a, b) => b.value - a.value);
    let rx = x, ry = y, rw = w, rh = h, idx = 0;
    while (idx < sorted.length && rw > 0.5 && rh > 0.5) {
      const along = Math.min(rw, rh);
      const row = [sorted[idx]];
      let best = worst(row, along);
      let next = idx + 1;
      while (next < sorted.length) {
        const cand = row.concat(sorted[next]);
        const wr = worst(cand, along);
        if (wr <= best) { best = wr; row.push(sorted[next]); next++; } else break;
      }
      const sum = row.reduce((a, b) => a + b.value, 0);
      const depth = sum / along;
      if (rw >= rh) {
        let yy = ry;
        for (const it of row) {
          const hh = (it.value / sum) * rh;
          out.push({ d: it, x: rx, y: yy, w: depth, h: hh });
          yy += hh;
        }
        rx += depth; rw -= depth;
      } else {
        let xx = rx;
        for (const it of row) {
          const ww = (it.value / sum) * rw;
          out.push({ d: it, x: xx, y: ry, w: ww, h: depth });
          xx += ww;
        }
        ry += depth; rh -= depth;
      }
      idx = next;
    }
  }

  /* ---------- heat color ---------- */

  const STOP0 = [26, 39, 51], STOP1 = [17, 149, 168], STOP2 = [255, 211, 53];
  function heat(t) {
    t = Math.max(0, Math.min(1, t));
    const mix = (a, b, u) => a.map((v, i) => Math.round(v + (b[i] - v) * u));
    const c = t < 0.55 ? mix(STOP0, STOP1, t / 0.55) : mix(STOP1, STOP2, (t - 0.55) / 0.45);
    return `rgb(${c[0]},${c[1]},${c[2]})`;
  }

  /* ---------- layout + draw ---------- */

  function computeRects() {
    rects = []; schemaRects = [];
    if (!data) return;
    const W = canvas.width, H = canvas.height;
    const pad = 6 * dpr;
    // reserve the left gutter for the HUD panel so no cell is ever hidden under it
    const hudW = Math.min(360, Math.max(0, W / dpr - 380) > 0 ? 340 * dpr : 0);
    const X = pad + hudW, Y = pad, Wd = W - X - pad, Hd = H - pad * 2;
    const val = (s) => metric === 'rows' ? s.rows : s.bytes;
    const schemaItems = data.schemas.map((s) => ({ ref: s, value: Math.max(1, val(s)) }));
    // normalize: the sum of values must equal the canvas area in pixels
    const schemaTotal = schemaItems.reduce((a, b) => a + b.value, 0);
    const schemaScale = (Wd * Hd) / schemaTotal;
    for (const it of schemaItems) it.value *= schemaScale;
    const maxT = Math.max(1, ...data.schemas.flatMap((s) => s.tables.map((t) => metric === 'rows' ? t.rows : t.bytes)));
    const logNorm = (v) => Math.log(1 + Math.max(0, v)) / Math.log(1 + maxT);
    const laid = [];
    squarify(schemaItems, X, Y, Wd, Hd, laid);
    for (const r of laid) {
      const s = r.d.ref;
      schemaRects.push({ ...r, schema: s.schema, rows: s.rows, bytes: s.bytes });
      // inset for schema label strip
      const headerH = Math.min(18 * dpr, r.h * 0.3);
      const innerX = r.x + 2 * dpr, innerY = r.y + headerH;
      const innerW = Math.max(0, r.w - 4 * dpr), innerH = Math.max(0, r.h - headerH - 2 * dpr);
      const tItems = s.tables.map((t) => ({ ref: t, value: Math.max(1, metric === 'rows' ? t.rows : t.bytes) }));
      const tTotal = tItems.reduce((a, b) => a + b.value, 0);
      const tScale = (innerW * innerH) / tTotal;
      for (const it of tItems) it.value *= tScale;
      const tLaid = [];
      squarify(tItems, innerX, innerY, innerW, innerH, tLaid);
      for (const tr of tLaid) {
        const t = tr.d.ref;
        rects.push({ x: tr.x, y: tr.y, w: tr.w, h: tr.h, schema: s.schema, table: t.table, rows: t.rows, bytes: t.bytes, t: logNorm(metric === 'rows' ? t.rows : t.bytes) });
      }
    }
    // schema heat on its own scale
    const maxS = Math.max(1, ...data.schemas.map((s) => val(s)));
    for (const sr of schemaRects) sr.t = Math.log(1 + val(data.schemas.find((x) => x.schema === sr.schema))) / Math.log(1 + maxS);
  }

  function clipText(text, maxW) {
    if (ctx2d.measureText(text).width <= maxW) return text;
    while (text.length > 1 && ctx2d.measureText(text + '…').width > maxW) text = text.slice(0, -1);
    return text + '…';
  }

  function draw() {
    const W = canvas.width, H = canvas.height;
    ctx2d.clearRect(0, 0, W, H);
    if (!rects.length) { requestAnimationFrame(draw); return; }
    // schema blocks
    for (const sr of schemaRects) {
      ctx2d.fillStyle = 'rgba(13,20,27,0.9)';
      ctx2d.fillRect(sr.x, sr.y, sr.w, sr.h);
      ctx2d.strokeStyle = 'rgba(25,243,255,0.25)';
      ctx2d.lineWidth = 1;
      ctx2d.strokeRect(sr.x + 0.5, sr.y + 0.5, sr.w - 1, sr.h - 1);
      if (sr.h > 14 * dpr && sr.w > 60 * dpr) {
        ctx2d.font = `600 ${10 * dpr}px "JetBrains Mono", monospace`;
        ctx2d.fillStyle = '#19f3ff';
        ctx2d.textAlign = 'left';
        ctx2d.textBaseline = 'alphabetic';
        ctx2d.fillText(clipText(sr.schema, sr.w - 12 * dpr), sr.x + 5 * dpr, sr.y + 12 * dpr);
      }
    }
    // table cells
    for (const r of rects) {
      ctx2d.fillStyle = heat(r.t);
      ctx2d.fillRect(r.x, r.y, r.w, r.h);
      ctx2d.strokeStyle = 'rgba(10,15,20,0.85)';
      ctx2d.strokeRect(r.x + 0.5, r.y + 0.5, r.w - 1, r.h - 1);
      const bright = r.t > 0.5;
      if (r.w > 58 * dpr && r.h > 26 * dpr) {
        ctx2d.font = `500 ${10.5 * dpr}px "JetBrains Mono", monospace`;
        ctx2d.fillStyle = bright ? 'rgba(10,14,18,0.95)' : 'rgba(227,230,238,0.92)';
        ctx2d.textAlign = 'left';
        ctx2d.fillText(clipText(r.table, r.w - 8 * dpr), r.x + 4 * dpr, r.y + 13 * dpr);
        if (r.h > 40 * dpr) {
          ctx2d.font = `400 ${9.5 * dpr}px "JetBrains Mono", monospace`;
          ctx2d.fillStyle = bright ? 'rgba(10,14,18,0.75)' : 'rgba(174,184,196,0.75)';
          ctx2d.fillText(metric === 'rows' ? fmt(r.rows) + ' rows' : fmtBytes(r.bytes), r.x + 4 * dpr, r.y + 26 * dpr);
        }
      }
    }
    if (hoverRect) {
      ctx2d.strokeStyle = '#ffd335';
      ctx2d.lineWidth = 2;
      ctx2d.strokeRect(hoverRect.x + 1, hoverRect.y + 1, hoverRect.w - 2, hoverRect.h - 2);
    }
    requestAnimationFrame(draw);
  }

  /* ---------- interaction ---------- */

  function rectAt(px, py) {
    for (let i = rects.length - 1; i >= 0; i--) {
      const r = rects[i];
      if (px >= r.x && px <= r.x + r.w && py >= r.y && py <= r.y + r.h) return r;
    }
    return null;
  }

  canvas.addEventListener('mousemove', (e) => {
    const r = canvas.getBoundingClientRect();
    const px = (e.clientX - r.left) * dpr, py = (e.clientY - r.top) * dpr;
    hoverRect = rectAt(px, py);
    if (hoverRect) {
      const share = metric === 'rows' ? hoverRect.rows / data.totals.rows : hoverRect.bytes / data.totals.bytes;
      tip.innerHTML = `<span class="t">${hoverRect.schema}.${hoverRect.table}</span><br>` +
        `${fmt(hoverRect.rows)} rows (est.)<br>${fmtBytes(hoverRect.bytes)} on disk<br>` +
        `<span class="d">${(share * 100).toFixed(2)}% of the database</span>`;
      tip.style.display = 'block';
      const tx = Math.min(e.clientX + 14, window.innerWidth - 360);
      const ty = Math.min(e.clientY + 14, window.innerHeight - 110);
      tip.style.left = tx + 'px'; tip.style.top = ty + 'px';
      canvas.style.cursor = 'pointer';
    } else {
      tip.style.display = 'none';
      canvas.style.cursor = 'default';
    }
  });
  canvas.addEventListener('mouseleave', () => { hoverRect = null; tip.style.display = 'none'; });
  canvas.addEventListener('click', () => {
    if (!hoverRect) return;
    location.href = `/#/table/${hoverRect.schema}/${hoverRect.table}`;
  });

  function setMetric(m) {
    metric = m;
    btnRows.className = m === 'rows' ? 'btn btn-y sm' : 'btn ghost sm';
    btnBytes.className = m === 'bytes' ? 'btn btn-y sm' : 'btn ghost sm';
    computeRects();
  }
  btnRows.addEventListener('click', () => setMetric('rows'));
  btnBytes.addEventListener('click', () => setMetric('bytes'));

  /* ---------- boot ---------- */

  function resize() {
    dpr = devicePixelRatio;
    canvas.width = canvas.clientWidth * dpr;
    canvas.height = canvas.clientHeight * dpr;
    if (data) computeRects();
  }
  window.addEventListener('resize', resize);

  fetch('/api/heatmap').then((r) => r.json()).then((d) => {
    data = d;
    statsEl.innerHTML =
      `<b>${fmt(d.totals.tables)}</b> tables · <b>${fmt(d.totals.rows)}</b> rows (est.) · <b>${fmtBytes(d.totals.bytes)}</b> on disk<br>` +
      `<b>${d.schemas.length}</b> schemas — generated ${new Date(d.generatedAt).toLocaleTimeString()}`;
    resize();
  }).catch((err) => { statsEl.textContent = 'failed to load: ' + err.message; });

  resize();
  requestAnimationFrame(draw);
})();
