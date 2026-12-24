"""Rebuild the self-contained reader's report from two verified local catalogs."""

from html import escape
from hashlib import sha256
import json
from pathlib import Path, PureWindowsPath
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edgedb.query import Reader
from edgedb.stock import approved
from edgedb.storage import HOME, current
from edgedb.vocabulary import describe
from edgedb.hud import stylesheet


BUILDS = {"stock25": "2.5", "stock251": "2.51"}
BUILD_NUMBERS = {"stock25": "3.0.5813403", "stock251": "3.0.5832351"}
VENDOR = "depot:16981794023684367237"
APPEARANCE = "depot:6983223067121973451"
MECHANIC = "depot:16216676849644611311"
CASES = {
    "depot:9562379042030747676": "Mantis blade facial animation",
    "depot:15310493020661802135": "Blunt weapon finisher facial animation",
}


def check_deep(catalog, info):
    """Reconcile the physical rows and reference counts before publishing."""
    deep = info.get("deep")
    if not deep:
        raise ValueError(f"{catalog} requires a full header scan before reporting")
    counts = ("checked", "decoded", "other", "failed", "imports")
    formats = deep["formats"]
    if (deep["checked"] != info["rows"] or deep["imports"] != info["imports"]
            or deep["missing"] != info["missingImports"]
            or deep["zero"] + deep["withImports"] != deep["decoded"]
            or any(r["checked"] != r["decoded"] + r["other"] + r["failed"] for r in formats)
            or any(sum(r[k] for r in formats) != deep[k] for k in counts)):
        raise ValueError(f"Inconsistent header scan totals for {catalog}")
    return deep


def direct(reader, src, dst):
    """Select a specific header link even when thousands of other paths exist."""
    row = reader.db.execute(
        "SELECT rowid,* FROM edges WHERE src=? AND dst=? AND verb='imports' "
        "ORDER BY rowid LIMIT 1", (src, dst)
    ).fetchone()
    if row:
        edge = reader._edge(row)
        if edge["evidence"] == "CR2W header":
            return edge
    raise ValueError(f"Unconfirmed file reference {src} → {dst}")


def read_build(catalog, saved):
    """Never merge mismatched evidence or silently reuse a trace from another build."""
    path = current(HOME, catalog)
    with Reader(path) as reader:
        info = reader.info
        fields = {
            "snapshot": "snapshot", "build": "build", "distinct": "distinctPathIds",
            "sources": "archiveCount", "rows": "totalFileEntries", "named": "named",
            "rdarEdges": "rdarEdges", "imports": "headerImports", "missingImports": "missingImports",
        }
        if (info["id"] != catalog or info["build"] != BUILD_NUMBERS[catalog]
                or info["kind"] != "stock"
                or any(info[key] != saved[field] for key, field in fields.items())):
            raise ValueError(f"Recalibrate {catalog} before publishing this report")
        profile = approved(info["build"])
        profile_keys = {"archive/pc/" + row[0] for row in reader.db.execute("SELECT name FROM sources")}
        expected_keys = {key for key in profile["files"] if key.startswith("archive/pc/")}
        if profile_keys != expected_keys or (saved.get("profileKeys") and
                saved["profileKeys"] != {name[11:]: name for name in sorted(profile_keys)}):
            raise ValueError(f"Archive source names do not map to profile keys for {catalog}")
        if saved.get("names"):
            rows, keys = reader.db.execute("SELECT count(*), count(DISTINCT k) FROM names").fetchone()
            names = saved["names"]
            if (rows, keys, info["named"], info["distinct"]) != (
                    names["rows"], names["distinctKeys"], names["providerIdsNamed"], names["providerIds"]):
                raise ValueError(f"Name table counts differ from calibration for {catalog}")
        deep = check_deep(catalog, info)
        first = direct(reader, VENDOR, APPEARANCE)
        traces = {}
        for target in CASES:
            second = direct(reader, APPEARANCE, target)
            if (reader.providers(target)[0] != "absent-in-scope"
                    or not reader.providers(VENDOR)[1] or not reader.providers(APPEARANCE)[1]):
                raise ValueError(f"Cannot confirm the expected reference chain in {catalog}")
            traces[target] = first, second
            if saved.get('originalTargets'):
                traces[target] += direct(reader,VENDOR,MECHANIC), direct(reader,MECHANIC,target)
        return deep, traces


def filename(name):
    return escape(PureWindowsPath(name).name)


def trace(target, title, builds):
    first, second, *other = builds["2.5"][target]
    evidence = []
    for version, traces in builds.items():
        a, b, *alternative = traces[target]
        if (a["sourceName"], a["targetName"], b["targetName"]) != (
                first["sourceName"], first["targetName"], second["targetName"]):
            raise ValueError("The two builds disagree on reference names")
        evidence.append(f"""<h4>Version {version}</h4>
        <p>Vendor → appearance<br><code>{escape(a['location'])}</code></p>
        <p>Appearance → animation<br><code>{escape(b['location'])}</code></p>""")
        if alternative:
            c, d = alternative
            evidence.append(f"""<p>Vendor → mechanic appearance<br><code>{escape(c['location'])}</code></p>
            <p>Mechanic appearance → animation<br><code>{escape(d['location'])}</code></p>""")
    paths = [(first["sourceName"], VENDOR), (first["targetName"], APPEARANCE),
             (second["targetName"], target)]
    if other:
        paths.append((other[0]['targetName'], MECHANIC))
    identifiers = "".join(
        f'<p><code>{escape(name)}</code><br>File ID <code>{key[6:]}</code></p>'
        for name, key in paths)
    return f"""<article class="trace">
    <h3>{title}</h3>
    <ol>
      <li><b>Start with the vendor</b><span>{filename(first['sourceName'])}</span>
      This file describes a vendor and points to an appearance file.</li>
      <li><b>Open the appearance file</b><span>{filename(first['targetName'])}</span>
      Its list of related files includes this facial animation.</li>
      <li><b>Look for the animation</b><span>{filename(second['targetName'])}</span>
      Neither version has an entry for this exact file in the archives checked.</li>
    </ol>
    <p><a href="artifacts/Classifications.html#q={quote(target,safe='')}">View 2.51 classification for this animation ↗</a></p>
    <details><summary>See the file IDs and exact locations</summary>
      <p>EDGEdb followed two direct links in the files’ opening tables, called CR2W headers.
      More routes may exist.</p>
      {identifiers}{"".join(evidence)}
    </details></article>"""


def table(builds, rows):
    body = "".join(
        f'<tr><th scope="row">{label}</th>'
        + "".join(f"<td>{build[key]:,}</td>" for build in builds) + "</tr>"
        for label, key in rows)
    return f"""<table><thead><tr><th scope="col">What we counted</th>
    <th scope="col">2.5</th><th scope="col">2.51</th></tr></thead><tbody>{body}</tbody></table>"""


def coverage_card(version, deep):
    total = deep["checked"]
    bars, labels = [], []
    for key, title in (("decoded", "Headers read"), ("other", "Other file structures"),
                       ("failed", "Could not be checked fully")):
        share = deep[key] / total if total else 0
        bars.append(f'<i class="{key}" style="width:{share * 100:.6f}%"></i>')
        labels.append(f'<li><i class="{key}"></i>{title}<b>{deep[key]:,}</b></li>')
    return f"""<article class="coverage">
    <h3>Version {version}</h3>
    <p><strong>{total:,}</strong> entries checked</p>
    <div class="bar" aria-hidden="true">{"".join(bars)}</div>
    <ul>{"".join(labels)}</ul></article>"""


