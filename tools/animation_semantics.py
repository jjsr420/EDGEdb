"""Inspect compiled motion tables, actual rig alternatives and authored navigation gates."""
from collections import Counter,defaultdict
from contextlib import closing,ExitStack
from hashlib import sha256
import json,sys,re,time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.animation_analysis import BASE,CATS,exact_pair,save,compact,pack,unpack,assumptions,motion_signature
from edgedb.smart import VERSION,require
from edgedb.storage import HOME,current,open_readonly
from edgedb.query import Reader
from edgedb.structures import Objects,_imports

VERSION_ID='selection-1'
CITY='depot:5374594819428105818'
CACHE=BASE/'semantics-cache'
SMART='gameCompiledSmartObjectData'
def read(stem):
    return json.loads((ROOT/'planning'/(stem+'.json')).read_text('utf8'))

def collection():
    summary=read('animation-analysis')
    data=(ROOT/'artifacts/animation-analysis.json').read_bytes()
    require(sha256(data).hexdigest()==summary['detailsSha256'],'Stale animation evidence')
    source=json.loads(data)
    pairs={(p['animation'],p['set']):i for i,p in enumerate(source['catalogs']['stock251']['pairs'])}
    for cat in CATS:
        require([(p['animation'],p['set']) for p in source['catalogs'][cat]['pairs']]==list(pairs),'Build-specific pair population changed')
    return source,summary,pairs

def reduce_map(v,pairs):
    props={int(pid):pairs[exact_pair(p)] for pid,p in v['properties'].items()}
    patterns={}
    nodes=[]
    populations=Counter((n['pattern'],n['type']) for n in v['smart'])
    canonical={}
    raw={}
    for number,row in enumerate(v['patterns']):
        if tuple(row) not in raw:
            raw[tuple(row)]=tuple(props[p] for p in row)
        ids=raw[tuple(row)]
        if ids not in canonical:
            canonical[ids]=len(canonical)
        patterns[number]=canonical[ids]
    stats=Counter()
    for (i,kind),n in populations.items():
        stats[patterns[i],kind]+=n
    for node in v['smart']:
        if node['type']==SMART:
            nodes.append((node['positionBits'],patterns[node['pattern']],node['index'],node['chunk'],node['offset']))
    clips=[]
    for c in v['clips']:
        if c.get('target'):
            pair=pairs[c['title'],c['target']]
            digest=motion_signature(c)[1]
            clips.append([pair,c['index'],c['variant'],c['offset'],digest,c['gatePosition'],c['boneOffset']])
    return dict(clips=clips,rigs=v['rigs'],nodes=nodes,patterns=list(canonical),populations=[[i,k,n] for (i,k),n in stats.items()])

def worker_init(pairs,cache):
    global db,ids,path
    db=open_readonly(BASE/'smart.sqlite')
    ids=pairs
    path=cache
def worker(sha):
    payload=unpack(db.execute('SELECT data FROM maps WHERE sha=?',(sha,)).fetchone()[0])
    reduced=reduce_map(payload,ids)
    # The gate and bone poses are retained once for each unique motion in the final report.
    save(path/(sha+'.zlib'),pack(reduced))
    return len(reduced['nodes'])
def setup(pairs,refresh=False):
    token=sha256(compact(list(pairs)).encode()).hexdigest()[:12]
    cache=CACHE/(VERSION_ID+'-'+token)
    cache.mkdir(parents=True,exist_ok=True)
    with closing(open_readonly(BASE/'smart.sqlite')) as conn:
        work=[k for k, in conn.execute('SELECT sha FROM maps ORDER BY id') if refresh or not (cache/(k+'.zlib')).exists()]
    if work:
        start=time.monotonic()
        with ProcessPoolExecutor(3,initializer=worker_init,initargs=(pairs,cache)) as pool:
            for i,n in enumerate(pool.map(worker,work,chunksize=4),1):
                if i%256==0 or i==len(work):
                    print(i,'of',len(work),'smart layouts,',round(time.monotonic()-start),'seconds',flush=True)
    return cache

if __name__=='__main__' and '--prepare' in sys.argv:
    setup(collection()[2],True)
    sys.exit(0)

ROOTS=('gameSmartObjectResource','animActionAnimDatabase','animGenericAnimDatabase','animAnimSetupResource',
       'animAnimGraph','AIbehaviorResource','workWorkspotResource')
