"""Re-read compiled scalar values against the checked package digests."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json, sqlite3, struct, sys, zlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.index_packages import inputs, verified, package_slots, first_block, payload, DEST, stamp, open_readonly

DDL="""
CREATE TABLE component(pid INTEGER, obj INTEGER, kind TEXT, name TEXT, ident TEXT, mesh TEXT,
 meshAt INTEGER, appearance TEXT, appearanceAt INTEGER, mask TEXT, maskAt INTEGER, rig TEXT, rigAt INTEGER,
 enabled INTEGER, PRIMARY KEY(pid,obj)) WITHOUT ROWID;
CREATE TABLE binding(pid INTEGER, owner INTEGER, target INTEGER, field TEXT, bind TEXT, slot TEXT, at INTEGER);
CREATE TABLE slot(pid INTEGER, obj INTEGER, idx TEXT, name TEXT, bone TEXT, at INTEGER);
CREATE TABLE dependency(pid INTEGER, obj INTEGER, field TEXT, target TEXT, appearance TEXT, component TEXT, at INTEGER);
CREATE TABLE verified(pid INTEGER PRIMARY KEY,sha TEXT);
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
"""


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def scalars(data, rows):
    _,_,sections,roots=struct.unpack_from('<BBHI',data)
    require(sections in (6,7), 'Invalid package header')
    base=(36 if sections==7 else 28)+roots*8
    lo,hi,stop=struct.unpack_from('<III',data,16 if sections==7 else 8)
    require(0<=lo<=hi<=stop<=len(data)-base and (hi-lo)%4==0,'Name bounds')
    cache={}
    for obj,path,kind,at,size in rows:
        if kind=='CName' and path!='name':
            require(size==2,'CName width')
            code=struct.unpack_from('<H',data,at)[0]
            if code not in cache:
                require(4*code<hi-lo,'Name index outside table')
                val=struct.unpack_from('<I',data,base+lo+4*code)[0]
                start=base+(val&0xffffff)
                end=start+(val>>24)
                require(base+hi<=start<end<=base+stop and not data[end-1],'Invalid name')
                cache[code]=data[start:end-1].decode('utf8')
            yield obj,path,cache[code],at
        elif path=='chunkMask' and kind=='Uint64' and size==8:
            yield obj,path,str(struct.unpack_from('<Q',data,at)[0]),at
        elif path=='isEnabled' and kind=='Bool' and size==1:
            yield obj,path,int(data[at]),at


def extract(db,pid,data,x):
    values=defaultdict(dict)
    slots=defaultdict(dict)
    for i,path,value,at in scalars(data,x['descriptors']):
        values[i][path]=(value,at)
        if path.startswith('slots[') and path.endswith(('.slotName','.boneName')):
            key,name=path.rsplit('.',1)
            slots[i,key][name]=(value,at)
    missing=(None,None)
    for r in x['references']:
        field=r['field']
        i=r['index']
        dest=x['imports'][r['import']]['target']
        if field in ('mesh','rig'):
            values[i][field]=(dest,r['offset'])
        elif 'CMesh' in r['type'] or 'animRig' in r['type']:
            prefix=field.rpartition('.')[0]+'.'
            db.execute('INSERT INTO dependency VALUES(?,?,?,?,?,?,?)',
                       (pid,i,field,dest,values[i].get(prefix+'appearanceName',missing)[0],
                        values[i].get(prefix+'componentName',missing)[0],r['offset']))
    for o in x['objects']:
        i=o['index']
        v=values.get(i,{})
        if o['root'] or 'mesh' in v or 'rig' in v:
            db.execute('INSERT INTO component VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (pid,i,o['type'],o['name'],o['id'],*v.get('mesh',missing),
                        *v.get('meshAppearance',missing),*v.get('chunkMask',missing),*v.get('rig',missing),
                        v.get('isEnabled',missing)[0]))
    for r in x['handles']:
        i=r['object']
        v=values.get(i,{})
        if 'bindName' in v or 'slotName' in v:
            bind,at=v.get('bindName',missing)
            db.execute('INSERT INTO binding VALUES(?,?,?,?,?,?,?)',
                       (pid,r['index'],i,r['field'],bind,v.get('slotName',missing)[0],at))
    for (i,key),v in slots.items():
        name,at=v.get('slotName',missing)
        db.execute('INSERT INTO slot VALUES(?,?,?,?,?,?)',(pid,i,key,name,v.get('boneName',missing)[0],at))


def build(db,packages):
    db.executescript(DDL)
    snapshots,sources,rows=inputs()
    db.executemany('INSERT INTO metadata VALUES(?,?)',snapshots.items())
    seen=set()
    for (catalog,sid),(path,src) in sources.items():
        needed=[r for r in rows if r['catalog']==catalog and r['sid']==sid and r['result'] not in seen]
        if not needed:
            continue
        archive=verified(path,src['header'],src['idx'],src['total'],tuple(json.loads(src['stamp'])))
        with path.open('rb') as f:
            for r in needed:
                key=r['result']
                if key in seen:
                    continue
                seen.add(key)
                block=first_block(f,archive,r)
                require(sha256(block).hexdigest()==r['sha'],'Provider changed')
                slots={s['chunk']:s for s in package_slots(block)}
                for row in packages.execute('SELECT id,chunk,sha,payload FROM packages WHERE result=?',(key,)):
                    pid,chunk,digest,blob=row
                    raw=payload(f,archive,r,slots.pop(chunk))
                    require(sha256(raw).hexdigest()==digest,'Package digest mismatch')
                    extract(db,pid,raw,json.loads(zlib.decompress(blob)))
                    db.execute('INSERT INTO verified VALUES(?,?)',(pid,digest))
                require(not slots,'Package missing from baseline')
                if len(seen)%2000==0:
                    db.commit()
                    print('Checked',len(seen),'distinct package providers',flush=True)
        require(stamp(path)==json.loads(src['stamp']),'Stock changed')
    require(packages.execute('SELECT count(*) FROM packages').fetchone()[0]==
            db.execute('SELECT count(*) FROM verified').fetchone()[0],'Incomplete package audit')
    db.executescript("""
    CREATE INDEX meshUsers ON component(mesh,appearance) WHERE mesh IS NOT NULL;
    CREATE INDEX rigs ON component(rig) WHERE rig IS NOT NULL;
    CREATE INDEX parent ON binding(pid,owner);
    CREATE INDEX onName ON component(pid,name);
    CREATE INDEX namedSlot ON slot(pid,obj,name);
    CREATE INDEX extra ON dependency(pid,obj);
    """)
    require(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','Component index integrity failed')
    for table in ('component','binding','slot','dependency','verified'):
        print(table,db.execute('SELECT count(*) FROM '+table).fetchone()[0],flush=True)


if __name__=='__main__':
    from uuid import uuid4
    stage=DEST/(uuid4().hex+'.components.stage.sqlite')
    with closing(sqlite3.connect(stage)) as db, closing(open_readonly(DEST/'packages.sqlite')) as packages:
        build(db,packages)
        db.commit()
    stage.replace(DEST/'components.sqlite')