def format_table(deep):
    rows = []
    for version, data in deep.items():
        for f in sorted(data["formats"], key=lambda item: (-item["checked"], item["format"])):
            suffix = f["format"].lstrip(".")
            label = describe("depot:file", "sample." + suffix)["kind"]
            display = "." + suffix
            if suffix.lower().strip("()<> ") in {"unknown", "unnamed", "none", ""}:
                label, display = "File type unknown", "No extension"
            cells = "".join(f'<td>{f[k]:,}</td>' for k in ("checked", "decoded", "other", "failed", "imports"))
            rows.append(f"""<tr data-version="{version}" data-other="{f['other']}" data-failed="{f['failed']}">
            <th scope="row">{escape(label)} <code>{escape(display)}</code></th>
            <td>{version}</td>{cells}</tr>""")
    return f"""<details id="formats">
      <summary>Browse the scan by file type</summary>
      <p>Each row groups file entries by their name ending. A type label describes a typical use.
      The scan checked the contents of each entry to decide whether it could read the header.
      The count under “Links” includes repeated references.</p>
      <div class="filters" hidden>
        <label>Find a file type<input type="search" id="suffix" placeholder="Example: .mesh or model"></label>
        <label>Version<select id="version"><option>2.51</option><option>2.5</option>
          <option value="">Both versions</option></select></label>
        <label>Show<select id="status"><option value="">All file types</option>
          <option value="other">With other structures</option><option value="failed">With read failures</option></select></label>
        <button type="button" id="reset">Reset</button>
      </div>
      <p id="matches" role="status"></p>
      <div class="grid" role="region" aria-label="File type coverage" tabindex="0">
        <table><thead><tr><th scope="col">File type</th><th scope="col">Version</th>
        <th scope="col">Checked</th><th scope="col">Read</th><th scope="col">Other</th>
        <th scope="col">Failed</th><th scope="col">Links</th></tr></thead>
        <tbody>{"".join(rows)}</tbody></table>
      </div>
    </details>"""


FILTERS = """
<script>
const controls = document.querySelector('#formats .filters');
const grid = document.querySelector('#formats .grid');
const types = [...grid.querySelectorAll('tbody tr')];
const search = document.getElementById('suffix');
const version = document.getElementById('version');
const statusFilter = document.getElementById('status');
function filter() {
  const terms = search.value.trim().toLowerCase().split(/\\s+/);
  let shown = 0;
  for (const row of types) {
    const label = row.cells[0].textContent.toLowerCase();
    row.hidden = (version.value && version.value !== row.dataset.version)
      || (statusFilter.value && Number(row.dataset[statusFilter.value]) === 0)
      || !terms.every(term => label.includes(term));
    if (!row.hidden) shown++;
  }
  grid.scrollTop = 0;
  document.getElementById('matches').textContent = shown
    ? shown + (shown === 1 ? ' row' : ' rows') + ' · Largest groups first in each version'
    : 'No matching file types. Try a different name, version or filter.';
}
controls.hidden = false;
document.querySelector('a[href="#formats"]').addEventListener('click', () => {
  document.getElementById('formats').open = true;
});
if (location.hash === '#formats') document.getElementById('formats').open = true;
controls.addEventListener('input', filter);
document.getElementById('reset').onclick = () => {
  search.value = ''; version.selectedIndex = statusFilter.selectedIndex = 0;
  filter(); search.focus();
};
filter();
const roots = document.getElementById('roots');
if (roots) {
  const controls = roots.querySelector('.filters');
  const grid = roots.querySelector('.grid');
  const rows = Array.from(grid.querySelectorAll('tbody tr'));
  const input = document.getElementById('root-search');
  const mode = document.getElementById('root-mode');
  function filterClasses() {
    const terms = input.value.trim().toLowerCase().split(/\\s+/);
    let visible = 0, entries = 0;
    for (const row of rows) {
      const label = row.cells[0].textContent.toLowerCase();
      row.hidden = (mode.value && row.dataset[mode.value] !== '1')
          || !terms.every(term => label.includes(term));
      if (!row.hidden) { visible++; entries += Number(row.dataset.entries); }
    }
    document.getElementById('root-results').textContent = visible
        ? visible + ' of ' + rows.length + ' classes · ' + entries.toLocaleString('en-US') + ' entries in 2.51'
        : 'No classes match. Try another name or clear the filter.';
    grid.scrollTop = 0;
  }
  controls.hidden = false;
  controls.addEventListener('input', filterClasses);
  document.getElementById('root-reset').onclick = () => {
    input.value = ''; mode.selectedIndex = 0; filterClasses(); input.focus();
  };
  if (location.hash === '#roots') roots.open = true;
  filterClasses();
}
</script>
"""


