"""Read-only REDpackage component decoder for stock entity and appearance files.

Offsets are relative to decoded bytes. Package object, name, import and handle
indices are zero based. Outer CR2W buffer pointers are one based. Keep root
table IDs separate from component IDs, even when they agree. A projected list
of components synthesized by a deserializer is not independent authoring evidence.
"""
from collections import Counter, defaultdict
from contextlib import closing
from functools import lru_cache
import json
from pathlib import Path
from struct import unpack_from
import zlib

from .headers import MAX_BLOCK
from .names import depot_id
from .storage import open_readonly

VERSION = 'component-packages-2'
ENTITY = 'entEntityTemplate'
APPEARANCE = 'appearanceAppearanceDefinition'
WIDGET = 'inkWidgetLibraryItem'
MAX_ITEMS = 65536
MAX_FIELDS = 250000


def _check(valid, reason):
    if not valid:
        raise ValueError(reason)


def package_slots(block):
    """Find compiledData on specific owner classes only. No buffer guessing."""
    _check(160 <= len(block) <= MAX_BLOCK and block[:4] == b'CR2W', 'Expected CR2W')
    _check(191 <= unpack_from('<I', block, 4)[0] <= 195, 'Unknown CR2W version')
    strings, names, chunks, buffers = [unpack_from('<II', block, 40 + i*12) for i in (0, 1, 4, 5)]
    for (start, count), step in zip((strings, names, chunks, buffers), (1, 8, 24, 24)):
        _check(not count or 160 <= start <= start+count*step <= len(block), 'Bad CR2W table bounds')
    _check(max(names[1], chunks[1], buffers[1]) <= MAX_ITEMS, 'Excessive CR2W table count')
    cache = {}

    def name(i):
        if i not in cache:
            _check(i < names[1], 'Bad CR2W name index')
            at = strings[0] + unpack_from('<I', block, names[0]+8*i)[0]
            stop = block.find(b'\0', at, min(sum(strings), at+65537))
            _check(stop >= 0, 'Bad CR2W string')
            cache[i] = block[at:stop].decode('utf8')
        return cache[i]

    def properties(i):
        _check(0 <= i < chunks[1], 'Bad CR2W component handle')
        typ, _, _, size, start = unpack_from('<HHIII', block, chunks[0]+24*i)
        stop = start + size
        _check(size >= 3 and 160 <= start < stop <= len(block) and block[start] == 0,
               'Bad CR2W owner chunk')
        pos = start+1
        props = {}
        while pos+2 <= stop:
            n = unpack_from('<H', block, pos)[0]
            if not n:
                return name(typ), props
            _check(pos+8 <= stop, 'Truncated CR2W field header')
            t, length = unpack_from('<HI', block, pos+2)
            _check(4 <= length <= stop-pos-4, 'Bad CR2W owner property')
            key = name(n)
            if key in ('name', 'id', 'compiledData', 'components'):
                _check(key not in props, 'Duplicate CR2W owner property')
                props[key] = (name(t), pos+8, length-4)
            pos += length+4
        raise ValueError('Missing CR2W property terminator')

    def object_name(props):
        if 'name' in props:
            kind, at, size = props['name']
            if kind == 'CName' and size == 2:
                return name(unpack_from('<H', block, at)[0])

    slots = []
    previous = 0
    for chunk in range(chunks[1]):
        raw = chunks[0]+24*chunk
        owner = name(unpack_from('<H', block, raw)[0])
        if owner not in (ENTITY, APPEARANCE):
            continue
        size, offset = unpack_from('<II', block, raw+8)
        _check(offset >= previous, 'Overlapping package owners')
        previous = offset+size
        _, props = properties(chunk)
        if 'compiledData' not in props:
            continue
        kind, pos, length = props['compiledData']
        slot = dict(chunk=chunk, owner=owner, name=object_name(props), pointerOffset=pos)
        if kind == 'serializationDeferredDataBuffer' and length == 2:
            pointer = unpack_from('<H', block, pos)[0]
        elif kind == 'DataBuffer' and length >= 4:
            marker = unpack_from('<I', block, pos)[0]
            if marker in (0, 0x80000000):
                continue
            if marker & 0x80000000:
                _check(length == 4, 'Invalid external package pointer')
                pointer = marker & 0x7fffffff
            else:
                _check(length == 4+marker, 'Invalid inline package length')
                slot.update(inline=block[pos+4:pos+length], size=marker)
                pointer = 0
        else:
            raise ValueError('Unsupported compiledData type')
        if pointer:
            _check(pointer <= buffers[1], 'Bad compiledData buffer index')
            flags, _, offset, stored, raw = unpack_from('<IIIII', block, buffers[0]+24*(pointer-1))
            slot.update(flags=flags, offset=offset, stored=stored, size=raw)
        elif 'inline' not in slot:
            continue
        if 'components' in props:
            kind, at, size = props['components']
            _check(kind.startswith('array:handle:') and size >= 4, 'Unsupported components array')
            count = unpack_from('<I', block, at)[0]
            _check(count <= MAX_ITEMS and size == 4+4*count, 'Invalid components array')
            slot['authored'] = []
            for j in range(count):
                handle = unpack_from('<I', block, at+4+4*j)[0]
                if not handle:
                    continue
                cls, fields = properties(handle-1)
                ident = None
                if 'id' in fields:
                    kind, p, n = fields['id']
                    if kind == 'CRUID' and n == 8:
                        ident = str(unpack_from('<Q', block, p)[0])
                slot['authored'].append(dict(chunk=handle-1, type=cls, name=object_name(fields), id=ident))
        slot['buffer'] = pointer
        slots.append(slot)
    return slots