def branch(row):
    return dict(key=row['k'],sid=row['sid'],ordinal=row['ordinal'])

def definition(data,imports,source):
    bodies=defaultdict(dict)
    gates=defaultdict(dict)
    for path,typ,at,_,kind,value,i in data.fields(0):
        if kind not in ('scalar','import','enum'): continue
        if path.startswith('bodyTypes['):
            group,part=path.split('].',1)
            b=bodies[group]
            if part=='rig':
                b.update(rig=imports[i]['target'],offset=at)
            elif part.startswith('animsets['):
                b.setdefault('sets',[]).append(dict(target=imports[i]['target'],offset=at))
            elif part.endswith('.animset'):
                b.setdefault('overrides',[]).append(dict(target=imports[i]['target'],offset=at,variables=[]))
            elif '.variables[' in part:
                b['overrides'][-1]['variables'].append(value)
        elif path.startswith(('entryPoints[','exitPoints[','loopAnimations[')):
            group,part=path.split('].',1)
            gates[group]['path']=group+']'
            gates[group][part]=value
            if part=='animationName': gates[group]['offset']=at
    return dict(**source,gates=list(gates.values()),bodies=list(bodies.values()))

def scan_context(folder,idx,reader,summary,pairs,cat):
    from edgedb.structures import frame
    labels=set(p[0] for p in pairs)
    variables={key for row in summary['overrideGroups'] for key in row['variables']}
    roots={r['sha']:r['root'] for r in idx.execute('SELECT sha,root FROM records WHERE root IN ('+','.join('?'*len(ROOTS))+')',ROOTS)}
    owners=defaultdict(list)
    for row in reader.db.execute("SELECT k,sid,ordinal,sha FROM inspections WHERE status='decoded' ORDER BY sid,ordinal"):
        if row['sha'] in roots:
            owners[row['sha']].append(branch(row))
    counts=Counter()
    graph=defaultdict(lambda:dict(hits=Counter(),examples={},rootHits=Counter()))
    definitions=[]
    for sha,copies in owners.items():
        kind=roots[sha]
        counts[kind]+=len(copies)
        obj=Objects(folder,idx,dict(sha=sha))
        if kind=='gameSmartObjectResource':
            for source in copies:
                imports=_imports(reader,source['key'],source)
                definitions.append(definition(obj,imports,dict(**source,name=reader.name(source['key']))))
            continue
        for i,o in enumerate(obj.objects):
            for field,typ,at,_,mode,value,slot in obj.fields(i):
                if mode!='scalar' or (value not in labels and value not in variables):continue
                record=graph[value]
                category=o[0]+'.'+re.sub(r'\[\d+\]','[]',field)
                record['hits'][category]+=len(copies)
                record['rootHits'][kind]+=len(copies)
                record['examples'].setdefault(category,dict(**copies[0],name=reader.name(copies[0]['key']),
                                      chunk=i,offset=at,field=field,owner=o[0],root=kind))
    print(cat,'context',counts,len(graph),'exact labels',flush=True)
    nav=defaultdict(dict)
    for key in sorted(set(d['key'] for d in definitions)):
        for s,o,src,sha,slot in reader.db.execute("""SELECT e.sid,e.ordinal,e.src,i.sha,e.pos FROM edges e INDEXED BY by_target
           JOIN inspections i ON i.sid=e.sid AND i.ordinal=e.ordinal WHERE e.dst=? AND e.label='h' ORDER BY e.sid,e.ordinal""",(key,)):
            nav[src,s,o,sha][slot]=key
    refs=[]
    for (k,s,o,sha),slots in nav.items():
        rec=idx.execute('SELECT * FROM records WHERE sha=?',(sha,)).fetchone()
        require(rec['root']=='worldStreamingSector','New source type for authored smart object')
        data=Objects(folder,idx,rec)
        imports=frame(data.path,rec['refs'],rec['meta']-rec['refs'])
        local={chunk:(slots[slot],at) for slot,chunk,p,at,typ in imports if slot in slots}
        for dest,parent,path,at in data.handles:
            if dest not in local or path!='smartObjectDefinition': continue
            require(data.objects[parent][0]=='worldOffMeshSmartObjectUserData','New off-mesh parent')
            values={f[0]:f[5] for f in data.fields(parent)}
            pos=[int(values['nodeTransform.Position.'+dim+'.Bits']) for dim in 'xyz']
            key,offset=local[dest]
            refs.append(dict(key=k,sid=s,ordinal=o,chunk=dest,offset=offset,parent=parent,parentOffset=at,bits=pos,
                             authored=key))
        counts['navigationFields']+=len(local)
    counts.update(navigationOwners=len(refs),navigationSectors=len(nav))
    print(cat,'navigation',len(refs),'owners',flush=True)
    return dict(counts=counts,graph=graph,definitions=definitions,nav=refs)

