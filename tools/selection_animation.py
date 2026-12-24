"""Whole-catalog animation competition and explicit authored selection constraints."""
from collections import Counter, defaultdict
from contextlib import closing, ExitStack
from hashlib import sha256
from pathlib import Path
import json, re, struct, sys, time, zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.animation_analysis import BASE, CATS, VERSION_ID, Reader, HOME, current, assumptions, compact, open_readonly, require, save, pack, unpack
from tools.index_packages import inputs, verified, first_block, package_slots, payload, stamp
from tools.impact_components import scalars
from edgedb.hud import stylesheet

VERSION = 'selection-animation-1'
CACHE = BASE / (VERSION + '.zlib')
SLOT = re.compile(r'^animations\.(gameplay|cinematics)\[(\d+)\]\.(priority|variableNames|animSet)$')


def package_rows(data, meta):
    """Decode explicit fields only. Missing priorities and empty lists stay distinct."""
    variables = []
    records = {}
    for obj, field, typ, at, size in meta['descriptors']:
        if not field.startswith('animations.'):
            continue
        m = SLOT.match(field)
        if not m:
            continue
        channel, slot, label = m.groups()
        key = (obj, channel, int(slot))
        # target, priority, variables, set offset, priority offset, variable offset
        row = records.setdefault(key, [None, None, None, None, None, None])
        if label == 'priority':
            require(typ == 'Uint8' and size == 1, 'Priority layout changed')
            row[1], row[4] = data[at], at
        if label == 'variableNames':
            n = struct.unpack_from('<I', data, at)[0]
            require(typ == 'array:CName' and size == 4 + 2*n, 'Variable width changed')
            row[2], row[5] = [], at
            variables.extend((key, field, 'CName', at + 4 + 2*i, 2) for i in range(n))
    for key, _, value, _ in scalars(data, variables):
        records[key][2].append(value)
    for ref in meta['references']:
        if 'animAnimSet' not in ref['type']:
            continue
        target = meta['imports'][ref['import']]['target']
        if ref['field'] == 'animations':
            records[ref['index'], 'direct', 0] = [target, None, None, ref['offset'], None, None]
            continue
        m = SLOT.match(ref['field'])
        require(m and m[3] == 'animSet', 'Unexpected set field')
        row = records[ref['index'], m[1], int(m[2])]
        require(row[0] is None, 'Duplicate slot')
        row[0], row[3] = target, ref['offset']
    return records


def packages():
    start = time.monotonic()
    snapshots, sources, rows = inputs()
    seen = set()
    total = 0
    sequences = {}
    groups = []
    with closing(open_readonly(BASE / 'packages.sqlite')) as p:
        for (cat, sid), (path, src) in sources.items():
            pending = [r for r in rows if (r['catalog'], r['sid']) == (cat, sid) and r['result'] not in seen]
            if not pending:
                continue
            archive = verified(path, src['header'], src['idx'], src['total'], tuple(json.loads(src['stamp'])))
            with path.open('rb') as stream:
                for owner in pending:
                    result = owner['result']
                    if result in seen:
                        continue
                    seen.add(result)
                    slots = None
                    for pid, chunk, digest, blob in p.execute('SELECT id,chunk,sha,payload FROM packages WHERE result=?', (result,)):
                        total += 1
                        raw = zlib.decompress(blob)
                        if b'animAnimSet' not in raw and b'animations.gameplay[' not in raw and b'animations.cinematics[' not in raw:
                            continue
                        if slots is None:
                            block = first_block(stream, archive, owner)
                            require(sha256(block).hexdigest() == owner['sha'], 'Changed owner')
                            slots = {item['chunk']: item for item in package_slots(block)}
                        data = payload(stream, archive, owner, slots[chunk])
                        require(sha256(data).hexdigest() == digest, 'Changed package')
                        meta = json.loads(raw)
                        by_component = defaultdict(list)
                        for (obj, kind, index), row in package_rows(data, meta).items():
                            by_component[obj, kind].append([index, *row])
                        for (obj, kind), items in by_component.items():
                            desc = meta['objects'][obj]
                            sequence = compact([v[:4] for v in sorted(items)])
                            seq = sequences.setdefault(sequence, len(sequences))
                            groups.append([pid, obj, desc['type'], desc['name'], kind, seq, [v[4:] for v in sorted(items)]])
                    if len(seen) % 5000 == 0:
                        print(len(seen), 'owners', total, 'packages', len(groups), 'groups', round(time.monotonic()-start), flush=True)
            require(stamp(path) == json.loads(src['stamp']), 'Stock changed')
        require(p.execute('SELECT count(*) FROM packages').fetchone()[0] == total, 'Incomplete package pass')
        result = dict(version=VERSION, snapshots=snapshots, scanned=total,
                      sequences=[json.loads(v) for v in sequences], groups=groups)
        print(total, len(groups), len(sequences), flush=True)
        save(CACHE, pack(result))


