"""Verify donor references against typed compiled uses and physical owners."""
from collections import Counter,defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import argparse,json,sys,zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import DEST,ROOTS,verified,first_block,payload,stamp,package_slots,read_package
from edgedb.storage import current,HOME,open_readonly
from edgedb.packages import APPEARANCE,ENTITY
from edgedb.structures import Objects
from edgedb.names import depot_id
from tools.impact_components import scalars,require
from struct import unpack_from

REPORT=ROOT/'planning/trace-donor.json'
COVER='depot:628304274119368619'
ACT='depot:4960121789495904435'
SMG='depot:5562996267941259776'


def path(db,k):
    rows=[r[0]for r in db.execute('SELECT DISTINCT name FROM names WHERE k=?',(k,))]
    return rows[0]if len(rows)==1 else None


def targets():
    names=[r'base\animations\anim_motion_database\cover_action.csv',
           r'base\animations\cyberware\mantisblade\mantisblade_01_enemy_face.anims',
           r'base\animations\weapon\one_handed_blunt\face_one_handed_blunt_dildo_finisher.anims']
    suffixes=['01','02','03','04','05','06','back_01','left_01','right_01']
    rows=[dict(key='depot:'+depot_id(v),path=v)for v in names]
    for suffix in suffixes:
        name=r'base\fx\characters\npc\kerenzikov\ch_kerenzikov_dodge_'+suffix+'.effect'
        label='kerenzikov_dodge_'+('dodge_' if suffix=='back_01' else '')+suffix
        rows.append(dict(key='depot:'+depot_id(name),path=name,label=label))
    return dict(absent=rows)


def outside(index,folder,pac):
    """Find inner entity templates and appearances beyond the package index."""
    done={k for k, in pac.execute('SELECT DISTINCT sha FROM owners')}
    hosts={}
    kinds=Counter()
    shard=None
    stream=None
    try:
        for r in index.execute('SELECT sha,root,meta,length,shard FROM records ORDER BY shard,meta'):
            if r['sha'] in done:continue
            if r['shard']!=shard:
                if stream:stream.close()
                shard=r['shard']
                stream=(folder/(str(shard)+'.bin')).open('rb')
            stream.seek(r['meta'])
            raw=zlib.decompress(stream.read(r['length']))
            if b'entEntityTemplate'not in raw and b'appearanceAppearanceDefinition'not in raw:continue
            matches=sum(o[0]in (ENTITY,APPEARANCE) for o in json.loads(raw)[0])
            if matches:
                hosts[r['sha']]=r['root']
                kinds[r['root']]+=1
    finally:
        if stream:stream.close()
    print('Additional layouts',dict(kinds),flush=True)
    return hosts


def stock_packs(cat,db,external):
    sources={r['id']:r for r in db.execute('SELECT * FROM sources')}
    query="""SELECT p.*,i.sha FROM providers p JOIN inspections i USING(sid,ordinal)
             WHERE i.sha IS NOT NULL ORDER BY p.sid,p.ordinal"""
    planned=defaultdict(list)
    for row in db.execute(query):
        if row['sha'] in external:planned[row['sid']].append(row)
    for sid,providers in planned.items():
        src=sources[sid]
        p=ROOTS[cat]/'archive/pc'/src['name']
        state=json.loads(src['stamp'])
        require(stamp(p)==state,'Stock archive changed')
        arc=verified(p,src['header'],src['idx'],src['total'],tuple(state))
        with p.open('rb') as stream:
            for row in providers:
                head=first_block(stream,arc,row)
                require(sha256(head).hexdigest()==row['sha'],'Inner owner header changed')
                yield stream,arc,row,package_slots(head)
        require(stamp(p)==state,'Archive changed during read')

