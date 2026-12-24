"""Compare decoded RDAR payloads, retaining duplicate providers and segment boundaries."""
import hashlib
import json
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import closing
from struct import unpack_from
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.index_packages import ROOTS, DEST, stamp, verify_source, decode_kark, HOME, current, open_readonly

DB = DEST / 'repair-payloads.sqlite'
REPORT = ROOT / 'planning/repair-payloads.json'
LIMIT = 256 * 1024 * 1024


def read_segment(stream, pos, stored, raw, digest):
    stream.seek(pos)
    if stored == raw:
        left = raw
        while left:
            block = stream.read(min(2**20, left))
            if not block:
                raise OSError('truncated segment')
            left -= len(block)
            digest.update(block)
        return 0
    if not 0 < max(raw, stored) <= LIMIT:
        raise ValueError(f'oversized compressed segment {pos} {stored} {raw}')
    b = stream.read(stored)
    if len(b) != stored or int.from_bytes(b[4:8], 'little') != raw:
        raise ValueError(f'unexpected segment {pos} {stored} {raw} {b[:8]}')
    digest.update(decode_kark(b, LIMIT))
    return 1


def scan(cat, source):
    path = ROOTS[cat]/'archive/pc'/source['name']
    state = json.loads(source['stamp'])
    arc = verify_source(path, state, source)
    out = []
    with path.open('rb', buffering=1024*256) as stream:
        stream.seek(arc.index_offset + 28 + 56 * len(arc.rows))
        table = stream.read(16 * arc.segment_count)
        for n, key, recorded, start, end, stored, raw, *_ in arc.rows:
            sha = hashlib.sha256()
            sizes = hashlib.sha256()
            packed = 0
            decoded = 0
            for i in range(start, end):
                off, length, size = unpack_from('<QII', table, 16*i)
                if off + length > arc.size:
                    raise ValueError('segment out of range')
                packed += read_segment(stream, off, length, size, sha)
                sizes.update(size.to_bytes(4, 'little'))
                decoded += size
            if decoded != raw:
                raise ValueError('decoded size mismatch')
            out.append((cat,source['id'],n,'depot:'+key,recorded,sha.hexdigest(),
                        sizes.hexdigest(),stored,raw,end-start,packed))
    if stamp(path) != state:
        raise ValueError('archive changed during payload inspection')
    return out


def sources():
    for cat in ROOTS:
        with closing(open_readonly(current(HOME,cat))) as con:
            for row in con.execute('SELECT * FROM sources ORDER BY size DESC'):
                if stamp(ROOTS[cat]/'archive/pc'/row['name']) != json.loads(row['stamp']):
                    raise ValueError('stock snapshot changed')
                yield cat,dict(row)


def build():
    with closing(sqlite3.connect(DB)) as work, ProcessPoolExecutor(3) as pool:
        work.executescript("""
        CREATE TABLE IF NOT EXISTS files(cat TEXT,sid INTEGER,ordinal INTEGER,k TEXT,
          recorded TEXT,sha TEXT,layout TEXT,stored INTEGER,raw INTEGER,segments INTEGER,packed INTEGER,
          PRIMARY KEY(cat,sid,ordinal)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS done(cat TEXT,sid INTEGER,idx TEXT,stamp TEXT,
          PRIMARY KEY(cat,sid)) WITHOUT ROWID;
        """)
        todo = {}
        for cat,s in sources():
            if not work.execute('SELECT 1 FROM done WHERE cat=? AND sid=? AND idx=? AND stamp=?',
                                (cat,s['id'],s['idx'],s['stamp'])).fetchone():
                todo[pool.submit(scan,cat,s)] = cat,s
        for j,future in enumerate(as_completed(todo),1):
            cat,s = todo[future]
            rows = future.result()
            with work:
                work.execute('DELETE FROM files WHERE cat=? AND sid=?',(cat,s['id']))
                work.executemany('INSERT INTO files VALUES(?,?,?,?,?,?,?,?,?,?,?)',rows)
                work.execute('INSERT OR REPLACE INTO done VALUES(?,?,?,?)',(cat,s['id'],s['idx'],s['stamp']))
            print(j,len(todo),cat,s['name'],len(rows),flush=True)
        work.execute('CREATE INDEX IF NOT EXISTS resource ON files(k,cat)')


if __name__ == '__main__' and '--check' not in sys.argv:
    build()