if __name__ == '__main__' and sys.argv[1:] == ['--packages']:
    packages()
    sys.exit()

from edgedb.structures import Objects, _imports
WORK = BASE / (VERSION + '-work.zlib')
WPATH = re.compile(r'^finalAnimsets\[(\d+)\]\.animations\.(gameplay|cinematics)\[(\d+)\](?:\.(.*))?$')


def workspot_rows(obj, imports, i):
    rigs = {}
    rows = {}
    for field, typ, at, _, kind, val, ref in obj.fields(i):
        if not field.startswith('finalAnimsets['):
            continue
        if field.endswith('].rig') and kind == 'import':
            rigs[int(field.split('[')[1].split(']')[0])] = imports[ref]['target']
        m = WPATH.match(field)
        if not m:
            continue
        group, channel, slot, prop = m.groups()
        row = rows.setdefault((int(group), channel, int(slot)), [None] * 6)
        if prop == 'animSet' and kind == 'import':
            row[0], row[3] = imports[ref]['target'], at
        if prop == 'priority':
            row[1], row[4] = int(val), at
        if prop == 'variableNames':
            row[2], row[5] = [], at
        if prop and prop.startswith('variableNames['):
            row[2].append(val)
    result = defaultdict(list)
    for (group, channel, slot), row in rows.items():
        result[group, channel, rigs.get(group)].append([slot, *row])
    return result


def scan_workspots(folder, readers, pkg):
    snapshots = pkg['snapshots']
    with closing(open_readonly(folder / 'index.sqlite')) as idx:
        roots = {r['sha']: r['root'] for r in idx.execute(
            "SELECT sha,root FROM records WHERE root IN ('workWorkspotResource','animAnimGraph','AIbehaviorResource')")}
        catalog = {}
        for cat, reader in readers.items():
            counts = Counter()
            work = []
            vars_ = {v for seq in pkg['sequences'] for row in seq for v in row[3] or ()}
            sources = defaultdict(list)
            for row in reader.db.execute("SELECT sha,sid,ordinal,k FROM inspections WHERE status='decoded' ORDER BY sid,ordinal"):
                if row['sha'] in roots:
                    counts[roots[row['sha']]] += 1
                    sources[row['sha']].append(dict(key=row['k'], sid=row['sid'], ordinal=row['ordinal'], sha=row['sha']))
            for sha, owners in sources.items():
                if roots[sha] != 'workWorkspotResource':
                    continue
                obj = Objects(folder, idx, dict(sha=sha))
                for src in owners:
                    imports = _imports(reader, src['key'], src)
                    for i, o in enumerate(obj.objects):
                        if o[0] != 'workWorkspotTree':
                            continue
                        for (group, channel, rig), rows in workspot_rows(obj, imports, i).items():
                            work.append(dict(**src, chunk=i, group=group, channel=channel, rig=rig, rows=sorted(rows)))
                            vars_.update(v for row in rows for v in row[3] or ())
            matches = defaultdict(list)
            for sha, owners in sources.items():
                if roots[sha] == 'workWorkspotResource':
                    continue
                obj = Objects(folder, idx, dict(sha=sha))
                for i, o in enumerate(obj.objects):
                    for field, typ, at, _, mode, val, ref in obj.fields(i):
                        if mode != 'scalar' or val not in vars_:
                            continue
                        condition = o[0] == 'animAnimStateTransitionCondition_WrapperValue' and field == 'wrapperName'
                        wrapper = o[0] == 'animAnimNode_WrapperValue' and field.startswith('wrapperNames[')
                        if condition or wrapper or val == 'OdaCybMalfunctionWrapper':
                            props = {f[0]: f[5] for f in obj.fields(i)} if condition else {}
                            for src in owners:
                                matches[val].append(dict(**src, chunk=i, offset=at, owner=o[0], field=field,
                                    role='transition' if condition else 'value' if wrapper else 'nameOnly',
                                    checkIfWrapperIsSet=props.get('checkIfWrapperIsSet')))
            catalog[cat] = dict(counts=counts, work=work, matches=matches)
            print(cat, counts, len(work), len(matches), len(matches['OdaCybMalfunctionWrapper']), flush=True)
        save(WORK, pack(dict(version=VERSION, snapshots=snapshots, generation=folder.name, catalogs=catalog)))


