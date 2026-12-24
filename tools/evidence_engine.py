"""Trace stock 2.51 callers, conditional branches and counterevidence independently for every ID."""
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME, current, open_readonly
from tools.fresh_imports import FRESH
from tools.re_record_lookup import need

PLAN = ROOT/'planning'
CAT = 'stock251'
OUT = PLAN/'evidence-engine.json'
NAMES = ('fresh-imports','fresh-install','fresh-install-files','classify-imports','classify-anims',
         'classify-json','classify-physical','classify-resources','lipsync-twins','re-lipmap')


def occurrences(data, keys):
    """Use a low-bit prefilter, then verify the whole little-endian value at every alignment."""
    import numpy as np
    ids = {int(k[6:]): k for k in keys}
    bits = np.zeros(1<<22, dtype=bool)
    bits[[n & 0x3fffff for n in ids]] = True
    result = defaultdict(list)
    for offset in range(0,len(data)-7,1<<20):
        n = min(1<<20,len(data)-7-offset)
        src = np.ndarray((n,),dtype='<u4',buffer=data,offset=offset,strides=(1,))
        for index in np.flatnonzero(bits[src & 0x3fffff]):
            pos = offset + int(index)
            key = ids.get(struct.unpack_from('<Q',data,pos)[0])
            if key:
                result[key].append(pos)
    return dict(result)


def cache_hits(keys, receipts, physical):
    found = defaultdict(dict)
    tables = {'base':'tweakdb.bin','ep1':'tweakdb_ep1.bin','scripts':'final.redscripts'}
    seen = {}
    for name, filename in tables.items():
        path = 'r6/cache/'+filename
        info = next(x for x in receipts['files'] if x['path']==path)
        data = (FRESH/path).read_bytes()
        need(sha256(data).hexdigest()==info['expectedSha256']==info['actualSha256'], 'Changed '+filename)
        matches = occurrences(data,keys)
        typed = set()
        for k,p in physical.items():
            for field in p.get('editions',{}).get(name,{}).get('fields',[]):
                at=field['exactValueAt']
                need(at in matches.get(k,[]),'Typed resource absent from byte replay')
                typed.add((k,at))
        for k,values in matches.items():
            found[k][name]=dict(offsets=values,typed=[v for v in values if (k,v) in typed])
        seen[name]=dict(file=path,sha256=info['actualSha256'],ids=len(matches),offsets=sum(map(len,matches.values())),
                        typedOffsets=len(typed),typedIds=len({k for k,_ in typed}))
    return found,seen


def direct(db,pkg,keys,imports):
    """Keep all distinct incoming references including secondary archive edges and compiled uses."""
    by_source = defaultdict(set)
    by_key = {}
    for key in sorted(keys):
        edges = []
        slots = {(s[0],s[1],s[2],s[3],s[4]):s[5] for s in imports.get(key,{}).get('slots',[])}
        for num,src,sid,n,pos,label,verb,loc,guard in db.execute(
            'SELECT rowid,src,sid,ordinal,pos,label,verb,location,guard FROM edges WHERE dst=? ORDER BY rowid',(key,)):
            kind = verb or 'archive'
            if kind == 'imports':
                flag=slots.pop((src,sid,n,pos,int(loc)))
                need(flag==json.loads(guard)[1], 'Import flag changed')
            edges.append([num,kind,src,sid,n,pos,loc])
            by_source[src].add(key)
        need(not slots, 'Missing direct edge for '+key)
        compiled=[]
        for src,sid,n,pid,chunk,count in pkg.execute(
            """SELECT o.k,o.sid,o.ordinal,p.id,p.chunk,u.occurrences FROM uses u
               JOIN packages p ON p.id=u.package JOIN owners o INDEXED BY owner_result ON p.result=o.result
               WHERE u.target=? AND o.catalog=? ORDER BY o.sid,o.ordinal,p.id""",
            (int(key[6:])-2**63,CAT)):
            compiled.append([src,sid,n,pid,chunk,count])
            by_source[src].add(key)
        by_key[key]=(edges,compiled)
    # Classify immediate inbound callers for all source assets, not just a chosen root path.
    callers={}
    for src in sorted(by_source):
        inbound=Counter()
        for kind,num in db.execute("""SELECT coalesce(verb,'archive'),count(*)
                FROM edges WHERE dst=? GROUP BY verb""",(src,)):
            inbound[kind]+=num
        callers[src]=dict(inbound)
    return by_key,callers


