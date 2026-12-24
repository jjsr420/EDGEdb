"""Portable catalog with explicitly synthetic selectors and one bad record."""
import json
from pathlib import Path
from .storage import Build, fingerprint

FIXTURE = Path(__file__).with_name('demo.json')


def demo(home):
    doc = json.loads(FIXTURE.read_text(encoding='utf8'))
    with Build(home, 'demo', doc, clean=True) as job:
        db = job.db
        names = dict(doc['labels'])
        provided = set()
        count = 0
        with db:
            for sid, source in enumerate(doc['sources'], 1):
                rows = source['rows']
                db.execute('INSERT INTO sources(id,name,total,distinctIds) VALUES(?,?,?,?)',
                           (sid, source['name'], len(rows), len(set(r[0] for r in rows))))
                for ordinal, (key, name) in enumerate(rows):
                    provided.add(key)
                    count += 1
                    if name:
                        names[key] = name
                    db.execute('INSERT INTO providers(k,sid,ordinal,digest) VALUES(?,?,?,?)',
                               (key, sid, ordinal, fingerprint([sid, ordinal, key])))
            db.executemany("INSERT INTO names VALUES(?,?,'synthetic')", names.items())
            issues = 0
            for i, row in enumerate(doc['links']):
                if len(row) != 5 or row[0] not in provided:
                    issues += 1
                    db.execute('INSERT INTO issues VALUES(?,?)',
                               (row[0], f'links[{i}] lacks a readable binding. Coverage is incomplete.'))
                    continue
                src, dst, verb, location, guard = row
                db.execute('INSERT INTO edges(src,dst,label,verb,location,guard) VALUES(?,?,?,?,?,?)',
                           (src, dst, f'link-{i}', verb, location, json.dumps(guard)))
            for field in ('scenarios', 'profiles'):
                db.execute('INSERT INTO meta VALUES(?,?)', (field, json.dumps(doc[field])))
        info = dict(kind='fixture', title='Scenario lab', rows=count, distinct=len(provided),
                    named=len(provided.intersection(names)), sources=len(doc['sources']),
                    edges=len(doc['links'])-issues, issues=issues, examples=doc['examples'],
                    profiles=list(doc['profiles']), scenarios=list(doc['scenarios']),
                    scope='Synthetic records only. One malformed event limits caller coverage.')
        return job.publish(info, 'fixture-v1')