def effect_event(data,desc):
    base='compiledEffectInfo.'
    def section(name,stride):
        at,size=desc[base+name]
        n=unpack_from('<I',data,at)[0]
        require(n==1 and size==4+n*stride,'Unexpected compiled placement cardinality')
        return at+4
    tag=section('placementTags',2)
    pos=section('relativePositions',12)
    rot=section('relativeRotations',16)
    at=section('placementInfos',4)
    eventAt=section('eventsSortedByRUID',32)
    event,placement,component,flags=unpack_from('<QQQB',data,eventAt)
    tagName=next(scalars(data,[(0,'tag','CName',tag,2)]))[2]
    return (str(event),placement,component,flags,tagName,*unpack_from('<4B',data,at),
            *unpack_from('<3f',data,pos),*unpack_from('<4f',data,rot)),eventAt


def indexed(db,pac,cat,targets,fx):
    sql="""SELECT o.sid,o.ordinal,o.k,o.sha AS head,p.id,p.chunk,p.sha,p.buffer,p.raw,p.pointer,
           u.target,u.occurrences FROM uses u JOIN packages p ON p.id=u.package
           JOIN owners o INDEXED BY owner_result ON o.result=p.result
           WHERE o.catalog=? AND u.target IN (%s) ORDER BY o.sid,o.ordinal,p.chunk,u.target"""%','.join('?'for _ in targets)
    params=[cat]+[int(k[6:])-2**63 for k in targets]
    groups=defaultdict(dict)
    for r in pac.execute(sql,params):
        groups[r['sid'],r['ordinal'],r['id']]['depot:'+str(r['target']+2**63)]=r
    sources={r['id']:r for r in db.execute('SELECT * FROM sources')}
    sid=-1
    stream=None
    file=None
    state=None
    try:
        for (curr,ordinal,pid),used in groups.items():
            data=None
            row=next(iter(used.values()))
            if COVER in used or fx&used.keys():
                if curr!=sid:
                    if stream:
                        stream.close()
                        require(stamp(file)==state,'Archive changed')
                    sid=curr
                    src=sources[sid]
                    file=ROOTS[cat]/'archive/pc'/src['name']
                    state=json.loads(src['stamp'])
                    require(stamp(file)==state,'Controller archive changed')
                    arc=verified(file,src['header'],src['idx'],src['total'],tuple(state))
                    stream=file.open('rb')
                provider=db.execute('SELECT * FROM providers WHERE k=? AND sid=? AND ordinal=?',(row['k'],sid,ordinal)).fetchone()
                require(row['k']==provider['k'],'Unexpected package owner')
                head=first_block(stream,arc,provider)
                require(sha256(head).hexdigest()==row['head'],'Changed controller header')
                slot,=[s for s in package_slots(head)if s['chunk']==row['chunk']]
                data=payload(stream,arc,provider,slot)
                require(sha256(data).hexdigest()==row['sha'],'Changed controller data')
            blob=pac.execute('SELECT payload FROM packages WHERE id=?',(pid,)).fetchone()[0]
            package=json.loads(zlib.decompress(blob))
            require(not package['unboundImports'],'Unaccounted package imports')
            host=dict(sid=curr,ordinal=ordinal,key=row['k'],chunk=row['chunk'],pid=pid,buffer=row['buffer'],sha=row['sha'])
            yield host,package,data,{k:v['occurrences']for k,v in used.items()}
    finally:
        if stream:
            stream.close()
            require(stamp(file)==state,'Controller archive changed at end')


