"""Resolve stock prefab provenance and independently check typed world references."""
from collections import Counter,defaultdict
from contextlib import closing
from pathlib import Path
import argparse,json,re,sys,zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.names import depot_id
from edgedb.storage import HOME,current,open_readonly
from edgedb.structures import Objects
from edgedb.smart import pack,unpack
from tools.index_packages import DEST,ROOTS
from tools.close_resources import path_pairs
from tools.impact_components import require
from tools.resolve_world import raw_rows,cooked

REPORT=ROOT/'planning/close-world.json'
CACHE=DEST/'close-world.zlib'
VERSION='close-world-1'


def load(name):
    return json.loads((ROOT/'artifacts'/(name+'.json')).read_text('utf8'))


def vocabulary():
    folders=set()
    stems=set()
    proxy=set()
    aliases=set()
    for cat in ROOTS:
        with closing(open_readonly(current(HOME,cat)))as stock:
            for name, in stock.execute('SELECT name FROM names'):
                folder,_,leaf=name.rpartition('\\')
                if not folder:continue
                folders.add(folder)
                stem,_,ext=leaf.rpartition('.')
                if ext in {'mesh','ent','w2mesh','effect','particle'}:stems.add(stem)
                if '\\prefabs\\' in name or '\\_external\\proxy\\' in name:
                    proxy.add(stem.removesuffix('_mproxy'))
    seen=0
    with closing(open_readonly(DEST/'nodes.sqlite')) as db:
        pattern=re.compile(rb'_prefab[A-Z0-9]{5,8}(?:/|#|"|;)')
        for raw, in db.execute('SELECT metadata FROM details'):
            data=zlib.decompress(raw)
            seen+=1
            for hit in pattern.finditer(data):
                end=hit.start()
                lo=max(0,end-120)
                start=max(data.rfind(b'#',lo,end),data.rfind(b'/',lo,end),data.rfind(b'"',lo,end))+1
                if start:
                    aliases.add(data[start:end])
    aliases={a.decode('utf8','replace').lower() for a in aliases}
    print('Observed',seen,len(folders),len(stems),len(proxy),len(aliases),flush=True)
    return folders,stems,proxy,aliases,seen


def match(dirs,names,ext,wanted):
    hits=path_pairs(dirs,names,ext,wanted)
    require(all(len(paths)==1 for paths in hits.values()),'Conflicting path candidates')
    return {k:next(iter(paths))for k,paths in hits.items()}


def infer(dirs,stems,proxy,aliases,wanted):
    folders=set(dirs)
    for d in dirs:
        first,_,tail=d.partition('\\')
        if first not in ('base','ep1'):continue
        if tail.startswith('environment\\'):
            folders.add(first+'\\prefabs\\'+tail)
        if tail.startswith('prefabs\\'):
            folders.add(first+'\\prefabs\\environment\\'+tail[8:])
        if '\\_proxyhelper' in d: folders.add(d.split('\\_proxyhelper')[0])
    for d in list(folders):
        if d.count('\\')>=2: folders.add(d.rpartition('\\')[0])
        if '\\prefabs\\'in d: folders.add(d.rpartition('\\')[0].rpartition('\\')[0])
    names=set(stems)|set(proxy)|{re.sub(r'_\d{3}$','',n) for n in aliases|proxy}
    # Node instance names sometimes retain a serial number as part of the stem.
    names.update(aliases)
    names.update(d.rpartition('\\')[-1]for d in folders if '\\prefabs\\'in d)
    # An authored subfolder can share the model or the numbered family name.
    numbered=defaultdict(set)
    for n in names:
        hit=re.match(r'(.+?)_[a-z]_[0-9]{2}(?=_|$)',n)
        if hit:numbered[hit[1]].add(hit[0])
    for d in folders.copy():
        family=d.rpartition('\\')[-1].removesuffix('s')
        for leaf in numbered.get(family,()):folders.add(d+'\\'+leaf)
    folders.discard('')
    names.discard('')
    print('First vocabulary',len(folders),len(names),flush=True)
    found=match(folders,names,'prefab',wanted)
    print('First matches',len(found),flush=True)
    return found,folders,names


