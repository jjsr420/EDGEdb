"""Read physical SpeedTree tails. Retain the raw words and mark inferred layouts."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import ROOTS,DEST,verify_source,first_block,stamp
from edgedb.storage import HOME,current,open_readonly

REPORT=ROOT/'planning/repair-wind.json'


def scan(cat,small=False):
    with closing(open_readonly(current(HOME,cat))) as stock,closing(open_readonly(DEST/'repair-structures.sqlite')) as src,closing(open_readonly(DEST/'repair-structures-ranges.sqlite')) as ranges:
        rows=defaultdict(list)
        for sha,sid,n,k,name in src.execute("""SELECT sha,sid,ordinal,key,name FROM host JOIN summary USING(sha)
                     WHERE cat=? AND state='buffer retained' ORDER BY sid,ordinal""",(cat,)):
            sql="owner IN ('gameLocationResource','worldStreamingWorld')" if small else "owner='meshMeshParamSpeedTreeWind'"
            for chunk,offset,size,digest in ranges.execute("SELECT chunk,at,size,digest FROM span WHERE sha=? AND "+sql+" ORDER BY at",(sha,)):
                rows[sid].append((n,k,name,sha,chunk,offset,size,digest))
        for sid,batch in rows.items():
            source=stock.execute('SELECT * FROM sources WHERE id=?',(sid,)).fetchone()
            file=ROOTS[cat]/'archive/pc'/source['name']
            state=json.loads(source['stamp'])
            arc=verify_source(file,state,source)
            with file.open('rb') as f:
                last=None
                for n,key,name,sha,chunk,at,size,digest in batch:
                    if last!=n:
                        provider=stock.execute('SELECT * FROM providers WHERE k=? AND sid=? AND ordinal=?',(key,sid,n)).fetchone()
                        data=first_block(f,arc,provider)
                        if sha256(data).hexdigest()!=sha:
                            raise ValueError('stale mesh')
                        last=n
                    raw=data[at:at+size]
                    if len(raw)!=size or sha256(raw).hexdigest()!=digest:
                        raise ValueError('unexpected wind block')
                    yield dict(sid=sid,ordinal=n,key=key,name=name,chunk=chunk,at=at,digest=digest),raw
            if stamp(file)!=state:
                raise ValueError('source changed during scan')


def decode(raw):
    if len(raw)!=988:
        raise ValueError('Unexpected wind size')
    header,*values=struct.unpack('<I246f',raw)
    if header!=1 or any(not math.isfinite(x) or 0<abs(x)<2**-126 for x in values):
        raise ValueError('Cannot support the observed word layout')
    if struct.pack('<I246f',header,*values)!=raw:
        raise ValueError('Wind values did not round trip')
    return header,values


def measure(cat,snapshot):
    rows=[]
    profiles={}
    heads={}
    first=[]
    stable=None
    distinct=set()
    for row,raw in scan(cat):
        h,v=decode(raw)
        # Use the first large step in distinct suffixes for grouping only.
        suffix=sha256(raw[40:]).hexdigest()
        profiles[suffix]=v[9:]
        heads[row['digest']]=v[:9]
        distinct.add(row['key'])
        if stable is None:
            stable=dict(enumerate(v,1))
        else:
            stable={i:x for i,x in stable.items() if x==v[i-1]}
        if len(first)<3:
            first.append(dict(id=row['key'],title=row['name'].split('\\')[-1] if row['name'] else row['key'],
                detail=f"Chunk {row['chunk']} at byte {row['at']:,} · suffix {suffix[:16]}"))
        rows.append(dict(row,profile=suffix))
    small=[]
    for info,b in scan(cat,True):
        expected='000000000500000000' if info['name'].endswith('.location') else '00000000'
        if b.hex()!=expected:
            raise ValueError('Small world tail differs')
        small.append(dict(info,hex=b.hex()))
    counts=dict(fixedWorldBytes=sum(len(x['hex'])//2 for x in small),files=len({(r['sid'],r['ordinal']) for r in rows}),blocks=len(rows),bytes=len(rows)*988,
                different=len(heads),suffixes=len(profiles),stableWords=len(stable),keys=len(distinct))
    return dict(snapshot=snapshot,counts=counts,examples=first,
        summary=f"{len(rows)} SpeedTree wind blocks across {counts['files']} physical files reproduce every original byte under the same numeric layout.",
        findings=[dict(title='Measured shape',detail='Every block starts with little-endian 1 followed by 246 words that round-trip as finite normal or zero 32-bit floats. The numeric interpretation is inferred.'),
                  dict(title='Shared values',detail=f"{len(heads)} unique blocks reduce to {len(profiles)} suffixes after byte 40. This grouping supports exact comparisons, with no assumed parameter names.")],
        fixedWorld=small,blocks=rows,firstNineByDigest=heads,remainingByProfile=profiles,stable={str(i):v for i,v in stable.items()})


def main(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    result=dict(generation=pub['generation'],catalogs={})
    for cat in ROOTS:
        item=measure(cat,pub['catalogs'][cat]['snapshot'])
        result['catalogs'][cat]=item
        print(cat,item['counts'])
    if check:
        if result!=json.loads(REPORT.read_bytes()):
            raise ValueError('Changed wind records')
    else:
        REPORT.write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+'\n','utf8')


if __name__=='__main__':
    main('--check' in sys.argv)