def context_cache():
    source,summary,pairs=collection()
    with ExitStack() as stack:
        readers={cat:stack.enter_context(Reader(current(HOME,cat))) for cat in CATS}
        folder,snapshots=assumptions(readers)
        idx=stack.enter_context(closing(open_readonly(folder/'index.sqlite')))
        for cat in CATS:
            context=scan_context(folder,idx,readers[cat],summary['catalogs'][cat],pairs,cat)
            require(all(context['counts'][k]==next(r['decoded'] for r in snapshots[cat]['classes'] if r['root']==k) for k in ROOTS),'Context coverage mismatch')
            context.update(generation=folder.name,snapshot=readers[cat].info['snapshot'])
            CACHE.mkdir(exist_ok=True)
            save(CACHE/(cat+'.zlib'),pack(context))

if __name__=='__main__' and '--context' in sys.argv:
    context_cache()
    sys.exit(0)


def workspot_rows(data,imports,source):
    for index,o in enumerate(data.objects):
        if o[0]!='workWorkspotTree': continue
        rigs={}
        slots={}
        for field,typ,at,n,kind,val,i in data.fields(index):
            if not field.startswith('finalAnimsets['):continue
            group,sep,rest=field.partition('].')
            if rest=='rig' and kind=='import':
                rigs[group]=imports[i]['target']
            if not rest.startswith('animations.gameplay['):continue
            slot,sep,label=rest.partition('].')
            prefix=group+'].'+slot+']' if sep else field
            entry=slots.setdefault(prefix,dict(chunk=index,path=prefix,variables=[],priority=None,rig=rigs.get(group)))
            if label=='animSet' and kind=='import':
                entry.update(target=imports[i]['target'],offset=at)
            elif label=='priority':
                entry.update(priority=int(val),priorityOffset=at)
            elif label.startswith('variableNames['):
                entry['variables'].append(val)
        for rec in slots.values():
            rec['rig']=rigs.get(rec['path'].partition('].')[0])
            yield dict(**source,**rec)

def scan_assignments(reader,folder,idx,variables):
    roots={sha:typ for sha,typ in idx.execute("SELECT sha,root FROM records WHERE root IN ('workWorkspotResource','animAnimGraph')")}
    counts=Counter()
    work=[]
    conditions=defaultdict(list)
    for row in reader.db.execute("SELECT k,sid,ordinal,sha FROM inspections WHERE status='decoded' ORDER BY sid,ordinal"):
        kind=roots.get(row['sha'])
        if not kind:continue
        counts[kind]+=1
        d=Objects(folder,idx,row)
        source=branch(row)
        if kind=='workWorkspotResource':
            if not any(o[0]=='workWorkspotTree' for o in d.objects):continue
            items=list(workspot_rows(d,_imports(reader,row['k'],row),source))
            counts['workspotAssignments']+=len(items)
            counts['workspotsWithAssignments']+=bool(items)
            work.extend(items)
        else:
            parents=defaultdict(list)
            for child,owner,field,at in d.handles:
                parents[child].append(dict(chunk=owner,offset=at,field=field,type=d.objects[owner][0]))
            for i,o in enumerate(d.objects):
                if o[0]!='animAnimStateTransitionCondition_WrapperValue': continue
                fields={f[0]:f for f in d.fields(i)}
                label=fields.get('wrapperName',[None]*6)[5]
                if label not in variables:continue
                conditions[label].append(dict(**source,chunk=i,name=reader.name(source['key']),offset=fields['wrapperName'][2],
                    checkIfWrapperIsSet=fields.get('checkIfWrapperIsSet',[None]*6)[5],parents=parents[i]))
    return dict(counts=counts,assignments=work,conditions=conditions,generation=folder.name,snapshot=reader.info['snapshot'])