def scan():
    quest=load('quest-identities')
    targets={r['key']for q in quest['catalogs'].values()for r in q['rows']}
    folders,stems,proxy,aliases,n=vocabulary()
    found,dirs,names=infer(folders,stems,proxy,aliases,targets)
    out=dict(generation=quest['generation'],found=found,dirs=sorted(dirs),names=sorted(names),
        aliases=sorted(aliases),layouts=n)
    tmp=CACHE.with_suffix('.pending')
    tmp.write_bytes(pack(out))
    tmp.replace(CACHE)
    return out


def source_mesh(cat,world,idx,folder,nodes):
    """Read each referenced physical mesh placement and its typed visibility field."""
    work=defaultdict(list)
    for x in world['rows']:
        if x['kind']=='mesh':
            for use in x['matches']:work[use['sid'],use['ordinal']].append((x['key'],use))
    result=defaultdict(list)
    for (sid,o),entries in work.items():
        sha=nodes.execute('SELECT sha FROM sectors WHERE catalog=? AND sid=? AND ordinal=?',(cat,sid,o)).fetchone()[0]
        ob=Objects(folder,idx,dict(sha=sha))
        want={i for _,u in entries for i in u['placementIndices']}
        pts={i:(c,r)for i,c,t,r in raw_rows(nodes,cat,sid,o)if i in want}
        for key,u in entries:
            item=dict(host=u['key'],sid=sid,ordinal=o,chunk=u['chunk'],index=u['index'],role=u['role'],offset=u['offset'],placements=[])
            for field,typ,at,_,_,val,_ in ob.fields(u['chunk']):
                if field=='isVisibleInGame':
                    require(typ=='Bool' and val in ('true','false'),'Unexpected visibility field')
                    item.update(visible=val=='true',visibleAt=at)
            for i in u['placementIndices']:
                c,r=pts[i]
                require(c==u['chunk'] and r[30]==u['element'],'Wrong mesh placement')
                item['placements'].append(dict(index=i,offset=144*i,flags=r[25],proxy=str(r[22]),external=str(r[23])))
            result[key].append(item)
    return result


def proxy_scan():
    import struct
    from edgedb.sector_nodes import INDEX_ROW,PAGE,_inflate
    pub=json.loads((DEST/'current.json').read_text('utf8'))
    folder=DEST/pub['generation']
    world=load('world-resolution')
    traffic=load('traffic-exceptions')
    with closing(open_readonly(DEST/'nodes.sqlite'))as db,closing(open_readonly(folder/'index.sqlite'))as idx:
        result={cat:source_mesh(cat,world['catalogs'][cat],idx,folder,db)for cat in ROOTS}
        targets={int(p['proxy'])for r in result.values()for m in r.values() for v in m for p in v['placements']if p['proxy']!='0'}
        targets.update(int(item['globalNodeId'])for c in traffic['catalogs'].values()for item in c['kabuki'])
        print('Checking',len(targets),'mesh proxy and Kabuki IDs',flush=True)
        hits=defaultdict(list)
        n=0
        for bid,page,body in db.execute('SELECT dataId,page,content FROM pages'):
            raw=_inflate(body,PAGE*INDEX_ROW.size)
            count,remainder=divmod(len(raw),INDEX_ROW.size)
            require(count and not remainder,'Malformed column page')
            n+=count
            first=bytearray(count*8)
            for axis in range(8):first[axis::8]=raw[(88+axis)*count:(89+axis)*count]
            for i,(key,) in enumerate(struct.iter_unpack('<Q',first)):
                if key in targets:hits[bid].append([page*PAGE+i,str(key)])
        require(n==db.execute('SELECT sum(records) FROM buffers').fetchone()[0],'Incomplete placement lookup')
        out={}
        for cat in ROOTS:
            links=defaultdict(list)
            with closing(open_readonly(DEST/'tails.sqlite'))as tails:
                for sid,o,key,bid in db.execute('SELECT s.sid,s.ordinal,s.k,d.dataId FROM sectors s JOIN details d ON s.result=d.result WHERE catalog=?',(cat,)):
                    if bid not in hits:continue
                    lookup=dict(hits[bid])
                    slots={(c,i):(target,at)for c,i,target,ix,at,_,_ in cooked(tails,cat,sid,o)}
                    for i,c,t,r in raw_rows(db,cat,sid,o):
                        if i not in lookup:continue
                        require(str(r[21])==lookup[i],'Global ID address mismatch')
                        links[str(r[21])].append(dict(host=key,sid=sid,ordinal=o,chunk=c,index=i,globalAt=144*i+88,
                              type=t,cooked=slots.get((c,r[30]))))
            print(cat,len(links),Counter(x['type']for hits in links.values()for x in hits),flush=True)
            out[cat]=dict(snapshot=world['catalogs'][cat]['snapshot'],meshes=result[cat],links=links)
    data=dict(generation=pub['generation'],indexed=n,catalogs=out)
    (DEST/'close-world-mesh.zlib').write_bytes(pack(data))
    return data