STYLE = """
.wrap,main{max-width:1160px;margin:auto;padding:0 clamp(16px,5vw,58px)}
nav,.stats,.cards{display:flex;gap:1rem;align-items:center}
.hud-top .status{margin-left:14px}
a{text-underline-offset:.25em}
nav{font:500 11px var(--mono);text-transform:uppercase;letter-spacing:.05em;gap:20px;flex-wrap:wrap}
nav button{padding:7px 16px}
.hud-hero{border-bottom:2px solid var(--line);border-image:var(--rule) 1}
.label,h4{font:500 12px/1.5 var(--mono);letter-spacing:.14em;text-transform:uppercase;color:var(--yellow)}
.stats{margin-top:28px;gap:14px;align-items:stretch}
.stats div{flex:1;clip-path:var(--cut);background:var(--panel);padding:18px 22px;border:1px solid var(--line);color:var(--label)}
.stats b{color:var(--fg);display:block;font:700 clamp(30px,3.8vw,42px)/1.1 var(--display);font-variant-numeric:tabular-nums}
.stats div:nth-child(2) b{color:var(--cyan)}
.stats div:last-child{background:linear-gradient(160deg,var(--warn-bg),transparent),var(--panel);border-color:#fcee0a55}
.stats div:last-child b{color:var(--yellow)}
.stats span{display:block;margin-top:7px;font-size:17px}
section{padding:36px 0;border-bottom:1px solid var(--line);scroll-margin-top:16px}
h2{font-size:clamp(25px,3.1vw,32px);margin:9px 0 16px}
h3{color:var(--cyan);font-size:21px;margin:24px 0 0}
article h3{margin:0}
h4{margin:24px 0 6px}
p{margin:12px 0}
main p{max-width:82ch;color:var(--label)}
main p b,.trace b{color:var(--fg)}
main p a b{color:inherit}
.cards{align-items:flex-start;gap:16px;margin-top:22px}
article{flex:1;min-width:0;background:var(--panel);border:1px solid var(--line);clip-path:var(--cut);padding:clamp(17px,2.3vw,25px)}
ol{padding-left:1.4em}
li{margin:13px 0;padding-left:5px}
li::marker{font-weight:700;color:var(--yellow)}
.trace ol{padding:0;list-style:none;counter-reset:steps;margin:22px 0}
.trace li{margin:0;position:relative;counter-increment:steps;padding:0 0 22px 42px;color:var(--label)}
.trace li:last-child{padding-bottom:0}
.trace li:before{content:counter(steps);position:absolute;left:0;top:0;width:28px;text-align:center;font:500 14px/28px var(--mono);clip-path:var(--notch);background:var(--accent-bg);color:var(--cyan)}
.trace li:last-child:before{background:var(--warn-bg);color:var(--yellow)}
.trace li:not(:last-child):after{content:"";position:absolute;top:34px;left:13px;bottom:6px;border-left:2px solid var(--edge)}
.trace span,code{font:13px/1.5 var(--mono);overflow-wrap:anywhere;color:var(--yellow)}
.trace span{display:block;margin:5px 0 7px}
details{margin-top:20px;border-top:1px solid var(--line);padding-top:15px;font-size:17px}
summary{font-weight:600}
.notice{padding:16px 21px;background:var(--panel);border-left:3px solid var(--cyan);margin-top:22px}
.notice b{color:var(--cyan)}
.coverage strong{font:700 26px var(--display);color:var(--fg)}
.coverage p{margin:6px 0 13px}
.coverage ul{margin:14px 0 0;padding:0}
.coverage li{display:flex;align-items:center;gap:9px;padding:0;margin:6px 0;font-size:17px}
.coverage li b{margin-left:auto;font:500 14px var(--mono)}
.coverage li i{width:10px;height:10px;flex:none}
.bar{display:flex;overflow:hidden;height:9px;background:var(--line)}
.decoded{background:var(--cyan)}.other{background:var(--edge)}.failed{background:var(--red)}
.filters:not([hidden]){display:flex;align-items:end;gap:12px;flex-wrap:wrap}
.filters label{color:var(--cyan);font:500 11px var(--mono);letter-spacing:.08em;text-transform:uppercase;flex:auto}
.filters input,.filters select,.filters button{font:500 17px var(--body);padding:6px 10px;display:block;width:100%;margin-top:6px;height:41px;border-radius:0}
.filters button{color:var(--bg);background:var(--yellow);font:500 12px var(--mono);letter-spacing:.05em;text-transform:uppercase;border:none;width:auto;padding:0 18px}
.filters button:hover{background:var(--cyan)}
.grid{max-height:480px;overflow:auto;border:1px solid var(--line)}
.grid table{margin:0;min-width:730px}
.grid thead{position:sticky;top:0}
.grid th:first-child{width:29%;overflow-wrap:anywhere}
.grid tbody tr:nth-child(even){background:var(--panel-2)}
.grid :is(th,td){padding:9px 8px}
.grid code{font-size:12px;color:var(--label)}
#matches{color:var(--label)}
#structures .example{margin:22px 0;background:linear-gradient(100deg,var(--accent-bg),transparent),var(--panel);
  border-left:3px solid var(--cyan);padding:18px 22px;clip-path:var(--cut)}
#structures .example h3{margin-top:0}
#structures .example p:last-child{margin-bottom:0}
.meaning{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:15px 0}
.meaning div{border-top:1px solid var(--edge);padding-top:9px;color:var(--label)}
.meaning strong{font:700 32px var(--display);color:var(--fg);margin-right:8px}
.meaning code{display:block}
#roots .grid table{min-width:825px}
#roots .grid thead{z-index:1}
#roots .grid th:first-child{position:sticky;left:0;background:var(--panel-2);width:24%}
#roots .grid tbody th:first-child{background:var(--sidebar)}
#roots .grid tbody tr:hover th{background:var(--selected)}
#roots .grid code{color:var(--cyan)}
#roots .grid :is(td,th):nth-child(5){border-left:1px solid var(--edge)}
#roots td:nth-child(3),#roots td:nth-child(6){color:var(--yellow)}
#root-results{font:12px/1.6 var(--mono)}
#structures .command{display:block;padding:13px 16px;background:var(--bg);border:1px solid var(--edge);user-select:all}
table{width:100%;table-layout:fixed;border-collapse:collapse;margin:20px 0;font-size:17px;background:var(--panel);border:1px solid var(--line)}
td,th{border-bottom:1px solid var(--line);padding:10px 15px;text-align:right}
td{overflow-wrap:anywhere;font:400 14px var(--mono)}
th:first-child{width:54%;text-align:left}
thead{background:var(--panel-2);color:var(--yellow);font:500 12px var(--mono);letter-spacing:.08em;text-transform:uppercase}
tbody th{font-weight:500}
table tbody tr:hover,.grid table tbody tr:hover{background:var(--selected)}
footer{padding:30px 0;color:var(--dim);font:400 12px/1.7 var(--mono)}
@media(max-width:750px){
 .hud-top{align-items:flex-start;gap:12px}
 nav{gap:10px 14px}
 .hud-top .status{margin-left:10px}
 .hud-hero h1{font-size:clamp(28px,6vw,38px)}
 .cards,.stats{display:grid;grid-template-columns:minmax(0,1fr)}
 .meaning{grid-template-columns:minmax(0,1fr);gap:10px}
 #structures .example{padding:16px}
 #roots .grid th:first-child{width:17%}
 .stats{gap:15px}
 .stats div{display:flex;align-items:center;padding-left:13px;gap:14px}
 .stats b{min-width:116px;font-size:29px}
 .stats span{margin:0;font-size:15px}
 section{padding:30px 0}
 td,th{padding:9px 5px;font-size:14px}
 th:first-child{width:41%}
 .filters label{width:100%}
 .grid{max-height:58vh}
}
@media print{
 @page{margin:15mm}
 body{font-size:10pt;line-height:1.4}
 body,header,article,table,.notice,thead{background:white}
 *{color:#151925!important}
 nav{display:none}
 .wrap,main{padding:0}
 .hud-top,.hud-hero,section{padding:10pt 0}
 .hud-hero p{font-size:11pt}
 .stats div,.stats div:last-child{background:white;border-color:var(--line)}
 .stats{display:flex;gap:12pt;margin-top:15pt}
 .stats div{display:block;padding-left:10pt}
 .stats b{font-size:23pt}
 h1{font-size:26pt}h2{font-size:19pt}h3{font-size:14pt}
 .cards{display:flex;gap:10pt}
 .trace{padding:10pt}
 .trace span,code{font-size:9pt}
 .trace li{padding-left:28pt}
 .trace li:before{border:1px solid #abccc3}
 details{font-size:9pt}
 summary{break-after:avoid}
 details:not([open]){display:none}
 #versions,#traces{break-before:page}
 .filters:not([hidden]){display:none}
 .grid{max-height:none;overflow:visible;border:none}
 .grid table,#roots .grid table{min-width:0}
 #roots .grid th:first-child{position:static}
 #roots .grid th:first-child,#roots .grid tbody th:first-child,#structures .example,#structures .command{background:white}
 .grid thead{position:static}
 .grid th,.grid td,.grid code{font-size:8pt;padding:4pt 2pt}
 .coverage{padding:10pt}
 .coverage li{font-size:9pt}
 .coverage i,.bar{display:none}
 .coverage strong{font-size:13pt}
 h2,h3,h4,.label{break-after:avoid}
 td,th{font-size:10pt;padding:5pt 8pt}
 p,tr,li,.notice{break-inside:avoid}
}
"""


def gap_summary(builds, receipt, page):
    if not receipt.is_file() or not page.is_file():
        return ""
    g = json.loads(receipt.read_text('utf8'))
    if (g['snapshots'] != [b['snapshot'] for b in builds]
            or sha256(page.read_bytes()).hexdigest() != g['sha256']
            or [g['both'] + g[k] for k in ('only25','only251')] != [b['missingImports'] for b in builds]):
        raise ValueError('Rebuild the unmatched reference list with tools/gaps.py')
    kinds = g['byType'][1]
    if [sum(t.values()) for t in g['byType']] != [b['missingImports'] for b in builds]:
        raise ValueError('Unmatched file types do not reconcile')
    return f"""<h3>Which references have no matching file?</h3>
    <p>Both versions mention <b>{g['both']:,}</b> external file IDs that neither lists in its archives.
    Another <b>{g['only25']:,}</b> appear only on the 2.5 unmatched list and <b>{g['only251']:,}</b> only on the 2.51 list.
    A missing match tells us where to investigate. It cannot establish whether the game needs that file.</p>
    <p>In 2.51, <b>{kinds.get('Animation set',0):,}</b> of the unmatched names are animation sets,
    <b>{kinds.get('Structured data',0):,}</b> are structured data and <b>{kinds.get('Texture',0):,}</b> are textures.
    These labels come from the filenames.</p>
    <p><a href="artifacts/Unresolved.html"><b>Search all {g['both']+g['only25']+g['only251']:,} unmatched IDs on this computer</b></a>
    by name, type, ID or version. The private list stays with the local scan.</p>
    <p><a href="artifacts/Classifications.html"><b>2.51 classifications ↗</b></a> include missing IDs from both file headers
    and internal fields. <a href="artifacts/Evidence.html"><b>Compare six checks per ID ↗</b></a> to see which callers select a key and what remains uncertain.</p>"""