def compare_components(objects, authored):
    """Compare only within one owner by nonzero CRUID. Preserve aliases."""
    def group(rows):
        groups = defaultdict(list)
        for row in rows:
            if row.get('id') not in (None, '0', 0):
                groups[str(row['id'])].append(row)
        return groups
    by_id = group(authored or [])
    compiled = group(row for row in objects if row['root'])
    matched = set()
    for obj in objects:
        if not obj['root']:
            continue
        ident = obj['id']
        if authored is None:
            obj['comparison'] = 'no-authored-array'
        elif ident in (None, '0'):
            obj['comparison'] = 'unknown-id'
        elif len(compiled[ident]) > 1 or len(by_id[ident]) > 1:
            obj['comparison'] = 'ambiguous'
        elif not by_id[ident]:
            obj['comparison'] = 'compiled-only'
        else:
            other = by_id[ident][0]
            matched.add(other['chunk'])
            obj['authoredChunk'] = other['chunk']
            obj['comparison'] = ('type-mismatch' if obj['type'] != other['type'] else
                                 'name-mismatch' if obj['name'] != other['name'] else 'matched')
    return [r for r in (authored or []) if r['chunk'] not in matched]


@lru_cache(65536)
def _key(path):
    return 'depot:' + depot_id(path)


def read_package(data, owner=ENTITY, *, authored=None):
    """Decode one bounded package. Capture offsets, paths, handles and import slots.

    The owner's schema selects UTF-8 paths for entity templates or unsigned
    depot IDs for appearance definitions. Widget library items use UTF-8
    paths and do not serialize entity IDs. Unknown payloads stay unbound.
    """
    _check(owner in (ENTITY, APPEARANCE, WIDGET), 'Unsupported package owner')
    _check(28 <= len(data) <= MAX_BLOCK, 'Bad package length')
    version, flags, sections, count = unpack_from('<BBHI', data)
    _check(version in (2, 3, 4) and sections in (6, 7), 'Unsupported REDpackage header')
    if sections == 7:
        _check(len(data) >= 36, 'Truncated package header')
        r0, r1, n0, n1, c0, c1 = unpack_from('<6I', data, 8)
        extra = 32
    else:
        r0 = r1 = 0
        n0, n1, c0, c1 = unpack_from('<4I', data, 8)
        extra = 24
    if owner == WIDGET:
        entity,roots,base=-1,count,extra
        _check(version==4 and roots==1,'Unsupported widget package header')
    else:
        entity, roots = unpack_from('<hH', data, extra)
        base = extra+4+8*roots
    _check(0 == r0 <= r1 <= n0 <= n1 <= c0 <= c1 <= len(data)-base, 'Invalid package sections')
    _check(r1%4 == (n1-n0)%4 == (c1-c0)%8 == 0, 'Bad package descriptor width')
    _check(max(r1//4, (n1-n0)//4, (c1-c0)//8) <= MAX_ITEMS, 'Package count exceeds budget')
    _check(count == roots <= (c1-c0)//8 and -1 <= entity < roots, 'Invalid package root count')
    root_ids = () if owner==WIDGET else unpack_from(f'<{roots}Q', data, extra+4)
    imports, names, chunks = [], [], []
    for at in range(base, base+r1, 4):
        bits = unpack_from('<I', data, at)[0]
        pos, size = base+(bits & 0x7fffff), (bits >> 23) & 255
        _check(base+r1 <= pos < pos+size <= base+n0, 'Bad package import bounds')
        if owner == APPEARANCE:
            _check(size == 8, 'Expected 64-bit appearance depot ID')
            path = None
            key = 'depot:' + str(unpack_from('<Q', data, pos)[0])
        else:
            path = data[pos:pos+size].decode('utf8')
            _check('\0' not in path, 'Null in entity package import')
            key = _key(path)
        imports.append(dict(target=key, path=path, sync=bool(bits >> 31), offset=pos))
    for at in range(base+n0, base+n1, 4):
        bits = unpack_from('<I', data, at)[0]
        pos, size = base+(bits & 0xffffff), bits >> 24
        if owner==WIDGET:
            # Two stock Ink tables contain 285-byte names whose one-byte
            # length is 29. Require independent agreement with the next
            # offset, the first terminator and the encoded low byte.
            end = base+c0 if at+4==base+n1 else base+(unpack_from('<I',data,at+4)[0] & 0xffffff)
            _check(base+n1<=pos<end<=base+c0 and (end-pos)%256==size
                   and data.find(b'\0',pos,end)==end-1,'Bad widget name boundary')
            size=end-pos
        _check(base+n1 <= pos < pos+size <= base+c0 and data[pos+size-1] == 0, 'Bad package name')
        names.append(data[pos:pos+size-1].decode('utf8'))
    previous = base+c1-1
    for at in range(base+c0, base+c1, 8):
        kind, pos = unpack_from('<II', data, at)
        pos += base
        _check(kind < len(names) and previous < pos <= len(data)-2, 'Bad package object')
        chunks.append((names[kind], pos))
        previous = pos
    objects, refs, handles = [], [], []
    issues, unhandled = Counter(), Counter()
    budget = MAX_FIELDS
    descriptors = []
    bound = set()
    sizes = dict(CName=2, CRUID=8, Bool=1, Int8=1, Uint8=1, Int16=2, Uint16=2, Int32=4,
                 Uint32=4, Int64=8, Uint64=8, Float=4, Double=8, TweakDBID=8, ResourcePath=8,
                 gameMountingSlotRole=2)
    # In this layout only, these arrays use packed records instead of field tables.
    packed = {'array:Vector3': 12, 'array:Quaternion': 16,
              'array:worldCompiledEffectPlacementInfo': 4, 'array:worldCompiledEffectEventInfo': 32}

    def read_class(start, stop, scope, depth, cls, strict=False, exact=True):
        nonlocal budget
        if depth > 16 or start+2 > stop:
            if strict:
                raise ValueError('Truncated package object')
            return
        count = unpack_from('<H', data, start)[0]
        min_size = 2 + 8*count
        if start+min_size > stop or (not count and exact and start+2 != stop):
            if strict:
                raise ValueError('Invalid package field table')
            return
        budget -= count+1
        _check(budget >= 0, 'Package field budget exceeded')
        props = []
        previous = min_size-1
        for pos in range(start+2, start+min_size, 8):
            n, t, offset = unpack_from('<HHI', data, pos)
            if (n >= len(names) or t >= len(names) or not previous < offset <= stop-start
                    or (not props and offset != min_size)):
                if strict:
                    raise ValueError('Invalid package field descriptor')
                return
            previous = offset
            props.append((names[n], names[t], start+offset))
        end = start+min_size
        for j, (name, typ, pos) in enumerate(props):
            last = j+1 == count
            limit = stop if last else props[j+1][2]
            path = scope + '.' + name if scope else name
            if cls == 'worldCompiledEffectInfo' and flags == 2 and typ in packed:
                _check(pos+4 <= limit, 'Truncated packed effect array')
                end = pos+4 + unpack_from('<I', data, pos)[0]*packed[typ]
                _check(end <= limit and (last and not exact or end == limit), 'Invalid packed effect array')
            else:
                end = value(typ, pos, limit, path, depth+1, exact or not last)
            length = limit-pos if exact or not last else (end-pos if end is not None else None)
            descriptors.append((index, path, typ, pos, length))
            if strict and name in ('name', 'id'):
                if name == 'id' and typ == 'CRUID':
                    _check(limit-pos == 8, 'Bad package object CRUID size')
                    obj['id'] = str(unpack_from('<Q', data, pos)[0])
                    obj['idOffset'] = pos
                if name == 'name' and typ == 'CName':
                    _check(limit-pos == 2, 'Bad package object name size')
                    ni = unpack_from('<H', data, pos)[0]
                    _check(ni < len(names), 'Bad package object name')
                    obj['name'] = names[ni]
        return end

    def value(typ, pos, stop, path, depth, exact):
        nonlocal budget
        if depth > 16 or len(path) > 2048:
            raise ValueError('Package nesting limit exceeded')
        ref = typ.startswith(('rRef:', 'raRef:'))
        handle = typ.startswith(('handle:', 'whandle:'))
        if ref or handle:
            width = 2 if ref or (version == 2 and typ.startswith('handle:')) else 4
            if pos+width > stop or (exact and pos+width != stop):
                issues['bad-reference-size'] += 1
                return
            pointer = unpack_from('<h' if width == 2 else '<i', data, pos)[0]
            if pointer != -1:
                if not 0 <= pointer < (len(imports) if ref else len(chunks)):
                    issues['bad-reference-index'] += 1
                else:
                    entry = dict(index=index, field=path, type=typ, offset=pos)
                    if ref:
                        entry['import'] = pointer
                        refs.append(entry)
                        bound.add(pointer)
                    else:
                        entry['object'] = pointer
                        handles.append(entry)
            return pos+width
        if typ.startswith('array:') and pos+4 <= stop:
            count = unpack_from('<I', data, pos)[0]
            cursor = pos+4
            subtype = typ[6:]
            if subtype in sizes and exact and cursor+count*sizes[subtype] == stop:
                return stop
            if count > MAX_ITEMS or count > stop-cursor:
                unhandled[typ] += 1
                return
            budget -= count
            _check(budget >= 0, 'Package array budget exceeded')
            for k in range(count):
                cursor = value(subtype, cursor, stop, f'{path}[{k}]', depth+1, exact and k+1 == count)
                if cursor is None:
                    unhandled[typ] += 1
                    return
            return cursor
        if typ in sizes and pos+sizes[typ] <= stop and (typ != 'TweakDBID' or version == 4):
            return pos+sizes[typ]
        if exact and stop-pos <= 9:
            return stop
        end = read_class(pos, stop, path, depth, typ, exact=exact)
        if end is None and exact:
            unhandled[typ] += 1
        return end

    for index, (kind, start) in enumerate(chunks):
        stop = chunks[index+1][1] if index+1 < len(chunks) else len(data)
        root = index < roots
        obj = dict(index=index, type=kind, name=None, id=None, root=root, offset=start,
                   rootId=str(root_ids[index]) if root and root_ids else None, status='nested')
        read_class(start, stop, '', 0, kind, strict=True)
        if root and owner==WIDGET:
            _check(kind=='inkWidgetLibraryItemInstance','Unexpected widget package root')
            obj['status']='widget'
        elif root:
            obj['rootOffset'] = extra+4+8*index
            if index == entity:
                obj['status'] = 'entity'
            elif obj['id'] in (None, '0') or obj['rootId'] == '0':
                obj['status'] = 'unknown-id'
            elif obj['id'] == obj['rootId']:
                obj['status'] = 'id-agrees'
            else:
                obj['status'] = 'id-mismatch'
        objects.append(obj)
    # Writers queue root components first. Verify that handle reachability
    # supports the proposed boundary before using it to associate CRUIDs.
    if owner==WIDGET:
        unmatched=[]
    elif {h['object'] for h in handles} != set(range(roots, len(chunks))):
        issues['uncertain-root-order'] += 1
        for obj in objects:
            if obj['root']:
                obj['status'] = 'unverified-root'
                obj['comparison'] = 'unknown'
                obj['rootId'] = None
                obj.pop('rootOffset', None)
        unmatched = list(authored or [])
    else:
        unmatched = compare_components(objects, authored)
    return dict(version=version, flags=flags, entity=entity, roots=roots, fields=len(descriptors),
                descriptors=descriptors,
                objects=objects, imports=imports, references=refs, handles=handles,
                issues=dict(issues), unhandled=dict(unhandled), unboundImports=len(imports)-len(bound),
                unmatchedAuthored=unmatched)


def _unpack(blob):
    decoder = zlib.decompressobj()
    decoded = decoder.decompress(blob, MAX_BLOCK+1)
    _check(len(decoded) <= MAX_BLOCK and decoder.eof and not decoder.unused_data, 'Corrupt package record')
    return json.loads(decoded)


def _version(db):
    row = db.execute("SELECT v FROM meta WHERE k='version'").fetchone()
    return row and row[0] == VERSION


def _empty(status, recovery=None):
    return dict(status=status, recovery=recovery, coverage={}, compiled=[], references=[],
                properties=[], handles=[], packages=[], diagnostics=[], total=0, nextOffset=None)


def _validate_page(limit, offset):
    _check(type(limit) is int and 1 <= limit <= 1000 and type(offset) is int and 0 <= offset < 2**63,
           'Use a nonnegative offset and a limit from 1 to 1000')


def _expand_ref(item, ref, origin):
    imp = item['imports'][ref['import']]
    obj = item['objects'][ref['index']]
    return dict(**origin, **ref, target=imp['target'], path=imp['path'], sync=imp['sync'],
                importOffset=imp['offset'], objectType=obj['type'], objectName=obj['name'], id=obj['id'])


_RECOVERY = 'Rebuild the pinned component index with python tools/index_packages.py.'


def read_compiled(home, catalog, snapshot, sid, ordinal, chunk=None, *, limit=200, offset=0):
    """Read one provider or owner from the pinned sidecar. No game access.

    Coverage is provider-wide. Totals and pages apply to the selected owner(s).
    The same offset and limit are applied independently to each output list.
    """
    _validate_page(limit, offset)
    path = Path(home)/'structures'/'packages.sqlite'
    if not path.is_file():
        return _empty('unavailable', _RECOVERY)
    with closing(open_readonly(path)) as db:
        if not _version(db):
            return _empty('incompatible', _RECOVERY)
        row = db.execute('SELECT snapshot, result, status, coverage, issues FROM owners JOIN results '
                         'USING(result) WHERE catalog=? AND sid=? AND ordinal=?',
                         (catalog, sid, ordinal)).fetchone()
        if not row:
            return _empty('not-indexed')
        if row['snapshot'] != snapshot:
            return _empty('snapshot-mismatch', _RECOVERY)
        response = _empty(row['status'])
        response.update(coverage=json.loads(row['coverage']), issues=json.loads(row['issues']), version=VERSION)
        if row['status'] in ('partial', 'failed'):
            response['recovery'] = 'Inspect the package diagnostics and unbound imports before relying on this file.'
        sql = ('SELECT id,chunk,buffer,appearance,owner,pointer,raw,sha,objects,refs,fields,handles,issue '
               'FROM packages WHERE result=?')
        params = (row['result'],)
        if chunk is not None:
            sql += ' AND chunk=?'
            params += (chunk,)
        totals = Counter(compiled=0, references=0, properties=0, handles=0, packages=0)
        for slot in db.execute(sql+' ORDER BY chunk', params):
            origin = {k: slot[k] for k in ('chunk', 'buffer', 'appearance')}
            if offset <= totals['packages'] < offset+limit:
                response['packages'].append(dict(**origin, owner=slot['owner'], pointerOffset=slot['pointer'],
                                                 size=slot['raw'], sha=slot['sha'], issue=slot['issue'],
                                                 objects=slot['objects'], references=slot['refs'],
                                                 fields=slot['fields'], handles=slot['handles']))
            totals['packages'] += 1
            data = None
            for dest, count, source in (('compiled', 'objects', 'objects'), ('references', 'refs', 'references'),
                                        ('properties', 'fields', 'descriptors'), ('handles', 'handles', 'handles')):
                start = max(0, offset-totals[dest])
                stop = min(slot[count], offset+limit-totals[dest])
                totals[dest] += slot[count]
                if start >= stop:
                    continue
                if data is None:
                    data = _unpack(db.execute('SELECT payload FROM packages WHERE id=?', (slot['id'],)).fetchone()[0])
                    if data['unhandled'] or data['issues'] or data['unboundImports']:
                        response['diagnostics'].append(dict(**origin, opaqueTypes=data['unhandled'],
                                                            issues=data['issues'], unboundImports=data['unboundImports']))
                for item_index, record in enumerate(data[source][start:stop], start):
                    if dest == 'references':
                        entry = _expand_ref(data, record, origin)
                        entry['referenceIndex'] = item_index
                    elif dest == 'properties':
                        index, field, typ, at, size = record
                        entry = dict(**origin, index=index, field=field, type=typ, offset=at, size=size)
                    else:
                        entry = dict(**origin, **record)
                    response[dest].append(entry)
        if chunk is not None and not totals['packages'] and response['status'] != 'failed':
            response['status'] = 'none'
        response.update(total=totals['compiled'], totals=dict(totals))
        if offset+limit < max(totals.values()):
            response['nextOffset'] = offset+limit
        return response


def package_users(home, catalog, snapshot, target, *, limit=100, offset=0):
    """Reverse exact typed fields only. The signed storage key preserves all 64 bits."""
    _validate_page(limit, offset)
    target = str(target)
    if target.isascii() and target.isdecimal():
        target = 'depot:'+target
    key = target[6:]
    _check(target.startswith('depot:') and key.isascii() and key.isdecimal() and len(key) <= 20
           and str(int(key)) == key and int(key) < 2**64, 'Expected an unsigned decimal depot ID')
    path = Path(home)/'structures'/'packages.sqlite'
    if not path.is_file():
        return _empty('unavailable', _RECOVERY)
    with closing(open_readonly(path)) as db:
        if not _version(db):
            return _empty('incompatible', _RECOVERY)
        row = db.execute('SELECT snapshot FROM owners WHERE catalog=? LIMIT 1', (catalog,)).fetchone()
        if not row or row['snapshot'] != snapshot:
            return _empty('snapshot-mismatch', _RECOVERY)
        rows = db.execute('SELECT p.id,p.chunk,p.buffer,p.appearance,o.k,o.sid,o.ordinal,u.occurrences '
                          'FROM uses u JOIN packages p ON p.id=u.package '
                          'JOIN owners o INDEXED BY owner_result ON o.result=p.result '
                          'WHERE u.target=? AND o.catalog=? ORDER BY o.sid,o.ordinal,p.chunk',
                          (int(key)-2**63, catalog))
        refs, total = [], 0
        for row in rows:
            start, stop = max(0, offset-total), min(row['occurrences'], offset+limit-total)
            total += row['occurrences']
            if start >= stop:
                continue
            item = _unpack(db.execute('SELECT payload FROM packages WHERE id=?', (row['id'],)).fetchone()[0])
            origin = {k: row[k] for k in ('chunk', 'buffer', 'appearance', 'k', 'sid', 'ordinal')}
            matching = [(i, r) for i, r in enumerate(item['references'])
                        if item['imports'][r['import']]['target'] == target]
            _check(len(matching) == row['occurrences'], 'Broken reverse reference count')
            refs.extend(dict(**_expand_ref(item, ref, origin), referenceIndex=i)
                        for i, ref in matching[start:stop])
        return dict(status='decoded', recovery=None, version=VERSION, total=total, references=refs,
                    nextOffset=offset+limit if offset+limit < total else None)