def role(node,folder,idx,stock):
    sha=stock.execute('SELECT sha FROM inspections WHERE sid=? AND ordinal=?',(node['sid'],node['ordinal'])).fetchone()[0]
    return Objects(folder,idx,dict(sha=sha))


def imports(stock,host):
    return {pos:(dst,json.loads(guard)[0])for pos,dst,guard in
      stock.execute("SELECT pos,dst,guard FROM edges WHERE label='h' AND sid=? AND ordinal=? AND src=?",
                    (host['sid'],host['ordinal'],host['host']))}


def mesh_report(cat,stock,folder,idx,world,scan,counts):
    links=scan['links']
    rows=[]
    proxyKeys=set()
    for group in links.values():
        for node in group:
            if node['cooked']:
                key,offset=node['cooked']
            else:
                obj=role(node,folder,idx,stock)
                slot,=[f for f in obj.fields(node['chunk'])if f[0]=='mesh'and f[4]=='import']
                key=imports(stock,node)[slot[-1]][0]
                offset=slot[2]
            count=stock.execute('SELECT count(*) FROM providers WHERE k=?',(key,)).fetchone()[0]
            node.update(mesh=key,meshAt=offset,providers=count)
            proxyKeys.add(key)
            counts.update(proxyNodeCopies=1,proxyNodesWithMesh=int(count>0))
        counts['proxyIDs']+=1
    counts['proxyMeshIDs']=len(proxyKeys)
    for r in world['rows']:
        if r['kind']!='mesh':continue
        uses=scan['meshes'][r['key']]
        require(len(uses)==r['uses'],'Mesh count changed')
        count=Counter()
        for slot in uses:
            count.update(slots=1,visibilityFalse=int(slot.get('visible')is False))
            for p in slot['placements']:
                count['placements']+=1
                if p['proxy']=='0':continue
                proxies=links[p['proxy']]
                targets={n['mesh']for n in proxies}
                count.update(withProxy=1,uniqueProxyMesh=int(len(targets)==1),
                             sameArchiveProxy=int(any(n['sid']==slot['sid']for n in proxies)),
                             sameSectorProxy=int(any((n['sid'],n['ordinal'])==(slot['sid'],slot['ordinal'])for n in proxies)))
        counts.update(count)
        counts.update(meshIDs=1,unspelledMeshIDs=int(not r['path']),meshIDsWithProxy=int(count['withProxy']>0))
        rows.append(dict(key=r['key'],path=r['path'],status=r['status'],counts=count,slots=uses))
    return rows


def prefab_tokens(ref):
    return [re.sub(r'_\d{3}$','',s.lower()) for s in re.findall(r'([^/#;]+)_prefab[A-Z0-9]{5,8}(?=/|;|$)',ref)]