if __name__ == '__main__' and sys.argv[1:] == ['--work']:
    with ExitStack() as stack:
        readers = {cat: stack.enter_context(Reader(current(HOME, cat))) for cat in CATS}
        scan_workspots(assumptions(readers)[0], readers, unpack(CACHE.read_bytes()))
    sys.exit()


from itertools import combinations
from functools import lru_cache

ODA = 'depot:11505026079987676870'
ODA_RIG = 'depot:14264052059588999261'
ODA_WRAPPER = 'OdaCybMalfunctionWrapper'


def ordered_pair(a, b):
    """Compare stored order only when priorities are explicit and conditions identical."""
    if a[3] != b[3]:
        return 'differentVariables'
    if a[2] is None or b[2] is None:
        return 'omitted'
    if a[2] == b[2]:
        return 'equal'
    return 'higherFirst' if a[2] > b[2] else 'higherLast'


def inventory(index, cat, reader):
    stock = index['catalogs'][cat]
    sets = {}
    group = defaultdict(set)
    totals = Counter()
    labels = set()
    rigs = {}
    for key, providers in stock['sets'].items():
        rows = []
        for copy in providers:
            records = index['shapes'][copy['sha']][0]
            names = tuple(rec[0] for rec in records)
            rows.append((copy.get('rig'), names))
            totals['animationEntries'] += len(records)
            totals['animationSets'] += 1
            totals['repeatedEntryNames'] += len(names) - len(set(names))
            totals['emptySets'] += not names
        # Identity of membership, not of animation bytes, is the only requirement.
        require(len(set(rows)) == 1, 'Provider-dependent membership, keep alternatives separate')
        rig, names = rows[0]
        if rig:
            rigs[rig] = reader.name(rig)
        require(rig or not names, 'Unrigged populated set')
        sets[key] = dict(key=key, name=reader.name(key), rig=rig, providers=providers, entries=len(names),
                         rigResolved=rig in stock['rigs'])
        totals['distinctSetIds'] += 1
        totals['multiProviderIds'] += len(providers) > 1
        totals['multiLayoutIds'] += len({p['sha'] for p in providers}) > 1
        for name in names:
            labels.add(name)
            group[rig, name].add(key)
    totals['animationNames'] = len(labels)
    totals['rigNameGroups'] = len(group)
    totals['competingGroups'] = sum(len(v) > 1 for v in group.values())
    totals['maxAlternatives'] = max(map(len, group.values()))
    totals['singleSetGroups'] = len(group) - totals['competingGroups']
    totals['unresolvedRigGroups'] = sum(rig not in stock['rigs'] for rig, name in group)
    return totals, sets, rigs, group


