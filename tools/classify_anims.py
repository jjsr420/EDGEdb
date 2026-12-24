"""Classify the 2.51 missing animation keys without changing native selection or game data."""
from collections import Counter,defaultdict
from contextlib import ExitStack,closing
from functools import lru_cache
import json
from pathlib import Path
import re,sys,zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,open_readonly,current
from edgedb.structures import Objects
from edgedb.names import depot_id

CAT='stock251'
P=HOME/'structures'
PLAN=ROOT/'planning'
OUT=PLAN/'classify-anims.json'
DRONE='depot:16276890957210087814'
ACTOR=re.compile(r'(actors|playerActors)\[(\d+)\]\.(voicetagId\.id|lipsyncAnimSet\.id|actorId\.id)')
LOCAL=re.compile(r'resouresReferences\.lipsyncAnimSets\[(\d+)\]\.(asyncRefLipsyncAnimSet|lipsyncAnimSet)')


def need(ok,why):
    if not ok:
        raise ValueError(why)


def report(name):
    return json.loads((PLAN/(name+'.json')).read_bytes())


def read_scene(obj):
    actors=defaultdict(dict)
    slots={}
    count=0
    for field,typ,at,size,mode,value,slot in obj.fields(0):
        match=ACTOR.fullmatch(field)
        if match:
            actors[match[1],int(match[2])][match[3]]=(value,at)
        elif field=='resouresReferences.lipsyncAnimSets':
            count=int(value)
        elif mode=='import':
            match=LOCAL.fullmatch(field)
            if match:
                slots[int(match[1]),match[2]]=(slot,at)
    return actors,count,slots


def clip_evidence(events):
    # Count event-to-line links, separately from unique screenplay lines.
    results=defaultdict(Counter)
    for r in events.execute("""SELECT sid,ordinal,actor,direct FROM uses
            WHERE cat=? AND role IN ('primary','additional')""",(CAT,)):
        item=results[r['sid'],r['ordinal'],r['actor']]
        item['links']+=1
        item['direct']+=bool(r['direct'])
    return results


