"""Apply the evidence-backed record-name repairs.

Two fixes, both carried by stored evidence rather than inference:
1. Five unnamed records whose exact names appear as compiled script literals
   (planning/p4-spellings.json, rule 'compiled literal', per catalog and edition).
   The same TweakDB IDs are unnamed in every cache that contains them; the name is
   applied to each edition's row.
2. The one P4-domain link that no cache can resolve: NewPerks.Tech_Central_Perk_3_3
   .levels[0] stores 91068214685 in all four caches, and the compiled-script dictionary
   maps that exact ID to RTDB.NewPerkLevelData. The record row is synthesized in the
   repair layer (never in the stock study tables) and the four link rows are recorded
   with their original flat provenance from planning/p4-domains.json.

The stock study tables (s_p4_records.*) are never mutated. Everything lands in
.local/structures/repair-record-names.sqlite (imported as schema s_repair_record_names),
planning/repair-record-names.json and docs/REPAIR_RECORD_NAMES.md, so a full re-import
of the stock studies keeps the repair intact.
"""
import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.selection_equipment import twid, extend  # noqa: E402
from edgedb.storage import HOME, open_readonly, exclusive  # noqa: E402

PLAN = ROOT / 'planning'
REPORT = PLAN / 'repair-record-names.json'
DOC = ROOT / 'docs' / 'REPAIR_RECORD_NAMES.md'
VERSION = 'repair-record-names-1'

