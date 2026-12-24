"""Trace missing widget-library dependencies through stock 2.51 root and item packages.

Reads only the pinned in-place stock reinstall and saved stock indexes. Never changes a
provider or selects a substitute. Run from EDGEdb:
    python.exe -B tools/trace_widgetdeps.py [--check]
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from struct import unpack_from

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.headers import first_block, parse_header
from edgedb.hud import stylesheet
from edgedb.names import depot_id
from edgedb.packages import WIDGET, read_package
from edgedb.rdar import read_archive
from edgedb.storage import HOME, current, open_readonly
from edgedb.structures import Objects
from edgedb.widgetdeps import select_keys
from tools.fresh_imports import FRESH
from tools.index_packages import payload
from tools.trace_inkatlas import cr2w_refs

PLAN = ROOT / 'planning'
OUT = PLAN / 'trace-widgetdeps.json'
TOUT = ROOT / 'artifacts/WidgetDeps.html'
CAT = 'stock251'


def need(ok, why):
    if not ok:
        raise ValueError(why)


def read(name):
    return json.loads((PLAN / (name + '.json')).read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def witness_key(w):
    if 'widget' in w:
        return (w['sid'], w['ordinal'], w['owner'], w['item'], w['offset'], w['field'], w['widget'])
    return (w['sid'], w['ordinal'], w['owner'], w['importIndex'], w['fieldOffset'], w['object'], w['field'])


def scan():
    install = read('fresh-install')
    fresh = read('fresh-imports')
    traces = read('classify-imports')
    meta = json.loads((HOME / 'structures/current.json').read_bytes())
    snapshot = meta['catalogs'][CAT]['snapshot']
    generation = meta['generation']
    need(install['catalog'] == fresh['catalog'] == traces['catalog'] == CAT, 'Wrong catalog')
    need(install['snapshot'] == fresh['snapshot'] == traces['snapshot'] == snapshot, 'Different stock snapshot')
    need(install['generation'] == fresh['generation'] == traces['generation'] == generation,
         'Different structure generation')
    need(current(HOME, CAT).stem == CAT + '-' + snapshot, 'Catalog pointer changed')
    need(str(FRESH) == install['gameFolder'], 'Pinned stock folder changed')
    sources = {name: dict(file=name + '.json', sha256=digest(PLAN / (name + '.json')))
               for name in ('fresh-install', 'fresh-imports', 'classify-imports')}
    need(install['sources']['fresh-imports'] == sources['fresh-imports'], 'Fresh import link changed')
    targets = select_keys(fresh['missing'], traces)
    missing = {x['key']: x for x in fresh['missing']}
    need(len(targets) == 37 and all('depot:' + depot_id(x['path']) == key for key, x in targets.items()),
         'Missing widget dependency set changed')
    need(Counter(x['kind'] for x in targets.values()) ==
         {'bk2': 26, 'inkstyle': 6, 'inkshapecollection': 3, 'tooltipslibrary_4k': 1, 'inkanim': 1},
         'Missing widget dependency kinds changed')

    root_records = defaultdict(list)
    root_by_key = defaultdict(list)
    physical_owner = {}
    for key, x in sorted(targets.items()):
        trace = traces['byID'][key]
        trace_slots = {tuple(slot[:6]): slot for slot in trace['slots']}
        need(len(trace_slots) == len(trace['slots']) == len(x['slots']), 'Import slot count differs ' + key)
        for raw in x['slots']:
            slot = tuple(raw)
            need(slot in trace_slots, 'Import slot differs ' + key)
            ts = trace_slots[slot]
            owner, sid, ordinal, pos, at, flag = slot
            need(owner == ts[0] and ts[6], 'Empty import binding ' + key)
            owner_path = traces['owners'].get(owner)
            need(owner_path, 'Missing owner path ' + owner)
            record = dict(key=key, owner=owner, ownerPath=owner_path, sid=sid, ordinal=ordinal,
                          importIndex=pos, importOffset=at, flags=flag)
            root_records[(sid, ordinal)].append((record, ts))
            root_by_key[key].append(record)
            old = physical_owner.setdefault((sid, ordinal), owner)
            need(old == owner, 'Physical owner has two keys')
    need(len(physical_owner) == 81 and sum(map(len, root_records.values())) == 95,
         'Root owner totals changed')

    folder = HOME / 'structures' / generation
    enums = set((folder / 'enums.txt').read_text('utf8').splitlines())
    flags_set = set((folder / 'flags.txt').read_text('utf8').splitlines())
    index = open_readonly(folder / 'index.sqlite')
    db = open_readonly(current(HOME, CAT))
    archives, streams = {}, {}
    authored = defaultdict(list)
    compiled = defaultdict(list)
    root_witnesses = defaultdict(list)
    owner_rows = []
    built = Counter()
    item_widget_types = Counter()
    item_field_counts = Counter()
    root_flag_counts = Counter()
    opaque_counts = Counter()
    opaque_fields_total = 0
    opaque_items = 0
    compiled_import_set_diffs = []

    try:
        stock_sources = {r['id']: dict(r) for r in db.execute('SELECT * FROM sources')}
        for (sid, ordinal), slots in sorted(root_records.items()):
            owner = physical_owner[(sid, ordinal)]
            owner_path = slots[0][0]['ownerPath']
            row = db.execute('SELECT p.*,i.sha,i.imports FROM providers p JOIN inspections i USING(sid,ordinal) '
                             'WHERE p.sid=? AND p.ordinal=?', (sid, ordinal)).fetchone()
            need(row is not None and row['k'] == owner, 'Provider row changed ' + owner)
            row = dict(row)
            src = stock_sources[sid]
            if sid not in archives:
                path = FRESH / 'archive/pc' / src['name']
                need(path.is_file(), 'Missing stock archive ' + src['name'])
                archive = read_archive(path)
                need((archive.header_sha256, archive.index_sha256, len(archive.rows)) ==
                     (src['header'], src['idx'], src['total']), 'Archive index changed ' + src['name'])
                archives[sid] = archive
                streams[sid] = path.open('rb')
            stream, archive = streams[sid], archives[sid]
            block = first_block(stream, archive, row)
            need(sha256(block).hexdigest() == row['sha'], 'Block digest changed ' + owner)
            header = parse_header(block)
            need(len(header['imports']) == row['imports'], 'Root import count changed ' + owner)
            obj = Objects(folder, index, dict(sha=row['sha']))
            root_fields = list(obj.fields(0))
            owner_root_witnesses = []
            for record, ts in slots:
                key = record['key']
                imp = header['imports'][record['importIndex']]
                need('depot:' + depot_id(imp['path']) == key and imp['path'] == missing[key]['path'],
                     'Root import target changed ' + key)
                need(imp['flags'] == record['flags'] == 4, 'Root import flag changed ' + key)
                root_flag_counts[record['flags']] += 1
                for binding in ts[6]:
                    chunk, obj_type, field_name, field_at, role_index = binding
                    need(obj.objects[chunk][0] == obj_type, 'Object type changed ' + owner)
                    need(chunk == 0 or not owner_path.lower().endswith('.inkwidget'),
                         'Nested root binding in widget library ' + owner)
                    fields = root_fields if chunk == 0 else list(obj.fields(chunk))
                    exact = [f for f in fields if f[0] == field_name and f[2] == field_at and
                             f[4] == 'import' and f[6] == record['importIndex']]
                    need(len(exact) == 1, 'Decoded root field changed ' + key)
                    f = exact[0]
                    role = traces['roles'][role_index]
                    need(role['type'] == f[1], 'Root field type changed ' + key)
                    witness = dict(owner=owner, ownerPath=owner_path, sid=sid, ordinal=ordinal,
                                   importIndex=record['importIndex'], importOffset=record['importOffset'],
                                   flags=record['flags'], object=chunk, objectType=obj_type,
                                   field=field_name, type=f[1], fieldOffset=field_at, size=f[3])
                    root_witnesses[key].append(witness)
                    owner_root_witnesses.append(witness)
                    if field_name.startswith('externalDependenciesForInternalItems['):
                        need(re.fullmatch(r'externalDependenciesForInternalItems\[\d+\]', field_name) and
                             obj_type == 'inkWidgetLibraryResource' and f[1] == 'raRef:CResource',
                             'Unexpected external dependency root field ' + key)
                    else:
                        need(((obj_type == 'inkanimPlayVideoEvent' and field_name == 'videoResource' and
                               f[1] == 'raRef:Bink') or
                              (obj_type == 'inkWidgetLibraryResource' and field_name == 'animationLibraryResRef' and
                               f[1] == 'raRef:inkanimAnimationLibraryResource')),
                             'Unexpected typed root field ' + key)

            groups = {}
            for f in root_fields:
                match = re.fullmatch(r'libraryItems\[(\d+)\]\.(name|package|packageData)', f[0])
                if match:
                    groups.setdefault(int(match.group(1)), {})[match.group(2)] = f
            owner_items = owner_compiled = owner_authored_only = 0
            owner_import_diffs = 0
            owner_auth_refs = owner_comp_refs = 0
            for item, props in sorted(groups.items()):
                need('name' in props and 'package' in props, 'Library item fields changed ' + owner)
                item_name = props['name'][5]
                inline_field = props['package']
                inline_at, inline_size = inline_field[2], inline_field[3]
                length = unpack_from('<I', block, inline_at)[0]
                inline = block[inline_at + 4:inline_at + inline_size]
                need(len(inline) == length, 'Inline package length changed ' + owner)
                ah = parse_header(inline)
                auth_paths = [x['path'] for x in ah['imports']]
                auth_targets = ['depot:' + depot_id(p) for p in auth_paths]
                auth_refs, opaque, opaque_fields = cr2w_refs(inline, enums, flags_set)
                need(opaque == len(opaque_fields), 'Opaque field accounting changed ' + owner)
                for _, _, typ, _ in opaque_fields:
                    opaque_counts[typ] += 1
                opaque_fields_total += len(opaque_fields)
                opaque_items += bool(opaque_fields)
                auth_counter = Counter()
                for field_name, typ, imp_ix, offset, widget_type, widget_index in auth_refs:
                    target = auth_targets[imp_ix]
                    if target not in targets:
                        continue
                    need(auth_paths[imp_ix] == targets[target]['path'], 'Authored import path changed ' + owner)
                    auth_counter[(widget_type, field_name, typ, target)] += 1
                    witness = dict(owner=owner, ownerPath=owner_path, sid=sid, ordinal=ordinal,
                                   item=item, itemName=item_name, widget=widget_index,
                                   widgetType=widget_type, field=field_name, type=typ,
                                   importIndex=imp_ix, offset=offset)
                    authored[target].append(witness)
                    owner_auth_refs += 1
                    item_widget_types[widget_type] += 1
                    item_field_counts[(widget_type, field_name, typ)] += 1
                bf = props.get('packageData')
                comp_counter = Counter()
                if bf is not None:
                    need(bf[4] == 'buffer' and bf[6] >= 0, 'Unexpected packageData field ' + owner)
                    buf = bf[6]
                    desc = obj.buffers[buf]
                    data = payload(stream, archive, row, dict(buffer=buf + 1, stored=desc[3], size=desc[4]))
                    pkg = read_package(data, WIDGET)
                    need(pkg['issues'] == {}, 'Compiled package issue ' + owner)
                    comp_paths = [x['path'] for x in pkg['imports']]
                    if set(comp_paths) != set(auth_paths):
                        owner_import_diffs += 1
                        pkg_only = sorted(set(comp_paths) - set(auth_paths))
                        auth_only = sorted(set(auth_paths) - set(comp_paths))
                        compiled_import_set_diffs.append(dict(owner=owner, ownerPath=owner_path, item=item,
                                                              itemName=item_name, compiledOnly=pkg_only,
                                                              authoredOnly=auth_only))
                    for ref in pkg['references']:
                        imp = pkg['imports'][ref['import']]
                        target = imp['target']
                        if target not in targets:
                            continue
                        widget_type = pkg['objects'][ref['index']]['type']
                        need(imp['path'] == targets[target]['path'], 'Compiled import path changed ' + owner)
                        comp_counter[(widget_type, ref['field'], ref['type'], target)] += 1
                        witness = dict(owner=owner, ownerPath=owner_path, sid=sid, ordinal=ordinal,
                                       item=item, itemName=item_name, widget=ref['index'],
                                       widgetType=widget_type, field=ref['field'], type=ref['type'],
                                       importIndex=ref['import'], offset=ref['offset'])
                        compiled[target].append(witness)
                        owner_comp_refs += 1
                    need(auth_counter == comp_counter, 'Authored and compiled target references differ ' + owner)
                    owner_compiled += 1
                    built['libraryItemsWithPackageData'] += 1
                else:
                    need(not auth_counter, 'Target reference without compiled buffer ' + owner)
                    owner_authored_only += 1
                    built['libraryItemsWithoutPackageData'] += 1
                owner_items += 1
            need(owner_items == len(groups), 'Library item count changed ' + owner)
            built['libraryItems'] += owner_items
            owner_type = ('widgetLibrary' if owner_path.lower().endswith('.inkwidget') else
                          'animationRoot' if owner_path.lower().endswith('.inkanim') else 'other')
            owner_rows.append(dict(owner=owner, path=owner_path, sid=sid, ordinal=ordinal, type=owner_type,
                                   rootSlots=len(slots), rootBindings=len(owner_root_witnesses),
                                   items=owner_items, itemsWithPackageData=owner_compiled,
                                   itemsWithoutPackageData=owner_authored_only,
                                   authoredItemRefs=owner_auth_refs, compiledItemRefs=owner_comp_refs,
                                   compiledImportSetDiffs=owner_import_diffs))
    finally:
        for stream in streams.values():
            stream.close()
        index.close()
        db.close()

    by_id = {}
    for key, x in sorted(targets.items()):
        root_rows = sorted(root_witnesses.get(key, []), key=witness_key)
        auth_rows = sorted(authored.get(key, []), key=witness_key)
        comp_rows = sorted(compiled.get(key, []), key=witness_key)
        slots = root_by_key[key]
        owner_keys = sorted({slot['owner'] for slot in slots})
        owners = [dict(key=owner, path=traces['owners'][owner]) for owner in owner_keys]
        library_count = sum(traces['owners'][owner].lower().endswith('.inkwidget') for owner in owner_keys)
        need(library_count > 0, 'Widget dependency without .inkwidget root ' + key)
        item_keys = {(w['owner'], w['item']) for w in auth_rows}
        need(item_keys == {(w['owner'], w['item']) for w in comp_rows}, 'Compiled item coverage differs ' + key)
        external = [w for w in root_rows if w['field'].startswith('externalDependenciesForInternalItems[')]
        typed = [w for w in root_rows if not w['field'].startswith('externalDependenciesForInternalItems[')]
        auth_fields = Counter((w['widgetType'], w['field'], w['type']) for w in auth_rows)
        comp_fields = Counter((w['widgetType'], w['field'], w['type']) for w in comp_rows)
        need(auth_fields == comp_fields, 'Compiled field counts differ ' + key)
        typed_fields = Counter((w['objectType'], w['field'], w['type']) for w in typed)
        by_id[key] = dict(
            key=key, path=x['path'], kind=x['kind'],
            cls='dual' if auth_rows else 'root-only',
            rootSlots=len(slots), rootBindings=len(root_rows),
            rootExternalRefs=len(external), rootTypedRefs=len(typed),
            ownerCount=len(owners), libraryCount=library_count,
            owners=owners, itemCount=len(item_keys),
            authoredRefs=len(auth_rows), compiledRefs=len(comp_rows),
            widgetTypes=dict(sorted(Counter(w['widgetType'] for w in auth_rows).items())),
            compiledWidgetTypes=dict(sorted(Counter(w['widgetType'] for w in comp_rows).items())),
            itemFields=[dict(widgetType=widget, field=field, type=typ,
                             authoredRefs=auth_fields[(widget, field, typ)],
                             compiledRefs=comp_fields[(widget, field, typ)])
                        for widget, field, typ in sorted(auth_fields)],
            rootTypedFields=[dict(objectType=obj_type, field=field, type=typ, refs=count)
                             for (obj_type, field, typ), count in sorted(typed_fields.items())],
            root=root_rows, authored=auth_rows, compiled=comp_rows)

    item_keys = {(w['owner'], w['item']) for rows in authored.values() for w in rows}
    need(len(compiled_import_set_diffs) == 1, 'Compiled import set difference count changed')
    counts = dict(
        ids=len(targets),
        kinds=dict(sorted(Counter(x['kind'] for x in targets.values()).items())),
        rootOwners=len(owner_rows),
        widgetLibraries=sum(o['type'] == 'widgetLibrary' for o in owner_rows),
        animationRoots=sum(o['type'] == 'animationRoot' for o in owner_rows),
        rootSlots=sum(len(root_by_key[key]) for key in targets),
        rootBindings=sum(len(root_witnesses[key]) for key in targets),
        rootExternalRefs=sum(w['field'].startswith('externalDependenciesForInternalItems[')
                             for rows in root_witnesses.values() for w in rows),
        rootTypedRefs=sum(not w['field'].startswith('externalDependenciesForInternalItems[')
                          for rows in root_witnesses.values() for w in rows),
        rootFlags=dict(sorted(root_flag_counts.items())),
        libraryItems=built['libraryItems'],
        libraryItemsWithPackageData=built['libraryItemsWithPackageData'],
        libraryItemsWithoutPackageData=built['libraryItemsWithoutPackageData'],
        itemsWithTargetRefs=len(item_keys),
        authoredRefs=sum(len(v) for v in authored.values()),
        compiledRefs=sum(len(v) for v in compiled.values()),
        idsWithItemRefs=sum(bool(r['authoredRefs']) for r in by_id.values()),
        idsRootOnly=sum(r['cls'] == 'root-only' for r in by_id.values()),
        idsWithRootTypedRefs=sum(bool(r['rootTypedRefs']) for r in by_id.values()),
        idsWithRootExternalRefs=sum(bool(r['rootExternalRefs']) for r in by_id.values()),
        widgetTypes=dict(sorted(item_widget_types.items())),
        compiledWidgetTypes=dict(sorted(Counter(w['widgetType'] for rows in compiled.values() for w in rows).items())),
        opaqueAuthoredItems=opaque_items,
        opaqueAuthoredFields=opaque_fields_total,
        opaqueAuthoredTypes=dict(sorted(opaque_counts.items())),
        compiledImportSetDiffs=len(compiled_import_set_diffs))
    expected = dict(
        ids=37, kinds={'bk2': 26, 'inkanim': 1, 'inkshapecollection': 3, 'inkstyle': 6,
                       'tooltipslibrary_4k': 1},
        rootOwners=81, widgetLibraries=80, animationRoots=1, rootSlots=95, rootBindings=96,
        rootExternalRefs=90, rootTypedRefs=6, rootFlags={4: 95},
        libraryItems=199, libraryItemsWithPackageData=199, libraryItemsWithoutPackageData=0,
        itemsWithTargetRefs=93, authoredRefs=157, compiledRefs=157,
        idsWithItemRefs=36, idsRootOnly=1, idsWithRootTypedRefs=5, idsWithRootExternalRefs=36,
        widgetTypes={'gameuiTooltipsManager': 1, 'inkDexLimoGameController': 4,
                     'inkLanguageSpecificVideoController': 1, 'inkShapeWidget': 41,
                     'inkStyleResourceWrapper': 41, 'inkVideoSequenceController': 2,
                     'inkVideoWidget': 67},
        compiledWidgetTypes={'gameuiTooltipsManager': 1, 'inkDexLimoGameController': 4,
                             'inkLanguageSpecificVideoController': 1, 'inkShapeWidget': 41,
                             'inkStyleResourceWrapper': 41, 'inkVideoSequenceController': 2,
                             'inkVideoWidget': 67},
        opaqueAuthoredItems=41, opaqueAuthoredFields=376,
        opaqueAuthoredTypes={'LocalizationString': 376}, compiledImportSetDiffs=1)
    need(counts == expected, 'Unexpected widget dependency trace counts ' + str(counts))
    need(all((r['authoredRefs'] > 0 and r['compiledRefs'] == r['authoredRefs']) or
             (r['cls'] == 'root-only' and r['rootTypedRefs'] > 0)
             for r in by_id.values()), 'Widget dependency without direct field evidence')
    need(all(w['flags'] == 4 for rows in root_witnesses.values() for w in rows), 'Root witness flag changed')
    scope = ('Stock 2.51 widget library roots and supporting animation roots on the pinned in-place reinstall. '
             'Every missing non-atlas dependency indexed by a .inkwidget root has a direct typed field reference '
             'in a stock widget library item or root package. 36 IDs have 157 authored and 157 compiled '
             'library-item references with equal per-item counts; one animation library occurs only in a root '
             'animationLibraryResRef field. All root import slots use flag 4 (Soft). All 37 IDs remain missing; '
             'the active screen, runtime activation, visible outcome and automatic fallback remain unverified. '
             'No redirect or replacement is applied.')
    return dict(schema='edgedb.trace-widgetdeps.1', catalog=CAT, snapshot=snapshot,
                generation=generation, build=install['build'], scope=scope, sources=sources,
                counts=counts, compiledImportSetDiffs=compiled_import_set_diffs,
                owners=owner_rows, byID=by_id)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    result = scan()
    compact = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    raw = (compact(result) + '\n').encode('utf8')
    payload_view = compact({k: result[k] for k in ('schema', 'catalog', 'snapshot', 'generation', 'scope',
                                                   'sources', 'counts', 'compiledImportSetDiffs', 'owners',
                                                   'byID')}).replace('<', r'\u003c')
    page = (ROOT / 'edgedb/widgetdeps.html').read_text('utf8')
    html = page.replace('/*HUD*/', stylesheet()).replace('/*DATA*/', payload_view).encode('utf8')
    if args.check:
        need(OUT.read_bytes() == raw, 'Widget dependency trace evidence changed')
        need(TOUT.read_bytes() == html, 'Widget dependency trace reader changed')
    else:
        for target, blob in ((OUT, raw), (TOUT, html)):
            tmp = target.with_suffix(target.suffix + '.tmp')
            tmp.write_bytes(blob)
            tmp.replace(target)
    print(json.dumps(result['counts'], ensure_ascii=False, indent=1))
