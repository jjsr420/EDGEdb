"""Investigate the remaining stock world IDs. Run from the EDGEdb directory."""
from collections import Counter, defaultdict
from contextlib import closing, ExitStack
from hashlib import sha256
from pathlib import Path, PureWindowsPath
import json
import os
import sys
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.names import iter_names, depot_id
from edgedb.query import Reader
from edgedb.storage import HOME,current,open_readonly
from edgedb.headers import MAX_BLOCK
from edgedb.structures import Objects, bindings
from edgedb.smart import unpack
from edgedb.world import smart_users
from edgedb.sector_nodes import PAGE, INDEX_ROW, ROW, _read_page, _inflate
from edgedb.sector_tails import REFERENCE_ROLES, LAYOUTS, USE
from tools.check_sector_gaps import find_embedded

DRONE='depot:16276890957210087814'
GATES=('walk_down_startup','walk_down_recover')
STOCK=('stock25','stock251')
VERSION='world-resolution-1'
BASE=HOME/'structures'
STAGE=BASE/'resolution-evidence.json'


def require(test,msg):
    if not test:
        raise ValueError(msg)


def read(name):
    return json.loads((ROOT/'planning'/(name+'.json')).read_text('utf8'))


def publish(location,value):
    temp=location.with_suffix('.json.tmp')
    temp.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf8')
    temp.replace(location)


def depot(path):
    return 'depot:'+depot_id(path)


def no_provider(db,key):
    return not db.execute('SELECT 1 FROM providers WHERE k=? LIMIT 1',(key,)).fetchone()


def occurrences(db,key):
    return db.execute("""SELECT src,sid,ordinal,pos,guard FROM edges INDEXED BY by_target
                          WHERE dst=? AND label='h' ORDER BY sid,ordinal,pos""",(key,))


def spellings(db,key):
    out=[]
    for source,sid,ordinal,slot,guard in occurrences(db,key):
        path=json.loads(guard)[0]
        require(depot(path)==key,'Header path ID mismatch')
        out.append(dict(path=path,key=source,sid=sid,ordinal=ordinal,slot=slot))
    return out


def score_animation_sets(folder,idx):
    # Read every animation set's entire object table. Check the entry ownership
    # handles for hits, since a name alone does not imply root set membership.
    out={}
    for sha, in idx.execute("SELECT sha FROM records WHERE root='animAnimSet' ORDER BY shard,meta"):
        obj=Objects(folder,idx,dict(sha=sha))
        out[sha]=[]
        hits={i:r[1] for i,r in enumerate(obj.objects) if r[0]=='animAnimation' and r[1] in GATES}
        if hits:
            entries={t:(path,at) for t,c,path,at in obj.handles if c==0 and path.startswith('animations[')}
            for t,c,path,at in obj.handles:
                if t in hits and c in entries and path=='animation':
                    out[sha].append(dict(name=hits[t],chunk=t,entry=c,entryPath=entries[c][0],
                                         entryOffset=entries[c][1],animationHandle=at))
    return out


def animation_evidence(reader,folder,idx,sets):
    count=0
    pairs=[]
    for key,sid,ordinal,sha in reader.db.execute('SELECT k,sid,ordinal,sha FROM inspections'):
        if sha not in sets:
            continue
        count+=1
        if {e['name'] for e in sets[sha]}!=set(GATES):
            continue
        obj=Objects(folder,idx,dict(sha=sha))
        slots={m[0]:m[1] for m in reader.db.execute("""SELECT pos,dst FROM edges INDEXED BY by_source
              WHERE src=? AND sid=? AND ordinal=? AND label='h'""",(key,sid,ordinal))}
        rigs=[slots[f[-1]] for f in obj.fields(0) if f[0]=='rig' and f[4]=='import']
        pairs.append(dict(key=key,name=reader.name(key),sid=sid,ordinal=ordinal,rigs=rigs,clips=sets[sha]))
    info=read('structures')['catalogs'][reader.info['id']]
    expected=next(d['decoded'] for d in info['classes'] if d['root']=='animAnimSet')
    require(count==expected,'Animation set coverage mismatch')
    return dict(checked=count,gatePairs=pairs)


