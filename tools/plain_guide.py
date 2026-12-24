"""Build the plain-English guide to the whole catalogue.

Every figure is read from the pinned catalogue or from another generated
report; nothing is typed in. Writes planning/plain-guide.json,
docs/PLAIN_GUIDE.md and artifacts/PlainGuide.html.

    python.exe -B tools/plain_guide.py [--check]
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edgedb import plain  # noqa: E402
from edgedb.storage import HOME, current  # noqa: E402

KINDS_IN = ROOT / 'planning' / 'plain-kinds.json'
KINDS_MAPPED = ROOT / 'planning' / 'plain-kinds-mapped.json'
DIFF = ROOT / 'planning' / 'p9-diff.json'
OUT_JSON = ROOT / 'planning' / 'plain-guide.json'
OUT_MD = ROOT / 'docs' / 'PLAIN_GUIDE.md'
OUT_HTML = ROOT / 'artifacts' / 'PlainGuide.html'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def catalogue_counts(catalog: str) -> dict:
    """Read the plain headline numbers straight from the pinned catalogue."""
    with sqlite3.connect(f'file:{current(HOME, catalog)}?mode=ro', uri=True) as db:
        info = json.loads(db.execute("SELECT v FROM meta WHERE k='info'").fetchone()[0])
        files = db.execute('SELECT count(*) FROM providers').fetchone()[0]
        things = db.execute('SELECT count(DISTINCT k) FROM providers').fetchone()[0]
        refs = db.execute('SELECT count(*) FROM edges').fetchone()[0]
    named = info['named']
    return dict(catalog=catalog, build=info['build'], files=files, things=things,
                refs=refs, imports=info['imports'], missing=info['missingImports'], named=named,
                unnamed=things - named)


def kind_groups() -> dict:
    """Group every file type using the audited map, else the existing labels."""
    need(KINDS_IN.is_file(), 'Missing ' + str(KINDS_IN))
    kinds = json.loads(KINDS_IN.read_text(encoding='utf8'))
    mapped = None
    if KINDS_MAPPED.is_file():
        doc = json.loads(KINDS_MAPPED.read_text(encoding='utf8'))
        mapped = doc.get('extensions') or {}
    totals, labels = Counter(), Counter()
    for row in kinds['extensions']:
        key, label, _ = plain.group_for(row['ext'], mapped, row.get('current_kind'))
        if not key:
            key = 'technical'
        totals[key] += row['count']
        if label:
            labels[label] += row['count']
    need(sum(totals.values()) == kinds['totalNamed'],
         'group totals must sum to the named total')
    return dict(totals=dict(totals), labels=dict(labels.most_common(12)),
                mapped=bool(mapped), extensions=len(kinds['extensions']))


def version_change() -> dict:
    if not DIFF.is_file():
        return {}
    diff = json.loads(DIFF.read_text(encoding='utf8'))['identityDiff']
    return dict(added=diff['addedIn251'], removed=diff['removedFrom251'],
                changed=diff['changedDigest'], same=diff['unchangedDigestAndSize'])


def build() -> dict:
    now, before = catalogue_counts('stock251'), catalogue_counts('stock25')
    groups = kind_groups()
    change = version_change()
    need(now['things'] > 0 and now['refs'] > 0, 'empty catalogue')
    need(bool(change), 'Missing ' + str(DIFF))

    story = {
        'what': (
            f"This is a catalogue of everything that ships inside Cyberpunk 2077. "
            f"It lists all {plain.count(now['files'])} files inside the game's data packs "
            f"and works out, for each one, which of the others it mentions. Pick anything "
            f"and you can see what it points at and what points back."
        ),
        'why-numbers-differ': (
            f"The game does not keep {plain.count(now['things'])} separate things as "
            f"{plain.count(now['things'])} separate files. It packs them, and the same thing "
            f"can sit in more than one pack, so {plain.count(now['files'])} stored copies "
            f"turn out to be {plain.count(now['things'])} different things. Their lists of "
            f"mentions hold {plain.count(now['imports'])} entries between them, and the tool "
            f"records {plain.count(now['refs'])} links in total because it files each link "
            f"from both ends and keeps pack-level and repeated mentions separately. "
            f"Those figures each count something different."
        ),
        'missing': (
            f"{plain.count(now['missing'])} of those mentions point at something that is "
            f"not in the shipped game at all. Nothing arrived to supply it. The files "
            f"really do name it, so the mention is real even though the thing is absent."
        ),
        'changed': (
            f"The two copies examined are close releases: "
            f"{plain.count(before['things'])} things in the older one and "
            f"{plain.count(now['things'])} in the newer. Between them "
            f"{plain.count(change['added'])} appeared, {plain.count(change['removed'])} "
            f"disappeared, {plain.count(change['changed'])} stayed but with different "
            f"contents, and {plain.count(change['same'])} were untouched. The game barely "
            f"grew; tens of thousands of individual things were quietly altered."
        ),
        'how-to-look': (
            "To find one particular thing, use the search box and type an ordinary word "
            "such as vendor, weapon, or a number if you already have one. Nothing here "
            "needs you to know how the game stores its data."
        ),
        'unnamed': (
            f"{plain.count(now['unnamed'])} of the {plain.count(now['things'])} things have "
            "no readable name anywhere in the files, so they are listed by number alone "
            "rather than given a made-up one."
        ),
        'cannot': (
            "All of this comes from reading files on a disk. The game is never started. "
            "So this can show what the files say and never what the game does when "
            "somebody plays it. A mention of something absent is a good question, not a "
            "demonstrated fault, and a mention that resolves is not proof the thing is used."
        ),
    }

    guide = {
        'schema': 'edgedb.plain-guide.1',
        'catalog': 'stock251',
        'measures': now,
        'older-build': before,
        'groups': [{'key': key, 'title': title, 'note': note,
                    'count': groups['totals'].get(key, 0)}
                   for key, title, note in plain.GROUPS],
        'largest-types': groups['labels'],
        'versions': change,
        'story': story,
        'concepts': plain.CONCEPTS,
        'kind-map': 'audited' if groups['mapped'] else 'existing-labels',
        'extensions': groups['extensions'],
        'runtimeClaimsMade': False,
    }
    total_grouped = sum(g['count'] for g in guide['groups'])
    need(total_grouped == sum(groups['totals'].values()) and total_grouped > 0,
         'group totals do not reconcile')
    return guide


def render_markdown(g: dict) -> str:
    m = g['measures']
    lines = [
        '# The whole database, in plain words', '',
        f'Read from Cyberpunk 2077 build `{m["build"]}`. '
        f'{plain.count(m["files"])} files, {plain.count(m["things"])} different things.', '',
        '## What this is', '', g['story']['what'], '',
        '## Why the numbers do not match', '', g['story']['why-numbers-differ'], '',
        '## What is in the game', '',
        '| What it is | How many | What that means |', '| --- | ---: | --- |',
    ]
    for grp in g['groups']:
        if grp['count']:
            lines.append(f"| {grp['title']} | {plain.count(grp['count'])} | {grp['note']} |")
    lines += ['', '### The most common kinds of thing', '',
              '| Kind | How many |', '| --- | ---: |']
    for label, n in g['largest-types'].items():
        lines.append(f'| {label} | {plain.count(n)} |')
    lines += ['', f"_{g['story']['unnamed']}_", '',
              f"{g['story']['how-to-look']}", '',
              '## What we found that should not exist', '', g['story']['missing'], '',
              '## What changed between the two versions', '', g['story']['changed'], '',
              '## What this cannot tell you', '', g['story']['cannot'], '',
              '## Words used on the other pages', '']
    for text in g['concepts'].values():
        lines += [f'- {text}']
    lines += ['', f'_Plain wording covers {g["extensions"]} file types; '
                  f'labels are {g["kind-map"]}. Generated file — do not edit._', '']
    return '\n'.join(lines)


CSS = """
:root{--bg:#0b0d10;--panel:#12161b;--ink:#e8eef5;--dim:#93a1b1;--accent:#ffd400;--line:#222a33}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 "Segoe UI",system-ui,sans-serif}
main{max-width:900px;margin:0 auto;padding:48px 24px 96px}
h1{font-size:2.1rem;margin:0 0 8px;letter-spacing:-.02em}
h2{font-size:1.15rem;margin:44px 0 12px;color:var(--accent);letter-spacing:.02em;text-transform:uppercase}
.lede{color:var(--dim);margin:0 0 8px}
.big{display:flex;gap:28px;flex-wrap:wrap;padding:18px 22px;margin:22px 0 0;background:var(--panel);border:1px solid var(--line);border-radius:10px}
.big div{min-width:150px}
.big b{display:block;font-size:1.5rem;color:var(--accent)}
.big span{color:var(--dim);font-size:.85rem}
p{margin:0 0 14px}
table{width:100%;border-collapse:collapse;margin:8px 0 0;font-size:.95rem}
th,td{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line)}
th{color:var(--dim);font-weight:600;font-size:.8rem;text-transform:uppercase;letter-spacing:.04em}
td:first-child{width:34%}td:nth-child(2){text-align:right;width:16%;color:var(--accent);font-variant-numeric:tabular-nums}
ul{padding-left:20px}li{margin:0 0 8px;color:var(--dim)}
.warn{margin-top:14px;padding:16px 18px;background:#1a1207;border:1px solid #4a3a12;border-radius:10px}
.foot{margin-top:40px;color:var(--dim);font-size:.8rem}
"""


def render_html(g: dict) -> str:
    m = g['measures']

    def esc(t):
        return (t.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))

    rows = '\n'.join(
        f"<tr><td>{esc(x['title'])}</td><td>{plain.count(x['count'])}</td>"
        f"<td>{esc(x['note'])}</td></tr>" for x in g['groups'] if x['count'])
    concepts = '\n'.join(f'<li>{esc(t)}</li>' for t in g['concepts'].values())
    types = '\n'.join(f"<tr><td>{esc(l)}</td><td>{plain.count(n)}</td></tr>"
                       for l, n in g['largest-types'].items())
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>EDGEdb · The whole database, in plain words</title>
<style>{CSS}</style></head><body><main>
<h1>The whole database, in plain words</h1>
<p class="lede">Everything shipped inside Cyberpunk 2077 build {esc(m['build'])},
explained without jargon.</p>
<div class="big">
  <div><b>{plain.count(m['files'])}</b><span>files inside the data packs</span></div>
  <div><b>{plain.count(m['things'])}</b><span>different things</span></div>
  <div><b>{plain.count(m['refs'])}</b><span>mentions of one thing by another</span></div>
  <div><b>{plain.count(m['missing'])}</b><span>mentions of things that are absent</span></div>
</div>

<h2>What this is</h2><p>{esc(g['story']['what'])}</p>

<h2>Why the numbers do not match</h2><p>{esc(g['story']['why-numbers-differ'])}</p>

<h2>What is in the game</h2>
<table><thead><tr><th>What it is</th><th>How many</th><th>What that means</th></tr></thead>
<tbody>{rows}</tbody></table>

<h3>The most common kinds of thing</h3>
<table><thead><tr><th>Kind</th><th>How many</th></tr></thead><tbody>{types}</tbody></table>
<p class="lede">{esc(g['story']['unnamed'])}</p>
<p>{esc(g['story']['how-to-look'])}</p>

<h2>What we found that should not exist</h2><p>{esc(g['story']['missing'])}</p>

<h2>What changed between the two versions</h2><p>{esc(g['story']['changed'])}</p>

<h2>What this cannot tell you</h2>
<div class="warn"><p>{esc(g['story']['cannot'])}</p></div>

<h2>Words used on the other pages</h2><ul>{concepts}</ul>

<p class="foot">Plain wording covers {g['extensions']} file types; labels are
{esc(g['kind-map'])}. Generated from the pinned catalogue — do not edit by hand.</p>
</main></body></html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true',
                    help='rebuild in memory and compare with the committed files')
    args = ap.parse_args()
    guide = build()
    body = json.dumps(guide, indent=2, sort_keys=False) + '\n'
    md, html = render_markdown(guide), render_html(guide)
    if args.check:
        for path, text in ((OUT_JSON, body), (OUT_MD, md), (OUT_HTML, html)):
            need(path.is_file(), 'Missing ' + str(path))
            need(path.read_text(encoding='utf8') == text, f'{path.name} is out of date')
        print(json.dumps({'ok': True, 'things': guide['measures']['things'],
                          'groups': len(guide['groups']),
                          'labels': guide['kind-map']}))
        return
    OUT_JSON.write_text(body, encoding='utf8')
    OUT_MD.write_text(md, encoding='utf8')
    OUT_HTML.write_text(html, encoding='utf8')
    print(json.dumps({'wrote': [str(OUT_JSON), str(OUT_MD), str(OUT_HTML)],
                      'things': guide['measures']['things'],
                      'labels': guide['kind-map']}))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        sys.exit('plain guide failed: ' + str(exc))
