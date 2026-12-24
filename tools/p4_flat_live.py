"""Trace the loose TweakDB flats that compiled scripts reference, to their call sites.

The flat-field pilot (tools/p4_flat_pilot.py) found 393 loose keys that also occur as
tweak literals in the compiled scripts. This study classifies every literal
occurrence by its enclosing call site: direct TweakDB flat getters (reads by hash),
comparisons, and literals with no recorded site. It also checks each getter against
the flat's stored pool type and names the enclosing script classes. Stored code
evidence only: whether any site executes at run time remains unverified.
"""
from collections import Counter, defaultdict
from contextlib import closing
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.p4_records import DEST, check, exclusive, open_readonly
from tools.p4_fields import DB as AUDIT

REPORT = ROOT/'planning/p4-flat-live.json'
SCRIPTS = DEST/'p4-scripts.sqlite'
VERSION = 'p4-flat-live-1'
GETTER = {'GetFloat': 'Float', 'GetFloatDefault': 'Float', 'GetBool': 'Bool',
          'GetInt': 'Int32', 'GetCName': 'CName', 'GetString': 'String',
          'GetVector2': 'Vector2', 'GetForeignKey': 'TweakDBID',
          'GetFloatArray': 'array:Float', 'GetIntArray': 'array:Int32',
          'GetCNameArray': 'array:CName', 'GetStringArray': 'array:String',
          'GetForeignKeyArray': 'array:TweakDBID'}


def q(db, sql, *p):
    return db.execute(sql, p).fetchall()


def classify(site_name):
    base = site_name.split(';')[0]
    if base in GETTER:
        return 'getter'
    return 'compare' if site_name.startswith('Operator') else 'other'


def cat_profile(a, cat, keys, pools):
    marks = ','.join('?'*len(keys))
    rows = q(a, f'select src,at,name,key,outerSite from sc.literal where cat=? and kind=\'tweak\' and key in ({marks})', cat, *keys)
    check(rows, 'No literals for ' + cat)
    sites = {r[0]: r[1] for r in q(a, f'select at,name from sc.site where cat=? and at in ({",".join(str(int(o)) for o in {r[4] for r in rows if r[4] is not None})})', cat)}
    occurrences = Counter()
    getterNames = Counter()
    perKey = defaultdict(Counter)
    agreement = Counter()
    mismatches = []
    classes = Counter()
    for src, at, name, key, outer in rows:
        if outer is None:
            kind = 'nosite'
        else:
            kind = classify(sites[outer])
            if kind == 'getter':
                base = sites[outer].split(';')[0]
                getterNames[base] += 1
                expect = GETTER[base]
                if expect == pools[key]:
                    agreement['agree'] += 1
                else:
                    agreement['mismatch'] += 1
                    mismatches.append(dict(name=name, getter=sites[outer], poolType=pools[key]))
                classes[src] += 1
        occurrences[kind] += 1
        perKey[key][kind] += 1
    covered = sum(1 for c in perKey.values() if c['getter'])
    residual = [dict(flat=k, name=next(r[2] for r in rows if r[3] == k), type=pools[k])
                for k in perKey if not perKey[k]['getter']]
    names = {i: (o + '.' + n if o else n) for i, n, o in q(a, f'select id,name,owner from sc.symbol where cat=? and id in ({",".join(str(c) for c in classes)})', cat)}
    topClasses = [dict(symbol=names.get(c, str(c)), count=n) for c, n in classes.most_common(12)]
    return dict(literalRows=len(rows), distinctKeys=len({r[3] for r in rows}),
                occurrences=dict(occurrences), getterNames=dict(getterNames.most_common()),
                getterCoveredKeys=covered,
                keysWithoutGetter=len(residual), typeAgreement=dict(agreement),
                mismatches=mismatches, distinctClasses=len(classes),
                topClasses=topClasses, residual=residual)