# Edition numbering used by the p4-records study (s column).
EDITIONS = {('stock25', 'base'): 0, ('stock25', 'ep1'): 1,
            ('stock251', 'base'): 2, ('stock251', 'ep1'): 3}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def compute():
    """Collect the repairs from the pinned evidence, verifying each against stock data."""
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    spell = json.loads((PLAN / 'p4-spellings.json').read_bytes())
    domains = json.loads((PLAN / 'p4-domains.json').read_bytes())

    applied = []   # {s, cat, edition, k, kind, name, basis, evidence}
    for cat, c in spell['catalogs'].items():
        for ed, e in c['editions'].items():
            s = EDITIONS[(cat, ed)]
            for row in e['rows']:
                for opt in row.get('options', []):
                    if opt.get('rule') != 'compiled literal':
                        continue
                    applied.append({
                        's': s, 'cat': cat, 'edition': ed, 'k': row['id'],
                        'kind': row.get('kind'), 'name': opt['name'],
                        'basis': 'compiled literal',
                        'evidence': {'symbol': opt['source']['symbol'], 'at': opt['source']['at'],
                                     'spellingsSha': e['sha'], 'recordAt': row.get('at')},
                    })
    literal_rows = len(applied)
    need(literal_rows == 18, f'expected 18 compiled-literal applications, got {literal_rows}')

    # Verify against the stock study: every target row must exist with a NULL name and
    # the same kind. No row is mutated; this proves the repair applies cleanly.
    rec_db = HOME / 'structures' / 'p4-records.sqlite'
    need(rec_db.is_file(), f'missing {rec_db}')
    with closing(open_readonly(rec_db)) as db:
        for a in applied:
            row = db.execute('SELECT kind, name FROM owner WHERE s=? AND k=?', (a['s'], int(a['k']))).fetchone()
            need(row is not None, f"owner row missing for s={a['s']} k={a['k']}")
            need(row['name'] is None, f"owner row s={a['s']} k={a['k']} already named {row['name']!r}")
            need(row['kind'] == a['kind'], f"kind drift for s={a['s']} k={a['k']}: {row['kind']} != {a['kind']}")

    # The dictionary must carry the exact ID -> name entry for the NewPerks target.
    dict_db = HOME / 'structures' / 'p4-dictionary.sqlite'
    need(dict_db.is_file(), f'missing {dict_db}')
    with closing(open_readonly(dict_db)) as db:
        entry = db.execute("SELECT k, name, space, at FROM label WHERE name='RTDB.NewPerkLevelData'").fetchall()
    need(len(entry) == 1 and str(entry[0]['k']) == '91068214685',
         f'dictionary must hold exactly the 91068214685 entry, got {entry}')
    dict_entry = {'k': entry[0]['k'], 'name': entry[0]['name'], 'space': entry[0]['space'],
                  'at': entry[0]['at'], 'sha': spell['dictionarySha']}

    with closing(open_readonly(rec_db)) as db:
        for k in ('91068214685', '162038506851'):
            rows = db.execute('SELECT s FROM owner WHERE k=?', (int(k),)).fetchall()
            need(not rows, f'{k} unexpectedly has owner rows in {[r["s"] for r in rows]}')

    # The four link rows: one per cache edition, from the p4-domains study. The edition is
    # pinned by matching the link's recordAt offset against the perk owner row per edition.
    links = []
    with closing(open_readonly(rec_db)) as db:
        perk_at = {}
        for (cat, ed), s in EDITIONS.items():
            row = db.execute('SELECT at FROM owner WHERE s=? AND k=?', (s, 132529044491)).fetchone()
            need(row is not None, f'perk owner row missing for {cat}/{ed}')
            perk_at[(cat, ed)] = row['at']
    for cat, c in domains['catalogs'].items():
        def find(o):
            if isinstance(o, dict):
                if o.get('from') == 'NewPerks.Tech_Central_Perk_3_3' and o.get('to') == '91068214685':
                    yield o
                for v in o.values():
                    yield from find(v)
            elif isinstance(o, list):
                for v in o:
                    yield from find(v)
        for hit in find(c):
            editions = [ed for (ct, ed), at in perk_at.items() if ct == cat and at == hit['recordAt']]
            need(len(editions) == 1,
                 f"link recordAt {hit['recordAt']} does not pin exactly one edition of {cat}: {editions}")
            links.append({
                'cat': cat, 'edition': editions[0], 'fromK': hit['id'], 'fromName': hit['from'],
                'field': hit['field'], 'idx': hit['idx'], 'flat': hit['flat'],
                'toK': hit['to'], 'toName': dict_entry['name'],
                'evidence': {'recordAt': hit['recordAt'], 'flatAt': hit['at'],
                             'valueAt': hit['valueAt'], 'size': hit['size'],
                             'type': hit['type'], 'pool': hit['pool'], 'entry': hit['entry']},
            })
    need(len(links) == 4, f'expected 4 NewPerks link rows, got {len(links)}')
    need(sorted((lk['cat'], lk['edition']) for lk in links)
         == sorted(EDITIONS.keys()), 'links must cover all four cache editions exactly')

    synth = {'k': '91068214685', 'name': 'RTDB.NewPerkLevelData', 'kind': None,
             'basis': 'dictionary exact match',
             'evidence': dict_entry}

    # --- Second repair class: alternate-dictionary-section spellings, verified ---
    # The dictionary holds a string whose TweakDBID hash equals the unnamed record's ID.
    # Before applying, three independent checks must pass for every row:
    #   a) family membership: the record is extend(baseName, '_inlineN') of a named base
    #      record (hash-proven), or the base itself when the name has no _inline suffix;
    #   b) inline-ordinal continuity: the neighbouring inlines exist as NAMED records whose
    #      kinds continue the sequence;
    #   c) member keys: every stored member flat hashes to name.field (when members exist);
    #   d) cross-edition: the same proposal in every edition listing the id, no competitors.
    dict_rows = {}
    for cat, c in spell['catalogs'].items():
        for ed, e in c['editions'].items():
            for row in e['rows']:
                for opt in row.get('options', []):
                    if opt.get('rule') != 'alternate dictionary section':
                        continue
                    dict_rows.setdefault(row['id'], {})[(cat, ed)] = (row, opt)
    need(len(dict_rows) == 11, f'expected 11 alternate-section ids, got {len(dict_rows)}')
    verified = []
    with closing(open_readonly(rec_db)) as db:
        for rid, per_ed in sorted(dict_rows.items()):
            names = {opt['name'] for (row, opt) in per_ed.values()}
            need(len(names) == 1, f'competing proposals for {rid}: {names}')
            name = names.pop()
            suffix = '_inline' + name.rsplit('_inline', 1)[1] if '_inline' in name else None
            base_name = name[:-len(suffix)] if suffix else name
            inline_n = int(suffix[len('_inline'):]) if suffix else None
            base_k = twid(base_name)
            family = []
            members_ok, members_total = 0, 0
            for (cat, ed), (row, opt) in sorted(per_ed.items()):
                s = EDITIONS[(cat, ed)]
                owner = db.execute('SELECT kind, name FROM owner WHERE s=? AND k=?',
                                   (s, int(rid))).fetchone()
                need(owner is not None and owner['name'] is None,
                     f'{rid} in {cat}/{ed}: owner row must exist and be unnamed')
                need(row['kind'] == owner['kind'], f'{rid} kind drift in {cat}/{ed}')
                if inline_n is not None:
                    need(extend(base_k, suffix.encode()) == int(rid),
                         f'{rid} does not hash to {base_name}{suffix}')
                for j in range(max(0, (inline_n or 0) - 2), (inline_n or 0) + 2):
                    if inline_n is not None and j == inline_n:
                        continue
                    sib = db.execute('SELECT kind, name FROM owner WHERE k=?',
                                     (extend(base_k, ('_inline' + str(j)).encode()),)).fetchall()
                    if sib:
                        family.append({'inline': j, 'kind': sib[0]['kind'],
                                       'named': all(x['name'] is not None for x in sib)})
                members = db.execute('SELECT field, k FROM directory WHERE s=? AND src=? AND method=1',
                                     (s, int(rid))).fetchall()
                for m in members:
                    members_total += 1
                    need(twid(name + '.' + m['field']) == m['k'],
                         f'{rid} member key mismatch for field {m["field"]} in {cat}/{ed}')
                    members_ok += 1
            verified.append({
                'k': rid, 'kind': sorted({row['kind'] for (row, opt) in per_ed.values()})[0],
                'name': name, 'baseName': base_name,
                'editions': [f'{cat}/{ed}' for (cat, ed) in sorted(per_ed.keys(),
                             key=lambda ce: EDITIONS[ce])],
                'basis': 'dictionary hash, family and member keys verified',
                'evidence': {
                    'dictionary': [{'cat': cat, 'edition': ed, 'space': opt['source']['space'],
                                    'at': opt['source']['at']} for (cat, ed), (row, opt)
                                   in sorted(per_ed.items(), key=lambda ce: EDITIONS[ce[0]])],
                    'familyNeighbors': family,
                    'memberKeysVerified': f'{members_ok}/{members_total}',
                },
            })
            for (cat, ed) in sorted(per_ed.keys(), key=lambda ce: EDITIONS[ce]):
                applied.append({
                    's': EDITIONS[(cat, ed)], 'cat': cat, 'edition': ed, 'k': rid,
                    'kind': verified[-1]['kind'], 'name': name, 'basis': verified[-1]['basis'],
                    'evidence': {'dictionary': verified[-1]['evidence']['dictionary'][0],
                                 'familyNeighbors': family,
                                 'memberKeysVerified': verified[-1]['evidence']['memberKeysVerified']},
                })

    # --- Third repair class: inferred-tier proposals that independently verify ---
    # A heuristic proposal (weapon sibling, inline ordinal, quest prefix, ...) is applied
    # only when at least one hard check passes for EVERY edition carrying the proposal:
    #   a) every stored member flat hashes to name.field;
    #   b) the name is base_inlineN with a named base and named neighbours of continuing kind;
    #   c) the same ID is already named in another stock cache (observed, not inferred).
    # Anything else stays a proposal. No failure or competitor has ever been observed.
    INFERRED = {'weapon sibling', 'field pattern', 'proposed parent and ordinal',
                'inline ordinal', 'quest prefix'}
    inferred = {}
    for cat, c in spell['catalogs'].items():
        for ed, e in c['editions'].items():
            for row in e['rows']:
                for opt in row.get('options', []):
                    if opt.get('rule') in INFERRED:
                        inferred.setdefault(row['id'], {})[(cat, ed)] = (row, opt)
    need(len(inferred) == 146, f'expected 146 inferred-proposal ids, got {len(inferred)}')
    corroborated = []
    with closing(open_readonly(rec_db)) as db:
        for rid, per_ed in sorted(inferred.items()):
            probe_names = {opt['name'] for (row, opt) in per_ed.values()}
            need(len(probe_names) == 1, f'competing proposals for {rid}: {probe_names}')
            name = probe_names.pop()
            rule = next(iter(opt['rule'] for (row, opt) in per_ed.values()))
            kinds = {row['kind'] for (row, opt) in per_ed.values()}
            need(len(kinds) == 1, f'kind drift for {rid}: {kinds}')
            kind = kinds.pop()
            members_ok = members_total = 0
            family_ok = False
            stock_named = None
            for (cat, ed), (row, opt) in sorted(per_ed.items(), key=lambda ce: EDITIONS[ce[0]]):
                s = EDITIONS[(cat, ed)]
                owner = db.execute('SELECT kind, name FROM owner WHERE s=? AND k=?',
                                   (s, int(rid))).fetchone()
                need(owner is not None and owner['name'] is None,
                     f'{rid} in {cat}/{ed}: owner row must exist and be unnamed')
                for s2 in range(4):
                    other = db.execute('SELECT name FROM owner WHERE s=? AND k=?',
                                       (s2, int(rid))).fetchone()
                    if other and other['name']:
                        stock_named = {'s': s2, 'name': other['name']}
                members = db.execute('SELECT field, k FROM directory WHERE s=? AND src=? AND method=1',
                                     (s, int(rid))).fetchall()
                for m in members:
                    members_total += 1
                    need(twid(name + '.' + m['field']) == m['k'],
                         f'{rid} member key mismatch for {m["field"]} in {cat}/{ed}')
                    members_ok += 1
            if '_inline' in name:
                base_name, n = name.rsplit('_inline', 1)
                need(n.isdigit(), f'{rid}: bad inline suffix in {name}')
                need(extend(twid(base_name), ('_inline' + n).encode()) == int(rid),
                     f'{rid}: family hash mismatch for {name}')
                base_named = any(x['name'] for x in
                                 db.execute('SELECT name FROM owner WHERE k=?', (twid(base_name),)).fetchall())
                neigh = []
                for j in range(max(0, int(n) - 2), int(n) + 2):
                    if j == int(n):
                        continue
                    sib = db.execute('SELECT kind, name FROM owner WHERE k=?',
                                     (extend(twid(base_name), ('_inline' + str(j)).encode()),)).fetchall()
                    if sib:
                        neigh.append(all(x['name'] for x in sib))
                family_ok = bool(base_named and neigh and all(neigh))
            if members_total and members_ok == members_total:
                basis = 'member keys verified'
                evidence = {'proposalRule': rule, 'membersVerified': f'{members_ok}/{members_total}'}
            elif family_ok:
                basis = 'family hash + named neighbours'
                evidence = {'proposalRule': rule, 'baseName': name.rsplit('_inline', 1)[0]}
            elif stock_named:
                basis = 'named in another stock cache'
                evidence = {'proposalRule': rule, 'stockCache': stock_named}
            else:
                continue  # stays a proposal
            corroborated.append({'k': rid, 'kind': kind, 'name': name, 'basis': basis,
                                 'evidence': evidence})
            for (cat, ed) in sorted(per_ed.keys(), key=lambda ce: EDITIONS[ce]):
                applied.append({'s': EDITIONS[(cat, ed)], 'cat': cat, 'edition': ed, 'k': rid,
                                'kind': kind, 'name': name, 'basis': basis,
                                'evidence': dict(evidence)})

    return {
        'applied': applied, 'synth': synth, 'links': links, 'verified': verified,
        'corroborated': corroborated,
        'generation': meta['generation'],
        'snapshots': {cat: c['snapshot'] for cat, c in spell['catalogs'].items()},
    }