def work_cache():
    with ExitStack() as stack:
        readers={cat:stack.enter_context(Reader(current(HOME,cat))) for cat in CATS}
        folder,_=assumptions(readers)
        idx=stack.enter_context(closing(open_readonly(folder/'index.sqlite')))
        for cat in CATS:
            names={k for record in read('animation-analysis')['catalogs'][cat]['overrideGroups'] for k in record['variables']}
            data=scan_assignments(readers[cat],folder,idx,names)
            print(cat,data['counts'],{k:len(x) for k,x in data['conditions'].items()},flush=True)
            save(CACHE/(cat+'-work.zlib'),pack(data))
if __name__=='__main__' and '--work' in sys.argv:
    work_cache()
    sys.exit(0)


def gate_pairs(definition,lookup,rigs):
    """An authored join requires a matching source set, gate name and source rig."""
    out=[]
    for gate in definition['gates']:
        for body in definition['bodies']:
            for kind in ('sets','overrides'):
                for target in body.get(kind,[]):
                    idx=lookup.get((gate['animationName'],target['target']))
                    if idx is not None and rigs[idx]==body['rig']:
                        out.append((idx,dict(**gate,source=kind,setOffset=target['offset'],variables=target.get('variables',[]))))
    return out

def events(data,entry,chunk):
    """Only use the event container explicitly linked by this source animation entry."""
    fields={r[0]:r for r in data.fields(chunk)}
    event_containers={d for d,o,path,_ in data.handles if o==entry and path=='events'}
    events=[]
    for child,owner,path,at in data.handles:
        if owner not in event_containers or not path.startswith('events['):continue
        v={f[0]:f[5] for f in data.fields(child)}
        events.append(dict(chunk=child,offset=at,type=data.objects[child][0],name=v.get('eventName'),
                          frame=v.get('startFrame'),duration=v.get('durationInFrames')))
    return dict(duration=fields.get('duration',[None]*6)[5],buffer=fields.get('animBuffer',[None]*7)[6],events=events)


def record_orders(counts,orders,choices):
    """Count observed orders only for the same candidate population."""
    if len(choices)<2: return
    orders[tuple(sorted(choices))][tuple(choices)]+=1
    counts['competingDatabases']+=1

def nav_indexes(ctx,rows,lookup,rigs):
    gates=defaultdict(set)
    overrides=defaultdict(set)
    for d in ctx['definitions']:
        links=gate_pairs(d,lookup,rigs)
        for i,g in links:
            gates[d['key']].add(i)
            rows[i]['authored'].append(dict(**{k:d[k] for k in ('key','sid','ordinal','name')},chunk=0,**g))
            if g['source']=='overrides':
                overrides[d['key']].add(i)
    positions=defaultdict(dict)
    for v in ctx['nav']:
        positions[tuple(v['bits'])].setdefault(v['authored'],v)
    return gates,overrides,positions

def roles(data):
    out=defaultdict(list)
    for b in data['rigs']:
        for domain in ('animationSets','overrides'):
            for j,e in enumerate(b[domain]):
                out[b['target'],e['target']].append(dict(index=b['index'],chunk=b['chunk'],domain=domain,
                                                       ordinalInList=j,**e))
    return out