def prep(manifest):
    folder=BASE/manifest['generation']
    catalogs={}
    all_ids=set()
    path=(Path(os.environ['APPDATA'])/'EDGEkit/User/globalStorage/edgemodders.redcode-cyberpunk'
          /'bridge/0.24.0/WolvenKit.Common.dll')
    with closing(open_readonly(folder/'index.sqlite')) as idx, closing(open_readonly(BASE/'tail-uses.sqlite')) as tails:
        sets=score_animation_sets(folder,idx)
        print('Animation maps',len(sets),flush=True)
        for cat in STOCK:
            with Reader(current(HOME,cat)) as reader:
                snap=reader.info['snapshot']
                require(manifest['catalogs'][cat]['snapshot']==snap,'Stale stock catalog')
                gaps=read('sector-gaps')['catalogs'][cat]
                require(gaps['snapshot']==snap,'Stale placement gaps')
                targets={x['key'] for x in gaps['gaps']}|{DRONE}
                targets.update(k for k, in tails.execute(
                    "SELECT k FROM targets WHERE catalog=? AND providers=0 AND k!='depot:0'",(cat,)))
                embedded,audit=find_embedded(reader,targets)
                all_ids.update(targets)
                animations=animation_evidence(reader,folder,idx,sets)
                catalogs[cat]=dict(snapshot=snap,embedded=embedded,embeddedAudit=audit,
                                    targets=sorted(targets),animations=animations)
                print(cat,audit,animations['checked'],len(animations['gatePairs']),flush=True)
    names=defaultdict(list)
    n=0
    for n,s in enumerate(iter_names(path),1):
        k=depot(s)
        if k in all_ids:
            names[k].append(s)
    publish(STAGE,dict(generation=manifest['generation'],version=VERSION,catalogs=catalogs,
                       dictionaryEntries=n,dictionaryHits=names))
    print('Dictionary',n,len(names),flush=True)


def kit_paths():
    """Derive siblings of observed floor, wall and box paths. Preserve inference status."""
    root=r'test\level_design\ld_kit\meshes'
    for color in 'black blue orange purple green glass grey grey_bright yellow red'.split():
        for suffix in 'ab':
            yield rf'{root}\primitives\box\ld_kit_box_{color}_1x1x1m_{suffix}.mesh'
    for shape in ('floor','wall'):
        for h in range(1,13):
            for w in range(1,13):
                yield rf'{root}\{shape}\ld_kit_{shape}_{h}x{w}m_a.mesh'


def raw_rows(db,cat,sid,ordinal):
    data,raw,n=db.execute("""SELECT d.dataId,d.metadata,b.records FROM sectors s JOIN details d
        ON d.result=s.result JOIN buffers b ON b.id=d.dataId WHERE s.catalog=? AND s.sid=? AND s.ordinal=?""",
        (cat,sid,ordinal)).fetchone()
    meta=json.loads(_inflate(raw,MAX_BLOCK))
    for page,payload in db.execute('SELECT page,content FROM pages WHERE dataId=? ORDER BY page',(data,)):
        block=_read_page(payload,min(PAGE,n-PAGE*page))
        for j,row in enumerate(INDEX_ROW.iter_unpack(block)):
            chunk=meta['chunks'][row[24]]
            yield page*PAGE+j,chunk,meta['types'][str(chunk)],row


def cooked(db,cat,sid,ordinal):
    block=db.execute('SELECT block FROM owners WHERE catalog=? AND sid=? AND ordinal=?',
                     (cat,sid,ordinal)).fetchone()[0]
    fields={role:(label,delta) for role,_,label,delta in REFERENCE_ROLES}
    for c,role,i,first,at,width,raw in db.execute("""SELECT chunk,role,element,start,at,width,payload FROM pages
                                    WHERE block=? ORDER BY start""",(block,)):
        if role not in fields:
            continue
        label,delta=fields[role]
        names=LAYOUTS[role][1]
        for j,values in enumerate(json.loads(zlib.decompress(raw) if raw[:1]==b'x' else raw)):
            target='depot:'+str(values[names.index(label)])
            appearance=str(values[names.index('appearanceHash')]) if 'appearanceHash' in names else None
            yield c,i+j,target,first+j,at+width*j+delta,role,appearance


def example(reader,key,sid,ordinal,group,index,chunk,offset):
    return dict(key=key,name=reader.name(key),sid=sid,ordinal=ordinal,group=group,index=index,chunk=chunk,offset=offset)


