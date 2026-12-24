"""Reverse lookup for stock TweakDB resource gaps with static evidence in all four caches."""
from collections import Counter,defaultdict,deque
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing, ExitStack
from hashlib import sha256
from pathlib import Path
import json, sqlite3, struct, sys, zlib
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME, open_readonly, current, exclusive
from tools.index_packages import inputs,verified,first_block,package_slots,payload,stamp,ROOTS,DEST
from tools.impact_components import require
from tools.selection_equipment import DB as SOURCE, twid, compact
from tools.p4_records import TARGET as RECORDS

SCAN=DEST/'p4-consumers-scan.sqlite'
REPORT=ROOT/'planning/p4-consumers.json'
GAPS=ROOT/'planning/p4-gaps.json'
SCAN_VERSION='p4-consumer-archive-1'


def archive_fields(job):
    folder,shard,rows=job
    found=[]
    stats=Counter()
    with (folder/f'{shard}.bin').open('rb') as raw:
        def unpack(pos,length):
            raw.seek(pos)
            return zlib.decompress(raw.read(length))
        for key,start,size in rows:
            objects=json.loads(unpack(start,size))[0]
            stats['layouts']+=1
            cache={}
            for n,o in enumerate(objects):
                if not o[7]:
                    continue
                if len(o)>16 and o[16]:
                    pages=[(p,m,None) for _,_,p,m in o[16]]
                else:
                    pages=[o[8:11]]
                for p,m,i in pages:
                    if p not in cache:
                        buf=unpack(p,m)
                        cache[p]=json.loads(buf) if b'"TweakDBID"' in buf else None
                    page=cache[p]
                    if page:
                        for field,kind,offset,width,mode,value,_ in (page if i is None else page[i]):
                            if kind!='TweakDBID':
                                continue
                            if mode!='scalar' or width!=8:
                                stats['opaque']+=1
                                continue
                            stats['typed']+=1
                            if int(value):
                                stats['nonzero']+=1
                                found.append((key,n,o[0],field,offset,value,int(value)&((1<<40)-1)))
    return stats,found


def packages(out,baseline):
    snaps,sources,rows=inputs()
    require(snaps==baseline,'Stale package stock')
    seen=set()
    counts=Counter()
    grouped=defaultdict(list)
    for r in rows:
        grouped[r['catalog'],r['sid']].append(r)
    with closing(open_readonly(DEST/'packages.sqlite')) as pk:
        for group,providers in grouped.items():
            path,src=sources[group]
            if all(r['result'] in seen for r in providers):
                continue
            arc=verified(path,src['header'],src['idx'],src['total'],tuple(json.loads(src['stamp'])))
            with path.open('rb') as f:
                for r in providers:
                    if r['result'] in seen:
                        continue
                    seen.add(r['result'])
                    slots=None
                    for pid,chunk,digest,blob in pk.execute('SELECT id,chunk,sha,payload FROM packages WHERE result=?',(r['result'],)):
                        counts['packages']+=1
                        buf=zlib.decompress(blob)
                        if b'"TweakDBID"' not in buf:
                            continue
                        data=json.loads(buf)
                        refs=[x for x in data['descriptors'] if x[2]=='TweakDBID']
                        if not refs:
                            continue
                        if slots is None:
                            block=first_block(f,arc,r)
                            require(sha256(block).hexdigest()==r['sha'],'Stale archive')
                            slots={x['chunk']:x for x in package_slots(block)}
                        raw=payload(f,arc,r,slots[chunk])
                        require(sha256(raw).hexdigest()==digest,'Changed package')
                        for obj,field,_,at,width in refs:
                            if width!=8:
                                counts['opaque']+=1
                                continue
                            counts['typed']+=1
                            value=struct.unpack_from('<Q',raw,at)[0]
                            if value:
                                counts['nonzero']+=1
                                out.execute('INSERT INTO compiled VALUES(?,?,?,?,?,?,?)',
                                            (pid,obj,data['objects'][obj]['type'],field,at,str(value),value&((1<<40)-1)))
            require(stamp(path)==json.loads(src['stamp']),'Changed archive')
        require(pk.execute('SELECT count(*) FROM packages').fetchone()[0]==counts['packages'],'Package census')
        out.executemany('INSERT INTO packageHost VALUES(?,?,?,?,?,?,?,?,?)',
            pk.execute('''SELECT catalog,sid,ordinal,k,chunk,id,appearance,buffer,p.sha FROM owners
                          JOIN packages p USING(result) WHERE p.id IN (SELECT id FROM packages)'''))
    return counts


