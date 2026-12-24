"""Offline equipment and loot audit. Read only target compiled packages in pinned providers."""
from pathlib import Path
import sys, json, sqlite3, struct, zlib, re
from collections import Counter,defaultdict
from hashlib import sha256
from contextlib import closing
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.impact_components import require, scalars
from tools.index_packages import ROOTS,inputs,verified,package_slots,first_block,payload,DEST,stamp,open_readonly

DDL="""
create table metadata(key text primary key,value text);
create table spelling(cat text,slotID text,name text,source text,primary key(cat,slotID,name,source)) without rowid;
create table verified(pid integer primary key,sha text);
create table component(pid integer,obj integer,kind text,name text,at integer,params integer,primary key(pid,obj)) without rowid;
create table param(pid integer,obj integer,idx integer,slotID text,slotAt integer,paramName text,paramAt integer,slotMatches integer,candidate text,primary key(pid,obj,idx)) without rowid;
create table origin(cat text,sid integer,ordinal integer,k text,chunk integer,pid integer,buffer integer,appearance text,primary key(cat,sid,ordinal,chunk)) without rowid;
create table loot(pid integer,obj integer,path text,kind text,value text,at integer);
create index byPackage on origin(cat,pid);
create index lootByObject on loot(pid,obj);
create index bySlot on param(slotID);
create index byName on param(paramName);
"""

def hypothesis(name):
    raw=name.encode('utf8')
    return str((len(raw)<<32)|zlib.crc32(raw))