def meshes(reader,cat,scan,nodes,tails,users):
    derived={depot(p):p for p in kit_paths()}
    rows={}
    locations=defaultdict(list)
    for key,total,ref in users.execute("""SELECT k,total,id FROM targets
          WHERE providers=0 AND catalog=? AND k!='depot:0' ORDER BY total DESC,k""",(cat,)):
        paths=spellings(reader.db,key)
        embedded=scan['embedded'].get(key,[])
        names={p['path'] for p in paths+embedded}
        require(len(names)<=1 and all(depot(s)==key for s in names),'Ambiguous mesh spelling')
        path=next(iter(names),derived.get(key))
        status='import' if paths else 'embedded' if embedded else 'inferred' if path else 'unknown'
        message=dict(imported='A serialized import names this test mesh.',
                     embedded='Only an embedded resource has the matching path.',
                     inferred='A sibling level-design path reproduces the ID. Its spelling is inferred.',
                     unknown='No verified spelling or matching level-design pattern.')
        rows[key]=dict(kind='mesh',key=key,path=path,uses=total,status=status,
                       evidence=message['imported' if paths else status],embedded=embedded,imports=paths,
                       matches=[],placed=0,appearances=Counter())
        for payload, in users.execute('SELECT payload FROM postings WHERE target=? ORDER BY page',(ref,)):
            for owner,chunk,index,offset,i,code in USE.iter_unpack(zlib.decompress(payload)):
                locations[owner].append((key,chunk,index,offset,i,REFERENCE_ROLES[code][0]))
    for owner,refs in locations.items():
        sid,o,src=users.execute('SELECT sid,ordinal,k FROM owners WHERE catalog=? AND id=?',(cat,owner)).fetchone()
        parts={index:(chunk,i,target,offset,role,appearance)
               for chunk,i,target,index,offset,role,appearance in cooked(tails,cat,sid,o)}
        positions=defaultdict(list)
        for j,c,_,row in raw_rows(nodes,cat,sid,o):
            positions[c,row[30]].append(j)
        for key,c,index,offset,i,role in refs:
            require(parts[index][:5]==(c,i,key,offset,role),'Mesh reverse index mismatch')
            pts=positions[c,i]
            x=rows[key]
            ex=example(reader,src,sid,o,'tails',index,c,offset)
            ex.update(role=role,element=i,placementIndices=pts)
            x['matches'].append(ex)
            x['placed']+=len(pts)
            x['appearances'][parts[index][-1] or 'absent']+=1
    for x in rows.values():
        require(len(x['matches'])==x['uses'],'Incomplete mesh index')
        x['example']=x['matches'][0]
    return list(rows.values())


def copies(reader,key):
    return [dict(sid=s,ordinal=o,digest=d,firstSegment=sha) for s,o,d,sha in reader.db.execute(
       '''SELECT p.sid,p.ordinal,p.digest,i.sha FROM providers p JOIN inspections i ON p.sid=i.sid AND
          p.ordinal=i.ordinal WHERE p.k=?''',(key,))]