def visit(cat,stock,pac,ref,prior,external):
    targets={r['key']:r for r in prior['absent']}
    fx={k for k,r in targets.items()if 'label'in r}
    require(all(not stock.execute('SELECT 1 FROM providers WHERE k=?',(k,)).fetchone()for k in targets),'New provider')
    outer=defaultdict(list)
    stats={k:Counter()for k in targets}
    kinds={k:Counter()for k in targets}
    examples={}
    profiles=Counter()
    labels=Counter()
    controllers=Counter()
    coverage=Counter()
    extras=[]
    supplemental=Counter()
    for k in targets:
        for r in ref.execute('SELECT * FROM slot WHERE cat=? AND k=? ORDER BY sid,ordinal,pos',(cat,k)):
            stats[k]['outerImports']+=1
            for chunk,field,at,kind in json.loads(r['bindings']):
                require(field.startswith('resolvedDependencies[') and kind=='raRef:CResource','New direct outer use')
                outer[k,r['sid'],r['ordinal'],chunk].append(dict(field=field,at=at,importIndex=r['pos']))
                stats[k]['dependencyFields']+=1

    def one(host,t,data,expected,source):
        resources={j:r['target']for j,r in enumerate(t['imports'])}
        cases=[r for r in t['references']if resources[r['import']]in targets]
        require(Counter(resources[r['import']]for r in cases)==expected,'Typed field total drifted')
        selected={r['index']for r in cases}
        fields=defaultdict(dict)
        if data is not None:
            for obj,name,_,at,size in t['descriptors']:
                if obj in selected:fields[obj][name]=(at,size)
        paired=set()
        hit=[]
        for r in cases:
            i=r['index']
            obj=t['objects'][i]
            key=resources[r['import']]
            imp=t['imports'][r['import']]
            count=stats[key]
            count['compiledFields']+=1
            count['syncFields']+=int(imp['sync'])
            count[source]+=1
            kinds[key][obj['type']+'.'+r['field']]+=1
            proof=dict(host=host,component=i,kind=obj['type'],field=r['field'],at=r['offset'],
                       importIndex=r['import'],importAt=imp['offset'],sync=imp['sync'])
            pair=key,host['sid'],host['ordinal'],host['chunk']
            if pair in outer:
                if pair not in paired:
                    paired.add(pair)
                    count['pairedDependencies']+=len(outer[pair])
                    proof['dependency']=outer[pair]
                else:count['sharedImports']+=1
            else:
                count['standaloneFields']+=1
            if key==COVER:
                prefix=r['field'].rpartition('.')[0]+'.'
                nameAt=fields[i][prefix+'name'][0]
                cname=next(scalars(data,[(i,'entry','CName',nameAt,2)]))[2]
                refs={x['field']:resources[x['import']]for x in t['references']if x['index']==i}
                require(cname=='CoverAction'and imp['sync']and not refs.get(prefix+'overrideAnimDatabase'),'CSV entry changed')
                proof.update(collectionName=cname,nameAt=nameAt,database=refs['actionAnimDatabaseRef'])
                controllers[refs['actionAnimDatabaseRef']]+=1
                if any(field.endswith('.overrideAnimDatabase')for field in refs):count['otherOverrides']+=1
            elif key in fx:
                labelAt=fields[i]['effectName'][0]
                label=next(scalars(data,[(i,'label','CName',labelAt,2)]))[2]
                require(label==targets[key]['label'],'Effect descriptor label changed')
                handle,=[h for h in t['handles']if h['object']==i]
                parent=t['objects'][handle['index']]
                require(parent['root']and parent['type']=='entEffectSpawnerComponent','Changed effect spawner')
                profile,eventAt=effect_event(data,fields[i])
                profiles[profile]+=1
                labels[label]+=1
                proof.update(label=label,labelAt=labelAt,spawner=handle['index'],handle=handle['field'],
                             handleAt=handle['offset'],eventAt=eventAt,ruid=profile[0])
            else:
                require(r['type']=='raRef:animAnimSet','Unsupported facial reference')
                if not pair in outer and not host.get('world'):
                    if count['standaloneFields']<=12:extras.append(dict(target=key,**proof))
            examples.setdefault(key,proof)
            if host.get('world'):hit.append(dict(target=key,**proof))
        for pair in paired:del outer[pair]
        if hit:extras.extend(hit)

    for host,t,data,expected in indexed(stock,pac,cat,targets,fx):
        one(host,t,data,expected,'indexedFields')
    print(cat,'controller profiles',profiles,'choices',controllers,flush=True)
    for stream,arc,row,slots in stock_packs(cat,stock,external):
        kind=external[row['sha']]
        coverage[kind]+=1
        for slot in slots:
            data=payload(stream,arc,row,slot)
            t=read_package(data,slot['owner'],authored=slot.get('authored'))
            supplemental['packages']+=1
            supplemental['imports']+=len(t['imports'])
            relevant={j for j,x in enumerate(t['imports'])if x['target']in targets}
            if not relevant:continue
            uses=[r['import']for r in t['references']if r['import']in relevant]
            require(set(uses)==relevant,'Unbound embedded pilot use')
            host=dict(sid=row['sid'],ordinal=row['ordinal'],key=row['k'],chunk=slot['chunk'],buffer=slot['buffer'],
                      sha=sha256(data).hexdigest(),world=kind)
            one(host,t,data,Counter(t['imports'][j]['target']for j in uses),'worldFields')
    require(not outer,'Unpaired resolvedDependencies slots')
    require(len(profiles)==1,'Distinct dodge placement profiles require review')
    profile=next(iter(profiles))
    effect=dict(ruid=profile[0],placementMask=profile[1],componentMask=profile[2],eventFlags=profile[3],
            tag=profile[4],indices=list(profile[5:8]),placementFlags=profile[8],
            position=list(profile[9:12]),rotation=list(profile[12:16]),uses=sum(profiles.values()))
    rows=[]
    for k,r in targets.items():
        counts=stats[k]
        for col in ('outerImports','dependencyFields','pairedDependencies','standaloneFields','sharedImports','worldFields'):
            counts[col]+=0
        rows.append(dict(key=k,path=r['path'],counts=dict(counts),fields=dict(kinds[k]),example=examples[k]))
    return dict(rows=rows,profile=effect,controllers=dict(controllers),extraBindings=extras,
                outside=dict(physicalHosts=coverage,**supplemental))