def scene_callers(db,animations):
    # Inspect every source, including scenes with no localized peer.
    keys={b['scene'] for a in animations.values() for b in a.get('bindings',[])}
    names={}
    for k,path in db.execute('SELECT k,name FROM names ORDER BY k,name'):
        names.setdefault(k,path)
    result={}
    for key in sorted(keys):
        rows=[]
        for rid,source,sid,n,pos,verb,loc in db.execute(
                'SELECT rowid,src,sid,ordinal,pos,verb,location FROM edges WHERE dst=? ORDER BY rowid',(key,)):
            path=names.get(source,'')
            kind=path.rsplit('.',1)[-1].lower() if '.' in path else 'unknown'
            rows.append([rid,source,kind,sid,n,pos,verb or 'archive',loc])
        kinds=Counter(r[2] for r in rows)
        group=('no-edges' if not rows else 'version-only' if set(kinds)=={'scenesversions'}
               else 'quest-import' if any(r[2]=='questphase' and r[6]=='imports' for r in rows)
               else 'other-incoming')
        result[key]=dict(path=names.get(key),incoming=rows,kinds=dict(kinds),group=group)
    return result


def event_routes(db):
    """Count distinct linked screenplay lines separately from physical event assignments."""
    score=defaultdict(Counter)
    lines=defaultdict(set)
    example={}
    for row in db.execute("""SELECT k,src,sid,ordinal,actor,line,ruid,event,role,direct,revised,other,sound
            FROM uses WHERE cat=? AND role IN ('primary','additional') ORDER BY rowid""",(CAT,)):
        idx=row['sid'],row['ordinal'],row['actor']
        item=score[idx]
        item['eventLinks']+=1
        item[row['role']]+=1
        lines[idx].add(row['line'])
        for tag in ('direct','revised','other'):
            if row[tag]:item[tag]+=1
        if not row['direct'] and not row['revised']:
            item['neither']+=1
        example.setdefault(idx,dict(row))
    return {idx:dict(s,distinctLines=len(lines[idx]),example=example[idx]) for idx,s in score.items()}


def selections(animations,events):
    """Track outgoing and incoming choices for every actor, including actors belonging to other IDs."""
    routes=defaultdict(list)
    totals=Counter()
    for k,a in animations.items():
        for b in a.get('bindings',[]):
            s=events.get((b['sid'],b['ordinal'],b['actor']),{})
            need(s.get('eventLinks',0)==b.get('events',0),'Different event count')
            if b['lookup']=='presentUses':
                branch='mapSupplied'
                dest=b['target']
            elif b['lookup']=='absentUses':
                branch='mapAbsent'
                dest=b['target']
            else:
                branch=b['local']
                dest=b.get('localKey', k if branch=='sameMissing' else None)
            record=dict(original=k,scene=b['scene'],archive=b['sid'],ordinal=b['ordinal'],actor=b['actor'],
                        role=b['role'],voice=b['voice'],declared=b['slot'],index=b['index'],branch=branch,
                        selected=dest,events=s)
            totals[branch]+=1
            routes[k].append(record)
            if dest and dest!=k and dest in animations:
                routes[dest].append(record)
    need(sum(totals.values())==23342,'Wrong actor count')
    return routes,totals


def explain_selection(k,a,flow,tw):
    outgoing=[x for x in flow if x['original']==k]
    incoming=[x for x in flow if x['selected']==k]
    foreign=[x for x in incoming if x['original']!=k]
    linked=[x for x in incoming if x['events']]
    how=Counter(x['branch'] for x in outgoing)
    if outgoing:
        need(len(outgoing)==a['actors'] and sum(x['events'].get('eventLinks',0) for x in outgoing)==a['eventLinks'],
             'Event join changed')
        need(len(foreign)==a.get('localRequests',{}).get('other',0),'Foreign request count')
    if 'mappedRequests' in a:
        need(len(incoming)==len(a['mappedRequests']),'Map destination mismatch')
    n=len(incoming)
    matched=how['mapSupplied']
    if n:
        state='selected-with-event' if linked else 'selected-no-event'
        msg=f'The English replay selects the absent key {n:,} '+('time.' if n==1 else 'times.')
        msg+=f' Linked dialogue or choice events occur on {len(linked):,} of those selections.'
        if foreign:
            msg+=f' Selections from a different original key total {len(foreign):,}.'
        if matched:
            msg+=f' Direct mapping supplies {matched} of its {len(outgoing)} original bindings.'
    else:
        state='no-selection'
        msg=f'The English replay selects this key zero times across all actors. Direct mapping supplies {matched} of {len(outgoing)} original bindings.'
    if how['differentMissing']:
        msg+=f" Selections of another absent key total {how['differentMissing']}."
    if how['outOfRange'] or how['empty']:
        msg+=f" {how['empty']+how['outOfRange']} choices return no local slot."
    if how['differentSupplied']:
        msg+=' The index selects another actor’s file. Suitability is unverified.'
    if 'mappedRequests' in a:
        msg+=' A nonzero map result bypasses the local array.'
    if tw.get('revision'):
        msg+=' A different scene ID has a same-voice map row. It does not redirect this lookup.'
    proof=dict(outgoing=dict(how),selected=n,foreign=len(foreign),linked=len(linked),bindings=flow,
               eventLinks=sum(x['events'].get('eventLinks',0) for x in linked),
               listedRevisions=len(a.get('revisionRows',[])))
    return state,msg,proof