def route_summary(builds, checks, routes):
    """Both query receipts must refer to the same snapshots as the main report."""
    rows = []
    for catalog, build, audit in zip(BUILDS, builds, checks['builds'], strict=True):
        proof = routes[catalog]
        direct = proof['oneStep']
        total = build['rdarEdges']+build['headerImports']+build['media']['links']+build['media']['numeric']
        if (audit['catalog'] != catalog or audit['snapshot'] != build['snapshot']
                or proof['snapshot'] != build['snapshot'] or audit['sqliteIntegrity'] != 'ok'
                or audit['physicalCopies'] != build['totalFileEntries']
                or total != audit['forward']['occurrences'] or total != audit['reverse']['occurrences']
                or direct['occurrences'] != audit['reverse']['largestList']
                or not 0 < direct['cancelledAfter'] < direct['occurrences']
                or len(direct['positions']) != 3 or min(direct['positions']) <= 200
                or len(set(direct['matched'])) != 3
                or {p['target']:p['routes'] for p in proof['twoSteps']['cases']} != {k:2 for k in CASES}):
            raise ValueError('Recheck Phase 2 against '+catalog)
        rows.append(dict(forward=total,reverse=audit['reverse']['occurrences'],
                         largest=direct['occurrences'],cancelled=direct['cancelledAfter']))
    comparison = table(rows, [
        ('Reference records indexed by source','forward'),
        ('The same records indexed by destination','reverse'),
        ('Incoming references to the metal base material','largest'),
        ('References checked before cancelling the test','cancelled')])
    return f"""<h3>Can we trace a reference in both directions?</h3>
    <p>Yes. For each game version, EDGEdb checked every stored reference in both directions.
    The two totals count the same records. Each preserves separate evidence from archive indexes,
    file headers and media tables.</p>
    {comparison}
    <p>We searched backwards from <code>metal_base.remt</code> to the player template
    <code>player_wa_fpp.ent</code>. After cancelling partway through, we reopened the catalog
    for each page. Both searches recovered all three references, one in each copy of the template.
    The first 200 entries would have missed all three.</p>"""


def _class_table(catalogs):
    """A row describes the same outer class in both builds, even if absent in one."""
    left, right = ({r['root']:r for r in c['classes']} for c in catalogs)
    names = sorted(left.keys() | right.keys(),
                   key=lambda k: (-right.get(k, {}).get('decoded', 0), k))
    labels = {
        'CMesh':'3D model', 'CMaterialInstance':'Material', 'CBitmapTexture':'Texture',
        'entEntityTemplate':'Entity template', 'appearanceAppearanceResource':'Appearance options',
        'animRig':'Skeleton', 'animAnimSet':'Animations', 'worldStreamingSector':'World sector',
        'scnSceneResource':'Scene', 'questQuestPhaseResource':'Quest phase',
    }
    rows = []
    for name in names:
        pair = [c.get(name) for c in (left, right)]
        entries = [item['decoded'] if item else 0 for item in pair]
        partial = any(item and item['partial'] for item in pair)
        unbound = any(item and item['imports'] > item['bound'] for item in pair)
        cells = ''.join(f'<td>{item[k]:,}</td>' if item else '<td>—</td>' for item in pair
                        for k in ('decoded', 'partial', 'fields'))
        label = escape(labels[name]) + '<br>' if name in labels else ''
        rows.append(f"""<tr data-entries="{entries[1]}" data-changed="{int(entries[0] != entries[1])}"
          data-partial="{int(partial)}" data-unbound="{int(unbound)}">
          <th scope="row">{label}<code>{escape(name)}</code></th>{cells}</tr>""")
    return f"""<details id="roots"><summary>Browse all {len(names):,} root classes across both versions</summary>
      <p>A root class is the type of the outermost object in a file. For instance,
      <code>CMesh</code> identifies a 3D model. Partial counts include entries with opaque fields
      or extra object bytes. A dash means the class was absent in that version.</p>
      <div class="filters" hidden>
        <label>Find a class<input type="search" id="root-search" placeholder="CMesh or appearance"></label>
        <label>Show<select id="root-mode"><option value="">All classes</option>
          <option value="partial">With partial entries</option>
          <option value="unbound">With imports lacking a field match</option>
          <option value="changed">With a different entry count</option></select></label>
        <button type="button" id="root-reset">Reset</button>
      </div>
      <p id="root-results" role="status"></p>
      <div class="grid" role="region" aria-label="Root classes by version" tabindex="0">
        <table><thead><tr><th scope="col">Root class</th>
        {''.join(f'<th scope="col">{version}<br>{what}</th>' for version in BUILDS.values()
                 for what in ('Entries', 'Partial', 'Fields'))}
        </tr></thead><tbody>{''.join(rows)}</tbody></table>
      </div></details>"""


def _variant_counts(choices, vendor, mechanic):
    definitions = {APPEARANCE:vendor, MECHANIC:mechanic}
    for choice in choices:
        target = definitions.get(choice.get('target'), [])
        if not choice.get('value') or sum(d['name'] == choice['value'] for d in target) != 1:
            raise ValueError('Missing or ambiguous vendor definition')
    if (not choices or len(vendor) < 5 or choices[0]['target'] != APPEARANCE
            or choices[0]['value'] != 'vendor_ma_05' or vendor[0]['name'] != 'vendor_ma_01'
            or vendor[4]['name'] != 'vendor_ma_05'
            or sum(c['target'] == MECHANIC for c in choices) != 1):
        raise ValueError('Recheck the vendor example')
    return len(choices), len(vendor)


def _pilot_summary(builds, pilot):
    if pilot['status']!='verified' or pilot['version']!='stock-vendor-1':
        raise ValueError('Unverified game template')
    for key,build in zip(BUILDS,builds,strict=True):
        evidence=pilot['catalogs'][key]
        data=evidence['counts']
        if (evidence['snapshot']!=build['snapshot'] or data['bindings']!=data['outerRefs']+data['compiledRefs']
            or not (0 <= data['unresolvedIds'] <= data['externalPaths'] <= data['bindings'])
            or not (data['unresolvedIds'] <= data['unresolvedUses'] <= data['bindings'])
            or data!=pilot['catalogs']['stock25']['counts']):
            raise ValueError('Game template coverage changed')
    return f"""<details><summary>How the game template was checked</summary>
      <p>The game vendor template and appearance contain {data['bindings']:,} stored reference locations in each build.
      The scan found {data['outerRefs']:,} outer property bindings and {data['compiledRefs']:,} compiled bindings.
      Of {data['externalPaths']:,} distinct external paths, {data['unresolvedIds']} account for
      {data['unresolvedUses']} unresolved uses.</p></details>"""


