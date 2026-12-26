"""Private, resumable whole-game pass for smart-object records and sector links."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from struct import unpack_from
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from edgedb.deep import read_part,verify_source
from edgedb.names import decode_kark
from edgedb.paths import stock_roots
from edgedb.smart import decode,pack,unpack,require,VERSION,ROOT_TYPE
from edgedb.storage import current,HOME,open_readonly,exclusive,fingerprint
from edgedb.stock import stamp,check_space
from edgedb.structures import Objects

BASE=HOME/'structures'
# Preserve the original 2.51-first order when deduplicating shared smart objects.
ROOTS=dict(reversed(stock_roots().items()))
SCHEMA="""
CREATE TABLE IF NOT EXISTS maps(id INTEGER PRIMARY KEY, sha TEXT UNIQUE, stats TEXT, data BLOB);
CREATE TABLE IF NOT EXISTS uses(target TEXT, id INTEGER, payload BLOB);
CREATE TABLE IF NOT EXISTS owners(catalog TEXT,sid INTEGER,ordinal INTEGER,k TEXT,sha TEXT,
    PRIMARY KEY(catalog,sid,ordinal)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS links(catalog TEXT,sid INTEGER,ordinal INTEGER,k TEXT,chunk INTEGER,
    field TEXT, offset INTEGER, slot INTEGER, target TEXT);
CREATE TABLE IF NOT EXISTS catalogs(catalog TEXT PRIMARY KEY,snapshot TEXT,generation TEXT,
    version TEXT,summary TEXT);
"""


def inventory(folder, catalog, root, info):
    path=current(HOME,catalog)
    require(path.stem==catalog+'-'+info['snapshot'],'Unexpected snapshot')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        db.row_factory=sqlite3.Row
        db.execute('ATTACH DATABASE ? AS structural',((folder/'index.sqlite').as_uri()+'?mode=ro&immutable=1',))
        providers=db.execute("""SELECT i.sid,i.ordinal,i.k,i.sha,r.root
            FROM inspections i JOIN structural.records r ON r.sha=i.sha
            WHERE r.root IN (?,?) ORDER BY i.sid,i.ordinal""",(ROOT_TYPE,'worldStreamingSector')).fetchall()
        sources={r['id']:r for r in db.execute('SELECT * FROM sources')}
    return providers,sources


def blocks(installations, folder):
    known=set()
    for catalog,(providers,sources) in installations.items():
        jobs=defaultdict(list)
        for sid,ordinal,key,sha,kind in providers:
            if kind==ROOT_TYPE and sha not in known:
                known.add(sha)
                jobs[sid].append((ordinal,key,sha))
        for sid,entries in jobs.items():
            src=sources[sid]
            path=ROOTS[catalog]/'archive/pc'/src['name']
            a=verify_source(path,json.loads(src['stamp']),src)
            with path.open('rb') as stream:
                stream.seek(a.index_offset+28+56*len(a.rows))
                segments=read_part(stream,16*a.segment_count)
            for ordinal,key,sha in entries:
                _,number,_,first,*_=a.rows[ordinal]
                p,size,raw=unpack_from('<QII',segments,16*first)
                require('depot:'+number==key and 0<size<=2**26 and 0<raw<=2**26 and p+size<=a.size,
                        'Unexpected segment or identity')
                yield folder,path,p,size,raw,sha


def inspect(job):
    folder,path,pos,size,raw,sha=job
    try:
        with path.open('rb') as f:
            f.seek(pos)
            block=read_part(f,size)
        if block[:4]==b'KARK':
            block=decode_kark(block,2**26)
        require(len(block)==raw and sha256(block).hexdigest()==sha,'Changed CR2W segment')
        with closing(open_readonly(folder/'index.sqlite')) as db:
            data=Objects(folder,db,dict(sha=sha))
        stats,refs,values=decode(data,block)
        grouped=defaultdict(list)
        for target,*location in refs:
            if target!='0':
                grouped['depot:'+target].append(location)
        return sha,stats,pack(values),[(k,pack(rows)) for k,rows in grouped.items()]
    except Exception as exc:
        raise ValueError(f'{sha} in {path.name} at {pos}: {exc}') from exc


def sector_refs(folder):
    """Look at every sector, including those with absent or unnamed targets."""
    files={}
    result={}
    try:
        with closing(open_readonly(folder/'index.sqlite')) as idx:
            for r in idx.execute("SELECT * FROM records WHERE root='worldStreamingSector' AND bindings>0 ORDER BY shard,refs"):
                shard=r['shard']
                if shard not in files:
                    files[shard]=(folder/f'{shard}.bin').open('rb')
                f=files[shard]
                f.seek(r['refs'])
                entries=unpack(read_part(f,r['meta']-r['refs']))
                require(len(entries)==r['bindings'],'Mismatched field index')
                refs=[x for x in entries if x[4].endswith(':gameSmartObjectsCompiledResource')]
                if refs:
                    objects=Objects(folder,idx,r)
                    for slot,owner,name,at,typ in refs:
                        require(objects.objects[owner][0]=='worldCompiledSmartObjectsNode' and name=='resource',
                                'Unexpected compiled resource owner')
                    result[r['sha']]=refs
    finally:
        for f in files.values():
            f.close()
    return result


def reconcile(db, installations, manifest, sector_links):
    stats_by_sha={sha:json.loads(row) for sha,row in db.execute('SELECT sha,stats FROM maps')}
    report={}
    for catalog,(providers,sources) in installations.items():
        info=manifest['catalogs'][catalog]
        counts=Counter()
        lookup=set()
        examples={}
        relations=[]
        with closing(open_readonly(current(HOME,catalog))) as stock:
            for sid,ordinal,key,sha,kind in providers:
                if kind==ROOT_TYPE:
                    db.execute('INSERT INTO owners VALUES (?,?,?,?,?)',(catalog,sid,ordinal,key,sha))
                    counts.update(stats_by_sha[sha])
                    lookup.add(key)
                    examples[key]=dict(key=key,sid=sid,ordinal=ordinal,sha=sha)
                    continue
                counts['sectors']+=1
                if sha not in sector_links:
                    continue
                targets=dict(stock.execute("""SELECT pos,dst FROM edges INDEXED BY by_source
                    WHERE src=? AND sid=? AND ordinal=? AND label='h'""",(key,sid,ordinal)))
                for slot,chunk,field,at,typ in sector_links[sha]:
                    relations.append((catalog,sid,ordinal,key,chunk,field,at,slot,targets[slot]))
            for _,src in sources.items():
                require(stamp(ROOTS[catalog]/'archive/pc'/src['name'])==json.loads(src['stamp']),'Stock changed')
        db.executemany('INSERT INTO links VALUES (?,?,?,?,?,?,?,?,?)',relations)
        linked=set(x[-1] for x in relations)
        counts.update(sectorLinks=len(relations),linkedSectors=len(set(x[1:3] for x in relations)),
                      linkedIDs=len(lookup & linked),unreferencedIDs=len(lookup-linked),
                      absentIDs=len(linked-lookup),distinctIDs=len(lookup))
        choices=[examples[k] for k in sorted(lookup & linked) if
                 all(stats_by_sha[examples[k]['sha']].get(m) for m in ('cover','shooting','other','clips','rigs'))]
        best=min(choices,key=lambda e:abs(120-stats_by_sha[e['sha']]['records']))
        target=next(r for r in relations if r[-1]==best['key'])
        require(counts['inputBytes']==counts['decodedBytes'] and
                counts['checked']+counts['sectors']<=info['decoded'],'Smart coverage mismatch')
        summary=dict(counts,example=best,sectorExample=dict(key=target[3],sid=target[1],ordinal=target[2],
                    chunk=target[4],offset=target[6]),snapshot=info['snapshot'],generation=manifest['generation'])
        db.execute('INSERT INTO catalogs VALUES (?,?,?,?,?)',(catalog,info['snapshot'],manifest['generation'],
                   VERSION,json.dumps(summary)))
        report[catalog]=summary
        print(catalog,summary,flush=True)
    return report


def build():
    manifest=json.loads((BASE/'current.json').read_text())
    folder=BASE/manifest['generation']
    installations={catalog:inventory(folder,catalog,root,manifest['catalogs'][catalog]) for catalog,root in ROOTS.items()}
    jobs=list(blocks(installations,folder))
    digest=fingerprint([manifest['generation'],VERSION,sha256((ROOT/'edgedb/smart.py').read_bytes()).hexdigest()])
    stage=BASE/f'smart-{digest}.stage.sqlite'
    print(len(jobs),'distinct smart blocks',flush=True)
    with closing(sqlite3.connect(stage)) as db:
        db.executescript(SCHEMA)
        db.execute('PRAGMA cache_size=-98304')
        done=set(s for s, in db.execute('SELECT sha FROM maps'))
        with ProcessPoolExecutor(max_workers=3) as pool:
            pending=(job for job in jobs if job[-1] not in done)
            for i,(sha,stats,content,uses) in enumerate(pool.map(inspect,pending,buffersize=10),1):
                rid=db.execute('INSERT INTO maps(sha,stats,data) VALUES (?,?,?)',(sha,json.dumps(stats),content)).lastrowid
                db.executemany('INSERT INTO uses VALUES (?,?,?)',((target,rid,payload) for target,payload in uses))
                if i%32==0:
                    db.commit()
                    check_space(BASE)
                    if i%128==0: print(i+len(done),'mapped',flush=True)
        db.commit()
        require(db.execute('SELECT count(*) FROM maps').fetchone()[0]==len(jobs),'Block count mismatch')
        for name in ('owners','links','catalogs'):
            db.execute('DELETE FROM '+name)
        print('Checking sector links',flush=True)
        report=reconcile(db,installations,manifest,sector_refs(folder))
        db.executescript("""
            CREATE INDEX IF NOT EXISTS targets ON uses(target,id);
            CREATE INDEX IF NOT EXISTS files ON owners(catalog,sha);
            CREATE INDEX IF NOT EXISTS sources ON links(catalog,sid,ordinal);
            CREATE INDEX IF NOT EXISTS inbound ON links(catalog,target);
        """)
        db.commit()
        require(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Smart index integrity failure')
    require(json.loads((BASE/'current.json').read_text())==manifest,'Structural generation changed')
    stage.replace(BASE/'smart.sqlite')
    out=ROOT/'planning/smart-objects.json'
    out.with_suffix('.tmp').write_text(json.dumps(dict(version=VERSION,catalogs=report,distinctBlocks=len(jobs)),
                                                  indent=2)+'\n',encoding='utf8')
    out.with_suffix('.tmp').replace(out)


if __name__=='__main__':
    with exclusive(BASE,'smart'):
        build()
