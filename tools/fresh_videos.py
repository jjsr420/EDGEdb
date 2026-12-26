"""Replay the three stock251 video exceptions from a fresh install without extracting media."""
import argparse
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
from struct import unpack
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.paths import fresh_root
from edgedb.rdar import read_archive
from edgedb.stock import approved, game_root
from tools.compare_game_source import _identity, _inspect
from tools.trace_videos import BLOCK, exact, frame_directory, require

PLAN = ROOT / 'planning'
OUT = PLAN / 'fresh-videos.json'
CATALOG = 'stock251'
BUILD = '3.0.5832351'
ARCHIVES = ('archive/pc/content/basegame_5_video.archive', 'archive/pc/ep1/ep1_2_gamedata.archive')


def inspect(stream, arc, archive, old):
    ordinal, key, recorded, lo, hi, packed, size, *_ = arc.rows[old['ordinal']]
    require(hi == lo + 1 and packed == size and 'depot:' + key == old['key'], 'Video identity changed')
    table = arc.index_offset + 28 + 56 * len(arc.rows)
    stream.seek(table + 16 * lo)
    start, stored, raw = unpack('<QII', exact(stream, 16))
    require((start, stored, raw) == (old['offset'], old['size'], size), 'Video extent changed')
    stream.seek(start)
    header, info, frames = frame_directory(stream, size)
    one, two = sha1(header), sha256(header)
    left = size - len(header)
    while left:
        block = exact(stream, min(left, BLOCK))
        one.update(block)
        two.update(block)
        left -= len(block)
    require(stream.tell() == start + size, 'Unexpected video boundary')
    actual, digest = one.hexdigest(), two.hexdigest()
    same = (recorded, actual, digest, info) == (old['recorded'], old['actual'], old['sha256'], old['header'])
    return dict(key=old['key'], name=old['name'], archive=archive, ordinal=ordinal, size=size, offset=start,
                recorded=recorded, actual=actual, sha256=digest, frames=len(frames), matchesPrior=same,
                digestMismatch=recorded != actual, indexSha256=arc.index_sha256,
                frameDirectorySha256=info['directorySha256'])


def replay(root):
    root = game_root(root)
    raw = (PLAN / 'trace-videos.json').read_bytes()
    prior = json.loads(raw)['catalogs'][CATALOG]
    files = approved(BUILD)['files']
    rows = []
    for archive in ARCHIVES:
        src, = [c for c in prior['containers'] if c['path'] == archive]
        require(files[archive] == [src['size'], src['sha256']], 'Prior video inventory changed')
        path = root / archive
        state = _inspect(path)
        require(isinstance(state, tuple) and state[2] == src['size'], 'Missing or changed video archive')
        arc = read_archive(path)
        require(arc.index_sha256 == src['indexSha256'], 'Archive index differs from the selected build')
        with path.open('rb') as stream:
            require(_identity(os.fstat(stream.fileno())) == state, 'Archive changed before replay')
            for old in prior['exceptions']:
                if old['sid'] == src['sid']:
                    rows.append(inspect(stream, arc, archive, old))
            require(_identity(os.fstat(stream.fileno())) == state == _inspect(path), 'Archive changed during replay')
    require(len(rows) == len({r['key'] for r in rows}) == len(prior['exceptions']) == 3, 'Incomplete replay')
    counts = dict(videos=len(rows), matchedPrior=sum(r['matchesPrior'] for r in rows),
                  exceptions=sum(r['digestMismatch'] for r in rows), bytes=sum(r['size'] for r in rows),
                  validFrames=sum(r['frames'] for r in rows))
    return dict(catalog=CATALOG, build=BUILD, snapshot=prior['snapshot'], priorSha256=sha256(raw).hexdigest(),
                scope='Three raw Bink segments and frame directories in two game archives. '
                      'Recorded and actual are SHA-1. No playback or diagnosis of the mismatch.',
                counts=counts, rows=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, nargs='?', default=fresh_root())
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    report = replay(args.root)
    if args.check:
        require(report == json.loads(OUT.read_bytes()), 'Fresh video evidence changed')
    else:
        OUT.write_text(json.dumps(report, indent=2) + '\n', encoding='utf8', newline='\n')
    print(report['counts'])
