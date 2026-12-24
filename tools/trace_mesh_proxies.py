"""Trace all 442 previously unexplained stock 2.51 missing mesh IDs.

Run from EDGEdb:
    python.exe -B tools/trace_mesh_proxies.py [--check]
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
from edgedb.mesh_proxies import classify_mesh_role, classification_reason
from edgedb.trace_page import render_trace_page
from edgedb.storage import HOME, current

PLAN = ROOT / 'planning'
OUT = PLAN / 'trace-mesh-proxies.json'
TOUT = ROOT / 'artifacts/MeshTrace.html'
CAT = 'stock251'
SCOPE = ('Stock PC 2.51 only. Covers all missing mesh IDs whose prior classification row had no risk/conditional/handled '
         'flag (418 proxyMesh, 21 resolvedDependencies[], 3 physical-only cooked world slots). No provider or replacement '
         'is invented; peer meshes share an appearance without proving substitution.')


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
               for name in ('fresh-imports', 'classify-imports', 'classify-resources', 'classify-physical')}
    fresh = read('fresh-imports')
    traces = read('classify-imports')
    cr = read('classify-resources')
    cp = read('classify-physical')
    for name, doc in (('fresh-imports', fresh), ('classify-imports', traces),
                      ('classify-resources', cr), ('classify-physical', cp)):
        need(doc['catalog'] == CAT and doc['snapshot'] == snapshot and doc.get('generation', generation) == generation,
             f'Snapshot mismatch in {name}')

    external = {x['key']: x for x in fresh['missing']}
    physical = {x['key']: x for x in fresh['physical']}
    by_id = {}
    for k in sorted(external.keys() | physical.keys()):
        x = external.get(k)
        p = cp['byID'].get(k)
        cr_row = cr['byID'].get(k)
        if x is not None:
            if x.get('kind') != 'mesh' or not cr_row or cr_row.get('flags'):
                continue
        else:
            if not p or p.get('kind') != 'mesh' or p.get('flags'):
                continue
        cls, a, b = classify_mesh_role(cr_row, p)
        slots = len(traces['byID'][k]['slots']) if k in traces['byID'] else 0
        row = {
            'key': k,
            'path': (x or p).get('path'),
            'cls': cls,
            'slotCount': slots,
            'bindings': int(cr_row.get('bindings', 0)) if cr_row else 0,
            'roles': dict(sorted((cr_row.get('roles') or {}).items())) if cr_row else {},
            'proxyFields': a if cls.startswith('proxy-') else 0,
            'otherMesh': b if cls.startswith('proxy-') else 0,
            'placed': a if cls.startswith('cooked-') else 0,
            'hidden': b if cls.startswith('cooked-') else 0,
            'priorReason': (cr_row or p).get('reason', ''),
        }
        row['reason'] = classification_reason(row)
        by_id[k] = row

    counts = {
        'total': len(by_id),
        'classes': dict(sorted(Counter(r['cls'] for r in by_id.values()).items())),
        'proxyTotal': sum(1 for r in by_id.values() if r['cls'].startswith('proxy-')),
        'proxyWithPeer': sum(1 for r in by_id.values() if r['cls'] == 'proxy-with-peer'),
        'proxyNoPeer': sum(1 for r in by_id.values() if r['cls'] == 'proxy-no-peer'),
        'resolvedDependency': sum(1 for r in by_id.values() if r['cls'] == 'resolved-dependency'),
        'cookedVisibilityOff': sum(1 for r in by_id.values() if r['cls'] == 'cooked-visibility-off'),
        'totalBindings': sum(r['bindings'] for r in by_id.values()),
    }
    return {
        'schema': 'edgedb.trace-mesh-proxies.1',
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
            'path': r['path'] or '(unnamed)',
            'cls': r['cls'],
            'slots': r['slotCount'],
            'bindings': r['bindings'],
            'peer': r['otherMesh'] if r['cls'].startswith('proxy-') else (f"{r['hidden']}/{r['placed']} hidden" if r['cls'].startswith('cooked-') else '-'),
            'reason': r['reason'],
        }
        for r in doc['byID'].values()
    ]
    return render_trace_page(
        title='EDGEdb · Mesh Proxy & Dependency Trace',
        kicker='Stock 2.51 · Unexplained Mesh Trace',
        heading='Missing mesh proxies, resolved dependencies and cooked slots',
        summary='Typed field classification for every previously unexplained missing mesh ID in stock 2.51.',
        cards=[
            ('Total traced', str(c['total'])),
            ('Proxy w/ peer', str(c['proxyWithPeer'])),
            ('Proxy no peer', str(c['proxyNoPeer'])),
            ('Resolved dep', str(c['resolvedDependency'])),
            ('Cooked hidden', str(c['cookedVisibilityOff'])),
            ('Total bindings', f"{c['totalBindings']:,}"),
        ],
        scope=doc['scope'],
        rows=rows,
        columns=[('key', 'Key'), ('cls', 'Class'), ('path', 'Path'), ('slots', 'Slots'),
                 ('bindings', 'Bindings'), ('peer', 'Peer / Vis'), ('reason', 'Explanation')],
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
        need(OUT.exists() and OUT.read_bytes() == encoded, 'trace-mesh-proxies.json is out of date')
        need(TOUT.exists() and TOUT.read_bytes() == html, 'artifacts/MeshTrace.html is out of date')
        print(json.dumps({'ok': True, 'counts': doc['counts']}))
        return
    OUT.write_bytes(encoded)
    TOUT.parent.mkdir(parents=True, exist_ok=True)
    TOUT.write_bytes(html)
    print(json.dumps({'wrote': str(OUT), 'page': str(TOUT), 'counts': doc['counts']}))


if __name__ == '__main__':
    main()
