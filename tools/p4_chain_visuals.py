"""Index named world effects on compiled spawners. The label join is candidate evidence only."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import json
import sqlite3
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.impact_components import scalars, require
from tools.index_packages import (DEST, inputs, verified, first_block, package_slots, payload,
                                  stamp, open_readonly)

SCHEMA = """
CREATE TABLE visualHost(cat TEXT, sid INTEGER, ordinal INTEGER, depot TEXT, chunk INTEGER,
                       pid INTEGER, appearance TEXT, buffer INTEGER, sha TEXT,
                       PRIMARY KEY(cat,sid,ordinal,chunk)) WITHOUT ROWID;
CREATE TABLE visual(pid INTEGER, component INTEGER, spawner TEXT, field TEXT, handleAt INTEGER,
                    obj INTEGER, id TEXT, label TEXT, labelAt INTEGER, effect TEXT, effectAt INTEGER,
                    importAt INTEGER);
CREATE TABLE visualScan(pid INTEGER PRIMARY KEY, sha TEXT, descriptors INTEGER, handles INTEGER);
CREATE TABLE visualMetadata(key TEXT PRIMARY KEY, value TEXT);
"""
VERSION = 'chain-visuals-1'


def spawners(data, decoded):
    objects = {o['index']: o for o in decoded['objects']}
    descs = {i for i, o in objects.items() if o['type'] == 'entEffectDesc'}
    labels = {i: (value, at) for i, _, value, at in scalars(data,
              (r for r in decoded['descriptors'] if r[0] in descs and r[1:3] == ['effectName', 'CName']))}
    effects = {}
    for ref in decoded['references']:
        i = ref['index']
        if i in descs and ref['field'] == 'effect' and ref['type'] == 'raRef:worldEffect':
            imp = decoded['imports'][ref['import']]
            require(i not in effects, 'Duplicate effect import')
            effects[i] = imp['target'], ref['offset'], imp['offset']
    rows = []
    for h in decoded['handles']:
        i, source = h['object'], objects[h['index']]
        if (i in descs and h['type'] == 'handle:entEffectDesc' and h['field'].startswith('effectDescs[')
                and source['type'] == 'entEffectSpawnerComponent'):
            rows.append((h['index'], source['name'], h['field'], h['offset'], i, objects[i]['id'],
                         *labels.get(i, (None, None)), *effects.get(i, (None, None, None))))
    return len(descs), rows


def build_visuals(out):
    snapshots, sources, providers = inputs()
    out.executescript(SCHEMA)
    out.executemany('INSERT INTO visualMetadata VALUES(?,?)', {**snapshots, 'version': VERSION}.items())
    by_archive = defaultdict(list)
    for provider in providers:
        by_archive[provider['catalog'], provider['sid']].append(provider)
    with closing(open_readonly(DEST/'packages.sqlite')) as pk:
        expected = dict(pk.execute('SELECT DISTINCT catalog,snapshot FROM owners'))
        require(snapshots == expected, 'Compiled snapshot mismatch')
        out.executemany('INSERT INTO visualHost VALUES(?,?,?,?,?,?,?,?,?)',
                        pk.execute('''SELECT catalog,sid,ordinal,k,chunk,id,appearance,buffer,p.sha
                                      FROM owners JOIN packages p USING(result)'''))
        seen = set()
        for group, rows in by_archive.items():
            path, src = sources[group]
            if all(r['result'] in seen for r in rows):
                continue
            archive = verified(path, src['header'], src['idx'], src['total'], tuple(json.loads(src['stamp'])))
            with path.open('rb') as f:
                for r in rows:
                    key = r['result']
                    if key in seen:
                        continue
                    seen.add(key)
                    block = first_block(f, archive, r)
                    require(sha256(block).hexdigest() == r['sha'], 'Changed provider header')
                    slots = {s['chunk']: s for s in package_slots(block)}
                    for pid, chunk, digest, blob in pk.execute(
                            'SELECT id,chunk,sha,payload FROM packages WHERE result=?', (key,)):
                        decoded = zlib.decompress(blob)
                        slot = slots.pop(chunk)
                        n, found = 0, []
                        # All serialized object types are stored as ASCII in the decoded JSON.
                        if b'"entEffectDesc"' in decoded:
                            raw = payload(f, archive, r, slot)
                            require(sha256(raw).hexdigest() == digest, 'Changed visual package')
                            n, found = spawners(raw, json.loads(decoded))
                            out.executemany('INSERT INTO visual VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                                            ((pid, *record) for record in found))
                        out.execute('INSERT INTO visualScan VALUES(?,?,?,?)', (pid, digest, n, len(found)))
                    require(not slots, 'Absent package')
                    if len(seen) % 4000 == 0:
                        print('Scanned', len(seen), 'unique providers', flush=True)
            require(stamp(path) == json.loads(src['stamp']), 'Changed stock archive')
        require(pk.execute('SELECT count(*) FROM packages').fetchone()[0] ==
                out.execute('SELECT count(*) FROM visualScan').fetchone()[0], 'Visual audit incomplete')
        out.executescript("""
          CREATE INDEX byLabel ON visual(label);
          CREATE INDEX byPID ON visualHost(pid,cat);
          CREATE INDEX byVisual ON visual(pid);
        """)
        print('Visual packages, descriptors and spawner handles',
              tuple(out.execute('SELECT count(*),sum(descriptors),sum(handles) FROM visualScan').fetchone()),
              flush=True)


if __name__ == '__main__':
    with closing(sqlite3.connect(DEST/'p4-chain-visual.stage.sqlite')) as db:
        build_visuals(db)
        db.commit()

