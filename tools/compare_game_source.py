"""Compare a separate or explicitly reused game folder with EDGEdb's byte inventory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.stock import approved, version
from edgedb.paths import DEFAULT_STOCK_ROOTS
from tools.source_files import SOURCES as ACTIVE_SOURCES

# Relocating a catalog must not reclassify its historical copy as independent.
SOURCES = dict(ACTIVE_SOURCES)
for name, original in DEFAULT_STOCK_ROOTS.items():
    if original != SOURCES[name]:
        SOURCES['original-' + name] = original

EXECUTABLE = 'bin/x64/Cyberpunk2077.exe'
CACHES = {'r6/cache/final.redscripts', 'r6/cache/tweakdb.bin', 'r6/cache/tweakdb_ep1.bin'}
ARCHIVE = re.compile(r'archive/pc/(?:content|ep1)/[A-Za-z0-9_-]+\.archive')
STATES = ('match', 'missing', 'differentSize', 'differentHash', 'unreadable', 'changed')
REUSABLE = frozenset({'comparisonA', 'comparisonB'})
LIMIT = ('The four original installations share one lineage. Byte agreement alone cannot establish '
         'an independent installation or verify publisher provenance.')


class Refused(ValueError):
    """An unsafe path, unavailable identity or unknown build prevents comparison."""


def _check_path(path, *, directory=False):
    """Inspect from the volume root down, rejecting links before visiting children."""
    for member in [*reversed(path.parents), path]:
        if os.name == 'nt':
            from ctypes import windll
            attributes = windll.kernel32.GetFileAttributesW(str(member))
            if attributes != -1 and attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise Refused('The selected path contains a redirect or reparse point.')
        info = member.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise Refused('The selected path contains a redirect or reparse point.')
        if directory or member != path:
            if not stat.S_ISDIR(info.st_mode):
                raise Refused('A required directory is not a regular directory.')
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise Refused('A required input is a linked file or is not a regular file.')
    return info


def _root(value, reinstalled_in_place):
    path = Path(value)
    if '..' in path.parts:
        raise Refused('Use a path without parent traversal.')
    path = path.absolute()
    if str(path).startswith(('\\\\', '//')):
        raise Refused('Choose a local path without a network or device prefix.')
    if os.name == 'nt':
        from ctypes import windll
        if windll.kernel32.GetDriveTypeW(path.anchor) == 4:
            raise Refused('Network drives are outside the offline comparison.')
    exact = {tag for tag, known in SOURCES.items() if path == known}
    if exact - REUSABLE:
        raise Refused('An active catalog folder cannot be used as a comparison.')
    if exact and not reinstalled_in_place:
        raise Refused('This is one of the four known copies.')
    if reinstalled_in_place and len(exact) != 1:
        raise Refused('In-place comparison requires the exact previous comparisonA or comparisonB folder.')
    identity = _check_path(path, directory=True)
    # Check every identity, even after finding the declared comparison folder.
    # A drive alias can make two different paths identify a protected catalog.
    matching = set()
    for tag, known in SOURCES.items():
        try:
            original = known.stat()
        except FileNotFoundError:
            continue
        if os.path.samestat(identity, original):
            matching.add(tag)
    if matching - REUSABLE:
        raise Refused('This folder identifies an active catalog.')
    if matching != exact:
        raise Refused('A known folder alias or changed directory identity prevents comparison.')
    return path, next(iter(exact), None), (identity.st_dev, identity.st_ino)


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink


def _inspect(path):
    try:
        return _identity(_check_path(path))
    except FileNotFoundError:
        return 'missing'
    except OSError:
        return 'unreadable'


def _hash(path, before):
    """Do not reuse a cached digest, even on repeated runs in the same process."""
    if _inspect(path) != before:
        return 'changed', None
    try:
        with path.open('rb') as stream:
            if _identity(os.fstat(stream.fileno())) != before:
                return 'changed', None
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            if _identity(os.fstat(stream.fileno())) != before:
                return 'changed', None
    except OSError:
        return 'unreadable', None
    if _inspect(path) != before:
        return 'changed', None
    return 'stable', digest


def _inventory(build):
    try:
        profile = approved(build)
    except ValueError as error:
        raise Refused('The executable version is not in edgedb/game-builds.json.') from error
    files = profile['files']
    if not CACHES.issubset(files) or len(files) != 60 or len({p.casefold() for p in files}) != len(files):
        raise Refused('Incomplete or ambiguous game inventory.')
    for name, expected in files.items():
        if name not in CACHES and not ARCHIVE.fullmatch(name):
            raise Refused('The inventory contains a path outside the archive and cache list.')
        if (not isinstance(expected, list) or len(expected) != 2 or type(expected[0]) is not int
                or expected[0] <= 0 or not isinstance(expected[1], str)
                or not re.fullmatch('[0-9a-f]{64}', expected[1])):
            raise Refused('Invalid expected size or digest in the inventory.')
    return profile


def compare(root, expect_build=None, progress=None, *, reinstalled_in_place=False):
    """Return relative paths and hashes only. Content and provenance are distinct."""
    root, prior_folder, root_id = _root(root, reinstalled_in_place)
    exe = root / EXECUTABLE
    identity = _inspect(exe)
    if isinstance(identity, str):
        raise Refused('Cannot read bin/x64/Cyberpunk2077.exe for version identification.')
    build = version(exe)
    if _inspect(exe) != identity:
        raise Refused('Executable changed during version identification.')
    if expect_build is not None and build != expect_build:
        raise Refused('The detected executable version differs from the requested build.')
    profile = _inventory(build)
    inventory = profile['files']
    # Check all paths before reading the first large archive.
    states = {name: _inspect(root / name) for name in inventory}
    rows = []
    for i, (name, (size, digest)) in enumerate(inventory.items(), 1):
        if progress:
            progress(i, len(inventory), name)
        before = states[name]
        row = dict(path=name, expectedBytes=size, expectedSha256=digest)
        if isinstance(before, str):
            row['status'] = before
        else:
            status, observed = _hash(root / name, before)
            if status == 'stable':
                row.update(actualBytes=before[2], actualSha256=observed)
                status = ('differentSize' if before[2] != size else
                          'differentHash' if observed != digest else 'match')
            row['status'] = status
        rows.append(row)

    if _root(root, reinstalled_in_place) != (root, prior_folder, root_id) or _inspect(exe) != identity:
        raise Refused('The selected installation changed during comparison.')
    for row in rows:
        if _inspect(root / row['path']) != states[row['path']]:
            row['status'] = 'changed'
            row.pop('actualBytes', None)
            row.pop('actualSha256', None)
    counts = {key: sum(r['status'] == key for r in rows) for key in STATES}
    counts.update(files=len(rows), hashed=sum('actualSha256' in r for r in rows),
                  bytesHashed=sum(r.get('actualBytes', 0) for r in rows))
    return dict(version='compare-game-source-2', build=build, release=profile['release'],
                buildId=profile['buildId'], counts=counts, allMatch=counts['match'] == len(rows),
                directoryReused=prior_folder is not None, previousComparison=prior_folder,
                independentOriginVerified=False, publisherVerified=False, limit=LIMIT, files=rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='Game folder containing bin, archive and r6')
    parser.add_argument('--reinstalled-in-place', action='store_true',
                        help='Allow the exact previous comparisonA or comparisonB folder only')
    parser.add_argument('--expect-build', help='Require this executable file version')
    parser.add_argument('--json', action='store_true', help='Print the complete report as JSON')
    args = parser.parse_args(argv)
    interactive = not args.json and sys.stderr.isatty()

    def progress(i, n, name):
        print(f'[{i}/{n}] {name}', file=sys.stderr)

    try:
        data = compare(args.root, args.expect_build, progress if interactive else None,
                       reinstalled_in_place=args.reinstalled_in_place)
    except (ValueError, OSError) as exc:
        message = str(exc) if isinstance(exc, Refused) else 'Unable to inspect the local installation or inventory.'
        if args.json:
            print(json.dumps(dict(refused=True, reason=message, independentOriginVerified=False,
                                  publisherVerified=False)))
        else:
            print('Comparison refused. ' + message, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        c = data['counts']
        print(f"EDGEdb | {data['release']} | executable {data['build']} | inventory {data['buildId']}")
        if data['directoryReused']:
            print(f"Reused directory {data['previousComparison']}. Installation history remains unverified.")
        print(f"{c['match']}/{c['files']} match. Hashed {c['hashed']} files, {c['bytesHashed']:,} bytes.")
        for row in data['files']:
            if row['status'] != 'match':
                print(f"  {row['status']}  {row['path']}")
        print(LIMIT)
    return 0 if data['allMatch'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