def current_scope(cat,cache,smart,rows,lookup,reader,ctx):
    counts=Counter()
    rigs=[p['sourceEntries'][0]['rig'] for p in rows]
    groups=defaultdict(list)
    for i,r in enumerate(rows):
        groups[r['animation'],rigs[i]].append(i)
        r.update(authored=[],coincident=Counter(),variantIndices=Counter(),overrideIndices=Counter(),
                 directIndices=Counter(),spatial=Counter(),localRoles=Counter(),nodeTypes=Counter())
    groupof={i:k for k,g in groups.items() for i in g}
    gates,overrides,nav=nav_indexes(ctx,rows,lookup,rigs)
    counts.update(pairs=len(rows),rigNameGroups=len(groups),competingGroups=sum(len(g)>1 for g in groups.values()),
                  authoredOverridePairs=len(set().union(*overrides.values())),navigationPositions=len(nav))
    observed=set();matched=set();competing=set();authored_positions=set()
    orders=defaultdict(Counter)
    rig_orders=defaultdict(Counter)
    overrides_at_positions=set()
    paths=defaultdict(set)
    all_companions=defaultdict(set)
    other_gates=defaultdict(dict)
    for d in ctx['definitions']:
        for g in d['gates']:
            other_gates[d['key']][g['animationName']]=g['offset']
    named=set()
    compatible=defaultdict(set)
    same_rig=defaultdict(set)
    same_rig_node={}
    for d in ctx['definitions']:
        for g in d['gates']:
            for body in d['bodies']:
                compatible[d['key']].update(groups.get((g['animationName'],body['rig']),()))
    for key,sid,ordinal,sha in smart.execute("SELECT k,sid,ordinal,sha FROM owners WHERE catalog=? ORDER BY sid,ordinal",(cat,)):
        v=unpack((cache/(sha+'.zlib')).read_bytes())
        f=dict(key=key,sid=sid,ordinal=ordinal)
        counts['smartFiles']+=1
        counts['overrideRows']+=sum(len(b['overrides']) for b in v['rigs'])
        listings=roles(v)
        grouped=defaultdict(list)
        clipids={}
        for i,clip,variant,at,digest,gate,bone in v['clips']:
            r=rows[i]
            require(digest in r['payloadDigests'],'Changed motion digest')
            r['variantIndices'][variant]+=1
            grouped[groupof[i]].append(i)
            clipids[i]=clip
            if 'gatePosition' not in r:r.update(gatePosition=gate,boneOffset=bone)
            local=listings.get((rigs[i],r['set']),[])
            if local:
                r['localRoles']['listed']+=1
                if not r.get('bodyExample') or key==CITY:
                    r['bodyExample']=dict(**f,entries=local)
                for record in local:
                    r['overrideIndices' if record['domain']=='overrides' else 'directIndices'][record['ordinalInList']]+=1
            else:
                r['localRoles']['unlisted']+=1
                r.setdefault('unlistedExample',dict(**f,clip=clip,offset=at))
        counts['clips']+=len(v['clips'])
        for k,g in grouped.items():
            require(len(g)==len(set(g)),'Repeated clip in one rig group')
            record_orders(counts,orders,g)
            for i in g:
                r=rows[i]
                r['coincident'][len(g)]+=1
                all_companions[i].update(g)
            if len(g)>1:
                competing.add(k)
        for b in v['rigs']:
            values=tuple((e['target'],tuple(e['variables'])) for e in b['overrides'])
            if len(values)>1:
                rig_orders[b['target'],tuple(sorted(values))][values]+=1
        by_pattern={}
        for j,kind,n in v['populations']:
            ids=v['patterns'][j]
            if j not in by_pattern:by_pattern[j]=Counter(ids)
            weights=by_pattern[j]
            counts['points']+=len(ids)*n
            for i,num in weights.items():
                r=rows[i]
                amount=n*num
                r['nodeTypes'][kind]+=amount
                if any(vv in weights for vv in groups[groupof[i]] if vv!=i):
                    r['spatial']['sameNodeRivalPoints']+=amount
                    counts['sameNodeRivalPoints']+=amount
        for bits,pattern,index,chunk,at in v['nodes']:
            p=tuple(bits)
            if p not in nav:continue
            observed.add(p)
            ids=set(v['patterns'][pattern])
            for target,source in nav[p].items():
                if any(rows[i]['animation'] in other_gates[target] for i in ids):
                    named.add((p,target))
                    for i in ids&compatible[target]:
                        same_rig[p,target].add(i)
                        same_rig_node.setdefault((p,target),dict(**f,index=index,chunk=chunk,offset=at))
                here=gates[target]&ids
                if not here:continue
                matched.add(p)
                authored_positions.add((p,target))
                for i in here:
                    r=rows[i]
                    paths[i].add(p)
                    if i in overrides[target]:
                        overrides_at_positions.add(p)
                    if not listings.get((rigs[i],r['set'])):
                        r['spatial']['unlistedNodeLinks']+=1
                    r.setdefault('navExample',dict(source=source,node=dict(**f,index=index,chunk=chunk,offset=at,clip=clipids[i])))
    counts.update(matchedCoordinates=len(observed),samePositionWithNamedGates=len(matched),authoredPositionLinks=len(authored_positions),
                  authoredOverridePositions=len(overrides_at_positions),groupsWithCoexistingAlternatives=len(competing))
    counts['competingPopulations']=len(orders)
    counts['orderChanges']=sum(len(p)>1 for p in orders.values())
    counts['overridePopulations']=len(rig_orders)
    counts['overrideOrderChanges']=sum(len(p)>1 for p in rig_orders.values())
    for (name,rig),g in groups.items():
        for i in g:
            r=rows[i]
            r.update(pair=i,alternatives=[j for j in g if j!=i],coexisting=[j for j in sorted(all_companions[i]) if j!=i],
                     spatialPositions=len(paths[i]))
            if paths[i]:
                counts['pairsWithSpatialSupport']+=1
            if r['localRoles']['unlisted'] and r['authored']:
                counts['unlistedPairsWithAuthoredGate']+=1
            require(sum(r['nodeTypes'].values())==r['counts'].get('points',0)+r['counts'].get('externalPoints',0),'Point total changed')
            require(sum(r['localRoles'].values())==r['matchingClips'],'Clip total changed')
            r['unlistedEverywhere']=not r['localRoles']['listed']
            if r['unlistedEverywhere']:
                counts['neverListed']+=1
                counts['neverListedWithAuthoredGate']+=bool(r['authored'])
                counts['neverListedWithSpatialSupport']+=bool(paths[i])
            if r['authored']:counts['pairsWithAuthoredGate']+=1
    detail=[dict(ids=ids,permutations=[dict(order=seq,copies=num) for seq,num in v.most_common()]) for ids,v in orders.items()]
    rig_detail=[dict(rig=k[0],slots=len(k[1]),orders=len(v),copies=sum(v.values())) for k,v in rig_orders.items()]
    gaps=[]
    for pos,sources in nav.items():
        for target,source in sources.items():
            if (pos,target) in authored_positions:continue
            reason=('missingPosition' if pos not in observed else 'gateNameMismatch' if (pos,target) not in named else 'sourceMismatch')
            counts[reason]+=1
            other=sorted(same_rig[pos,target])
            counts['unsupportedWithOtherSetOnRig']+=bool(other)
            gaps.append(dict(reason=reason,name=reader.name(target),sameRigPairs=other,node=same_rig_node.get((pos,target)),**source))
    counts['unsupportedNavigationLinks']=len(gaps)
    return counts,detail,rig_detail,gaps


