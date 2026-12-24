"""Explain the 14 priority-triage TweakDB records (Regina cyberpsycho rewards + TEST harness).

Reference-driven study over pinned sources: planning/fresh-records.json (the referencing
flats per cache edition), planning/re-record-lookup.json (typed candidates, getters, code
uses, record-lookup miss semantics), and .local/structures/p4-records.sqlite (verified
absence of the targets; verified existence of the named referencing records and families).

Finding (no runtime claims): two coherent groups.
1. Items.CapacityBooster*_Regina (9): Regina's cyberpsycho-quest reward line. The live
   LootTables.cyberpsychos_reward loot items reference them by ID and the nine tiers chain
   via nextUpgradeItem among themselves; the non-Regina boosters exist only in the EP1
   caches. No cache defines any _Regina variant.
2. TEST.* (5): the internal build/test harness. Live BuildSets/ProgressionBuilds/TEST
   records reference the dev cyberdecks (gym smoketest, quest-prototype netrunner builds);
   TEST.FunctionalTestCyberdeck is a defined Item whose blueprint flat targets the absent
   shared blueprint record.
Every reference resolves through typed Item/ItemBlueprint getters whose miss path provably
returns an empty handle, so the stock dependency is inert by construction (handled lookup
failure). Whether any branch runs at runtime remains unproven.
"""
import json
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edgedb.storage import HOME, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
REPORT = PLAN / 'p4-triage-findings.json'
DOC = ROOT / 'docs' / 'P4_TRIAGE_FINDINGS.md'
VERSION = 'p4-triage-findings-1'

REGINA = ['Items.CapacityBoosterUncommon_Regina', 'Items.CapacityBoosterUncommonPlus_Regina',
          'Items.CapacityBoosterRare_Regina', 'Items.CapacityBoosterRarePlus_Regina',
          'Items.CapacityBoosterEpic_Regina', 'Items.CapacityBoosterEpicPlus_Regina',
          'Items.CapacityBoosterLegendary_Regina', 'Items.CapacityBoosterLegendaryPlus_Regina',
          'Items.CapacityBoosterLegendaryPlusPlus_Regina']