def placement_report(quest,world,found,stock,counts):
    paths=[]
    conflicts=[]
    hosts=quest['hosts']
    for src in quest['rows']:
        key=src['key']
        path=found.get(key)
        require(not stock.execute('SELECT 1 FROM providers WHERE k=?',(key,)).fetchone(),'New provider')
        count=Counter()
        example={}
        for p in src['placements']:
            host=hosts[p['host']]
            owner=host['owners'][str(p['chunk'])]
            tokens=prefab_tokens(p.get('nodeRef',''))
            source=owner.get('sourcePrefabHash')
            detail=dict(host=host['key'],sid=host['sid'],ordinal=host['ordinal'],chunk=p['chunk'],index=p['index'],
                        externalAt=p['offset'],cooked=p.get('cooked'),cookedAt=p.get('cookedOffset'),
                        nodeRef=p.get('nodeRef'),nodeRefAt=p.get('nodeRefOffset'))
            if not example:example=detail
            if path:
                require('depot:'+depot_id(path)==key,'Inferred path no longer agrees')
                name=path.rsplit('\\',1)[-1][:-7]
                if name in tokens:
                    count['namedPathUses']+=1
                    example=detail
            if source==key[6:]:
                count['sameOwnerUses']+=1
            elif source:
                other=found['depot:'+source]
                child=other.rsplit('\\',1)[-1][:-7]
                require(path and tokens[-2:]==[name,child],'Unexplained owner disparity')
                conflicts.append(dict(**detail,source=source,sourceAt=owner['sourceOffset'],sourcePath=other,
                               placement=key,placementPath=path,debug=owner.get('debug')))
            if p.get('cooked') and p['cooked']!='depot:0':
                require(quest['assets'][p['cooked']]['providers']>0,'Companion provider absent')
                count['companionUses']+=1
        counts.update(count)
        counts.update(unspelledBaseline=1,originalUses=src['uses'],prefabMatches=int(bool(path)),
             prefabUses=src['uses']if path else 0,stillUnspelled=int(not path),
             typedPrefabMatches=int(bool(path and src['sourceCount'])),
             compiledOnlyMatches=int(bool(path and not src['sourceCount'])),
             compiledOnlyIDs=int(not src['sourceCount']),nodeRefConfirmedIDs=int(bool(count['namedPathUses'])))
        paths.append(dict(key=key,path=path,uses=src['uses'],kind=src['status'],counts=count,example=example))
    counts['nestedUses']=len(conflicts)
    for r in world['rows']:
        if r['kind']!='placement'or not r['path']:continue
        require('depot:'+depot_id(r['path'])==r['key'],'Serialized placement mismatch')
        candidates=[]
        for v in r['candidates']:
            slots=[]
            for copy in v['copies']:
                for pos,loc,guard in stock.execute("SELECT pos,location,guard FROM edges WHERE src=? AND sid=? AND ordinal=? AND verb='embeds'",
                                  (v['key'],copy['sid'],copy['ordinal'])):
                    name,_,_,chunk=json.loads(guard)
                    if name in v['sharedResources']:
                        slots.append(dict(path=name,slot=pos,at=loc,chunk=chunk,sid=copy['sid'],ordinal=copy['ordinal']))
            require(slots,'Companion has no locally embedded match')
            candidates.append(dict(key=v['key'],sameData=v['sameData'],embedded=slots))
        counts.update(serializedPlacementIDs=1,serializedUses=r['uses'],serializedSameData=int(any(c['sameData']for c in candidates)))
        paths.append(dict(key=r['key'],path=r['path'],uses=r['uses'],kind='serialized',candidates=candidates,example=r['example']))
    counts['placementIDs']=len(paths)
    return paths,conflicts