def scopes(cat, pkg, db, context, reader, counts, components=None):
    """Group identical authored lists. A physical component or workspot remains its own scope."""
    origins = defaultdict(list)
    for row in db.execute('''SELECT id,chunk,buffer,appearance,k,sid,ordinal
            FROM owners JOIN packages USING(result) WHERE catalog=? ORDER BY sid,ordinal,chunk''', (cat,)):
        pid, chunk, buffer, appearance, key, sid, ordinal = row
        origins[pid].append(dict(key=key, sid=sid, ordinal=ordinal, chunk=chunk, buffer=buffer, appearance=appearance))
        counts['physicalPackages'] += 1
    profiles = []
    mapped = {}
    links = []
    def add(kind, channel, rig, rows, src, offsets):
        token = (kind, channel, rig, compact(rows))
        if token not in mapped:
            mapped[token] = len(profiles)
            profiles.append(dict(profile=len(profiles), source=kind, channel=channel, rig=rig, rows=rows,
                                 example=dict(**src, name=reader.name(src['key']), offsets=offsets), copies=0))
        number = mapped[token]
        profiles[number]['copies'] += 1
        return number
    @lru_cache(None)
    def local_rig(pid, obj):
        if components is None:
            return {}
        row = components.execute('SELECT rig,rigAt FROM component WHERE pid=? AND obj=?', (pid,obj)).fetchone()
        if row and row[0]:
            return dict(rig=row[0], rigAt=row[1], rigSource='direct', rigComponent=obj)
        names = list(components.execute("SELECT bind,at FROM binding WHERE pid=? AND owner=? AND field='controlBinding'", (pid,obj)))
        if len(names) == 1 and names[0][0]:
            targets = list(components.execute("SELECT obj,rig,rigAt FROM component WHERE pid=? AND name=?", (pid,names[0][0])))
            if len(targets) == 1 and targets[0][1]:
                return dict(rig=targets[0][1], rigAt=targets[0][2], rigSource='localControl',
                            rigComponent=targets[0][0], bindName=names[0][0], bindOffset=names[0][1])
            return dict(rigSource='ambiguous' if len(targets)>1 else 'noLocalRig', bindName=names[0][0])
        return dict(rigSource='noBinding')
    for pid, obj, owner, label, channel, seq, offsets in pkg['groups']:
        for origin in origins.get(pid, ()):
            binding = local_rig(pid, obj)
            counts[binding.get('rigSource','unknown') + 'Lists'] += 1
            src = dict(**origin, component=obj, componentName=label, componentType=owner, package=pid, **binding)
            idx = add('package', channel, binding.get('rig'), pkg['sequences'][seq], src, offsets)
            if any(v[1] == ODA for v in pkg['sequences'][seq]):
                src['offsets'] = offsets
            links.append([idx, src])
    for row in context['work']:
        src = {k: row[k] for k in ('key','sid','ordinal','chunk','group')}
        idx = add('workspot', row['channel'], row['rig'], [v[:4] for v in row['rows']], src, [v[4:] for v in row['rows']])
        links.append([idx, dict(**src, offsets=[v[4:] for v in row['rows']])])
    return profiles, links


