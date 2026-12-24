"""Trace all 101 previously unexplained stock 2.51 missing material parent IDs.

Run from EDGEdb:
    python.exe -B tools/trace_parent_materials.py [--check]
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.parent_materials import summarize_parent_row, classification_reason
from edgedb.trace_page import render_trace_page
from edgedb.storage import HOME, current

PLAN = ROOT / 'planning'
OUT = PLAN / 'trace-parent-materials.json'
TOUT = ROOT / 'artifacts/ParentMaterials.html'
CAT = 'stock251'
SCOPE = ('Stock PC 2.51 only. Joins missing material parent IDs with no prior classification flag to trace-materials.json '
         'parentStates and mesh/particle uses. Assigned mesh slots stay open as risk; unselected-only parents remain unexplained.')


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
               for name in ('fresh-imports', 'classify-physical', 'trace-materials')}
    fresh = read('fresh-imports')
    cp = read('classify-physical')
    tm = read('trace-materials')['catalogs'][CAT]
    need(fresh['catalog'] == cp['catalog'] == CAT and fresh['snapshot'] == cp['snapshot'] == tm['snapshot'] == snapshot,
         'Snapshot mismatch')
    uses_by_parent = defaultdict(list)
    for u in tm['uses']:
        uses_by_parent[u['parent']].append(u)
    external = {x['key'] for x in fresh['missing']}
    by_id = {}
    for k in sorted(cp['byID']):
        if k in external:
            continue
        p = cp['byID'][k]
        if p.get('kind') != 'parent' or p.get('flags'):
            continue
        state_counts = tm['parentStates'].get(k, {})
        summary = summarize_parent_row(state_counts, uses_by_parent.get(k, []))
        row = {'key': k, 'path': p.get('path'), **summary}
        row['reason'] = classification_reason(row)
        by_id[k] = row

    counts = {
        'total': len(by_id),
        'classes': dict(sorted(Counter(r['cls'] for r in by_id.values()).items())),
        'assignedMeshSlot': sum(1 for r in by_id.values() if r['cls'] == 'assigned-mesh-slot'),
        'unselectedOnly': sum(1 for r in by_id.values() if r['cls'] == 'unselected-only'),
        'totalAssignedUses': sum(r['assigned'] for r in by_id.values()),
        'totalEveryLookUses': sum(r['everyLookUses'] for r in by_id.values()),
        'totalEmbeddedUses': sum(r['embeddedUses'] for r in by_id.values()),
    }
    return {
        'schema': 'edgedb.trace-parent-materials.1',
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
            'assigned': r['assigned'],
            'unselected': r['unselected'],
            'everyLook': r['everyLookUses'],
            'hosts': r['hostCount'],
            'sampleHost': r['sampleHosts'][0] if r['sampleHosts'] else '',
            'reason': r['reason'],
        }
        for r in doc['byID'].values()
    ]
    return render_trace_page(
        title='EDGEdb · Missing Parent Material Trace',
        kicker='Stock 2.51 · Unexplained Material Parents',
        heading='Missing material parents joined to mesh appearance slots',
        summary='Joins every previously unexplained missing parent material ID to trace-materials.json host assignments.',
        cards=[
            ('Total traced', str(c['total'])),
            ('Assigned slots', str(c['assignedMeshSlot'])),
            ('Unselected only', str(c['unselectedOnly'])),
            ('Assigned uses', str(c['totalAssignedUses'])),
            ('Every-look uses', str(c['totalEveryLookUses'])),
            ('Embedded uses', str(c['totalEmbeddedUses'])),
        ],
        scope=doc['scope'],
        rows=rows,
        columns=[('key', 'Key'), ('cls', 'Class'), ('assigned', 'Assigned'), ('unselected', 'Unselected'),
                 ('everyLook', 'Every look'), ('hosts', 'Hosts'), ('sampleHost', 'Sample host'), ('reason', 'Explanation')],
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
        need(OUT.exists() and OUT.read_bytes() == encoded, 'trace-parent-materials.json is out of date')
        need(TOUT.exists() and TOUT.read_bytes() == html, 'artifacts/ParentMaterials.html is out of date')
        print(json.dumps({'ok': True, 'counts': doc['counts']}))
        return
    OUT.write_bytes(encoded)
    TOUT.parent.mkdir(parents=True, exist_ok=True)
    TOUT.write_bytes(html)
    print(json.dumps({'wrote': str(OUT), 'page': str(TOUT), 'counts': doc['counts']}))


if __name__ == '__main__':
    main()