def placements(reader,other,cat,nodes,tails):
    gap=read('sector-gaps')['catalogs'][cat]
    rows={x['key']:dict(kind='placement',key=x['key'],path=x['spellings'][0]['path'] if x['spellings'] else None,
                         uses=x['uses'],nodeTypes=Counter(),locations=x['locations'],companions=Counter(),
                         groups=Counter(),imports=x['spellings'],candidates=x['sameFilenameCandidates'])
          for x in gap['gaps']}
    for owner,info in gap['owners'].items():
        s,o,src=info['sid'],info['ordinal'],info['key']
        by_index={(c,i):key for c,i,key,*_ in cooked(tails,cat,s,o)}
        for index,c,typ,record in raw_rows(nodes,cat,s,o):
            if not record[23]:
                continue
            x=rows.get('depot:'+str(record[23]))
            if not x:
                continue
            x['nodeTypes'][typ]+=1
            x['groups'][str(record[31])]+=1
            if 'example' not in x:
                x['example']=example(reader,src,s,o,'nodes',index,c,index*ROW.size+104)
                x['example'].update(nodeType=typ,position=record[:3])
            child=by_index.get((c,record[30]))
            if child:
                x['companions'][child]+=1
    present={}
    for x in rows.values():
        require(x['uses']==sum(x['nodeTypes'].values()),'Placement count mismatch')
        x['otherCopies']=copies(other,x['key'])
        x['contextRecords']=sum(x['companions'].values())
        x['emptySlots']=x['companions']['depot:0']
        x['sectorFamilies']=Counter()
        for loc in x['locations']:
            name=PureWindowsPath(gap['owners'][loc['owner']]['name']).stem
            family='always_loaded' if name.startswith('always_loaded_') else name.split('_')[0]
            x['sectorFamilies'][family]+=loc['count']
        for k in x['companions']:
            if k not in present:
                present[k]=not no_provider(reader.db,k)
        x['contextPresent']=sum(n for k,n in x['companions'].items() if present[k])
        x.update(status='unspelled',evidence='The 64-bit placement value has no matching import spelling.')
        if x['contextRecords']:
            x['evidence']+=f" {x['contextPresent']} of {x['contextRecords']-x['emptySlots']} nonzero cooked slots have providers."
        for a in x['candidates']:
            require(a['path']==x['path'].replace('\\default\\ep1\\','\\default\\') and
                    depot(a['path'])==a['key'],'Unexpected path difference')
            a['copies']=copies(reader,a['key'])
            a['sameData']=any(p['digest'] and p['firstSegment'] and (p['digest'],p['firstSegment'])==
                (q['digest'],q['firstSegment']) for p in a['copies'] for q in x['otherCopies'])
            embedded={json.loads(m[0])[0] for m in reader.db.execute("""SELECT guard FROM edges INDEXED BY by_source
                            WHERE src=? AND label='h' AND dst GLOB 'embedded:*'""",(a['key'],))}
            shared={path for path in embedded if depot(path) in x['companions']}
            for location in x['locations']:
                source=gap['owners'][location['owner']]
                for raw, in reader.db.execute("""SELECT guard FROM edges INDEXED BY by_source
                  WHERE src=? AND label='h' AND sid=? AND ordinal=?""",
                  (source['key'],source['sid'],source['ordinal'])):
                    name=json.loads(raw)[0]
                    if name in embedded:
                        shared.add(name)
            a['sharedResources']=sorted(shared)
            if a['sameData']:
                x.update(status='matching payload',evidence='The base candidate matches the other build’s EP1 archive digest and first segment.')
            elif shared:
                x.update(status='shared resource',evidence='The sector also references a resource embedded in the base candidate.')
            else:
                x.update(status='same filename',evidence='The base candidate shares a filename only.')
    return list(rows.values()),gap['owners']


def all_bindings(reader,key):
    cursor=None
    while True:
        page=bindings(reader,HOME,key,cursor)
        yield from page['matches']
        cursor=page['nextCursor']
        if not cursor:
            return