TEST = ['TEST.GymSmoketestCyberdeck', 'TEST.mech_netrunner_cyberdeck',
        'TEST.q003_royce_netrunner_cyberdeck', 'TEST.q110_sasquatch_netrunner_cyberdeck',
        'TEST.FunctionalTestCyberdeckBlueprint']


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def compute():
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    fresh = json.loads((PLAN / 'fresh-records.json').read_bytes())
    exe = json.loads((PLAN / 're-record-lookup.json').read_bytes())
    targets = {x['id']: x for x in exe['targets']}
    need(len(targets) == 24, 'Unexpected exe study shape')

    regina_reason = ('Regina\'s cyberpsycho-quest reward line: the live LootTables.cyberpsychos_reward '
                     'loot items reference this item by ID and the nine tiers chain via nextUpgradeItem '
                     'among themselves. No cache defines the record; the typed Item getter provably '
                     'returns an empty handle on a miss, so the reward entry resolves empty by '
                     'construction. Whether the quest\'s visible rewards use another path at runtime '
                     'remains unproven.')
    test_reason = ('Internal build/test harness: a live BuildSets/ProgressionBuilds/TEST record '
                   'references this dev cyberdeck (gym smoketest or quest-prototype netrunner build). '
                   'No cache defines the record; the typed getter provably returns an empty handle on '
                   'a miss, so the build entry resolves empty by construction. Whether the harness '
                   'branch runs at runtime remains unproven.')

    records = []
    rec_db = HOME / 'structures' / 'p4-records.sqlite'
    with closing(open_readonly(rec_db)) as db:
        for name in REGINA + TEST:
            rows = []
            for ed, e in fresh['editions'].items():
                for r in e['rows']:
                    if r.get('name') == name:
                        rows.append((ed, r))
            need(rows, f'{name} missing from fresh-records')
            rid = rows[0][1]['id']
            need(all(r['id'] == rid for _, r in rows), f'{name} id drift across editions')
            need(rows[0][1]['state'] == 'absent', f'{rid} state is not absent')
            need(len(targets.get(rid, {})) > 0, f'{rid} missing from exe study')
            absent = db.execute('SELECT s FROM owner WHERE k=?', (int(rid),)).fetchall()
            need(not absent, f'{rid} unexpectedly has owner rows')
            flats = db.execute('SELECT s FROM directory WHERE src=?', (int(rid),)).fetchall()
            need(not flats, f'{rid} unexpectedly has decoded flats')
            refs = []
            for ed, r in sorted(rows):
                for ref in r['references']:
                    parent = ref['label'].rsplit('.', 1)[0]
                    parent_rows = db.execute('SELECT kind, name FROM owner WHERE name=?', (parent,)).fetchall()
                    if parent in REGINA or parent.startswith('TEST.'):
                        # internal chain: the referencing record is itself one of the absent
                        # family members (nextUpgradeItem ladder, .blueprint web)
                        refs.append({'edition': ed, 'label': ref['label'], 'flat': ref['flat'],
                                     'parent': parent, 'parentKind': 'absent-family-member'})
                        continue
                    need(parent_rows, f'{name}: referencing record {parent} not found in owner')
                    need(all(x['name'] for x in parent_rows),
                         f'{name}: referencing record {parent} is not fully named')
                    refs.append({'edition': ed, 'label': ref['label'], 'flat': ref['flat'],
                                 'parent': parent, 'parentKind': parent_rows[0]['kind']})
            group = 'regina-cyberpsycho-rewards' if '_Regina' in name else 'test-harness-cyberdecks'
            records.append({
                'id': rid, 'name': name, 'group': group,
                'candidate': targets[rid]['candidate'], 'getter': targets[rid]['getter'],
                'codeUses': targets[rid]['uses'], 'fields': rows[0][1]['fields'],
                'references': refs,
                'reason': regina_reason if group == 'regina-cyberpsycho-rewards' else test_reason,
            })
    need(len(records) == 14, f'expected 14 records, got {len(records)}')

    # Family evidence, verified in the stock study.
    family = {}
    with closing(open_readonly(rec_db)) as db:
        for r in db.execute("SELECT DISTINCT name, kind FROM owner WHERE name LIKE 'Items.CapacityBooster%'"):
            family[r['name']] = r['kind']
        ftc = db.execute("SELECT kind, name FROM owner WHERE name='TEST.FunctionalTestCyberdeck'").fetchall()
    need(ftc and all(x['name'] for x in ftc), 'TEST.FunctionalTestCyberdeck must be a defined named Item')
    need(not any(n.endswith('_Regina') and '_inline' not in n for n in family),
         'no top-level _Regina booster Item may be defined')
    non_regina = sorted(n for n in family if '_Regina' not in n and '_inline' not in n)
    need(len(non_regina) == 9, f'expected the 9 defined EP1 boosters, got {non_regina}')
    regina_inlines = sorted(n for n in family if '_Regina_inline' in n)
    need(len(regina_inlines) == 18, f'expected 18 defined _Regina inline records, got {len(regina_inlines)}')

    result = {
        'version': VERSION,
        'catalog': 'stock251',
        'build': exe['build'],
        'snapshot': exe['snapshot'],
        'generation': meta['generation'],
        'exeSha256': exe['exeSha256'],
        'runtimeClaimsMade': False,
        'evidence': ('Static data and code inspection only. Referencing flats, indices and offsets are '
                     'pinned per cache edition in planning/fresh-records.json; typed classes, getters, '
                     'code uses and the record-lookup miss semantics are pinned in '
                     'planning/re-record-lookup.json. No game execution and no proof that any branch runs.'),
        'groups': {
            'regina-cyberpsycho-rewards': {
                'records': [r['name'] for r in records if r['group'] == 'regina-cyberpsycho-rewards'],
                'definedNonReginaSiblings': {n: family[n] for n in non_regina},
                'definedReginaInlines': regina_inlines,
                'note': ('The defined CapacityBoosters exist only in the EP1 caches (Phantom Liberty); '
                         'the _Regina reward line is absent from all four caches - yet the two inline '
                         'records of every absent _Regina item (GameplayLogicPackage + UIData) ARE '
                         'defined. The family is half-present: children defined, parents missing.'),
            },
            'test-harness-cyberdecks': {
                'records': [r['name'] for r in records if r['group'] == 'test-harness-cyberdecks'],
                'anchor': 'TEST.FunctionalTestCyberdeck (defined Item; its blueprint flat targets the absent shared blueprint)',
            },
        },
        'records': records,
        'runtimeResolution': {'lookup': exe['recordPath']['lookup'], 'miss': exe['recordPath']['miss'],
                              'result': exe['recordPath']['result']},
        'verdict': ('All 14 records are absent from all four caches while fully-defined, fully-named '
                    'live records reference them. Every reference resolves through typed '
                    'Item/ItemBlueprint getters whose miss path provably returns an empty handle, so '
                    'the stock dependency is inert by construction (handled lookup failure), not a '
                    'crash risk. The reward-table entries and harness build entries are retained '
                    'stock data; nothing is invented to fill the missing definitions.'),
    }
    return result