def selection(profiles, sets, groups, totals):
    competitors = defaultdict(set)
    for (rig, name), keys in groups.items():
        if len(keys) > 1:
            for key in keys:
                competitors[key].add(name)
    priors = defaultdict(lambda: defaultdict(set))
    pairs = defaultdict(list)
    choices = defaultdict(set)
    distribution = defaultdict(Counter)
    variables = defaultdict(set)
    by_set = defaultdict(list)
    examples = {}
    witnesses = defaultdict(set)
    for profile in profiles:
        n, origin, channel = profile['copies'], profile['source'], profile['channel']
        pid = profile['profile']
        rows = profile['rows']
        bucket = origin + ' ' + channel
        distribution[bucket]['lists'] += n
        options = []
        for row in rows:
            slot, key, priority, vars_ = row
            distribution[bucket]['assignments'] += n
            distribution[bucket]['omittedPriority' if priority is None else 'explicitPriority'] += n
            distribution[bucket]['variableLists'] += n * bool(vars_)
            if key is None:
                distribution[bucket]['noImport'] += n
                continue
            by_set[key].append(pid)
            if key not in sets:
                distribution[bucket]['noSetProvider'] += n
                continue
            if profile['rig'] and profile['rig'] != sets[key]['rig']:
                distribution[bucket]['differentRig'] += n
                continue
            if not profile['rig']:
                distribution[bucket]['noHostRig'] += n
                continue
            distribution[bucket]['matchingSet'] += n
            if vars_:
                for v in vars_:
                    variables[v].add(pid)
            if priority is not None:
                cond = None if vars_ is None else tuple(vars_)
                priors[key, cond, channel][origin].add(priority)
                examples.setdefault((key, cond, channel, origin, priority), pid)
            if key in competitors:
                options.append(row)
        for a, b in combinations(options, 2):
            if a[1] == b[1]:
                continue
            rig = sets[a[1]]['rig']
            if not rig or rig != sets[b[1]]['rig']:
                continue
            shared = competitors[a[1]] & competitors[b[1]]
            if not shared:
                continue
            test = ordered_pair(a, b)
            distribution[bucket][test] += n
            for name in shared:
                choices[rig, name].add(pid)
            examples.setdefault(('comparison', test), dict(profile=pid, first=a[0], second=b[0], name=min(shared)))
            if test in ('higherFirst', 'higherLast'):
                winners = (a[1], b[1]) if test == 'higherFirst' else (b[1], a[1])
                key = tuple(sorted(winners)), channel, None if a[3] is None else tuple(a[3])
                witnesses[key].add(winners)
                pairs[key].append([pid, a[0], b[0], winners[0]])
    totals['groupsInSameList'] = len(choices)
    totals['groupsOnlyAcrossLists'] = totals['competingGroups'] - len(choices)
    totals['orderingReversals'] = sum(len(v) > 1 for v in witnesses.values())
    totals['reversalsWithRepeatedSet'] = sum(any(len({row[3] for row in pairs[k] if row[0]==pid}) > 1
        for pid in {row[0] for row in pairs[k]}) for k, v in witnesses.items() if len(v)>1)
    totals['comparableSetPairs'] = len(witnesses)
    tests = []
    for (key, vars_, channel), kinds in priors.items():
        if 'workspot' not in kinds or 'package' not in kinds:
            continue
        a, b = kinds['package'], kinds['workspot']
        verdict = 'same' if a == b else 'overlap' if a & b else 'disjoint'
        tests.append(dict(key=key, channel=channel, variables=vars_, result=verdict,
                         package=sorted(a), workspot=sorted(b),
                         evidence={kind: [examples[key, vars_, channel, kind, p] for p in sorted(values)]
                                   for kind, values in kinds.items()}))
    totals['crossSourceTests'] = len(tests)
    totals['differingPriorities'] = sum(r['result'] != 'same' for r in tests)
    totals['disjointPriorities'] = sum(r['result'] == 'disjoint' for r in tests)
    for origin in ('package', 'workspot'):
        totals[origin + 'Assignments'] = sum(c['assignments'] for k, c in distribution.items() if k.startswith(origin))
        totals['explicit' + origin.capitalize() + 'Priorities'] = sum(c['explicitPriority'] for k, c in distribution.items() if k.startswith(origin))
    totals['assignmentVariables'] = len(variables)
    totals['setsInAssignments'] = len(set(sets) & set(by_set))
    for sim in ('higherFirst','higherLast','equal','omitted','differentVariables'):
        totals[sim] = sum(c[sim] for c in distribution.values())
    return dict(distribution=distribution, comparisons=tests, choices=[[r,n,sorted(ids)] for (r,n),ids in choices.items()],
                variables={v:sorted(s) for v,s in variables.items()},
                orderingExamples={k[1]:v for k,v in examples.items() if k[0]=='comparison'},
                reversals=[dict(sets=k[0], channel=k[1], variables=k[2], witnesses=pairs[k])
                           for k, wins in witnesses.items() if len(wins)>1])


def oda_study(cat, sets, groups, profiles, links, prior, reader, totals):
    authored = [d for d in prior['authored'] if any(s['target'] == ODA for b in d['bodies'] for s in b.get('sets', []))]
    names = sorted({g['animationName'] for d in authored for g in d['gates']})
    available = {n: sorted(groups.get((ODA_RIG, n), set())) for n in names}
    relevant = {k for keys in available.values() for k in keys} | {ODA}
    actors = []
    for idx, src in links:
        profile = profiles[idx]
        if profile['source'] != 'package' or not any(x[1] == ODA for x in profile['rows']):
            continue
        require(src.get('rig') == ODA_RIG, 'Oda rig changed')
        actors.append(dict(profile=idx, origin=dict(**src, name=reader.name(src['key'])),
                           entries=[x for x in profile['rows'] if x[1] in relevant]))
    positions = Counter()
    compiled = Counter()
    for gap in prior['unsupportedNavigationLinks']:
        require(gap['authored'] in {d['key'] for d in authored}, 'New non-Oda exception')
        positions[gap['name']] += 1
        per_position = set()
        for pair in gap['sameRigPairs']:
            row = prior['rows'][pair]
            require(row['set'] in available[row['animation']], 'Invalid Oda external match')
            per_position.add(row['set'])
        compiled.update(per_position)
    totals['odaPositions'] = sum(positions.values())
    totals['odaEntityLists'] = len(actors)
    totals['odaGateNames'] = len(names)
    totals['odaNamesInAuthoredSet'] = sum(ODA in keys for keys in available.values())
    totals['odaNamesWithAlternatives'] = sum(len(keys) > 1 for keys in available.values())
    return dict(actors=actors, assigned=ODA, rig=ODA_RIG, positions=positions, compiled=compiled, alternatives=available)


