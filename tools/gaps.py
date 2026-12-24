"""Generate a searchable, private list of unresolved file imports across both builds."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edgedb.storage import ROOT, HOME, current
from edgedb.query import Reader
from edgedb.vocabulary import describe
from edgedb.hud import stylesheet


def scan(reader, source_index):
    db = reader.db
    present = {key for key, in db.execute('SELECT DISTINCT k FROM providers')}
    counts = Counter()
    sources = defaultdict(Counter)
    for key,src in db.execute("SELECT dst,src FROM edges NOT INDEXED WHERE verb='imports'"):
        if key not in present:
            counts[key] += 1
            sources[key][src] += 1
    expected = reader.info['deep']
    if len(counts) != expected['missing'] or sum(counts.values()) != expected['missingOccurrences']:
        raise ValueError('Unresolved list does not match scan counts')
    indexes = {}
    for src in sorted({src for refs in sources.values() for src in refs}):
        name = reader.name(src)
        label = describe(src,name)
        indexes[src] = source_index.setdefault((src,label['title'],name or ''),len(source_index))
    return {key:(reader.name(key),len(sources[key]),n,
                 sorted((indexes[src],repeats) for src,repeats in sources[key].items()))
            for key,n in counts.items()}


def generate():
    versions = {}
    source_index = {}
    catalogs = []
    for key in ['stock25','stock251']:
        with Reader(current(HOME,key)) as reader:
            versions[key] = scan(reader,source_index)
            catalogs.append(reader.info['snapshot'])
    a, b = versions.values()
    combined = []
    for key in sorted(a.keys()|b.keys()):
        left = a.get(key)
        right = b.get(key)
        if left and right and left[0] != right[0]:
            raise ValueError('Conflicting names for '+key)
        name = (left or right)[0]
        label = describe(key,name)
        combined.append([key,label['title'],label['kind'],name,left and left[1:],right and right[1:]])
    combined.sort(key=lambda r: -max((r[4] or [0])[0],(r[5] or [0])[0]))
    totals = dict(both=len(a.keys()&b.keys()),only25=len(a.keys()-b.keys()),only251=len(b.keys()-a.keys()),
                  changedCounts=sum(a[k][1:3]!=b[k][1:3] for k in a.keys()&b.keys()), snapshots=catalogs)
    print(json.dumps(totals))
    data = json.dumps(dict(rows=combined,totals=totals,sources=list(source_index)),
                      ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    template = (ROOT/'tools/gaps.html').read_text('utf8')
    folder = ROOT/'artifacts'
    folder.mkdir(exist_ok=True)
    page = template.replace('/*EDGE_HUD*/',stylesheet()).replace('/*RESULTS*/',data).encode('utf8')
    (folder/'Unresolved.html').write_bytes(page)
    by_type = [Counter(row[2] for row in combined if row[i]) for i in (4,5)]
    receipt = dict(totals, byType=by_type, sha256=sha256(page).hexdigest())
    (ROOT/'planning/gaps.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf8')
    return totals


if __name__=='__main__':
    generate()