def audit(cat,reader,folder,idx,smart,source,summary,lookup,cache):
    ctx=unpack((CACHE/(cat+'.zlib')).read_bytes())
    work=unpack((CACHE/(cat+'-work.zlib')).read_bytes())
    pub=smart.execute('SELECT * FROM catalogs WHERE catalog=?',(cat,)).fetchone()
    for v in [work,ctx,pub]:
        require(v['snapshot']==reader.info['snapshot']==summary['snapshot'] and v['generation']==folder.name,'Stale selection inputs')
    require(pub['version']==VERSION,'Wrong smart index')
    rows=source['pairs']
    counts,orders,rig_orders,nav_gaps=current_scope(cat,cache,smart,rows,lookup,reader,ctx)
    counts.update(authoredFiles=ctx['counts']['gameSmartObjectResource'],graphFiles=ctx['counts']['animAnimGraph'],
                  behaviorFiles=ctx['counts']['AIbehaviorResource'],workspotFiles=ctx['counts']['workWorkspotResource'],
                  navigationSectors=ctx['counts']['navigationSectors'],navigationOwners=ctx['counts']['navigationOwners'],
                  workspotAssignments=work['counts']['workspotAssignments'])
    for a,b in [('clips','clips'),('smartFiles','files'),('points','points'),('overrideRows','overrides')]:
        require(counts[a]==summary[b],'Incomplete '+a)
    def shape(row):
        block=reader.db.execute('SELECT sha FROM inspections WHERE sid=? AND ordinal=? AND k=?',
                              (row['sid'],row['ordinal'],row['key'])).fetchone()
        return Objects(folder,idx,dict(sha=block[0]))
    # A compiler can retain a gate name while using another set on that rig.
    # Check every candidate set independently for the exact named animation.
    checked={}
    for d in ctx['definitions']:
        for b in d['bodies']:
            for candidate in b.get('sets',[])+b.get('overrides',[]):
                target=candidate['target']
                if target not in checked:
                    checks=[]
                    for sid,ordinal in reader.db.execute("SELECT sid,ordinal FROM inspections WHERE k=? AND status='decoded' ORDER BY sid,ordinal",(target,)):
                        a=shape(dict(key=target,sid=sid,ordinal=ordinal))
                        require(a.objects[0][0]=='animAnimSet','Unexpected authored set type')
                        entries=[obj[1] for obj in a.objects if obj[0]=='animAnimation']
                        checks.append(dict(key=target,sid=sid,ordinal=ordinal,chunk=0,entries=len(entries),names=set(entries)))
                    checked[target]=checks
                candidate.update(name=reader.name(target),providers=[dict(key=x['key'],sid=x['sid'],ordinal=x['ordinal'],
                    chunk=0,entries=x['entries'],gateHits=[g['animationName'] for g in d['gates'] if g['animationName'] in x['names']])
                    for x in checked[target]])
    counts['authoredSetTargets']=len(checked)
    counts['authoredSetTargetsInspected']=sum(bool(a) for a in checked.values())
    counts['authoredFilesWithoutSetNameMatches']=sum(not any(x['gateHits'] for b in d['bodies']
        for a in b.get('sets',[])+b.get('overrides',[]) for x in a['providers']) and bool(d['bodies']) for d in ctx['definitions'])
    counts['pairsWithNodeRivals']=sum(bool(p['spatial']['sameNodeRivalPoints']) for p in rows)
    counts['animationNamesWithGraphClip']=sum('animAnimNode_SkAnim.animation' in ctx['graph'].get(n,{}).get('hits',{})
        for n in set(p['animation'] for p in rows))
    layouts={}
    for p in rows:
        key=p['set']
        require(len(p['sourceEntries'])==1,'Ambiguous source')
        src=p['sourceEntries'][0]
        if key not in layouts: layouts[key]=shape(dict(**src,key=key))
        x=layouts[key]
        require(x.objects[src['chunk']][1]==p['animation'],'Wrong animation')
        p['timeline']=events(x,src['entryChunk'],src['chunk'])
        counts['pairsWithEvents']+=bool(p['timeline']['events'])
        counts['eventFields']+=len(p['timeline']['events'])
        counts['pairsWithOverride']=counts['pairsWithOverride']+bool(p['overrideVariables'])
    groups=defaultdict(Counter);examples={}
    for row in work['assignments']:
        if row.get('target') not in layouts:
            continue
        key=row['target'],row['rig']
        group=tuple(row['variables']),row['priority']
        row['name']=reader.name(row['key'])
        groups[key][group]+=1
        examples.setdefault((key,group),row)
        counts['workspotRowsWithSmartSet']+=1
    for p in rows:
        key=p['set'],p['sourceEntries'][0]['rig']
        candidates=groups[key]
        p['workspots']=[dict(**examples[key,g],matches=n,overrideMatch=list(g[0]) in p['overrideVariables']) for g,n in candidates.most_common()]
        if p['workspots']:counts['pairsWithWorkspot']+=1
        priorities=set()
        for v in p['workspots']:
            if v['overrideMatch'] and v['priority'] is not None:priorities.add(v['priority'])
        if priorities:counts['pairsWithPriorityHint']+=1
        if len(priorities)>1:counts['pairsWithDifferentPriorities']+=1
    variables=sorted({k for row in summary['overrideGroups'] for k in row['variables']})
    graph=ctx['graph']
    counts['variables']=len(variables)
    counts['variablesWithWorkspot']=sum('workWorkspotTree.finalAnimsets[].animations.gameplay[].variableNames[]' in graph.get(v,{}).get('hits',{}) for v in variables)
    counts['variablesWithWrapper']=sum('animAnimNode_WrapperValue.wrapperNames[]' in graph.get(v,{}).get('hits',{}) for v in variables)
    counts['variablesWithTransition']=len(work['conditions'])
    counts['transitionConditions']=sum(map(len,work['conditions'].values()))
    for gap in source['rigGaps']:
        d=shape(gap)
        gap['animations']=[dict(name=d.objects[i][1],chunk=i,offset=d.objects[i][4]) for i,o in enumerate(d.objects) if o[0]=='animAnimation']
        gap['users']=reader.db.execute("SELECT count(*) FROM edges INDEXED BY by_target WHERE dst=? AND label='h'",(gap['key'],)).fetchone()[0]
        counts['setsWithoutRig' if not gap.get('rig') else 'setsWithMissingRig']+=1
        counts[('omittedRig' if not gap.get('rig') else 'missingRig')+('PopulatedSets' if gap['animations'] else 'EmptySets')]+=1
        counts['animationEntriesWithMissingRig']+=len(gap['animations'])
    misses=Counter()
    for row in rows:
        if row['unlistedEverywhere'] and not row['authored']:
            misses[row['set']]+=1
            choices=[]
            for d in ctx['definitions']:
                for g in d['gates']:
                    if g['animationName']!=row['animation']:continue
                    for b in d['bodies']:
                        if b['rig']!=row['sourceEntries'][0]['rig']:continue
                        for option in b.get('sets',[])+b.get('overrides',[]):
                            choices.append(dict(key=d['key'],name=d['name'],chunk=0,sid=d['sid'],ordinal=d['ordinal'],
                                                setName=reader.name(option['target']),target=option['target'],offset=option['offset']))
            row['differentAuthoredSets']=choices
            counts['otherSetOnMatchingGate']+=bool(choices)
    counts['unlistedWithoutGateSets']=len(misses)
    counts['authoredGates']=sum(len(d['gates']) for d in ctx['definitions'])
    counts['authoredOverrideRows']=sum(len(b.get('overrides',[])) for d in ctx['definitions'] for b in d['bodies'])
    counts['authoredCopiesWithOverrides']=sum(any(b.get('overrides') for b in d['bodies']) for d in ctx['definitions'])
    for key in ('orderChanges','overrideOrderChanges','omittedRigEmptySets','omittedRigPopulatedSets','neverListedWithSpatialSupport'):
        counts.setdefault(key,0)
    require(len(work['conditions'])<=len(variables) and work['counts']['animAnimGraph']==counts['graphFiles']
            and work['counts']['workWorkspotResource']==counts['workspotFiles'],'Incomplete context scan')
    print(cat,dict(counts),flush=True)
    summary=dict(snapshot=ctx['snapshot'],counts=counts,inputs=ctx['counts'],conditions={k:dict(Counter(
        str(v['checkIfWrapperIsSet']) if v['checkIfWrapperIsSet'] is not None else 'omitted' for v in vals)) for k,vals in work['conditions'].items()})
    data=dict(**summary,rows=rows,variables=variables,fields=graph,transitions=work['conditions'],rigGaps=source['rigGaps'],
              unsupportedNavigationLinks=nav_gaps,clipOrders=orders,overrideOrderGroups=rig_orders,authored=ctx['definitions'])
    return summary,data

