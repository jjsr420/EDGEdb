"""Compact offline EDGEkit REDnode HUD page builder for trace and observation readers."""
from __future__ import annotations
import json
from html import escape
from .hud import stylesheet


def render_trace_page(*, title: str, kicker: str, heading: str, summary: str,
                      cards: list[tuple[str, str]], scope: str, rows: list[dict],
                      columns: list[tuple[str, str]], filter_key: str = 'cls',
                      filter_label: str = 'Category',
                      links: list[tuple[str, str]] | None = None,
                      detail: bool = False) -> str:
    """Return a self-contained offline HTML page sharing EDGEdb's REDnode HUD theme."""
    cards_html = ''.join(
        f'<div class="card"><div class="label">{escape(label)}</div>'
        f'<div class="value">{escape(value)}</div></div>'
        for label, value in cards
    )
    filters = sorted({str(r.get(filter_key, '')) for r in rows if r.get(filter_key) is not None})
    opts = ''.join(f'<option value="{escape(v)}">{escape(v)}</option>' for v in filters)
    thead = ''.join(f'<th>{escape(label)}</th>' for _, label in columns)
    data_json = json.dumps({'columns': columns, 'rows': rows, 'filterKey': filter_key},
                           ensure_ascii=False).replace('</', '<\\/')
    css = stylesheet()
    extra_css = ''
    nav_html = ''
    footer_html = ''
    detail_line = ''
    if links or detail:
        extra_css = ('a{color:var(--cyan,#41d8ff);text-decoration:underline}\n'
                     '.page-links{display:flex;flex-wrap:wrap;gap:16px;margin:0 0 16px;font:12px var(--mono,monospace)}\n'
                     'td a{font-family:var(--mono,monospace)}\n')
    if links:
        anchor = ''.join(f'<a href="{escape(href)}">{escape(label)}</a>' for label, href in links)
        nav_html = f'<nav class="page-links" aria-label="Related pages">{anchor}</nav>\n  '
        footer_html = f'<footer class="page-links">{anchor}</footer>\n'
    if detail:
        detail_line = ("      if (k === 'detail') return `<td><a href=\"${esc(r[k])}\">Open ↗</a></td>`;\n")
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title>
<style>
{css}
{extra_css}body {{ margin: 0; font-family: var(--font-body, 'Rajdhani', sans-serif); background: var(--bg, #0d0f12); color: var(--fg, #e6edf3); }}
.wrap {{ max-width: 1400px; margin: 0 auto; padding: 24px 20px 64px; }}
.kicker {{ font-family: var(--font-mono, 'JetBrains Mono', monospace); font-size: 11px; letter-spacing: .12em; text-transform: uppercase; color: var(--accent, #ff3b47); }}
h1 {{ font-family: var(--font-head, 'Chakra Petch', sans-serif); margin: 6px 0 8px; font-size: clamp(22px, 3vw, 32px); }}
.lead {{ color: var(--muted, #9aa4b2); max-width: 78ch; line-height: 1.5; margin: 0 0 18px; }}
.cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 10px; margin: 18px 0; }}
.card {{ border: 1px solid var(--border, #252c36); background: var(--panel, #14181f); padding: 12px 14px; border-radius: 2px; }}
.card .label {{ font-family: var(--font-mono, monospace); font-size: 10px; text-transform: uppercase; letter-spacing: .08em; color: var(--muted, #9aa4b2); }}
.card .value {{ font-family: var(--font-head, sans-serif); font-size: 22px; margin-top: 4px; color: var(--fg, #e6edf3); }}
.scope {{ border-left: 2px solid var(--accent, #ff3b47); padding: 8px 12px; background: var(--panel, #14181f); color: var(--muted, #9aa4b2); font-size: 13px; margin: 14px 0 18px; }}
.controls {{ display: flex; flex-wrap: wrap; gap: 10px; margin: 0 0 14px; align-items: center; }}
.controls input, .controls select, .controls button {{ font: inherit; background: var(--panel, #14181f); color: var(--fg, #e6edf3); border: 1px solid var(--border, #252c36); padding: 7px 10px; border-radius: 2px; }}
.controls input {{ flex: 1 1 240px; min-width: 180px; }}
.controls button {{ cursor: pointer; }}
.controls .count {{ font-family: var(--font-mono, monospace); font-size: 12px; color: var(--muted, #9aa4b2); margin-left: auto; }}
.table-wrap {{ overflow-x: auto; border: 1px solid var(--border, #252c36); background: var(--panel, #14181f); }}
table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border, #1e242d); vertical-align: top; }}
th {{ font-family: var(--font-mono, monospace); font-size: 10px; text-transform: uppercase; letter-spacing: .08em; color: var(--muted, #9aa4b2); position: sticky; top: 0; background: var(--panel, #14181f); }}
td.mono {{ font-family: var(--font-mono, monospace); font-size: 11px; word-break: break-all; }}
@media print {{ body {{ background: #fff; color: #000; }} .controls {{ display: none; }} .card, .scope, .table-wrap, th {{ background: #fff; border-color: #ccc; }} }}
</style>
</head>
<body>
<div class="wrap">
{nav_html}  <div class="kicker">{escape(kicker)}</div>
  <h1>{escape(heading)}</h1>
  <p class="lead">{escape(summary)}</p>
  <div class="cards">{cards_html}</div>
  <div class="scope">{escape(scope)}</div>
  <div class="controls">
    <input id="q" type="search" placeholder="Filter by key, path, field, or reason…" aria-label="Search rows">
    <select id="cat" aria-label="{escape(filter_label)}"><option value="">All {escape(filter_label)}</option>{opts}</select>
    <button id="export" type="button">Export JSON</button>
    <span class="count" id="count"></span>
  </div>
  <div class="table-wrap"><table><thead><tr>{thead}</tr></thead><tbody id="tbody"></tbody></table></div>
{footer_html}</div>
<script id="edgedb-data" type="application/json">{data_json}</script>
<script>
(() => {{
  const data = JSON.parse(document.getElementById('edgedb-data').textContent);
  const qEl = document.getElementById('q');
  const catEl = document.getElementById('cat');
  const body = document.getElementById('tbody');
  const count = document.getElementById('count');
  const limit = 300;
  let filtered = data.rows;
  function esc(v) {{
    return String(v ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  }}
  function render() {{
    const q = qEl.value.trim().toLowerCase();
    const cat = catEl.value;
    filtered = data.rows.filter(r => {{
      if (cat && String(r[data.filterKey] ?? '') !== cat) return false;
      if (!q) return true;
      return data.columns.some(([k]) => String(r[k] ?? '').toLowerCase().includes(q));
    }});
    const slice = filtered.slice(0, limit);
    body.innerHTML = slice.map(r => '<tr>' + data.columns.map(([k]) => {{
      const cls = (k === 'key' || k === 'path' || k === 'cls') ? ' class="mono"' : '';
{detail_line}      return `<td${{cls}}>${{esc(r[k])}}</td>`;
    }}).join('') + '</tr>').join('');
    count.textContent = filtered.length > limit
      ? `Showing ${{limit}} of ${{filtered.length}} matching (${{data.rows.length}} total)`
      : `${{filtered.length}} of ${{data.rows.length}} rows`;
  }}
  qEl.addEventListener('input', render);
  catEl.addEventListener('change', render);
  document.getElementById('export').addEventListener('click', () => {{
    const blob = new Blob([JSON.stringify(filtered, null, 2)], {{type: 'application/json'}});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = document.title.toLowerCase().replace(/[^a-z0-9]+/g, '-') + '.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }});
  render();
}})();
</script>
</body>
</html>
'''
