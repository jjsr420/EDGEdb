"""Trace the 30 missing .app appearance resources through stock 2.51 data.

Reads only the pinned in-place stock reinstall and saved stock indexes. Never changes a
provider or selects a substitute.  Run from EDGEdb:
    python.exe -B tools/trace_appearances.py [--check]
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
from struct import unpack_from

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.appearances import CLASSES, select_keys
from edgedb.headers import first_block, parse_header
from edgedb.hud import stylesheet
from edgedb.names import depot_id
from edgedb.rdar import read_archive
from edgedb.storage import HOME, current, open_readonly
from edgedb.structures import Objects
from tools.compare_game_source import _inventory
from tools.fresh_imports import FRESH
from tools.fresh_records import BUILD, FILES, PAIR, read_cache
from tools.selection_equipment import pools

PLAN = ROOT / 'planning'
OUT = PLAN / 'trace-appearances.json'
TOUT = ROOT / 'artifacts/Appearances.html'
CAT = 'stock251'
ENT_FIELD = re.compile(r'appearances\[(\d+)\]\.appearanceResource')
PRESET_FIELD = re.compile(r'headGroups\[\d+\]\.customization\[\d+\]\.resource')
SETTINGS_PATH = 'base\\gameplay\\gui\\cp_2077.inkgamesettings'


def need(ok, why):
    if not ok:
        raise ValueError(why)


def read(name):
    return json.loads((PLAN / (name + '.json')).read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def path_kind(path):
    low = path.lower()
    if low.endswith('.streamingsector'):
        return 'streamingsector'
    if low.endswith('.inkgamesettings'):
        return 'inkgamesettings'
    return low.rsplit('.', 1)[-1] if '.' in low else 'other'


def printable_strings(data):
    """Return printable UTF-8 and UTF-16LE runs separated by newlines for path checks."""
    utf8 = b'\n'.join(m.group(0) for m in re.finditer(rb'[ -~]{4,}', data))
    utf16 = b'\n'.join(m.group(0).replace(b'\x00', b'') for m in re.finditer(rb'(?:[ -~]\x00){4,}', data))
    return utf8, utf16


def scan():
    install = read('fresh-install')
    fresh = read('fresh-imports')
    traces = read('classify-imports')
    frecords = read('fresh-records')
    ffile = read('fresh-install-files')
    meta = json.loads((HOME / 'structures/current.json').read_bytes())
    snapshot = meta['catalogs'][CAT]['snapshot']
    generation = meta['generation']
    need(current(HOME, CAT).stem == CAT + '-' + snapshot, 'Catalog pointer changed')
    need(install['catalog'] == fresh['catalog'] == traces['catalog'] == frecords['catalog'] == CAT,
         'Wrong catalog')
    need(install['snapshot'] == fresh['snapshot'] == traces['snapshot'] == frecords['snapshot'] == snapshot,
         'Different stock snapshot')
    need(install['generation'] == fresh['generation'] == traces['generation'] == frecords['generation'] == generation,
         'Different structure generation')
    need(install['build'] == fresh['build'] == frecords['build'] == BUILD, 'Different stock build')
    need(str(FRESH) == install['gameFolder'], 'Pinned stock folder changed')
    need(ffile['build'] == install['build'], 'Fresh file list build changed')
    sources = {name: dict(file=name + '.json', sha256=digest(PLAN / (name + '.json')))
               for name in ('fresh-install', 'fresh-imports', 'classify-imports', 'fresh-records',
                            'fresh-install-files')}
    need(install['sources']['fresh-imports'] == sources['fresh-imports'], 'Fresh import link changed')
    need(install['sources']['fresh-records'] == sources['fresh-records'], 'Fresh record link changed')
    need(install['sources']['fresh-install-files'] == sources['fresh-install-files'],
         'Fresh file list link changed')
    missing = {x['key']: x for x in fresh['missing']}
    need(len(missing) == 26185, 'Missing resource count changed')
    targets = select_keys(missing, traces)
    need(len(targets) == 30 and Counter(x['kind'] for x in targets.values()) == {'app': 30},
         'Missing appearance set changed')
    for key, item in targets.items():
        need('depot:' + depot_id(item['path']) == key, 'Different key for ' + item['path'])
        need(len(traces['byID'][key]['slots']) == len(item['slots']) == item['uses'],
             'Import slot count differs ' + key)

    # Collect the physical owner rows and their target bindings.
    physical = defaultdict(list)
    fresh_slots_by_key = {}
    owner_keys = set()
    for key, item in sorted(targets.items()):
        trace = traces['byID'][key]
        trace_slots = {tuple(slot[:6]): slot for slot in trace['slots']}
        need(len(trace_slots) == len(trace['slots']), 'Duplicate trace slot ' + key)
        fresh_slots = {}
        for raw in item['slots']:
            slot = tuple(raw)
            need(slot in trace_slots, 'Import slot differs ' + key)
            need(slot not in fresh_slots, 'Duplicate fresh slot ' + key)
            fresh_slots[slot] = trace_slots[slot]
        need(len(fresh_slots) == len(trace_slots), 'Fresh slot coverage differs ' + key)
        fresh_slots_by_key[key] = fresh_slots
        for slot, ts in fresh_slots.items():
            owner, sid, ordinal, pos, at, flag = slot
            need(owner == ts[0] and ts[6], 'Empty import binding ' + key)
            owner_path = traces['owners'].get(owner)
            need(owner_path, 'Missing owner path ' + owner)
            owner_keys.add(owner)
            physical[(owner, sid, ordinal)].append((key, slot, ts))
    need(len(physical) == 556 and len(owner_keys) == 534, 'Owner totals changed')

    # Verify the TweakDB caches and scan resource reference pools for app and owner keys.
    profile = _inventory(BUILD)
    caches = {}
    cache_files = {}
    for ed, filename in FILES.items():
        path = FRESH / 'r6/cache' / filename
        raw = read_cache(path, profile['files']['r6/cache/' + filename])
        cache_digest = sha256(raw).hexdigest()
        need(cache_digest == frecords['editions'][ed]['sha256'], 'TweakDB cache changed ' + ed)
        caches[ed] = raw
        cache_files[ed] = dict(file=filename, sha256=cache_digest)
    rdb = sqlite3.connect(f'file:{(HOME / "structures/p4-records.sqlite").as_posix()}?mode=ro', uri=True)
    rdb.row_factory = sqlite3.Row
    source_rows = {row['edition']: dict(row) for row in
                   rdb.execute('SELECT * FROM source WHERE cat=?', (CAT,)).fetchall()}
    need(set(source_rows) == set(FILES), 'TweakDB source editions changed')
    for ed in FILES:
        need(source_rows[ed]['sha'] == cache_files[ed]['sha256'], 'TweakDB source digest changed ' + ed)

    target_ints = {}
    for key in targets:
        target_ints[int(key[6:])] = ('app', key)
    for owner in owner_keys:
        target_ints[int(owner[6:])] = ('owner', owner)
    tdb_hits = defaultdict(list)
    tdb_pool_flats = Counter()
    for ed, raw in caches.items():
        source_id = source_rows[ed]['s']
        for kind, declared, items, begin, end in pools(raw):
            base_kind = kind.removeprefix('array:')
            if base_kind not in ('TweakDBID', 'raRef:CResource'):
                continue
            direct = not kind.startswith('array:')
            tdb_pool_flats[kind] += (end - begin) // PAIR.size
            for flat, slot in PAIR.iter_unpack(memoryview(raw)[begin:end]):
                need(slot < len(items) and flat < 1 << 40, 'Invalid TweakDB field directory entry')
                offset, length, value = items[slot]
                if direct:
                    values = ((int(value), None, 1),)
                else:
                    values = tuple((int(v), n, len(value)) for n, v in enumerate(value))
                for wanted, tdb_index, count in values:
                    role = target_ints.get(wanted)
                    if role is None:
                        continue
                    at = offset + length - 8 * (count - (0 if tdb_index is None else tdb_index))
                    need(0 <= at and at + 8 <= len(raw), 'TweakDB value offset out of range')
                    need(unpack_from('<Q', raw, at)[0] == wanted, 'TweakDB value offset differs')
                    directory = rdb.execute('SELECT src,field FROM directory WHERE s=? AND k=?',
                                            (source_id, flat)).fetchone()
                    record = None
                    if directory and directory['src']:
                        row = rdb.execute('SELECT name FROM owner WHERE s=? AND k=?',
                                          (source_id, directory['src'])).fetchone()
                        record = row['name'] if row else None
                    tdb_hits[wanted].append(dict(
                        edition=ed, flat=str(flat), index=tdb_index,
                        field=directory['field'] if directory else None,
                        record=record, recordId=str(directory['src']) if directory and directory['src'] else None,
                        valueAt=at, pool=kind))
    app_tdb_hits = {key: tdb_hits.get(int(key[6:]), []) for key in targets}
    need(not any(app_tdb_hits.values()), 'Direct TweakDB reference to a missing .app appeared')

    folder = HOME / 'structures' / generation
    index = open_readonly(folder / 'index.sqlite')
    db = open_readonly(current(HOME, CAT))
    archives, streams = {}, {}

    def archive_for(source_id):
        if source_id not in archives:
            src = dict(db.execute('SELECT * FROM sources WHERE id=?', (source_id,)).fetchone())
            path = FRESH / 'archive/pc' / src['name']
            archive = read_archive(path)
            need((archive.header_sha256, archive.index_sha256, len(archive.rows)) ==
                 (src['header'], src['idx'], src['total']), 'Archive index changed ' + src['name'])
            archives[source_id] = archive
            streams[source_id] = path.open('rb')
        return archives[source_id], streams[source_id]

    names_cache = {}

    def name_of(key):
        if key not in names_cache:
            row = db.execute('SELECT name FROM names WHERE k=? ORDER BY name LIMIT 1', (key,)).fetchone()
            names_cache[key] = row[0] if row else traces['owners'].get(key)
        return names_cache[key]

    supplied_cache = {}

    def supplied(key):
        if key not in supplied_cache:
            supplied_cache[key] = db.execute('SELECT count(*) FROM providers WHERE k=?', (key,)).fetchone()[0] > 0
        return supplied_cache[key]

    owner_edges = {}

    def incoming_for(owner):
        if owner not in owner_edges:
            rows = db.execute('SELECT src,label,verb,pos,location FROM edges WHERE dst=? '
                              'ORDER BY src,label,verb,pos,location', (owner,)).fetchall()
            grouped = defaultdict(list)
            for row in rows:
                grouped[row['src']].append(row)
            sources_list = []
            for src, group in sorted(grouped.items()):
                path = name_of(src) or ''
                sources_list.append(dict(
                    key=src, path=path, kind=path_kind(path), edges=len(group),
                    occurrences=len({(g['label'], g['verb'], g['pos'], g['location']) for g in group})))
            kinds = Counter()
            for row in rows:
                kinds[path_kind(name_of(row['src']) or '')] += 1
            owner_edges[owner] = dict(
                incomingEdges=len(rows),
                incomingUniqueEdges=len({(r['src'], r['label'], r['verb'], r['pos'], r['location']) for r in rows}),
                incomingSources=sources_list, incomingKinds=dict(sorted(kinds.items())))
        return owner_edges[owner]

    owner_records = {key: {} for key in targets}
    witnesses = {key: [] for key in targets}
    root_flags = Counter()
    physical_rows = 0

    try:
        for (owner, source_id, ordinal), entries in sorted(physical.items()):
            row = db.execute('SELECT p.*,i.sha,i.imports FROM providers p JOIN inspections i USING(sid,ordinal) '
                             'WHERE p.sid=? AND p.ordinal=?', (source_id, ordinal)).fetchone()
            need(row is not None and row['k'] == owner, 'Provider row changed ' + owner)
            row = dict(row)
            physical_rows += 1
            archive, stream = archive_for(source_id)
            block = first_block(stream, archive, row)
            need(sha256(block).hexdigest() == row['sha'], 'Block digest changed ' + owner)
            header = parse_header(block)
            need(len(header['imports']) == row['imports'], 'Import count changed ' + owner)
            imports = ['depot:' + depot_id(x['path']) for x in header['imports']]
            obj = Objects(folder, index, dict(sha=row['sha']))
            owner_path = traces['owners'][owner]

            entry_components = {}
            chunk_info = {}
            for key, slot, ts in entries:
                for binding in ts[6]:
                    entry_components.setdefault(binding[0], obj.objects[binding[0]][0])
            for chunk, object_type in sorted(entry_components.items()):
                fields = list(obj.fields(chunk))
                fields_by_key = {(f[0], f[2], f[4], f[6]): f for f in fields}
                detail = dict(objectType=object_type, fields=fields_by_key, appearances=[])
                if object_type == 'entEntityTemplate':
                    props = defaultdict(dict)
                    for f in fields:
                        match = re.fullmatch(r'appearances\[(\d+)\]\.(.+)', f[0])
                        if match:
                            props[int(match.group(1))][match.group(2)] = f
                    need(sorted(props) == list(range(len(props))), 'Non-contiguous appearance array ' + owner)
                    for i in sorted(props):
                        rf = props[i].get('appearanceResource')
                        need(rf is not None, 'Missing appearanceResource field ' + owner)
                        need(rf[1] == 'raRef:appearanceAppearanceResource' and rf[4] == 'import' and
                             rf[6] is not None and 0 <= rf[6] < len(imports),
                             'Unexpected appearance import ' + owner)
                        nf = props[i].get('name')
                        name = nf[5] if nf is not None else None
                        detail['appearances'].append(dict(
                            index=i, name=name, field=rf[0], fieldOffset=rf[2], fieldSize=rf[3],
                            type=rf[1], importIndex=rf[6], importKey=imports[rf[6]]))
                elif object_type == 'gameuiCharacterCustomizationPreset':
                    need(not any(f[0].startswith('appearances[') for f in fields),
                         'Unexpected appearance field in preset ' + owner)
                else:
                    raise ValueError('Unexpected owner object type ' + object_type + ' for ' + owner)
                chunk_info[chunk] = detail

            for key, slot, ts in entries:
                owner_slot, slot_sid, slot_ordinal, pos, at, flag = slot
                need((owner_slot, slot_sid, slot_ordinal) == (owner, source_id, ordinal), 'Physical slot differs')
                need(0 <= pos < len(header['imports']), 'Import index out of range ' + key)
                imp = header['imports'][pos]
                need('depot:' + depot_id(imp['path']) == key and imp['path'] == targets[key]['path'],
                     'Import target changed ' + key)
                need(imp['flags'] == flag == 4, 'Appearance import flag changed ' + key)
                root_flags[flag] += 1
                need(ts[0] == owner and ts[1:6] == [source_id, ordinal, pos, at, flag],
                     'Trace slot differs from fresh slot ' + key)
                need(ts[6], 'Empty field bindings ' + key)
                owner_path = traces['owners'][owner]
                prepared = []
                for binding in ts[6]:
                    chunk, object_type, field_name, field_at, role_index = binding
                    need(obj.objects[chunk][0] == object_type, 'Object type changed ' + owner)
                    detail = chunk_info[chunk]
                    f = detail['fields'].get((field_name, field_at, 'import', pos))
                    need(f is not None, 'Decoded field changed ' + key)
                    role = traces['roles'][role_index]
                    expected_role = ('appearances[].appearanceResource' if object_type == 'entEntityTemplate'
                                     else 'headGroups[].customization[].resource')
                    need(role['type'] == f[1] == 'raRef:appearanceAppearanceResource' and
                         role['flag'] == flag and role['field'] == expected_role,
                         'Field role changed ' + key)
                    if object_type == 'entEntityTemplate':
                        match = ENT_FIELD.fullmatch(field_name)
                        need(match is not None, 'Unexpected entity field ' + field_name)
                        appearance_index = int(match.group(1))
                        target_entry = detail['appearances'][appearance_index]
                        need(target_entry['field'] == field_name and target_entry['fieldOffset'] == field_at and
                             target_entry['importIndex'] == pos and target_entry['importKey'] == key,
                             'Appearance entry differs ' + key)
                        need(isinstance(target_entry['name'], str) and target_entry['name'],
                             'Unknown appearance name ' + key)
                    else:
                        need(PRESET_FIELD.fullmatch(field_name) is not None,
                             'Unexpected preset field ' + field_name)
                    prepared.append((chunk, object_type, field_name, f, role))
                    witnesses[key].append(dict(
                        owner=owner, ownerPath=owner_path, sid=source_id, ordinal=ordinal,
                        importIndex=pos, importOffset=at, flags=flag, chunk=chunk,
                        objectType=object_type, field=field_name, type=f[1], fieldOffset=field_at, size=f[3]))

                seen_bindings = set()
                for chunk, object_type, field_name, f, role in prepared:
                    signature = (chunk, object_type, field_name, f[2], f[3], role['index'])
                    need(signature not in seen_bindings, 'Duplicate field binding ' + key)
                    seen_bindings.add(signature)
                target_fields = sorted(
                    [dict(chunk=c, objectType=o, field=fn, type=f[1], fieldOffset=f[2],
                          fieldSize=f[3], importIndex=pos, roleIndex=r['index'])
                     for c, o, fn, f, r in prepared],
                    key=lambda x: (x['fieldOffset'], x['field']))

                if object_type == 'entEntityTemplate':
                    detail = chunk_info[prepared[0][0]]
                    matching = [e for e in detail['appearances'] if e['importKey'] == key]
                    need(len(matching) == len(prepared), 'Binding count differs from appearance entries ' + key)
                    need({int(ENT_FIELD.fullmatch(x['field']).group(1)) for x in matching} ==
                         {int(ENT_FIELD.fullmatch(p[2]).group(1)) for p in prepared},
                         'Binding indices differ ' + key)
                    other = [e for e in detail['appearances'] if e['importKey'] != key]
                    need(all(e['importKey'] is not None and supplied(e['importKey']) for e in other),
                         'Unsupplied companion appearance file ' + key)
                    signature = dict(
                        rootType=object_type, hasAppearances=True,
                        appearanceEntries=len(detail['appearances']), matchingEntries=len(matching),
                        matchingIndices=[e['index'] for e in matching],
                        matchingNames=[e['name'] for e in matching],
                        otherEntries=len(other), otherSupplied=len(other),
                        allAppearancesMatch=len(matching) == len(detail['appearances']))
                else:
                    signature = dict(
                        rootType=object_type, hasAppearances=False,
                        appearanceEntries=0, matchingEntries=0, matchingIndices=[], matchingNames=[],
                        otherEntries=0, otherSupplied=0, allAppearancesMatch=False)

                record = owner_records[key].get(owner)
                if record is None:
                    record = dict(owner=owner, path=owner_path, providers=0, slots=0,
                                  targetFields=[], targetFieldKeys=set())
                    for field in ('rootType', 'hasAppearances', 'appearanceEntries', 'matchingEntries',
                                  'matchingIndices', 'matchingNames', 'otherEntries', 'otherSupplied',
                                  'allAppearancesMatch'):
                        record[field] = signature[field]
                    owner_records[key][owner] = record
                else:
                    for field in ('rootType', 'hasAppearances', 'appearanceEntries', 'matchingEntries',
                                  'matchingIndices', 'matchingNames', 'otherEntries', 'otherSupplied',
                                  'allAppearancesMatch'):
                        need(record[field] == signature[field], 'Repeated owner differs ' + owner)
                record['providers'] += 1
                record['slots'] += 1
                for target_field in target_fields:
                    key_sig = (target_field['chunk'], target_field['objectType'], target_field['field'],
                               target_field['importIndex'], target_field['roleIndex'])
                    if key_sig not in record['targetFieldKeys']:
                        record['targetFieldKeys'].add(key_sig)
                        record['targetFields'].append(target_field)
    finally:
        for stream in streams.values():
            stream.close()
        index.close()

    # Add reachability and exact TweakDB references to each owner, then aggregate per app.
    by_id = {}
    for key, item in sorted(targets.items()):
        owners = []
        for owner, record in sorted(owner_records[key].items(), key=lambda kv: (kv[1]['path'], kv[0])):
            reach = incoming_for(owner)
            tdb_refs = sorted(tdb_hits.get(int(owner[6:]), []),
                              key=lambda h: (h['edition'], h['record'] or '', h['field'] or '', h['flat'],
                                             -1 if h['index'] is None else h['index']))
            target_fields = sorted(record['targetFields'], key=lambda f: (f['fieldOffset'], f['field']))
            entry = dict(
                key=owner, path=record['path'], rootType=record['rootType'], providers=record['providers'],
                slots=record['slots'], hasAppearances=record['hasAppearances'],
                appearanceEntries=record['appearanceEntries'], matchingEntries=record['matchingEntries'],
                matchingIndices=record['matchingIndices'], matchingNames=record['matchingNames'],
                otherEntries=record['otherEntries'], otherSupplied=record['otherSupplied'],
                allAppearancesMatch=record['allAppearancesMatch'], targetFields=target_fields,
                incomingEdges=reach['incomingEdges'], incomingUniqueEdges=reach['incomingUniqueEdges'],
                incomingSources=reach['incomingSources'], incomingKinds=reach['incomingKinds'],
                tdbRefs=tdb_refs, reachable=bool(reach['incomingSources'] or tdb_refs))
            owners.append(entry)

        slot_count = sum(o['slots'] for o in owners)
        provider_count = sum(o['providers'] for o in owners)
        field_bindings = len(witnesses[key])
        target_field_count = sum(len(o['targetFields']) for o in owners)
        root_types = dict(sorted(Counter(o['rootType'] for o in owners).items()))
        appearance_entries = sum(o['appearanceEntries'] for o in owners)
        matching_entries = sum(o['matchingEntries'] for o in owners)
        other_entries = sum(o['otherEntries'] for o in owners)
        other_supplied = sum(o['otherSupplied'] for o in owners)
        all_matching = sum(o['hasAppearances'] and o['allAppearancesMatch'] for o in owners)
        partial_owners = sum(0 < o['matchingEntries'] < o['appearanceEntries'] for o in owners)
        no_appearance_owners = sum(not o['hasAppearances'] for o in owners)
        matching_indices = sorted({i for o in owners for i in o['matchingIndices']})
        matching_names = sorted({name for o in owners for name in o['matchingNames']})
        incoming_owner_keys = sum(bool(o['incomingSources']) for o in owners)
        tdb_owner_keys = sum(bool(o['tdbRefs']) for o in owners)
        reachable_owner_keys = sum(o['reachable'] for o in owners)
        incoming_edges = sum(o['incomingEdges'] for o in owners)
        incoming_unique = sum(o['incomingUniqueEdges'] for o in owners)
        incoming_kinds = Counter()
        for owner in owners:
            incoming_kinds.update(owner['incomingKinds'])
        tdb_refs = sum(len(o['tdbRefs']) for o in owners)
        need(slot_count == len(fresh_slots_by_key[key]), 'Slot sum differs ' + key)
        need(provider_count == slot_count, 'Provider sum differs ' + key)
        need(other_entries == other_supplied, 'Unsupplied companion resource ' + key)
        if incoming_owner_keys:
            if 'streamingsector' in incoming_kinds:
                cls = 'world-sector'
            elif 'inkgamesettings' in incoming_kinds:
                cls = 'menu-preset'
            else:
                raise ValueError('Unexpected incoming kind for ' + key + ': ' + str(incoming_kinds))
        elif tdb_owner_keys:
            cls = 'tweakdb-character'
        else:
            cls = 'unreferenced'
        need(cls in CLASSES and (reachable_owner_keys > 0) == (cls != 'unreferenced'), 'Exposure class differs')
        by_id[key] = dict(
            key=key, path=item['path'], kind=item['kind'], cls=cls, reachable=cls != 'unreferenced',
            slots=slot_count, ownerKeys=len(owners), providerCopies=provider_count,
            fieldBindings=field_bindings, targetFields=target_field_count, ownerTypes=root_types,
            appearanceEntries=appearance_entries, matchingEntries=matching_entries,
            otherEntries=other_entries, otherSupplied=other_supplied,
            allMatchingOwnerKeys=all_matching, partialOwnerKeys=partial_owners,
            noAppearanceOwnerKeys=no_appearance_owners, matchingIndices=matching_indices,
            matchingNames=matching_names, reachableOwnerKeys=reachable_owner_keys,
            incomingOwnerKeys=incoming_owner_keys, tdbOwnerKeys=tdb_owner_keys,
            incomingEdges=incoming_edges, incomingUniqueEdges=incoming_unique,
            incomingKinds=dict(sorted(incoming_kinds.items())), tdbRefs=tdb_refs,
            tdbRecords=sorted({(h['record'], h['field'], h['edition']) for o in owners for h in o['tdbRefs']
                               if h['record'] and h['field']}),
            owners=owners, witnesses=sorted(witnesses[key], key=lambda w: (
                w['ownerPath'], w['sid'], w['ordinal'], w['fieldOffset'], w['field'])))

    # Negative literal check for every .app and owner path basename in the script cache and executable.
    script_row = next(x for x in ffile['files'] if x['path'] == 'r6/cache/final.redscripts')
    need(script_row['status'] == 'match' and script_row['actualSha256'] == script_row['expectedSha256'],
         'Pinned script cache row changed')
    script_data = (FRESH / 'r6/cache/final.redscripts').read_bytes()
    need(sha256(script_data).hexdigest() == script_row['actualSha256'], 'Script cache changed')
    exe_data = (FRESH / 'bin/x64/Cyberpunk2077.exe').read_bytes()
    exe_digest = sha256(exe_data).hexdigest()
    need(exe_digest == install['gameExecutable'], 'Pinned executable changed')
    basenames = sorted({x['path'].rsplit('\\', 1)[-1] for x in targets.values()} |
                       {traces['owners'][owner].rsplit('\\', 1)[-1] for owner in owner_keys})
    literal_hits = []
    for filename, data in (('r6/cache/final.redscripts', script_data),
                           ('bin/x64/Cyberpunk2077.exe', exe_data)):
        utf8, utf16 = printable_strings(data)
        for name in basenames:
            encoded = name.encode('utf8')
            if encoded in utf8:
                literal_hits.append(dict(file=filename, encoding='utf-8', name=name,
                                         offset=data.find(encoded)))
            wide = name.encode('utf-16le')
            if encoded in utf16:
                literal_hits.append(dict(file=filename, encoding='utf-16le', name=name,
                                         offset=data.find(wide)))
    need(not literal_hits, 'Appearance or owner path appeared as a literal: ' + str(literal_hits[:3]))
    settings_hits = []
    for filename, data in (('r6/cache/final.redscripts', script_data),
                           ('bin/x64/Cyberpunk2077.exe', exe_data)):
        for encoding, encoded in (('utf-8', SETTINGS_PATH.encode('utf8')),
                                  ('utf-16le', SETTINGS_PATH.encode('utf-16le'))):
            start = 0
            while True:
                at = data.find(encoded, start)
                if at < 0:
                    break
                settings_hits.append(dict(file=filename, encoding=encoding, path=SETTINGS_PATH, offset=at))
                start = at + 1
    need(any(h['file'] == 'bin/x64/Cyberpunk2077.exe' and h['encoding'] == 'utf-8' and
             h['offset'] == 72617800 for h in settings_hits), 'Executable settings path literal changed')

    aggregate = {
        'ownerTypes': dict(sorted(Counter(o['rootType'] for r in by_id.values() for o in r['owners']).items())),
        'appearanceEntries': sum(r['appearanceEntries'] for r in by_id.values()),
        'matchingEntries': sum(r['matchingEntries'] for r in by_id.values()),
        'otherEntries': sum(r['otherEntries'] for r in by_id.values()),
        'otherSupplied': sum(r['otherSupplied'] for r in by_id.values()),
        'allMatchingOwnerKeys': sum(r['allMatchingOwnerKeys'] for r in by_id.values()),
        'partialOwnerKeys': sum(r['partialOwnerKeys'] for r in by_id.values()),
        'noAppearanceOwnerKeys': sum(r['noAppearanceOwnerKeys'] for r in by_id.values()),
        'reachableOwnerKeys': sum(r['reachableOwnerKeys'] for r in by_id.values()),
        'incomingOwnerKeys': sum(r['incomingOwnerKeys'] for r in by_id.values()),
        'tdbOwnerKeys': sum(r['tdbOwnerKeys'] for r in by_id.values()),
        'incomingEdges': sum(r['incomingEdges'] for r in by_id.values()),
        'incomingUniqueEdges': sum(r['incomingUniqueEdges'] for r in by_id.values()),
        'tdbRefs': sum(r['tdbRefs'] for r in by_id.values()),
    }
    counts = dict(
        ids=len(by_id), kinds=dict(sorted(Counter(r['kind'] for r in by_id.values()).items())),
        classes=dict(sorted(Counter(r['cls'] for r in by_id.values()).items())),
        reachable=sum(r['reachable'] for r in by_id.values()),
        unreferenced=sum(not r['reachable'] for r in by_id.values()),
        slots=sum(r['slots'] for r in by_id.values()),
        ownerKeys=sum(r['ownerKeys'] for r in by_id.values()),
        providerCopies=sum(r['providerCopies'] for r in by_id.values()),
        physicalRows=physical_rows,
        fieldBindings=sum(r['fieldBindings'] for r in by_id.values()),
        targetFields=sum(r['targetFields'] for r in by_id.values()),
        rootFlags=dict(sorted(root_flags.items())),
        tdbScannedFlats=dict(sorted(tdb_pool_flats.items())),
        tdbAppRefs=0, literalPathHits=len(literal_hits), settingsPathHits=len(settings_hits),
        **aggregate)
    expected = dict(
        ids=30, kinds={'app': 30}, classes={'menu-preset': 1, 'tweakdb-character': 3,
                                             'unreferenced': 24, 'world-sector': 2},
        reachable=6, unreferenced=24, slots=556, ownerKeys=534, providerCopies=556, physicalRows=556,
        fieldBindings=915, targetFields=893,
        ownerTypes={'entEntityTemplate': 532, 'gameuiCharacterCustomizationPreset': 2},
        appearanceEntries=91927, matchingEntries=889, otherEntries=91038, otherSupplied=91038,
        allMatchingOwnerKeys=33, partialOwnerKeys=499, noAppearanceOwnerKeys=2,
        reachableOwnerKeys=499, incomingOwnerKeys=494, tdbOwnerKeys=5,
        incomingEdges=1871, incomingUniqueEdges=1276, tdbRefs=19, rootFlags={4: 556},
        tdbAppRefs=0, literalPathHits=0, settingsPathHits=1)
    need(set(expected) <= set(counts), 'Missing appearance trace count')
    for key, value in expected.items():
        need(counts[key] == value, 'Unexpected appearance trace count ' + key + ': ' + str(counts[key]))
    need(sum(counts['classes'].values()) == counts['ids'] == counts['reachable'] + counts['unreferenced'],
         'Appearance class totals do not reconcile')
    need(counts['appearanceEntries'] == counts['matchingEntries'] + counts['otherEntries'] ==
         counts['matchingEntries'] + counts['otherSupplied'], 'Appearance entries do not reconcile')
    need(counts['allMatchingOwnerKeys'] + counts['partialOwnerKeys'] + counts['noAppearanceOwnerKeys'] ==
         counts['ownerKeys'] == sum(counts['ownerTypes'].values()), 'Owner class totals do not reconcile')
    need(counts['incomingOwnerKeys'] + counts['tdbOwnerKeys'] == counts['reachableOwnerKeys'] == 499,
         'Owner reachability totals do not reconcile')
    need(counts['slots'] == counts['providerCopies'] == counts['physicalRows'], 'Slot totals do not reconcile')
    need(counts['targetFields'] == counts['fieldBindings'] - 22, 'Field binding dedupe changed')

    scope = ('Stock PC 2.51 only, traced from the pinned in-place reinstall and saved stock indexes. '
             'Covers all 30 missing .app appearance resources. Every ID has a direct '
             'raRef:appearanceAppearanceResource field binding in stock entity templates or main-menu '
             'character customization presets. Six IDs have a stored stock path to an owner template: '
             'streaming-sector imports, TweakDB Character record references, or the '
             'cp_2077.inkgamesettings main-menu preset resource. The other 24 occur only in owner templates '
             'with no stored archive or TweakDB caller. No provider is added, no redirect is applied, and '
             'live selection or visible outcome is unverified.')
    db.close()
    rdb.close()
    return dict(
        schema='edgedb.trace-appearances.1', catalog=CAT, snapshot=snapshot, generation=generation,
        build=install['build'], scope=scope, sources=sources, caches=cache_files,
        counts=counts, literals=dict(
            files={'r6/cache/final.redscripts': dict(sha256=script_row['actualSha256'], bytes=len(script_data)),
                   'bin/x64/Cyberpunk2077.exe': dict(sha256=exe_digest, bytes=len(exe_data))},
            patternCount=len(basenames), pathHits=literal_hits, settingsPath=SETTINGS_PATH,
            settingsHits=settings_hits),
        byID=by_id)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    result = scan()
    compact = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    raw = (compact(result) + '\n').encode('utf8')
    payload = compact(result).replace('<', r'\u003c')
    page = (ROOT / 'edgedb/appearances.html').read_text('utf8')
    html = page.replace('/*HUD*/', stylesheet()).replace('/*DATA*/', payload).encode('utf8')
    if args.check:
        need(OUT.read_bytes() == raw, 'Appearance trace evidence changed')
        need(TOUT.read_bytes() == html, 'Appearance trace reader changed')
    else:
        for target, blob in ((OUT, raw), (TOUT, html)):
            tmp = target.with_suffix(target.suffix + '.tmp')
            tmp.write_bytes(blob)
            tmp.replace(target)
    print(json.dumps(result['counts'], ensure_ascii=False, indent=1))
