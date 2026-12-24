"""Deep-trace cross-actor animation selection and lip-sync fallback evidence across all 17,520 missing .anims IDs.

Run from EDGEdb:
    python.exe -B tools/trace_anims_selection.py [--check]
"""
from __future__ import annotations
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.anims_selection import classify_anim_exposure, foreign_collisions
from edgedb.trace_page import render_trace_page
from edgedb.storage import HOME, current

PLAN = ROOT / 'planning'
OUT = PLAN / 'trace-anims-selection.json'
TOUT = ROOT / 'artifacts/AnimsSelection.html'
CAT = 'stock251'
SCOPE = ('Stock PC 2.51 only. Partitions all 17,520 missing .anims IDs (13,379 open + 4,141 covered controls) by static '
         'cross-actor selection risk, localized twin presence, scene-version confirmation, and event linkage. '
         'Static reachability does not prove live dialogue playback or engine fallback behavior.')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def read(name):
    return json.loads((PLAN / (name + '.json')).read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def build():
    meta = json.loads((HOME / 'structures/current.json').read_bytes())
    snapshot = meta['catalogs'][CAT]['snapshot']
    generation = meta['generation']
    need(current(HOME, CAT).stem == CAT + '-' + snapshot, 'Catalog pointer changed')
    sources = {name: {'file': name + '.json', 'sha256': digest(PLAN / (name + '.json'))}
               for name in ('classify-anims', 'lipsync-twins')}
    ca = read('classify-anims')
    lt = read('lipsync-twins')
    need(ca['catalog'] == lt['catalog'] == CAT, 'Wrong catalog')
    need(ca['snapshot'] == lt['snapshot'] == snapshot, 'Snapshot mismatch')

    def _review(ca_row):
        flags = set(ca_row.get('flags') or ())
        if 'risk' not in flags:
            return 'explained'
        return 'mixed' if flags & {'conditional', 'handled', 'compiled'} else 'priority'

    by_id = {}
    cross_actor_index = []

    for k in sorted(ca['byID']):
        ca_row = ca['byID'][k]
        lt_row = lt['byID'].get(k) or {}
        review = _review(ca_row)
        tier = classify_anim_exposure(ca_row, lt_row, review)
        cols = foreign_collisions(ca_row)
        events = int(ca_row.get('eventLinks', 0))
        entry = {
            'key': k,
            'path': lt_row.get('path'),
            'review': review,
            'tier': tier,
            'actors': int(ca_row.get('actors', 0)),
            'events': events,
            'hasEvents': events > 0,
            'hasTwin': bool(lt_row.get('twin')),
            'twinPath': (lt_row.get('twin') or {}).get('path'),
            'versionEvidence': lt_row.get('versionEvidence') or 'none',
            'lookup': ca_row.get('lookup') or {},
            'localOnMiss': ca_row.get('localOnMiss') or {},
            'collisionCount': len(cols),
            'sampleCollision': cols[0] if cols else None,
        }
        by_id[k] = entry
        if tier == 'cross-actor-direct' or (cols and review in ('priority', 'mixed')):
            cross_actor_index.append({
                'key': k,
                'tier': tier,
                'events': events,
                'collisions': len(cols),
                'sampleScene': cols[0]['scene'] if cols else None,
                'sampleActor': cols[0]['name'] if cols else None,
                'sampleLocalKey': cols[0]['localKey'] if cols else None,
            })

    tiers = Counter(r['tier'] for r in by_id.values())
    open_rows = [r for r in by_id.values() if r['review'] in ('priority', 'mixed')]
    open_tiers = Counter(r['tier'] for r in open_rows)
    open_with_events = Counter(r['tier'] for r in open_rows if r['hasEvents'])
    counts = {
        'total': len(by_id),
        'open': len(open_rows),
        'coveredControl': tiers.get('covered-control', 0),
        'tiers': dict(sorted(tiers.items())),
        'openTiers': dict(sorted(open_tiers.items())),
        'openWithEvents': dict(sorted(open_with_events.items())),
        'openTotalWithEvents': sum(1 for r in open_rows if r['hasEvents']),
        'openTotalWithoutEvents': sum(1 for r in open_rows if not r['hasEvents']),
        'crossActorCollisions': len(cross_actor_index),
        'crossActorDirect': open_tiers.get('cross-actor-direct', 0),
    }
    return {
        'schema': 'edgedb.trace-anims-selection.1',
        'catalog': CAT,
        'snapshot': snapshot,
        'generation': generation,
        'scope': SCOPE,
        'sources': sources,
        'counts': counts,
        'crossActorSamples': sorted(cross_actor_index, key=lambda x: (-x['events'], x['key']))[:200],
        'byID': by_id,
    }


def render(doc):
    c = doc['counts']
    # Show all cross-actor + open rows prioritized by exposure tier and event count
    tier_order = {
        'cross-actor-direct': 0,
        'direct-miss-no-twin': 1,
        'direct-miss-twin-unconfirmed': 2,
        'direct-miss-confirmed-revision': 3,
        'non-scene-or-other': 4,
        'covered-control': 5,
    }
    ordered = sorted(
        (r for r in doc['byID'].values() if r['tier'] != 'covered-control'),
        key=lambda r: (tier_order.get(r['tier'], 9), -r['events'], r['key']),
    )
    rows = [
        {
            'key': r['key'],
            'cls': r['tier'],
            'review': r['review'],
            'events': r['events'],
            'actors': r['actors'],
            'twin': 'yes' if r['hasTwin'] else 'no',
            'ver': r['versionEvidence'],
            'collisions': r['collisionCount'],
            'path': r['path'] or '(unnamed)',
        }
        for r in ordered[:2500]
    ]
    return render_trace_page(
        title='EDGEdb · Animation Selection & Cross-Actor Trace',
        kicker='Stock 2.51 · Open .anims Exposure Tiers',
        heading='Cross-actor selection and lip-sync fallback across all 13,379 open .anims IDs',
        summary='Partitions every open animation ID by cross-actor collision, twin coverage, scene-version confirmation, and linked events. Table previews the top 2,500 highest-exposure rows; full 17,520-row index is in planning/trace-anims-selection.json.',
        cards=[
            ('Total .anims', f"{c['total']:,}"),
            ('Open queue', f"{c['open']:,}"),
            ('Cross-actor direct', f"{c['crossActorDirect']:,}"),
            ('Miss · no twin', f"{c['openTiers'].get('direct-miss-no-twin', 0):,}"),
            ('Miss · confirmed rev', f"{c['openTiers'].get('direct-miss-confirmed-revision', 0):,}"),
            ('Open w/ events', f"{c['openTotalWithEvents']:,}"),
        ],
        scope=doc['scope'],
        rows=rows,
        columns=[('key', 'Key'), ('cls', 'Exposure tier'), ('review', 'Review'), ('events', 'Events'),
                 ('actors', 'Actors'), ('twin', 'Twin'), ('ver', 'Version ev'), ('collisions', 'Collisions'), ('path', 'Path')],
        filter_key='cls',
        filter_label='Exposure tier',
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    doc = build()
    encoded = (json.dumps(doc, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    html = render(doc).encode('utf-8')
    if args.check:
        need(OUT.exists() and OUT.read_bytes() == encoded, 'trace-anims-selection.json is out of date')
        need(TOUT.exists() and TOUT.read_bytes() == html, 'artifacts/AnimsSelection.html is out of date')
        print(json.dumps({'ok': True, 'counts': doc['counts']}))
        return
    OUT.write_bytes(encoded)
    TOUT.parent.mkdir(parents=True, exist_ok=True)
    TOUT.write_bytes(html)
    print(json.dumps({'wrote': str(OUT), 'page': str(TOUT), 'counts': doc['counts']}))


if __name__ == '__main__':
    main()