def scan():
    state=json.loads((DEST/'current.json').read_text('utf8'))
    folder=DEST/state['generation']
    snaps={cat:state['catalogs'][cat]['snapshot'] for cat in ROOTS}
    stage=DEST/(uuid4().hex+'.consumers.stage.sqlite')
    with closing(sqlite3.connect(stage)) as out,closing(open_readonly(folder/'index.sqlite')) as idx:
        out.executescript("""
          CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
          CREATE TABLE typed(sha TEXT,chunk INTEGER,kind TEXT,field TEXT,at INTEGER,raw TEXT,k INTEGER);
          CREATE TABLE compiled(pid INTEGER,obj INTEGER,kind TEXT,field TEXT,at INTEGER,raw TEXT,k INTEGER);
          CREATE TABLE packageHost(cat TEXT,sid INTEGER,ordinal INTEGER,depot TEXT,chunk INTEGER,
                                  pid INTEGER,appearance TEXT,buffer INTEGER,sha TEXT);
          CREATE TABLE host(cat TEXT,sid INTEGER,ordinal INTEGER,depot TEXT,sha TEXT);
        """)
        tasks=defaultdict(list)
        for shard,k,start,size in idx.execute('SELECT shard,sha,meta,length FROM records ORDER BY shard,meta'):
            tasks[shard].append((k,start,size))
        counts=Counter()
        with ProcessPoolExecutor(max_workers=4) as pool:
            for n,(part,rows) in enumerate(pool.map(archive_fields,[(folder,*t) for t in tasks.items()]),1):
                counts.update(part)
                out.executemany('INSERT INTO typed VALUES(?,?,?,?,?,?,?)',rows)
                if n%100==0:
                    print(n,len(tasks),counts,flush=True)
        require(counts['layouts']==idx.execute('SELECT count(*) FROM records').fetchone()[0],'Layout census')
        print('All first blocks',counts,flush=True)
        needed={r[0] for r in out.execute('SELECT DISTINCT sha FROM typed')}
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat))) as stock:
                out.executemany('INSERT INTO host VALUES(?,?,?,?,?)',
                    ((cat,*r) for r in stock.execute('SELECT sid,ordinal,k,sha FROM inspections') if r[3] in needed))
        compiled=packages(out,snaps)
        print('All compiled packages',compiled,flush=True)
        out.executemany('INSERT INTO metadata VALUES(?,?)',dict(version=SCAN_VERSION,**snaps,
              generation=folder.name,counts=compact(counts),compiled=compact(compiled)).items())
        out.executescript("""
           CREATE INDEX typedKey ON typed(k);
           CREATE INDEX compiledKey ON compiled(k);
           CREATE INDEX byHash ON host(sha,cat);
           CREATE INDEX byPackage ON packageHost(pid,cat);
        """)
        require(out.execute('pragma quick_check').fetchone()[0]=='ok','Archive integrity check')
        out.commit()
    stage.replace(SCAN)


if __name__=='__main__' and '--scan' in sys.argv:
    with exclusive(DEST,'p4-consumers'):
        scan()
    sys.exit()

from edgedb.p4_consumers import DB, VERSION, _row, inspect, search
from edgedb.structures import frame
from tools.selection_equipment import extend

DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE source(s INTEGER PRIMARY KEY,cat TEXT,edition TEXT,sha TEXT,counts TEXT,UNIQUE(cat,edition));
CREATE TABLE asset(s INTEGER,key TEXT,name TEXT,label TEXT,uses INTEGER,owners INTEGER,roots INTEGER,
    queries INTEGER,scripts INTEGER,archives INTEGER,state TEXT,consumers INTEGER,characters INTEGER,
    selectors INTEGER,signals INTEGER,terms TEXT,data TEXT,PRIMARY KEY(s,key)) WITHOUT ROWID;
