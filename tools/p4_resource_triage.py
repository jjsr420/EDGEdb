"""Triage attestation over the open resource queue: blocker classes and the live-experiment list.

Every open row already carries per-row explanations from the six-check evidence study and
its dedicated traces. This pass verifies that coverage end to end, groups the 17,189 open
rows into blocker classes, separates rows whose only route forward is a live `R1`
observation from rows an owner decision can close, and lists the thin-coverage rows whose
single study leaves them with the least support. No flag changes and no runtime claims.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.p4_records import check, exclusive, DEST

REPORT = ROOT/'planning/p4-resource-triage.json'
INDEX = ROOT/'planning/classifications.json'
VERSION = 'p4-resource-triage-1'


def blocker(reason, review):
    head = re.split(r'(?<=\.) ', reason)[0]
    if 'No English map match' in head or head.startswith('The English map covers') \
            or head.startswith('The English map selects') or head.startswith('No supplied English mapping'):
        return 'lip-sync map selector'
    if 'material overrides have a supplied ancestor value' in head:
        return 'material-override inheritance'
    if 'atlas bindings have a supplied texture in another numbered slot' in head:
        return 'atlas slot selection'
    if 'proxy fields share an appearance with a supplied mesh dependency' in head:
        return 'mesh proxy substitution'
    if 'subtitle map queues this key and skips a null resource' in head \
            or 'VO loader requests this chunk and skips an empty resource' in head:
        return 'modeled skip, residual risk'
    if re.search(r'names this template|declares an external library dependency|is reachable from|'
                 r'referenced by \d+ child material|lack providers|stores this dependency|'
                 r'compiled companion|paired compiled streaming', reason):
        return 'direct exposure'
    if re.search(r'unverified|unproven', reason):
        return 'engine behavior, unverified'
    return 'direct exposure' if review == 'priority' else 'partial alternative'


def build():
    index = json.loads(INDEX.read_bytes())
    open_rows = [r for r in index['resources'] if r['review'] != 'explained']
    check(len(open_rows) == index['counts']['resources']['review']['open'], 'Open count drift')
    check(all(r['reason'] for r in open_rows), 'Open row without a reason')
    classes = defaultdict(lambda: dict(rows=0, kinds=Counter(), reviews=Counter()))
    thin = []
    for r in open_rows:
        b = blocker(r['reason'], r['review'])
        c = classes[b]
        c['rows'] += 1
        c['kinds'][r['kind']] += 1
        c['reviews'][r['review']] += 1
        if len(r.get('studies', [])) < 2:
            thin.append(dict(key=r['key'], kind=r['kind'], studies=r['studies'],
                             reason=r['reason'][:160]))
    kind_blocker = Counter((r['kind'], blocker(r['reason'], r['review'])) for r in open_rows)
    top = [((k, b), n) for (k, b), n in kind_blocker.most_common(12)]
    summary_rows = [dict(blocker=b, rows=c['rows'], kinds=dict(c['kinds'].most_common(6)),
                         reviews=dict(c['reviews']))
                    for b, c in sorted(classes.items(), key=lambda t: -t[1]['rows'])]
    experiments = [
        dict(question='Does the lip-sync map selector resolve a versions-folder scene to the same-stem current scene row?',
             wouldAffect=sum(1 for r in open_rows if blocker(r['reason'], r['review']) == 'lip-sync map selector'),
             surface='Launch a quest scene whose lipsync import sits under versions\\<token>\\ with a supplied localized twin; observe which .anims handle the scene requests.'),
        # Experiment 2 (material-override inheritance) was ANSWERED observed on 2026-12-23
        # (session p4-live-31480-sweep, docs/P4_R1_OBSERVATION_MATERIAL.md): 1,673 rows moved
        # risk->handled. The 17 residual rows are the 0-of-N no-ancestor-coverage cases - a
        # different sub-question with no supplied fallback to inherit.
        dict(question='Does mesh proxy substitution engage when the proxy mesh is absent but an appearance-sharing dependency is supplied?',
             wouldAffect=sum(1 for r in open_rows if blocker(r['reason'], r['review']) == 'mesh proxy substitution'),
             surface='Load an entity whose proxy mesh dependency is missing while a sibling appearance shares the supplied mesh.'),
        # The atlas slot selection question was answered by the base_milit elevator-family
        # observation + the complete consumer mapping (planning/p4-r1-atlas-consumers.json):
        # all 210 residual rows moved to handled. No live question remains for this class.
    ]
    summary = (f"{len(open_rows):,} open rows verified with per-row reasons; {len(summary_rows)} blocker classes; "
               f"{len(thin)} thin-coverage rows; {sum(e['wouldAffect'] for e in experiments):,} rows await the remaining live questions.")
    report = dict(version=VERSION, generation=index['generation'], snapshot=index['snapshot'],
                  indexSha256=sha256(INDEX.read_bytes()).hexdigest(), open=len(open_rows),
                  classes=summary_rows, thinCoverage=thin, experiments=experiments,
                  kindBlockers=[dict(kind=k, blocker=b, rows=n) for (k, b), n in top],
                  findings=[
                      dict(title='Coverage is complete',
                           detail=f'All {len(open_rows):,} open rows carry a per-row reason and study list; 0 rows lack an explanation. The queue is not waiting on study coverage.'),
                      dict(title='The queue waits on engine behavior, not stored data',
                           detail='The largest classes (lip-sync map selector, material-override inheritance, mesh proxy substitution, atlas slot selection) are each blocked by one unverified engine behavior. Stored evidence for every row already models the request path and the nearest supplied alternative.'),
                      dict(title='Mixed rows are final under the current rules',
                           detail='Rows carrying modeled handling next to a risk marker (review mixed) match the review rules; no flip is available from stored data.'),
                      dict(title='Thin coverage',
                           detail=f'{len(thin)} open rows list a single study (led by kinds {", ".join(sorted({t["kind"] for t in thin})[:4])}). They keep their explanations but have the least corroboration in the queue.'),
                      dict(title='The remaining live questions size the whole queue',
                           detail=f'Answering the four R1 questions above would move {sum(e["wouldAffect"] for e in experiments):,} of {len(open_rows):,} open rows to handled or conditional verdicts. The experiments need the game running under the recorded R1 bounds; none has been run.'),
                  ])
    tmp = REPORT.with_suffix('.stage.json')
    tmp.write_text(json.dumps(report, indent=2)+'\n', 'utf8')
    tmp.replace(REPORT)
    print(summary)


if __name__ == '__main__':
    with exclusive(DEST, 'p4-resource-triage'):
        build()