def drone_report(cat,stock,folder,idx,world,counts):
    from functools import lru_cache
    import math
    drone,=[r for r in world['rows']if r['kind']=='animation']
    authored=drone['authored']
    slots=imports(stock,dict(host=authored['source'],**authored))
    definition=role(authored,folder,idx,stock)
    fields={f[0]:f for f in definition.fields(0)}
    bodies=[]
    for i in range(3):
        f=fields[f'bodyTypes[{i}].animsets[0]']
        key,path=slots[f[-1]]
        rig=slots[fields[f'bodyTypes[{i}].rig'][-1]][0]
        observed=key if i else drone['candidate']['key']
        bodies.append(dict(index=i,rig=rig,source=key,path=path,at=f[2],compiled=observed))
    require(bodies[0]['source']==drone['key'] and [bodies[0]['rig']]==drone['candidate']['rigs'],'Drone body changed')
    @lru_cache(None)
    def nav(sid,ordinal):return role(dict(sid=sid,ordinal=ordinal),folder,idx,stock)
    rows=[]
    with closing(open_readonly(DEST/'smart.sqlite'))as smart:
        @lru_cache(None)
        def table(sid,o):
            data=smart.execute('SELECT m.data FROM maps m JOIN owners a ON a.sha=m.sha WHERE a.catalog=? AND a.sid=? AND a.ordinal=?',
                          (cat,sid,o)).fetchone()[0]
            return unpack(data)
        for p in drone['positions']:
            choices=[]
            for use in p['navigation']:
                f={x[0]:x for x in nav(use['sid'],use['ordinal']).fields(use['owner'])}
                q=[float(f['nodeTransform.Orientation.'+j][5])for j in 'ijkr']
                end=[float(f['localSpaceTrajectoryEndPoint.'+j][5])for j in 'XYZ']
                require([int(f['nodeTransform.Position.'+j+'.Bits'][5])for j in 'xyz']==p['bits'],'Position changed')
                choices.append(dict(**use,q=q,end=end,orientationAt=f['nodeTransform.Orientation.i'][2],
                                        trajectoryAt=f['localSpaceTrajectoryEndPoint.X'][2]))
            for obj in p['compiled']:
                t=table(obj['sid'],obj['ordinal'])
                node=t['smart'][obj['index']]
                require(node['positionBits']==p['bits'],'Compiled position changed')
                q=node['orientation']
                def gap(c,sign, q=q):
                    return math.dist(q,[v*sign for v in c['q']])
                aligned=[c for c in choices if c['sid']==obj['sid'] and min(gap(c,1),gap(c,-1))<1e-5]
                require(aligned and len({tuple(c['end'])for c in aligned})==1,'Ambiguous navigation destination')
                opposite=all(gap(c,1)>=1e-5 for c in aligned)
                counts.update(droneNodes=1,oppositeQuaternion=int(opposite),navigationUnique=int(len(aligned)==1))
                props=defaultdict(dict)
                for k in t['patterns'][node['pattern']]:
                    field=t['properties'][str(k)]
                    clip,=field['clipCandidates']
                    record=t['clips'][clip]
                    require(field['animationName']==record['title'],'Wrong clip name')
                    props['depot:'+field['sourceAnimset']][field['animationName']]=dict(
                        id=k,at=field['sourceAnimsetOffset'],clip=clip,clipAt=record['offset'],
                        samples=record['sampleCount'],last=record['motion'][-1][:3])
                require(set(props)=={b['compiled']for b in bodies},'Different compiled drone sources')
                observations=[]
                for b in bodies:
                    data=props[b['compiled']]
                    delta=[a-z for a,z in zip(data['walk_down_recover']['last'],data['walk_down_startup']['last'])]
                    distance=math.dist(delta,aligned[0]['end'])
                    counts['endpointMatches'+str(b['index'])]+=int(distance<=.001)
                    observations.append(dict(body=b['index'],properties=data,delta=delta,error=distance))
                rows.append(dict(sid=obj['sid'],ordinal=obj['ordinal'],host=obj['key'],chunk=obj['chunk'],
                            index=obj['index'],positionBits=p['bits'],orientation=q,opposite=opposite,
                            navigation=aligned,observed=observations))
        table.cache_clear()
        nav.cache_clear()
    return dict(authored=authored,bodies=bodies,compiled=rows)