def load_graph(stock,idx,folder,key):
    copies=list(stock.execute('SELECT * FROM inspections WHERE k=? ORDER BY sid,ordinal',(key,)))
    require(len({r['sha']for r in copies})==1,'Missing or ambiguous layout')
    row=copies[0]
    obj=Objects(folder,idx,row)
    links=dict(stock.execute("SELECT pos,dst FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h'",
                             (key,row['sid'],row['ordinal'])))
    return obj,links,dict(key=key,sid=row['sid'],ordinal=row['ordinal'],sha=row['sha'],name=path(stock,key),copies=len(copies))


def cover(cat,stock,idx,folder,anim):
    obj,_,source=load_graph(stock,idx,folder,ACT)
    fields={f[0]:f for f in obj.fields(0)}
    names=defaultdict(list)
    for field,f in fields.items():
        if field.endswith('.animFeatureName')and f[5].startswith('Cover'):
            start=field.split('.')[0]+'.'
            clip=fields[start+'animationData.animationName']
            names[clip[5]].append(dict(feature=f[5],at=f[2],clipAt=clip[2]))
    require(len(names)==80 and sum(map(len,names.values()))==114,'Cover database changed')
    links=[]
    for k, in stock.execute("SELECT DISTINCT src FROM edges WHERE dst=? AND label='h' ORDER BY src",(ACT,)):
        if not (path(stock,k)or '').endswith('.workspot'):continue
        ob,imports,record=load_graph(stock,idx,folder,k)
        root={f[0]:f for f in ob.fields(0)}
        tree=root['workspotTree'][6]
        steps=[]
        for j,o in enumerate(ob.objects):
            refs={f[0]:f for f in ob.fields(j)}
            if 'actionAnimDatabaseRef'in refs:
                ref=refs['actionAnimDatabaseRef']
                if imports[ref[6]]==ACT:
                    steps.append(dict(chunk=j,kind=o[0],at=ref[2],feature=refs['animFeatureName'][5]))
        rigs=[]
        fields={t[0]:t for t in ob.fields(tree)}
        for tag,t in fields.items():
            if not (tag.startswith('finalAnimsets[') and tag.endswith('.rig')):continue
            prefix=tag[:-3]+'animations.gameplay['
            rig=imports[t[6]]
            choices=[]
            hits=set()
            plain=set()
            for label,ref in fields.items():
                if not (label.startswith(prefix) and label.endswith('.animSet')):continue
                start=label[:-7]
                conditions=[f[5]for key,f in fields.items() if key.startswith(start+'variableNames[')]
                priority=fields.get(start+'priority')
                key=imports[ref[6]]
                clips=[]
                for phys in anim['catalogs'][cat]['sets'].get(key,[]):
                    if phys['rig']!=rig:continue
                    for name,chunk,at,_,_,_ in anim['shapes'][phys['sha']][0]:
                        if name not in names:continue
                        hits.add(name)
                        if not conditions:plain.add(name)
                        clips.append([name,chunk,at])
                if clips:
                    choices.append(dict(field=label,at=ref[2],key=key,priority=priority[5]if priority else None,
                                        variables=conditions,clips=clips))
            rigs.append(dict(rig=rig,name=path(stock,rig),rigAt=t[2],matched=len(hits),
                             withoutListedVariables=len(plain),slots=choices))
        links.append(dict(**record,tree=tree,treeAt=root['workspotTree'][2],steps=steps,rigs=rigs))
    require(len(links)==2,'Cover workspot scope changed')
    return dict(database=source,names=dict(names),workspots=links)