def drone(reader,cat,scan,folder,idx,smart):
    def obj(key,s,o):
        row=reader.db.execute('SELECT sha FROM inspections WHERE k=? AND sid=? AND ordinal=?',(key,s,o)).fetchone()
        return Objects(folder,idx,dict(sha=row[0]))
    def get_smart(s,o):
        row=smart.execute("""SELECT m.data FROM maps m JOIN owners a ON a.sha=m.sha
                 WHERE a.catalog=? AND a.sid=? AND a.ordinal=?""",(cat,s,o)).fetchone()
        return unpack(row[0])
    hits=list(all_bindings(reader,DRONE))
    authored,=[x for x in hits if not x.get('worldGroup')]
    refs=[x for x in hits if x.get('worldGroup')=='rigs']
    require(len(refs)==6 and len(hits)==7,'Drone reference count changed')
    source,s,o=authored['source'],authored['sid'],authored['ordinal']
    data=obj(source,s,o)
    fields={f[0]:f for f in data.fields(0)}
    require(authored['path']=='bodyTypes[0].animsets[0]' and
            (fields['entryPoints[0].animationName'][5],fields['exitPoints[0].animationName'][5])==GATES,
            'Unexpected authored drone gates')
    rig_slot=fields['bodyTypes[0].rig'][-1]
    rig=reader.db.execute("""SELECT dst FROM edges INDEXED BY by_source WHERE src=? AND sid=?
                    AND ordinal=? AND pos=? AND label='h'""",(source,s,o,rig_slot)).fetchone()[0]
    pair,=[x for x in scan['animations']['gatePairs'] if x['rigs']==[rig]]
    candidate=pair['key']
    coincident=0
    for m in refs:
        table=get_smart(m['sid'],m['ordinal'])
        row=table['rigs'][m['worldEntry']]
        require(row['target']==rig and any(a['target']==DRONE and a['offset']==m['offset']
                       for a in row['animationSets']),'Unexpected compiled rig')
        coincident+=any(a['target']==candidate for a in row['animationSets'])
    nav=defaultdict(list)
    for m in all_bindings(reader,source):
        nav[m['source'],m['sid'],m['ordinal']].append(m)
    positions=defaultdict(list)
    for (key,s,o),items in nav.items():
        nav_file=obj(key,s,o)
        parents=defaultdict(list)
        for t,c,path,at in nav_file.handles:
            if path=='smartObjectDefinition':
                parents[t].append(c)
        for m in items:
            require(parents[m['chunk']],'Missing navigation owner')
            for parent in parents[m['chunk']]:
                require(nav_file.objects[parent][0]=='worldOffMeshSmartObjectUserData','Unexpected navigation owner')
                values={f[0]:f[5] for f in nav_file.fields(parent)}
                pos=tuple(int(values['nodeTransform.Position.'+dim+'.Bits']) for dim in 'xyz')
                positions[pos].append(dict(key=key,sid=s,ordinal=o,chunk=m['chunk'],offset=m['offset'],
                                           owner=parent,connection=values.get('type')))
    used,more=smart_users(reader,HOME,candidate,0,0,50000)
    require(not more,'Unexpected count of compiled animation users')
    maps={(x['source'],x['sid'],x['ordinal']) for x in used if x['worldGroup']=='properties'}
    groups=defaultdict(list)
    for key,s,o in sorted(maps):
        table=get_smart(s,o)
        ids={int(i):v for i,v in table['properties'].items()
             if v.get('sourceAnimset')==candidate[6:] and v.get('animationName') in GATES}
        if not ids:
            continue
        for node in table['smart']:
            matched={i:ids[i] for i in table['patterns'][node['pattern']] if i in ids}
            if {v['animationName'] for v in matched.values()}!=set(GATES):
                continue
            ex=example(reader,key,s,o,'smart',node['index'],node['chunk'],node['offset'])
            ex['properties']=[dict(id=i,gate=v['animationName'],offset=v['sourceAnimsetOffset'],
                                  localClips=v['clipCandidates']) for i,v in sorted(matched.items())]
            require(all(v['localClips'] for v in ex['properties']),'Missing local drone clip')
            groups[tuple(node['positionBits'])].append(ex)
    matches=sorted(positions.keys() & groups.keys())
    counts=dict(animationSetsChecked=scan['animations']['checked'],setsWithBothGates=len(scan['animations']['gatePairs']),
                setsWithBothGatesAndRig=1,rigListsWithBothSets=coincident,navigationSectors=len(nav),
                navigationFields=sum(map(len,nav.values())),navigationOwners=sum(map(len,positions.values())),
                navigationPositions=len(positions),
                compiledPositions=len(groups),compiledNodes=sum(map(len,groups.values())),
                matchedPositions=len(matches),navigationOwnersAtMatchedPositions=sum(len(positions[p]) for p in matches))
    m=refs[0]
    return dict(key=DRONE,path=reader.name(DRONE),kind='animation',uses=len(refs),status='same rig and gates',
                evidence=f"Only {pair['name'].split(chr(92))[-1]} has both gate names and the Wyvern rig. The authored set is absent.",
                example=example(reader,m['source'],m['sid'],m['ordinal'],'rigs',m['worldEntry'],m['chunk'],m['offset']),
                authored=authored,compiled=refs,rig=rig,rigName=reader.name(rig),candidate=pair,
                positions=[dict(bits=p,navigation=positions[p],compiled=groups[p]) for p in sorted(positions.keys() | groups.keys())],
                counts=counts)


def summary(rows):
    return dict(ids=len(rows),uses=sum(x['uses'] for x in rows),statuses=dict(Counter(x['status'] for x in rows)),
                usesByStatus={s:sum(x['uses'] for x in rows if x['status']==s) for s in sorted({x['status'] for x in rows})})


