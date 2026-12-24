#!/usr/bin/env python3
"""Build the EDGEdb documentation pages.

Reads content fragments from pg/docs-src/*.html (the <main> inner content only)
and wraps each in the shared site chrome (EDGEmodders bar, database sub-nav,
documentation tabs, footer). Writes pg/docs-*.html which api.mjs serves.

Run:  python -B pg/build-docs.py
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / 'docs-src'

PAGES = [
    ('docs.html',          'start',     'Start here'),
    ('docs-explorer.html', 'explorer',  'The explorer'),
    ('docs-keys.html',     'keys',      'Keys & links'),
    ('docs-data.html',     'data',      'What\'s inside'),
    ('docs-api.html',      'api',       'API reference'),
    ('docs-recipes.html',  'recipes',   'Recipes'),
    ('docs-ai.html',       'ai',        'AI assistants'),
]

BAR = '''<div class="bar"><div class="wrap">
  <span><span class="dot"></span><b>EDGEMODDERS</b> / CYBERPUNK 2077 / AI-FIRST MODDING</span>
  <nav aria-label="Primary navigation">
    <a href="https://edgemodders.ai/wiki/first-hour.html">Get started</a>
    <a href="https://edgemodders.ai/#community">About</a>
    <a href="https://edgemodders.ai/#why">Why</a>
    <a href="https://edgemodders.ai/#loop">The loop</a>
    <a href="https://edgemodders.ai/#tools">Tools</a>
    <a href="https://edgemodders.ai/#principles">Principles</a>
    <a href="https://edgemodders.ai/platform.html">Platform</a>
    <a href="https://edgemodders.ai/wiki/">Wiki</a>
    <a href="https://edgemodders.ai/#join">Join</a>
    <a href="/#/">Database</a>
  </nav>
</div></div>'''

SUBBAR = '''<div class="bar bar2"><div class="wrap">
  <nav id="hudNav" aria-label="Database sections">
    <a href="/#/">Overview</a>
    <a href="/#/search">Files</a>
    <a href="/#/scenes">Scenes</a>
    <a href="/#/world">World</a>
    <a href="/#/quests">Quests</a>
    <a href="/#/records">Records</a>
    <a href="/#/library">Library</a>
    <a href="/docs.html" aria-current="page">Documentation</a>
    <a href="/graph">Graph</a>
    <a href="/heatmap">Heatmap</a>
  </nav>
  <div class="topsearch" id="topSearchWrap" role="search">
    <svg class="search-ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l5 5"/></svg>
    <input id="topSearch" type="text" inputmode="search" placeholder="Search EDB…" aria-label="Search EDB" autocomplete="off" spellcheck="false" aria-controls="searchDrop" aria-expanded="false">
    <kbd aria-hidden="true">/</kbd>
    <div class="search-drop" id="searchDrop" hidden></div>
  </div>
  <a class="console-link" href="/console">Console <span aria-hidden="true">↗</span></a>
</div></div>'''

SEARCH_JS = '''<script>
(function () {
  var input = document.getElementById('topSearch');
  if (!input) return;
  function go() {
    var q = input.value.trim();
    if (!q) { input.focus(); return; }
    // 1-character queries land on the explorer search page, which shows the minimum-length hint.
    location.href = '/#/search?q=' + encodeURIComponent(q);
  }
  input.addEventListener('keydown', function (e) {
    if (e.key === 'Enter') { e.preventDefault(); go(); }
  });
  document.addEventListener('keydown', function (e) {
    if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey) return;
    var t = e.target;
    var tag = (t && t.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea' || tag === 'select' || (t && t.isContentEditable)) return;
    e.preventDefault();
    input.focus();
    input.select();
  });
})();
</script>'''

DISCORD_SVG = '<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M20.317 4.37a19.8 19.8 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.21.375-.444.865-.608 1.25a18.27 18.27 0 0 0-5.487 0 12.64 12.64 0 0 0-.617-1.25.077.077 0 0 0-.079-.037A19.74 19.74 0 0 0 3.677 4.37a.07.07 0 0 0-.032.027C.533 9.046-.32 13.58.099 18.058a.082.082 0 0 0 .031.056 19.9 19.9 0 0 0 5.993 3.03.078.078 0 0 0 .084-.028c.462-.63.874-1.295 1.226-1.994a.076.076 0 0 0-.041-.106 13.1 13.1 0 0 1-1.872-.892.077.077 0 0 1-.008-.128c.126-.094.252-.192.372-.291a.074.074 0 0 1 .078-.01c3.927 1.793 8.18 1.793 12.061 0a.074.074 0 0 1 .079.009c.12.099.246.198.373.292a.077.077 0 0 1-.007.128c-.598.349-1.22.645-1.873.891a.077.077 0 0 0-.041.107c.36.698.772 1.363 1.225 1.993a.076.076 0 0 0 .084.029 19.84 19.84 0 0 0 6.002-3.03.077.077 0 0 0 .032-.055c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 0 0-.031-.029zM8.02 15.331c-1.182 0-2.157-1.086-2.157-2.42 0-1.332.956-2.418 2.157-2.418 1.21 0 2.176 1.095 2.157 2.419 0 1.333-.956 2.419-2.157 2.419zm7.975 0c-1.183 0-2.157-1.086-2.157-2.42 0-1.332.955-2.418 2.157-2.418 1.21 0 2.176 1.095 2.157 2.419 0 1.333-.946 2.419-2.157 2.419z"/></svg>'

FOOTER = ('<footer class="wrap">\n'
          '  <span class="brandline"><span><span class="dot"></span>EDGEMODDERS &middot; EDGEMODDERS.AI</span>'
          '<a class="discord" href="https://discord.gg/63qP3Erw43">' + DISCORD_SVG + 'Join our Discord</a></span>\n'
          '  <span><a href="https://github.com/Edgemodders/EDGEweb">Site source</a></span>\n'
          '  <p>A fan community, not affiliated with or endorsed by CD PROJEKT RED. Cyberpunk 2077 is a trademark '
          'of CD PROJEKT S.A. Built on the work of the WolvenKit team and the wider Cyberpunk 2077 modding community.</p>\n'
          '</footer>')


def tabs(current: str) -> str:
    items = []
    for pfile, key, label in PAGES:
        cur = ' aria-current="page"' if key == current else ''
        items.append(f'<a href="/{pfile}"{cur}>{label}</a>')
    return '<nav class="docs-tabs" aria-label="Documentation pages">' + ''.join(items) + '</nav>'


def page_body(current: str, kicker: str, h1: str, lead: str, content: str, prev_next: tuple) -> str:
    nav = tabs(current)
    pn = ''
    if prev_next:
        (pu, pt), (nu, nt) = prev_next
        pn = f'<div class="pagefoot"><span>{f"← Previous: <a href=\"{pu}\">{pt}</a>" if pu else "Documentation"}</span>' \
             f'<span>{f"Next: <a href=\"{nu}\">{nt}</a> →" if nu else "End of the documentation"}</span></div>'
    return (f'{nav}\n'
            f'<div class="kicker" style="margin-bottom:8px">// EDGEdb · {kicker}</div>\n'
            f'<h1 style="font-size:clamp(34px,5.5vw,58px)">{h1}</h1>\n'
            f'<p class="doc-lead">{lead}</p>\n'
            f'{content}\n{pn}')


def build() -> int:
    missing = [f for f, _, _ in PAGES if not (SRC / f'{f}.frag.html').exists()]
    if missing:
        print('missing fragments:', ', '.join(m for m in missing))
        return 1
    order = [key for _, key, _ in PAGES]
    for i, (file, key, _label) in enumerate(PAGES):
        frag = (SRC / f'{file}.frag.html').read_text(encoding='utf-8')
        # fragment front matter: first two lines <!-- title --> and <!-- lead -->; rest is content
        m = re.match(r'\s*<!--\s*title:\s*(.*?)\s*-->\s*<!--\s*lead:\s*(.*?)\s*-->\s*(.*)$', frag, re.S)
        if not m:
            print(f'{file}: fragment must start with <!-- title: ... --> and <!-- lead: ... -->')
            return 1
        title, lead, content = m.group(1), m.group(2), m.group(3)
        prev = (PAGES[i - 1][0], PAGES[i - 1][2]) if i > 0 else (None, None)
        nxt = (PAGES[i + 1][0], PAGES[i + 1][2]) if i + 1 < len(PAGES) else (None, None)
        body = page_body(key, title, title, lead, content, (prev, nxt))
        html = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title} · EDGEdb documentation</title>
<link rel="icon" type="image/png" href="/assets/brand/icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@500;600;700&family=Rajdhani:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/app.css">
<link rel="stylesheet" href="/site.css">
<link rel="stylesheet" href="/docs.css">
</head>
<body>
<div class="navstack">
{BAR}
{SUBBAR}
</div>
<main class="wrap doc" tabindex="-1" style="padding-block:26px 0">
{body}
</main>
{FOOTER}
{SEARCH_JS}
</body>
</html>
'''
        (HERE / file).write_text(html, encoding='utf8', newline='')
        print(f'built {file} ({len(html)} bytes)')
    return 0


if __name__ == '__main__':
    sys.exit(build())