def structure_summary(builds, report, media, packages, variants, pilot=None):
    """Only combine Phase 3 receipts tied to the two verified inventories."""
    records, extras, compiled, coverage = [], [], [], []
    keys = ('decoded','chunks','fields','buffers','bindings','handles','arrays','opaque',
            'unknownBytes','partial','imports','bound','embedded','overflow')
    for catalog, build in zip(BUILDS, builds, strict=True):
        r, m, p = report['catalogs'][catalog], media[catalog], packages['catalogs'][catalog]
        if (report['schema'] != 2 or m['catalog'] != catalog or
                any(item['snapshot'] != build['snapshot'] for item in (r, m, p))):
            raise ValueError('Recheck Phase 3 snapshots for ' + catalog)
        classes = r['classes']
        if (r['checked'] != build['totalFileEntries'] or r['decoded'] != build['headersDecoded']
                or r['other'] != build['other'] or r['checked'] != r['decoded'] + r['other']
                or r['imports'] != build['headerImports'] or r['embedded'] != build['embedded']
                or r['bound'] + r['unbound'] != r['imports'] or r['overflow']
                or len({c['root'] for c in classes}) != len(classes) or r['roots'] != len(classes)
                or any(c['partial'] > c['decoded'] or c['bound'] > c['imports'] for c in classes)
                or any(sum(c[k] for c in classes) != r[k] for k in keys)):
            raise ValueError('Inconsistent CR2W structures for ' + catalog)
        if (m['checked'] != r['other'] or sum(m['formats'].values()) != m['checked']
                or sum(m[k] for k in ('mapped','partial','failed','unsupported')) != m['checked']
                or m['mappedBytes'] + m['unknownBytes'] != m['storedBytes']):
            raise ValueError('Inconsistent media structures for ' + catalog)
        pc = p['coverage']
        if (sum(p['status'].values()) != p['providers'] or p['providers'] > r['decoded']
                or pc['decoded'] + pc['failed'] != pc['slots'] or pc['opaqueFields'] > pc['fields']
                or pc['unboundImports'] > pc['imports']):
            raise ValueError('Inconsistent component packages for ' + catalog)
        records.append(r)
        extras.append(m)
        compiled.append(pc)
        coverage.append(dict(r, mediaPartial=m['partial'], skipped=m['failed']+m['unsupported']))
    if variants != [(86, 87), (86, 87)]:
        raise ValueError('Recheck vendor appearance counts in both builds')

    counts = table(coverage, [
        ('All archive entries checked, including repeats','checked'),
        ('Standard game resources (CR2W)','decoded'),
        ('CR2W entries with partially read objects','partial'),
        ('Other entries, including audio and video','other'),
        ('Other entries with skipped bytes','mediaPartial'),
        ('Other entries unsupported or unreadable','skipped'),
    ])
    fields = table(records, [
        ('Different root classes','roots'), ('Objects stored in files','chunks'),
        ('Fields recorded across those objects','fields'), ('Arrays','arrays'),
        ('Handles connecting objects','handles'), ('Buffer records','buffers'),
        ('Header imports matched to fields','bound'), ('Header imports without a field match','unbound'),
        ('Field references to imports, counting repeats','bindings'),
        ('Fields left opaque','opaque'), ('Object bytes left uninterpreted','unknownBytes'),
    ])
    components = table(compiled, [
        ('Compiled packages found','slots'), ('Packages decoded','decoded'),
        ('Compiled objects','objects'), ('Fields in those objects','fields'),
        ('Fields left opaque','opaqueFields'), ('Root IDs confirmed inside the same package','id-agrees'),
        ('Independent authored component arrays found','authoredArrays'),
    ])
    formats = sorted(set().union(*(m['formats'] for m in extras)))
    media_counts = table([dict(m, **m['formats']) for m in extras],
        [(escape(f),f) for f in formats] + [('RIFF headers inside Opus containers','opusEntries'),
        ('Field and byte range records','fields'), ('Bytes left uninterpreted','unknownBytes')])
    types = report['types']
    declarations = ''
    if types['available']:
        declarations = f"""<p>The editor type index adds <b>{types['types']:,} declarations</b> from
        {escape(types['source'])}, including {types['enums']:,} enumerations.
        A declaration tells you which fields a type can have. The counts above come from the actual files.</p>"""
    latest = records[1]
    opaque = {row['root']:row['unknownBytes'] for row in latest['classes']}
    pending = ''
    if latest['unknownBytes'] and {'gameSmartObjectsCompiledResource','worldStreamingSector'} <= opaque.keys():
        smart = opaque['gameSmartObjectsCompiledResource']
        sectors = opaque['worldStreamingSector']
        share = (smart + sectors) / latest['unknownBytes']
        pending = f"""<p><b>How to read the baseline</b><br>
        In 2.51 the standard CR2W reader originally left {smart:,} bytes in smart objects and {sectors:,}
        in sectors unread. Those two families accounted for {share:.1%} of the original gaps.
        The world analysis above shows what the specialized readers recovered.
        The class table retains the original counts for comparison.</p>"""
    evidence = _pilot_summary(builds, pilot) if pilot else ''
    return f"""<section id="structures"><div class="label">01 &nbsp; / &nbsp; Phase 3 · Internal structure</div>
      <h2>What’s inside each file?</h2>
      <p>In 2.51, EDGEdb mapped <b>{latest['chunks']:,} objects</b> and <b>{latest['fields']:,} fields</b>
      in standard game resources. It checked the layout of every other archive entry separately.
      A partial entry still has useful locations. Some bytes remain opaque, which means EDGEdb can
      locate them but cannot yet say what they represent.</p>
      <div class="example">
        <h3>One vendor, two lists</h3>
        <div class="meaning"><div><code>service__vendor_ma.ent</code>
          <strong>86</strong> exposed template entries</div>
          <div><code>service__vendor_ma.app</code><strong>87</strong> appearance definitions</div></div>
        <p>In both builds, 85 choices point to the vendor’s appearance file and one points to
        <code>mechanic.app</code>. Each choice matches exactly one definition by name in its target file.</p>
        <p>The first choice asks for <code>vendor_ma_05</code>. That’s the fifth definition in the
        vendor file. Picking the first row would give you <code>vendor_ma_01</code>.</p>
        <p>Inspect the template from the EDGEdb folder. Omit <code>--text</code> for JSON.</p>
        <code class="command">python -m edgedb structure stock251 {VENDOR[6:]} --text</code>
      </div>
      {counts}
      <p>The partial rows are subsets of the rows above them. The resource scan reads the first
      segment of each CR2W file. A buffer location alone leaves its contents unverified.</p>
      {pending}
      {_class_table(records)}
      <details><summary>Inspect object fields and file references</summary>
        <p>A single header entry can supply several fields. An import without a match still appears
        in the file’s header. Other data may explain how it is used.</p>{fields}{declarations}</details>
      <details><summary>See inside compiled entity and appearance packages</summary>
        <p>Some files carry a second list of objects in a compiled package. EDGEdb checked named
        <code>.ent</code> and <code>.app</code> files and unnamed CR2W resources. Package counts
        describe another layer inside those files.</p>{components}
        <p>Agreement between a package’s root table and an object ID is an internal check.
        Matching it to an authored component requires an independent list from the source file.</p></details>
      {evidence}
      <details><summary>Inspect audio, video and other file layouts</summary>
        <p>Each Opus container can hold many clips. EDGEdb checked their RIFF headers against
        the audio index because a clip’s compressed size can differ from its decoded size.
        The stored audio and video remain unplayed and opaque.</p>{media_counts}</details>
    </section>"""