def scene_rows(stock,idx,folder,li,events,versions,mapping,nodes):
    witnessed={r['k']:r for r in events.execute('SELECT * FROM classification WHERE cat=?',(CAT,))}
    clips=clip_evidence(events)
    actual={}
    scene_keys=set()
    for m in li.execute('SELECT * FROM mapping WHERE cat=? ORDER BY entry,tagByte',(CAT,)):
        scene_keys.add(m['scene'])
        actual.setdefault((m['scene'],m['voice']),m)
    by_actor=defaultdict(dict)
    by_sha=defaultdict(list)
    for a in li.execute('SELECT * FROM actor WHERE cat=? ORDER BY sid,ordinal,actor',(CAT,)):
        g=by_actor[a['sid'],a['ordinal']]
        need(a['actor'] not in g,'Actor alias')
        g[a['actor']]=a
    for (sid,ordinal),group in by_actor.items():
        src,sha=stock.execute('SELECT k,sha FROM inspections WHERE sid=? AND ordinal=?',(sid,ordinal)).fetchone()
        by_sha[sha].append((src,sid,ordinal,group))
    originalSlots={(sid,ordinal,pos):key for key in witnessed for _,sid,ordinal,pos,_,_ in nodes[key]['slots']}
    need(witnessed.keys()==mapping['byID'].keys(),'Scene ID set changed')
    hist=Counter()
    rows=defaultdict(list)
    requested=defaultdict(Counter)
    foreign={}
    roles=Counter()
    for sha, in idx.execute("SELECT sha FROM records WHERE root='scnSceneResource' ORDER BY shard,meta"):
        if sha not in by_sha:
            continue
        actors,size,slots=read_scene(Objects(folder,idx,dict(sha=sha)))
        for src,sid,ordinal,group in by_sha.pop(sha):
            matched=set()
            for (role,index),f in sorted(actors.items()):
                actor=int(f.get('actorId.id',(index,))[0])
                voice,voice_at=f.get('voicetagId.id',('0',None))
                slot=int(f.get('lipsyncAnimSet.id',(0xffffffff,))[0])
                if voice=='0' or slot==0xffffffff:
                    hist['skipped']+=1
                    continue
                a=group.get(actor)
                if a is None:
                    declared=slots.get((slot,'asyncRefLipsyncAnimSet'))
                    mapped=actual.get((src,voice))
                    need(declared and mapped and mapped['present'] and
                         stock.execute('''SELECT 1 FROM edges JOIN providers ON providers.k=edges.dst
                               WHERE src=? AND edges.sid=? AND edges.ordinal=? AND pos=? AND verb='imports' LIMIT 1''',
                               (src,sid,ordinal,declared[0])).fetchone(),'Unclassified eligible actor')
                    hist['otherActorRows']+=1
                    continue
                need(actor not in matched and (src,slot,voice,voice_at)==(a['src'],a['slot'],a['voice'],a['voiceByte']),
                     'Actor identity changed')
                matched.add(actor)
                key=a['k']
                declared=slots.get((slot,'asyncRefLipsyncAnimSet'))
                need(declared and declared[1]==a['slotByte'] and originalSlots[sid,ordinal,declared[0]]==key,'Local array binding changed')
                m=actual.get((src,voice))
                outcome=('presentUses' if m['present'] else 'absentUses') if m else ('voiceMiss' if src in scene_keys else 'sceneMiss')
                need((m['provider'] if m else None)==a['provider'],'Mapped key changed')
                choice=slots.get((index,'asyncRefLipsyncAnimSet')) or slots.get((index,'lipsyncAnimSet'))
                target=None
                if choice:
                    target=originalSlots.get((sid,ordinal,choice[0]))
                    if target is None:
                        result=stock.execute("""SELECT dst FROM edges WHERE src=? AND sid=? AND ordinal=? AND pos=?
                                AND verb='imports'""",(src,sid,ordinal,choice[0])).fetchone()
                        need(result is not None,'Invalid local fallback slot')
                        target=result[0]
                if target is None:
                    local='outOfRange' if index>=size else 'empty'
                elif target==key:
                    local='sameMissing'
                elif target in nodes:
                    local='differentMissing'
                else:
                    need(stock.execute('SELECT 1 FROM providers WHERE k=? LIMIT 1',(target,)).fetchone(),'Unknown fallback')
                    local='differentSupplied'
                link=clips[sid,ordinal,actor]
                group_name='player' if role=='playerActors' else 'actor'
                detail=dict(scene=src,sid=sid,ordinal=ordinal,role=group_name,index=index,actor=actor,voice=voice,
                            name=a['label'],slot=slot,slotAt=a['slotByte'],lookup=outcome,local=local)
                if target and target!=key:
                    detail['localKey']=target
                if local=='differentSupplied':
                    peer=actors.get(('actors',index))
                    need(role=='playerActors' and peer and int(peer['lipsyncAnimSet.id'][0])==index and
                         peer['voicetagId.id'][0]!=voice,'Unexpected supplied local actor')
                    detail['localPath']=stock.execute('SELECT name FROM names WHERE k=? ORDER BY name LIMIT 1',(target,)).fetchone()[0]
                    need('depot:'+depot_id(detail['localPath'])==target,'Other supplied path changed')
                if link:
                    detail['events']=link['links']
                    detail['directClipLinks']=link['direct']
                if m:
                    detail.update(entry=m['entry'],target=m['provider'])
                if index!=slot:
                    hist['differentIndex']+=1
                    if not m:
                        hist['differentIndexMiss']+=1
                rows[key].append(detail)
                roles[group_name,outcome,local]+=1
                if not m:
                    hist[local]+=1
                    if target in nodes:
                        requested[target]['self' if target==key else 'other']+=1
                        if target!=key:
                            foreign.setdefault(target,dict(missingBinding=key,**detail))
            need(len(matched)==len(group),'Unmatched actor row')
    need(not by_sha and len(rows)==len(witnessed),'Some scene records were not covered')
    need(sum(roles.values())==mapping['counts']['actorRows'] and
         sum(hist[k] for k in ('sameMissing','differentMissing','differentSupplied','outOfRange','empty'))==
         mapping['counts']['sceneMiss']+mapping['counts']['voiceMiss'],'Selector totals changed')
    print('Scene selection',hist,flush=True)
    by_id={}
    # A mapped actor and a version comparison can refer to the same import.
    # Keep every physical comparison, including the single unsupported control.
    revised=defaultdict(list)
    for v in versions.execute("""SELECT * FROM comparison WHERE cat=? ORDER BY rowid""",(CAT,)):
        need(v['k'] in rows,'Version comparison outside actor population')
        revised[v['k']].append(dict(scene=v['main'],target=v['provider'],path=v['asset'],
            source=v['src'],sid=v['sid'],ordinal=v['ordinal'],slot=v['slot'],byte=v['byte'],
            actor=v['actor'],voice=v['voice'],entry=v['entry'],database=v['db'],
            sceneIndex=v['sceneIndex'],changeIndex=v['changeIndex'],revision=v['revision'],
            confirmed=bool(v['confirmed'])))
    lookup=Counter()
    for key,bindings in rows.items():
        states=Counter(v['lookup'] for v in bindings)
        need(dict(states)==mapping['byID'][key],'Mapping counts changed')
        selected=Counter(v['local'] for v in bindings if 'target' not in v)
        event=witnessed[key]
        routes=sum(r.get('events',0) for r in bindings)
        n=len(bindings)
        supplied=states['presentUses']
        missingMap=states['absentUses']
        miss=n-supplied-missingMap
        flags=[]
        if supplied or selected["differentSupplied"]:
            flags.append('conditional')
        if missingMap or selected['sameMissing'] or selected['differentMissing'] or requested[key]['other']:
            flags.append('risk')
        if selected['outOfRange'] or selected['empty']:
            flags.append('handled')
        if supplied==n:
            reason='The English map selects a supplied file for every inspected scene and voice pair.'
        elif supplied:
            reason=f'The English map covers {supplied} of {n} actor bindings. The remaining bindings take a different branch.'
        elif missingMap:
            reason='The English map selects a nonzero key whose file is also missing.'
        elif selected['differentSupplied']:
            reason='No English map match. The player index selects a supplied file bound to another voice. No matching player clip was shown.'
        elif selected['sameMissing']==n:
            reason='No English map match. The local actor index selects this same missing key.'
        elif selected['differentMissing']==n:
            reason='No English map match. The actor index selects a different missing local key.'
        elif selected['outOfRange']==n:
            reason='No English map match. The actor index is outside the local array, producing an empty slot.'
        else:
            reason='No supplied English mapping. Actor indices lead to different local outcomes.'
        if requested[key]['other']:
            reason+=' An actor bound to another key selects this one by index.'
        if not routes and event['assigned']:
            reason+=' A line is assigned without a linked dialogue event or persistent choice.'
        elif not routes:
            reason+=' No dialogue event or persistent choice line was linked.'
        proof=dict(reason=reason,flags=flags,actors=n,lookup=dict(states),localOnMiss=dict(selected),
                   eventLinks=routes,onlyLipsync=event['onlyLipsync'])
        need(len({r['target'] for r in bindings if r['lookup']=='presentUses'})<=1,'Multiple supplied targets for one ID')
        primary=next((r for r in bindings if r['lookup']=='presentUses'),None)
        other=next((r for r in bindings if r['lookup']!='presentUses'),None)
        for label,rec in [('mapped',primary),('uncovered',other)]:
            if not rec:
                continue
            sample=dict(rec)
            if 'target' in rec:
                m=actual[rec['scene'],rec['voice']]
                sample['path']=m['path']
                sample['mapAt']=m['refByte']
                need('depot:'+depot_id(m['path'])==m['provider'],'Mapped path mismatch')
            proof[label]=sample
        proof['bindings']=bindings
        if key in revised:
            proof['revisionRows']=revised[key]
            confirmed=[r for r in revised[key] if r['confirmed']]
            if confirmed:
                first=confirmed[0]
                proof['revisedComparison']={k:first[k] for k in ('scene','target','path')}
                proof['reason']+=(' A separate scene revision has a confirmed same-voice comparison. '
                                  'It does not redirect the requesting scene.')
                lookup['directAndRevised']+=bool(supplied)
                lookup['revisionWithoutDirect']+=not supplied
            lookup['confirmedVersionRows']+=len(confirmed)
            lookup['unconfirmedVersionRows']+=len(revised[key])-len(confirmed)
        if key in foreign:
            proof['otherActor']=foreign[key]
        if requested[key]:
            proof['localRequests']=dict(requested[key])
        by_id[key]=proof
        lookup['withForeignActors']+=bool(requested[key]['other'])
        lookup['withSelfRequests']+=bool(requested[key]['self'])
        lookup['noEvent']+=not routes
        lookup['withMappedTarget']+=bool(primary)
        lookup['withMiss']+=bool(miss)
        lookup['withRevisedComparison']+=bool('revisedComparison' in proof)
    need((lookup['withRevisedComparison'],lookup['directAndRevised'],lookup['revisionWithoutDirect'],
          lookup['confirmedVersionRows'],lookup['unconfirmedVersionRows'])==(8354,2724,5630,9591,1),
         'Version comparison or overlap changed')
    return by_id,dict(hist),dict(lookup),[dict(role=r,lookup=o,local=l,uses=v) for (r,o,l),v in sorted(roles.items())]


