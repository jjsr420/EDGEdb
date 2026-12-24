"""Build a private structural map from both pinned stock media inventories."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from struct import unpack_from
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edgedb.deep import read_part, verify_source
from edgedb.media_structure import VERSION, inspect_structure, opus_spans, read_media
from edgedb.query import read_info
from edgedb.stock import stamp, check_space
from edgedb.storage import HOME, ROOT, current, exclusive, open_readonly

DDL = """
CREATE TABLE catalogs(catalog TEXT PRIMARY KEY,snapshot TEXT,version TEXT,summary TEXT);
CREATE TABLE media(catalog TEXT,sid INTEGER,ordinal INTEGER,k TEXT,offset INTEGER,size INTEGER,
 root TEXT,status TEXT,unknownBytes INTEGER,reason TEXT,fields BLOB,
 PRIMARY KEY(catalog,sid,ordinal)) WITHOUT ROWID;
"""


def _archives(db, root, condition):
    base = (root / 'archive' / 'pc').resolve()
    query = ("SELECT * FROM sources WHERE id IN (SELECT sid FROM inspections "
             "WHERE status='other'" + condition + ") ORDER BY id")
    for source in db.execute(query):
        path = (base / source['name']).resolve()
        if not path.is_relative_to(base) or path.parent.name not in ('content', 'ep1'):
            raise ValueError('Expected a stock archive')
        state = json.loads(source['stamp'])
        archive = verify_source(path, state, source)
        with path.open('rb', buffering=0) as stream:
            stream.seek(archive.index_offset + 28 + 56 * len(archive.rows))
            segments = read_part(stream, 16 * archive.segment_count)
            rows = db.execute("SELECT sid,ordinal,k,kind FROM inspections WHERE status='other' "
                              "AND sid=?" + condition + " ORDER BY ordinal", (source['id'],))
            for sid, ordinal, key, kind in rows:
                _, depot, _, first, end, *_ = archive.rows[ordinal]
                if key != 'depot:' + depot:
                    raise ValueError('Physical provider ID and catalog differ')
                pos, size, raw = unpack_from('<QII', segments, first * 16)
                if end != first + 1 or size != raw:
                    raise ValueError('Expected a single raw media segment')
                yield stream, sid, ordinal, key, kind, pos, size
        if stamp(path) != state:
            raise ValueError('Media archive changed during indexing')


def collect(db, output, root, catalog, snapshot):
    groups = {}
    for stream, _, _, _, _, pos, size in _archives(db, root, " AND kind='Audio index'"):
        entries = opus_spans(stream, pos, size)
        if groups.keys() & entries.keys():
            raise ValueError('Ambiguous Opus index')
        groups.update(entries)
    stats = Counter(checked=0, mapped=0, partial=0, unsupported=0, failed=0, fields=0,
                    storedBytes=0, unknownBytes=0, opusEntries=0)
    formats, errors = Counter(), Counter()
    pending = []
    for stream, sid, ordinal, key, kind, pos, size in _archives(db, root, ''):
        entries = groups.pop(key, None)
        if entries and kind != 'RIFF audio':
            raise ValueError('Opus candidate signature differs')
        try:
            result = inspect_structure(stream, pos, size, kind, entries)
            if entries:
                stats['opusEntries'] += len(entries)
        except ValueError as exc:
            result = dict(root=kind, status='failed', fields=[], unknownBytes=size, reason=str(exc))
            errors[str(exc)] += 1
            if stats['failed'] < 8:
                print(catalog, sid, ordinal, kind, str(exc), file=sys.stderr)
        formats[result['root']] += 1
        stats.update(dict(checked=1, fields=len(result['fields']), storedBytes=size,
                          unknownBytes=result['unknownBytes']))
        stats[result['status']] += 1
        blob = zlib.compress(json.dumps(result['fields'], separators=(',', ':')).encode(), level=1)
        pending.append((catalog, sid, ordinal, key, pos, size, result['root'], result['status'],
                        result['unknownBytes'], result['reason'], blob))
        if len(pending) >= 1000:
            output.executemany('INSERT INTO media VALUES (?,?,?,?,?,?,?,?,?,?,?)', pending)
            pending.clear()
            if stats['checked'] % 25000 == 0:
                print(catalog, stats['checked'], 'checked,', stats['failed'], 'failed', file=sys.stderr, flush=True)
    output.executemany('INSERT INTO media VALUES (?,?,?,?,?,?,?,?,?,?,?)', pending)
    if groups:
        raise ValueError('Some Opus candidates have no matching physical container')
    count = db.execute("SELECT COUNT(*) FROM inspections WHERE status='other'").fetchone()[0]
    if stats['checked'] != count:
        raise ValueError('Media inspection count mismatch')
    summary = dict(stats, catalog=catalog, snapshot=snapshot, version=VERSION, formats=dict(formats),
                   errors=dict(errors), mappedBytes=stats['storedBytes'] - stats['unknownBytes'])
    output.execute('INSERT INTO catalogs VALUES (?,?,?,?)',
                   (catalog, snapshot, VERSION, json.dumps(summary, sort_keys=True)))
    output.commit()
    return summary


def build(roots, home=HOME):
    folder = home / 'structures'
    summaries = {}
    with exclusive(folder, 'media'), tempfile.TemporaryDirectory(dir=folder) as directory:
        check_space(folder)
        temp_home = Path(directory)
        stage = temp_home / 'structures' / 'media.sqlite'
        stage.parent.mkdir()
        with closing(sqlite3.connect(stage)) as output:
            output.executescript(DDL)
            for catalog, root in roots.items():
                source = current(home, catalog)
                with closing(open_readonly(source)) as db:
                    info = read_info(db)
                    snapshot = info['snapshot']
                    if info['id'] != catalog or source.stem != catalog + '-' + snapshot:
                        raise ValueError('Catalog identity mismatch')
                    summaries[catalog] = collect(db, output, root, catalog, snapshot)
            if output.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise ValueError('Media integrity check failed')
            controls = output.execute('SELECT catalog,sid,ordinal FROM media GROUP BY catalog,root').fetchall()
        for catalog, sid, ordinal in controls:
            result = read_media(temp_home, catalog, summaries[catalog]['snapshot'], sid, ordinal)
            if not result or (result['status'] != 'failed' and
                              sum(f['size'] for f in result['fields']) != result['size']):
                raise ValueError('Media read-back failed')
        for catalog, summary in summaries.items():
            if current(home, catalog).stem != catalog + '-' + summary['snapshot']:
                raise ValueError('A catalog changed during inspection')
        stage.replace(folder / 'media.sqlite')
    return summaries


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stock25', type=Path, required=True)
    parser.add_argument('--stock251', type=Path, required=True)
    report = build(vars(parser.parse_args()))
    text = json.dumps(report, indent=2, sort_keys=True) + '\n'
    (ROOT / 'planning' / 'media-structure.json').write_text(text, encoding='utf8')
    print(text)