def world_summary(builds):
    def load(name):
        return json.loads((ROOT/'planning'/(name+'.json')).read_text('utf8'))
    report=load('world')
    receipts=[load(name) for name in ('smart-objects','smart-checks','sector-nodes','sector-tails',
                                     'sector-targets','workspots')]
    if not (ROOT/'artifacts/World.html').is_file():
        raise ValueError('Build the world atlas before publishing')
    for path in ('Gameplay.html','Selection.html','EquipmentSelection.html','RigSelection.html','AnimationSelection.html','Investigations.html','Traffic.html','Exceptions.html','Phase3.html','QuestIdentities.html','AnimationSemantics.html','TrafficExceptions.html'):
        if not (ROOT/'artifacts'/path).is_file():
            raise ValueError('Build '+path+' first')
    for name in ('phase4','selection','phase3-exit','phase3','impact','traffic-analysis','world-resolution','animation-analysis','sector-looks'):
        item=load(name)
        for cat,data in report['catalogs'].items():
            if item['catalogs'][cat]['snapshot']!=data['snapshot'] or item.get('generation')!=report['generation']:
                raise ValueError('Stale investigation '+name)
    rows=[]
    for catalog,build in zip(BUILDS,builds,strict=True):
        rec=report['catalogs'][catalog]
        for source in receipts+[report]:
            facts=source['catalogs'][catalog]
            if (facts['snapshot']!=build['snapshot'] or
                   source.get('generation',facts.get('generation'))!=report['generation']):
                raise ValueError('Stale world coverage for '+catalog)
        smart,audit,nodes,tails,targets,work=[s['catalogs'][catalog] for s in receipts]
        slots=receipts[4]['slotCoverage'][catalog]
        if (smart['points']!=smart['pairedPoints'] or nodes['linked']!=nodes['records']
                or tails['checked']!=nodes['checked'] or rec['sectors']!=nodes['checked']
                or work['originalUnknownBytes']!=tails['unknownBytes'] or slots['slots']!=targets['occurrences']
                or rec['coverage']['originalUnknownBytes']!=sum(rec['coverage'][x] for x in
                    ('sourceLayoutBytes','inferredLayoutBytes','uninterpretedBytes'))):
            raise ValueError('World record counts do not reconcile')
        rows.append(dict(smart,**rec['coverage'],placements=nodes['records'],globalIds=nodes['globalIds'],
                         tailRows=tails['records'],workspots=work['linked'],unpaired=audit['missingLocalClip'],
                         fallback=audit['propertiesWithExternalCandidate'],externalMissing=nodes['external']['absent'],
                         externalUses=nodes['external']['unresolvedUses'],cooked=slots['nonzero'],blank=slots['empty'],
                         absent=slots['distinctAbsentNonzero'],hashGaps=audit['auxiliaryAbsentIDs']))
    latest=rows[1]
    route=report['catalogs']['stock251']['example']
    sector=escape(PureWindowsPath(route['sectorPath']).name)
    resource=escape(PureWindowsPath(route['smartPath']).name)
    overview=table(rows,[
        ('Physical streaming sectors','sectors'),('Placed instances','placements'),
        ('Global node IDs matched to sector references','globalIds'),
        ('Sector fields pointing to smart resources','sectorLinks'),
        ('Physical smart resources','checked'),('Cover nodes','cover'),('Shooting spots','shooting'),
        ('Other smart nodes','other'),('Point locations paired with properties and transforms','pairedPoints'),
        ('Extracted motion samples','samples'),('Additional sector records','tailRows'),
        ('Traffic workspots linked to their parent','workspots')])
    coverage=table(rows,[
        ('Originally unread bytes in both families','originalUnknownBytes'),
        ('Bytes with a documented storage layout','sourceLayoutBytes'),
        ('Bytes with an inferred layout','inferredLayoutBytes'),
        ('Unclassified bytes before the traffic audit','uninterpretedBytes'),
        ('Additional placement bytes in separate buffers','separatePlacementBytes')])
    gaps=table(rows,[('External placement IDs without a stock provider','externalMissing'),
        ('Occurrences of those IDs','externalUses'),('Nonzero mesh, material and acoustic references','cooked'),
        ('Mesh IDs without a stock provider','absent'),('Empty decal material slots','blank'),
        ('Unmatched optional smart-object identifiers','hashGaps'),
        ('Properties without a local clip','unpaired'),('Those with a candidate in another file','fallback')])
    return f"""<section id="world"><div class="label">Phase 3 &nbsp; / &nbsp; World analysis</div>
    <div class="notice"><a class="hud-action" style="display:inline-block" href="artifacts/Repairs.html">Repairs and open gaps ↗</a>
    <p>Phase 5 is complete by owner direction. P5.1–P5.5 evidence and five scoped offline exit checks are complete within the offline scope. The full decoded census covers all 3,509 existing scene-referenced animation sets (35,605 animation entries, 35,604 distinct pairs, 86,659 events, 43,801 scene import edge rows); the smart-object index keeps 622 pairs and 3,952 event records. The P5 × P6 animation-event join is complete (`seam.joinComplete = true`, zero remaining) across all 3,509 existing sets and all 35,604 pairs/86,659 decoded events. All P5-scope items are closed: `P5.1-graph-ownership` (mis-scoped: `animAnimGraph` has no animset-typed property or property path), `P5.1-animset-population-coverage` (population-census: full decoded 3,509-set census) and `P5.1-scene-anims-absent-in-stock` (absent-characterized: 17,320 of 20,829 scene-referenced `.anims` keys across all scene copies absent in stock: 17,315 named-scene of 20,824 + 5 unnamed-only; 17,520 missing `.anims` stay an exposure summary). Closed P6-scope item: `P6-indirect-scene-reachability` (indirect-route-run; the entity-template route has no scene entry point, and the full census joins every existing scene-referenced set directly). Inspect all 26,185 unmatched imports per build and export their exact source fields.</p>
    <p><a href="artifacts/Repairs.html#study=trust">Compare the installations ↗</a> · Only registered game files enter the catalog. The local installations have no verified publisher checksums.</p>
    <p><a href="planning/repairs.json">Repair evidence ↗</a> · <a href="docs/REPAIRS.md">Guide ↗</a></p></div>
    <div class="notice"><a class="hud-action" style="display:inline-block" href="artifacts/Gameplay.html">Phase 4 · Gameplay and scripts ↗</a>
    <p><a href="artifacts/Gameplay.html#view=exit">All four offline checks passed ↗</a> in both versions and both editions. Change the equipment and buff inputs or inspect the <a href="artifacts/Gameplay.html#view=exit&amp;panel=5">reasons for exclusions</a>.</p>
    <p><a href="artifacts/Gameplay.html#view=exit&amp;panel=1">Missing definitions</a> · <a href="artifacts/Gameplay.html#view=exit&amp;panel=2">Proposed names</a> · <a href="artifacts/Gameplay.html#view=exit&amp;panel=3">Open conditions</a> · <a href="artifacts/Gameplay.html#view=exit&amp;panel=4">Caller evidence</a> · <a href="artifacts/Gameplay.html#view=exit&amp;panel=6">Physical exceptions</a></p>
    <p><a href="artifacts/Gameplay.html#view=investigate&amp;area=10">Compare 2.5 with 2.51 ↗</a> · <a href="artifacts/Gameplay.html#view=investigate&amp;area=11">State execution</a> · <a href="artifacts/Gameplay.html#view=investigate&amp;area=12">AI decisions</a> · <a href="artifacts/Gameplay.html#view=investigate&amp;area=13">Script paths</a> · <a href="artifacts/Gameplay.html#view=investigate&amp;area=14">Fallback checks</a></p>
    <p><a href="artifacts/Gameplay.html#view=investigate&amp;area=5">Explore the 33 player state machines ↗</a> · <a href="artifacts/Gameplay.html#view=investigate&amp;area=6">Spatial conditions</a> · <a href="artifacts/Gameplay.html#view=investigate&amp;area=7">Caller context</a> · <a href="artifacts/Gameplay.html#view=investigate&amp;area=8">Field roles</a> · <a href="artifacts/Gameplay.html#view=investigate&amp;area=9">Missing resource consumers</a></p>
    <p><a href="artifacts/Gameplay.html#view=investigate">Follow seven gameplay families ↗</a> and examine conditions, script dispatch, field names and missing definitions.</p>
    <p>Change the equipment and status of a Kerenzikov boost system. Follow its fields, examine a compiled call or <a href="artifacts/Gameplay.html#view=review">revisit the Phase 3 gaps</a>. The expansion cache includes base records.</p></div>
    <div class="notice"><a class="hud-action" style="display:inline-block" href="artifacts/Selection.html">Phase 3 · Resource selection ↗</a>
    <p>Both stock builds passed all four structural checks. <a href="artifacts/Selection.html#view=exit">Trace a changed texture</a> through its exposed variants or compare competing providers, equipment definitions, animation priorities, host rigs and visibility conditions.</p>
    <p><a href="artifacts/Phase3.html">Open the six earlier studies ↗</a></p>
    <p>Compare placement IDs, attachment slots, weighted bones, material inheritance, lane distances and animation priority.
    Each study links to the underlying records. Open the <a href="artifacts/Investigations.html">earlier investigations</a> to see the original questions.</p>
    <p>Trace a <a href="artifacts/Traffic.html">traffic workspot</a>, inspect
    <a href="artifacts/Exceptions.html#tab=world">missing resources</a> or
    <a href="artifacts/Exceptions.html#tab=animation">vehicle cover animations</a>.
    Start <b>Open EDGEdb.cmd</b> to follow a variant into the
    <a href="http://127.0.0.1:8765/impact">material inspector</a>.</p></div>
    <h2>Where does the game store cover and shooting spots?</h2>
    <p>In 2.51 the game archives contain <b>{latest['records']:,} compiled smart nodes</b>.
    These describe places where actors can interact with the environment. The sector files hold
    <b>{latest['placements']:,} placements</b>, including scenery and the objects that link to those smart resources.
    These are stored positions. Gameplay decides which become active.</p>
    <div class="notice"><a class="hud-action" href="artifacts/World.html">Open world atlas ↗</a>
    <p>Filter 128 m cells by build, archive source and type. Physical copies count separately.
    Main-menu and vehicle-cover data have their own views.</p></div>
    <div class="meaning"><div><code>2.51 / COVER</code><strong>{latest['cover']:,}</strong> nodes</div>
    <div><code>2.51 / SHOOTING</code><strong>{latest['shooting']:,}</strong> spots</div></div>
    <details><summary>Follow one sector to its animation data</summary>
    <ol><li>Open <b>Linked placement</b> in the explorer. Placement {route['placement']} in
    <code>{sector}</code> uses object {route['sector']['chunk']}.</li>
    <li>Its resource field at byte {route['sector']['offset']:,} points to <code>{resource}</code>.
    Select the first cover node, then <b>View node points</b>.</li>
    <li>The first of its {route['pointCount']} point records names <code>{escape(route['animation'])}</code>.
    Its name and animation-set ID match motion entry {route['clip']}. This does not establish playback.</li></ol>
    <code class="command">python -m edgedb world stock251 {route['smart']['key'][6:]} --group points --chunk {route['owner']} --text</code>
    </details>
    <details><summary>Compare smart objects and sector placements</summary>{overview}
    <p>A point occurrence refers to dictionary entries. The same definition can occur many times.
    Every point had matching property and transform IDs and matching sequence lengths.
    The pairing is inferred from those relationships.</p></details>
    <details><summary>See what the deeper readers recovered</summary>{coverage}
    <p>Each build has {latest['workspots']:,} workspots linked to their parent traffic records.
    The <a href="artifacts/Traffic.html">traffic audit</a> identified another 989,232 bytes as global node IDs.
    It found 479,373 bytes consistent with a directional distance and 989,232 bytes in two always-zero words.
    The distance interpretation remains provisional and the purpose of those words is unknown.</p></details>
    <details><summary>Investigate unmatched IDs and vehicle-cover clips</summary>{gaps}
    <p>All {latest['unpaired']:,} properties without local matches in each build are in the two vehicle-cover files.
    All have same-name and same-animation-set candidates elsewhere. Their runtime source remains unknown.</p>
    <p>Each build also contains six references to <code>drone_base.anims</code> in body-type lists.
    No stock file has that ID. Empty decal slots carry zero, and optional smart-object identifiers may
    have other meanings. These counts are separate from the original header scan.</p></details></section>"""


