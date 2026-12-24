"""Explain the five Character.CPO_Enemy_* absent TweakDB records (reference-driven study).

Sources, all pinned: planning/fresh-records.json (the reference flats, one per cache edition),
planning/re-record-lookup.json (the 2.51 x64 static inspection: typed candidates, getters,
code uses, and the record-lookup miss semantics), and .local/structures/p4-records.sqlite
(the named CPO family and the verified absence of the five records).

Finding (no runtime claims): the five records are the per-weapon inventory arm of the named
CPO enemy-gear family. Live flat data in all four caches points at them through named flats
(Character.CPO_Current_Combat_Enemy[.Alarmed].itemGroups -> Character.CPO_Enemy_Items_Base
.items[6..9] and Character.CPO_Scientist_Test.items[2]), but no cache defines any of the five
records. The typed getters the executable uses for these classes provably return an empty
handle on a missing entry (miss path pinned in re-record-lookup), so every reference resolves
to empty by construction: inert stock data, not a crash risk.
"""
import json
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edgedb.storage import HOME, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
REPORT = PLAN / 'p4-cpo-items.json'
DOC = ROOT / 'docs' / 'P4_CPO_ITEMS.md'
VERSION = 'p4-cpo-items-1'

IDS = ['132942646175', '144763861206', '169019237159', '170156521141', '172226738637']


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def compute():
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    fresh = json.loads((PLAN / 'fresh-records.json').read_bytes())
    exe = json.loads((PLAN / 're-record-lookup.json').read_bytes())
    need(exe['exeSha256'] and len(exe['targets']) == 24, 'Unexpected exe study shape')

    # fresh-records is per catalog with editions; normalize access
    fr = fresh['editions'] if 'editions' in fresh else None
    rows = []
    if fr is None:
        # single-catalog layout: editions under each catalog
        for cat, c in fresh['catalogs'].items():
            for ed, e in c['editions'].items():
                for r in e['rows']:
                    rows.append((cat, ed, r))
    else:
        for ed, e in fr.items():
            for r in e['rows']:
                rows.append((fresh['catalog'], ed, r))

    records = []
    for rid in IDS:
        per_ed = [(cat, ed, r) for (cat, ed, r) in rows if r.get('id') == rid]
        need(per_ed, f'{rid} missing from fresh-records')
        names = {r['name'] for _, _, r in per_ed}
        need(len(names) == 1, f'{rid} name drift: {names}')
        states = {r['state'] for _, _, r in per_ed}
        need(states == {'absent'}, f'{rid} state drift: {states}')
        exes = [x for x in exe.get('targets', []) if x.get('id') == rid]
        refs = []
        for cat, ed, r in sorted(per_ed):
            for ref in r['references']:
                refs.append({'cat': cat, 'edition': ed, 'label': ref['label'],
                             'flat': ref['flat'], 'index': ref['index'],
                             'at': ref['at'], 'valueAt': ref['valueAt']})
        reason = ('Absent from all four caches. Referenced by named live flats (' +
                  ', '.join(sorted({ref['label'] for _, _, r in per_ed for ref in r['references']})) +
                  '). The typed getter for its candidate class provably returns an empty handle on a '
                  'missing entry, so every reference resolves empty by construction: a handled lookup '
                  'failure, not a crash risk. Whether any branch invokes it at runtime remains unproven.')
        records.append({'id': rid, 'name': names.pop(), 'state': 'absent',
                        'fields': per_ed[0][2]['fields'], 'references': refs,
                        'reason': reason, 'exe': exes})
    need(len(records) == 5, 'expected exactly the five CPO records')

    # The executable study must carry every one of the five with a typed candidate.
    for rec in records:
        need(rec['exe'], f"{rec['id']} has no exe study row")
        need(all(x.get('candidate') for x in rec['exe']), f"{rec['id']} exe row lacks candidate")

    # Verify absence in the stock study and collect the named CPO family.
    family = {}
    db = HOME / 'structures' / 'p4-records.sqlite'
    with closing(open_readonly(db)) as db:
        for rec in records:
            rows = db.execute('SELECT s FROM owner WHERE k=?', (int(rec['id']),)).fetchall()
            need(not rows, f"{rec['id']} unexpectedly has owner rows")
            flats = db.execute('SELECT s FROM directory WHERE src=?', (int(rec['id']),)).fetchall()
            need(not flats, f"{rec['id']} unexpectedly has decoded flats")
        for r in db.execute("SELECT DISTINCT name, kind FROM owner WHERE name LIKE 'Character.CPO_%' ORDER BY name"):
            family[r['name']] = r['kind']
    need(len(family) >= 40, f'CPO family smaller than expected: {len(family)}')
    need('Character.CPO_Stat_Modifiers_Group' in family
         and 'Character.CPO_BossFight_Group' in family
         and 'Character.CPO_Scientist_Test_inline4' in family,
         'named CPO family context drifted')

    # The record-lookup miss semantics come pinned from the executable study.
    rp = exe['recordPath']
    need('empty handle' in rp['result'], 'record lookup semantics drifted')

    weapons = sorted({rec['name'].split('_Inventory')[0].rsplit('_', 1)[-1]
                      for rec in records if '_Inventory' in rec['name']})
    result = {
        'version': VERSION,
        'catalog': 'stock251',
        'build': exe['build'],
        'snapshot': exe['snapshot'],
        'generation': meta['generation'],
        'exeSha256': exe['exeSha256'],
        'runtimeClaimsMade': False,
        'evidence': ('Static data and code inspection only. Reference flats, offsets and indices are pinned '
                     'per cache edition in planning/fresh-records.json; typed classes, getters, code uses and '
                     'the record-lookup miss semantics are pinned in planning/re-record-lookup.json. '
                     'No game execution and no proof that any branch runs.'),
        'records': records,
        'chain': ('Character.CPO_Current_Combat_Enemy[.Alarmed].itemGroups -> '
                  'Character.CPO_Enemy_Items_Base.items[6..9] -> the four per-weapon inventory records; '
                  'Character.CPO_Scientist_Test.items[2] -> Character.CPO_Enemy_Nue_Inventory.'),
        'family': {'namedRecords': len(family), 'names': family},
        'weapons': weapons,
        'runtimeResolution': {'lookup': rp['lookup'], 'miss': rp['miss'], 'result': rp['result']},
        'verdict': ('The five records are the per-weapon inventory arm of the named CPO enemy-gear family. '
                    'They are absent from all four caches; every reference to them resolves through typed '
                    'getters whose miss path returns an empty handle, so the stock dependency is inert by '
                    'construction (handled lookup failure), not a crash risk.'),
    }
    return result


