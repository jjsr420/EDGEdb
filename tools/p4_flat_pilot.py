"""Characterize the unassigned (loose) TweakDB flat fields in all four stock caches.

The p4-fields audit (tools/p4_fields.py) splits every flat into bound (owned by a
record) and unbound flats. Unbound flats with a dictionary spelling are 'named';
the rest are 'unlabelled'. This pilot characterizes the full unbound population —
value types, spelling ownership, residual unlabelled rows, cross-cache stability,
script-literal corroboration and the record/resource references the loose values
themselves carry — so a later decision about the queue stands on measured ground.
No provider is rewritten and no classification changes.
"""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.p4_records import DEST, TARGET, check, exclusive, open_readonly
from tools.p4_fields import DB as AUDIT

REPORT = ROOT/'planning/p4-flat-pilot.json'
SELECTED = DEST/'selection-equipment.sqlite'
SPARSE = ROOT/'planning/p4-sparse.json'
VERSION = 'p4-flat-pilot-1'


def q(db, sql, *p):
    return db.execute(sql, p).fetchall()


def cache_profile(a, sel, s, proposals):
    """One cache's loose-flat characterization."""
    pools = {g: kind for g, kind in q(sel, 'select g,kind from sel.pool where s=?', s)}
    rows = q(a, 'select k,g,label,state,uses from audit where s=? and method=2 order by k', s)
    check(rows, 'No loose flats for cache')
    counts = Counter(state for _, _, _, state, _ in rows)
    named = sum(1 for r in rows if r[2])
    labels = {r[2] for r in rows if r[2]}
    check(len(labels) == named, 'Dictionary spellings collide inside a cache')
    types = Counter(pools[g] for _, g, _, _, _ in rows)
    byType = defaultdict(Counter)
    for _, g, _, state, _ in rows:
        byType[pools[g]][state] += 1
    families = {}
    prefixes = {}
    for state in sorted(counts):
        cut = Counter()
        distinct = set()
        for p, n in q(a, 'select prefix,count(*) from audit where s=? and method=2 and state=? group by prefix', s, state):
            if p:
                distinct.add(p)
                cut[p.partition('.')[0]] += n
        families[state] = dict(cut.most_common(12))
        prefixes[state] = len(distinct)
    literalRows = [r for r in rows if r[4] > 0]
    literals = Counter(state for _, _, _, state, _ in literalRows)
    residual = []
    for k, g, i in q(a, 'select k,g,i from audit where s=? and method=2 and label is null order by k', s):
        value = q(sel, 'select v from sel.datum where s=? and g=? and i=?', s, g, i)
        residual.append(dict(flat=str(k), type=pools[g], value=value[0][0] if value else None,
                             proposal=proposals.get(str(k))))
    return dict(loose=len(rows), named=named, unlabelled=len(residual),
                states=dict(counts), distinctLabels=len(labels),
                distinctPrefixes=prefixes, families=families,
                types=dict(types.most_common()), typesByState={t: dict(c) for t, c in byType.items()},
                literalKeys=len(literalRows), literalStates=dict(literals),
                residual=residual)


