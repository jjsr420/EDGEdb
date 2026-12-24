"""Join physical appearance choices to compiled components, declared materials and skeletons."""
from collections import defaultdict
from contextlib import closing
from functools import lru_cache
import json, sqlite3, re, sys, zlib
from uuid import uuid4
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.query import read_info
from edgedb.names import depot_id
BASE=HOME/'structures'
DDL="""
CREATE TABLE package(catalog TEXT,sid INTEGER,ordinal INTEGER,k TEXT,pid INTEGER,chunk INTEGER,appearance TEXT,buffer INTEGER,bid INTEGER,
 PRIMARY KEY(catalog,sid,ordinal,chunk)) WITHOUT ROWID;
CREATE TABLE selection(catalog TEXT,sid INTEGER,ordinal INTEGER,k TEXT,idx INTEGER,name TEXT,internal TEXT,target TEXT,at INTEGER,
 status TEXT,targetSid INTEGER,targetOrdinal INTEGER,definition INTEGER,pid INTEGER);
CREATE TABLE route(catalog TEXT,sid INTEGER,ordinal INTEGER,k TEXT,chunk INTEGER,pid INTEGER,obj INTEGER,component TEXT,
 variant TEXT,mesh TEXT,lookName TEXT,mask TEXT,origin TEXT,at INTEGER,selection TEXT,meshBid INTEGER,meshObj INTEGER,
 look INTEGER,rig TEXT,boneStatus TEXT,missing INTEGER,example TEXT);
CREATE TABLE partOverride(catalog TEXT,sid INTEGER,ordinal INTEGER,k TEXT,chunk INTEGER,variant TEXT,part TEXT,
 component TEXT,lookName TEXT,mask TEXT,at INTEGER,status TEXT,pid INTEGER,obj INTEGER);
CREATE TABLE socket(catalog TEXT,pid INTEGER,obj INTEGER,bind TEXT,slot TEXT,bone TEXT,status TEXT,at INTEGER);
CREATE TABLE local(catalog TEXT,sid INTEGER,ordinal INTEGER,slot INTEGER,target TEXT,name TEXT, PRIMARY KEY(catalog,sid,ordinal,slot)) WITHOUT ROWID;
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
"""


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def named(matches,providers,internal):
    if not internal:
        return 'omitted'
    if not providers:
        return 'no provider'
    if providers!=1:
        return 'multiple providers'
    return 'exact' if matches==1 else 'duplicate' if matches else 'unknown name'


def classify_bones(mesh,rig):
    if not mesh:
        return 'no mesh bones',None,None
    if not rig:
        return 'no rig bones',None,None
    missing=sorted(set(mesh)-set(rig))
    return ('missing names' if missing else 'subset',len(missing),missing[:3])