def main():
    if sys.argv[1:] not in ([],['--refresh']): raise SystemExit('Use --refresh for fresh context data.')
    refresh='--refresh' in sys.argv
    source,summary,lookup=collection()
    cache=setup(lookup,refresh)
    if refresh or not all((CACHE/(c+'.zlib')).exists() for c in CATS): context_cache()
    if refresh or not all((CACHE/(c+'-work.zlib')).exists() for c in CATS):work_cache()
    with ExitStack() as stack:
        readers={cat:stack.enter_context(Reader(current(HOME,cat))) for cat in CATS}
        folder,_=assumptions(readers)
        require(folder.name==source['generation']==summary['generation'],'Stale animation analysis')
        idx=stack.enter_context(closing(open_readonly(folder/'index.sqlite')))
        smart=stack.enter_context(closing(open_readonly(BASE/'smart.sqlite')))
        data=dict(generation=folder.name,version=VERSION_ID,catalogs={})
        output=dict(generation=folder.name,version=VERSION_ID,catalogs={},
                   limits='Matching names and set IDs, exact coordinates and stored ordering constrain choices. Actual animation selection, runtime priority and behavior are unobserved.')
        for cat in CATS:
            output['catalogs'][cat],data['catalogs'][cat]=audit(cat,readers[cat],folder,idx,smart,source['catalogs'][cat],summary['catalogs'][cat],lookup,cache)
        raw=compact(data).encode()
        output['detailsSha256']=sha256(raw).hexdigest()
        require(assumptions(readers)[0]==folder and all(current(HOME,c).stem==c+'-'+readers[c].info['snapshot'] for c in CATS),'Catalog changed')
        save(ROOT/'artifacts/animation-semantics.json',raw)
        save(ROOT/'planning/animation-semantics.json',(json.dumps(output,indent=2)+'\n').encode())
        render(raw)

def render(raw):
    from edgedb.hud import stylesheet
    page=(ROOT/'tools/animation_semantics.html').read_text('utf8')
    page=page.replace('/*HUD*/',stylesheet()).replace('/*DATA*/',raw.decode().replace('<',r'\u003c'))
    save(ROOT/'artifacts/AnimationSemantics.html',page.encode())

if __name__=='__main__': main()