def event_scan(folder,index):
    ids=defaultdict(list)
    effects=set()
    for r in index.execute("SELECT sha FROM records WHERE root='worldEffect' ORDER BY shard,meta"):
        ob=Objects(folder,index,r)
        effects.add(r['sha'])
        for chunk,o in enumerate(ob.objects):
            if not o[0].startswith('effectTrackItem'):continue
            for f in ob.fields(chunk):
                if f[0]=='ruid'and f[1]=='CRUID':
                    ids[f[5]].append((r['sha'],chunk,f[2]))
    return effects,ids


def particles(stock,idx,folder,scan,ruid):
    effects,ids=scan
    layouts=defaultdict(list)
    for row in stock.execute('SELECT k,sid,ordinal,sha FROM inspections WHERE sha IS NOT NULL'):
        if row['sha']in effects:layouts[row['sha']].append(row['k'])
    matched=[(k,j,at)for h,j,at in ids[ruid]for k in layouts[h]]
    require(len(matched)==1,'RUID candidate scope differs')
    k,j,at=matched[0]
    ob,imports,row=load_graph(stock,idx,folder,k)
    f={t[0]:t for t in ob.fields(j)}
    root={t[0]:t for t in ob.fields(0)}
    require(root['events[0]'][6]==j and root['events'][5]=='1'and f['ruid'][5]==ruid,
            'RUID is not in the root effect event list')
    imp=f['particleSystem'][6]
    particle,=[chunk for i,chunk,_ in ob.embedded if i==imp]
    require(ob.objects[particle][0]=='CParticleSystem','Unexpected embedded particle')
    materials=[]
    for c,o in enumerate(ob.objects):
        for field,kind,offset,_,mode,_,slot in ob.fields(c):
            if mode!='import' or slot==imp:continue
            key=imports[slot]
            providers=stock.execute('SELECT count(*) FROM providers WHERE k=?',(key,)).fetchone()[0]
            materials.append(dict(key=key,name=path(stock,key),providers=providers,chunk=c,field=field,at=offset))
    require(len(materials)==3 and all(m['providers']for m in materials),'Effect inputs changed')
    return dict(**row,layouts=len(layouts),events=sum(h in layouts for values in ids.values()for h,_,_ in values),
                matchingEvents=len(matched),chunk=j,ruid=ruid,at=at,rootEventAt=root['events[0]'][2],
                duration=f['timeDuration'][5],particleChunk=particle,particleAt=f['particleSystem'][2],imports=materials)