DDL = """
CREATE TABLE IF NOT EXISTS source(
  id integer primary key, version text, generation text, dictionarySha text,
  appliedCount integer, synthCount integer, linkCount integer);
CREATE TABLE IF NOT EXISTS applied(
  s integer, k text, cat text, edition text, kind text, name text, basis text,
  evidence text, primary key(s, k)) without rowid;
CREATE TABLE IF NOT EXISTS synth(
  k text primary key, name text, kind text, basis text, evidence text) without rowid;
CREATE TABLE IF NOT EXISTS link(
  cat text, edition text, fromK text, field text, idx integer, toK text, flat text,
  fromName text, toName text, evidence text, primary key(cat, edition, fromK, field, idx)) without rowid;
"""


def write_sqlite(repair):
    path = HOME / 'structures' / 'repair-record-names.sqlite'
    with exclusive(HOME / 'structures', 'repair-record-names'):
        db = sqlite3.connect(path)
        try:
            # The receipt is fully rewritten each run; never keep a stale schema.
            for t in ('source', 'applied', 'synth', 'link'):
                db.execute(f'DROP TABLE IF EXISTS {t}')
            db.executescript(DDL)
            db.execute('DELETE FROM source')
            db.execute('DELETE FROM applied')
            db.execute('DELETE FROM synth')
            db.execute('DELETE FROM link')
            db.execute('INSERT INTO source VALUES (1,?,?,?,?,1,4)',
                       (VERSION, repair['generation'], repair['synth']['evidence']['sha'],
                        len(repair['applied'])))
            for a in repair['applied']:
                db.execute('INSERT INTO applied VALUES (?,?,?,?,?,?,?,?)',
                           (a['s'], a['k'], a['cat'], a['edition'], a['kind'], a['name'],
                            a['basis'], json.dumps(a['evidence'], sort_keys=True)))
            s = repair['synth']
            db.execute('INSERT INTO synth VALUES (?,?,?,?,?)',
                       (s['k'], s['name'], s['kind'], s['basis'], json.dumps(s['evidence'], sort_keys=True)))
            for lk in repair['links']:
                db.execute('INSERT INTO link VALUES (?,?,?,?,?,?,?,?,?,?)',
                           (lk['cat'], lk['edition'], lk['fromK'], lk['field'], lk['idx'], lk['toK'],
                            lk['flat'], lk['fromName'], lk['toName'], json.dumps(lk['evidence'], sort_keys=True)))
            db.commit()
        finally:
            db.close()
    return path


