"""Read only stock archive/pc/{content,ep1} indexes. No game payload extraction."""
import ctypes
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import stat

from .storage import Build, INDEXES

PARSER = "rdar12-1"
MIN_FREE = 2 * 1024 ** 3


def _state(s):
    return [s.st_size, s.st_mtime_ns, s.st_dev, s.st_ino]


def stamp(path):
    return _state(path.stat())


def _local(path):
    """Preserve the lexical path so each component can be inspected in order."""
    path = Path(path)
    if '..' in path.parts or str(path).startswith(('\\\\', '//')) or (path.drive and not path.root):
        raise ValueError('Choose a local game path without redirects or parent traversal')
    path = path.absolute()
    if os.name == 'nt' and (path.drive.startswith('\\\\') or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 4):
        raise ValueError('Choose a local game path')
    return path


def _inspect(path, *, directory=False):
    """Check each parent before visiting its children, including the selected root."""
    for part in [*reversed(path.parents), path]:
        if os.name == 'nt':
            # Windows lstat can follow reparse tags other than name surrogates.
            flags = ctypes.windll.kernel32.GetFileAttributesW(str(part))
            if flags == -1:
                raise ctypes.WinError()
            if flags & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError('Redirected game input '+str(part))
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('Redirected game input '+str(part))
        is_dir = directory or part != path
        if not (stat.S_ISDIR(info.st_mode) if is_dir else stat.S_ISREG(info.st_mode)):
            raise ValueError('Unexpected game input type '+str(part))
    return info


def game_root(root):
    root = _local(root)
    _inspect(root, directory=True)
    return root


def version(exe):
    exe = _local(exe)
    try:
        _inspect(exe)
    except FileNotFoundError:
        return 'unknown'
    if os.name != 'nt':
        return 'unknown'
    api = ctypes.WinDLL('version')
    n = api.GetFileVersionInfoSizeW(str(exe), None)
    if not n:
        return 'unknown'
    raw = ctypes.create_string_buffer(n)
    data = ctypes.POINTER(ctypes.c_uint32)()
    size = ctypes.c_uint32()
    if (not api.GetFileVersionInfoW(str(exe), 0, n, raw)
            or not api.VerQueryValueW(raw, '\\', ctypes.byref(data), ctypes.byref(size))
            or size.value < 16 or data[0] != 0xFEEF04BD):
        return 'unknown'
    # The game's third component can exceed 16 bits. Prefer its full version string.
    translation = ctypes.POINTER(ctypes.c_uint16)()
    if api.VerQueryValueW(raw, r'\VarFileInfo\Translation', ctypes.byref(translation),
                         ctypes.byref(size)) and size.value >= 4:
        key = fr'\StringFileInfo\{translation[0]:04x}{translation[1]:04x}\FileVersion'
        value = ctypes.c_wchar_p()
        if api.VerQueryValueW(raw, key, ctypes.byref(value), ctypes.byref(size)) and value.value:
            return value.value.strip()
    return 'fixed-' + '.'.join(str(x) for i in (2, 3) for x in (data[i] >> 16, data[i] & 0xffff))


def approved(build):
    profiles=json.loads(Path(__file__).with_name('game-builds.json').read_bytes())
    if build not in profiles:
        raise ValueError('Unregistered game build. An official inventory and verified local file list are required.')
    return profiles[build]


def game_input(root,relative,expected):
    if Path(relative).anchor or '..' in Path(relative).parts or ':' in relative:
        raise ValueError('Invalid game input '+relative)
    path=_local(root)/relative
    try:
        state=_state(_inspect(path))
    except FileNotFoundError as error:
        raise ValueError('Missing game input '+relative) from error
    if state[0]!=expected[0]:
        raise ValueError('Different game file size '+relative)
    return state


def manifest(root):
    """Read build metadata and file stamps only. verify_game checks file contents."""
    root=game_root(root)
    exe=root/'bin/x64/Cyberpunk2077.exe'
    try:
        _inspect(root/'archive/pc/content', directory=True)
        _inspect(exe)
    except FileNotFoundError as error:
        raise ValueError('Expected archive/pc/content and bin/x64/Cyberpunk2077.exe under the selected game root') from error
    build=version(exe)
    profile=approved(build)
    files={}
    extras={}
    for relative,expected in profile['files'].items():
        approved_archive=relative.startswith(('archive/pc/content/','archive/pc/ep1/')) and relative.endswith('.archive')
        approved_cache=relative in ('r6/cache/final.redscripts','r6/cache/tweakdb.bin','r6/cache/tweakdb_ep1.bin')
        if '..' in relative or chr(92) in relative or not (approved_cache or approved_archive and relative.count('/')==3):
            raise ValueError('Invalid input in game file list')
        state=game_input(root,relative,expected)
        if approved_archive:
            files[relative[len('archive/pc/'):]]=state
        else:
            extras[relative.split('/')[-1]]=state
    if not files:
        raise ValueError('No stock archives found')
    return dict(parser=PARSER,build=build,archives=files,unparsedCaches=extras)


