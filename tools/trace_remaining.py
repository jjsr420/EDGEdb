"""Generate planning/trace-remaining.json and artifacts/RemainingTrace.html (acyclic, offline)."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.remaining_traces import (  # noqa: E402
    REFERENCED_KINDS,
    classify_referenced_resource,
    referenced_reason,
)
from edgedb.storage import HOME  # noqa: E402
from edgedb.trace_page import render_trace_page  # noqa: E402
from tools.re_record_lookup import EXE_SHA, need  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'trace-remaining.json'
PAGE = ROOT / 'artifacts' / 'RemainingTrace.html'
CAT = 'stock251'
UPSTREAM = (
    'fresh-imports',
    'fresh-install',
    'fresh-records',
    'classify-imports',
    'classify-anims',
    'classify-resources',
    'classify-json',
    'classify-physical',
    'trace-mesh-proxies',
    'trace-cache-refs',
    'trace-parent-materials',
    'trace-inkatlas',
    'trace-widgetdeps',
)
FLAG_ORDER = {'risk', 'conditional', 'handled', 'compiled', 'metadata'}


def digest(path):
    with path.open('rb') as f:
        h = sha256()
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
        return h.hexdigest()


def load(name):
    return json.loads((PLAN / (name + '.json')).read_bytes())


def build():
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snapshot = meta['catalogs'][CAT]['snapshot']
    sources = {name: {'file': name + '.json', 'sha256': digest(PLAN / (name + '.json'))} for name in UPSTREAM}
    docs = {name: load(name) for name in UPSTREAM}
    for name, doc in docs.items():
        need(doc['catalog'] == CAT, 'Wrong catalog in ' + name)
        need(doc['snapshot'] == snapshot, 'Snapshot mismatch in ' + name)

    fi = docs['fresh-imports']
    before = docs['fresh-install']
    donor = {x['key']: x for x in before.get('missingResources', []) if x.get('analysis')}
    ci = docs['classify-imports']['byID']
    ca = docs['classify-anims']['byID']
    cr = docs['classify-resources']['byID']
    cj = docs['classify-json']['byID']
    cp = docs['classify-physical']['byID']
    mp = docs['trace-mesh-proxies']['byID']
    tcr = docs['trace-cache-refs']['byID']
    tpm = docs['trace-parent-materials']['byID']
    ti = docs['trace-inkatlas']['byID']
    tw = docs['trace-widgetdeps']['byID']

    # Reproduce the exact set of resources that remain unexplained upstream (no read of classifications.json)
    by_id = {}
    records_by_id = {}

    population = sorted(ci.keys() | cp.keys())
    for k in population:
        tags = set()
        tr = ci.get(k)
        p = cp.get(k)
        kind = None
        path = None
        if tr:
            res = cr.get(k)
            js = cj.get(k)
            an = ca.get(k)
            src = res or js or an
            need(src is not None, 'Missing classify-resources/json/anims for ' + k)
            tags.update(src.get('flags') or ())
            if k in ti or k in tw or k in mp:
                tags.add('risk')
            if res is not None:
                kind = (res.get('kind') or (src.get('path') or '').rsplit('.', 1)[-1]).lower()
        if p:
            tags.update(p.get('flags') or ())
            if p.get('kind') == 'origin':
                tags.add('metadata')
            if k in mp:
                tags.add('risk')
            if k in tcr and tcr[k].get('hasOwner'):
                tags.add('risk')
            if k in tpm and tpm[k].get('cls') == 'assigned-mesh-slot':
                tags.add('risk')
        if k in donor:
            tags.update(['handled', 'risk'])

        # Resolve kind & path from fresh-imports rows if needed
        if tags & FLAG_ORDER:
            continue

        # Infer kind/path from upstream entries
        if p and not tr:
            kind = p['kind']
            if kind == 'cache':
                row_c = tcr[k]
                by_id[k] = {
                    'key': k,
                    'group': 'resources',
                    'kind': 'cache',
                    'path': None,
                    'cls': 'unowned-flat',
                    'hasReference': False,
                    'status': 'unowned-confirmed',
                    'bindings': row_c['totalFields'],
                    'hostCount': len(row_c['editionNames']),
                    'importSlots': 0,
                    'hostEntries': 0,
                    'roles': row_c['prefixes'],
                    'groups': [],
                    'syncSlots': 0,
                    'reason': row_c['reason'],
                }
            elif kind == 'parent':
                row_p = tpm[k]
                by_id[k] = {
                    'key': k,
                    'group': 'resources',
                    'kind': 'parent',
                    'path': None,
                    'cls': 'unselected-only',
                    'hasReference': False,
                    'status': 'unselected-confirmed',
                    'bindings': row_p['totalUses'],
                    'hostCount': row_p['hostCount'],
                    'importSlots': 0,
                    'hostEntries': 0,
                    'roles': ['unselected'],
                    'groups': [],
                    'syncSlots': 0,
                    'reason': row_p['reason'],
                }
            else:
                raise ValueError(f'Unexpected physical-only unexplained {k} kind={kind}')
            continue

        # Import-backed unexplained resource (will be filled with path below)
        by_id[k] = {'_pending': True}

    # Fill path/kind from fresh-imports targets (single pass)
    target_info = {}
    for row in fi['missing']:
        key = row.get('key') or ('depot:' + str(row['id']))
        if key in by_id and by_id[key].get('_pending'):
            target_info[key] = row

    for k in sorted(k for k, v in by_id.items() if v.get('_pending')):
        info = target_info.get(k)
        need(info is not None, 'Missing fresh-imports row for ' + k)
        path = info.get('path') or info.get('name') or ''
        ext = path.rsplit('.', 1)[-1].lower() if '.' in path else (info.get('kind') or 'unknown')
        kind = ext
        need(kind in REFERENCED_KINDS, f'Unexpected unexplained kind {kind} for {k}')
        tr = ci[k]
        res = cr.get(k)
        js = cj.get(k)
        roles = sorted((res.get('roles') or {}).keys()) if res else [f'locVoLanguageDataMap ({js["locale"]})']
        slots = tr.get('slots') or ()
        bindings = sum(len(s[6]) for s in slots)
        import_slots = len(slots)
        host_count = len({s[0] for s in slots})
        host_entries = len({(s[1], s[2]) for s in slots})
        groups = sorted(tr.get('groups') or ())
        sync_slots = sum(s[5] == 0 for s in slots)
        locale = js.get('locale') if js else None
        cls = classify_referenced_resource(kind, path, roles, route=(js.get('route') if js else None), locale=locale)
        reason = referenced_reason(kind, cls, path, bindings, host_count, roles, groups,
                                   locale=locale, import_slots=import_slots)
        by_id[k] = {
            'key': k,
            'group': 'resources',
            'kind': kind,
            'path': path,
            'cls': cls,
            'hasReference': True,
            'status': 'referenced-confirmed',
            'bindings': bindings,
            'hostCount': host_count,
            'importSlots': import_slots,
            'hostEntries': host_entries,
            'roles': roles,
            'groups': groups,
            'syncSlots': sync_slots,
            'reason': reason,
        }

    # Unlisted/orphan TweakDB records from fresh-install
    for x in before['sharedRecordIDs']:
        if x['callerEvidence'] != 'unlisted':
            continue
        rk = 'tdb:' + x['id']
        name = x['name']
        cand = x.get('candidate') or 'untyped'
        f_count = f"{x['fields']} field" + ('' if x['fields'] == 1 else 's')
        u_count = f"{x['uses']} slot" + ('' if x['uses'] == 1 else 's')
        reason = (
            f'Orphan TweakDB record candidate ({name}, {cand}): fields survive in both base and ep1 '
            f'caches across {f_count} and {u_count}, with no path from any listed record. '
            f'No effective runtime class or caller is proven in stock 2.51.'
        )
        records_by_id[rk] = {
            'key': rk,
            'id': x['id'],
            'group': 'records',
            'kind': cand,
            'path': name,
            'cls': 'orphan-record',
            'hasReference': False,
            'status': 'orphan-confirmed',
            'bindings': x['fields'],
            'hostCount': x['uses'],
            'roles': ['unlisted-cache-only'],
            'groups': [],
            'syncSlots': 0,
            'reason': reason,
        }

    all_rows = list(by_id.values()) + list(records_by_id.values())
    status_counts = Counter(r['status'] for r in all_rows)
    kind_counts = Counter(r['kind'] for r in by_id.values())
    class_counts = Counter(r['cls'] for r in all_rows)

    doc = {
        'schema': 'edgedb.trace-remaining.1',
        'catalog': CAT,
        'snapshot': snapshot,
        'generation': meta['generation'],
        'build': fi['build'],
        'exeSha256': EXE_SHA,
        'sources': sources,
        'counts': {
            'totalResources': len(by_id),
            'totalRecords': len(records_by_id),
            'total': len(all_rows),
            'referencedResources': sum(1 for r in by_id.values() if r['hasReference']),
            'unownedResources': sum(1 for r in by_id.values() if not r['hasReference']),
            'orphanRecords': len(records_by_id),
            'stillUnexplained': sum(1 for r in by_id.values() if not r['hasReference']) + len(records_by_id),
            'statuses': dict(sorted(status_counts.items())),
            'resourceKinds': dict(sorted(kind_counts.items())),
            'classes': dict(sorted(class_counts.items())),
        },
        'byID': dict(sorted(by_id.items())),
        'recordsByID': dict(sorted(records_by_id.items())),
    }
    return doc


def render_html(doc):
    c = doc['counts']
    fmt = lambda n: format(n, ',')
    rows = []
    for r in sorted(
        list(doc['byID'].values()) + list(doc['recordsByID'].values()),
        key=lambda x: (0 if x['hasReference'] else 1, x['kind'], x['key']),
    ):
        rows.append({
            'key': r['key'],
            'kind': r['kind'],
            'cls': r['cls'],
            'status': r['status'],
            'path': r['path'] or '—',
            'refs': f"{r['bindings']} / {r['hostCount']}" + (f" ({r['importSlots']} slots)" if 'importSlots' in r else ''),
            'reason': r['reason'],
            'detail': 'Classifications.html#group=' + ('records' if r['key'].startswith('tdb:') else 'resources') +
                      '&q=' + quote(r['key'], safe=''),
        })
    cache_flats = sum(1 for r in doc['byID'].values() if r['status'] == 'unowned-confirmed')
    unselected = sum(1 for r in doc['byID'].values() if r['status'] == 'unselected-confirmed')
    cards = [
        ('Total traced', fmt(c['total'])),
        ('Referenced → risk', fmt(c['referencedResources'])),
        ('Kept unexplained', fmt(c['stillUnexplained'])),
        ('Unowned cache flats', fmt(cache_flats)),
        ('Unselected parent', fmt(unselected)),
        ('Orphan records', fmt(c['orphanRecords'])),
    ]
    return render_trace_page(
        title='Remaining stock gaps trace',
        kicker='EDGEdb · Stock PC 2.51 · Offline',
        heading=f"Remaining stock gaps traced ({c['totalResources']} resources + {c['totalRecords']} records)",
        summary=(f"All {c['totalResources']} resources and {c['totalRecords']} records left unexplained by earlier studies are now individually traced. "
                 f"{c['referencedResources']} referenced resources move to risk / priority. "
                 f"{c['stillUnexplained']} items keep the unexplained label because no stronger evidence exists."),
        cards=cards,
        scope=(f"{c['stillUnexplained']} items stay unexplained: {cache_flats} unowned TweakDB cache flats have no owner, "
               f"{unselected} parent material has no selected slot, and {c['orphanRecords']} orphan records have no listed caller. "
               'Missing direct providers stay absent; no substitution or redirect is applied. Snapshot ' + doc['snapshot'][:12] + '…'),
        rows=rows,
        columns=[
            ('key', 'Key'),
            ('kind', 'Kind'),
            ('cls', 'Class'),
            ('status', 'Status'),
            ('path', 'Path / Name'),
            ('refs', 'Fields / Owners'),
            ('reason', 'Explanation'),
            ('detail', 'Detail'),
        ],
        filter_key='status',
        filter_label='Status',
        links=[('Complete evidence ↓', '../planning/trace-remaining.json'),
               ('Guide', '../docs/TRACE_REMAINING.md'), ('Appearances', 'Appearances.html'),
               ('Classifications', 'Classifications.html')],
        detail=True,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check', action='store_true')
    args = p.parse_args()
    doc = build()
    blob = (json.dumps(doc, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    html = render_html(doc).encode('utf-8')
    if args.check:
        need(OUT.is_file() and OUT.read_bytes() == blob, 'Rebuild ' + OUT.name)
        need(PAGE.is_file() and PAGE.read_bytes() == html, 'Rebuild ' + PAGE.name)
        print(json.dumps({'ok': True, 'counts': doc['counts']}))
        return
    OUT.write_bytes(blob)
    PAGE.write_bytes(html)
    print(json.dumps({'wrote': [str(OUT), str(PAGE)], 'counts': doc['counts']}))


if __name__ == '__main__':
    main()