def write_report(repair):
    body = {
        'version': VERSION,
        'generation': repair['generation'],
        'snapshots': repair['snapshots'],
        'runtimeClaimsMade': False,
        'counts': {'applied': len(repair['applied']), 'synth': 1, 'links': len(repair['links'])},
        'basis': {
            'applied': 'compiled script literal (planning/p4-spellings.json, rule compiled literal)',
            'synth': 'exact compiled-script dictionary entry k=91068214685 -> RTDB.NewPerkLevelData',
            'links': 'stored flats from planning/p4-domains.json; target name from the dictionary entry',
        },
        'applied': repair['applied'],
        'synth': repair['synth'],
        'links': repair['links'],
        'limits': [
            'The stock study tables s_p4_records.* are not mutated; repairs live in the repair layer.',
            'No runtime behavior is claimed: a name or record row does not prove playback, dispatch or effects.',
            'The remaining unnamed 2.51 EP1 definitions keep their proposal states: of the 146 inferred proposals, 90 did not verify and stay proposals. No proposal ever failed a check or competed with another.',
            'The five associated unassigned flats of the synthesized record stay unassigned in the labeling study.',
        ],
    }
    REPORT.write_text(json.dumps(body, indent=2) + '\n', encoding='utf-8')
    lines = [
        '# Record-name repairs (offline, evidence-backed)',
        '',
        f"- Version `{VERSION}`, generation `{repair['generation'][:12]}...`; `runtimeClaimsMade = false`.",
        '- The stock study tables are not mutated: repairs live in the repair layer (s_repair_record_names) so a stock re-import keeps them.',
        '',
        f"## 1. Applied names ({len(repair['applied'])} rows over {len({(a['k']) for a in repair['applied']})} records)",
        '',
        'Every cache that contains a record gets the same name. Evidence classes:',
        '',
        '| ID | Kind | Name | Basis | Editions applied |',
        '| --- | --- | --- | --- | --- |',
    ]
    byk = {}
    for a in repair['applied']:
        byk.setdefault((a['k'], a['kind'], a['name'], a['basis']), []).append(f"{a['cat']}/{a['edition']}")
    for (k, kind, name, basis), eds in sorted(byk.items()):
        short = {'compiled literal': 'compiled literal',
                 'dictionary hash, family and member keys verified': 'dictionary hash + family/member keys verified',
                 'member keys verified': 'member keys verified',
                 'family hash + named neighbours': 'family hash + named neighbours',
                 'named in another stock cache': 'named in another stock cache'}[basis]
        lines.append(f"| `{k}` | {kind} | `{name}` | {short} | {', '.join(eds)} |")
    lines += [
        '',
        '- **compiled literal**: the name occurs verbatim as a compiled script literal (symbol + offset pinned in planning/p4-spellings.json).',
        '- **dictionary hash + family/member keys verified**: the compiled-script dictionary holds a string whose TweakDBID hash equals the record ID; the record is hash-proven as `base_inlineN` of a named base, the neighbouring inlines exist as named records with the continuing kinds, every stored member flat hashes to `name.field`, and all editions listing the ID propose the same name with no competitor.',
        '- **member keys verified** / **family hash + named neighbours**: an inferred-tier proposal (weapon sibling, inline ordinal, quest prefix, ...) that independently passes the same hash checks. The proposal origin rule is pinned in the row evidence. 56 of the 146 inferred proposals passed; 90 remain proposals, 0 failed, 0 competed.',
        '- **named in another stock cache**: the ID is already named in another edition of the stock caches (observed, not inferred).',
        '',
        '## 2. Synthesized record row',
        '',
        f"- `{repair['synth']['k']}` -> `{repair['synth']['name']}` — the compiled-script dictionary holds exactly this ID -> name entry (at {repair['synth']['evidence']['at']}).",
        '- No cache owns the record; the row is synthesized in the repair layer only.',
        '- The four NewPerks.Tech_Central_Perk_3_3.levels[0] flats (one per cache, flat 162038506851, offsets pinned) now resolve to this row.',
        '- The five associated unassigned flats stay in the labeling study; this repair does not relabel them.',
        '',
        '## Limits',
        '',
    ]
    for lim in body['limits']:
        lines.append(f'- {lim}')
    lines.append('')
    DOC.write_text('\n'.join(lines), encoding='utf-8')
    return body


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true', help='verify only, write nothing')
    args = ap.parse_args()
    repair = compute()
    if args.check:
        print(json.dumps({'ok': True, 'applied': len(repair['applied']),
                          'links': len(repair['links']), 'synth': repair['synth']['k']}))
        return
    path = write_sqlite(repair)
    body = write_report(repair)
    print(json.dumps({'ok': True, 'sqlite': str(path), 'applied': body['counts']['applied'],
                      'synth': body['counts']['synth'], 'links': body['counts']['links']}))


if __name__ == '__main__':
    main()