def render_md(r):
    lines = [
        '# CPO enemy inventory records — reference-driven explanation (offline)',
        '',
        f"- Version `{VERSION}`, build `{r['build']}`, snapshot `{r['snapshot'][:12]}...`; `runtimeClaimsMade = false`.",
        f"- {r['evidence']}",
        '',
        '## The five records',
        '',
        '| ID | Name (from executable literals) | Candidate class | Getter | Code uses | Fields |',
        '| --- | --- | --- | --- | ---: | ---: |',
    ]
    for rec in r['records']:
        e0 = rec['exe'][0]
        lines.append(f"| `{rec['id']}` | `{rec['name']}` | {e0['candidate']} | `{e0['getter']}` | "
                     f"{e0['uses']} | {rec['fields']} |")
    lines += [
        '',
        'All five are **absent from all four caches** (no record row, no decoded flats — verified against '
        'the stock study before writing this report).',
        '',
        '## Reference chain (pinned flats, one row per cache edition)',
        '',
        '```',
        r['chain'],
        '```',
        '',
        '| Referencing flat (named) | Cache | Index | Flat key | at / valueAt |',
        '| --- | --- | ---: | --- | --- |',
    ]
    for rec in r['records']:
        for ref in rec['references']:
            lines.append(f"| `{ref['label']}` | {ref['cat']}/{ref['edition']} | {ref['index']} | "
                         f"`{ref['flat']}` | {ref['at']} / {ref['valueAt']} |")
    lines += [
        '',
        '## Family context (named records in the caches)',
        '',
        f"The CPO family carries **{r['family']['namedRecords']} distinct named records**, including "
        '`Character.CPO_Stat_Modifiers_Group` (+31 inline stat modifiers), `Character.CPO_BossFight_Group`, '
        '`Character.CPO_Exo_Enemy`, `Character.CPO_Enemy_Drone` and `Character.CPO_Scientist_Test` — a coherent '
        'special-enemy gear and stat system. The five absent records are its per-weapon inventory arm '
        f"(weapon-family names in the record names: {', '.join(r['weapons'])}); the surrounding family is live "
        'named content, the inventory arm is not defined anywhere in stock.',
        '',
        '## Runtime resolution (static, from the executable study)',
        '',
        f"- Typed record lookup at `{r['runtimeResolution']['lookup']}`, miss path `{r['runtimeResolution']['miss']}`.",
        f"- {r['runtimeResolution']['result']}",
        '',
        '## Verdict',
        '',
        r['verdict'],
        '',
        'Classification impact: the five `tdb:` review entries move from `unexplained` to a handled lookup '
        'failure (`handled` flag, review explained). The reference chain itself stays visible as retained '
        'stock data; no runtime behavior is claimed and nothing is invented to fill the missing definitions.',
        '',
    ]
    return '\n'.join(lines)


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    result = compute()
    blob = (json.dumps(result, indent=2) + '\n').encode('utf-8')
    md = render_md(result).encode('utf-8')
    if args.check:
        need(REPORT.exists() and REPORT.read_bytes() == blob, 'planning/p4-cpo-items.json drift')
        need(DOC.exists() and DOC.read_bytes() == md, 'docs/P4_CPO_ITEMS.md drift')
    else:
        REPORT.write_bytes(blob)
        DOC.write_bytes(md)
    print(json.dumps({'ok': True, 'records': len(result['records']),
                      'family': result['family']['namedRecords'],
                      'weapons': result['weapons']}))


if __name__ == '__main__':
    main()
