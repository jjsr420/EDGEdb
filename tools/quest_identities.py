"""Join every unspelled placement to actual sector, prefab and resource evidence."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from pathlib import Path,PureWindowsPath
from hashlib import sha256
from bisect import bisect_right
import json,sys,zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.query import Reader
from edgedb.structures import Objects
from edgedb.names import depot_id
from edgedb.headers import MAX_BLOCK
from edgedb.sector_nodes import _inflate
from tools.resolve_world import raw_rows,cooked
BASE=HOME/'structures'
KEY='quest-identity-1'
CATS=('stock25','stock251')
CACHE=BASE/'quest-identities.sources.json'
def load(name):
    return json.loads((ROOT/'planning'/(name+'.json')).read_text('utf8'))

def require(cond,msg):
    if not cond: raise ValueError(msg)

def write(path,obj):
    stage=path.with_suffix('.tmp')
    stage.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n','utf8')
    stage.replace(path)

def target_id(value):
    return 'depot:'+str(value)

def scan(job):
    folder,part,mod,keys=job
    stats=Counter()
    by_hash={}
    with closing(open_readonly(folder/'index.sqlite')) as idx:
        sectors=idx.execute("""SELECT sha,shard,meta,length FROM records WHERE root='worldStreamingSector' 
                             AND shard % ?=? ORDER BY shard,meta""",(mod,part))
        previous=None
        f=None
        for sha,shard,at,n in sectors:
            if previous!=shard:
                if f: f.close()
                f=(folder/f'{shard}.bin').open('rb')
                previous=shard
            def raw(p,length, f=f):
                f.seek(p)
                return zlib.decompress(f.read(length))
            objects,_,_,handles=json.loads(raw(at,n))
            used={}
            stats['sectors']+=1
            rows=[]
            for chunk,obj in enumerate(objects):
                if chunk==0 or not obj[7]:continue
                if len(obj)>16 and obj[16]:
                    pages=[(p,n,None) for _,_,p,n in obj[16]]
                else:
                    pages=[obj[8:11]]
                for p,size,i in pages:
                    if p not in used:
                        data=raw(p,size)
                        used[p]=json.loads(data) if b'sourcePrefabHash' in data else None
                    values=used[p]
                    if not values: continue
                    fields=values if i is None else values[i]
                    for path,typ,offset,width,kind,value,_ in fields:
                        if path!='sourcePrefabHash':continue
                        require(typ=='Uint64' and width==8 and kind=='scalar','Unexpected sourcePrefabHash layout')
                        stats['sourcePrefabFields']+=1
                        if value in keys:
                            stats['linkedFields']+=1
                            debug=next((v[5] for v in fields if v[0]=='debugName'),None)
                            rows.append((value,chunk,offset,obj[0],debug))
            if rows:by_hash[sha]=rows
        if f:f.close()
    print(part,dict(stats),flush=True)
    return stats,by_hash

def scan_all():
    manifest=json.loads((BASE/'current.json').read_text('utf8'))
    folder=BASE/manifest['generation']
    with closing(open_readonly(BASE/'nodes.sqlite')) as db:
        keys={str(x+2**63) for x, in db.execute("SELECT DISTINCT target FROM inplace")}
    by_hash={}
    counts=Counter()
    with ProcessPoolExecutor(max_workers=5) as pool:
        for stats,data in pool.map(scan,[(folder,i,5,keys) for i in range(5)]):
            counts.update(stats)
            by_hash.update(data)
    with closing(open_readonly(folder/'index.sqlite')) as idx:
        require(counts['sectors']==idx.execute("SELECT count(*) FROM records WHERE root='worldStreamingSector'").fetchone()[0],'Incomplete census')
    print(counts,len(by_hash))
    write(CACHE,dict(version=KEY,generation=manifest['generation'],counts=counts,rows=by_hash))

if __name__=='__main__' and '--scan' in sys.argv:
    scan_all()

from edgedb.sector_nodes import node_ref_hash
QUEST=BASE/'quest-identities.quests.json'
from tools.index_packages import ROOTS,first_block,verified
from edgedb.sector_nodes import _vlq

def raw_block(reader,key,s,o,sha):
    src=reader.db.execute('SELECT * FROM sources WHERE id=?',(s,)).fetchone()
    row=reader.db.execute('SELECT * FROM providers WHERE sid=? AND ordinal=? AND k=?',(s,o,key)).fetchone()
    path=ROOTS[reader.info['id']]/'archive/pc'/src['name']
    archive=verified(path,src['header'],src['idx'],src['total'],tuple(json.loads(src['stamp'])))
    with path.open('rb') as f:
        data=first_block(f,archive,row)
    require(sha256(data).hexdigest()==sha,'Source changed')
    return data

def recover(block,at,preview):
    n,start=_vlq(block,at,len(block))
    end=start+(-n if n<0 else 2*n)
    raw=block[start:end]
    require(len(raw)==end-start and preview.endswith(sha256(raw).hexdigest()),'NodeRef digest mismatch')
    return raw.decode('utf8' if n<0 else 'utf-16-le')

def block_map(reader,folder,idx,shas,targets):
    mapping=defaultdict(list)
    census=Counter()
    for k,s,o,sha in reader.db.execute('SELECT k,sid,ordinal,sha FROM inspections'):
        if sha not in shas:continue
        x=Objects(folder,idx,dict(sha=sha))
        census['streamingBlocks']+=1
        links={i:t for i,t in reader.db.execute("SELECT pos,dst FROM edges INDEXED BY by_source WHERE src=? AND label='h' AND sid=? AND ordinal=?",(k,s,o))}
        current=None
        block=None
        for path,typ,at,_,kind,v,i in x.fields(0):
            if typ=='NodeRef' and v and 'sha256 ' in v:
                if block is None:block=raw_block(reader,k,s,o,sha)
                v=recover(block,at,v)
                census['longNodeRefs']+=1
            if not path.startswith('descriptors['):continue
            row,_,name=path.partition('.')
            if not name:
                current=None
                continue
            if name=='data':
                target=links[i]
                census['descriptors']+=1
                current=dict(key=k,sid=s,ordinal=o,index=int(row[12:-1]),target=target,offset=at,variants={})
                continue
            if current is None:continue
            if name in ('questPrefabNodeRef','category','numNodeRanges'):
                current[name]=v
                if name=='questPrefabNodeRef':
                    h=node_ref_hash(v)
                    name=reader.name(current['target'])
                    stem=PureWindowsPath(name or '').stem
                    current['nodeHash']=h
                    current['nodeOffset']=at
                    current['questFilenameMatches']=stem=='quest_'+format(int(h),'016x')
                    census['descriptorNodeRefs']+=1
                    census['descriptorHashMatches']+=current['questFilenameMatches']
            elif name.startswith('variants[') and '.' in name:
                part,field=name.split('.',1)
                current['variants'].setdefault(part,{})[field]=v
            if current['target'] in targets and name=='category':
                mapping[current['target']].append(current)
    return census, mapping

def alias(ref):
    return {item.split(';')[0] for item in ref.split('/') if item.startswith('#')}

def questscan():
    state=json.loads((BASE/'current.json').read_text('utf8'))
    folder=BASE/state['generation']
    maps={}
    aliases=set()
    with closing(open_readonly(folder/'index.sqlite')) as idx:
        blockkeys={s[0] for s in idx.execute("SELECT sha FROM records WHERE root='worldStreamingBlock'")}
        for cat in CATS:
            with Reader(current(HOME,cat)) as reader:
                gaps=load('sector-gaps')['catalogs'][cat]
                keys={gaps['owners'][r['owner']]['key'] for x in gaps['gaps'] if not x['spellings'] for r in x['locations']}
                counts,mapping=block_map(reader,folder,idx,blockkeys,keys)
                print(cat,counts,len(mapping),len(keys),flush=True)
                for rows in mapping.values():
                    for entry in rows:
                        aliases.update(alias(entry.get('questPrefabNodeRef','')))
                maps[cat]=dict(snapshot=reader.info['snapshot'],counts=counts,blocks=mapping)
        hits={}
        types=Counter()
        for sha, in idx.execute("SELECT sha FROM records WHERE root IN ('questQuestPhaseResource','questQuestResource')"):
            data=Objects(folder,idx,dict(sha=sha))
            relevant=[]
            for j,o in enumerate(data.objects):
                if not o[7]:continue
                for field,typ,at,_,kind,v,i in data.fields(j):
                    if typ=='NodeRef' and v:
                        match=sorted(alias(v)&aliases)
                        if match:
                            relevant.append(dict(chunk=j,type=o[0],path=field,offset=at,value=v,aliases=match))
                            types[o[0]]+=1
            hits[sha]=relevant
        print(len(hits),types.most_common(10),flush=True)
        for cat in CATS:
            with Reader(current(HOME,cat)) as reader:
                index=defaultdict(list)
                for k,s,o,sha in reader.db.execute('SELECT k,sid,ordinal,sha FROM inspections'):
                    if sha not in hits:continue
                    maps[cat]['counts']['questFiles']+=1
                    for hit in hits[sha]:
                        maps[cat]['counts']['questAliasFields']+=1
                        for a in hit['aliases']:
                            index[a].append(dict(key=k,sid=s,ordinal=o,name=reader.name(k),**hit))
                maps[cat]['aliases']=index
    write(QUEST,dict(generation=state['generation'],catalogs=maps))

if __name__=='__main__' and '--quests' in sys.argv:
    questscan()

def classify(row):
    if row['sameOwner']:
        return 'same owner'
    if row['sourceCount']:
        return 'other node'
    return 'cooked only' if row['cookedSlots']==row['uses'] else 'placement only'


def generated_candidates(number):
    """Test observed generated forms with the raw number in the filename."""
    stem=r'base\worlds\03_night_city'
    for sub in ('','ep1\\'):
        for file in (f'{number:016x}.streamingsector_inplace',f'{number}.streamingsector_inplace',f'quest_{number:016x}.streamingsector'):
            yield stem+'\\_compiled\\default\\'+sub+file
    for digit in (0,1):
        yield stem+rf'\sectors\_generated\cooked_static_entities\{digit}_{number}.cookedprefab'


def witness_counts(reader,nodes,rows,typed,catalog):
    # Expand the deduplicated source table to each physical provider.
    counts=Counter()
    sectors=set()
    for key,sid,o,sha in nodes.execute('SELECT k,sid,ordinal,sha FROM sectors WHERE catalog=? ORDER BY sid,ordinal',(catalog,)):
        counts['sectors']+=1
        if sha not in typed:continue
        for value,c,at,kind,debug in typed[sha]:
            t=target_id(value)
            if t not in rows:
                counts['otherTypedFields']+=1
                continue
            row=rows[t]
            row['sourceCount']+=1
            counts['sourceFields']+=1
            if not row.get('sourceExample') or (debug and not row['sourceExample']['debug']):
                row['sourceExample']=dict(key=key,sid=sid,ordinal=o,chunk=c,name=reader.name(key),offset=at,type=kind,debug=debug)
            label=f'{sid}/{o}'
            row['sourceSectors'].add(label)
            sectors.add(label)
    counts['sourceSectors']=len(sectors)
    return counts


def descriptor_map(sources,graph):
    hosted={}
    for label,src in sources.items():
        options=graph['blocks'][src['key']]
        require(options,'No hosting descriptor')
        matches=[o for o in options if o['sid']==src['sid']]
        primary=matches[0] if len(matches)==1 else options[0]
        require(all(o.get('questPrefabNodeRef')==primary.get('questPrefabNodeRef') for o in options),'Different hosting scopes')
        ref=primary.get('questPrefabNodeRef')
        family=primary['category']
        variants={str(v.get('rangeIndex',0)):v for v in primary['variants'].values()}
        aliases=sorted(alias(ref or ''))
        examples=[]
        for a in aliases:
            for item in graph['aliases'].get(a,()):
                if item['value']==a and item['path'].endswith('.prefabNodeRef') and (
                        item['path'].startswith('phasePrefabs[') or item['path'].startswith('phaseInstancePrefabs[')):
                    examples.append(item)
        hosted[label]=dict(**src,family=family,prefab=ref,aliases=aliases,hashMatches=primary.get('questFilenameMatches'),
             nodeHash=primary.get('nodeHash'),variants=variants,
             descriptors=[{k:d[k] for k in ('key','sid','ordinal','index','offset','nodeOffset') if k in d} for d in options],
             questFields=examples)
    return hosted


def evidence(reader,nodes,tails,folder,idx,rows,hosted,typed):
    cat=reader.info['id']
    allAssets={}
    classes=Counter()
    direct={}
    for label,src in hosted.items():
        s,o,key=src['sid'],src['ordinal'],src['key']
        sha,blob=nodes.execute("""SELECT s.sha,d.metadata FROM sectors s JOIN details d ON d.result=s.result
                WHERE catalog=? AND s.sid=? AND s.ordinal=? AND s.k=?""",(cat,s,o,key)).fetchone()
        meta=json.loads(_inflate(blob,MAX_BLOCK))
        d=Objects(folder,idx,dict(sha=sha))
        direct={c:(value,at,debug) for value,c,at,kind,debug in typed.get(sha,())}
        imports={slot:(t,json.loads(g)[0]) for slot,t,g in reader.db.execute("""SELECT pos,dst,guard FROM edges
               INDEXED BY by_source WHERE src=? AND sid=? AND ordinal=? AND label='h'""",(key,s,o))}
        # Use the stock binding map rather than interpreting arbitrary 64-bit words.
        bid=idx.execute('SELECT shard,refs,meta FROM records WHERE sha=?',(sha,)).fetchone()
        from edgedb.structures import frame
        refs=defaultdict(list)
        for slot,owner,field,at,typename in frame(folder/(str(bid[0])+'.bin'),bid[1],bid[2]-bid[1]):
            t,path=imports[slot]
            refs[owner].append(dict(target=t,field=field,chunk=owner,offset=at))
        children=defaultdict(list)
        for child,parent,field,at in d.handles:
            if child in refs and parent:
                children[parent].append((child,field,at))
        aligned={(chunk,i):(t,ix,at,role,appearance) for chunk,i,t,ix,at,role,appearance in cooked(tails,cat,s,o)}
        shared={}
        src['owners']=shared
        src['ranges']=meta['variants']
        src['persistentRange']=meta['persistent']
        for index,c,typ,r in raw_rows(nodes,cat,s,o):
            k=target_id(r[23])
            if k not in rows:continue
            x=rows[k]
            classes[typ]+=1
            x['hosts'][label]+=1
            x['types'][typ]+=1
            host=shared.get(str(c))
            if host is None:
                owner=dict(type=typ)
                ownerRefs=list(refs[c])
                for child,field,at in children.get(c,()):
                    ownerRefs.extend(dict(z,through=field,handleOffset=at) for z in refs[child])
                if ownerRefs:
                    owner['imports']=ownerRefs
                if c in direct:
                    v,at,debug=direct[c]
                    owner.update(sourcePrefabHash=v,sourceOffset=at,debug=debug)
                elif d.objects[c][7]:
                    for path,_,at,_,_,value,_ in d.fields(c):
                        if path=='sourcePrefabHash': owner.update(sourcePrefabHash=value,sourceOffset=at)
                        if path=='debugName': owner.update(debug=value)
                shared[str(c)]=host=owner
            if host.get('sourcePrefabHash')==str(r[23]):
                x['sameOwner']+=1
                x.setdefault('ownExample',dict(host=label,chunk=c,index=index,offset=host['sourceOffset']))
            elif 'sourcePrefabHash' in host:
                x['otherOwnerValue']+=1
            for resource in host.get('imports',()):
                t=resource['target']
                if t not in allAssets:
                    allAssets[t]=dict(name=next((p for target,p in imports.values() if target==t),None),embedded=t.startswith('embedded:'))
                x['fields'][t]+=1
            instance=r[30]
            range_id=bisect_right(meta['variants'],index)-1
            entry=dict(host=label,index=index,chunk=c,range=range_id,offset=index*144+104,instance=instance,
                       xyz=list(r[:3]),group=r[31])
            node=meta['nodeRefs'].get(str(r[21]),[])
            if node:
                require(len(node)==1,'Ambiguous node alias')
                entry.update(nodeRef=node[0][2],globalId=str(r[21]),nodeRefOffset=node[0][1])
                x['namedNodes']+=1
            if (c,instance) in aligned:
                t,ix,at,role,appearance=aligned[c,instance]
                entry.update(cooked=t,cookedIndex=ix,cookedOffset=at,role=role)
                if appearance:entry['appearanceHash']=appearance
                x['cookedSlots']+=1
                x['assets'][t]+=1
                if t not in allAssets:
                    allAssets[t]=dict(name=reader.name(t),embedded=False)
            x['placements'].append(entry)
    for t,info in allAssets.items():
        info['providers']=reader.db.execute('SELECT count(*) FROM providers WHERE k=?',(t,)).fetchone()[0]
    return allAssets,classes


def summarize(cat,reader,nodes,tails,folder,idx,prior,quest,sources):
    snap=reader.info['snapshot']
    require(snap==prior['snapshot']==quest['snapshot'],'Changed stock')
    gap=load('sector-gaps')['catalogs'][cat]
    rows={}
    labels=set()
    for r in prior['rows']:
        if r['kind']!='placement' or r['status']!='unspelled': continue
        labels.update(loc['owner'] for loc in r['locations'])
        rows[r['key']]=dict(key=r['key'],uses=r['uses'],sourceCount=0,sourceSectors=set(),sameOwner=0,otherOwnerValue=0,
                namedNodes=0,cookedSlots=0,hosts=Counter(),types=Counter(),fields=Counter(),assets=Counter(),placements=[])
    hosted=descriptor_map({label:gap['owners'][label] for label in sorted(labels)},quest)
    typed=sources['rows']
    counts=witness_counts(reader,nodes,rows,typed,cat)
    require(counts['sectors']==load('sector-nodes')['catalogs'][cat]['checked'],'Sector count mismatch')
    counts.update(quest['counts'])
    counts.update(ids=len(rows),hostSectors=len(hosted),namedHosts=sum(bool(x['name']) for x in hosted.values()),
       questDistinctTargets=len({x['key'] for x in hosted.values() if x['family']=='Quest'}),
       questHosts=sum(x['family']=='Quest' for x in hosted.values()),
       questFilenameMatches=sum(bool(x['hashMatches']) for x in hosted.values()),
       hostsWithQuestEntries=sum(bool(x['questFields']) for x in hosted.values()))
    assets,classes=evidence(reader,nodes,tails,folder,idx,rows,hosted,typed)
    signals=[]
    for x in rows.values():
        raw=x['key'].split(':')[1]
        for name in generated_candidates(int(raw)):
            proposed=target_id(depot_id(name))
            counts['generatedCandidates']+=1
            if reader.name(proposed) or proposed in rows or reader.db.execute('SELECT 1 FROM providers WHERE k=?',(proposed,)).fetchone():
                signals.append(dict(key=x['key'],name=name,candidate=proposed))
        status=x['status']=classify(x)
        counts['sourceIds']+=x['sourceCount']>0
        counts['sameOwnerIds']+=status=='same owner'
        counts['sameOwnerUses']+=x['sameOwner']
        counts['ownerConflicts']+=x['otherOwnerValue']
        counts['cookedOnlyIds']+=status=='cooked only'
        counts['otherNodeIds']+=status=='other node'
        counts['cookedOnlyUses']+=x['uses'] if status=='cooked only' else 0
        counts['placementOnlyIds']+=status=='placement only'
        counts['companionUses']+=x['cookedSlots']
        counts['companionProviders']+=sum(n for k,n in x['assets'].items() if assets[k]['providers'])
        counts['namedPlacements']+=x['namedNodes']
        counts['uses']+=x['uses']
        counts['usesWithSourceWitness']+=x['uses'] if x['sourceCount'] else 0
        counts['usesWithQuestField']+=sum(n for h,n in x['hosts'].items() if hosted[h]['questFields'])
        counts['usesWithDirectField']+=sum(1 for p in x['placements'] if hosted[p['host']]['owners'][str(p['chunk'])].get('imports'))
        x['sourceSectors']=len(x['sourceSectors'])
        x['placements'].sort(key=lambda p:(not bool(p.get('nodeRef')),p['host'],p['index']))
        require(len(x['placements'])==x['uses'],'Incomplete placement locations')
        require(not reader.db.execute('SELECT 1 FROM providers WHERE k=?',(x['key'],)).fetchone(),'A direct provider appeared')
    counts['generatedHits']=len(signals)
    counts['directProviders']=0
    counts['distinctAssets']=len(assets)
    counts['idsWithAsset']=sum(bool(x['fields'] or x['assets']) for x in rows.values())
    counts['controlIds']=nodes.execute('SELECT count(*) FROM inplace WHERE catalog=? AND providers>0',(cat,)).fetchone()[0]
    counts['controlHits']=sum(1 for t, in nodes.execute('SELECT target FROM inplace WHERE catalog=? AND providers>0',(cat,)) if str(t+2**63) in DISTINCT)
    counts['unmatchedReferences']=sum(x['uses'] for x in rows.values() if not x['sourceCount'])
    require(counts['ids']==1026 and counts['uses']==sum(classes.values()),'Unreconciled population')
    for x in prior['rows']:
        if x['key'] in rows and x['kind']=='placement':
            row=rows[x['key']]
            require(row['assets']==x['companions'] and row['types']==x['nodeTypes'],'Companion evidence mismatch')
    print(cat,dict(counts),flush=True)
    examples={}
    for x in sorted(rows.values(),key=lambda x:-x['uses']):
        if x['status'] in examples:continue
        location=x['placements'][0]
        host=hosted[location['host']]
        examples[x['status']]=dict(key=x['key'],uses=x['uses'],sourceCount=x['sourceCount'],example=location,
                                     sector=host['name'],owner=host['owners'][str(location['chunk'])])
    details=dict(snapshot=snap,counts=counts,hosts=hosted,assets=assets,rows=sorted(rows.values(),key=lambda x:-x['uses']))
    return details,dict(snapshot=snap,counts=counts,types=classes,examples=examples,generatedHits=signals)


def analyze():
    global DISTINCT
    state=json.loads((BASE/'current.json').read_text('utf8'))
    folder=BASE/state['generation']
    src=json.loads(CACHE.read_text('utf8'))
    DISTINCT={x[0] for rows in src['rows'].values() for x in rows}
    refs=json.loads(QUEST.read_text('utf8'))
    proof=ROOT/'artifacts/world-resolution.json'
    require(sha256(proof.read_bytes()).hexdigest()==load('world-resolution')['detailsSha256'],'Rebuild world-resolution first')
    old=json.loads(proof.read_text('utf8'))
    require(state['generation']==src['generation']==refs['generation']==old['generation'],'Mismatched input data')
    details=dict(version=KEY,generation=state['generation'],catalogs={})
    report=dict(version=KEY,generation=state['generation'],catalogs={},sourceCensus=src['counts'],
       limits='A matching sourcePrefabHash is typed numeric evidence. The corresponding depot path, provider and runtime activation are unconfirmed. Direct assets are companion links only.')
    with closing(open_readonly(folder/'index.sqlite')) as idx,closing(open_readonly(BASE/'nodes.sqlite')) as nodes,closing(open_readonly(BASE/'tails.sqlite')) as tails:
        for cat in CATS:
            with Reader(current(HOME,cat)) as reader:
                details['catalogs'][cat],report['catalogs'][cat]=summarize(cat,reader,nodes,tails,folder,idx,old['catalogs'][cat],refs['catalogs'][cat],src)
    output=ROOT/'artifacts/quest-identities.json'
    write(output,details)
    report['detailsSha256']=sha256(output.read_bytes()).hexdigest()
    report['sameIds']=sorted(x['key'] for x in details['catalogs']['stock25']['rows'])==sorted(x['key'] for x in details['catalogs']['stock251']['rows'])
    p=ROOT/'planning/quest-identities.json'
    p.write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+'\n','utf8')

if __name__=='__main__' and '--analyze' in sys.argv:
    analyze()

def render():
    import base64,gzip
    from edgedb.hud import stylesheet
    raw=(ROOT/'artifacts/quest-identities.json').read_bytes()
    report=load('quest-identities')
    require(sha256(raw).hexdigest()==report['detailsSha256'],'Evidence digest mismatch')
    state=json.loads((BASE/'current.json').read_text('utf8'))
    require(report['generation']==state['generation'],'Stale generation')
    page=Path(__file__).with_suffix('.html').read_text('utf8')
    packed=base64.b64encode(gzip.compress(raw,compresslevel=2,mtime=0)).decode()
    dest=ROOT/'artifacts/QuestIdentities.html'
    dest.write_text(page.replace('/*HUD*/',stylesheet()).replace('/*PAYLOAD*/',packed),'utf8')

if __name__=='__main__':
    if len(sys.argv)==1:
        scan_all()
        questscan()
        analyze()
    if len(sys.argv)==1 or '--render' in sys.argv:
        render()
