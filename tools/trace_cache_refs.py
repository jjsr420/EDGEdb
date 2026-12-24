"""Trace all 125 previously unexplained stock 2.51 TweakDB cache resource references.

Run from EDGEdb:
    python.exe -B tools/trace_cache_refs.py [--check]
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
from edgedb.cache_refs import summarize_cache_row, classification_reason
from edgedb.trace_page import render_trace_page
from edgedb.storage import HOME, current

PLAN = ROOT / 'planning'
OUT = PLAN / 'trace-cache-refs.json'
TOUT = ROOT / 'artifacts/CacheRefs.html'
CAT = 'stock251'
SCOPE = ('Stock PC 2.51 only. Traces all missing TweakDB cache resource IDs with no prior classification flag across base '
         'and EP1 caches. Owned record fields are distinguished from unowned flats; no flat is promoted to a live load.')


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
               for name in ('fresh-imports', 'classify-physical')}
    fresh = read('fresh-imports')
    cp = read('classify-physical')
    for name, doc in (('fresh-imports', fresh), ('classify-physical', cp)):
        need(doc['catalog'] == CAT and doc['snapshot'] == snapshot and doc.get('generation', generation) == generation,
             f'Snapshot mismatch in {name}')
    external = {x['key'] for x in fresh['missing']}
    by_id = {}
    for k in sorted(cp['byID']):
        if k in external:
            continue
        p = cp['byID'][k]
        if p.get('kind') != 'cache' or p.get('flags'):
            continue
        summary = summarize_cache_row(p)
        row = {'key': k, 'path': p.get('path'), **summary}
        row['reason'] = classification_reason(row)
        by_id[k] = row

    counts = {
        'total': len(by_id),
        'classes': dict(sorted(Counter(r['cls'] for r in by_id.values()).items())),
        'owned': sum(1 for r in by_id.values() if r['hasOwner']),
        'ownedWithArchiveConsumer': sum(1 for r in by_id.values() if r['cls'] == 'owned-with-archive-consumer'),
        'ownedRecordOnly': sum(1 for r in by_id.values() if r['cls'] == 'owned-record-field'),
        'unownedFlat': sum(1 for r in by_id.values() if r['cls'] == 'unowned-flat'),
        'prefixes': dict(sorted(Counter(pfx for r in by_id.values() for pfx in r['prefixes']).items())),
    }
    return {
        'schema': 'edgedb.trace-cache-refs.1',
        'catalog': CAT,
        'snapshot': snapshot,
        'generation': generation,
        'scope': SCOPE,
        'sources': sources,
        'counts': counts,
        'byID': by_id,
    }


def render(doc):
    c = doc['counts']
    rows = [
        {
            'key': r['key'],
            'cls': r['cls'],
            'prefixes': ', '.join(r['prefixes']),
            'editions': ', '.join(r['editionNames']),
            'fields': r['totalFields'],
            'sample': ', '.join(r['editions'][r['editionNames'][0]]['labels'][:2]) if r['editionNames'] else '',
            'reason': r['reason'],
        }
        for r in doc['byID'].values()
    ]
    return render_trace_page(
        title='EDGEdb · TweakDB Cache Ref Trace',
        kicker='Stock 2.51 · Unexplained Cache References',
        heading='Missing TweakDB cache resource IDs by ownership',
        summary='Separates owned record fields (with or without archive consumers) from genuinely unowned flats across base and EP1.',
        cards=[
            ('Total traced', str(c['total'])),
            ('Owned total', str(c['owned'])),
            ('Owned + consumer', str(c['ownedWithArchiveConsumer'])),
            ('Owned only', str(c['ownedRecordOnly'])),
            ('Unowned flat', str(c['unownedFlat'])),
        ],
        scope=doc['scope'],
        rows=rows,
        columns=[('key', 'Key'), ('cls', 'Class'), ('prefixes', 'Table'), ('editions', 'Editions'),
                 ('fields', 'Fields'), ('sample', 'Sample flat'), ('reason', 'Explanation')],
        filter_key='cls',
        filter_label='Classes',
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    doc = build()
    encoded = (json.dumps(doc, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    html = render(doc).encode('utf-8')
    if args.check:
        need(OUT.exists() and OUT.read_bytes() == encoded, 'trace-cache-refs.json is out of date')
        need(TOUT.exists() and TOUT.read_bytes() == html, 'artifacts/CacheRefs.html is out of date')
        print(json.dumps({'ok': True, 'counts': doc['counts']}))
        return
    OUT.write_bytes(encoded)
    TOUT.parent.mkdir(parents=True, exist_ok=True)
    TOUT.write_bytes(html)
    print(json.dumps({'wrote': str(OUT), 'page': str(TOUT), 'counts': doc['counts']}))


if __name__ == '__main__':
    main()