def hierarchy(cat, profiles, sets, rigs, reader, counts):
    from tools.p3_geometry import unpack as decode
    from tools.p3_contexts import check_db
    generation = json.loads((BASE / 'current.json').read_text('utf8'))['generation']
    definitions = defaultdict(set)
    with closing(open_readonly(BASE / 'materials.sqlite')) as materials, closing(open_readonly(BASE / 'geometry.sqlite')) as geometry:
        for db in (materials,geometry):
            check_db(db,cat,reader.info['snapshot'],generation)
        for key,bid in materials.execute("SELECT k,bid FROM file WHERE root='animRig' AND catalog=?", (cat,)):
            definitions[key].add(bid)
        @lru_cache(None)
        def shape(key):
            result=set()
            for b in definitions[key]:
                info = decode(geometry.execute("SELECT data FROM objects WHERE bid=? AND obj=0", (b,)).fetchone()[0])
                names=info['names']
                result.add(tuple((n, names[parent] if parent>=0 else None) for n,parent in zip(names,info['parents'])))
            return next(iter(result)) if len(result)==1 else None
        rows = Counter()
        for p in profiles:
            host=p['rig']
            if not host: continue
            if host not in rigs:rigs[host]=reader.name(host)
            for slot,k,*_ in p['rows']:
                if k in sets and sets[k]['rig']!=host:
                    rows[host,sets[k]['rig']]+=p['copies']
        out=[]
        for (host,source),n in rows.most_common():
            a,b=shape(host),shape(source)
            if not a or not b:
                mode='unknown'
            elif a==b:
                mode='ordered'
            elif len(set(x[0] for x in a))!=len(a) or len(set(x[0] for x in b))!=len(b):
                mode='repeatedName'
            elif set(b)<=set(a):
                mode='allEdges'
            else:
                mode='different'
            counts['rig_'+mode]+=n
            out.append(dict(host=host, source=source, state=mode, assignments=n, hostBones=len(a or ()),
                            sourceBones=len(b or ()), commonEdges=len(set(a or ())&set(b or ()))))
        counts['rigComparisons']=len(out)
        require(sum(rows.values())==counts['differentRig'],'Rig comparison incomplete')
        return out


def study(cat, reader, pkg, db, work, index, components, prior, baseline):
    counts, sets, rigs, groups = inventory(index, cat, reader)
    profile, links = scopes(cat, pkg, db, work, reader, counts, components)
    details = selection(profile, sets, groups, counts)
    oda = oda_study(cat, sets, groups, profile, links, prior, reader, counts)
    for key in ('animationEntries','animationSets','emptyAnimationSets'):
        require(counts['emptySets' if key == 'emptyAnimationSets' else key] == baseline[key], 'Set coverage '+key)
    require(details['distribution']['workspot gameplay']['assignments'] == prior['counts']['workspotAssignments'], 'Lost workspot')
    for key, n in [('workWorkspotResource','workspotFiles'), ('animAnimGraph','graphFiles'), ('AIbehaviorResource','behaviorFiles')]:
        require(work['counts'][key] == prior['counts'][n], 'Context coverage')
    checks = work['matches']
    for name, matches in checks.items():
        for row in matches:
            row['name'] = reader.name(row['key'])
    counts['transitionChecks'] = sum(row['role']=='transition' for v in checks.values() for row in v)
    counts['variablesInChecks'] = sum(any(row['role']=='transition' for row in checks.get(v, ())) for v in details['variables'])
    counts['variablesInGraphs'] = sum(any(row['role']=='value' for row in checks.get(v, ())) for v in details['variables'])
    counts['odaWrapperHits'] = len(checks.get(ODA_WRAPPER, []))
    counts['distinctPackagesScanned'] = pkg['scanned']
    counts['distinctLists'] = len(profile)
    counts['sourceLists'] = len(links)
    unknown = {}
    for item in profile:
        for _, key, *_ in item['rows']:
            if key and key not in sets and key not in unknown:
                unknown[key] = reader.name(key)
    counts['unresolvedSetIds'] = len(unknown)
    for role in ('noImport','noSetProvider','noHostRig','differentRig','matchingSet'):
        counts[role] = sum(bucket[role] for bucket in details['distribution'].values())
    require(sum(counts[k] for k in ('noImport','noSetProvider','noHostRig','differentRig','matchingSet')) ==
            counts['packageAssignments'] + counts['workspotAssignments'], 'Assignment reconciliation')
    trees=hierarchy(cat,profile,sets,rigs,reader,counts)
    print(cat, counts, flush=True)
    summary = dict(snapshot=reader.info['snapshot'], counts=counts, channels=details['distribution'],
                   crossSource=Counter(v['result'] for v in details['comparisons']), oda=oda)
    payload = dict(**summary, rigComparisons=trees, sets=sets, unknown=unknown, rigs=rigs, checks=checks, profiles=profile, **details)
    return summary, payload, links