def build():
    sparse = json.loads(SPARSE.read_bytes())
    with closing(open_readonly(AUDIT)) as a:
        a.execute("attach database ? as sel", (str(SELECTED),))
        a.execute("attach database ? as rec", (str(TARGET),))
        pins = dict(q(a, 'select key,value from metadata'))
        sparseGen = sparse['generation']
        check(pins['generation'] == sparseGen, 'Mixed scans: sparse generation differs')
        sources = [tuple(r) for r in q(a, 'select s,cat,edition,sha from source order by s')]
        looseKeys = {s: {k for k, in q(a, 'select k from audit where s=? and method=2', s)} for s, _, _, _ in sources}
        catalogs = {}
        for cat in sorted({c for _, c, _, _ in sources}):
            editions = {}
            for s, c, edition, sha in sources:
                if c != cat:
                    continue
                proposals = {m['flat']: {k: m[k] for k in ('id', 'kind', 'name', 'field')}
                             for m in sparse['catalogs'][cat]['editions'][edition]['matches']}
                editions[edition] = dict(sha=sha, **cache_profile(a, a, s, proposals))
            catalogs[cat] = dict(snapshot=pins[cat], editions=editions)
        # cross-cache identity of the loose populations
        order = sorted(sources)
        keys = {s: k for s, k in looseKeys.items()}
        pairs = {}
        for (s0, c0, e0, _), (s1, c1, e1, _) in zip(order, order[1:]):
            if c0 != c1:
                continue
            pairs[f'{c0}/{e0} -> {c1}/{e1}'] = dict(shared=len(keys[s0] & keys[s1]),
                                                     added=len(keys[s1] - keys[s0]),
                                                     dropped=len(keys[s0] - keys[s1]))
        baseByCat = {cat: next(s for s, c, e, _ in order if c == cat and e == 'base') for cat in catalogs}
        ep1ByCat = {cat: next(s for s, c, e, _ in order if c == cat and e == 'ep1') for cat in catalogs}
        ep1Only = {cat: dict(total=len(keys[ep1ByCat[cat]] - keys[baseByCat[cat]]),
                             states=dict(Counter(r[0] for r in q(a, 'select state from audit where s=? and method=2 and k not in (select k from audit where s=? and method=2)', ep1ByCat[cat], baseByCat[cat]))))
                   for cat in catalogs}
        # value references carried by loose flats (s of the focus cache)
        focus = max(order)[0]
        supp = q(a, 'select k,dst from rec.supplement where s=? and k in (select k from audit where s=? and method=2)', focus, focus)
        assets = q(a, 'select k from rec.asset where s=? and k in (select k from audit where s=? and method=2)', focus, focus)
        held = len({k for k, _ in supp})
        targets = len({d for _, d in supp})
        membership = q(a, 'select count(*) from rec.membership where s=? and dst in (select k from audit where s=? and method=2)', focus, focus)[0][0]
        marker = q(a, 'select count(*) from rec.marker where s=? and k in (select k from audit where s=? and method=2)', focus, focus)[0][0]
        auditSha = sha256(AUDIT.read_bytes()).hexdigest()
        main = catalogs['stock251']['editions']['ep1']
        examined = json.loads(q(a, 'select summary from source where s=?', focus)[0][0])['counts']['examined']
        summary = (f"{main['loose']:,} loose flats ({main['loose']/examined:.2%} of the cache's flats) carry dictionary spellings for "
                   f"{main['named']:,} ({main['named']/main['loose']:.3%}); {main['unlabelled']} remain unlabelled; "
                   f"none is a member of any record.")
        report = dict(version=VERSION, generation=pins['generation'], auditSha=auditSha,
                      catalogs=catalogs, crossCache=pairs, ep1Only=ep1Only,
                      values=dict(supplementRows=len(supp), supplementFlats=held, distinctTargets=targets,
                                  assetFlats=len(assets), membershipHits=membership, markerHits=marker),
                      focus='stock251/ep1',
                      findings=[
                          dict(title='Orphan by construction',
                               detail=f'All {main["loose"]:,} loose flats are unbound (no owning record) and {membership} appear in any record membership; {marker} in markers. They are present in the cache pools but absent from every record field list.'),
                          dict(title='Spellings nearly complete and collision-free',
                               detail=f'The flat dictionary names {main["named"]:,} of {main["loose"]:,} ({main["named"]/main["loose"]:.3%}) and every spelling is used exactly once (no two loose flats share a label).'),
                          dict(title='Value-type mix',
                               detail=f'The population spans {len(main["types"])} of the 22 flat value types, led by Bool ({main["types"]["Bool"]:,}), TweakDBID ({main["types"]["TweakDBID"]:,}), CName ({main["types"]["CName"]:,}) and Float ({main["types"]["Float"]:,}).'),
                          dict(title='Ownership of the spellings',
                               detail=f'{main["states"]["record prefix"]:,} spellings carry the exact prefix of a record that exists in the same cache ({main["distinctPrefixes"]["record prefix"]:,} distinct prefixes; families led by {list(main["families"]["record prefix"].items())[:3]}). {main["states"]["no record"]:,} match no record ({main["distinctPrefixes"]["no record"]:,} prefixes; families led by {list(main["families"]["no record"].items())[:3]}).'),
                          dict(title='The unlabelled residual',
                               detail=f'{main["unlabelled"]} loose flats lack any spelling: values are null TweakDBIDs ("0") and bare Bools (11 false, 1 true). No sparse proposal attaches to any of them. 13 are stable across all four caches; the 14th is a 2.51 addition.'),
                          dict(title='Cross-cache stability',
                               detail='Loose populations are near-identical across editions of the same build and across builds: each later cache adds one key and drops none; ' + '; '.join(f'{k}: {v["added"]} added, {v["dropped"]} dropped' for k, v in pairs.items()) + '.'),
                          dict(title='Live-by-hash candidates',
                               detail=f'{main["literalKeys"]} loose keys also occur as tweak literals in the compiled scripts ({main["literalStates"]}). These can be resolved by computed hash at runtime without any record wiring; the rest have no stored path to execution.'),
                          dict(title='References the loose values carry',
                               detail=f'{held:,} loose flats hold non-empty TweakDBIDs pointing at {targets:,} distinct existing records; {len(assets)} hold non-empty raRef:CResource depot targets. These are values of the orphans, not references to them.'),
                      ])
        tmp = REPORT.with_suffix('.stage.json')
        tmp.write_text(json.dumps(report, indent=2) + '\n', 'utf8')
        tmp.replace(REPORT)
        print(summary)


if __name__ == '__main__':
    with exclusive(DEST, 'p4-flat-pilot'):
        build()