def behavior(k,s,flow):
    a=s['classify-anims']['byID'].get(k)
    j=s['classify-json']['byID'].get(k)
    r=s['classify-resources']['byID'].get(k)
    p=s['classify-physical']['byID'].get(k)
    vendor=s['vendors'].get(k)
    states=[]
    messages=[]
    proof={}
    def add(state,text):
        states.append(state)
        if text not in messages:messages.append(text)
    if a and flow:
        state,text,trace=explain_selection(k,a,flow,s['lipsync-twins']['byID'][k])
        add(state,text)
        proof['selection']=trace
    elif a:
        add('setup' if a.get('component') else 'compiled' if a.get('compiled') else 'workspot',a['reason'])
        proof['setup']=a.get('counts')
    if j:
        add('localization-'+j['route'],j['reason'])
        proof['localization']={f:j[f] for f in ('map','locale','selectorOffsets','route','eventItems','coverage') if f in j}
    if r:
        if r.get('atlases'):
            choices=Counter()
            for obj in r['atlases']:
                slots=obj['slots']
                need(len(slots)==4,'Atlas slot count')
                # The pinned constructor enables single mode unless the serialized override says otherwise.
                single=str(obj['single']).lower() in ('1','true')
                first=(slots[1] or {}).get('key')
                if single and first:
                    state='singleRequestsKey' if first==k else 'singleBypassesKey'
                elif single: state='emptyFirstSlot'
                else:state='resolutionDependent'
                choices[state]+=1
            proof['atlasModes']=dict(choices)
            add('atlas',r['reason']+f" With stored mode unchanged, slot zero selects this ID in {choices['singleRequestsKey']} bindings and another nonzero key in {choices['singleBypassesKey']}.")
        else:
            role=next((f for f in ('parentStops','proxy','compiledKey','worldKey','localKey') if f in r),None)
            add(role or ('empty-selector' if 'handled' in r['flags'] else 'consumer-only'),r['reason'])
            proof['roles']=r['roles']
    if p:
        add('physical-'+p['kind'],p['reason'])
        if 'alignment' in p:proof['alignment']=p['alignment']
        if p.get('editions'):
            proof['fieldsByEdition']={ed:len(item.get('fields',[])) for ed,item in p['editions'].items()}
    if vendor:
        add(vendor['analysis']['study'],vendor['analysis']['text'])
        proof['pilot']=vendor['analysis']['study']
    need(states,'No consumer scope '+k)
    return dict(state=states[0],branches=states,summary=' '.join(messages),**proof)


def exclusions(k,s,ex,mode,cache,swaps,local):
    """Test absence and contrary evidence without converting absence into a runtime conclusion."""
    offsets=s['classify-resources']['keyOffsets'].get(k,[])
    hits=cache.get(k,{})
    checks=dict(exactProviderCount=0,cacheOccurrences=hits,executableOffsets=offsets,
                contentSwaps=swaps.get(k,[]),localEntries=local.get(k,[]))
    msgs=[]
    if hits:
        n=sum(len(v['offsets']) for v in hits.values())
        t=sum(len(v['typed']) for v in hits.values())
        msgs.append(f'The caches contain {n} exact ID byte matches. {t} positions match typed resource values.')
    if offsets:msgs.append(f'The executable contains {len(offsets)} literal occurrences. They do not establish use.')
    if k in swaps:
        need(not any(x['destinationPresent'] for x in swaps[k]),'Swap target supplied')
        msgs.append('The content filter points to another absent key.')
    if local.get(k):msgs.append('An embedded entry is local to its host. It cannot supply other files by this evidence.')
    if not msgs:
        msgs.append('No exact ID literal in the three caches or executable and no matching stock swap source.')
    a=mode.get('selection')
    if a:
        msgs.append('A dialogue link does not establish live playback.' if a['linked'] else
                    'No selected actor has a linked event in this replay. Other languages and execution remain untested.')
    elif 'physical-origin' in mode['branches']:
        msgs.append('A source hash alone does not establish a prefab load.')
    elif 'parentStops' in mode['branches']:
        msgs.append('An ancestor parameter cannot establish the response to a failed override.')
    elif ex['state']=='typed':
        msgs.append('A typed value alone cannot establish an active request.')
    else:
        msgs.append('Dynamically constructed requests remain possible.')
    state='stock-swap' if k in swaps else 'cache-literal' if hits else 'image-literal' if offsets else 'host-local' if k in local else 'no-static-match'
    return dict(state=state,summary=' '.join(msgs),**checks)