def render_md(r):
    lines = [
        '# Priority-triage records — Regina cyberpsycho rewards & the TEST harness (offline)',
        '',
        f"- Version `{VERSION}`, build `{r['build']}`, snapshot `{r['snapshot'][:12]}...`; `runtimeClaimsMade = false`.",
        f"- {r['evidence']}",
        '',
        '## Group 1 — Items.CapacityBooster*_Regina (9 records)',
        '',
        'The live reward loot tables of Regina\'s cyberpsycho quests reference these items:',
        '`LootTables.cyberpsychos_reward_inline7..14.itemID` (defined LootItem records) point at the',
        'Uncommon..LegendaryPlus tiers, and the nine tiers chain via `nextUpgradeItem` among themselves.',
        'The defined non-Regina boosters exist only in the EP1 caches:',
        '',
    ]
    for n, k in r['groups']['regina-cyberpsycho-rewards']['definedNonReginaSiblings'].items():
        lines.append(f"- `{n}` ({k})")
    inv = r['groups']['regina-cyberpsycho-rewards']['definedReginaInlines']
    lines.append(f"- Every absent `_Regina` item's two inline records (GameplayLogicPackage + UIData) "
                 f"ARE defined: {len(inv)} total, e.g. `" + '`, `'.join(inv[:4]) + '`, …')
    lines += ['', '## Group 2 — TEST.* dev cyberdecks (5 records)',
              '',
              'The internal build/test harness references them from defined, named records: '
              '`ProgressionBuilds.GymSmoketestMaxedBuild_inline0.cyberware`, '
              '`BuildSets.mech_AdvancedNetrunner_inline0.cyberware`, '
              '`BuildSets.q003_royce_AdvancedNetrunner_inline0.cyberware`, '
              '`BuildSets.q110_sasquatch_AdvancedNetrunner_inline0.cyberware`, and the '
              '`.blueprint` flats of seven TEST cyberdeck records — all targeting the absent shared '
              '`TEST.FunctionalTestCyberdeckBlueprint` (the anchor `TEST.FunctionalTestCyberdeck` '
              'itself is a defined Item).', '',
              '## Per-record findings', '',
              '| ID | Name | Candidate / getter | Code uses | Fields | Referencing records (all defined) |',
              '| --- | --- | --- | ---: | ---: | --- |']
    for rec in r['records']:
        parents = ', '.join(sorted({x['parent'] for x in rec['references']}))
        lines.append(f"| `{rec['id']}` | `{rec['name']}` | {rec['candidate']} / `{rec['getter']}` | "
                     f"{rec['codeUses']} | {rec['fields']} | {parents} |")
    lines += [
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
        'Classification impact: the 14 `tdb:` review entries move from `priority` to a handled lookup '
        'failure (`handled` flag, review explained). The reference chains stay visible as retained '
        'stock data; no runtime behavior is claimed and nothing is invented to fill the missing '
        'definitions.', '',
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
        need(REPORT.exists() and REPORT.read_bytes() == blob, 'planning/p4-triage-findings.json drift')
        need(DOC.exists() and DOC.read_bytes() == md, 'docs/P4_TRIAGE_FINDINGS.md drift')
    else:
        REPORT.write_bytes(blob)
        DOC.write_bytes(md)
    print(json.dumps({'ok': True, 'records': len(result['records']),
                      'groups': {k: len(v['records']) for k, v in result['groups'].items()}}))


if __name__ == '__main__':
    main()