def animation_setups(stock,pr,refs,keys,nodes,generation,snapshot):
    """Identify actual component and workspot animation fields, beyond dependency arrays."""
    fac=report('re-facial')
    need(fac['snapshot']==snapshot,'Facial selection evidence changed')
    donor={x['key']:x for x in fac['rows']}
    pack=json.loads(zlib.decompress((P/'selection-animation-1.zlib').read_bytes()))
    work=json.loads(zlib.decompress((P/'selection-animation-1-work.zlib').read_bytes()))
    need(work['generation']==generation and pack['snapshots'][CAT]==work['snapshots'][CAT]==snapshot,
         'Animation selection snapshots changed')
    authored=work['catalogs'][CAT]
    origin=defaultdict(list)
    for pid,src,sid,n,chunk,pin in pr.execute("""SELECT id,k,sid,ordinal,chunk,snapshot
            FROM owners JOIN packages USING(result) WHERE catalog=? ORDER BY sid,ordinal,chunk""",(CAT,)):
        need(pin==snapshot,'Package index changed')
        origin[pid].append((src,sid,n,chunk))

    @lru_cache(None)
    def supplied(key):
        if not key:
            return False
        return bool(stock.execute('SELECT 1 FROM providers WHERE k=? LIMIT 1',(key,)).fetchone())

    def path(key):
        v=stock.execute('SELECT name FROM names WHERE k=? ORDER BY name LIMIT 1',(key,)).fetchone()
        return v[0] if v else None

    @lru_cache(None)
    def wrap(names):
        return {name:Counter(r['role'] for r in authored['matches'].get(name,[])) for name in names}

    grouped=defaultdict(Counter)
    examples=defaultdict(dict)
    variables=defaultdict(Counter)
    matches=defaultdict(set)
    sourceSlots={k:{(src,sid,n) for src,sid,n,*_ in nodes[k]['slots']} for k in keys}
    for pid,obj,typ,label,channel,seq,offsets in pack['groups']:
        if pid not in origin:
            continue
        rows=pack['sequences'][seq]
        for i,(slot,k,priority,names) in enumerate(rows):
            if k not in keys:
                continue
            need(typ in ('entAnimationSetupExtensionComponent','entAnimatedComponent') and
                 channel in ('gameplay','cinematics'),'Unexpected animation component')
            neighbors=[x for x in rows if x[1]!=k and supplied(x[1])]
            physical=len(origin[pid])
            stats=grouped[k]
            stats['packageFields']+=physical
            stats[channel]+=physical
            stats['sameListSupplied']+=physical if neighbors else 0
            if names:
                variables[k].update({name:physical for name in names})
                stats['withVariables']+=physical
            for src,sid,n,chunk in origin[pid]:
                if (src,sid,n) not in sourceSlots[k]:
                    stats['otherPackageFields']+=1
                    continue
                matches[k].add((src,sid,n))
                evidence=examples[k]
                if 'component' not in evidence:
                    sample=dict(source=src,archive=sid,ordinal=n,chunk=chunk,package=pid,object=obj,
                                type=typ,name=label,channel=channel,index=slot,at=offsets[i][0],priority=priority,
                                variables=names or [])
                    if neighbors:
                        peer=min(neighbors,key=lambda x:(abs(x[0]-slot),x[0]))
                        sample['separateEntry']=dict(index=peer[0],key=peer[1],path=path(peer[1]),priority=peer[2])
                    evidence['component']=sample
    for spot in authored['work']:
        for index,k,priority,names,at,*_ in spot['rows']:
            if k not in keys:
                continue
            host=spot['key'],spot['sid'],spot['ordinal']
            need(host in sourceSlots[k],'Unexpected workspot import')
            matches[k].add(host)
            grouped[k]['workspotFields']+=1
            grouped[k]['workspot'+spot['channel'].title()]+=1
            examples[k].setdefault('workspot',dict(source=host[0],archive=host[1],ordinal=host[2],chunk=spot['chunk'],
                group=spot['group'],rig=spot['rig'],channel=spot['channel'],index=index,at=at,priority=priority,variables=names or []))

    structural=defaultdict(Counter)
    for src,k,sid,n,role,bindings in refs.execute("SELECT src,k,sid,ordinal,root,bindings FROM slot WHERE cat=?",(CAT,)):
        if k not in keys:
            continue
        structural[k][role]+=1
        if role in ('animAnimSetupResource','scnSceneResource','worldCookedPrefabData') and k in grouped:
            binding=json.loads(bindings)[0]
            examples[k].setdefault(role,dict(source=src,archive=sid,ordinal=n,chunk=binding[0],field=binding[1],at=binding[2]))
    output={}
    totals=Counter()
    for k,counts in sorted(grouped.items()):
        num=counts['packageFields']
        workfields=counts['workspotFields']
        need(matches[k] and sum(structural[k].values())==nodes[k]['uses'],'Setup ID changed')
        flags=['risk']
        if num:
            flags.insert(0,'handled')
            reason=f'{num:,} indexed component fields name this set. The setup builder skips an unavailable entry before comparing priorities.'
            if variables[k]:
                reason+=' Some entries carry wrapper names.'
        else:
            reason='A workspot lists the missing set directly. Handling of this workspot request remains open.'
        if workfields and num:
            reason+=' A workspot also lists it.'
        if k in donor:
            src=donor[k]
            a=src['counts']
            need(a['fields']==num+a['world'] and supplied(src['peer']['key']),'Facial counts differ')
            counts.update(worldFields=a['world'],totalFacialFields=a['fields'],sameListFacialPeer=a['sameList'],
                          sameListAndOrderedRig=a['coListedOrderedRig'])
            examples[k]['facialPeer']=src['peer']
            reason=f"The setup lookup skips an unavailable entry. A separate supplied facial set shares the list in {a['sameList']:,} of {a['fields']:,} fields. No substitution was shown."
        totals['componentIds']+=bool(num)
        totals['componentFields']+=num
        totals['variableIds']+=bool(variables[k])
        totals['variableFields']+=counts['withVariables']
        totals['workspotIds']+=bool(workfields)
        totals['workspotFields']+=workfields
        totals['workspotAndComponentIds']+=bool(workfields and num)
        totals['sameListSupplied']+=counts['sameListSupplied']
        output[k]=dict(reason=reason,flags=flags,counts=counts,sourceTypes=structural[k],
                       matchedImports=len(matches[k]),**examples[k])
        if variables[k]:
            output[k]['wrappers']=wrap(tuple(sorted(variables[k])))
    return output,totals