def build():
    src={}
    s={}
    for name in NAMES:
        raw=(PLAN/(name+'.json')).read_bytes()
        src[name]=sha256(raw).hexdigest()
        s[name]=json.loads(raw)
    f=s['fresh-imports']
    snapshot,generation=f['snapshot'],f['generation']
    dbpath=current(HOME,CAT)
    meta=json.loads((HOME/'structures/current.json').read_bytes())
    need(dbpath.stem==CAT+'-'+snapshot and generation==meta['generation'] and
         meta['catalogs'][CAT]['snapshot']==snapshot,'Current build changed')
    for name,data in s.items():
        if name=='fresh-install-files':continue
        need(data['catalog']==CAT and data['snapshot']==snapshot and data.get('generation',generation)==generation,name)
    imports=s['classify-imports']['byID']
    physical=s['classify-physical']['byID']
    vendors=s['vendors']={x['key']:x for x in s['fresh-install']['vendor']}
    swaps=defaultdict(list)
    for item in s['fresh-install']['contentSwaps']['overlap']:
        swaps[item['source']].append(item)
    keys={x['key'] for x in f['missing']+f['physical']}
    need(len(keys)==27530 and set(imports)|set(physical)|set(vendors)==keys,'Unexpected population')
    cache,cacheStats=cache_hits(keys,s['fresh-install-files'],physical)
    print('Fresh cache scan',cacheStats,flush=True)
    animations=s['classify-anims']['byID']
    with ExitStack() as pool:
        def read(path):return pool.enter_context(closing(open_readonly(path)))
        def study(name):return read(HOME/'structures'/(name+'.sqlite'))
        stock=read(dbpath)
        providers={k for k, in stock.execute('SELECT DISTINCT k FROM providers')}
        need(len(providers)==553511 and not keys&providers,'Different provider coverage')
        direct_rows,callers=direct(stock,study('packages'),keys,imports)
        print('Incoming edges and package locations verified',len(callers),flush=True)
        scenes=scene_callers(stock,animations)
        events=event_routes(study('trace-scenes'))
        flow,branches=selections(animations,events)
        reach=defaultdict(dict)
        for k,cohort,depth,route in study('close-reach').execute(
                'SELECT k,cohort,depth,route FROM path WHERE cat=? ORDER BY k,cohort',(CAT,)):
            hops=json.loads(route)
            need(k in imports and (not hops or hops[-1][1]==k) and len(hops)==depth and
                 all(hops[i][1]==hops[i+1][0] for i in range(depth-1)),'Broken cohort route')
            reach[k][cohort]=[[a,b,str(edge)] for a,b,edge in hops]
        refs=study('repair-refs')
        local=defaultdict(list)
        for k,source,sid,n,pos,entries in refs.execute('SELECT k,src,sid,ordinal,pos,entry FROM local WHERE cat=? ORDER BY k,src,sid,ordinal,pos',(CAT,)):
            local[k].append([source,sid,n,pos,json.loads(entries)])
    byID={}
    count=Counter()
    branch_ids=Counter()
    overlap=Counter()
    groups=defaultdict(Counter)
    groupsSeen=defaultdict(lambda:defaultdict(set))
    for key in sorted(keys):
        edges,packages=direct_rows[key]
        trace=imports.get(key,{})
        p=physical.get(key)
        v=vendors.get(key)
        source_keys=sorted({row[2] for row in edges}|{row[0] for row in packages})
        field_count=sum(len(slot[6]) for slot in trace.get('slots',[]))
        verbs=Counter(row[1] for row in edges)
        occ=sum(row[-1] for row in packages)
        summary=[]
        if trace:
            need(set(trace['groups'])==set(reach[key]),'Wrong cohort labels')
            summary.append(f"Source IDs · {len({slot[0] for slot in trace['slots']}):,}. Import slots · {verbs['imports']:,}. Typed fields · {field_count:,}.")
        if verbs['archive']:summary.append(f"Archive dependencies · {verbs['archive']:,}.")
        if occ:summary.append(f'Compiled uses · {occ:,} across {len(packages):,} package copies.')
        if p:summary.append(f"Stored uses in the {p['kind']} study · {p['uses']:,}.")
        if v:summary.append(f"{v['compiledFields']:,} pilot fields were located.")
        explicit=dict(state='import-and-typed' if trace and (p or v) else 'import' if trace else 'typed',
                      summary=' '.join(summary),edges=edges,compiledUses=packages,fields=field_count,
                      incomingToOwners={src:callers[src] for src in source_keys},routes=reach[key])
        if p:explicit['physical']=dict(kind=p['kind'],uses=p['uses'])
        if v:explicit['pilot']=dict(fields=v['compiledFields'],study=v['analysis']['study'])
        mode=behavior(key,s,flow.get(key,[]))
        negative=exclusions(key,s,explicit,mode,cache,swaps,local)
        count.update(verbs)
        count.update(fields=field_count,packages=len(packages),compiledUses=occ,compiledIDs=bool(occ),
                     inboundOwners=len(source_keys),reachRoutes=len(reach[key]),local=key in local,
                     mixedOrigins=bool(trace and (p or v)),multiStudy=len(mode['branches'])>1)
        branch_ids.update(mode['branches'])
        for branch in mode['branches']:
            if branch in ('selected-with-event','selected-no-event','no-selection'):
                sel=mode['selection']
                a=animations[key]
                sel['scenes']={name:scenes[name] for name in sorted({b['scene'] for b in sel['bindings']})}
                for b in sel['bindings']:
                    if b['selected']!=key:continue
                    group=scenes[b['scene']]['group']
                    groups[group]['selections']+=1
                    groupsSeen[group]['keys'].add(key)
                    groupsSeen[group]['scenes'].add(b['scene'])
                    if b['events']:
                        groups[group]['withEvent']+=1
                        groupsSeen[group]['withEventKeys'].add(key)
                overlap['selected']+=bool(sel['selected'])
                overlap['incomingForeign']+=bool(sel['foreign'])
                overlap['withEvent']+=bool(sel['linked'])
                overlap['incomingForeignWithEvent']+=any(
                    x['selected']==key and x['original']!=key and x['events'] for x in sel['bindings'])
                if a.get('actors') and a['lookup'].get('presentUses')==a['actors'] and sel['foreign']:
                    overlap['fullyMappedAlsoSelected']+=1
                    overlap['fullyMappedAlsoSelectedWithEvent']+=bool(sel['linked'])
                    overlap['fullyMappedForeignBindings']+=sel['foreign']
                    overlap['fullyMappedLinkedForeignBindings']+=sel['linked']
        byID[key]=dict(explicit=explicit,behavior=mode,negative=negative)
    count.update(ids=len(byID),directSourceIDs=len(callers))
    need(count['fields']==66884 and count['imports']==41701 and count['mixedOrigins']==67
         and overlap['fullyMappedAlsoSelected']==542,'Incomplete checks')
    for group, sets in groupsSeen.items():
        groups[group].update({label:len(items) for label,items in sets.items()})
    need(sum(x['selections'] for x in groups.values())==11991+3109+3,'Selection join changed')
    return dict(schema='edgedb.engine-evidence.1',sceneCallerCounts=dict(groups),catalog=CAT,snapshot=snapshot,generation=generation,
                counts=dict(count),branches=dict(branch_ids),cacheScan=cacheStats,actorChoices=dict(branches),
                selection=dict(overlap),sources=src,
                columns=dict(incoming=['rowid','source','extension','archive','ordinal','position','verb','location'],edges=['rowid','verb','source','archive','ordinal','position','location'],
                 compiledUses=['source','archive','ordinal','package','chunk','occurrences'],
                 routes=['source','target','signedEdgeOrPackage'],localEntries=['source','archive','ordinal','position','entries']),
                scope='Static stock PC 2.51. Physical rows, distinct keys and model choices are separate units. Only English actor lookup was replayed. No live selection inferred.',
                byID=byID)


if __name__=='__main__':
    result=build()
    blob=(json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf8')
    if '--check' in sys.argv:
        need(OUT.read_bytes()==blob,'Rebuild engine evidence')
    else:
        draft=OUT.with_suffix('.json.tmp')
        draft.write_bytes(blob)
        draft.replace(OUT)
    print(result['counts'],result['selection'],len(blob))
