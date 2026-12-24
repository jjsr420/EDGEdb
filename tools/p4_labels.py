"""Identify additional candidate flat names from stock REDS string pools.
Only measured full-key matches on distinct owners can enter the candidate set.
"""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.selection_equipment import ROOTS, DB, DEST, SCHEMA, open_readonly, extend

OUT = DEST/'p4-labels.json'

def labels(data):
    start, size = struct.unpack_from('<II',data,32)
    if data[:8] != b'REDS\x0e\0\0\0' or start + size > len(data):
        raise ValueError('Unsupported REDS string table')
    words = {w for w in data[start:start+size].split(b'\0')
             if w and len(w)<200 and w.replace(b'_',b'').isalnum() and not w[:1].isdigit()}
    return words | {w[:1].lower()+w[1:] for w in words}

def screen(keys, terms, unmatched):
    # First, middle and last cover different data families within a class.
    direct=set()
    for k in sorted({keys[0],keys[len(keys)//2],keys[-1]}):
        direct.update(suffix for suffix in terms if extend(k,suffix) in unmatched)
    matches={}
    for suffix in sorted(direct):
        hits=sum(extend(k,suffix) in unmatched for k in keys)
        if hits>=2:
            matches[suffix[1:].decode('ascii')]=hits
    return matches

def _screen_batch(batch, terms, unmatched):
    """Compute a fast prefilter, then require the full length and CRC for every match."""
    from collections import Counter
    from zlib import crc32
    low={k & 0xffffffff for k in unmatched}
    found=Counter()
    for kind,key in batch:
        prefix=key & 0xffffffff
        for suffix in terms:
            if crc32(suffix,prefix) in low and extend(key,suffix) in unmatched:
                found[kind,suffix]+=1
    return found

def complete_screen(rows,suffixes,unmatched,workers=1):
    """Optional second pass for sparse fields. Caller still applies p4_records.candidates per cache.

    rows maps classes to distinct owner IDs. suffixes contains encoded, dotted field names.
    Count all full-key hits, even when none of a class's three sample records use a field.
    """
    from collections import Counter
    from concurrent.futures import ProcessPoolExecutor
    terms=tuple(sorted(set(suffixes)))
    residual=set(unmatched)
    records=[(kind,k) for kind,ids in rows.items() if len(ids)>=2 for k in set(ids)]
    hits=Counter()
    if workers==1:
        hits=_screen_batch(records,terms,residual)
    elif 1<workers<=16:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            jobs=[pool.submit(_screen_batch,records[i::workers],terms,residual) for i in range(workers)]
            for job in jobs:
                hits.update(job.result())
    else:
        raise ValueError('Expected 1 to 16 label workers')
    columns=defaultdict(dict)
    for (kind,suffix),n in sorted(hits.items()):
        if n>=2:
            columns[kind][suffix[1:].decode('ascii')]=n
    return dict(columns)

def main():
    words=set()
    scripts={}
    for cat,root in ROOTS.items():
        data=(root/'r6/cache/final.redscripts').read_bytes()
        scripts[cat]=sha256(data).hexdigest()
        words.update(labels(data))
    words.update(f.encode('ascii') for v in json.loads(SCHEMA.read_bytes()).values() for f in v['fields'])
    suffixes=sorted(b'.'+word for word in words)
    with closing(open_readonly(DB)) as db:
        pins=dict(db.execute('select * from metadata'))
        sources=dict(db.execute('select s,sha from source'))
        unmatched=set(k for k, in db.execute('select k from unbound'))
        rows=defaultdict(set)
        for k,kind in db.execute('select k,kind from definition'):
            rows[kind].add(k)
    print(len(suffixes),'labels',len(rows),'classes',len(unmatched),'distinct residual keys',flush=True)
    columns={}
    for kind,keys in sorted(rows.items()):
        if len(keys)<2:
            continue
        found=screen(sorted(keys),suffixes,unmatched)
        if found:columns[kind]=found
    out=dict(scripts=scripts,pins=pins,sources=sources,words=len(suffixes),columns=columns)
    stage=OUT.with_suffix('.tmp')
    stage.write_text(json.dumps(out,sort_keys=True,indent=2),'utf8')
    stage.replace(OUT)
    print(len(columns),'classes,',sum(map(len,columns.values())),'candidate fields',flush=True)

if __name__=='__main__':main()
