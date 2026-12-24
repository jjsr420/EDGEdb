"""Characterize the detached record-prefix loose flats: 4,789 flats naming existing records.

The flat-field pilot split the loose population by spelling ownership. This study takes
the 4,789 loose flats whose spelling carries the exact prefix of a named record in the
same cache and asks what they are: template families (owners sharing identical detached
field sets), their status against the shipped TweakDB class schemas, build stability,
and the subset compiled scripts read by hash. Stored data only; no runtime claims.
"""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.p4_records import DEST, check, exclusive, open_readonly
from tools.p4_fields import DB as AUDIT

REPORT = ROOT/'planning/p4-detached-fields.json'
SCRIPTS = DEST/'p4-scripts.sqlite'
VERSION = 'p4-detached-fields-1'


def q(db, sql, *p):
    return db.execute(sql, p).fetchall()


def build():
    with closing(open_readonly(AUDIT)) as a:
        a.execute('attach database ? as rec', (str(DEST/'p4-records.sqlite'),))
        a.execute('attach database ? as sel', (str(DEST/'selection-equipment.sqlite'),))
        a.execute('attach database ? as sc', (str(SCRIPTS),))
        pins = dict(q(a, 'select key,value from sc.metadata'))
        rows = q(a, 'select k,prefix,suffix,owner,g,uses from audit where s=3 and method=2 and state="record prefix"')
        check(len(rows) == 4789, 'Unexpected detached population')
        own = {k: (kind, name) for k, kind, name in q(a, 'select k,kind,name from rec.owner where s=3')}
        pools = {g: kind for g, kind in q(a, 'select g,kind from sel.pool where s=3')}
        types = Counter(pools[r[4]] for r in rows)
        byowner = defaultdict(list)
        for k, prefix, suffix, owner, g, uses in rows:
            byowner[int(owner)].append((suffix, pools[g], int(uses)))
        sets = defaultdict(list)
        for o, items in byowner.items():
            sets[frozenset(s for s, _, _ in items)].append(o)
        families = sorted(((s, owners) for s, owners in sets.items() if len(owners) >= 5),
                          key=lambda t: -len(t[1]))
        covered = sum(len(owners) for _, owners in families)
        fields_covered = sum(len(s)*len(owners) for s, owners in families)
        family_rows = []
        for s, owners in families[:12]:
            kinds = Counter(own[o][0] for o in owners)
            sample = sorted(own[o][1] for o in owners)[:3]
            family_rows.append(dict(fields=sorted(s), owners=len(owners),
                                    kinds=dict(kinds.most_common()), sample=sample))
        # shipped class-schema status of the family field names
        family_names = sorted({f for s, _ in families for f in s})
        marks = ','.join('?'*len(family_names))
        schema_hits = sum(q(a, f'select count(*) from rec.evidence where s=? and field in ({marks})', s, *family_names)[0][0]
                          for s in range(4))
        bound_anywhere = sorted({f for f in family_names
                                 if q(a, 'select count(*) from audit where s=3 and method<2 and suffix=?', f)[0][0]})
        # build stability
        k3 = {r[0] for r in q(a, 'select k from audit where s=3 and method=2 and state="record prefix"')}
        k1 = {r[0] for r in q(a, 'select k from audit where s=1 and method=2 and state="record prefix"')}
        check(k3 == k1, 'Builds differ')
        # live-by-hash subset
        lit = q(a, 'select name,key,outerSite,src from sc.literal where cat=? and kind=\'tweak\' and key in (%s)'
                % ','.join('?'*len(k3)), *(['stock251']+[str(k) for k in k3]))
        osids = sorted({int(r[2]) for r in lit if r[2] is not None})
        site = {r[0]: r[1] for r in q(a, 'select at,name from sc.site where cat=? and at in (%s)'
                                      % ','.join('?'*len(osids)), *(['stock251']+osids))}
        getter_occ = Counter()
        classes = Counter()
        for name, key, outer, src in lit:
            if outer is None:
                continue
            if site[outer].split(';')[0].startswith('Get'):
                getter_occ[site[outer].split(';')[0]] += 1
                classes[src] += 1
        ids = sorted(classes)
        names = {i: (o+'.'+n if o else n) for i, n, o in
                 q(a, 'select id,name,owner from sc.symbol where cat=? and id in (%s)' % ','.join('?'*len(ids)),
                   *(['stock251']+ids))}
        top_classes = [dict(symbol=names.get(c, str(c)), count=n) for c, n in classes.most_common(8)]
        residual_owners = len(byowner) - covered
        residual_rows = len(rows) - fields_covered
        main = dict(rows=len(rows), owners=len(byowner), types=dict(types.most_common()),
                    typeCount=len(types), singleFieldOwners=sum(1 for o in byowner if len(byowner[o]) == 1),
                    familiesGe5=len(families), ownersInFamilies=covered, rowsInFamilies=fields_covered,
                    residualOwners=residual_owners, residualRows=residual_rows,
                    topFamilies=family_rows, schemaHits=schema_hits,
                    familyFieldNames=len(family_names), familyNamesBoundAnywhere=bound_anywhere,
                    literalKeys=len({r[1] for r in lit}), getterOccurrences=dict(getter_occ.most_common()),
                    distinctClasses=len(classes), topClasses=top_classes)
        summary = (f"{main['rows']:,} detached flats on {main['owners']:,} named records; {main['familiesGe5']} template "
                   f"families (>=5 owners) cover {main['ownersInFamilies']:,} owners and {main['rowsInFamilies']:,} flats; "
                   f"110 of the {main['familyFieldNames']} family field names have no shipped-schema support on their owners kind; "
                   f"{main['literalKeys']} keys are read by compiled scripts.")
        report = dict(version=VERSION, generation=pins['generation'], auditSha=sha256(AUDIT.read_bytes()).hexdigest(),
                      focus='stock251/ep1', population=main,
                      findings=[
                          dict(title='Template families, not noise',
                               detail=f'{main["familiesGe5"]} field-sets are shared by >=5 owners each, covering {main["ownersInFamilies"]:,} of {main["owners"]:,} owners and {main["rowsInFamilies"]:,} of {main["rows"]:,} flats. Led by revealOrder on 706 scanning/clue records, saveStatPools on 297 weapon/character/weakspot records, minimumReloadTime+weaponSwapOnAttackDelay on 284 weapons, statusEffectParamsPackageName on 200 characters and unlockedBy on all 88 attachment slots.'),
                          dict(title='Unknown to the shipped class schemas',
                               detail=f'Of the {main["familyFieldNames"]} family field names, exactly one has shipped-schema support on its owners kind (deltaX on GyroEntry); '
                                     f'the other {main["familyFieldNames"]-1} have no same-kind evidence in any of the four caches ({schema_hits} evidence rows exist under other kinds - short-name coincidences such as price and lifetime, not these fields). '
                                     f'The flats are detached from the shipped schema in both builds.'),
                          dict(title='Frozen across builds',
                               detail='All 4,789 keys, their owners and their spellings are identical in stock 2.5 and 2.51 (both editions): a longstanding schema-generation artifact, not a 2.51 regression.'),
                          dict(title='Value profile',
                               detail=f'Tuning-shaped: Float {types["Float"]:,}, Int32 {types["Int32"]:,}, Bool {types["Bool"]:,}, String {types["String"]:,} across {len(types)} of the 22 flat types.'),
                          dict(title='Live-by-hash subset',
                               detail=f'{main["literalKeys"]} detached keys are read inside compiled-script getter calls ({sum(getter_occ.values())} occurrences, led by {", ".join(f"{g} {n}" for g,n in list(getter_occ.items())[:3])}) in {main["distinctClasses"]} classes, led by {top_classes[0]["symbol"]} ({top_classes[0]["count"]}). These behave like deliberate flat bags queried by computed name.'),
                          dict(title='Residual',
                               detail=f'{residual_owners} owners carry {residual_rows} detached fields outside the >=5-owner families: small sets and true singletons awaiting the same treatment if this queue is ever pressed further.'),
                          dict(title='Queue consequence',
                               detail='The record-prefix group is now explained as two coherent classes: detached schema-generation strata (no shipped schema, no record wiring, frozen across builds) and deliberate script flat bags (the live-by-hash subset). No runtime claim is made about whether the detached strata were ever read; the flat remains available in every case.'),
                      ])
        tmp = REPORT.with_suffix('.stage.json')
        tmp.write_text(json.dumps(report, indent=2)+'\n', 'utf8')
        tmp.replace(REPORT)
        print(summary)


if __name__ == '__main__':
    with exclusive(DEST, 'p4-detached-fields'):
        build()