def catalog(cat,q,w,cache,mesh,idx,folder,stock):
    snap=q['snapshot']
    require(snap==w['snapshot']==mesh['snapshot']and current(HOME,cat).stem==cat+'-'+snap,'Stale world catalog')
    counts=Counter()
    paths,conflicts=placement_report(q,w,cache['found'],stock,counts)
    meshes=mesh_report(cat,stock,folder,idx,w,mesh,counts)
    drone=drone_report(cat,stock,folder,idx,w,counts)
    traffic=load('traffic-exceptions')['catalogs'][cat]
    require(traffic['snapshot']==snap,'Traffic source changed')
    kabuki=[dict(id=x['globalNodeId'],name=x['nodeRefs'][0]['nodeRef']) for x in traffic['kabuki']]
    require(all(r['id'] not in mesh['links']for r in kabuki),'Kabuki placements changed')
    counts['kabukiWithoutPlacement']=len(kabuki)
    require(counts['placementIDs']==sum(r['kind']=='placement' for r in w['rows'])
            and counts['meshIDs']==len(mesh['meshes']),'Coverage differs')
    findings=[
        dict(title='Prefab names',detail=f"{counts['prefabMatches']} full .prefab paths reproduce previously unnamed placement IDs across {counts['prefabUses']:,} uses. {counts['compiledOnlyMatches']} had only cooked records. {counts['stillUnspelled']} IDs still have no spelling."),
        dict(title='Parent and child',detail=f"All {counts['nestedUses']} differing owner values point to a tent beneath a truck. Their individual paths reproduce the two recorded IDs. The NodeRef spells out both levels."),
        dict(title='Mesh proxies',detail=f"{counts['withProxy']} mesh placements carry {counts['proxyIDs']} nonzero proxy IDs. {counts['uniqueProxyMesh']} point to one distinct proxy mesh each. {counts['visibilityFalse']} slots have a parent node marked invisible. A proxy does not supply a missing full mesh."),
        dict(title='Compiled drone poses',detail=f"All {counts['droneNodes']} compiled nodes have the same position and orientation as a navigation owner in the same archive. {counts['oppositeQuaternion']} use opposite quaternion signs. {counts['endpointMatches0']} Wyvern clip endpoint differences agree within 1 mm with the trajectory."),
        dict(title='Remaining boundaries',detail=f"{counts['serializedPlacementIDs']} serialized paths still lack direct providers. {counts['unspelledMeshIDs']} mesh IDs lack names and {len(kabuki)} Kabuki names still have no matching placement. No replacement or runtime behavior is assumed.")]
    examples=[dict(title='Placement parent',key=conflicts[0]['placement'],detail=conflicts[0]['placementPath']),
              dict(title='Proxy owner',key='depot:'+conflicts[0]['source'],detail=conflicts[0]['sourcePath'])]
    examples.extend(dict(title='Cooked placement',key=p['key'],detail=f"{p['path']} · {p['uses']} placements")
                    for p in [x for x in paths if x['kind']=='cooked only'and x['path']][:2])
    summary=f"{counts['prefabMatches']} previously unnamed placement IDs now have matching path candidates. All {counts['nestedUses']} conflicting records preserve the truck and its nested tent. Direct provider counts are unchanged."
    return dict(snapshot=snap,counts=counts,summary=summary,findings=findings,examples=examples,placements=paths,
        conflicts=conflicts,meshes=meshes,proxyLinks=mesh['links'],drone=drone,kabuki=kabuki)



