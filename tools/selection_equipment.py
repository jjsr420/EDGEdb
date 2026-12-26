"""Read stock RED TweakDB pools, record and query tables for Phase 3 equipment selections."""
from pathlib import Path
from collections import Counter,defaultdict
from hashlib import sha256
from contextlib import closing
import json,sys,subprocess,shutil,sqlite3,zlib,struct,base64,gzip
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import ROOTS,DEST,open_readonly
from edgedb.sector_nodes import _vlq
from edgedb.names import depot_id,decode_kark,_ASSEMBLY,_read_known
from edgedb.paths import development_bridge
from edgedb.hud import stylesheet
from tools.impact_components import require
from tools.impact_join import read_info_for
BRIDGE = development_bridge()
SCHEMA=DEST/'selection_equipment.schema.json'
DB=DEST/'selection-equipment.sqlite'
REPORT=ROOT/'planning/selection-equipment.json'
TARGET=ROOT/'artifacts/EquipmentSelection.html'
VERSION='selection-equipment-1'
CACHES={'base':'tweakdb.bin','ep1':'tweakdb_ep1.bin'}
MASK=(1<<40)-1
FMT={'Bool':'?','Int32':'i','Float':'f','Vector2':'ff','Vector3':'fff','Quaternion':'ffff','EulerAngles':'fff','Color':'4B','TweakDBID':'Q','raRef:CResource':'Q','gamedataLocKeyWrapper':'Q'}
TYPES={int(depot_id(prefix+t)):prefix+t for t in [*FMT,'String','CName'] for prefix in ('','array:')}
U=struct.Struct('<I').unpack_from
def compact(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def twid(name):
    raw=name.encode()
    return zlib.crc32(raw)+(len(raw)<<32)
def extend(key,dotfield):
    return zlib.crc32(dotfield,key&0xffffffff)+(((key>>32)+len(dotfield))<<32)
def string(d,at,stop):
    n,p=_vlq(d,at,stop)
    end=p+(-n if n<0 else 2*n)
    require(end<=stop,'Invalid string')
    return d[p:end].decode('utf-8' if n<0 else 'utf-16-le'),end

def names():
    lib=_read_known(BRIDGE/'WolvenKit.Common.dll',_ASSEMBLY)
    raw=decode_kark(lib[9337308:9337308+7322386],200_000_000)
    magic,ver,n,_,_=struct.unpack_from('<5I',raw)
    require(magic==0xbb1db57 and ver==1,'Unexpected name resource')
    result={}
    at=20
    for i in range(n):
        name,at=string(raw,at,len(raw))
        k=twid(name)
        if k in result and result[k]!=name:result[k]=None
        else:result[k]=name
    return result

def schema():
    proc=subprocess.run([shutil.which('pwsh'),'-NoProfile','-NonInteractive','-File',str(Path(__file__).with_name('selection_equipment_schema.ps1')),
                         '-Library',str(BRIDGE/'WolvenKit.RED4.dll')],check=True,capture_output=True)
    decoded=json.loads(proc.stdout.decode('utf-8-sig'))
    SCHEMA.write_text(compact(decoded),'utf8')
    return decoded

def values(d,at,end,kind):
    n=U(d,at)[0]
    at+=4
    array=kind.startswith('array:')
    name=kind.removeprefix('array:')
    layout=struct.Struct('<'+FMT[name]) if name in FMT else None
    result=[]
    for i in range(n):
        start=at
        if array:
            count,at=_vlq(d,at,end)
            require(0<=count<=end-at,'Invalid array count')
        else:count=1
        seq=[]
        for j in range(count):
            if layout:
                item=layout.unpack_from(d,at)
                at+=layout.size
                v=item[0] if len(item)==1 else list(item)
                if FMT[name]=='Q':v=str(v)
            else:v,at=string(d,at,end)
            seq.append(v)
        result.append((start,at-start,seq if array else seq[0]))
    require(at==end,f'Pool {kind} ends at {at} instead of {end}')
    return result

def header(d):
    magic,v,p,stamp,flat,records,queries,tags=struct.unpack_from('<8I',d)
    require((magic,v,p,flat)==(0xbb1db47,8,4,32) and flat<records<queries<tags<=len(d),'Unsupported TweakDB header')
    require(queries-records==4+12*U(d,records)[0],'Record bounds')
    require(len(d)-tags==4+9*U(d,tags)[0],'Tag bounds')
    return flat,records,queries,tags

def pools(d):
    first,recs,_,_=header(d)
    n=U(d,first)[0]
    require(0<n<128,'Bad pool count')
    groups=[struct.unpack_from('<QIII',d,first+4+20*i) for i in range(n)]
    require(groups[0][3]==first+4+20*n,'Unexpected pool start')
    for i,(h,declared,links,at) in enumerate(groups):
        kind=TYPES[h]
        stop=groups[i+1][3] if i+1<n else recs
        begin=stop-links*12
        require(at+8<=begin and U(d,begin-4)[0]==links,'Bad flat descriptor')
        items=values(d,at,begin-4,kind)
        require(len(items)<=declared,'Too many values')
        yield kind,declared,items,begin,stop

def loadmap(d):
    atmap={}
    counts=Counter()
    groups=[]
    for kind,n,items,begin,stop in pools(d):
        groups.append((kind,items,begin,stop,n))
        counts['declaredValues']+=n
        counts['storedValues']+=len(items)
        for j,(k,idx) in enumerate(struct.iter_unpack('<QI',memoryview(d)[begin:stop])):
            require(idx<len(items) and k<=MASK,'Invalid mapping')
            atmap[k]=begin+12*j
        counts['flats']+=(stop-begin)//12
    require(len(atmap)==counts['flats'],'Duplicate flat key')
    return atmap,groups,counts

if __name__=='__main__' and '--probe' in sys.argv:
    n=names()
    print(len(n),n.get(147178870363))
    for cat,root in ROOTS.items():
        for version,file in CACHES.items():
            d=(root/'r6/cache'/file).read_bytes()
            groups=list(pools(d))
            print(cat,version,len(groups),header(d),sum((stop-start)//12 for _,_,_,start,stop in groups))

DDL="""
create table metadata(key text primary key,value text);
create table source(s integer primary key,cat text,edition text,file text,sha text,counts text);
create table pool(s integer,g integer,kind text,declared integer,actual integer,start integer,stop integer,primary key(s,g)) without rowid;
create table datum(s integer,g integer,i integer,at integer,size integer,v text,primary key(s,g,i)) without rowid;
create table definition(s integer,k integer,kind text,name text,at integer,classHash integer,family text,fields blob,primary key(s,k)) without rowid;
create table reference(s integer,src integer,field text,idx integer,dst integer);
create table unbound(s integer,k integer,g integer,i integer,at integer);
create table query(s integer,k integer,at integer,targets text);
create table tag(s integer,k integer,at integer,v integer);
create table compiled(cat text,k integer,role text,sid integer,ordinal integer,chunk integer,pid integer,obj integer,provider text,at integer,field text,param text);
create table route(s integer,actor integer,field text,grp integer,grpIndex integer,pool integer,poolIndex integer,choice integer,choiceIndex integer,member integer,item integer,slot integer,body integer,condition integer,unequip integer,minLevel integer,weight real);
"""
def family(lineage):
    cls=lineage[0]
    if 'Item' in lineage:return 'Items'
    if 'Character' in lineage:return 'Characters'
    if cls in ('AttachmentSlot','EquipSlot','EquipmentArea'):return 'Slots'
    if cls.startswith(('NPCEquipment','BuildEquipment','InventoryItem','VehicleWeapon')):return 'Equipment'
    if cls.startswith(('Item','SlotItem','VendorItem','ControlledLoot','Loot','DeviceContentAssignment','HandicapLoot')):return 'Loot & parts'
    if cls.startswith(('AISlotCond','AIItemCond','InstigatorSlot','AISubActionEquip','AISubActionForceEquip','AISubActionChangeEquipment')):return 'Conditions'
    return None

def roster(out,eq,cat):
    out.executemany('insert into compiled values(?,?,?,?,?,?,?,?,?,?,?,?)',eq.execute("""select cat,cast(slotID as integer),'slot',sid,ordinal,chunk,pid,obj,k,slotAt,'animParams['||idx||'].slotID',paramName
       from origin join param using(pid) where cat=? union all select cat,cast(value as integer),'loot',sid,ordinal,chunk,pid,obj,k,at,path,null
       from origin join loot using(pid) where cat=? and kind='TweakDBID'""",(cat,cat)))

def decode(out,s,cat,edition,sch,labels):
    file=CACHES[edition]
    d=(ROOTS[cat]/'r6/cache'/file).read_bytes()
    _,r,q,t=header(d)
    loc,poolspec,counts=loadmap(d)
    print(cat,edition,'pools checked',counts,flush=True)
    from bisect import bisect_right
    starts=[v[2] for v in poolspec]
    for g,(kind,rows,begin,stop,declared) in enumerate(poolspec):
        out.execute('insert into pool values(?,?,?,?,?,?,?)',(s,g,kind,declared,len(rows),begin,stop))
        out.executemany('insert into datum values(?,?,?,?,?,?)',((s,g,i,at,n,compact(v)) for i,(at,n,v) in enumerate(rows)))
    fields={int(key):[(name,('.'+name).encode()) for name in dict.fromkeys(value['fields'])] for key,value in sch.items()}
    records=list(struct.iter_unpack('<QI',memoryview(d)[r+4:q]))
    present={k for k,_ in records}
    require(len(present)==len(records),'Duplicate record')
    seen=set()
    counts['records']=len(records)
    refs=[]
    defs=[]
    for j,(key,cls) in enumerate(records):
        lineage=sch[str(cls)]['types']
        kind=lineage[0]
        group=family(lineage)
        if group:counts['selectionRecords']+=1
        label=labels.get(key)
        if not label:counts['unnamedRecords']+=1
        if group=='Items':counts['items']+=1
        if kind=='AttachmentSlot':counts['slots']+=1
        if group=='Characters':counts['characters']+=1
        if kind=='LootTable':counts['lootTables']+=1
        data=[]
        for name,suffix in fields[cls]:
            f=extend(key,suffix)
            at=loc.get(f)
            if at is None:continue
            g=bisect_right(starts,at)-1
            ft,rows,_,_,_=poolspec[g]
            i=U(d,at+8)[0]
            data.append((name,f,at,g,i))
            if f in seen:counts['reusedFlatKeys']+=1
            seen.add(f)
            if ft in ('TweakDBID','array:TweakDBID'):
                value=rows[i][2]
                seq=value if isinstance(value,list) else [value]
                for ix,entry in enumerate(seq):
                    dst=int(entry)
                    require(dst<=MASK,'TweakDBID offset flags present')
                    if dst:
                        refs.append((s,key,name,ix if isinstance(value,list) else None,dst))
                        counts['references']+=1
                        if dst not in present:counts['unresolvedReferences']+=1
        defs.append((s,key,kind,label,r+4+12*j,cls,group,compact(data).encode()))
        if len(defs)>=5000 or j+1==len(records):
            out.executemany('insert into definition values(?,?,?,?,?,?,?,?)',defs)
            out.executemany('insert into reference values(?,?,?,?,?)',refs)
            defs.clear()
            refs.clear()
    counts['assignedFlats']=len(seen)
    counts['unboundFlats']=len(loc)-len(seen)
    out.executemany('insert into unbound values(?,?,?,?,?)',((s,k,bisect_right(starts,at)-1,U(d,at+8)[0],at)
                        for k,at in loc.items() if k not in seen))
    counts['queries']=U(d,q)[0]
    at=q+4
    for j in range(counts['queries']):
        k,n=struct.unpack_from('<QI',d,at)
        end=at+12+n*8
        require(end<=t,'Bad query span')
        ids=[v for v, in struct.iter_unpack('<Q',memoryview(d)[at+12:end])]
        out.execute('insert into query values(?,?,?,?)',(s,k,at,compact(ids)))
        counts['queryEntries']+=n
        at=end
    require(at==t,'Query boundary')
    counts['tags']=U(d,t)[0]
    out.executemany('insert into tag values(?,?,?,?)',((s,k,t+4+j*9,v) for j,(k,v) in enumerate(struct.iter_unpack('<QB',memoryview(d)[t+4:]))))
    out.execute('insert into source values(?,?,?,?,?,?)',(s,cat,edition,file,sha256(d).hexdigest(),compact(counts)))
    out.commit()
    print(cat,edition,counts,flush=True)

def build():
    stage=DB.with_suffix('.building.sqlite')
    sch=schema()
    labels=names()
    gen=json.loads((DEST/'current.json').read_text('utf8'))['generation']
    with closing(sqlite3.connect(stage)) as db,closing(open_readonly(DEST/'equipment.sqlite')) as eq:
        db.execute('pragma cache_size=-65536')
        pins=dict(eq.execute('select * from metadata'))
        require(pins['generation']==gen and all(read_info_for(cat)==pins[cat] for cat in ROOTS),'Stale compiled evidence')
        pins['version']=VERSION
        pins['schema']=sha256(SCHEMA.read_bytes()).hexdigest()
        if not db.execute("select 1 from sqlite_master where name='metadata'").fetchone():
            db.executescript(DDL)
            db.executemany('insert into metadata values(?,?)',pins.items())
            for cat in ROOTS:roster(db,eq,cat)
            db.commit()
        require(dict(db.execute('select * from metadata'))==pins,'Stale stage')
        for s,(cat,edition) in enumerate((cat,e) for cat in ROOTS for e in CACHES):
            if db.execute('select 1 from source where s=?',(s,)).fetchone():continue
            decode(db,s,cat,edition,sch,labels)
        db.executescript("""create index if not exists inbound on reference(s,dst);
             create index if not exists outbound on reference(s,src);
             create index if not exists byClass on definition(s,kind);
             create index if not exists byFamily on definition(s,family);
             create index if not exists byCompiled on compiled(cat,k);""")
        require(db.execute('pragma quick_check').fetchone()[0]=='ok','SQLite integrity')
    stage.replace(DB)

if __name__=='__main__' and (len(sys.argv)==1 or '--build' in sys.argv):
    build()

def choices(records,actor,field):
    """Yield every authored choice, retaining original array indexes. Conditions are arrays."""
    def get(k):return records.get(k,('',{}))
    grp=int(get(actor)[1].get(field,0))
    def member_row(member):
        typ,v=get(member)
        return [member,int(v.get('item',0)),int(v.get('equipSlot',0)),int(v.get('onBodySlot',0)),
                compact(v.get('equipCondition',[])),compact(v.get('unequipCondition',[]))]
    if get(grp)[0]=='NPCEquipmentItem':
        yield [actor,field,None,None,None,None,None,None]+member_row(grp)+[None,None]
        return
    for j,value in enumerate(get(grp)[1].get('equipmentItems',[])):
        node=int(value)
        kind,info=get(node)
        base=[actor,field,grp,j]
        if kind=='NPCEquipmentItem':
            yield base+[None,None,None,None]+member_row(node)+[None,None]
        if kind=='NPCEquipmentItemPool':
            for i,entry in enumerate(info.get('pool',[])):
                entry=int(entry)
                data=get(entry)[1]
                for n,item in enumerate(data.get('items',[])):
                    yield base+[node,i,entry,n]+member_row(int(item))+[data.get('minLevel'),data.get('weight')]

def study(db,c,s,cat,edition):
    info=db.execute('select * from source where s=?',(s,)).fetchone()
    counts=Counter(json.loads(info['counts']))
    records={}
    kinds={}
    names={}
    values={(g,i):json.loads(v) for g,i,v in db.execute('select g,i,v from datum where s=?',(s,))}
    keys=set()
    for k,name,kind,family0,blob in db.execute('select k,name,kind,family,fields from definition where s=?',(s,)):
        kinds[k]=kind
        names[k]=name
        if family0:keys.add(k)
        if family0 in ('Characters','Equipment','Slots'):
            records[k]=(kind,{p:values[g,i] for p,_,_,g,i in json.loads(blob)})
    pop=Counter()
    roles=Counter()
    rows=[]
    for k,(kind,f) in records.items():
        if kind not in ('Character','SubCharacter'):continue
        assigned=False
        for field in ('primaryEquipment','secondaryEquipment','defaultEquipment'):
            if int(f.get(field,0)):
                assigned=True
                roles[field]+=1
                for row in choices(records,k,field):
                    rows.append((s,*row))
                    pop[k]+=1
                    counts['poolRoutes']+=row[4] is not None
                    counts['conditionRoutes']+=row[12]!='[]' or row[13]!='[]'
                    counts['routesWithItemRecord']+=row[9] in kinds
                    counts['routesWithSlotRecord']+=kinds.get(row[10])=='AttachmentSlot'
        counts['charactersWithGroup']+=assigned
    counts['defaultItemRoutes']=sum(v[2]=='defaultEquipment' for v in rows)
    counts['equippedCharacters']=len(pop)
    counts['equipmentRoutes']=len(rows)
    db.execute('delete from route where s=?',(s,))
    db.executemany('insert into route values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',rows)
    db.execute('delete from slotCheck where s=?',(s,))
    slots=Counter()
    loot=Counter()
    misses=Counter()
    matched=Counter()
    for k,role,pid,obj,sid,o,at,path in db.execute('select k,role,pid,obj,sid,ordinal,at,field from compiled where cat=?',(cat,)):
        if role=='loot':
            loot[kinds.get(k,'absent')]+=1
            if k not in kinds:misses[k]+=1
            continue
        if k is None:counts['omittedSlotRows']+=1;continue
        slots[k]+=1
        val=records.get(k,('',{}))[1].get('entitySlotName')
        hits=[list(r) for r in c.execute("""select s.obj,s.idx,s.bone,s.at from component c join slot s on s.pid=c.pid and s.obj=c.obj
                where c.pid=? and c.kind='entSlotComponent' and s.name=?""",(pid,val))]
        if hits:matched[k]+=1
        counts['samePackageSlotRows']+=bool(hits)
        counts['ambiguousSlotRows']+=len(hits)>1
        db.execute('insert into slotCheck values(?,?,?,?,?,?,?,?,?)',(s,k,pid,obj,sid,o,at,val,compact(hits)))
    counts.update(resolvedSlotIDs=sum(kinds.get(k)=='AttachmentSlot' for k in slots),compiledSlotIDs=len(slots),
                  compiledSlotRows=sum(slots.values()),compiledLootRows=sum(loot.values()),resolvedLootRows=sum(loot.values())-loot['absent'],
                  unknownLootIDs=len(misses),samePackageSlotIDs=len(matched))
    db.commit()
    slotReport=[dict(key=str(k),name=names.get(k),kind=kinds.get(k),entitySlotName=records.get(k,('',{}))[1].get('entitySlotName'),
                     uses=v,samePackage=matched[k]) for k,v in slots.most_common()]
    return dict(counts=counts,cache=info['file'],sha256=info['sha'],attachmentSlots=slotReport,
                missingLoot={str(k):v for k,v in misses.items()},lootKinds=loot,roles=roles,
                classes=Counter(kinds[k] for k in keys))

def analyze():
    with closing(sqlite3.connect(DB)) as db,closing(open_readonly(DEST/'components.sqlite')) as c:
        db.row_factory=sqlite3.Row
        db.execute("""create table if not exists slotCheck(s integer,k integer,pid integer,obj integer,sid integer,ordinal integer,at integer,entitySlotName text,hits text)""")
        pins=dict(db.execute('select * from metadata'))
        report=dict(version=VERSION,generation=pins['generation'],schemaSha256=pins['schema'],catalogs={},
           limits='Catalog totals describe the EP1 cache alone. Separate base cache totals may overlap. Authored possibilities and explicit condition links do not establish live selection. Unassigned flat directories remain available separately.')
        for s,cat,edition in db.execute('select s,cat,edition from source order by s').fetchall():
            item=report['catalogs'].setdefault(cat,dict(snapshot=pins[cat],editions={}))
            v=study(db,c,s,cat,edition)
            item['editions'][edition]=v
            if edition=='ep1':item['counts']=v['counts']
            print(cat,edition,v['counts'],flush=True)
        db.executescript('create index if not exists byActor on route(s,actor);create index if not exists byItem on route(s,item);create index if not exists bySlot on route(s,slot);')
        require(db.execute('pragma quick_check').fetchone()[0]=='ok','SQLite integrity')
        REPORT.write_text(json.dumps(report,indent=2)+'\n','utf8')

if __name__=='__main__' and (len(sys.argv)==1 or '--analyze' in sys.argv):
    analyze()

def bundle(db,s,cat,edition):
    # A separate local bundle per cache keeps the browser working set to one edition.
    records=[]
    vals={}
    defs={}
    keep=set()
    selected=set()
    needed=set()
    classes={}
    names=[]
    for k,kind,name,at,group in db.execute('select k,kind,name,at,family from definition where s=?',(s,)):
        defs[k]=[k,name,kind,at,group]
        if group:selected.add(k)
    indexed=defaultdict(set)
    for src,field,dst in db.execute("""select src,field,dst from reference where s=? and field in
            ('equipCondition','unequipCondition','unlockPrereqRecord','playerPrereqID','prereqID','equipPrereqs','prereqs','condition','conditions','prereq','prereqRecord','visibilityPrereq')""",(s,)):
        indexed[src].add(dst)
    frontier=set(selected)
    while frontier:
        new={dst for k in frontier for dst in indexed.get(k,()) if dst in defs}-selected
        selected.update(new)
        frontier=new
    compiled=[]
    for k,role,sid,o,ch,pid,obj,provider,at,field,param in db.execute("""select k,role,sid,ordinal,chunk,pid,obj,provider,at,field,param
           from compiled where cat=? order by sid,ordinal,chunk,at""",(cat,)):
        if k and k in defs:selected.add(k)
        compiled.append([k,role,sid,o,ch,pid,obj,provider,at,field,param])
    checks={f'{sid}/{o}/{pid}/{at}':json.loads(hits) for sid,o,pid,at,hits in db.execute('select sid,ordinal,pid,at,hits from slotCheck where s=?',(s,))}
    groups=[t for t, in db.execute('select kind from pool where s=? order by g',(s,))]
    for k,blob in db.execute('select k,fields from definition where s=?',(s,)):
        if k not in selected:continue
        a=[]
        for field,f,at,g,i in json.loads(blob):
            if field not in classes:
                classes[field]=len(names)
                names.append(field)
            valueID=g*1000000+i
            a.extend([classes[field],valueID,at])
            keep.add(valueID)
        records.append([*defs[k],a])
    for g,i,at,size,v in db.execute('select g,i,at,size,v from datum where s=?',(s,)):
        code=g*1000000+i
        if code not in keep:continue
        value=json.loads(v)
        if groups[g]=='TweakDBID':needed.add(int(value))
        if groups[g]=='array:TweakDBID':needed.update(int(x) for x in value)
        vals[code]=[at,size,value]
    routes=[list(r) for r in db.execute('select * from route where s=? order by actor,field,grpIndex,poolIndex,choiceIndex',(s,))]
    other=[defs[k][:4] for k in sorted(needed-selected) if k in defs]
    queries={k:json.loads(v) for k,v in db.execute('select k,targets from query where s=?',(s,)) if k in selected}
    payload=dict(queries=queries,records=records,names=names,groups=groups,values=vals,other=other,compiled=compiled,checks=checks,routes=routes,cat=cat,edition=edition)
    for k in sorted({v for ids in queries.values() for v in ids}-selected-needed):
        if k in defs:other.append(defs[k][:4])
    compressed=gzip.compress(compact(payload).encode(),compresslevel=2,mtime=0)
    dest=TARGET.with_name('EquipmentSelection-'+cat+'-'+edition+'.js')
    dest.write_text('window.unpackEquipment("'+base64.b64encode(compressed).decode()+'");','ascii')
    print(dest.name,len(records),len(compressed),flush=True)

def bundles():
    with closing(open_readonly(DB)) as db:
        for s,cat,edition in db.execute('select s,cat,edition from source order by s desc'):
            bundle(db,s,cat,edition)

def render():
    report=json.loads(REPORT.read_text('utf8'))
    html=Path(__file__).with_suffix('.html').read_text('utf8')
    TARGET.write_text(html.replace('/*HUD*/',stylesheet()).replace('/*REPORT*/',compact(report).replace('<','\\u003c')),'utf8')

if __name__=='__main__':
    if len(sys.argv)==1 or '--bundles' in sys.argv:bundles()
    if len(sys.argv)==1 or '--render' in sys.argv:render()
