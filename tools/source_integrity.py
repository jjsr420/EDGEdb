"""Reconstruct every indexed RDAR entry and verify the archive's recorded content digest."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from contextlib import closing
from pathlib import Path
from hashlib import sha1,sha256
from struct import unpack_from
import json,sqlite3,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import current,HOME
from tools.repair_payloads import sources,read_segment,ROOTS,DEST,verify_source,stamp,open_readonly
DB=DEST/'source-integrity.sqlite'
PLAN=ROOT/'planning/source-integrity.json'


def check_archive(cat,source):
    file=ROOTS[cat]/'archive/pc'/source['name']
    state=json.loads(source['stamp'])
    arc=verify_source(file,state,source)
    failures=[]
    multi=0
    total=0
    receipt=sha256()
    with file.open('rb',buffering=256*1024) as stream:
        stream.seek(arc.index_offset+28+56*len(arc.rows))
        segments=stream.read(16*arc.segment_count)
        for ordinal,key,recorded,lo,hi,packed,raw,*_ in arc.rows:
            h=sha1()
            if hi>lo+1:
                multi+=1
            for i in range(lo,hi):
                at,length,size=unpack_from('<QII',segments,i*16)
                if i==lo:
                    # The first segment carries the decoded file or CR2W header.
                    read_segment(stream,at,length,size,h)
                    total+=size
                else:
                    # CR2W's own buffers retain the original stored representation.
                    read_segment(stream,at,length,length,h)
                    total+=length
            got=h.hexdigest()
            receipt.update(h.digest())
            if got!=recorded:
                failures.append((ordinal,'depot:'+key,recorded,got))
    if stamp(file)!=state:
        raise ValueError('Container changed during verification')
    return (cat,source['id'],source['name'],source['stamp'],source['idx'],len(arc.rows),
            multi,total,receipt.hexdigest()),failures


def collect(force):
    with closing(sqlite3.connect(DB)) as out,ProcessPoolExecutor(max_workers=3) as pool:
        out.executescript("""
          CREATE TABLE IF NOT EXISTS checks(cat,sid,file,stamp,idx,entries,multi,bytes,digest,PRIMARY KEY(cat,sid)) WITHOUT ROWID;
          CREATE TABLE IF NOT EXISTS faults(cat,sid,ordinal,k,recorded,actual,PRIMARY KEY(cat,sid,ordinal)) WITHOUT ROWID;
        """)
        tasks=[]
        for cat,src in sources():
            if force or not out.execute('SELECT 1 FROM checks WHERE cat=? AND sid=? AND stamp=? AND idx=?',
                                         (cat,src['id'],src['stamp'],src['idx'])).fetchone():
                tasks.append(pool.submit(check_archive,cat,src))
        for i,future in enumerate(as_completed(tasks),1):
            result,errors=future.result()
            with out:
                out.execute('INSERT OR REPLACE INTO checks VALUES(?,?,?,?,?,?,?,?,?)',result)
                out.execute('DELETE FROM faults WHERE cat=? AND sid=?',result[:2])
                out.executemany('INSERT INTO faults VALUES(?,?,?,?,?,?)',(result[:2]+row for row in errors))
            if errors or i%10==0 or i==len(tasks):
                print(i,len(tasks),result[0],result[2],len(errors),flush=True)


if __name__=='__main__' and '--check' not in sys.argv:
    collect('--fresh' in sys.argv)


def publish(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    report=dict(generation=pub['generation'],catalogs={})
    with closing(open_readonly(DB)) as store,closing(open_readonly(DEST/'repair-payloads.sqlite')) as data,\
         closing(open_readonly(DEST/'repair-refs.sqlite')) as refs:
        expected={(cat,s['id'],s['idx'],s['stamp']) for cat,s in sources()}
        if expected!=set(map(tuple,store.execute('SELECT cat,sid,idx,stamp FROM checks'))):
            raise ValueError('Incomplete or stale integrity run')
        for cat in ROOTS:
            records=[dict(r) for r in store.execute('SELECT sid,file,idx,entries,multi,bytes,digest FROM checks WHERE cat=? ORDER BY sid',(cat,))]
            failures=[]
            owners=set(map(tuple,refs.execute('SELECT DISTINCT sid,ordinal FROM slot WHERE cat=?',(cat,))))
            with closing(open_readonly(current(HOME,cat))) as stock:
                for row in store.execute('SELECT sid,ordinal,k,recorded,actual FROM faults WHERE cat=? ORDER BY sid,ordinal',(cat,)):
                    f=dict(row)
                    name=stock.execute('SELECT name FROM names WHERE k=? LIMIT 1',(f['k'],)).fetchone()
                    f['name']=name[0] if name else None
                    values=data.execute('SELECT sha,raw,recorded FROM files WHERE cat=? AND sid=? AND ordinal=? AND k=?',
                            (cat,f['sid'],f['ordinal'],f['k'])).fetchone()
                    if not values or values[2]!=f['recorded']:
                        raise ValueError('Incorrect fault association')
                    f['sha256'],f['size']=values[:2]
                    f['ownsGap']=(f['sid'],f['ordinal']) in owners
                    f['identicalInPeer']=bool(data.execute('SELECT 1 FROM files WHERE k=? AND cat!=? AND sha=?',
                                     (f['k'],cat,f['sha256'])).fetchone())
                    failures.append(f)
            count=sum(x['entries'] for x in records)
            if count!=data.execute('SELECT count(*) FROM files WHERE cat=?',(cat,)).fetchone()[0]:
                raise ValueError('Mismatched payload count')
            n=dict(archives=len(records),entries=count,matched=count-len(failures),exceptions=len(failures),
                 multiple=sum(x['multi'] for x in records),owners=len(owners),ownerFailures=sum(f['ownsGap'] for f in failures),
                 peerAgreement=sum(f['identicalInPeer'] for f in failures))
            report['catalogs'][cat]=dict(snapshot=pub['catalogs'][cat]['snapshot'],counts=n,archives=records,exceptions=failures,
                summary=f"{n['matched']:,} of {count:,} physical entries reproduce the archive’s own content digest. {n['ownerFailures']} mismatches involve a file that imports a missing resource.",
                findings=[dict(title='Recorded contents',detail=f"{n['archives']} archives checked. For each file, the reader reconstructs the first segment and retains the original stored representation of each following buffer."),
                          dict(title='Video exceptions',detail=f"{n['peerAgreement']} exceptions have identical decoded contents in the other game build. The cause of the digest difference is unknown."),
                          dict(title='Missing imports',detail=f"{len(owners):,} physical files own unmatched imports. Only those files contribute to the requester mismatch count.")],
                examples=[dict(id=f['k'],title=f['name'] or f['k'],detail=f"{f['size']:,} bytes · archive {f['sid']}, row {f['ordinal']}.") for f in failures])
            print(cat,n)
    if check:
        if report!=json.loads(PLAN.read_bytes()):
            raise ValueError('Stale integrity report')
    else:
        PLAN.write_text(json.dumps(report,indent=2)+'\n','utf8')


if __name__=='__main__' and '--collect' not in sys.argv:
    publish('--check' in sys.argv)
