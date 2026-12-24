"""Build and check the Phase 6 kickoff inventory from stock PC 2.51.

Reads stock251 catalog SQLite and .local/structures/<gen>/index.sqlite strictly read-only.
Writes planning/p6-kickoff.json and docs/P6_KICKOFF.md.
"""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edgedb.p6_kickoff import (  # noqa: E402
    EXIT_CRITERIA,
    TARGET_ROOTS,
    WORK_PACKAGES,
    classify_lang_archives,
    render_kickoff_markdown,
)
from edgedb.storage import HOME, current, open_readonly  # noqa: E402

PLAN = ROOT / 'planning'
OUT = PLAN / 'p6-kickoff.json'
DOC = ROOT / 'docs' / 'P6_KICKOFF.md'
CAT = 'stock251'


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def build():
    dbfile = current(HOME, CAT)
    meta = json.loads((HOME / 'structures' / 'current.json').read_bytes())
    snap = meta['catalogs'][CAT]['snapshot']
    gen = meta['generation']
    ix_path = HOME / 'structures' / gen / 'index.sqlite'

    with closing(open_readonly(dbfile)) as db, closing(open_readonly(ix_path)) as ix:
        sha_counts = Counter()
        for (sha,) in db.execute("SELECT sha FROM inspections WHERE status='decoded'"):
            sha_counts[sha] += 1
        counts = {root: 0 for root in TARGET_ROOTS}
        for sha, cnt in sha_counts.items():
            row = ix.execute('SELECT root FROM records WHERE sha=?', (sha,)).fetchone()
            if row and row['root'] in counts:
                counts[row['root']] += cnt
        sources = [(r['id'], r['name']) for r in db.execute('SELECT id, name FROM sources ORDER BY id')]

    lang = classify_lang_archives(sources)
    return {
        'schema': 1,
        'phase': 'P6',
        'scope': 'offline-stock-2.51-kickoff',
        'status': 'ready-to-start',
        'catalog': CAT,
        'snapshot': snap,
        'generation': gen,
        'decodedResourceCounts': counts,
        'languageCoverage': lang,
        'workPackages': WORK_PACKAGES,
        'exitCriteria': EXIT_CRITERIA,
        'runtimeClaimsMade': False,
    }


def main():
    ap = argparse.ArgumentParser(description='Build or check Phase 6 kickoff artifacts.')
    ap.add_argument('--check', action='store_true', help='Verify committed kickoff files match live stock251 read-only scan.')
    args = ap.parse_args()

    report = build()
    raw_json = (json.dumps(report, indent=2, sort_keys=False) + '\n').encode('utf-8')
    raw_md = render_kickoff_markdown(report).encode('utf-8')

    if args.check:
        need(OUT.exists(), f'Missing {OUT}')
        need(DOC.exists(), f'Missing {DOC}')
        need(OUT.read_bytes() == raw_json, f'{OUT} is out of date; run tools/p6_kickoff.py')
        need(DOC.read_bytes() == raw_md, f'{DOC} is out of date; run tools/p6_kickoff.py')
    else:
        OUT.write_bytes(raw_json)
        DOC.write_bytes(raw_md)

    print(json.dumps({
        'ok': True,
        'status': report['status'],
        'quests': report['decodedResourceCounts']['questQuestResource'],
        'questPhases': report['decodedResourceCounts']['questQuestPhaseResource'],
        'scenes': report['decodedResourceCounts']['scnSceneResource'],
        'textLanguages': len(report['languageCoverage']['installedTextLanguages']),
        'voiceLanguages': len(report['languageCoverage']['installedVoiceLanguages']),
        'missingVoiceLanguages': len(report['languageCoverage']['textLanguagesWithoutVoicePack']),
    }))


if __name__ == '__main__':
    main()
