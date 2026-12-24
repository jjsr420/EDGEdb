"""Build the per-prediction live-run book for P8 and check it.

Every one of the fifteen P8 predictions is either answered or pending. A pending
prediction is not a missing document, it is a missing *run*. This tool states, for
each pending prediction, what the run would need and what is blocking it, using
only evidence the repository already holds:

* planning/p8-predictions.json   the question, target and prior evidence
* planning/p8-exit.json          which predictions are labelled and how
* the pinned catalogue           whether the target is named and what mentions it
* docs/RE_*.md                   the code addresses the evidence cites

Strictly offline: it launches nothing, attaches to nothing and makes no runtime
claim. A prediction stays `pending` here until a live session labels it.

    python.exe -B tools/p8_runbook.py [--check]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.service import dispatch          # noqa: E402
from edgedb.storage import HOME, published   # noqa: E402

PLAN = ROOT / 'planning'
OUT_JSON = PLAN / 'p8-runbook.json'
OUT_MD = ROOT / 'docs' / 'P8_RUNBOOK.md'
RVA = re.compile(r'0x[0-9a-fA-F]{5,}')
CATALOG = 'stock251'


def load(name):
    return json.loads((PLAN / name).read_text('utf8'))


def noun(question, target):
    """The asset the question is about, as a word to look for in the notes."""
    found = re.findall(r'[^\s()]+\.(?:anims|effect|inkatlas|ent|app|mesh|scene|csv)', question or '', re.I)
    if found:
        name = found[-1].replace('\\', '/').rsplit('/', 1)[-1]
        return name.rsplit('.', 1)[0]
    return (target or '').rsplit(':', 1)[-1]


def evidence(paths, doc, word):
    """Confirm the cited documents exist and collect addresses tied to this asset.

    A note that merely mentions a mechanism is not evidence about one asset, so
    only lines naming this asset contribute an address. Listing every address in
    the document would make ten different predictions look identically sourced.
    """
    present, missing, tied = [], [], set()
    for item in sorted(set(paths)):
        target = ROOT / item
        if not target.is_file():
            missing.append(item)
            continue
        present.append(item)
        if not word:
            continue
        for line in target.read_text('utf8').splitlines():
            if word.lower() in line.lower():
                tied.update(m.group(0).lower() for m in RVA.finditer(line))
    doc['evidence'] = present
    doc['evidenceMissing'] = missing
    doc['addresses'] = sorted(tied)
    doc['subject'] = word


def target_facts(reader, target, doc):
    """Resolve the target in the pinned catalogue; never guess a trigger."""
    if not target.startswith('depot:'):
        doc['target'] = {'kind': 'tweakdb-record', 'key': target}
        return
    found = dispatch(reader, 'inspect', {'catalog': CATALOG, 'key': target, 'scenario': ''})
    totals = found.get('totals') or {}
    incoming = (totals.get('usedBy') or {}).get('distinct', 0)
    outgoing = (totals.get('uses') or {}).get('distinct', 0)
    referrers = sorted({(row.get('sourceTitle') or row.get('source') or '')
                        for row in (found.get('usedBy') or [])[:24]})
    doc['target'] = {
        'kind': 'catalogue-entry',
        'key': target,
        'name': found.get('name'),
        'named': bool(found.get('name')),
        'resolution': found.get('resolution'),
        'mentionedBy': incoming,
        'mentions': outgoing,
        'referrers': referrers[:5],
    }


def classify(prediction, doc, answered):
    """Say what a run would need, from evidence only.

    A target that nothing in the shipped data names or references has no
    data-visible trigger. That does not prove it is unreachable in play: the
    prediction says a *native* branch reaches it. It does mean the action that
    reaches it cannot be derived from the catalogue, so the run needs the
    reverse-engineered call site first, not a screenshot.
    """
    if answered:
        doc['state'] = 'answered'
        doc['needs'] = 'nothing; labelled in a live session'
        doc['blocker'] = None
        return
    facts = doc['target']
    if facts['kind'] == 'tweakdb-record':
        doc['state'] = 'probe-ready'
        doc['needs'] = 'the game at main menu; tools/p8_live_probe.py reads this record read-only'
        doc['blocker'] = 'requires a launch and an approved boundary for this prediction'
        return
    if facts['mentionedBy']:
        doc['state'] = 'gameplay-trigger'
        doc['needs'] = ('a human in play: load or trigger one of the recorded referrers '
                        'and observe whether the predicted path runs')
        doc['blocker'] = 'requires interactive play; not executable offline'
        return
    doc['state'] = 'no-data-trigger'
    doc['needs'] = ('the native call site from the cited reverse-engineering notes; '
                    'nothing in the shipped data names or references this target')
    doc['blocker'] = ('no data-visible trigger: the gameplay action that reaches it is not '
                      'derivable from the catalogue')


def build(reader):
    predictions = load('p8-predictions.json')['predictions']
    exit_rows = {row['id']: row for row in load('p8-exit.json')['predictions']}
    rows = []
    for prediction in predictions:
        labelled = exit_rows.get(prediction['id']) or {}
        answered = labelled.get('label') not in (None, 'unobserved')
        doc = {
            'id': prediction['id'],
            'kind': prediction['kind'],
            'group': prediction.get('group'),
            'controlType': prediction.get('controlType'),
            'expectedOutcome': prediction.get('expectedOutcome'),
            'question': prediction.get('question'),
            'label': labelled.get('label'),
            'sessionId': labelled.get('sessionId'),
            'runtimeClaimMade': bool(labelled.get('runtimeClaimMade')),
            'targetKey': prediction['target'],
        }
        target_facts(reader, prediction['target'], doc)
        evidence(prediction.get('sourceEvidence') or [], doc,
                 noun(prediction.get('question'), prediction['target']))
        classify(prediction, doc, answered)
        rows.append(doc)
    rows.sort(key=lambda row: (row['state'] != 'answered', row['id']))
    states = {}
    for row in rows:
        states[row['state']] = states.get(row['state'], 0) + 1
    return {
        'schema': 'edgedb.p8-runbook.1',
        'phase': 'P8',
        'catalog': CATALOG,
        'note': ('Derived from the prediction list, the exit record, the pinned catalogue and '
                 'the cited evidence. Offline: this file answers no prediction by itself.'),
        'counts': {'predictions': len(rows), 'states': dict(sorted(states.items())),
                   'runtimeClaimsMade': sum(1 for row in rows if row['runtimeClaimMade'])},
        'predictions': rows,
    }


def render(book):
    lines = ['# P8 run book — what each open prediction needs', '',
             'Generated by `tools/p8_runbook.py`; verify with `--check`. Offline only:',
             'this page records *what a run would need*. It answers nothing by itself.', '']
    counts = book['counts']
    lines += [f"**{counts['predictions']} predictions · {counts['runtimeClaimsMade']} runtime claim(s) made**", '']
    lines += ['| State | Meaning | Count |', '| --- | --- | ---: |']
    meaning = {
        'answered': 'labelled in a live session',
        'probe-ready': 'a read-only probe exists for this kind',
        'gameplay-trigger': 'shipped data names the target, so play can reach it',
        'no-data-trigger': 'nothing in shipped data names it; needs the native call site first',
    }
    for state, count in counts['states'].items():
        lines.append(f"| `{state}` | {meaning.get(state, '')} | {count} |")
    lines += ['', '## Every prediction', '',
              '| Prediction | Kind | State | Label | Target |', '| --- | --- | --- | --- | --- |']
    for row in book['predictions']:
        facts = row['target']
        target = facts.get('name') or facts.get('key') or ''
        lines.append(f"| `{row['id']}` | {row['kind']} | {row['state']} | "
                     f"{row['label'] or '—'} | `{target}` |")
    for row in book['predictions']:
        if row['state'] == 'answered':
            continue
        facts = row['target']
        lines += ['', f"## `{row['id']}` — {row['state']}", '', f"> {row['question']}", '']
        lines += [f"- **Expected outcome:** `{row['expectedOutcome']}`",
                  f"- **Target:** `{facts.get('name') or facts.get('key')}`"]
        if facts.get('kind') == 'catalogue-entry':
            lines.append(f"- **In the pinned catalogue:** resolution `{facts['resolution']}`, "
                         f"named: {'yes' if facts['named'] else 'no'}, "
                         f"{facts['mentionedBy']:,} things mention it")
            if facts['referrers']:
                lines.append('- **What mentions it:** ' + '; '.join(f'`{name}`' for name in facts['referrers']))
        if row['evidence']:
            lines.append('- **Prior evidence:** ' + ', '.join(f'`{p}`' for p in row['evidence']))
        if row['evidenceMissing']:
            lines.append('- **Missing evidence:** ' + ', '.join(f'`{p}`' for p in row['evidenceMissing']))
        if row['addresses']:
            lines.append('- **Code addresses cited for this asset:** '
                         + ', '.join(f'`{a}`' for a in row['addresses']))
        else:
            lines.append('- **Code addresses cited for this asset:** none. The notes describe '
                         'the mechanism; they do not name this asset at any address, so the '
                         'call site still has to be identified before a run can observe it.')
        lines += [f"- **The run needs:** {row['needs']}", f"- **Blocked by:** {row['blocker']}", '']
    return '\n'.join(lines).replace('\n\n\n', '\n\n').rstrip() + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true',
                        help='recompute and compare to the committed file')
    args = parser.parse_args()
    reader = published(HOME)
    if not reader:
        raise SystemExit('No catalogs. Run python -m edgedb demo first.')
    book = build(reader)
    body = json.dumps(book, ensure_ascii=False, indent=1, sort_keys=False) + '\n'
    page = render(book)
    if args.check:
        current = OUT_JSON.read_text('utf8') if OUT_JSON.is_file() else None
        if current != body:
            raise SystemExit('p8_runbook: planning/p8-runbook.json is stale; re-run without --check')
        if not OUT_MD.is_file() or OUT_MD.read_text('utf8') != page:
            raise SystemExit('p8_runbook: docs/P8_RUNBOOK.md is stale; re-run without --check')
        print(json.dumps({'ok': True, 'states': book['counts']['states']}))
        return
    OUT_JSON.write_text(body, 'utf8')
    OUT_MD.write_text(page, 'utf8')
    print(json.dumps({'ok': True, 'wrote': [str(OUT_JSON.relative_to(ROOT)),
                                            str(OUT_MD.relative_to(ROOT))],
                      'states': book['counts']['states']}))


if __name__ == '__main__':
    main()