def verify_game(root,inputs,dictionaries=()):
    root=game_root(root)
    profile=approved(inputs['build'])
    if any(list(item) not in profile['dictionaries'] for item in dictionaries):
        raise ValueError('Unregistered dictionary. Only the reviewed stock path dictionary is accepted.')
    for relative,(size,digest) in profile['files'].items():
        path=root/relative
        expected=(inputs['archives'][relative.removeprefix('archive/pc/')] if relative.startswith('archive/pc/') else
                  inputs['unparsedCaches'][path.name])
        if game_input(root,relative,(size,digest))!=expected or content_digest(path,tuple(expected))!=digest:
            raise ValueError('Game file differs from the accepted baseline '+relative)


def content_digest(path,state):
    """Always read the file. A same-size rewrite can preserve every stamp field."""
    path=_local(path)
    def check(info):
        if tuple(_state(info))!=tuple(state):
            raise ValueError('File changed during game verification')
    check(_inspect(path))
    with path.open('rb') as stream:
        check(os.fstat(stream.fileno()))
        actual=file_digest(stream,'sha256').hexdigest()
        check(os.fstat(stream.fileno()))
    check(_inspect(path))
    return actual


def check_space(home):
    if shutil.disk_usage(home).free < MIN_FREE:
        raise OSError('Less than 2 GiB free. Staging paused before publication.')


def dictionary_identity(paths):
    result = []
    for path in paths:
        path = _local(path)
        result.append([path.name, content_digest(path, _state(_inspect(path)))])
    return result


def ingest_names(db, paths, origins):
    from .names import iter_names, depot_id
    if not paths:
        return
    required = {row[0] for row in db.execute('SELECT DISTINCT k FROM providers')}
    required.update(row[0] for row in db.execute('SELECT DISTINCT dst FROM edges'))
    for path, (label, sha) in zip(paths, origins, strict=True):
        _inspect(_local(path))
        origin = label + '@' + sha
        def candidates(origin=origin, path=path):
            for name in iter_names(path):
                key = 'depot:' + depot_id(name)
                if key in required:
                    yield key, name, origin
        with db:
            db.executemany('INSERT OR IGNORE INTO names VALUES (?,?,?)', candidates())


def append_rows(db, sid, name, stats, archive):
    # Preserve separate reference occurrences even when several rows share a path ID.
    unique = set()
    edge_count = 0
    def providers():
        nonlocal edge_count
        for i, key, digest, lo, hi, stored, raw, first, end in archive.rows:
            unique.add(key)
            edge_count += end - first
            if edge_count > len(archive.dependencies) * 4:
                raise ValueError('Excessive overlapping dependency spans')
            if end > first:
                db.executemany('INSERT INTO edges(src,dst,sid,ordinal,pos) VALUES (?,?,?,?,?)',
                    (('depot:' + key, 'depot:' + archive.dependencies[pos], sid, i, pos)
                     for pos in range(first, end)))
            yield 'depot:' + key, sid, i, digest, stored, raw, lo, hi, first, end
    with db:
        db.executemany('INSERT INTO providers VALUES (?,?,?,?,?,?,?,?,?,?)', providers())
        db.execute('INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)',
                   (sid, name, json.dumps(stats), archive.header_sha256, archive.index_sha256,
                    archive.size, len(archive.rows), len(unique), len(archive.dependencies)))


