"""Read the six independent tests for one pinned game snapshot. No provider is rewritten."""
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
import json

from .storage import ROOT, open_readonly
from .classification import CAT, OUT
from .query import read_info,typed

PLAN=ROOT/'planning'
INDEX=PLAN/'evidence.json'
ROWS=PLAN/'evidence.jsonl'
METHODS={'explicit':'Stored references','implicit':'Naming patterns','historical':'Builds and revisions',
         'structural':'Structural comparisons','behavior':'Selection and failure','negative':'Negative evidence'}
SCHEMA='edgedb.evidence.1'


def stamp(path):
    st=path.stat()
    return st.st_mtime_ns,st.st_size


@lru_cache(1)
def load_index(version):
    data=json.loads(INDEX.read_bytes())
    if (data['schema']!=SCHEMA or data['catalog']!=CAT or data['methods']!=METHODS
            or data['sources']['classifications']!=sha256(OUT.read_bytes()).hexdigest()
            or ROWS.stat().st_size!=data['bytes']):
        raise ValueError('Evidence changed. Check the published stock251 study.')
    return data


def detail(fp,entry):
    fp.seek(entry['offset'])
    raw=fp.read(entry['length'])
    if sha256(raw).hexdigest()!=entry['sha256']:
        raise ValueError('Evidence row changed. Reload after publication.')
    obj=json.loads(raw)
    if obj['key']!=entry['key'] or set(obj['methods'])!=set(METHODS):
        raise ValueError('Mismatched evidence row')
    return obj


def search(path,catalog,*,key='',q='',kind='',method='',state='',tag='',review='',limit=20,offset=0):
    if catalog!=CAT or method and method not in METHODS or state and not method or len(q)>512:
        raise ValueError('Invalid evidence parameters. Use stock251 and a named method for state.')
    if not (1<=limit<=100 and 0<=offset<2**31):
        raise ValueError('Limit must be 1 to 100 and offset must be nonnegative')
    data=load_index((stamp(INDEX),stamp(OUT),stamp(ROWS)))
    with closing(open_readonly(path)) as db:
        meta=read_info(db)
    if (meta['id'],meta['snapshot'],meta['build'])!=(CAT,data['snapshot'],data['build']):
        raise ValueError('Snapshot does not match the six-method study')
    if (tag and tag not in data['tags'] or state and state not in data['states'][method]
            or review and review not in ('priority','mixed','unexplained','explained','open')):
        raise ValueError('Unknown evidence filter')
    target=typed(key) if key else ''
    words=q.casefold().split()
    def include(row):
        if target and row['key']!=target or kind and row['kind']!=kind:return False
        if tag and tag not in row['tags'] or state and row['states'][method]!=state:return False
        if review and (row['review']=='explained' if review=='open' else row['review']!=review):return False
        if not words:return True
        text=' '.join([row['key'],row['path'] or '',row.get('candidate') or '',row['kind'],row['focus']]).casefold()
        return all(w in text for w in words)
    result={k:data[k] for k in ('schema','catalog','snapshot','generation','build','scope','methods','sources','tags','states','counts')}
    rows=[r for r in data['rows'] if include(r)]
    with ROWS.open('rb') as fp:
        answers=[detail(fp,r) for r in rows[offset:offset+limit]]
    return dict(result,total=len(rows),offset=offset,matches=answers,
                nextOffset=offset+limit if offset+limit<len(rows) else None)


def report(data):
    lines=['# EDGEdb · 2.51 reference evidence',data['scope'],f"{data['total']:,} "+("match" if data["total"]==1 else "matches")]
    for item in data['matches']:
        lines+=['','## '+(item['path'] or item['key']),item['key']+' · '+item['pathBasis']]
        if item.get('candidate'):lines+=['Candidate spelling · '+item['candidate']]
        for name,label in METHODS.items():
            row=item['methods'][name]
            lines.extend(['',label+' · '+row['state'],row['summary']])
        lines+=['','Remaining question · '+item['question']]
    return '\n'.join(lines)+'\n'