CREATE TABLE step(s INTEGER,edge INTEGER,src INTEGER,dst INTEGER,data TEXT,PRIMARY KEY(s,edge)) WITHOUT ROWID;
CREATE TABLE consumer(s INTEGER,key TEXT,id INTEGER,name TEXT,kind TEXT,role TEXT,depth INTEGER,
    path TEXT,evidence TEXT,rank INTEGER,PRIMARY KEY(s,key,id)) WITHOUT ROWID;
CREATE INDEX byOwner ON consumer(s,id,key);
CREATE INDEX byDepth ON consumer(s,key,rank,depth,name,id);
CREATE INDEX incoming ON step(s,dst);
"""
# Only allow actual selector chains. Comparison fields and generic references stay outside.
SELECT_FIELDS={
    'WeaponItem':('fxPackage','fxPackageQuickMelee'),'WeaponFxPackage':('vfx_impact_flesh',),
    'Character':('genders','primaryEquipment','secondaryEquipment','defaultEquipment','items'),
    'NPCEquipmentGroup':('equipmentItems',),'NPCEquipmentItem':('item',),'NPCEquipmentItemsPoolEntry':('items',),
    'NPCEquipmentItemPool':('pool',),'InventoryItem':('item',),
    'Vendor':('itemStock',),'VendorItem':('item',),'LootItem':('itemID',),'LootTable':('lootItems',),
    'AdvertisementGroup':('advertisements',),'DeviceUIDefinition':('computerScreenType',),
    'DynamicVehicleData':('vehicleRecord',),'PreventionVehiclePoolData':('vehicleRecord',),
    'PreventionHeatData':('vehicleRecordPool','questVehicleRecordPool','avRecord'),
    'AIAction':('subActions','startupSubActions','loopSubActions','recoverySubActions'),
    'AISubActionForceEquip':('itemID',),'BuildEquipment':('equipment',),'CraftingResult':('item',),
    'ItemRecipe':('craftingResult',),'Craftable':('craftableItem',),
    'ProgressionBuild':('startingItems','startingEquipment','craftBook')}


def shortest(initial,graph,selection=False):
    """Use the first shortest route for each starting record. A record is visited once."""
    paths=dict(initial)
    queue=deque(sorted(paths))
    while queue:
        dst=queue.popleft()
        for src,index,is_selector in graph.get(dst,()):
            if src in paths or (selection and not is_selector):
                continue
            paths[src]=[index,*paths[dst]]
            queue.append(src)
    return paths


def schema_edges(c,s,owners,defs,out):
    graph=defaultdict(list)
    pending=deque(sorted(owners))
    expanded=set(pending)
    records=[]
    while pending:
        dst=pending.popleft()
        for src,field,idx in c.execute('''SELECT src,field,idx FROM reference INDEXED BY inbound
                WHERE s=? AND dst=? ORDER BY src,field,idx''',(s,dst)):
            selector=field in SELECT_FIELDS.get(defs[src][0],())
            graph[dst].append((src,len(records),selector))
            records.append((src,field,idx,dst,selector))
            if src not in expanded:
                pending.append(src)
                expanded.add(src)
    by_src=defaultdict(list)
    for n,record in enumerate(records):
        by_src[record[0]].append((n,record))
    steps=[]
    for src,items in by_src.items():
        raw=c.execute('SELECT fields FROM definition WHERE s=? AND k=?',(s,src)).fetchone()[0]
        fields={r[0]:r[1:] for r in json.loads(raw)}
        cache={}
        for n,(_,field,idx,dst,selector) in items:
            flat,at,g,i=fields[field]
            if field not in cache:
                offset,val=c.execute('SELECT at,v FROM datum WHERE s=? AND g=? AND i=?',(s,g,i)).fetchone()
                cache[field]=offset,json.loads(val)
            offset,val=cache[field]
            value=val if idx is None else val[idx]
            require(str(dst)==value and extend(src,('.'+field).encode())==flat,'Invalid reference source')
            step={'role':'Selection' if selector else 'Reference','from':defs[src][1],'id':str(src),'field':field,
                  'idx':idx,'to':str(dst),'target':defs[dst][1],'kind':defs[dst][0],'flat':str(flat),'at':at,
                  'valueAt':offset,'value':value,'pool':g,'entry':i}
            steps.append((s,n,src,dst,compact(step)))
    out.executemany('INSERT INTO step VALUES(?,?,?,?,?)',steps)
    return graph,len(records),expanded


def sample(db,sql,args):
    rows=db.execute(sql,args)
    first=rows.fetchone()
    if not first:
        return dict(count=0)
    return dict(count=1+sum(1 for _ in rows),example=dict(first))


def anchor(k,cat,s,rec,sc,scan,stock,archive_cache):
    membership=sample(rec,'''SELECT cast(k as text) id,name,at,idx FROM membership INDEXED BY bymember
                        WHERE s=? AND dst=? ORDER BY k,idx''',(s,k))
    literal=sample(sc,'''SELECT l.src,l.at,l.name literal,l.outerSite,x.name,x.owner,x.signature
                   FROM literal l JOIN symbol x ON x.cat=l.cat AND x.id=l.src
                   WHERE l.cat=? AND l.kind='tweak' AND l.key=? ORDER BY l.at''',(cat,str(k)))
    if (cat,k) not in archive_cache:
        rows={}
        for part,sql in [('typed',"""SELECT h.depot,h.sid,h.ordinal,t.sha,t.chunk,t.kind,t.field,t.at,t.raw
            FROM typed t INDEXED BY typedKey CROSS JOIN host h INDEXED BY byHash USING(sha)
            WHERE t.k=? AND h.cat=? AND t.raw=cast(t.k AS text)"""),
           ('compiled',"""SELECT h.depot,h.sid,h.ordinal,h.chunk,h.sha,h.buffer,t.pid,t.obj,t.kind,t.field,t.at,t.raw
            FROM compiled t INDEXED BY compiledKey CROSS JOIN packageHost h INDEXED BY byPackage USING(pid)
            WHERE t.k=? AND h.cat=? AND t.raw=cast(t.k AS text)""")]:
            n=scan.execute('SELECT count(*) FROM ('+sql+')',(k,cat)).fetchone()[0]
            item=dict(count=n)
            if n:
                row=dict(scan.execute(sql+' ORDER BY sid,ordinal,chunk,at LIMIT 1',(k,cat)).fetchone())
                names=stock.execute('SELECT DISTINCT name FROM names WHERE k=? ORDER BY name',(row['depot'],)).fetchall()
                row['sourceName']=names[0][0] if len(names)==1 else None
                item['example']=row
            rows[part]=item
        archive_cache[cat,k]=rows
    return dict(query=membership,script=literal,**archive_cache[cat,k])


def headers(stock,folder,idx,key):
    result=[]
    for sid,ord,source,pos,sha in stock.execute("""SELECT e.sid,e.ordinal,e.src,e.pos,i.sha
        FROM edges e INDEXED BY by_target JOIN inspections i ON i.sid=e.sid AND i.ordinal=e.ordinal
        WHERE e.dst=? AND e.label='h' ORDER BY e.sid,e.ordinal,e.pos""",(key,)):
        rec=idx.execute('SELECT * FROM records WHERE sha=?',(sha,)).fetchone()
        fields=[]
        for slot,chunk,path,at,kind in frame(folder/(str(rec['shard'])+'.bin'),rec['refs'],rec['meta']-rec['refs']):
            if slot==pos:
                fields.append(dict(chunk=chunk,field=path,at=at,kind=kind))
        source_name=stock.execute('SELECT min(name) FROM names WHERE k=?',(source,)).fetchone()[0]
        result.append(dict(sid=sid,ordinal=ord,src=source,name=source_name,pos=pos,root=rec['root'],fields=fields))
    return result


def overlaps(cat,pins,keys):
    result={}
    for file,field,label in [('artifacts/world-resolution.json','rows','World placements, meshes and animation'),
        ('planning/p4-materials.json','missing','Material parents'),('planning/p4-pilot.json','absent','Pilot dependencies')]:
        doc=json.loads((ROOT/file).read_text('utf8'))
        data=doc['catalogs'][cat]
        require(data['snapshot']==pins[cat] and doc['generation']==pins['generation'],'Prior evidence mismatch')
        ids={r['key'] for r in data[field]}
        result[label]=dict(population=len(ids),overlap=sorted(keys&ids))
    return result


def summarize(use,c,rec,s,depot):
    source=c.execute('''SELECT p.kind,d.at,d.v FROM pool p JOIN datum d USING(s,g)
                        WHERE p.s=? AND p.g=? AND d.i=?''',(s,use['pool'],use['entry'])).fetchone()
    value=json.loads(source[2])
    if use['index'] is not None:
        value=value[use['index']]
    require(source[0] in ('raRef:CResource','array:raRef:CResource') and 'depot:'+value==depot,
            'Asset field no longer matches the record')
    owner,field,pos,g,i,method=rec.execute(
        'SELECT src,field,at,g,i,method FROM directory WHERE s=? AND k=?',(s,int(use['flat']))).fetchone()
    require((pos,g,i)==(use['at'],use['pool'],use['entry']) and method in (0,2)
            and (str(owner) if owner else None)==use['id'],'Uncertain asset ownership')
    return dict(use,valueAt=source[1],type=source[0],key=depot)


def archive_counts(evidence):
    return evidence['typed']['count']+evidence['compiled']['count']


def gap_row(asset,s,cat,defs,out,context,c,rec,stock,sc,idx,folder,scan,archive_cache):
    graph,anchors,edge=context
    key=asset['key']
    require(not stock.execute('SELECT 1 FROM providers WHERE k=?',(key,)).fetchone(),'Found provider')
    uses=[]
    initial={}
    for i,u in enumerate(asset['uses']):
        use=summarize(u,c,rec,s,key)
        uses.append(use)
        label=use['label']
        if use['id'] is None:
            prefix=label.rpartition('.')[0]
            maybe=twid(prefix)
            require(maybe not in defs,'Unexpected orphan owner')
            proposal=anchor(maybe,cat,s,rec,sc,scan,stock,archive_cache)
            if sum(t['count'] for t in proposal.values()):
                use['prefixHit']=dict(prefix=prefix,id=str(maybe),evidence=proposal)
            continue
        owner=int(use['id'])
        require(defs[owner][0]==use['ownerKind'],'Mismatched owner class')
        final={'role':'Missing resource','from':defs[owner][1],'id':use['id'],'field':use['field'],
               'idx':use['index'],'to':None,'target':None,'kind':use['type'],'flat':use['flat'],
               'value':key,'at':use['at'],'valueAt':use['valueAt'],'pool':use['pool'],'entry':use['entry']}
        n=edge()
        out.execute('INSERT INTO step VALUES(?,?,?,?,?)',(s,n,owner,None,compact(final)))
        initial.setdefault(owner,[n])
    direct=headers(stock,folder,idx,key)
    dependencies=[dict(r) for r in stock.execute("""SELECT sid,ordinal,src,pos FROM edges INDEXED BY by_target
                   WHERE dst=? AND label IS NULL ORDER BY sid,ordinal,pos""",(key,))]
    require(len(direct)+len(dependencies)==len(asset['headerUses']),'Archive usage changed')
    require(Counter((r['sid'],r['ordinal'],r['src']) for r in direct)==
            Counter((r['sid'],r['ordinal'],r['src']) for r in dependencies),'Unpaired dependency')
    selected=shortest(initial,graph,True)
    all_paths=shortest(initial,graph)
    rows=[]
    totals=Counter()
    for k,default in all_paths.items():
        path=selected.get(k,default)
        kind,name=defs[k]
        role='owner' if k in initial else 'selection' if k in selected else 'reference'
        ev=anchors[k]
        totals['queries']+=ev['query']['count']
        totals['scripts']+=ev['script']['count']
        totals['archives']+=archive_counts(ev)
        if k in initial:
            totals['directArchive']+=archive_counts(ev)
        if role=='selection':
            totals['selectors']+=1
            totals['characters']+=int(kind=='Character')
        rank={'owner':0,'selection':1,'reference':3}[role]+int(role=='selection' and kind!='Character')
        rows.append((s,key,k,name,kind,role,len(path)-1,compact(path),compact(ev),rank))
    out.executemany('INSERT INTO consumer VALUES(?,?,?,?,?,?,?,?,?,?)',rows)
    state=('selection' if totals['selectors'] else 'archive' if totals['archives'] or direct else
           'reference' if len(rows)>len(initial) else 'owner' if initial else 'orphan')
    signals=totals['queries']+totals['scripts']+totals['archives']+len(direct)
    terms=' '.join(filter(None,[key,state,asset['name'],*asset['proposals'],*[u['label'] for u in uses],
                                *[u['ownerKind'] for u in uses],*[r[3] for r in rows]]))
    details=dict(uses=uses,archiveUses=direct,dependencyRows=dependencies,proposals=asset['proposals'],providers=asset['providers'],
                 directArchive=totals['directArchive'],scriptUses=asset['scriptUses'])
    roots=totals['selectors']
    out.execute('INSERT INTO asset VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(
        s,key,asset['name'],uses[0]['label'],len(uses),len(initial),roots,totals['queries'],totals['scripts'],
        totals['archives']+len(direct),state,len(rows),totals['characters'],totals['selectors'],signals,
        terms,compact(details)))
    return Counter(resourceIDs=1,resourceUses=len(uses),withOwner=int(bool(initial)),withRoot=int(bool(roots)),
                   unowned=int(not initial),roots=roots,withQuery=int(bool(totals['queries'])),
                   withScript=int(bool(totals['scripts'])),withArchive=int(bool(totals['archives'] or direct)),
                   directImports=len(direct),dependencyRows=len(dependencies),withDirectArchive=int(bool(totals['directArchive'])),
                   withoutSignal=int(signals==0 and not roots),consumers=len(rows),characters=totals['characters'],
                   orphanFields=sum(u['id'] is None for u in uses),orphanHits=sum('prefixHit' in u for u in uses))


def examples(out,s):
    result=[]
    groups=[
        ('Weapon equipment','c.kind="Character" AND c.role="selection" AND a.terms LIKE "%vfx_hitscan_trail_ricochet%"'),
        ('Loading screen','c.kind="InitLoadingScreen" AND c.role="owner" AND a.direct>0'),
        ('Advertisement','c.kind="Advertisement" AND c.role="owner" AND a.direct>0'),
        ('Photo mode','c.kind="PhotoModeBackground" AND c.role="owner"'),
        ('Character spawn','c.kind="Character" AND c.role="owner" AND a.direct>0'),
        ('Vehicle choice','c.kind="DynamicVehicleData" AND c.role="selection"'),
        ('Website layout','c.kind="Website" AND c.role="owner"'),
        ('Chimera weakspot','c.kind="Weakspot" AND c.name LIKE "%Chimera%Front_01" AND c.role="owner"')]
    for label,where in groups:
        row=out.execute('''SELECT c.id,c.name,c.kind,c.role,c.depth,c.path,c.evidence,c.key,a.data
            FROM consumer c JOIN (SELECT *,json_extract(data,'$.directArchive') direct FROM asset WHERE s=?) a
            ON a.key=c.key AND a.s=c.s WHERE c.s=? AND '''+where+
            " ORDER BY c.name LIKE 'TEST.%',c.depth,c.name,c.id,c.key LIMIT 1",(s,s)).fetchone()
        if row is None:
            continue
        entry=_row(out,s,row)
        detail=json.loads(entry.pop('data'))
        last=entry['steps'][-1]
        text=f"{entry['name']} reaches {last['from']}.{last['field']} through {entry['depth']} stored record links."
        if entry['role']=='owner':
            text=f"{entry['name']}.{last['field']} stores this unprovided resource ID."
        if archive_counts(entry['evidence']):
            hit=next(entry['evidence'][t]['example'] for t in ('typed','compiled') if entry['evidence'][t]['count'])
            text+=f" A {hit['kind']} field identifies the record at byte {hit['at']:,}."
        if detail['archiveUses']:
            n=len(detail['archiveUses'])
            text+=f" The same ID appears in {n} direct archive import{'s' if n!=1 else ''}."
        if detail['proposals']:
            text+=' A proposed spelling reproduces the ID. Neither stock catalog provides the asset.'
        result.append(dict(title=label,summary=text,item={k:entry[k] for k in ('id','kind','name')},
                           key=entry['key'],steps=entry['steps'],evidence=entry['evidence'],
                           archiveUses=detail['archiveUses'],proposals=detail['proposals']))
    return result


def process(out,s,cat,edition,sha,cache,pins,c,rec,stock,sc,idx,folder,scan,archive_cache):
    assets=cache['assets']
    require(cache['sha']==sha,'Stale gap report')
    defs={k:(kind,n) for k,kind,n in c.execute('SELECT k,kind,name FROM definition WHERE s=?',(s,))}
    origins={int(u['id']) for a in assets for u in a['uses'] if u['id']}
    graph,n,keys=schema_edges(c,s,origins,defs,out)
    print(cat,edition,len(keys),'records',n,'links',flush=True)
    anchors={k:anchor(k,cat,s,rec,sc,scan,stock,archive_cache) for k in sorted(keys)}
    context=graph,anchors,iter(range(n,n+100000)).__next__
    counts=Counter()
    for asset in assets:
        counts.update(gap_row(asset,s,cat,defs,out,context,c,rec,stock,sc,idx,folder,scan,archive_cache))
    phase3=overlaps(cat,pins,{a['key'] for a in assets})
    counts.update(owners=len(origins),records=len(keys),schemaLinks=n,
                  overlap=sum(len(t['overlap']) for t in phase3.values()),
                  distinctCharacters=out.execute("""SELECT count(distinct id) FROM consumer
                            WHERE s=? AND kind='Character' AND role='selection'""",(s,)).fetchone()[0])
    require(counts['resourceUses']==cache['counts']['resourceUses'] and counts['resourceIDs']==cache['counts']['resourceIDs']
            and counts['withOwner']==cache['counts']['resourceKeysWithOwner'],'Missing IDs changed')
    demos=examples(out,s)
    require(len(demos)>=4,'Incomplete examples')
    out.execute('INSERT INTO source VALUES(?,?,?,?,?)',(s,cat,edition,sha,compact(counts)))
    print(cat,edition,dict(counts),flush=True)
    return dict(sha=sha,counts=counts,summary=f"{counts['resourceUses']:,} stored fields lead to {counts['resourceIDs']:,} missing assets. {counts['withRoot']:,} have incoming selection paths. {counts['unowned']:,} occur only on flats without a current record.",
                examples=demos,phase3=phase3,findings=[
                    dict(title='Selection paths',detail=f"{counts['distinctCharacters']:,} distinct character records reach missing resources through the selected fields. Inventory choices and attack options require additional runtime context."),
                    dict(title='Archive evidence',detail=f"{counts['withDirectArchive']:,} IDs have direct owners referenced in typed archive fields. {counts['directImports']:,} archive imports refer to missing resource IDs themselves."),
                    dict(title='Earlier exceptions',detail=f"{counts['overlap']:,} exact depot matches against the earlier world, material parent and pilot exception lists. Record IDs and resource IDs remain separate."),
                    dict(title='Orphan fields',detail=f"{counts['orphanFields']:,} occurrences have no current record. {counts['orphanHits']:,} have a prefix with additional evidence. No owner was inferred.") ])


def build(out):
    gaps=json.loads(GAPS.read_text('utf8'))
    out.executescript(DDL)
    out.row_factory=sqlite3.Row
    with ExitStack() as stack:
        def read(path):
            obj=stack.enter_context(closing(open_readonly(path)))
            obj.execute('pragma cache_size=-85000')
            return obj
        c,rec,sc,scan=map(read,(SOURCE,RECORDS,DEST/'p4-scripts.sqlite',SCAN))
        pins=dict(c.execute('SELECT * FROM metadata'))
        for db in (sc,rec,scan):
            other=dict(db.execute('SELECT * FROM metadata'))
            require(all(other[k]==pins[k] for k in ('generation',*ROOTS)),'Mismatched evidence')
        require(gaps['generation']==pins['generation'] and other['version']==SCAN_VERSION,'Stale consumer scan')
        folder=DEST/pins['generation']
        idx=read(folder/'index.sqlite')
        out.executemany('INSERT INTO metadata VALUES(?,?)',
             dict(version=VERSION,generation=folder.name,**{cat:pins[cat] for cat in ROOTS}).items())
        report=dict(version=VERSION,generation=folder.name,catalogs={},
                    scan={k:json.loads(other[k]) for k in ('counts','compiled')},gapSha=sha256(GAPS.read_bytes()).hexdigest())
        for cat,root in ROOTS.items():
            stock=read(current(HOME,cat))
            base=gaps['catalogs'][cat]
            require(base['snapshot']==pins[cat] and current(HOME,cat).stem==cat+'-'+pins[cat],'Stock snapshot changed')
            result=report['catalogs'][cat]=dict(snapshot=pins[cat],editions={})
            archive_cache={}
            for s,edition,file,digest in c.execute('SELECT s,edition,file,sha FROM source WHERE cat=? ORDER BY s',(cat,)):
                require(sha256((root/'r6/cache'/file).read_bytes()).hexdigest()==digest,'Stock cache changed')
                result['editions'][edition]=process(out,s,cat,edition,digest,base['editions'][edition],pins,
                                                    c,rec,stock,sc,idx,folder,scan,archive_cache)
                out.commit()
        require(out.execute('pragma quick_check').fetchone()[0]=='ok','Consumer database integrity')
        return report


def verify_offsets(db,s,cat,edition,digest,steps):
    with closing(open_readonly(SOURCE)) as c:
        filename=c.execute('SELECT file FROM source WHERE s=? AND cat=? AND edition=?',
                           (s,cat,edition)).fetchone()[0]
    data=(ROOTS[cat]/'r6/cache'/filename).read_bytes()
    require(sha256(data).hexdigest()==digest,'Cache fingerprint changed')
    from edgedb.sector_nodes import _vlq
    def check_value(flat,pos,offset,idx,expected):
        require(struct.unpack_from('<Q',data,pos)[0]==int(flat),'Flat position disagreement')
        if idx is not None:
            n,offset=_vlq(data,offset,len(data))
            require(0<=idx<n,'Invalid array member')
            offset+=8*idx
        require(struct.unpack_from('<Q',data,offset)[0]==int(expected),'Raw TweakDB value disagreement')
    for row in steps.values():
        check_value(row['flat'],row['at'],row['valueAt'],row['idx'],row['value'].removeprefix('depot:'))
    for key,raw in db.execute('SELECT key,data FROM asset WHERE s=?',(s,)):
        for u in json.loads(raw)['uses']:
            check_value(u['flat'],u['at'],u['valueAt'],u['index'],key[6:])


def verify():
    report=json.loads(REPORT.read_text('utf8'))
    require(report['gapSha']==sha256(GAPS.read_bytes()).hexdigest(),'Stale input')
    with closing(open_readonly(DB)) as db:
        require(db.execute('pragma quick_check').fetchone()[0]=='ok','Consumer integrity')
        require(db.execute('SELECT count(*) FROM source').fetchone()[0]==4,'Cache count')
        for s,cat,edition,digest,counts in db.execute('SELECT * FROM source'):
            cache=report['catalogs'][cat]['editions'][edition]
            require(digest==cache['sha'] and json.loads(counts)==cache['counts'],'Changed consumer population')
            require(examples(db,s)==cache['examples'],'Changed example')
            found=search(cat,edition,limit=200)
            require(len(found['rows'])==found['total']==cache['counts']['resourceIDs'],'Pagination lost IDs')
            steps={edge:json.loads(raw) for edge,raw in db.execute('SELECT edge,data FROM step WHERE s=?',(s,))}
            verify_offsets(db,s,cat,edition,digest,steps)
            n=0
            for key,k,path in db.execute('SELECT key,id,path FROM consumer WHERE s=?',(s,)):
                ids=json.loads(path)
                k=str(k)
                for i in ids:
                    require(steps[i]['id']==k,'Disconnected path')
                    k=steps[i]['to']
                require(k is None and steps[ids[-1]]['value']==key,'Missing target')
                n+=1
            require(n==cache['counts']['consumers'],'Consumer count')
            for row in found['rows']:
                trace=inspect(cat,edition,row['key'],limit=1)
                require(trace['total']==row['consumers'] and len(trace['uses'])==row['uses'],'Consumer readback')
    print('Verified all consumer traces, source positions and paginated asset details across four caches.')


if __name__=='__main__':
    with exclusive(DEST,'p4-consumers'):
        if '--check' not in sys.argv:
            if not SCAN.exists():
                scan()
            stage=DEST/(uuid4().hex+'.consumers.stage.sqlite')
            with closing(sqlite3.connect(stage)) as out:
                report=build(out)
            stage.replace(DB)
            pending=REPORT.with_suffix('.stage.json')
            pending.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')
            pending.replace(REPORT)
        verify()


