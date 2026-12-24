"""Map missing scene lip-sync requests to their supplied localized twins and scene revisions.

Reads only local stock 2.51 indexes and evidence. Never changes a provider or selects a substitute.
Run from EDGEdb:  python.exe -B tools/lipsync_twins.py [--check]
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.names import depot_id
from edgedb.storage import HOME, current, open_readonly

PLAN = ROOT / 'planning'
OUT = PLAN / 'lipsync-twins.json'
TOUT = ROOT / 'artifacts/LipsyncTwins.html'
CAT = 'stock251'
PREFIX = 'base\\localization\\en-us\\lipsync\\'
LIPSYNC = re.compile(r'^(.*?)\\lipsync\\en\\(.*)$')
VERSION = re.compile(r'\\versions\\([^\\]+)\\')
CLASSES = ('covered', 'covered+revision', 'revision', 'unmapped-twin', 'no-twin', 'not-scene-request')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def read(name):
    return json.loads((PLAN / (name + '.json')).read_bytes())


def normalize(scene_path):
    """Remove a versions/<token>/ segment from a scene path."""
    return VERSION.sub(lambda m: '\\', (scene_path or '').lower())


def split_request(path):
    """Return (localized directory, actor file name) for a scene lipsync request, or None."""
    m = LIPSYNC.match((path or '').lower())
    if not m or '\\' not in m.group(2):
        return None
    inner, fname = m.group(2).rsplit('\\', 1)
    return normalize(m.group(1) + '\\' + inner), fname


def open_db(path):
    db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    return db


def build():
    fresh = read('fresh-imports')
    lip = read('re-lipmap')
    anims = read('classify-anims')
    pin = json.loads((HOME / 'structures/current.json').read_bytes())
    snapshot, generation = pin['catalogs'][CAT]['snapshot'], pin['generation']
    db = current(HOME, CAT)
    need(db.stem == CAT + '-' + snapshot, 'Catalog pointer changed')
    need(fresh['catalog'] == lip['catalog'] == CAT and fresh['snapshot'] == lip['snapshot'] ==
         anims['snapshot'] == snapshot, 'Different stock snapshot')
    need(fresh['generation'] == anims['generation'] == generation, 'Different structure generation')
    nodes = {x['key']: x for x in fresh['missing'] if x['kind'] == 'anims'}
    need(len(nodes) == 17520 and all('depot:' + depot_id(x['path']) == k for k, x in nodes.items()),
         'Missing animation set changed')
    need(anims['byID'].keys() == nodes.keys(), 'Classification evidence changed')
    sources = {name: dict(file=name + '.json', sha256=sha256((PLAN / (name + '.json')).read_bytes()).hexdigest())
               for name in ('fresh-imports', 're-lipmap', 'classify-anims')}

    with closing(open_readonly(db)) as stock, closing(open_db(HOME / 'structures/repair-lipsync.sqlite')) as ldb:
        providers = {r[0] for r in stock.execute('SELECT k FROM providers')}
        name_rows = defaultdict(list)
        for k, name in stock.execute('SELECT n.k, n.name FROM names n JOIN providers p ON p.k = n.k'):
            name_rows[k].append(name)
        loc_dirs = set()
        for ns in name_rows.values():
            for n in ns:
                low = n.lower()
                if PREFIX in low:
                    loc_dirs.add('\\'.join(low.split(PREFIX, 1)[1].split('\\')[:-1]))

        def scene_name(sid):
            return (name_rows.get(sid) or [None])[0]

        map_rows = defaultdict(list)
        map_index = {}
        map_scenes = set()
        for r in ldb.execute("SELECT * FROM mapping WHERE cat=? ORDER BY entry, tagByte", (CAT,)):
            m = dict(scene=r['scene'], voice=r['voice'], path=r['path'], provider=r['provider'], entry=r['entry'])
            map_rows[m['provider']].append(m)
            pair = (m['scene'], m['voice'])
            if pair in map_index:
                need(map_index[pair]['provider'] == m['provider'], 'Conflicting map rows ' + str(pair))
            else:
                map_index[pair] = m
            map_scenes.add(m['scene'])
        actors = defaultdict(list)
        for a in ldb.execute("SELECT * FROM actor WHERE cat=? ORDER BY sid, ordinal, actor", (CAT,)):
            actors[a['k']].append(dict(src=a['src'], actor=a['actor'], slot=a['slot'], voice=a['voice']))

        edge_kinds = defaultdict(Counter)
        result_by_id = {}
        class_counts = Counter()
        no_twin_dirs = Counter()
        revision_bindings = Counter()
        req_scenes = {}

        for key in sorted(nodes):
            path = nodes[key]['path']
            parsed = split_request(path)
            if not parsed:
                class_counts['not-scene-request'] += 1
                result_by_id[key] = dict(cls='not-scene-request', path=path, twin=None, mapRows=0, binds=0,
                                         covered=0, revision=0, other=0)
                continue
            local, fname = parsed
            expected = PREFIX + local + '\\' + fname
            tkey = 'depot:' + depot_id(expected)
            twin = None
            if tkey in providers:
                need(expected in name_rows.get(tkey, []), 'Twin name missing ' + expected)
                twin = dict(key=tkey, path=expected)

            uses = actors.get(key, [])
            covered = revision = other = 0
            samples = {}
            other_samples = []
            for u in uses:
                req_path = scene_name(u['src'])
                hit = map_index.get((u['src'], u['voice']))
                if hit is not None:
                    if twin and hit['provider'] == twin['key']:
                        need((hit['path'] or '').lower() == expected, 'Mapped path differs from twin ' + key)
                        covered += 1
                        p = dict(scene=u['src'], path=req_path, voice=u['voice'], actor=u['actor'], slot=u['slot'],
                                 mapEntry=hit['entry'])
                        samples.setdefault('covered', p)
                    else:
                        other += 1
                        if len(other_samples) < 3:
                            other_samples.append(dict(scene=u['src'], path=req_path, voice=u['voice'],
                                                      actor=u['actor'], slot=u['slot'], lookup='presentUses',
                                                      mapped=hit['provider']))
                    continue
                if twin:
                    revs = [m for m in map_rows[twin['key']] if m['voice'] == u['voice'] and req_path
                            and scene_name(m['scene'])
                            and normalize(scene_name(m['scene'])) == normalize(req_path)]
                    if revs:
                        m = revs[0]
                        need((m['path'] or '').lower() == expected, 'Mapped path differs from twin ' + key)
                        # The import path is the legacy form; the requesting scene path carries the versions token.
                        need(normalize(req_path) == local + '.scene',
                             'Request path does not match scene path ' + key + ' ' + str(req_path))
                        vm = VERSION.search(req_path.lower())
                        token = vm.group(1) if vm else None
                        need(token is not None, 'Revision scene without a versions token ' + u['src'])
                        revision += 1
                        revision_bindings[token] += 1
                        p = dict(scene=u['src'], path=req_path, voice=u['voice'], actor=u['actor'], slot=u['slot'],
                                 token=token, mapScene=m['scene'], mapScenePath=scene_name(m['scene']),
                                 mapEntry=m['entry'])
                        samples.setdefault('revision', p)
                        s = req_scenes.setdefault(u['src'], dict(scene=u['src'], path=req_path, token=token,
                                                                 revisionBindings=0, mapScene=m['scene'],
                                                                 mapScenePath=scene_name(m['scene'])))
                        s['revisionBindings'] += 1
                        continue
                other += 1
                if len(other_samples) < 3:
                    other_samples.append(dict(scene=u['src'], path=req_path, voice=u['voice'], actor=u['actor'],
                                              slot=u['slot'],
                                              lookup='voiceMiss' if u['src'] in map_scenes else 'sceneMiss'))

            total = len(uses)
            if not twin:
                cls = 'no-twin'
                no_twin_dirs['present' if local in loc_dirs else 'absent'] += 1
            elif not map_rows[twin['key']]:
                cls = 'unmapped-twin'
            elif covered == total:
                cls = 'covered'
            elif revision == total:
                cls = 'revision'
            elif covered and revision and covered + revision == total:
                cls = 'covered+revision'
            else:
                cls = 'mixed-other'
            class_counts[cls] += 1
            row = dict(cls=cls, path=path, twin=twin, mapRows=len(map_rows[twin['key']]) if twin else 0,
                       binds=total, covered=covered, revision=revision, other=other)
            for label, field in (('covered', 'coveredExample'), ('revision', 'revisionExample')):
                if label in samples:
                    row[field] = samples[label]
            if other_samples:
                row['otherExamples'] = other_samples
            result_by_id[key] = row

        # Stored incoming edges of each requesting revision scene.
        scene_ids = list(req_scenes)
        for i in range(0, len(scene_ids), 400):
            chunk = scene_ids[i:i + 400]
            for src, dst in stock.execute('SELECT src, dst FROM edges WHERE dst IN (%s)' %
                                          ','.join('?' * len(chunk)), chunk):
                nm = scene_name(src) or ''
                nm = nm.lower()
                kind = ('scenesversions' if nm.endswith('.scenesversions') else
                        'scene' if nm.endswith('.scene') else
                        'questphase' if nm.endswith('.questphase') else 'other')
                edge_kinds[dst][kind] += 1
        scene_rows = []
        for sid in sorted(req_scenes):
            s = req_scenes[sid]
            s['incomingKinds'] = dict(edge_kinds[sid])
            scene_rows.append(s)
        incoming_summary = Counter()
        for s in scene_rows:
            kinds = set(s['incomingKinds'])
            if not kinds:
                incoming_summary['none'] += 1
            elif kinds == {'scenesversions'}:
                incoming_summary['scenesversions-only'] += 1
            elif 'questphase' in kinds:
                incoming_summary['questphase'] += 1
            else:
                incoming_summary['other'] += 1

        # Stored consumers of every supplied localized twin.
        twin_keys = sorted({r['twin']['key'] for r in result_by_id.values() if r.get('twin')})
        lipmap_key = 'depot:' + depot_id('base\\localization\\en-us.lipmap')
        need(lipmap_key == 'depot:7502921276676023990', 'Lip map key changed')
        twin_consumers = Counter()
        for i in range(0, len(twin_keys), 400):
            chunk = twin_keys[i:i + 400]
            found = defaultdict(set)
            for src, dst in stock.execute('SELECT src, dst FROM edges WHERE dst IN (%s)' %
                                          ','.join('?' * len(chunk)), chunk):
                found[dst].add(src)
            for k in chunk:
                srcs = found.get(k, set())
                twin_consumers['none' if not srcs else 'lipmap-only' if srcs == {lipmap_key}
                               else 'lipmap-and-other' if lipmap_key in srcs else 'other-only'] += 1

        need(set(class_counts) <= set(CLASSES), 'Unexpected class: ' + ', '.join(sorted(set(class_counts) - set(CLASSES))))
        need(sum(class_counts.values()) == 17520, 'Class sum changed')
        need(sum(incoming_summary.values()) == len(scene_rows), 'Incoming sum changed')
        need(sum(twin_consumers.values()) == len(twin_keys), 'Twin consumer sum changed')
        # Reconcile the independent tests by exact (missing ID, supplied target).
        listed = 0
        overlap = 0
        for key, row in result_by_id.items():
            proof = anims['byID'][key]
            confirmed = 'revisedComparison' in proof
            if confirmed:
                need(row['revision'] and row['twin']['key'] == proof['revisedComparison']['target'],
                     'Version and current-scene map disagree ' + key)
                listed += 1
                overlap += int(bool(row['covered']))
            row['versionEvidence'] = ('direct-and-revision' if row['covered'] else 'revision-only') if confirmed else (
                'unconfirmed-actor' if row['revision'] and proof.get('revisionRows') else
                'path-and-voice-only' if row['revision'] else 'none')
        need((listed,overlap,sum(bool(x['revision']) for x in result_by_id.values()))==(8354,2724,8384),
             'Revision overlap changed')
        totals = dict(
            ids=len(nodes),
            withTwin=sum(1 for r in result_by_id.values() if r['twin']),
            withTwinInMap=sum(1 for r in result_by_id.values() if r['twin'] and r['mapRows']),
            classes=dict(class_counts),
            noTwinDirs=dict(no_twin_dirs),
            revisionBindings=dict(revision_bindings),
            requestingScenes=len(scene_rows),
            incoming=dict(incoming_summary),
            twinConsumers=dict(twin_consumers),
            versionConfirmed=listed,
        )

    return dict(schema='edgedb.lipsync-twins.1', catalog=CAT, snapshot=snapshot, generation=generation,
                scope='Static stock 2.51 evidence. A supplied localized twin and a map row at the same-stem scene '
                      'are recorded alternatives. The scene key differs by a versions/ segment, so the selector '
                      'still misses for the versioned scene and no automatic substitution or playback is shown.',
                sources=sources, totals=totals, requestingScenes=scene_rows, byID=result_by_id)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    result = build()
    compact = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    raw = (compact(result) + '\n').encode('utf8')
    payload = compact({k: result[k] for k in ('schema', 'catalog', 'snapshot', 'generation', 'scope', 'sources',
                                              'totals', 'byID')}).replace('<', r'\u003c')
    from edgedb.hud import stylesheet
    page = (ROOT / 'edgedb/lipsync-twins.html').read_text('utf8')
    html = page.replace('/*HUD*/', stylesheet()).replace('/*DATA*/', payload).encode('utf8')
    if args.check:
        need(OUT.read_bytes() == raw, 'Lipsync twin evidence changed')
        need(TOUT.read_bytes() == html, 'Lipsync twin reader changed')
    else:
        OUT.write_bytes(raw)
        TOUT.write_bytes(html)
    print(json.dumps(result['totals'], indent=1))