def build():
    fresh=report('fresh-imports')
    lip=report('re-lipmap')
    pin=json.loads((P/'current.json').read_bytes())
    generation=fresh['generation']
    snapshot=fresh['snapshot']
    folder=P/generation
    db=current(HOME,CAT)
    need(generation==pin['generation'] and fresh['catalog']==lip['catalog']==CAT and
         db.stem==CAT+'-'+snapshot and snapshot==pin['catalogs'][CAT]['snapshot']==lip['snapshot'],'Stale lookup evidence')
    nodes={x['key']:x for x in fresh['missing'] if x['kind']=='anims'}
    need(len(nodes)==17520 and all('depot:'+depot_id(x['path'])==k for k,x in nodes.items()),'Missing animation set changed')
    other=nodes.keys()-lip['byID'].keys()
    with ExitStack() as stack:
        def read(path):
            return stack.enter_context(closing(open_readonly(path)))
        def local(name):
            return read(P/(name+'.sqlite'))
        stock=read(db)
        by_id,branches,ids,actor_counts=scene_rows(stock,read(folder/'index.sqlite'),folder,local('repair-lipsync'),
                              local('trace-scenes'),local('repair-versions'),lip,nodes)
        setup,totals=animation_setups(stock,local('packages'),local('repair-refs'),other,nodes,generation,snapshot)
        by_id.update(setup)
        missing=defaultdict(list)
        for r in lip['missingMappedUses']:
            missing[r['provider']].append({f:r[f] for f in ('entry','scene','voice','actor','original','refByte')})
        for k,uses in missing.items():
            need(k not in by_id and k in other,'Unexpected missing map target')
            by_id[k]=dict(reason='The English map selects this missing file. No retry was found in the selector after a nonzero map result.',
                          flags=['risk'],mappedRequests=uses)
        source=report('close-world')['catalogs'][CAT]
        drone=source['drone']
        body=drone['bodies'][0]
        name=stock.execute('SELECT name FROM names WHERE k=? ORDER BY name LIMIT 1',(body['compiled'],)).fetchone()[0]
        need(source['snapshot']==snapshot and body['source']==DRONE and len(drone['compiled'])==133 and
             'depot:'+depot_id(name)==body['compiled'] and
             stock.execute('SELECT 1 FROM providers WHERE k=? LIMIT 1',(body['compiled'],)).fetchone(),'Drone evidence changed')
        by_id[DRONE]=dict(reason='The authored Wyvern set is absent. The 133 compiled patterns use a supplied Wyvern set for startup and recovery.',
                          flags=['compiled','risk'],compiled=body['compiled'],compiledPath=name,authored=drone['authored'])
    need(by_id.keys()==nodes.keys(),'Incomplete animation classification')
    counts=dict(ids=len(nodes),sceneIds=len(lip['byID']),actorRows=lip['counts']['actorRows'],otherIds=len(other),
                setupIds=len(setup),mapTargetIds=len(missing),compiledDroneIds=1,**totals)
    counts.update(Counter(flag for x in by_id.values() for flag in x['flags']))
    return dict(catalog=CAT,snapshot=snapshot,generation=generation,counts=counts,
                mapMissBranches=branches,sceneResults=ids,actorBranches=actor_counts,
                scope='Static 2.51 inputs. English scene and voice lookup with separate actor-array ordinal fallback. No execution, automatic substitution, or successful playback is inferred.',
                byID=dict(sorted(by_id.items())))


if __name__=='__main__':
    result=build()
    if '--check' in sys.argv:
        need(result==json.loads(OUT.read_bytes()),'Animation results changed')
    else:
        OUT.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n','utf8')
    print(result['counts'],result['sceneResults'],flush=True)