def render(data):
    template = (ROOT / 'tools/selection_animation.html').read_text('utf8')
    raw = compact(data).replace('<', r'\u003c')
    page = template.replace('/*HUD*/', stylesheet()).replace('/*DATA*/', raw)
    save(ROOT / 'artifacts/AnimationSelection.html', page.encode())


def load_baseline():
    raw = (ROOT / 'artifacts/animation-semantics.json').read_bytes()
    summary = json.loads((ROOT / 'planning/animation-semantics.json').read_text('utf8'))
    require(sha256(raw).hexdigest() == summary['detailsSha256'], 'Changed placement evidence')
    return json.loads(raw), json.loads((ROOT / 'planning/animation-analysis.json').read_text('utf8'))


def build():
    refresh = sys.argv[1:] == ['--refresh']
    if refresh or not CACHE.exists():
        packages()
    pkg = unpack(CACHE.read_bytes())
    with ExitStack() as stack:
        readers = {cat:stack.enter_context(Reader(current(HOME, cat))) for cat in CATS}
        folder, _ = assumptions(readers)
        if refresh or not WORK.exists():
            scan_workspots(folder, readers, pkg)
        work = unpack(WORK.read_bytes())
        index = unpack((BASE / 'animation-sets.zlib').read_bytes())
        prior, base = load_baseline()
        require(index['version'] == VERSION_ID and pkg['version'] == work['version'] == VERSION, 'Stale format')
        require(all(v['generation'] == folder.name for v in (prior, base, index, work)), 'Stale generation')
        db = stack.enter_context(closing(open_readonly(BASE / 'packages.sqlite')))
        components = stack.enter_context(closing(open_readonly(BASE / 'components.sqlite')))
        pins = dict(components.execute('SELECT * FROM metadata'))
        out = dict(generation=folder.name, version=VERSION, catalogs={},
                   limits='Stored membership, wrapper tests and numeric priorities constrain hypotheses. Runtime behavior remains unobserved.')
        browser = dict(generation=folder.name, version=VERSION, catalogs={}, shapes=index['shapes'])
        sources = {}
        for cat, r in readers.items():
            for pin in (prior['catalogs'][cat]['snapshot'], index['catalogs'][cat]['snapshot'], base['catalogs'][cat]['snapshot'],
                        pins[cat], pkg['snapshots'][cat], work['snapshots'][cat]):
                require(pin == r.info['snapshot'], 'Stale source '+cat)
            out['catalogs'][cat], browser['catalogs'][cat], sources[cat] = study(
                cat, r, pkg, db, work['catalogs'][cat], index, components, prior['catalogs'][cat], base['catalogs'][cat])
        # Offsets are keyed by the verified package ID, component index and channel.
        full = dict(**browser, origins=sources, packageOffsets=[[g[0],g[1],g[4],g[6]] for g in pkg['groups']])
        raw = compact(full).encode()
        out['detailsSha256'] = sha256(raw).hexdigest()
        require(assumptions(readers)[0] == folder and all(current(HOME,c).stem == c+'-'+readers[c].info['snapshot'] for c in CATS),
                'Catalog changed during build')
        save(ROOT / 'artifacts/selection-animation.json', raw)
        save(ROOT / 'planning/selection-animation.json', (json.dumps(out, indent=2) + '\n').encode())
        if sys.argv[1:] != ['--data']:
            render(browser)


if __name__ == '__main__':
    if sys.argv[1:] == ['--render']:
        data = json.loads((ROOT / 'artifacts/selection-animation.json').read_bytes())
        del data['origins'], data['packageOffsets']
        render(data)
    elif sys.argv[1:] in ([], ['--data'], ['--refresh']):
        build()
    else:
        raise SystemExit('Use --refresh, --data, --render, --packages or --work')