def resolve(cat,stage):
    other=next(k for k in STOCK if k!=cat)
    scan=stage['catalogs'][cat]
    folder=BASE/stage['generation']
    snapshot=scan['snapshot']
    with ExitStack() as stack:
        def connect(path):
            return stack.enter_context(closing(open_readonly(path)))
        reader=stack.enter_context(Reader(current(HOME,cat)))
        alt=stack.enter_context(Reader(current(HOME,other)))
        require(reader.info['snapshot']==snapshot and alt.info['snapshot']==stage['catalogs'][other]['snapshot'],
                'Catalog changed')
        idx=connect(folder/'index.sqlite')
        nodes,tails,users,smart=[connect(BASE/(x+'.sqlite')) for x in ('nodes','tails','tail-uses','smart')]
        for db,table in ((nodes,'info'),(tails,'catalogs'),(users,'catalogs'),(smart,'catalogs')):
            row=db.execute('SELECT * FROM '+table+' WHERE catalog=? AND snapshot=?',(cat,snapshot)).fetchone()
            require(row,'Stale published snapshot')
            if db is nodes:
                receipt=read('sector-nodes')
                require(receipt['catalogs'][cat]==json.loads(row['summary']),'Stale node summary')
                gen=receipt['generation']
            else:
                gen=row['generation'] if 'generation' in row.keys() else json.loads(row['summary'])['generation']
            require(gen==stage['generation'],'Stale supplemental index')
        mesh=meshes(reader,cat,scan,nodes,tails,users)
        placement,owners=placements(reader,alt,cat,nodes,tails)
        anim=drone(reader,cat,scan,folder,idx,smart)
        rows=placement+mesh+[anim]
        require(sorted(x['key'] for x in rows)==scan['targets'],'Unreconciled population')
        for row in rows:
            require(no_provider(reader.db,row['key']),'Stock provider now present')
            require(not row['path'] or depot(row['path'])==row['key'],'Invalid target spelling')
            row['dictionary']=stage['dictionaryHits'].get(row['key'],[])
            row['otherCopies']=copies(alt,row['key'])
            row['providers']=0
        totals=read('sector-targets')['slotCoverage'][cat]
        require(len(mesh)==totals['distinctAbsentNonzero'] and sum(x['uses'] for x in mesh)==totals['absentNonzero'],
                'Incomplete mesh gap coverage')
        examples={status:dict(key=x['key'],path=x['path'],example=x['example'],evidence=x['evidence'])
                  for x in rows for status in [x['status']]}
        counts=dict(placement=summary(placement),mesh=summary(mesh),animation=anim['counts'],
                    meshWithEmbeddedPath=sum(bool(x['embedded']) for x in mesh),
                    meshNamedOrInferredUses=sum(x['uses'] for x in mesh if x['path']),
                    meshWithStoredPaths=sum(x['uses'] for x in mesh if x['status'] in ('embedded','import')),
                    externalWithCookedSlot=sum(x['contextRecords'] for x in placement),
                    emptyCookedSlots=sum(x['emptySlots'] for x in placement),
                    placementIdsByFamily=Counter('+'.join(sorted(x['sectorFamilies'])) for x in placement),
                    placementUsesByFamily=sum((x['sectorFamilies'] for x in placement),Counter()),
                    externalWithPresentCookedTarget=sum(x['contextPresent'] for x in placement),
                    externalWithBaseResource=sum(any(c['sharedResources'] for c in x['candidates']) for x in placement),
                    dictionaryHits=sum(bool(x['dictionary']) for x in rows))
        info=dict(snapshot=snapshot,population=len(rows),counts=counts,examples=examples,
                  embeddedAudit=scan['embeddedAudit'],droneCandidate=anim['candidate'])
        print(cat,json.dumps(counts),flush=True)
        return info,dict(snapshot=snapshot,counts=counts,rows=rows,owners=owners)


def main():
    manifest=read('structures')
    if len(sys.argv)==1:
        prep(manifest)
    elif sys.argv[1:]!=['--reuse-audit']:
        raise SystemExit('Usage: python tools/resolve_world.py [--reuse-audit]')
    stage=json.loads(STAGE.read_text('utf8'))
    require(stage['version']==VERSION and stage['generation']==manifest['generation'],'Stale analysis')
    meta=dict(version=VERSION,generation=stage['generation'],dictionaryEntries=stage['dictionaryEntries'],
        limits='Counts cover unmatched stock IDs. Inferred paths, embedded objects, matching file content, spatial joins and animation candidates do not establish runtime selection or replace providers.')
    small,full={},{}
    for cat in STOCK:
        small[cat],full[cat]=resolve(cat,stage)
    require(read('structures')['generation']==stage['generation'],'Generation changed')
    for cat in STOCK:
        with Reader(current(HOME,cat)) as reader:
            require(reader.info['snapshot']==small[cat]['snapshot'],'Catalog changed during inspection')
    details=ROOT/'artifacts/world-resolution.json'
    publish(details,dict(meta,catalogs=full))
    publish(ROOT/'planning/world-resolution.json',dict(meta,catalogs=small,
                                                       detailsSha256=sha256(details.read_bytes()).hexdigest()))


if __name__=='__main__':
    main()