def compare(work):
    """Compare multisets. Provider order alone must not produce a change."""
    from itertools import groupby
    rows=work.execute('SELECT k,cat,recorded,sha,layout FROM files INDEXED BY resource ORDER BY k,cat')
    for k,providers in groupby(rows,lambda r:r[0]):
        groups={'stock25':[],'stock251':[]}
        for _,cat,*item in providers:
            groups[cat].append(item)
        a,b=groups.values()
        def values(side,col):
            return sorted(r[col] for r in side)
        same=values(a,1)==values(b,1)
        segmented=sorted((x[1],x[2]) for x in a)==sorted((x[1],x[2]) for x in b)
        recorded=values(a,0)==values(b,0)
        state=('only 2.51' if not a else 'only 2.5' if not b else
               'multiplicity' if len(a)!=len(b) else 'changed bytes' if not same else
               'changed segments' if not segmented else 'index only' if not recorded else 'identical')
        yield k,state,len(a),len(b),int(recorded),int(same),int(segmented)


def summarize(check):
    from collections import Counter
    report=dict(generation=json.loads((DEST/'current.json').read_bytes())['generation'],catalogs={})
    counts=Counter()
    with closing(open_readonly(DB) if check else sqlite3.connect(DB)) as db:
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':
            raise ValueError('invalid payload store')
        sources_now={(cat,s['id'],s['idx'],s['stamp']) for cat,s in sources()}
        if sources_now!=set(map(tuple,db.execute('SELECT * FROM done'))):
            raise ValueError('stale archive set')
        if not check:
            with db:
                db.execute('DROP TABLE IF EXISTS delta')
                db.execute('CREATE TABLE delta(k TEXT PRIMARY KEY,state TEXT,a INTEGER,b INTEGER,sameIndex INT,sameBytes INT,sameLayout INT) WITHOUT ROWID')
                db.executemany('INSERT INTO delta VALUES(?,?,?,?,?,?,?)',compare(db))
                db.execute('CREATE INDEX IF NOT EXISTS by_state ON delta(state,k)')
        for k,state,a,b,idx,same,layout in db.execute('SELECT * FROM delta'):
            counts[state]+=1
            if a and b:
                counts['shared']+=1
                counts['indexDiff']+=1-idx
                counts['byteDiff']+=1-same
                if idx and not same:
                    counts['hiddenChanges']+=1
        if check:
            from itertools import zip_longest
            for expected,actual in zip_longest(compare(db),db.execute('SELECT * FROM delta ORDER BY k')):
                if actual is None or tuple(actual)!=expected:
                    raise ValueError('payload classification mismatch')
        pub=json.loads((DEST/'current.json').read_bytes())
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat))) as stock:
                expected=stock.execute('SELECT count(*),sum(rawSize),sum(storedSize),sum(segHi-segLo) FROM providers').fetchone()
                physical=db.execute('SELECT count(*),sum(raw),sum(stored),sum(segments),sum(packed) FROM files WHERE cat=?',(cat,)).fetchone()
                if tuple(expected)!=tuple(physical[:4]):
                    raise ValueError('segment coverage mismatch')
                samples=[]
                for state in ('changed bytes','index only','changed segments','multiplicity','only 2.5','only 2.51'):
                    for k, in db.execute('SELECT k FROM delta WHERE state=? ORDER BY k LIMIT 2',(state,)):
                        name=stock.execute('SELECT name FROM names WHERE k=? LIMIT 1',(k,)).fetchone()
                        samples.append(dict(id=k,title=state,detail=name[0] if name else k))
            providers,raw,stored,segments,packed=physical
            report['catalogs'][cat]=dict(snapshot=pub['catalogs'][cat]['snapshot'],
                counts=dict(providers=providers,raw=raw,stored=stored,segments=segments,packed=packed,**counts),
                summary=f'{providers:,} physical providers. All {segments:,} segments decoded or read verbatim.',
                findings=[dict(title='Decoded content',detail=f"{counts['shared']:,} shared IDs. {counts['changed bytes']:,} with different bytes at equal multiplicity and {counts['multiplicity']:,} with a different number of providers."),
                          dict(title='Packaging',detail=f"{counts['index only']:,} IDs have different recorded digests and identical content and boundaries. {counts['changed segments']:,} have equal content and different segment boundaries.")],
                examples=samples)
        print(counts)
    if check:
        if report!=json.loads(REPORT.read_bytes()):
            raise ValueError('stale payload audit')
    else:
        REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    summarize('--check' in sys.argv)
