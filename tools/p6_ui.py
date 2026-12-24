"""Build and check Phase 6.4 UI, journal, atlas, and style traceability report.

Scans all decoded inkWidgetLibraryResource, inkTextureAtlas, inkStyleResource, and
gameJournalResource entries in stock PC 2.51 strictly read-only.
Writes planning/p6-ui.json and docs/P6_UI.md.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p6_ui import UI_ROOTS, render_ui_markdown  # noqa: E402
from edgedb.storage import HOME, current, open_readonly  # noqa: E402
from edgedb.structures import Objects  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p6-ui.json'
DOC = ROOT / 'docs' / 'P6_UI.md'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def _int(val):
    try:
        return int(val)
    except (TypeError, ValueError):
        return 0


def build():
    dbfile = current(HOME, CAT)
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    folder = HOME / 'structures' / gen
    ix_path = folder / 'index.sqlite'

    counts = {r: 0 for r in UI_ROOTS}
    library_items = 0
    texture_slots = 0
    atlas_parts = 0
    styles = 0
    journal_chunks = 0
    outgoing_edges = 0
    atlas_sample = None

    with closing(open_readonly(dbfile)) as db, closing(open_readonly(ix_path)) as ix:
        target_shas = {
            r[0]: r[1]
            for r in ix.execute(
                "SELECT sha, root FROM records WHERE root IN "
                "('inkWidgetLibraryResource','inkTextureAtlas','inkStyleResource','gameJournalResource')"
            )
        }
        insp_rows = [
            (r[0], r[1], r[2], r[3], target_shas[r[3]])
            for r in db.execute("SELECT sid, ordinal, k, sha FROM inspections WHERE status='decoded' ORDER BY sid, ordinal")
            if r[3] in target_shas
        ]

        for sid, ord_, key, sha, root_cls in insp_rows:
            counts[root_cls] += 1
            outgoing_edges += db.execute(
                "SELECT count(*) FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h'",
                (key, sid, ord_),
            ).fetchone()[0]
            o = Objects(folder, ix, {'sha': sha})
            if root_cls == 'inkWidgetLibraryResource':
                for r in o.fields(0):
                    if r[0] == 'libraryItems' and r[4] == 'array':
                        library_items += _int(r[5])
            elif root_cls == 'inkTextureAtlas':
                for r in o.fields(0):
                    if r[0] == 'slots' and r[4] == 'array':
                        texture_slots += _int(r[5])
                    elif r[0].endswith('.parts') and r[4] == 'array':
                        atlas_parts += _int(r[5])
                    elif atlas_sample is None and r[0].endswith('.partName') and r[4] == 'scalar' and r[5]:
                        nm = db.execute('SELECT name FROM names WHERE k=? LIMIT 1', (key,)).fetchone()
                        atlas_sample = {
                            'atlasKey': key,
                            'atlasPath': nm[0] if nm else None,
                            'sid': sid,
                            'ordinal': ord_,
                            'chunk': 0,
                            'partName': r[5],
                        }
            elif root_cls == 'inkStyleResource':
                for r in o.fields(0):
                    if r[0] == 'styles' and r[4] == 'array':
                        styles += _int(r[5])
            elif root_cls == 'gameJournalResource':
                for obj in o.objects:
                    if obj[0].startswith('gameJournal'):
                        journal_chunks += 1

    total = sum(counts.values())
    counts['totalResources'] = total
    counts['libraryItems'] = library_items
    counts['textureSlots'] = texture_slots
    counts['atlasParts'] = atlas_parts
    counts['styles'] = styles
    counts['journalEntryChunks'] = journal_chunks
    counts['outgoingImportEdges'] = outgoing_edges

    return {
        'schema': 1,
        'phase': 'P6',
        'package': 'P6.4',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'counts': counts,
        'atlasPartSample': atlas_sample,
        'runtimeClaimsMade': False,
    }


def main():
    ap = argparse.ArgumentParser(description='Build or check P6.4 UI/journal/atlas/style traceability report.')
    ap.add_argument('--check', action='store_true', help='Verify JSON and markdown match live stock251 scan.')
    args = ap.parse_args()
    report = build()
    raw_json = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_ui_markdown(report).encode('utf-8')
    if args.check:
        need(OUT.exists(), f'Missing {OUT}')
        need(DOC.exists(), f'Missing {DOC}')
        need(OUT.read_bytes() == raw_json, f'{OUT} is out of date')
        need(DOC.read_bytes() == raw_md, f'{DOC} is out of date')
    else:
        OUT.write_bytes(raw_json)
        DOC.write_bytes(raw_md)
    print(json.dumps({'ok': True, **report['counts']}))


if __name__ == '__main__':
    main()