def scan(home, catalog, root, dictionaries=(), *, clean=False, pause_after=None, progress=None, headers=()):
    from .rdar import read_archive
    from .headers import MAX_PILOT, VERSION, index_headers
    from .query import typed
    if catalog == 'demo':
        raise ValueError('demo is reserved for the synthetic catalog')
    root = game_root(root)
    inputs = manifest(root)
    dictionaries = [Path(p) for p in dictionaries]
    origins = dictionary_identity(dictionaries)
    verify_game(root,inputs,origins)
    inputs['dictionaries'] = origins
    selection = sorted({typed(k) for k in headers})
    if selection:
        if len(selection) > MAX_PILOT:
            raise ValueError('Header pilot limited to 32 unique IDs')
        inputs['headers'] = [VERSION,selection]
    files = inputs['archives']
    with Build(home, catalog, inputs, clean=clean) as job:
        db = job.db
        resumed = db.execute('SELECT count(*) FROM sources').fetchone()[0]
        for sid, (name, info) in enumerate(files.items(), 1):
            check_space(home)
            path = root / 'archive' / 'pc' / name
            try:
                _inspect(path)
                archive = read_archive(path)
                if stamp(path) != info:
                    raise ValueError('File changed while scanning')
                saved = db.execute('SELECT header,idx FROM sources WHERE id=?', (sid,)).fetchone()
                if saved:
                    if saved != (archive.header_sha256, archive.index_sha256):
                        raise ValueError('Index changed since checkpoint. Rebuild with --clean')
                else:
                    append_rows(db, sid, name, info, archive)
                del archive
            except (ValueError, OSError) as exc:
                raise ValueError(f'{name} at archive {sid} of {len(files)}: {exc}') from exc
            if progress:
                progress(sid, name, bool(saved))
            if pause_after and sid >= pause_after:
                return {'paused': True, 'checkpoint': sid, 'resumed': resumed}
        if progress:
            progress(len(files), 'Building indexes and matching names', False)
        for sql in INDEXES:
            db.execute(sql)
        # Never reuse names or imports from a failed final input check.
        with db:
            db.execute('DELETE FROM names')
            if selection:
                db.execute('DELETE FROM edges WHERE label IS NOT NULL')
        ingest_names(db, dictionaries, origins)
        rows, distinct = db.execute('SELECT count(*),count(distinct k) FROM providers').fetchone()
        total, per_source = db.execute('SELECT sum(total),sum(distinctIds) FROM sources').fetchone()
        edges = db.execute('SELECT count(*) FROM edges').fetchone()[0]
        expected = db.execute('SELECT sum(depHi-depLo) FROM providers').fetchone()[0]
        if rows != total or edges != (expected or 0):
            raise ValueError('Archive count reconciliation failed')
        receipts = db.execute('SELECT name,header,idx FROM sources ORDER BY id').fetchall()
        inspected = {}
        if selection:
            with db:
                inspected = index_headers(db, root / 'archive' / 'pc', selection)
            receipts.append(inspected)
        named = db.execute('SELECT count(DISTINCT k) FROM names n WHERE EXISTS '
                           '(SELECT 1 FROM providers p WHERE p.k=n.k)').fetchone()[0]
        build = inputs['build']
        examples = []
        for title, path in [('Vendor entity',r'base\characters\entities\service\service__vendor_ma.ent'),
                            ('SMG combat animations',r'base\animations\npc\gameplay\man_average\gang\smg\ma_gang_smg_action_combat.anims')]:
            from .names import depot_id
            key = 'depot:' + depot_id(path)
            if db.execute('SELECT 1 FROM providers WHERE k=?', (key,)).fetchone():
                examples.append({'label': title, 'key': key})
        if not examples:
            examples = [{'label': 'Sample resource', 'key': row[0]} for row in db.execute(
                'SELECT k FROM providers ORDER BY k LIMIT 1')]
        info = dict(title='Stock · ' + build, kind='stock', build=build, rows=rows, distinct=distinct,
                    sources=len(files), named=named, edges=edges, issues=0, scenarios=[], profiles=[],
                    examples=examples, perArchiveDistinct=per_source, repeats=rows-per_source,
                    parser=PARSER, dictionaries=origins, unparsedCaches=list(inputs['unparsedCaches']),
                    scope='Stock content and ep1 archive indexes only. Dependency spans are raw archive metadata. '
                          'Field references, runtime callers and load precedence are unverified.')
        if inspected:
            imports = sum(item['imports'] for item in inspected.values())
            info.update(headers=inspected, headerParser=VERSION, rdarEdges=edges,
                        edges=edges+imports, imports=imports,
                        scope=f'Stock archive indexes plus {len(inspected)} selected CR2W headers. '
                              'Property bindings and runtime activation are unverified.')
            included = {example['key'] for example in examples}
            for key in selection:
                if key not in included:
                    row = db.execute('SELECT name FROM names WHERE k=? LIMIT 1',(key,)).fetchone()
                    examples.append({'key':key,'label':row[0].split('\\')[-1] if row else key})
            gaps = db.execute("SELECT DISTINCT dst FROM edges e WHERE verb='imports' AND "
                              "NOT EXISTS (SELECT 1 FROM providers p WHERE p.k=e.dst) ORDER BY dst").fetchall()
            info['missingImports'] = len(gaps)
            for (key,) in gaps[:3]:
                path = db.execute('SELECT name FROM names WHERE k=? LIMIT 1',(key,)).fetchone()[0]
                examples.append({'key':key,'label':'Missing · '+path.split('\\')[-1]})
        def recheck():
            check_space(home)
            inputs_now = {**manifest(root), 'dictionaries': dictionary_identity(dictionaries)}
            if inputs_now != {k:v for k,v in inputs.items() if k != 'headers'}:
                raise ValueError('Input set changed. Rerun the scan.')
        return job.publish(info, receipts, recheck)
