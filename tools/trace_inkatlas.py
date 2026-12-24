"""Trace the missing .inkatlas IDs through stock 2.51 widget library packages.

Reads only the pinned in-place stock reinstall and saved stock indexes. Never changes a
provider or selects a substitute.  Run from EDGEdb:
    python.exe -B tools/trace_inkatlas.py [--check]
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
from tools.fresh_imports import FRESH
from tools.index_packages import payload

PLAN = ROOT / 'planning'
OUT = PLAN / 'trace-inkatlas.json'
TOUT = ROOT / 'artifacts/InkAtlas.html'
CAT = 'stock251'
WIDGET_TYPES = ('inkImageWidget', 'inkLinePatternWidget', 'inkMaskWidget')
WIDTHS = {'Bool': 1, 'Uint8': 1, 'Int8': 1, 'Uint16': 2, 'Int16': 2, 'CName': 2,
          'serializationDeferredDataBuffer': 2, 'Uint32': 4, 'Int32': 4, 'Float': 4,
          'DataBuffer': 4, 'Uint64': 8, 'Int64': 8, 'Double': 8, 'CRUID': 8,
          'TweakDBID': 8, 'NodeRefID': 8}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def read(name):
    return json.loads((PLAN / (name + '.json')).read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


class Walker:
    """Decode nested CR2W fields to find imports and confirm full field coverage."""

    def __init__(self, data, enums, flags):
        self.d = data
        self.enums = enums
        self.flags = flags
        self.i = lambda p: unpack_from('<i', data, p)[0]
        self.u = lambda p: unpack_from('<H', data, p)[0]
        if data[:4] != b'CR2W':
            raise ValueError('Expected CR2W')
        self.length = len(data)
        self.version = self.i(4)
        if not 191 <= self.version <= 195:
            raise ValueError('Unsupported CR2W version')
        self.strings = self.i(40)
        self.strings_end = self.strings + self.i(44)
        self.name_table = self.i(52)
        self.name_count = self.i(56)
        self.imports = self.i(64)
        self.import_count = self.i(68)
        self.chunks = self.i(88)
        self.chunk_count = self.i(92)
        self.buffers = self.i(100)
        self.buffer_count = self.i(104)
        self.names = {}
        self.refs = []
        self.opaque = 0
        self.opaque_fields = []
        self.chunk_type = None
        self.chunk_index = -1

    def name(self, index):
        if index not in self.names:
            at = self.strings + self.i(self.name_table + 8 * index)
            if not (self.strings <= at < self.strings_end):
                raise ValueError('Name offset')
            end = self.d.find(b'\0', at, self.strings_end)
            if end < 0:
                raise ValueError('Unterminated name')
            self.names[index] = self.d[at:end].decode('utf8')
        return self.names[index]

    def value(self, path, typ, p, end, depth):
        if depth > 32 or p >= end:
            return -1
        size = end - p
        if typ.startswith(('array:', '[', 'static:')):
            if typ.startswith('['):
                sep = typ.find(']')
            elif typ.startswith('static:'):
                sep = typ.find(',')
            else:
                sep = 5
            if size < 4 or sep < 1:
                return -1
            element = typ[sep + 1:]
            n = self.i(p)
            w = WIDTHS.get(element, 0)
            if n < 0 or n > size - 4:
                return -1
            if n > 256 and w > 0 and n * w <= size - 4 and element not in ('CName', 'DataBuffer', 'serializationDeferredDataBuffer'):
                return p + 4 + n * w
            if n > 100000:
                return -1
            cursor = p + 4
            for k in range(n):
                cursor = self.value(f'{path}[{k}]', element, cursor, end, depth + 1)
                if cursor < 0:
                    return -1
            return cursor
        if typ in self.flags:
            cursor = p
            if cursor + 2 > end:
                return -1
            while cursor + 2 <= end:
                ident = self.u(cursor)
                cursor += 2
                if ident == 0:
                    return cursor
                if ident >= self.name_count:
                    return -1
                self.name(ident)
            return -1
        if typ == 'Variant':
            if size < 6 or self.u(p) >= self.name_count or not (4 <= self.i(p + 2) <= size - 2):
                return -1
            inner = self.name(self.u(p))
            n = self.i(p + 2) + 2
            if n > 6:
                self.delimited(path + '.value', inner, p + 6, n - 6, depth + 1)
            return p + n
        if typ == 'SharedDataBuffer':
            if size < 4 or self.i(p) < 0 or self.i(p) > size - 4:
                return -1
            n = self.i(p)
            return p + 4 + n
        if typ == 'Guid' and size >= 16:
            return p + 16
        width = WIDTHS.get(typ, 0)
        kind = 'scalar'
        limit = -1
        if typ.startswith(('rRef:', 'raRef:')):
            width = 2
            kind = 'import'
            limit = self.import_count
        elif typ.startswith(('handle:', 'whandle:')):
            width = 4 if self.version != 2 or not typ.startswith('handle:') else 2
            kind = 'handle'
            limit = self.chunk_count
        elif typ in ('DataBuffer', 'serializationDeferredDataBuffer'):
            kind = 'buffer'
            limit = self.buffer_count
        elif typ in self.enums:
            width = 2
            kind = 'enum'
        if width and width > size:
            return -1
        if limit >= 0:
            raw = self.u(p) if width == 2 else self.i(p)
            if typ == 'DataBuffer':
                if raw > 0:
                    if raw > size - 4:
                        return -1
                    return p + 4 + raw
                if raw < 0:
                    raw = -raw
            if raw < 0 or raw > limit:
                return -1
            if kind == 'import' and raw:
                self.refs.append((path, typ, raw - 1, p, self.chunk_type, self.chunk_index))
            return p + width
        if width > 0:
            if kind == 'enum' or typ == 'CName':
                if self.u(p) >= self.name_count:
                    return -1
                self.name(self.u(p))
            return p + width
        if typ in ('String', 'NodeRef'):
            cursor = p
            if cursor >= end:
                return -1
            b = self.d[cursor]
            cursor += 1
            n = b & 63
            shift = 6
            utf8 = bool(b & 128)
            more = bool(b & 64)
            while more:
                if cursor >= end or shift > 27:
                    return -1
                nxt = self.d[cursor]
                cursor += 1
                n |= (nxt & 127) << shift
                shift += 7
                more = bool(nxt & 128)
            if n < 0 or n > (end - cursor) // (1 if utf8 else 2):
                return -1
            return cursor + n * (1 if utf8 else 2)
        if size < 3 or self.d[p] != 0:
            return -1
        stop = self.obj(path + '.', p, end, depth + 1)
        if stop < 0:
            return -1
        return stop

    def delimited(self, path, typ, p, size, depth):
        start_refs = len(self.refs)
        result = self.value(path, typ, p, p + size, depth)
        if result != p + size:
            del self.refs[start_refs:]
            self.opaque += 1
            self.opaque_fields.append((self.chunk_type, path, typ, size))

    def obj(self, prefix, p, end, depth):
        if p >= end or self.d[p] != 0:
            return -1
        p += 1
        while p + 2 <= end:
            ident = self.u(p)
            if ident == 0:
                return p + 2
            if end - p < 8 or ident >= self.name_count or self.u(p + 2) >= self.name_count:
                return -1
            size = self.i(p + 4) - 4
            if size < 0 or size > end - p - 8:
                return -1
            path = prefix + self.name(ident)
            typ = self.name(self.u(p + 2))
            p += 8
            self.delimited(path, typ, p, size, depth + 1)
            p += size
        return -1

    def run(self):
        for i in range(self.chunk_count):
            at = self.chunks + 24 * i
            pos = self.i(at + 12)
            size = self.i(at + 8)
            if pos < 0 or size < 0 or pos > self.length - size:
                raise ValueError('Invalid chunk span')
            type_name = self.name(self.u(at))
            self.chunk_type = type_name
            self.chunk_index = i
            stop = self.obj('', pos, pos + size, 0)
            if stop < 0:
                raise ValueError(f'Chunk {i} {type_name} failed')
            if stop != pos + size:
                raise ValueError(f'Chunk {i} {type_name} trailing {pos + size - stop} bytes')
        return self.refs


def cr2w_refs(data, enums, flags):
    walker = Walker(data, enums, flags)
    found = walker.run()
    return found, walker.opaque, walker.opaque_fields


def scan():
    install = read('fresh-install')
    fresh = read('fresh-imports')
    traces = read('classify-imports')
    meta = json.loads((HOME / 'structures/current.json').read_bytes())
    snapshot = meta['catalogs'][CAT]['snapshot']
    generation = meta['generation']
    need(install['catalog'] == fresh['catalog'] == traces['catalog'] == CAT, 'Wrong catalog')
    need(install['snapshot'] == fresh['snapshot'] == traces['snapshot'] == snapshot, 'Different stock snapshot')
    need(install['generation'] == fresh['generation'] == traces['generation'] == generation, 'Different structure generation')
    need(current(HOME, CAT).stem == CAT + '-' + snapshot, 'Catalog pointer changed')
    need(str(FRESH) == install['gameFolder'], 'Pinned stock folder changed')
    sources = {name: dict(file=name + '.json', sha256=digest(PLAN / (name + '.json')))
               for name in ('fresh-install', 'fresh-imports', 'classify-imports')}
    need(install['sources']['fresh-imports'] == sources['fresh-imports'], 'Fresh import link changed')
    atlases = {x['key']: x for x in fresh['missing'] if x['kind'] == 'inkatlas'}
    need(len(atlases) == 67 and all('depot:' + depot_id(x['path']) == k for k, x in atlases.items()),
         'Missing atlas set changed')
    need(all(traces['byID'].get(k) and len(traces['byID'][k]['slots']) == len(x['slots'])
             for k, x in atlases.items()), 'Import trace coverage changed')

    root_records = defaultdict(list)
    root_by_key = defaultdict(list)
    physical_owner = {}
    for key, x in sorted(atlases.items()):
        tr = traces['byID'][key]
        tr_slots = {tuple(ts[:6]): ts for ts in tr['slots']}
        need(len(tr_slots) == len(tr['slots']) == len(x['slots']), 'Import slot count differs ' + key)
        for fs0 in x['slots']:
            fs = tuple(fs0)
            need(fs in tr_slots, 'Fresh import slot differs ' + key)
            ts = tr_slots[fs]
            owner, sid, ordinal, pos, at, flag = fs
            bindings = ts[6]
            need(len(bindings) == 1, 'Unexpected root binding ' + key)
            first = bindings[0]
            need(first[0] == 0 and first[1] == 'inkWidgetLibraryResource' and
                 first[2].startswith('externalDependenciesForInternalItems['),
                 'Root dependency field changed ' + key)
            owner_path = traces['owners'].get(owner)
            need(owner_path, 'Missing owner path ' + owner)
            slot = dict(key=key, owner=owner, ownerPath=owner_path, sid=sid, ordinal=ordinal,
                        importIndex=pos, importOffset=at, flags=flag, field=first[2], fieldOffset=first[3])
            root_records[(sid, ordinal)].append(slot)
            root_by_key[key].append(slot)
            old = physical_owner.setdefault((sid, ordinal), owner)
            need(old == owner, 'Physical owner has two keys')
    need(len(physical_owner) == 134 and sum(map(len, root_records.values())) == 196,
         'Root dependency totals changed')

    folder = HOME / 'structures' / generation
    enums = set((folder / 'enums.txt').read_text('utf8').splitlines())
    flags_set = set((folder / 'flags.txt').read_text('utf8').splitlines())
    index = open_readonly(folder / 'index.sqlite')
    db = open_readonly(current(HOME, CAT))
    archives, streams = {}, {}
    authored = defaultdict(list)
    compiled = defaultdict(list)
    authored_only_refs = Counter()
    authored_only_items = set()
    authored_only_items_with_refs = 0
    authored_only_owners = set()
    built = Counter()
    authored_types = Counter()
    compiled_types = Counter()
    opaque_counts = Counter()
    opaque_fields_total = 0
    opaque_items = 0
    root_flags = Counter()
    owner_rows = []

    try:
        stock_sources = {r['id']: dict(r) for r in db.execute('SELECT * FROM sources')}
        for (sid, ordinal), slots in sorted(root_records.items()):
            owner = physical_owner[(sid, ordinal)]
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
            root_fields_by_path = defaultdict(list)
            for f in root_fields:
                root_fields_by_path[f[0]].append(f)
            for slot in slots:
                imp = header['imports'][slot['importIndex']]
                need('depot:' + depot_id(imp['path']) == slot['key'] and imp['path'] == atlases[slot['key']]['path'],
                     'Root import target changed ' + slot['key'])
                need(imp['flags'] == slot['flags'] == 4, 'Root import flag changed ' + slot['key'])
                matches = [f for f in root_fields_by_path.get(slot['field'], [])
                           if f[2] == slot['fieldOffset'] and f[4] == 'import' and f[6] == slot['importIndex']]
                need(len(matches) == 1, 'Decoded root field changed ' + slot['key'])
                root_flags[imp['flags']] += 1
            groups = {}
            for f in root_fields:
                m = re.fullmatch(r'libraryItems\[(\d+)\]\.(name|package|packageData)', f[0])
                if m:
                    groups.setdefault(int(m.group(1)), {})[m.group(2)] = f
            owner_items = 0
            owner_compiled_items = 0
            owner_authored_only_items = 0
            owner_authored_only_with_refs = 0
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
                for field, typ, imp_ix, offset, widget_type, widget_index in auth_refs:
                    target = auth_targets[imp_ix]
                    if target not in atlases:
                        continue
                    need(field == 'textureAtlas' and typ == 'raRef:inkTextureAtlas' and widget_type in WIDGET_TYPES,
                         'Unexpected authored atlas reference ' + owner)
                    need(auth_paths[imp_ix] == atlases[target]['path'], 'Authored import path changed ' + owner)
                    auth_counter[(widget_type, field, typ, target)] += 1
                    authored_witness = dict(owner=owner, ownerPath=traces['owners'][owner], sid=sid, ordinal=ordinal,
                                            item=item, itemName=item_name, widget=widget_index, widgetType=widget_type,
                                            field=field, type=typ, importIndex=imp_ix, offset=offset)
                    authored[target].append(authored_witness)
                    authored_types[widget_type] += 1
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
                    need(set(comp_paths) == set(auth_paths), 'Compiled import set differs ' + owner)
                    for ref in pkg['references']:
                        imp = pkg['imports'][ref['import']]
                        target = imp['target']
                        if target not in atlases:
                            continue
                        widget_type = pkg['objects'][ref['index']]['type']
                        need(ref['field'] == 'textureAtlas' and ref['type'] == 'raRef:inkTextureAtlas' and
                             widget_type in WIDGET_TYPES and imp['path'] == atlases[target]['path'],
                             'Unexpected compiled atlas reference ' + owner)
                        comp_counter[(widget_type, ref['field'], ref['type'], target)] += 1
                        compiled_witness = dict(owner=owner, ownerPath=traces['owners'][owner], sid=sid,
                                                ordinal=ordinal, item=item, itemName=item_name, widget=ref['index'],
                                                widgetType=widget_type, field=ref['field'], type=ref['type'],
                                                importIndex=ref['import'], offset=ref['offset'])
                        compiled[target].append(compiled_witness)
                        compiled_types[widget_type] += 1
                    need(auth_counter == comp_counter, 'Authored and compiled references differ ' + owner)
                    owner_compiled_items += 1
                    built['libraryItemsWithPackageData'] += 1
                else:
                    authored_only_items.add((sid, ordinal, item))
                    owner_authored_only_items += 1
                    built['libraryItemsWithoutPackageData'] += 1
                    if auth_counter:
                        authored_only_items_with_refs += 1
                        owner_authored_only_with_refs += 1
                        authored_only_owners.add(owner)
                        for (_, _, _, target), count in auth_counter.items():
                            authored_only_refs[target] += count
                owner_items += 1
            need(owner_items == len(groups), 'Library item count changed')
            built['libraryItems'] += owner_items
            owner_rows.append(dict(owner=owner, path=traces['owners'][owner], sid=sid, ordinal=ordinal,
                                   rootSlots=len(slots), items=owner_items, itemsWithPackageData=owner_compiled_items,
                                   itemsWithoutPackageData=owner_authored_only_items,
                                   authoredOnlyItemsWithAtlasRefs=owner_authored_only_with_refs))
    finally:
        for stream in streams.values():
            stream.close()
        index.close()
        db.close()

    by_id = {}
    for key, x in sorted(atlases.items()):
        auth_rows = authored.get(key, [])
        comp_rows = compiled.get(key, [])
        root_rows = root_by_key[key]
        owner_keys = sorted({slot['owner'] for slot in root_rows})
        item_keys = {(w['owner'], w['item']) for w in auth_rows}
        by_id[key] = dict(
            key=key, path=x['path'], cls='dual' if comp_rows else 'authored-only',
            rootSlots=len(root_rows), ownerCount=len(owner_keys),
            owners=[dict(key=o, path=traces['owners'][o]) for o in owner_keys],
            itemCount=len(item_keys), authoredRefs=len(auth_rows), compiledRefs=len(comp_rows),
            authoredOnlyRefs=authored_only_refs.get(key, 0),
            widgetTypes=dict(sorted(Counter(w['widgetType'] for w in auth_rows).items())),
            compiledWidgetTypes=dict(sorted(Counter(w['widgetType'] for w in comp_rows).items())),
            fields=sorted({w['field'] for w in auth_rows + comp_rows}),
            root=root_rows, authored=auth_rows, compiled=comp_rows,
            authoredOnly=[w for w in auth_rows if (w['sid'], w['ordinal'], w['item']) in authored_only_items])
    counts = dict(
        ids=len(atlases), rootDependencySlots=sum(len(v) for v in root_records.values()),
        widgetLibraries=len(physical_owner), libraryItems=built['libraryItems'],
        libraryItemsWithPackageData=built['libraryItemsWithPackageData'],
        libraryItemsWithoutPackageData=built['libraryItemsWithoutPackageData'],
        authoredRefs=sum(len(v) for v in authored.values()),
        compiledRefs=sum(len(v) for v in compiled.values()),
        authoredOnlyRefs=sum(authored_only_refs.values()),
        idsWithCompiledRefs=sum(bool(v) for v in compiled.values()),
        idsAuthoredOnly=sum(1 for v in by_id.values() if v['cls'] == 'authored-only'),
        idsWithAuthoredOnlyRefs=sum(1 for v in authored_only_refs.values() if v),
        authoredOnlyItemsWithAtlasRefs=authored_only_items_with_refs,
        authoredOnlyItemsWithoutAtlasRefs=len(authored_only_items) - authored_only_items_with_refs,
        authoredOnlyOwners=len(authored_only_owners),
        authoredWidgetTypes=dict(sorted(authored_types.items())),
        compiledWidgetTypes=dict(sorted(compiled_types.items())),
        opaqueAuthoredItems=opaque_items,
        opaqueAuthoredFields=opaque_fields_total,
        opaqueAuthoredTypes=dict(sorted(opaque_counts.items())),
        rootFlags=dict(sorted(root_flags.items())),
        fields=sorted({w['field'] for r in by_id.values() for w in r['authored'] + r['compiled']}))
    expected = dict(
        ids=67, rootDependencySlots=196, widgetLibraries=134, libraryItems=544,
        libraryItemsWithPackageData=528, libraryItemsWithoutPackageData=16,
        authoredRefs=667, compiledRefs=512, authoredOnlyRefs=155,
        idsWithCompiledRefs=61, idsAuthoredOnly=6, idsWithAuthoredOnlyRefs=7,
        authoredOnlyItemsWithAtlasRefs=11, authoredOnlyItemsWithoutAtlasRefs=5,
        authoredOnlyOwners=7,
        authoredWidgetTypes={'inkImageWidget': 650, 'inkLinePatternWidget': 16, 'inkMaskWidget': 1},
        compiledWidgetTypes={'inkImageWidget': 495, 'inkLinePatternWidget': 16, 'inkMaskWidget': 1},
        opaqueAuthoredItems=78, opaqueAuthoredFields=1096,
        opaqueAuthoredTypes={'LocalizationString': 1096},
        rootFlags={4: 196}, fields=['textureAtlas'])
    need(counts == expected, 'Unexpected atlas trace counts ' + str(counts))
    need(all(v['authoredRefs'] > 0 and v['fields'] == ['textureAtlas'] for v in by_id.values()),
         'Atlas without direct field evidence')
    scope = ('Stock 2.51 widget library packages on the pinned in-place reinstall. Every missing .inkatlas ID is '
             'directly referenced by textureAtlas fields in authored library items. Compiled REDpackage buffers '
             'confirm 512 references for 61 IDs; 6 IDs occur only in authored items without a compiled buffer. '
             'The requesting library items are known, but the selected screen, runtime activation and visible '
             'outcome remain unverified. No redirect or replacement is applied.')
    return dict(schema='edgedb.trace-inkatlas.1', catalog=CAT, snapshot=snapshot, generation=generation,
                build=install['build'], scope=scope, sources=sources, counts=counts,
                owners=owner_rows, byID=by_id)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    result = scan()
    compact = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    raw = (compact(result) + '\n').encode('utf8')
    payload_view = compact({k: result[k] for k in ('schema', 'catalog', 'snapshot', 'generation', 'scope',
                                                   'sources', 'counts', 'owners', 'byID')}).replace('<', r'\u003c')
    page = (ROOT / 'edgedb/inkatlas.html').read_text('utf8')
    html = page.replace('/*HUD*/', stylesheet()).replace('/*DATA*/', payload_view).encode('utf8')
    if args.check:
        need(OUT.read_bytes() == raw, 'Atlas trace evidence changed')
        need(TOUT.read_bytes() == html, 'Atlas trace reader changed')
    else:
        for target, blob in ((OUT, raw), (TOUT, html)):
            tmp = target.with_suffix(target.suffix + '.tmp')
            tmp.write_bytes(blob)
            tmp.replace(target)
    print(json.dumps(result['counts'], ensure_ascii=False, indent=1))