def supplemental(v,q):
    dirs=set(v['dirs'])
    names=set(v['names'])
    families=defaultdict(set)
    stems=set()
    for n in v['aliases']:
        base=re.sub(r'_\d{3}$','',n)
        if not base:continue
        token=base.partition('_')[0]
        if len(token)>=4:
            families[token].add(base)
    extra=set()
    for d in v['dirs']:
        if '\\prefabs\\' not in d:continue
        if '_proxyhelper' in d:continue
        last=d.rpartition('\\')[2].strip('_')
        if last:
            stems.add(last)
            for stem in families.get(last.partition('_')[0].removesuffix('s'),()):
                if stem.startswith(last.removesuffix('s')+'_'):
                    extra.add(d+'\\'+stem)
                    extra.add(d+'\\'+stem.rpartition('_')[0])
        if '\\_decoration_set\\'in d:
            for child in ('decoset_variants','_proxyhelper','_veghelper','variants','_variants','decosets'):
                extra.add(d+'\\'+child)
    for cat in ROOTS:
        with closing(open_readonly(current(HOME,cat)))as stock:
            for path, in stock.execute('SELECT name FROM names'):
                stem,_,ext=path.rpartition('\\')[2].rpartition('.')
                if ext in ('scene','questphase','workspot','community','app','quest','spot','prefab','phys','mi'):
                    stems.add(stem)
    for row in q['rows']:
        if row['key'] in v['found']: continue
        for p in row['placements']:
            host=q['hosts'][p['host']]
            owner=host['owners'][str(p['chunk'])]
            if owner.get('debug'):stems.add(owner['debug'].lower())
            ref=p.get('nodeRef','')
            parts=prefab_tokens(ref)
            for s in parts:stems.add(s)
            for s in ref.split('/'):
                if s.startswith('#'):stems.add(s[1:].lower())
        for key in row['assets']:
            name=q['assets'][key]['name']
            if not name:continue
            parent,_,file=name.rpartition('\\')
            stem=file.partition('.')[0]
            if parent:
                for folder in (parent,parent.replace('base\\environment','base\\prefabs\\environment')):
                    extra.add(folder+'\\'+stem)
                    extra.add(folder+'\\'+stem.rpartition('_')[0])
                    extra.add(folder+'\\prefabs')
            stems.add(stem)
    for d in list(extra):
        if d.endswith('\\'):extra.remove(d)
    stems.discard('')
    targets={r['key']for r in q['rows']}-v['found'].keys()
    print('Supplement',len(extra),len(stems))
    return dict(found=match(dirs|extra,stems|names,'prefab',targets),dirs=len(dirs|extra),stems=len(stems|names),generation=v['generation'])

def build(refresh=False):
    pub=json.loads((DEST/'current.json').read_bytes())
    folder=DEST/pub['generation']
    quest=load('quest-identities')
    world=load('world-resolution')
    vocab=scan() if refresh or not CACHE.exists() else unpack(CACHE.read_bytes())
    extension=DEST/'close-world-extra.zlib'
    if refresh or not extension.exists():
        extra=supplemental(vocab,quest['catalogs']['stock251'])
        extension.write_bytes(pack(extra))
    else:
        extra=unpack(extension.read_bytes())
    require(extra['generation']==vocab['generation'],'Stale extended vocabulary')
    vocab['found'].update(extra['found'])
    proxy=DEST/'close-world-mesh.zlib'
    mesh=proxy_scan() if refresh or not proxy.exists() else unpack(proxy.read_bytes())
    require(all(x['generation']==folder.name for x in (vocab,quest,world,mesh)),'Stale world generation')
    require(all(k=='depot:'+depot_id(p)for k,p in vocab['found'].items()),'Invalid prefab evidence')
    report=dict(version=VERSION,generation=folder.name,indexedPlacements=mesh['indexed'],catalogs={},
           vocabulary=dict(sectorLayouts=vocab['layouts'],directories=extra['dirs'],names=extra['stems']))
    with closing(open_readonly(folder/'index.sqlite'))as idx:
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat)))as stock:
                data=catalog(cat,quest['catalogs'][cat],world['catalogs'][cat],vocab,
                              mesh['catalogs'][cat],idx,folder,stock)
                report['catalogs'][cat]=data
                print(cat,data['counts'],flush=True)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--refresh',action='store_true')
    parser.add_argument('--key')
    parser.add_argument('--cat',choices=ROOTS,default='stock251')
    args=parser.parse_args()
    if args.key:
        cat=json.loads(REPORT.read_text('utf8'))['catalogs'][args.cat]
        key=args.key.removeprefix('depot:')
        result=[x for x in cat['placements']+cat['meshes']if x['key']=='depot:'+key]
        result.extend(v for v in cat['conflicts']if key in (v['source'],v['placement'][6:]))
        result.extend(cat['proxyLinks'].get(key,()))
        if any('depot:'+key in (r['source'],r['compiled'])for r in cat['drone']['bodies']):
            result.append(cat['drone'])
        print(json.dumps(result,indent=2))
        return
    report=build(args.refresh)
    if args.check:
        require(json.loads(REPORT.read_text('utf8'))==report,'World report differs')
        print('All prefab, proxy, mesh and drone evidence checked.')
    else:
        tmp=REPORT.with_suffix('.pending')
        tmp.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n',encoding='utf8')
        tmp.replace(REPORT)


if __name__=='__main__':
    main()



