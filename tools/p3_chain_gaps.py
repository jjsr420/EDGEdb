"""Explain the incomplete baseMaterial links in the full stock render census."""
from collections import Counter, defaultdict
from contextlib import closing, ExitStack
from functools import lru_cache
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.p3_render import BASE, check_db, current, HOME, lookup_name, open_readonly, read_info_for, require

CATS = ('stock25', 'stock251')


def analyze(cat, source, mat, geometry, stocks):
    stock = stocks[cat]
    other = stocks[next(c for c in CATS if c != cat)]
    baseline = source['catalogs'][cat]
    snap = read_info_for(cat)
    require(snap == baseline['snapshot'], 'Wrong snapshot')
    for database in (mat, geometry):
        check_db(database, cat, snap, source['generation'])
    external = defaultdict(set)
    files = defaultdict(list)
    for key, sid, ordinal, root, bid in mat.execute(
        'SELECT k,sid,ordinal,root,bid FROM file WHERE catalog=? ORDER BY sid,ordinal', (cat,)
    ):
        files[bid].append((key, sid, ordinal, root))
        if root in ('CMaterialInstance', 'CMaterialTemplate'):
            external[key].add((bid, 0))
    templates = {(b, j) for b, j in geometry.execute(
        "SELECT bid,obj FROM objects WHERE kind='CMaterialTemplate'"
    ) if b in files}

    # Replay the original traversal, preserving branch unions and its depth cap.
    def resolve(bid, target, embedded, depth):
        candidates = [(bid, embedded)] if embedded is not None else external.get(target, ())
        results = set()
        for b, j in candidates:
            results.update(follow(b, j, depth))
        return results

    @lru_cache(maxsize=65536)
    def follow(bid, owner, depth):
        if (bid, owner) in templates:
            return {(bid, owner)}
        if depth > 16:
            return {(-2, -2)}
        results = set()
        for target, embedded in mat.execute(
            "SELECT target,embedded FROM flow WHERE bid=? AND owner=? AND field='baseMaterial'", (bid, owner)
        ):
            results.update(resolve(bid, target, embedded, depth + 1))
        return results or {(-1, -1)}

    totals = Counter()
    gaps = defaultdict(list)
    for b, j, target, embedded, at in mat.execute(
        "SELECT bid,owner,target,embedded,at FROM flow WHERE field='baseMaterial'"
    ):
        if b not in files:
            continue
        weight = len(files[b])
        totals['baseEdges'] += weight
        ends = resolve(b, target, embedded, 0)
        if not ends or any(bid < 0 for bid, _ in ends):
            totals['incompleteChains'] += weight
            if embedded is not None or target in external:
                totals['downstreamFailure'] += weight
            else:
                totals['missingDirectParent'] += weight
                gaps[target].append((b, j, at))
        elif len(ends) == 1:
            totals['oneTemplateLayout'] += weight
        else:
            totals['severalTemplateLayouts'] += weight
    for key in ('baseEdges', 'incompleteChains', 'oneTemplateLayout', 'severalTemplateLayouts'):
        require(totals[key] == baseline['counts'].get(key, 0), 'Render count mismatch for ' + key)
        totals.setdefault(key, 0)
    require(totals['missingDirectParent'] == totals['incompleteChains'], 'New downstream failure')
    totals.setdefault('downstreamFailure', 0)
    totals['distinctTargets'] = len(gaps)
    # Check exact identity in both catalogs before considering spelling coincidences.
    def names(db, key):
        return sorted({r[0] for r in db.execute('SELECT name FROM names WHERE k=?', (key,))})
    def providers(db, key):
        return db.execute('SELECT count(*) FROM providers WHERE k=?', (key,)).fetchone()[0]

    candidates = defaultdict(dict)
    for k, path in stock.execute('SELECT k,name FROM names'):
        if k in external:
            candidates[path.rsplit('\\', 1)[-1].casefold()][k] = path
    roots = Counter()
    reasons = Counter()
    targets = []
    affected = set()
    for key, rows in gaps.items():
        paths = names(stock, key)
        other_paths = names(other, key)
        local = providers(stock, key)
        remote = providers(other, key)
        require(not local, 'A missing material has a provider of another type')
        choices = {}
        for path in paths:
            choices.update(candidates.get(path.rsplit('\\', 1)[-1].casefold(), {}))
        category = ('unnamed' if not paths else 'levelKit' if paths[0].startswith('test\\level_design\\ld_kit\\')
                    else 'namedOther')
        example = None
        count = 0
        slots = Counter()
        for b, j, at in rows:
            labels = sorted({r[0] for r in mat.execute(
                'SELECT name FROM material WHERE bid=? AND owner=?', (b, j)
            ) if r[0]})
            for src, sid, ordinal, root in files[b]:
                roots[root] += 1
                totals['packedFields' if j < 0 else 'chunkFields'] += 1
                count += 1
                affected.add((sid, ordinal))
                slots.update(labels)
                if example is None:
                    example = dict(key=src, name=lookup_name(stock, src), sid=sid, ordinal=ordinal,
                                   root=root, owner=j, offset=at, labels=labels)
        totals['namedTargets' if paths else 'unnamedTargets'] += 1
        totals['namedFields' if paths else 'unnamedFields'] += count
        totals['otherCatalogProviders'] += bool(remote)
        totals['namesOnlyInOtherCatalog'] += bool(other_paths and not paths)
        totals['sameFilenameTargets'] += bool(choices)
        totals['sameFilenameFields'] += count if choices else 0
        totals['levelKitTargets'] += int(category == 'levelKit')
        reasons[category] += count
        targets.append(dict(key=key, names=paths, category=category, fields=count, slots=slots, example=example,
                            providers=local, otherProviders=remote, otherNames=other_paths if other_paths != paths else [],
                            sameFilename=[dict(key=k, name=v) for k, v in sorted(choices.items())]))
    totals['affectedFiles'] = len(affected)
    totals['levelKitFields'] = reasons['levelKit']
    require(sum(roots.values()) == sum(reasons.values()) == totals['incompleteChains'], 'Lost field')
    print(cat, totals, reasons, roots, flush=True)
    return dict(snapshot=snap, counts=totals, categories=reasons, roots=roots,
                targets=sorted(targets, key=lambda x: (-x['fields'], x['key'])))


def main():
    baseline = json.loads((ROOT / 'planning/render-evidence.json').read_text('utf8'))
    generation = baseline['generation']
    require(json.loads((BASE / 'current.json').read_text('utf8'))['generation'] == generation, 'Stale generation')
    with ExitStack() as stack:
        def read(path):
            return stack.enter_context(closing(open_readonly(path)))
        mat = read(BASE / 'materials.sqlite')
        geometry = read(BASE / 'geometry.sqlite')
        stocks = {cat: read(current(HOME, cat)) for cat in CATS}
        result = {cat: analyze(cat, baseline, mat, geometry, stocks) for cat in CATS}
    require(all(read_info_for(c) == result[c]['snapshot'] for c in CATS), 'Catalog changed')
    shared = [{v['key']: v['fields'] for v in result[c]['targets']} for c in CATS]
    report = dict(generation=generation, version='chain-gaps-1', catalogs=result,
                  identicalTargetCounts=shared[0] == shared[1],
                  limits='Only exact IDs establish providers. Equal filenames at other paths are review leads. '
                         'A negative owner denotes a packed material and the offset is buffer-local.')
    (ROOT / 'planning/chain-gaps.json').write_text(json.dumps(report, indent=2) + '\n', 'utf8')


if __name__ == '__main__':
    main()