def assemble(cat,db,folder,idx,prior,signals,anim,snapshot):
    require(current(HOME,cat).stem==cat+'-'+snapshot,'Snapshot changed')
    event=particles(db,idx,folder,signals,prior['profile']['ruid'])
    work=cover(cat,db,idx,folder,anim)
    counts=Counter()
    for r in prior['rows']:
        counts.update(r['counts'])
    counts.update(paths=len(prior['rows']),exactProviders=0,controllers=sum(prior['controllers'].values()),
                  dodgeDescriptors=prior['profile']['uses'],matchingEffectEvents=event['matchingEvents'],
                  worldPackages=prior['outside']['packages'],worldHosts=sum(prior['outside']['physicalHosts'].values()),
                  coverWorkspots=len(work['workspots']),coverNames=len(work['names']),
                  completeRigGroups=sum(g['matched']==len(work['names'])for w in work['workspots']for g in w['rigs']))
    counts['faceFields']=counts['compiledFields']-counts['controllers']-counts['dodgeDescriptors']
    counts['unpairedDependencies']=counts['dependencyFields']-counts['pairedDependencies']
    require(counts['paths']==12 and counts['completeRigGroups']==6,'Scope drift')
    require(counts['controllers']==counts['syncFields'],'Synchronous assignment changed')
    require(counts['compiledFields']==counts['pairedDependencies']+counts['standaloneFields']+counts['sharedImports'],
            'Reference totals do not reconcile')
    text=(f"All {counts['dependencyFields']:,} facial dependency fields have matching typed uses. "
          f"{counts['dodgeDescriptors']:,} dodge descriptors share one event ID with one supplied particle track. "
          'Both cover workspots list every requested clip on three rigs. All 12 original resource IDs remain absent.')
    findings=[
        dict(title='Facial animation fields',detail=(
            f"{counts['faceFields']:,} compiled animation-set fields include {counts['worldFields']} recovered inside cooked prefabs. "
            'All outer dependency fields reconcile within the same physical owner and chunk. No list-only entry remains.')),
        dict(title='One shared particle event',detail=(
            f"{event['name']} contains the only matching track ID among {event['events']:,} effect track identifiers. "
            'All nine descriptors preserve the same Hips placement. The shared event identifies a related definition. '
            'It does not redirect the missing paths.')),
        dict(title='Cover workspots',detail=(
            f"All {counts['controllers']:,} CoverAction entries have a synchronous table import with no same-entry override. "
            'Two cover workspots directly reference a separate action database. Each lists all 80 clip names on three matching rigs '
            'before checking slot variables. The massive rig has one name.'))]
    examples=[dict(title='Shipped particle event',id=event['key'],key=event['key'],
                   detail=f"Event {event['ruid']} in chunk {event['chunk']} points to embedded particle system {event['particleChunk']}. "
                          f"The duration is {event['duration']} seconds. All three external resource IDs have providers.")]
    for w in work['workspots']:
        examples.append(dict(title=w['name'],id=w['key'],key=w['key'],
            detail=f"{len(w['steps'])} typed uses of the normal action database. Matching names by rig are "+
            ', '.join(str(t['matched'])for t in w['rigs'])+'.'))
    for r in prior['rows']:
        host=r['example']['host']
        host['name']=path(db,host['key'])
    for r in prior['extraBindings']:
        r['host']['name']=path(db,r['host']['key'])
    return dict(snapshot=snapshot,counts=dict(counts),summary=text,findings=findings,examples=examples,
                **prior,event=event,cover=work)


def build():
    from edgedb.smart import unpack
    pub=json.loads((DEST/'current.json').read_bytes())
    folder=DEST/pub['generation']
    result=dict(version='trace-donor-1',generation=folder.name,catalogs={})
    with closing(open_readonly(folder/'index.sqlite'))as idx, closing(open_readonly(DEST/'packages.sqlite'))as pac, \
         closing(open_readonly(DEST/'repair-refs.sqlite'))as ref:
        external=outside(idx,folder,pac)
        signals=event_scan(folder,idx)
        anim=unpack((DEST/'animation-sets.zlib').read_bytes())
        require(anim['generation']==folder.name,'Animation source changed')
        for cat in ROOTS:
            snapshot=pub['catalogs'][cat]['snapshot']
            require({x for x, in pac.execute('SELECT DISTINCT snapshot FROM owners WHERE catalog=?',(cat,))}=={snapshot},
                    'Package snapshot mismatch')
            with closing(open_readonly(current(HOME,cat)))as db:
                data=visit(cat,db,pac,ref,targets(),external)
                item=assemble(cat,db,folder,idx,data,signals,anim,snapshot)
                print(cat,item['summary'],flush=True)
                result['catalogs'][cat]=item
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    report=build()
    if args.check:
        require(report==json.loads(REPORT.read_bytes()),'Donor report drift')
    else:
        stage=REPORT.with_suffix('.pending')
        stage.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')
        stage.replace(REPORT)