def join(db,cat):
    q=db.execute
    snap=read_info_for(cat)
    for alias in ('m','c'):
        require(q(f'SELECT value FROM {alias}.metadata WHERE key=?',(cat,)).fetchone()[0]==snap,'Stale inputs')
    q('INSERT INTO metadata VALUES(?,?)',(cat,snap))
    q("""INSERT INTO package SELECT o.catalog,o.sid,o.ordinal,o.k,p.id,p.chunk,p.appearance,p.buffer,f.bid
      FROM p.owners o JOIN p.packages p ON p.result=o.result JOIN c.verified v ON v.pid=p.id AND v.sha=p.sha
      JOIN m.file f ON f.catalog=o.catalog AND f.sid=o.sid AND f.ordinal=o.ordinal AND f.k=o.k AND f.sha=o.sha
      WHERE o.catalog=? AND o.snapshot=?""",(cat,snap))
    num=q('SELECT count(*) FROM package WHERE catalog=?',(cat,)).fetchone()[0]
    baseline=json.loads((ROOT/'planning/packages.json').read_text('utf8'))['catalogs'][cat]['coverage']
    require(num==baseline['decoded'],'Missing package')
    q('CREATE INDEX IF NOT EXISTS pk ON package(catalog,pid)')
    q('CREATE INDEX IF NOT EXISTS filekey ON package(catalog,k,chunk)')
    files=defaultdict(list)
    for k,s,o,bid in q('SELECT k,sid,ordinal,bid FROM m.file WHERE catalog=?',(cat,)):
        files[k].append((s,o,bid))
    embedded=defaultdict(list)
    copies={(s,o):bid for entries in files.values() for s,o,bid in entries}
    kinds={(bid,obj) for bid,obj in q("SELECT bid,obj FROM m.resource WHERE kind='CMesh' AND localKey IS NOT NULL")}
    def local():
        with closing(open_readonly(current(HOME,cat))) as stock:
            for sid,ordinal,slot,guard in stock.execute("SELECT sid,ordinal,pos,guard FROM edges WHERE verb='embeds'"):
                bid=copies.get((sid,ordinal))
                if not bid:
                    continue
                path,_,_,where=json.loads(guard)
                if not path:
                    continue
                key='depot:'+depot_id(path)
                for loc in json.loads(where):
                    obj=loc['chunk']
                    if (bid,obj) in kinds and obj not in embedded[bid,key]:
                        embedded[bid,key].append(obj)
                yield cat,sid,ordinal,slot,key,path
    db.executemany('INSERT INTO local VALUES(?,?,?,?,?,?)',local())
    print(cat,'embedded names mapped',flush=True)
    defs=defaultdict(list)
    for bid,obj,name in q('SELECT * FROM m.definition'):
        defs[bid,name].append(obj)
    package={(s,o,ch):pid for s,o,ch,pid in q('SELECT sid,ordinal,chunk,pid FROM package WHERE catalog=?',(cat,))}
    print(cat,num,'loaded',flush=True)
    rows=[]
    for sid,ord_,k,i,public,internal,t,at in q("""SELECT f.sid,f.ordinal,f.k,v.idx,v.name,v.internal,v.target,v.at
            FROM m.choice v CROSS JOIN m.file f INDEXED BY physical ON f.bid=v.bid AND f.catalog=?""",(cat,)):
        options=files.get(t,[])
        dest=[]
        for s,o,bid in options:
            dest.extend((s,o,obj,package.get((s,o,obj))) for obj in defs.get((bid,internal),[]))
        state=named(len(dest),len(options),internal)
        rows.append((cat,sid,ord_,k,i,public,internal,t,at,state,*(dest[0] if state=='exact' else [None]*4)))
    db.executemany('INSERT INTO selection VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',rows)
    print(cat,num,'packages',len(rows),'choices',flush=True)
    # Candidate rig from the same package, then one unambiguous name across exact template callers.
    rigs=defaultdict(set)
    for pid,name,rig in q('SELECT pid,name,rig FROM c.component WHERE rig IS NOT NULL'):
        rigs[pid,name].add(rig)
    callers=defaultdict(set)
    for _,s,o,k,i,p,n,t,at,state,ts,to,ch,pid in rows:
        if pid and state=='exact':
            callers[pid].add(package.get((s,o,0)))
    del rows
    @lru_cache(65536)
    def linked_rig(pid,bind):
        local=rigs.get((pid,bind),set())
        if local:
            return next(iter(local)) if len(local)==1 else None
        options=set()
        for parent in callers.get(pid,()):
            possible=rigs.get((parent,bind))
            if not possible:
                return None
            options.update(possible)
        return next(iter(options)) if len(options)==1 else None

    @lru_cache(10000)
    def skeleton(bid,obj):
        row=q('SELECT names FROM m.bones WHERE bid=? AND obj=?',(bid,obj)).fetchone()
        return frozenset(json.loads(zlib.decompress(row[0]))) if row else frozenset()

    @lru_cache(200000)
    def choose(mesh,source,look):
        providers=files.get(mesh,[])
        scoped=embedded.get((source,mesh),[])
        if len(scoped)==1:
            bid,obj=source,scoped[0]
        elif len(scoped)>1 or len({v[2] for v in providers})>1:
            return 'multiple providers',None,None,None
        elif providers:
            bid,obj=providers[0][2],0
            if not q("SELECT 1 FROM m.resource WHERE bid=? AND obj=0 AND kind='CMesh'",(bid,)).fetchone():
                return 'other class',None,None,None
        else:
            return 'no provider',None,None,None
        if not look:
            return 'omitted',bid,obj,None
        ids=q('SELECT obj FROM m.look WHERE bid=? AND mesh=? AND name=?',(bid,obj,look)).fetchall()
        return named(len(ids),1,look),bid,obj,ids[0][0] if len(ids)==1 else None

    def route(s,o,k,ch,pid,obj,name,variant,mesh,look,mask,source,at,bid,bind):
        state,mb,mo,lookId=choose(mesh,bid,look)
        rig=linked_rig(pid,bind) if bind else None
        status='no skinning binding' if not bind else 'unresolved binding'
        n=None
        example=None
        if rig:
            refs=files.get(rig,[])
            if len({v[2] for v in refs})==1 and mb:
                status,n,example=classify_bones(skeleton(mb,mo),skeleton(refs[0][2],0))
            else:
                status='unknown provider'
        return (cat,s,o,k,ch,pid,obj,name,variant,mesh,look,mask,source,at,state,mb,mo,lookId,rig,status,n,
                json.dumps(example) if example else None)

    add='INSERT INTO route VALUES('+','.join('?'*22)+')'
    sql="""SELECT p.sid,p.ordinal,p.k,p.chunk,p.pid,c.obj,c.name,p.appearance,c.mesh,c.appearance,c.mask,
               'compiled',c.meshAt,p.bid,b.bind FROM package p CROSS JOIN c.component c ON c.pid=p.pid
               LEFT JOIN c.binding b ON b.pid=p.pid AND b.owner=c.obj AND b.field='skinning'
               WHERE p.catalog=? AND c.mesh IS NOT NULL"""
    db.commit()
    db.executemany(add,(route(*v) for v in q(sql,(cat,))))
    db.commit()
    print(cat,'compiled routes ready',flush=True)
    overrides=defaultdict(dict)
    pattern=re.compile(r'(partsOverrides\[\d+\])(?:\.componentsOverrides\[(\d+)\])?\.(.+)')
    for bid,obj,path,value,at in q("SELECT * FROM m.detail WHERE path LIKE 'partsOverrides%'"):
        match=pattern.fullmatch(path)
        if match:
            part,i,field=match.groups()
            overrides[bid,obj,part,i][field]=(value,at)
    providers=defaultdict(list)
    for sid,ord_,k,ch,pid,variant,bid in q('SELECT sid,ordinal,k,chunk,pid,appearance,bid FROM package WHERE catalog=?',(cat,)):
        providers[bid,ch].append((sid,ord_,k,variant))
    # Include definitions with no compiled package of their own.
    for sid,ord_,k,bid,obj,name in q('SELECT f.sid,f.ordinal,f.k,f.bid,d.obj,d.name FROM m.definition d CROSS JOIN m.file f INDEXED BY physical ON f.bid=d.bid AND f.catalog=?',(cat,)):
        if (sid,ord_,obj) not in package:
            providers[bid,obj].append((sid,ord_,k,name))
    for (bid,ch,part,i),props in overrides.items():
        if i is None:
            continue
        partkey=overrides.get((bid,ch,part,None),{}).get('partResource',(None,))[0]
        component,at=props.get('componentName',(None,None))
        look,lookat=props.get('meshAppearance',(None,None))
        mask=props.get('chunkMask',(None,))[0]
        if not providers.get((bid,ch)):
            continue
        candidates=q("""SELECT p.pid,c.obj,c.mesh,c.appearance,c.mask,p.bid,b.bind FROM package p INDEXED BY filekey JOIN c.component c ON c.pid=p.pid
              LEFT JOIN c.binding b ON b.pid=p.pid AND b.owner=c.obj AND b.field='skinning'
              WHERE p.catalog=? AND p.k=? AND p.chunk=0 AND c.name=?""",(cat,partkey,component)).fetchall()
        state=named(len(candidates),len(files.get(partkey,[])),component)
        pid,number,mesh,original,baseMask,source,bind=candidates[0] if state=='exact' else (None,)*7
        for s,o,k,variant in providers[bid,ch]:
            q('INSERT INTO partOverride VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
              (cat,s,o,k,ch,variant,partkey,component,look,mask,at,state,pid,number))
            if mesh:
                q(add,route(s,o,k,ch,pid,number,component,variant,mesh,look if look is not None else original,
                            mask if mask is not None else baseMask,'part override',lookat or at,source,bind))
    db.commit()
    print(cat,'part overrides ready',flush=True)
    q("""INSERT INTO socket SELECT p.catalog,p.pid,b.owner,b.bind,b.slot,min(s.bone),
             CASE WHEN count(DISTINCT c.obj)>1 OR count(s.name)>1 THEN 'ambiguous'
             WHEN count(c.obj)=0 THEN 'unresolved binding' WHEN count(s.name)=0 THEN 'no matching slot'
             ELSE 'exact' END, b.at FROM package p CROSS JOIN c.binding b ON b.pid=p.pid
             LEFT JOIN c.component c ON c.pid=p.pid AND c.name=b.bind
             LEFT JOIN c.slot s ON s.pid=p.pid AND s.obj=c.obj AND s.name=b.slot
             WHERE p.catalog=? AND b.slot IS NOT NULL GROUP BY p.sid,p.ordinal,p.chunk,b.rowid""",(cat,))
    db.commit()
    print(cat,'attachments ready',flush=True)