def _structures(builds):
    from edgedb.structures import structure
    variants = []
    for catalog, build in zip(BUILDS, builds, strict=True):
        with Reader(current(HOME, catalog)) as reader:
            if reader.info['snapshot'] != build['snapshot']:
                raise ValueError('Recheck Phase 3 snapshots for ' + catalog)
            variants.append(_variant_counts(*(structure(reader, HOME, key)['variants']
                                                for key in (VENDOR, APPEARANCE, MECHANIC))))
    receipts = [json.loads((ROOT/'planning'/name).read_text('utf8')) for name in
                ('structures.json','media-structure.json','packages.json')]
    pilot = json.loads((ROOT/'planning/structure-pilot.json').read_text('utf8'))
    page = structure_summary(builds, *receipts, variants, pilot)
    checks_path = ROOT/'planning/structure-checks.json'
    if checks_path.is_file():
        checks = json.loads(checks_path.read_text('utf8'))
        if (len(checks)==len(builds) and all(
                check['snapshot']==build['snapshot'] and check['generation']==receipts[0]['generation']
                and check['matchedSlots']+1==check['slotTotal'] and check['unbound']['slot']==7
                and check['unbound']['object']==1 and check['unbound']['type']=='CBitmapTexture'
                and check['unbound']['resource']=='depot:9803108648990846434'
                for check,build in zip(checks,builds))):
            note = """<h3>One embedded texture has no matching field</h3>
            <p>In both builds the only unmatched import slot is number 7 in
            <code>konpeki_exterior_glass_a.mi</code>. The embedded table points to texture object 1.
            The texture is present. No decoded property selects that slot.
            Search for <code>9803108648990846434</code> in the explorer to inspect the material.</p>"""
            page = page.replace('</section>',note+'</section>')
    return page