def decode(out,c,pid,raw,data,targets):
    byobj=defaultdict(list)
    for obj,path,kind,at,size in data['descriptors']:
        if obj in targets:
            require(0<=at<=at+size<=len(raw),'Field outside package')
            byobj[obj].append((obj,path,kind,at,size))
    names=Counter(name for name, in c.execute("""select s.name from component c join slot s on s.pid=c.pid and s.obj=c.obj
        where c.pid=? and c.kind='entSlotComponent' and s.name is not null""",(pid,)))
    for obj in targets:
        entry=data['objects'][obj]
        require(entry['index']==obj and entry['type']==targets[obj],'Component identity mismatch')
        kind=entry['type']
        descriptors=byobj[obj]
        decoded={path:v for _,path,v,_ in scalars(raw,descriptors)}
        params=defaultdict(dict)
        length=0
        for _,path,t,at,size in descriptors:
            if kind=='gameAttachmentSlots':
                if path=='animParams':
                    require(t=='array:gameAnimParamSlotsOption' and size>=4,'Unexpected animation array')
                    length=struct.unpack_from('<I',raw,at)[0]
                    require(length<=size//2,'Unbounded animation array')
                elif path.startswith('animParams['):
                    match=re.fullmatch(r'animParams\[(\d+)\]\.(slotID|paramName)',path)
                    require(match,'Unexpected animation field '+path)
                    i,key=match.groups()
                    if key=='slotID':
                        require(t=='TweakDBID' and size==8,'Unsupported slot')
                        val=str(struct.unpack_from('<Q',raw,at)[0])
                    else:
                        require(t=='CName' and size==2,'Unsupported name')
                        val=decoded[path]
                    params[int(i)][key]=(val,at)
            else:
                def put(key,typ,value,pos, obj=obj):
                    out.execute('insert into loot values(?,?,?,?,?,?)',(pid,obj,key,typ,str(value),pos))
                if t=='array:TweakDBID':
                    n=struct.unpack_from('<I',raw,at)[0]
                    require(4+8*n==size,'Loot array width')
                    for i in range(n):
                        pos=at+4+8*i
                        put(f'{path}[{i}]','TweakDBID',struct.unpack_from('<Q',raw,pos)[0],pos)
                elif t in ('CName','gamedataContainerType') and size==2:
                    val=next(scalars(raw,[(obj,'enumName','CName',at,size)]))[2]
                    put(path,t,val,at)
                elif t in ('TweakDBID','CRUID','Bool','Uint32','Uint64'):
                    require(size in (1,4,8),'Unexpected scalar width')
                    put(path,t,int.from_bytes(raw[at:at+size],'little'),at)
                else:
                    put(path,t+' raw hex',raw[at:at+size].hex(),at)
        require(all(i<length for i in params),'Bad array index')
        for i in range(length):
            slot,sat=params[i].get('slotID',(None,None))
            name,nat=params[i].get('paramName',(None,None))
            out.execute('insert into param values(?,?,?,?,?,?,?,?,?)',(pid,obj,i,slot,sat,name,nat,names[name],None))
        out.execute('insert into component values(?,?,?,?,?,?)',(pid,obj,kind,entry['name'],entry['offset'],length))

def build(db,c,p,h):
    db.executescript(DDL)
    pins=dict(h.execute('select * from metadata'))
    snapshots,sources,rows=inputs()
    require(all(pins[k]==dict(c.execute('select * from metadata'))[k]==v for k,v in snapshots.items()),'Stale component input')
    db.executemany('insert into metadata values(?,?)',pins.items())
    targets=defaultdict(dict)
    for pid,obj,kind in c.execute("select pid,obj,kind from component where kind='gameAttachmentSlots' or kind like 'gameLootSlot%'"):
        targets[pid][obj]=kind
    source=defaultdict(list)
    for cat,s,o,key,chunk,pid,buf,look in h.execute('select catalog,sid,ordinal,k,chunk,pid,buffer,appearance from package'):
        if pid in targets:
            db.execute('insert into origin values(?,?,?,?,?,?,?,?)',(cat,s,o,key,chunk,pid,buf,look))
            source[cat,s,o].append((pid,chunk))
    print(len(targets),len(source),flush=True)
    seen=set()
    checked=Counter()
    for (cat,sid),(path,src) in sources.items():
        relevant=[r for r in rows if r['catalog']==cat and r['sid']==sid and (cat,sid,r['ordinal']) in source]
        if not relevant:continue
        archive=verified(path,src['header'],src['idx'],src['total'],tuple(json.loads(src['stamp'])))
        with path.open('rb') as f:
            for row in relevant:
                block=first_block(f,archive,row)
                require(sha256(block).hexdigest()==row['sha'],'Provider changed')
                slots={s['chunk']:s for s in package_slots(block)}
                for pid,chunk in source.pop((cat,sid,row['ordinal'])):
                    digest,blob=p.execute('select sha,payload from packages where id=? and result=? and chunk=?',(pid,row['result'],chunk)).fetchone()
                    raw=payload(f,archive,row,slots[chunk])
                    require(sha256(raw).hexdigest()==digest,'Compiled bytes changed')
                    checked[cat]+=1
                    if pid in seen:continue
                    decode(db,c,pid,raw,json.loads(zlib.decompress(blob)),targets[pid])
                    db.execute('insert into verified values(?,?)',(pid,digest))
                    seen.add(pid)
        print(cat,sid,checked[cat],flush=True)
        require(stamp(path)==json.loads(src['stamp']),'Stock changed')
    require(not source and seen==set(targets),'Incomplete audit')
    report=dict(generation=pins['generation'],version='equipment-1',catalogs={},
        limits='TweakDBID values and CNames from compiled package bytes. A candidate is a spelling hypothesis only. Runtime binding and equipment selection are unverified.')
    for cat in snapshots:
        q=lambda sql,cat=cat:db.execute(sql,(cat,))
        # Candidate attached only when the corresponding row itself offers a matching name.
        for pid,obj,i,slot,name in q('select distinct p.pid,p.obj,p.idx,p.slotID,p.paramName from param p join origin o on p.pid=o.pid where o.cat=? and p.slotID is not null and p.paramName is not null').fetchall():
            test='AttachmentSlots.'+name
            if hypothesis(test)==slot:
                db.execute('update param set candidate=? where pid=? and obj=? and idx=?',(test,pid,obj,i))
        ids={r[0] for r in q('select distinct slotID from origin join param using(pid) where cat=? and slotID is not null')}
        data=(ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
        literals={v.decode('ascii') for v in re.findall(rb'AttachmentSlots\.[A-Za-z0-9_]+',data)}
        # Restrict slot leads to physical packages actually present in this catalog.
        local={p for p, in h.execute('select distinct pid from package where catalog=?',(cat,))}
        suffixes={'AttachmentSlots.'+name for pid,name in c.execute("""select s.pid,s.name from slot s join component c on s.pid=c.pid and s.obj=c.obj
                where c.kind='entSlotComponent' and s.name is not null""") if pid in local}
        for sourceName,names in (('final.redscripts',literals),('entSlotComponent',suffixes)):
            for text in sorted(names):
                key=hypothesis(text)
                if key in ids:
                    db.execute('insert into spelling values(?,?,?,?)',(cat,key,text,sourceName))
        spellings=[dict(r) for r in q('select slotID,name,source from spelling where cat=? order by slotID,name,source')]
        counts=Counter(packages=checked[cat],spelledIDs=len({r['slotID'] for r in spellings}))
        counts['spelledRows']=q("""select count(*) from origin o join param p using(pid)
          where o.cat=? and exists(select 1 from spelling s where s.cat=o.cat and s.slotID=p.slotID)""").fetchone()[0]
        kinds=dict(q('select kind,count(*) from origin join component using(pid) where cat=? group by kind'))
        counts.update(components=sum(kinds.values()),attachmentComponents=kinds['gameAttachmentSlots'],
                      lootComponents=sum(kinds.values())-kinds['gameAttachmentSlots'])
        keys='params withSlotID withParamName slotMatches uniqueSlotIDs uniqueParamNames candidates'.split()
        counts.update(dict(zip(keys,q("""select count(*),count(slotID),count(paramName),sum(slotMatches>0),
             count(distinct slotID),count(distinct paramName),count(candidate) from origin join param using(pid) where cat=?""").fetchone())))
        loot=dict(q('select kind,count(*) from origin join loot using(pid) where cat=? group by kind'))
        counts.update(lootFields=sum(loot.values()))
        pairs=[dict(r) for r in q("""select slotID,paramName,count(*) uses from origin join param using(pid)
             where cat=? group by slotID,paramName order by uses desc,slotID,paramName""")]
        require(counts['params']==q('select sum(params) from origin join component using(pid) where cat=?').fetchone()[0],'Missing array entries')
        report['catalogs'][cat]=dict(snapshot=pins[cat],counts=counts,kinds=kinds,loot=loot,pairs=pairs,spellings=spellings,
            scriptSha256=sha256(data).hexdigest(),scriptLiterals=len(literals),slotNameTests=len(suffixes))
        print(cat,counts,kinds,loot,flush=True)
    require(db.execute('pragma quick_check').fetchone()[0]=='ok','Integrity')
    db.commit()
    return report

def main():
    stage=DEST/(uuid4().hex+'.equipment.stage.sqlite')
    with closing(sqlite3.connect(stage)) as db,closing(open_readonly(DEST/'components.sqlite')) as c,closing(open_readonly(DEST/'packages.sqlite')) as p,closing(open_readonly(DEST/'impact.sqlite')) as h:
        db.row_factory=sqlite3.Row
        report=build(db,c,p,h)
    stage.replace(DEST/'equipment.sqlite')
    (ROOT/'planning/equipment.json').write_text(json.dumps(report,indent=2)+'\n','utf8')

if __name__=='__main__':
    main()