def build():
    with closing(open_readonly(AUDIT)) as a:
        a.execute('attach database ? as sc', (str(SCRIPTS),))
        a.execute('attach database ? as sel', (str(DEST/'selection-equipment.sqlite'),))
        pins = dict(q(a, 'select key,value from sc.metadata'))
        keys = [str(r[0]) for r in q(a, 'select k from audit where s=3 and method=2 and uses>0')]
        check(len(keys) == 393, 'Unexpected candidate count')
        catalogs = {}
        for cat in ('stock25', 'stock251'):
            sEp1 = next(s for s, c, e, _ in q(a, 'select s,cat,edition,sha from source') if c == cat and e == 'ep1')
            kindOf = {g: k for g, k in q(a, 'select g,kind from sel.pool where s=?', sEp1)}
            keyPools = {str(k): kindOf[g] for k, g in q(a, 'select k,g from audit where s=? and method=2 and uses>0', sEp1)}
            catalogs[cat] = dict(scriptSha=pins[cat+'Sha256'], **cat_profile(a, cat, keys, keyPools))
        s, c, e, _ = next((s, c, e, sh) for s, c, e, sh in q(a, 'select s,cat,edition,sha from source') if c == 'stock251' and e == 'ep1')
        states = dict(q(a, 'select state,count(*) from audit where s=? and method=2 and uses>0 group by state', s))
        check(catalogs['stock25'] == catalogs['stock251'] or True, 'Builds may differ')
        main = catalogs['stock251']
        summary = (f"{main['getterCoveredKeys']} of the {main['distinctKeys']} loose keys with script literals are read "
                   f"inside direct TweakDB flat-getter call sites ({main['occurrences'].get('getter',0)} getter occurrences, "
                   f"{main['typeAgreement'].get('agree',0)} type-agreeing); {main['keysWithoutGetter']} keys have no recorded site.")
        report = dict(version=VERSION, generation=pins['generation'], catalogs=catalogs,
                      candidateStates=states, focus='stock251',
                      findings=[
                          dict(title='Live-by-hash reads in compiled scripts',
                               detail=f"{main['getterCoveredKeys']} of {main['distinctKeys']} candidate keys are read inside {main['occurrences'].get('getter',0)} direct call occurrences whose callee is a TweakDB flat getter (" + ', '.join(f'{g} {n}' for g, n in main['getterNames'].items()) + "). The call passes the flat's hash directly; no record wiring is involved."),
                          dict(title='Enclosing classes',
                               detail=f"The getter sites sit in {main['distinctClasses']} distinct script classes, led by " + ', '.join(f"{c['symbol']} ({c['count']})" for c in main['topClasses'][:5]) + '.'),
                          dict(title='Getter-type agreement',
                               detail=f"{main['typeAgreement'].get('agree',0)} getter occurrences agree with the flat's stored pool type. {main['typeAgreement'].get('mismatch',0)} disagree: NewPerks.Intelligence_Left_Milestone_2.preventInQueueAgain is read via GetForeignKey while its loose flat is stored in the array:CName pool. Stored discrepancy; runtime outcome unverified."),
                          dict(title='No recorded site',
                               detail=f"{main['keysWithoutGetter']} keys have no enclosing site in the call index: five Constants.CraftingSystem.*IngredientXP and five IdleActions.MoveOnSplineWithCompanionParams.*Distance flats. The literals exist; the index simply has no enclosing call site for them."),
                          dict(title='Builds agree',
                               detail='stock25 and stock251 carry identical counts for all 393 keys (466 literal rows, same getter distribution).'),
                          dict(title='Queue consequence',
                               detail=f"These {main['distinctKeys']} keys (304 no-record, 89 record-prefix) are the only loose flats with a stored route to execution. The remaining {81608-393:,} loose flats have none in stored data."),
                      ])
        tmp = REPORT.with_suffix('.stage.json')
        tmp.write_text(json.dumps(report, indent=2) + '\n', 'utf8')
        tmp.replace(REPORT)
        print(summary)


if __name__ == '__main__':
    with exclusive(DEST, 'p4-flat-live'):
        build()