def make_report(data, *, gaps=False, audit=False, structures=False):
    builds = data["builds"]
    old, new = builds
    changes = data["comparison"]
    common = changes["common"]
    if (old["distinctPathIds"] != common + changes["leftOnly"]
            or new["distinctPathIds"] != common + changes["rightOnly"]
            or any(b["unresolvedTargetHits"] for b in builds)):
        raise ValueError("Comparison totals do not reconcile")
    results = {version: read_build(catalog, saved)
               for (catalog, version), saved in zip(BUILDS.items(), builds)}
    deep = {version: pair[0] for version, pair in results.items()}
    traces = {version: pair[1] for version, pair in results.items()}
    cases = "".join(trace(key, title, traces) for key, title in CASES.items())
    cards = "".join(coverage_card(v, d) for v, d in deep.items())
    missing = gap_summary(builds, ROOT/'planning/gaps.json', ROOT/'artifacts/Unresolved.html') if gaps else ''
    proof = route_summary(builds, json.loads((ROOT/'planning/phase2.json').read_text('utf8')),
                          json.loads((ROOT/'planning/routes.json').read_text('utf8'))) if audit else ''
    structure_page = world_summary(builds)+_structures(builds) if structures else ''
    structure_nav = '<a href="artifacts/Gameplay.html">Gameplay ↗</a><a href="#world">World</a><a href="#structures">Structures</a>' if structures else ''
    first = 2 if structures else 1
    title = ('Inside the files <span>of Cyberpunk 2077</span>' if structures else
             'Which game files <span>point to each other?</span>')
    intro = ('Explore the objects inside game files, then follow their references in either direction.'
             if structures else 'Follow references between files in either direction.')
    media = overlap = examples = ''
    if new.get('media'):
        m = new['media']
        media = f"""In version 2.51, EDGEdb read {m['inspected']:,} additional tables,
        including sound banks and an audio index. They contain {m['links']:,} file paths and
        {m['numeric']:,} numeric audio records. A further {m['noTable']:,} audio, video and language
        entries contribute no links to this count."""
    if all(b.get('archiveFlagZeroDifferences') == 0 for b in builds):
        overlap = ('Every archive dependency row matched one flag-0 CR2W header import in the same file copy, '
                   'including repeats. Flag-4 and flag-8 header entries do not correspond to archive dependency rows.')
    if new.get('originalTargets'):
        rows = [new['originalTargets'][k[6:]] for k in CASES]
        examples = f"""<p>The template also points to <code>mechanic.app</code>.
        That second appearance file lists both animations too. Expand each example to see both routes in each version.</p>
        <p>In 2.51, <b>{rows[0]['sources']:,} distinct files</b> list the Mantis blade animation
        {rows[0]['occurrences']:,} times. <b>{rows[1]['sources']:,} distinct files</b> list the blunt weapon finisher
        {rows[1]['occurrences']:,} times. Neither name is specific to this vendor.</p>"""
        if all({k for k,v in b['originalTargets'].items() if v['occurrences']} == {k[6:] for k in CASES}
               and len(b['originalTargets']) == 12 for b in builds):
            examples += """<p>The other ten paths under review, a cover data file and nine effects, never appear
            in the scanned header lists. Fields and event names can refer to them separately.</p>"""
    counts = table(deep.values(), [
        ("Headers listing related files or objects", "withImports"),
        ("Headers with an empty list", "zero"),
        ("CR2W import-table entries, including repeats", "imports"),
        ("CR2W entries with embedded objects", "embedded"),
        ("Different external file IDs absent from the archives", "missing"),
    ])
    coverage = table(builds, [
        ("Game archives checked", "archiveCount"),
        ("File entries, including repeats", "totalFileEntries"),
        ("Different file IDs", "distinctPathIds"),
        ("Provider IDs with a file name", "named"),
        ("Provider IDs still without a name", "unnamed"),
        ("References listed by archives", "rdarEdges"),
    ])
    extra = table(builds, [
        ("Base game archives", "baseCount"),
        ("Expansion archives", "ep1Count"),
        ("Sources with archive references", "sourcesWithSpans"),
        ("Different IDs referenced by archives", "distinctTargets"),
        ("Referenced IDs absent from these archives", "absentTargetIds"),
    ])
    identifiers = "".join(f'<p>Version {version} · build {escape(b["build"])}'
                          f'<br>Snapshot <code>{escape(b["snapshot"])}</code></p>'
                          for version, b in zip(BUILDS.values(), builds))
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark">
<title>EDGEdb | Cyberpunk 2077 file report</title><style>{stylesheet()}{STYLE}</style>
</head><body>
<header><div class="wrap">
  <div class="hud-top"><div><span class="edge-brand"><b>EDGE</b>core</span> <span class="status"><i class="edge-dot"></i>Offline report</span></div>
    <nav aria-label="Report sections"><a href="artifacts/Classifications.html">2.51 classifications ↗</a>{structure_nav}<a href="#coverage">Coverage</a><a href="#formats">File types</a><a href="#versions">Versions</a>
    <a href="#traces">Follow a file</a><a href="#explore">Try it yourself</a>
    <button class="hud-action" type="button" onclick="window.print()">Print</button></nav>
  </div>
  <div class="hud-hero"><div class="hud-label">// Cyberpunk 2077 &nbsp; / &nbsp; Versions 2.5 and 2.51</div>
    <h1>{title}</h1>
    <p>EDGEdb is the shared resource and gameplay database for EDGEkit. It helps authors find what uses a file, follow the conditions behind a choice and check what a game update changed. The explorer and local API use the same stock evidence.</p>
    <p>{intro} These reference counts are for <b>version 2.51</b>. Live engine behavior remains unverified.</p>
    <div class="stats">
      <div><b>{new['distinctPathIds']:,}</b><span>Different file IDs</span></div>
      <div><b>{new['headerImports']:,}</b><span>CR2W import-table entries, repeats included</span></div>
      <div><b>{new['missingImports']:,}</b><span>Different file IDs referenced but absent</span></div>
    </div>
  </div>
</div></header>
<main>
{structure_page}
<section id="coverage"><div class="label">{first:02d} &nbsp; / &nbsp; Reference coverage</div>
  <h2>Which files list references?</h2>
  <p>Many game files start with a short section called a header. It can list other files they refer to.
  EDGEdb inspected the first part of every archive entry, including each copy of a repeated file.
  The figures below count those individual header checks.</p>
  <div class="cards">{cards}</div>
  <p>“Other file structures” covers entries that use a different layout from a standard game resource header.
  {media}</p>
  {counts}
  <div class="notice"><b>How to read the numbers</b><br>
  If 20 files refer to the same missing animation once each, that gives 20 links and one absent file ID.
  A file may also point to an object stored inside itself.
  An empty list leaves open the possibility that a script or a game rule requests another file.</div>
  {missing}
  {format_table(deep)}
  {proof}
</section>
<section id="versions"><div class="label">{first+1:02d} &nbsp; / &nbsp; Inventory</div>
  <h2>What changed from 2.5 to 2.51?</h2>
  <p>Both versions list <b>{common:,}</b> file IDs in common. Version 2.5 alone lists
  <b>{changes['leftOnly']:,}</b> and 2.51 alone lists <b>{changes['rightOnly']:,}</b>.
  A file can keep its ID even when its contents change.</p>
  <p>EDGEdb read the tables of contents of the base game and expansion archives in two local installations.
  Each file path has a number called an ID. We count that ID once across all archives, even when several archives list it.</p>
  {coverage}
  <p>Archives carry their own lists of references. The same connection can also appear inside a file.
  {overlap}
  The report keeps both counts separate so they can be compared without adding those connections twice.</p>
  <details><summary>See the comparison method and catalog details</summary>
    <p>Of the {old['archiveCount']} paired archives, {changes['changedIndexes']} have different index fingerprints.
    Only {changes['changedPathIdSets']} have a different set of file IDs.
    Among shared IDs, {changes['changedProviders']:,} changed which archives carry them or how many times they occur.
    For {changes['changedDigests']:,}, the recorded digest values or their counts differ.
    These measures can overlap. We did not compare the actual contents of every file.</p>
    {extra}
    <p>Each snapshot identifies one exact catalog. The comparison numbers come from its saved checks.
    The two examples below come from fresh queries against those same catalogs.</p>
    {identifiers}
  </details>
</section>
<section id="traces"><div class="label">{first+2:02d} &nbsp; / &nbsp; Two examples</div>
  <h2>Why does a vendor point to combat animations?</h2>
  <p>The vendor’s appearance file lists both animations. EDGEdb found the same two paths in both versions.
  That explains the connection in the files. Whether a vendor can trigger either animation is still unknown.</p>
  <div class="cards">{cases}</div>
  {examples}
  <div class="notice"><b>What this means for a mod author</b><br>Keep these references under review.
  The scan cannot establish whether the game skips them, substitutes another animation or needs the files in a particular scene.
  Neither example establishes that removing a reference is safe.</div>
  <p>These two animations were among 12 files flagged in an earlier investigation.
  Neither version listed any of those 12 exact IDs. The two examples here explain where the names appear.
  Finding a name does not resolve the missing file.</p>
</section>
<section id="explore"><div class="label">{first+3:02d} &nbsp; / &nbsp; Explore</div>
  <h2>Follow a file yourself</h2>
  <ol>
    <li>In the EDGEdb folder, double-click <b>Open EDGEdb.cmd</b>. Keep its window open while using the browser.</li>
    <li>Choose either game version. Select <b>Missing · Mantis blade facial animation</b> and click <b>Find paths</b>.</li>
    <li>Search for <b>service__vendor_ma.ent</b> and select the vendor template. Trace back to referring files
    with a limit of two steps. Select <b>Trace paths</b> to see both routes.</li>
    <li>Expand <b>Show evidence</b> to see the exact positions or use <b>Save paths</b> for a text copy.
    Partial results mean that other routes could exist. Choose <b>Continue</b> to check more.</li>
    <li>When finished, return to the command window and press <b>Ctrl+C</b> to stop the local explorer.</li>
  </ol>
  <p>This report opens on its own. The interactive explorer needs Python and the local EDGEdb catalogs.
  An empty list of references can mean the relevant files still need deeper inspection.</p>
</section>
<footer>EDGEdb &nbsp; · &nbsp; Offline analysis of the selected game archives &nbsp; · &nbsp; No in-game testing</footer>
</main>{FILTERS}</body></html>
"""


if __name__ == "__main__":
    saved = json.loads((ROOT / "planning/calibration.json").read_text(encoding="utf-8"))
    report = make_report(saved, gaps=True, audit=True, structures=True)
    (ROOT / "REPORT.html").write_text(report, encoding="utf-8", newline="\n")
    print("REPORT.html written. Verified structure totals and vendor traces in both catalogs.")
