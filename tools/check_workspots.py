"""Recover typed traffic handle ownership and preserve the remaining raw words."""
import argparse
from collections import Counter,defaultdict
from contextlib import closing
from hashlib import sha256
import json,math,sqlite3,sys
from pathlib import Path
from struct import unpack_from
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.receipts import save_receipt
from edgedb.storage import HOME,open_readonly,current,exclusive
from edgedb.structures import Objects
from edgedb.smart import require
from edgedb.deep import read_part,verify_source
from edgedb.names import decode_kark
sys.path.insert(0,str(Path(__file__).resolve().parent))
from index_smart import ROOTS, BASE


def inspect(db,idx,tails,folder,catalog,src,root,manifest):
    ids=Counter()
    tallies=Counter()
    bounds=[math.inf,-math.inf]
    examples=[]
    rows=tails.execute("""SELECT sid,ordinal,k,b.sha,block FROM owners o JOIN blocks b ON o.block=b.id
            WHERE catalog=? AND json_extract(b.summary,'$.unknownBytes')>0 ORDER BY sid,ordinal""",(catalog,))
    archive=None
    for sid,ordinal,key,digest,bid in rows:
        if archive!=sid:
            s=src.execute('SELECT * FROM sources WHERE id=?',(sid,)).fetchone()
            path=root/'archive/pc'/s['name']
            a=verify_source(path,json.loads(s['stamp']),s)
            archive=sid
            with path.open('rb') as f:
                f.seek(a.index_offset+28+56*len(a.rows))
                segments=read_part(f,16*a.segment_count)
        _,number,_,segment,*_=a.rows[ordinal]
        pos,size,raw=unpack_from('<QII',segments,16*segment)
        require(key=='depot:'+number and 0<size<=2**26 and pos+size<=a.size,'Invalid source span')
        with path.open('rb') as f:
            f.seek(pos)
            block=read_part(f,size)
        if block[:4]==b'KARK':
            block=decode_kark(block,2**26)
        require(len(block)==raw and sha256(block).hexdigest()==digest,'Workspot source mismatch')
        data=Objects(folder,idx,dict(sha=digest))
        parents=defaultdict(list)
        lane=None
        for r in tails.execute("""SELECT * FROM pages WHERE block=? AND role IN ('traffic','workspotHandle')
                              ORDER BY start""",(bid,)):
            if r['role']=='traffic':
                lane=r
                continue
            require(lane and lane['chunk']==r['chunk'],'Missing traffic record')
            for i in range(r['stop']-r['start']):
                at=r['at']+4*i
                address=unpack_from('<I',block,at)[0]
                if address:
                    parents[address-1].append((r['chunk'],lane['start'],lane['at'],r['start']+i,at))
                else:
                    tallies['nullHandles']+=1
        tallies['checked']+=1
        found=set()
        for i,obj in enumerate(data.objects):
            if obj[0]!='AITrafficWorkspotCompiled':
                continue
            found.add(i)
            at=obj[4]
            require(obj[5]==76 and obj[12]-at in (0,3),'Unexpected workspot record size')
            word,word4=unpack_from('<II',block,at)
            scalar=unpack_from('<f',block,at)[0]
            word32,key64=unpack_from('<IQ',block,at+32)
            ids[key64]+=1
            tallies['records']+=1
            tallies['nonzeroAt4']+=bool(word4)
            tallies['nonzeroAt32']+=bool(word32)
            tallies['prefixConsumed']+=obj[12]-at
            tallies['originalUnknownBytes']+=20-(obj[12]-at)
            tallies['handles']+=len(parents[i])
            tallies['linked']+=bool(parents[i])
            tallies['multipleParents']+=len(parents[i])>1
            if math.isfinite(scalar):
                bounds=[min(bounds[0],scalar),max(bounds[1],scalar)]
            else:
                tallies['nonFinite']+=1
            if not examples and parents[i]:
                examples.append(dict(key=key,sid=sid,ordinal=ordinal,chunk=i,parent=parents[i][0][0]))
            db.execute('INSERT INTO words VALUES (?,?,?,?,?,?,?,?,?,?)',
                       (catalog,sid,ordinal,i,at,word,word4,word32,str(key64),json.dumps(parents[i])))
        require(not (set(parents)-found),'Unexpected handle class')
    tallies['uniqueKeys']=len(ids)
    tallies['matchingDepotIDs']=sum(bool(src.execute('SELECT 1 FROM providers WHERE k=? LIMIT 1',('depot:'+str(h),)).fetchone()) for h in ids)
    tallies['maxRepetitions']=max(ids.values())
    return dict(tallies,example=examples[0],firstFloatRange=bounds,snapshot=manifest['catalogs'][catalog]['snapshot'])


def content_digest(db):
    digest=sha256()
    for row in db.execute('SELECT catalog,snapshot,generation FROM metadata ORDER BY catalog'):
        digest.update(repr(tuple(row)).encode()+b'\n')
    for row in db.execute('SELECT catalog,sid,ordinal,chunk,start,word0,word4,word32,word36,parents '
                          'FROM words ORDER BY catalog,sid,ordinal,chunk'):
        digest.update(repr(tuple(row)).encode()+b'\n')
    return digest.hexdigest()


def main(check=False):
    state=json.loads((BASE/'current.json').read_text())
    folder=BASE/state['generation']
    out=dict(generation=state['generation'],catalogs={},
             scope='Traffic handle owners are serialized. Word offsets refer to the full 76-byte object. Raw words remain semantically unresolved.')
    stage=None if check else BASE/'workspots.stage.sqlite'
    try:
        with closing(sqlite3.connect(':memory:' if check else stage)) as db,closing(open_readonly(folder/'index.sqlite')) as idx, \
                closing(open_readonly(BASE/'tails.sqlite')) as tails:
            db.executescript("""DROP TABLE IF EXISTS words;
              CREATE TABLE words(catalog,sid,ordinal,chunk,start,word0,word4,word32,word36,parents,
                        PRIMARY KEY(catalog,sid,ordinal,chunk)) WITHOUT ROWID;
              DROP TABLE IF EXISTS metadata;
              CREATE TABLE metadata(catalog PRIMARY KEY,snapshot,generation);""")
            for catalog,root in ROOTS.items():
                with closing(open_readonly(current(HOME,catalog))) as source:
                    info=inspect(db,idx,tails,folder,catalog,source,root,state)
                out['catalogs'][catalog]=info
                db.execute('INSERT INTO metadata VALUES (?,?,?)',(catalog,info['snapshot'],state['generation']))
                print(catalog,info,flush=True)
            db.commit()
            require(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Integrity error')
            new_digest=content_digest(db)
        if check:
            existing=BASE/'workspots.sqlite'
            require(existing.is_file(),'Missing workspots.sqlite')
            with closing(open_readonly(existing)) as old:
                require(old.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Existing workspots integrity error')
                require(content_digest(old)==new_digest,'workspots content changed')
        else:
            stage.replace(BASE/'workspots.sqlite')
    finally:
        if not check and stage is not None and stage.exists(): stage.unlink()
    text=json.dumps(out,indent=2)+'\n'
    save_receipt(ROOT/'planning/workspots.json',text,check=check)
    if check: print('planning/workspots.json matches.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='recompute and compare without writing')
    args=parser.parse_args()
    if args.check:
        main(check=True)
    else:
        with exclusive(BASE,'workspots'):
            main(check=False)