def read_info_for(cat):
    with closing(open_readonly(current(HOME,cat))) as db:
        return read_info(db)['snapshot']


def run():
    stage=BASE/(uuid4().hex+'.impact.stage.sqlite')
    with closing(sqlite3.connect(stage.as_uri(),uri=True)) as db:
        db.executescript(DDL)
        db.execute('pragma cache_size=-125000')
        for alias,name in [('m','materials'),('c','components'),('p','packages')]:
            db.execute('ATTACH DATABASE ? AS '+alias,((BASE/(name+'.sqlite')).as_uri()+'?mode=ro',))
            db.execute('PRAGMA '+alias+'.cache_size=-96000')
        require(not db.execute('SELECT 1 FROM m.problem LIMIT 1').fetchone(),'Unverified nested materials')
        db.execute("INSERT INTO metadata SELECT * FROM m.metadata WHERE key='generation'")
        for cat in ('stock25','stock251'):
            join(db,cat)
        db.executescript("""
        CREATE INDEX local_target ON local(catalog,target);
        CREATE INDEX components ON route(catalog,k,chunk);
        CREATE INDEX meshes ON route(catalog,mesh,lookName);
        CREATE INDEX byRig ON route(catalog,rig);
        CREATE INDEX byLook ON route(catalog,meshBid,look);
        CREATE INDEX fromTemplate ON selection(catalog,k,name);
        CREATE INDEX byDefinition ON selection(catalog,target,definition);
        CREATE INDEX overrideKey ON partOverride(catalog,k,chunk);
        CREATE INDEX sockets ON socket(catalog,pid,obj);
        """)
        require(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','Invalid impact database')
    stage.replace(BASE/'impact.sqlite')


if __name__=='__main__':
    run()
