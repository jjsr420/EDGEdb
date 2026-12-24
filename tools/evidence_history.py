"""Read-only, one-to-one comparison of stock 2.51 gap evidence with the 2.5 publication."""
from collections import Counter,defaultdict
from contextlib import ExitStack,closing
import json,sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.names import depot_id

CAT='stock251'
OLD='stock25'
PLAN=ROOT/'planning'
STORE=HOME/'structures'
OUT=PLAN/'evidence-history.json'


def need(ok,why):
    if not ok: raise ValueError(why)


def read(name):
    return json.loads((PLAN/(name+'.json')).read_bytes())


def depot(name):
    return 'depot:'+depot_id(name)


def same_layout(x):
    return x['src'],x['flag'],x['pos'],x['byte'],x['bindings'],x['sha']


def typed(x):
    fields=tuple(sorted((name,kind) for _,name,_,kind in json.loads(x['bindings'])))
    return (x['src'],x['flag'],fields) if fields else None


def pair(before,now):
    """Never spend a prior physical slot twice. Exact comparisons have priority."""
    matches={}
    free=set(range(len(before)))
    for mode,signature in [('exact',same_layout),('typed',typed)]:
        groups=defaultdict(list)
        for i in sorted(free):
            groups[signature(before[i])].append(i)
        for i,x in enumerate(now):
            if i in matches:continue
            sig=signature(x)
            if sig is None or not groups[sig]:continue
            j=min(groups[sig],key=lambda j:(before[j]['sid']!=x['sid'],before[j]['pos']!=x['pos'],j))
            groups[sig].remove(j)
            free.remove(j)
            matches[i]=(mode,before[j])
    return matches,[before[i] for i in sorted(free)]


def slots(cat,refs,audit):
    out=defaultdict(list)
    hashes={(s,n):digest for s,n,digest,bad in audit.execute(
        'SELECT sid,ordinal,sha256,digestMismatch FROM owners WHERE cat=?',(cat,)) if not bad}
    for row in refs.execute('SELECT * FROM slot WHERE cat=? ORDER BY k,sid,ordinal,pos',(cat,)):
        x=dict(row)
        x['sha']=hashes[x['sid'],x['ordinal']]
        out[x['k']].append(x)
    return out


def header(db,x):
    return [(i,*json.loads(g)[:2]) for i,g in db.execute(
        "SELECT pos,guard FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h' ORDER BY pos",
        (x['src'],x['sid'],x['ordinal']))]


def layout(rows):
    # Embedded keys include the host address. Compare physical spellings with multiplicity.
    return ([(i,path,f) for i,path,f in rows if f!=8],sorted(path for _,path,f in rows if f==8))


def generated(x,prior,old,now):
    """Compare the same parent sector's exact import slot in a single archive."""
    parent,=now.execute("""SELECT src,ordinal,pos,location,guard FROM edges
        WHERE dst=? AND sid=? AND verb='imports'""",(x['src'],x['sid']))
    src,n,pos,at,guard=parent
    last,=old.execute("""SELECT dst,ordinal,location,guard FROM edges
        WHERE src=? AND sid=? AND pos=? AND verb='imports'""",(src,x['sid'],pos))
    prev,oldn,oldat,oldguard=last
    name,flag=json.loads(guard)[:2]
    oldname,oldflag=json.loads(oldguard)[:2]
    need(prev!=x['src'] and depot(name)==x['src'] and depot(oldname)==prev and
        at==oldat and flag==oldflag,'Incompatible parent sector slots')
    choices=[u for u in prior if u['src']==prev]
    local=[u for u in choices if u['sid']==x['sid']]
    y,=local or choices
    before,after=header(old,y),header(now,x)
    need(layout(before)==layout(after) and before!=after and x['sha']!=y['sha'] and
         same_layout(x)[1:-1]==same_layout(y)[1:-1] and x['root']==y['root'],'Generated owner disagreement')
    return dict(parent=src,archive=x['sid'],priorOrdinal=oldn,currentOrdinal=n,slot=pos,byte=int(at),
        before=oldname,after=name,prior=[prev,y['sid'],y['ordinal'],y['pos']],
        external=sum(v[2]!=8 for v in before),embedded=sum(v[2]==8 for v in before),
        reordered=sum(a!=b for a,b in zip(before,after,strict=True)),priorCopies=len(choices))


def changed_voice(li,k,x,y):
    def at(cat,u):
        (chunk,field,pos,typ),=json.loads(u['bindings'])
        m,=li.execute('''SELECT scene,preview,voice,entry FROM mapping WHERE cat=? AND
            provider=? AND slot=? AND refByte=? AND present=0''',(cat,k,u['pos'],pos))
        need(field.startswith(f"sceneEntries[{m['entry']}].animSets["),'Wrong map field')
        return [m['scene'],m['preview'],m['voice'],chunk,field.split('.',1)[1],typ],m['entry']
    a,i=at(OLD,y)
    b,j=at(CAT,x)
    need(a==b and i!=j and x['flag']==y['flag'],'Versioned voice binding changed')
    return dict(scene=a[0],preview=a[1],voice=a[2],member=a[4],entry25=i,entry251=j)


def old_provider(old,study,payload,k,items):
    sec=next(s for s in study['sectors'] if s['id']==k)
    copies=[]
    for which,tag in (('peerTarget',OLD),('localAlternative',CAT)):
        x=sec[which]
        sha,=payload.execute('SELECT sha FROM files WHERE cat=? AND k=? AND sid=? AND ordinal=?',
            (tag,x['key'],x['sid'],x['ordinal'])).fetchone()
        need(sha==x['sha256'],'Provider payload mismatch')
        copies.append({a:x[a] for a in ('key','sid','ordinal','bytes','sha256')})
    need(copies[0]['sha256']==copies[1]['sha256'] and copies[0]['key']==k and copies[1]['key']!=k,'Sibling changed')
    pairs=[]
    for x in items:
        y,=old.execute("""SELECT ordinal,location,guard FROM edges WHERE src=? AND dst=?
           AND sid=? AND pos=? AND verb='imports'""",(x['src'],k,x['sid'],x['pos']))
        need(int(y['location'])==x['byte'] and json.loads(y['guard'])[1]==x['flag'],'Prior supplied slot changed')
        pairs.append([x['src'],x['sid'],y['ordinal'],x['pos']])
    return dict(prior=copies[0],sibling=copies[1],siblingPath=sec['localPath'],priorSlots=pairs)


def supplied_controls(left,right,old,now):
    """Keep eight genuine gains outside the 2.51 gap set."""
    controls={}
    for k in sorted(left.keys()-right.keys()):
        x,=left[k]
        need(not old.execute('SELECT 1 FROM providers WHERE k=?',(k,)).fetchone(),'Previously supplied')
        src,n,g=now.execute("""SELECT src,ordinal,guard FROM edges WHERE dst=? AND src=?
              AND sid=? AND pos=? AND verb='imports'""",(k,x['src'],x['sid'],x['pos'])).fetchone()
        name,flag=json.loads(g)[:2]
        provider,=now.execute('SELECT sid,ordinal FROM providers WHERE k=?',(k,))
        need(depot(name)==k and x['flag']==flag,'Supply control mismatch')
        controls[k]=dict(path=name,owner=src,archive=x['sid'],priorOrdinal=x['ordinal'],
                         ordinal=n,slot=x['pos'],provider251=list(provider))
    return controls


def compare_imports(fresh,rows,inputs,old,now,reports,stats):
    left,right=[slots(c,inputs['repair-refs'],inputs['source-gaps'])for c in (OLD,CAT)]
    paths={c:dict(inputs['repair-refs'].execute('SELECT k,path FROM gap WHERE cat=?',(c,)))for c in (OLD,CAT)}
    need(set(right)=={x['key']for x in fresh['missing']},'Import population changed')
    peers=reports('source-alternatives')
    scenes=reports('source-scenes')['pairs']
    rotated=set()
    for item in fresh['missing']:
        k=item['key']
        row=rows[k]
        prior,items=left[k],right[k]
        need(item['path']==paths[CAT][k] and depot(item['path'])==k and (not prior or item['path']==paths[OLD][k]),
            'Unreviewed path change')
        need(sorted(item['slots'])==sorted([[x[f] for f in ('src','sid','ordinal','pos','byte','flag')]for x in items]),
             'Fresh request mismatch')
        pairs,unspent=pair(prior,items)
        sample=[]
        count=Counter()
        for i,x in enumerate(items):
            mode,y=pairs.get(i,('unpaired',None))
            change={}
            if not y and x['root']=='animLipsyncMapping':
                y,=[t for t in unspent if t['src']==x['src']]
                change['mapShift']=changed_voice(inputs['repair-lipsync'],k,x,y)
                mode='voice'
                unspent.remove(y)
            if not y and x['root']=='worldStreamingSectorInplaceContent':
                proof=generated(x,prior,old,now)
                change['relatedOwner']=proof
                rotated.add((k,*proof['prior']))
                stats['otherArchiveWitnesses']+=proof['prior'][1]!=x['sid']
            if not y and x['root']=='entEntityTemplate':
                copies=[(j,u) for j,(m,u) in pairs.items() if m=='exact' and
                        same_layout(u)[:-1]==same_layout(x)[:-1]]
                if copies:
                    j,u=copies[0]
                    need(len(copies)==1 and x['sha']!=u['sha'],'Unexpected extra copy')
                    change['otherCopy']=dict(exactIndex=j,priorSha256=u['sha'],variantSha256=x['sha'])
                    stats['extraCopies']+=1
            if mode!='exact':
                change['slotIndex']=i
                change['fields']=json.loads(x['bindings'])
                if y:
                    change['earlierFields']=json.loads(y['bindings'])
                    stats['identicalCoordinates']+=same_layout(x)[:-1]==same_layout(y)[:-1]
                row.setdefault('changes',[]).append(change)
            sample.append([x['src'],x['sid'],x['ordinal'],x['pos'],x['byte'],x['flag'],mode,
                           *([y['sid'],y['ordinal'],y['pos'],y['byte']] if y else [])])
            stats[mode+'Slots']+=1
            count[mode]+=1
        row.update(requests=sample,priorRequests=len(prior),firstField=json.loads(items[0]['bindings'])[0])
        if unspent:
            row['unpaired25']=[[u['src'],u['sid'],u['ordinal'],u['pos']]for u in unspent]
            for u in unspent:
                for i,x in enumerate(items):
                    if x['src']!=u['src'] or x['sid']!=u['sid'] or i not in pairs:continue
                    mode,y=pairs[i]
                    if mode!='exact' or y['sid']==x['sid']:continue
                    need(u['sha']!=y['sha'] and u['pos']!=x['pos'],'Unexpected archive copy')
                    row['earlierVariant']=dict(owner=u['src'],archive=u['sid'],ordinal=u['ordinal'],
                        slot=u['pos'],field=json.loads(u['bindings'])[0],slotIndex=i,retainedSha256=x['sha'])
                    stats['collapsedVariants']+=1
        stats['unpaired25']+=len(unspent)
        if row['providers25']:
            row['priorEvidence']=old_provider(old,peers,inputs['repair-payloads'],k,items)
            row.update(state='prior_provider',summary='2.5 supplies this exact sector key. The same bytes exist under a different base key in 2.51.')
        elif not prior:
            s,=[s for s in scenes if s['unnumbered']['id']==items[0]['src']]
            u,v=s['unnumbered'],s['numbered']
            need(not u['callers'] and not u['versions'] and not u['mapping'] and
                 not old.execute('SELECT 1 FROM providers WHERE k=?',(u['id'],)).fetchone(),'New source mismatch')
            row['numberedScene']=dict(key=v['id'],path=v['path'],calls=len(v['callers']),sharedLines=s['dialogue']['shared'],
                                      voices=s['dialogue']['voiceCounts'])
            row.update(state='new_request',summary='A new unnumbered MQ062 scene requests this key. The numbered comparison has no explicit revision link.')
        elif count['voice']:
            row.update(state='map_shift',summary='The map row moved. Its scene, voice and animation array position still point to the same absent key.')
        elif any('relatedOwner' in x for x in row.get('changes',[])):
            stats['relatedSlots']+=sum('relatedOwner' in x for x in row['changes'])
            row.update(state='generated_owner',summary='A sector slot changed generated owner keys. Both owners request this absent key at the same typed field and byte.')
        elif count['unpaired'] or unspent:
            row.update(state='request_mix',summary='Both builds request the absent key. Some requesting files or physical copies differ.')
            if 'earlierVariant' in row:
                row['summary']='Two 2.5 SQ006 entity variants requested this key at different slots. Only the second variant remains in 2.51.'
            if any('otherCopy' in x for x in row.get('changes',[])):
                row['summary']='Two elevator files retain byte-identical copies and add changed variants with the same texture fields.'
        elif count['typed']:
            row.update(state='changed_owner',summary='Requester bytes changed. The same missing key remains at matching field names and types.')
        else:
            row.update(state='same_request',summary='The same absent key recurs in byte-identical requesting files in both builds.')
    stats['relatedPriorSlots']=len(rotated)
    stats['priorOnlySlots']=sum(len(v)for k,v in left.items()if k not in right)
    return supplied_controls(left,right,old,now)


def scenes(rows,inputs,now,old,stats):
    """Keep revisions inside the build separate from comparisons between builds."""
    versions=inputs['repair-versions']
    actors=inputs['repair-lipsync']
    dialogue=inputs['close-dialogue']
    a,b=({tuple(r) for r in versions.execute('''SELECT db,sceneIndex,changeIndex,revision,before,main,active
           FROM version WHERE cat=?''',(tag,))} for tag in (OLD,CAT))
    need(a==b and len(a)==4438,'Scene links changed')
    history={row['before']:row for row in versions.execute('SELECT * FROM version WHERE cat=?',(CAT,))}
    need(len(history)==len(a),'Ambiguous scene links')
    stats['versionLinks']=len(history)
    direct=defaultdict(set)
    routes=[]
    for tag in (OLD,CAT):
        keys=set()
        for k,src,s,n,pos,actor,voice,provider in actors.execute('''SELECT k,src,sid,ordinal,slot,actor,voice,provider
                FROM actor WHERE cat=? AND present=1''',(tag,)):
            keys.add((k,src,actor,voice,provider))
            if tag==CAT:direct[src,voice,provider].add((s,n,pos,actor,voice))
        routes.append(keys)
    for name,left,right in [('added',routes[1],routes[0]),('removed',routes[0],routes[1])]:
        for k,src,actor,voice,target in sorted(left-right):
            need(k in rows,'Unexpected actor target')
            value=rows[k].setdefault('actorDelta',{})
            value.setdefault(name,[]).append([src,actor,voice,target,bool(old.execute(
                'SELECT 1 FROM providers WHERE k=?',(target,)).fetchone()),bool(now.execute(
                'SELECT 1 FROM providers WHERE k=?',(target,)).fetchone())])
        stats[name+'ActorRoutes']=len(left-right)
    # Primary screenplay lines only. Match the original physical scene, slot, actor
    # and voice before comparing RUIDs to the linked scene's own declared actors.
    lines=defaultdict(set)
    for s,n,pos,speaker,v,uid in dialogue.execute("""SELECT sid,ordinal,slot,speaker,voice,ruid FROM lines
            WHERE cat=? AND speaker IS NOT NULL AND slot IS NOT NULL AND voice IS NOT NULL AND ruid IS NOT NULL
            AND ruid!='0'""",(CAT,)):
        lines[s,n,pos,int(speaker),v].add(uid)
    clips=defaultdict(dict)
    for s,n,pos,actor,v,uid,t,name,gender,mode,line,archive,number,chunk,at in dialogue.execute("""
            SELECT sid,ordinal,slot,actor,voice,ruid,target,name,gender,match,line,archive,rowNum,chunk,byte
            FROM clip WHERE cat=? AND match IN ('revised','direct') ORDER BY rowid""",(CAT,)):
        clips[(s,n,pos,actor,v),t,mode].setdefault((uid,name,gender),(line,archive,number,chunk,at))
    earlier={tuple(x) for x in versions.execute('''SELECT k,src,actor,voice,main,provider FROM comparison
             WHERE cat=? AND confirmed=1''',(OLD,))}
    older=Counter()
    for k,src in actors.execute("SELECT k,src FROM actor WHERE cat=? AND role='unmatched'",(CAT,)):
        if src in history: older[k]+=1
    proof=defaultdict(Counter)
    examples={}
    current=set()
    for r in versions.execute('SELECT * FROM comparison WHERE cat=? ORDER BY rowid',(CAT,)):
        k,src,actor,voice,main,t=(r[name] for name in ('k','src','actor','voice','main','provider'))
        ident=(k,src,actor,voice,main,t)
        link=history[src]
        need(link['main']==main and link['revision']==r['revision'] and link['db']==r['db'],'Revision mismatch')
        p=proof[k]
        p['map']+=1
        linked=direct[main,voice,t]
        need(bool(linked)==bool(r['confirmed']),'Revised actor mismatch')
        if not linked:
            examples[k]=dict(before=src,main=main,voice=voice,mapOnly=t)
            continue
        current.add(ident)
        owner=tuple(r[n] for n in ('sid','ordinal','slot','actor','voice'))
        p['actor']+=1
        p['new']+=ident not in earlier
        original=lines[owner]
        revised=set().union(*(lines[j]for j in linked))
        oldClips=clips[owner,t,'revised']
        same=set(oldClips).intersection(set().union(*(clips[j,t,'direct']for j in linked)))
        matched={c[0] for c in same}
        need(matched<=original&revised,'Clip without matching line and speaker')
        p['oldLines']+=len(original)
        p['sameLine']+=len(original&revised)
        p['sameClipLine']+=len(matched)
        p['clipRequests']+=len(oldClips)
        p['sameClip']+=len(same)
        p['fullActors']+=bool(original and original==matched)
        if k not in examples or (same and 'clip' not in examples[k]) or ident not in earlier:
            e=examples[k]=dict(before=src,main=main,db=r['db'],sceneIndex=r['sceneIndex'],
                changeIndex=r['changeIndex'],version=r['revision'],at=link['byte'],oldActor=list(owner),
                target=t,mapEntry=r['entry'],also25=ident in earlier)
            if same:
                sig=min(same)
                peer=min(j for j in linked if sig in clips[j,t,'direct'])
                oldline,s,n,chunk,at=oldClips[sig]
                newline=clips[peer,t,'direct'][sig][0]
                e.update(mainActor=list(peer),clip=dict(ruid=sig[0],name=sig[1],gender=sig[2],
                    beforeLine=oldline,mainLine=newline,provider=[s,n,chunk,at]))
    need(earlier<=current,'Revised actor control lost')
    stats['newRevisedActors']=len(current-earlier)
    for k,n in older.items():
        p=proof[k]
        row=rows[k]
        row['scene']=dict(earlierActors=n,**p)
        if k in examples:row['scene']['example']=examples[k]
        if p['new']:
            note='A linked MQ062 revision gains a supplied English actor comparison in 2.51.'
        elif p['sameClipLine']:
            note='An explicit scene revision retains at least one line, voice and exact clip name.'
        elif p['actor']:
            note='A revised scene has a supplied actor comparison without a matched primary line and clip.'
        elif p['map']:
            note='The revised voice map has a candidate without actor confirmation.'
        else:
            note='No supplied actor match was found through the recorded scene revision.'
        row['summary']+=' '+note
    stats['priorSceneIDs']=len(older)
    stats['revisionActorIDs']=sum(x['actor']>0 for x in proof.values())
    stats['revisionClipIDs']=sum(x['sameClipLine']>0 for x in proof.values())
    for name in ('actor','oldLines','sameLine','sameClipLine','clipRequests','sameClip','fullActors'):
        stats['revision'+name[0].upper()+name[1:]]=sum(x[name]for x in proof.values())


def physical_set(tag,inputs,documents):
    """Collect field-specific comparisons before combining any overlapping keys."""
    out={}
    def put(k,group,kind,entries,example):
        need(k not in out and entries,'Empty or repeated physical identity')
        out[k]=dict(group=group,kind=kind,values=Counter(entries),example=example)
    materials=defaultdict(list)
    for x in documents('trace-materials',tag)['uses']:
        materials[x['parent']].append(x)
    for k,v in materials.items():
        x=v[0]
        put(k,'material','baseMaterial',[(u['source'],u['sid'],u['owner'],u['state']) for u in v],
           dict(owner=x['source'],sid=x['sid'],ordinal=x['ordinal'],object=x['owner'],byte=x['at'],state=x['state']))
    world=documents('close-world',tag)
    quest=documents('quest-identities',tag,ROOT/'artifacts')
    for x in quest['rows']:
        a=x['placements'][0]
        h=quest['hosts'][a['host']]
        put(x['key'],'world','origin',[(quest['hosts'][m['host']]['key'],quest['hosts'][m['host']]['sid'],
            tuple(m['xyz'])) for m in x['placements']],dict(owner=h['key'],sid=h['sid'],ordinal=h['ordinal'],
            chunk=a['chunk'],record=a['index'],byte=a['offset']))
    for x in world['meshes']:
        m=x['slots'][0]
        put(x['key'],'world','mesh',[(a['host'],a['sid'],a['role'],a['index']) for a in x['slots']],
            dict(owner=m['host'],sid=m['sid'],ordinal=m['ordinal'],chunk=m['chunk'],slot=m['index'],byte=m['offset']))
    for x in documents('world-resolution',tag,ROOT/'artifacts')['rows']:
        if x['kind']=='placement' and x['path']:
            ex=x['example']
            put(x['key'],'world','inplace',[(a['source'],a['sid'],a['slot']) for a in x['imports']],
                dict(owner=ex['key'],sid=ex['sid'],ordinal=ex['ordinal'],chunk=ex['chunk'],byte=ex['offset']))
        if x['kind']=='animation':
            refs=[x['authored'],*x['compiled']]
            put(x['key'],'world','animation',[(a['source'],a['sid'],a['path']) for a in refs],
                dict(owner=x['authored']['source'],byte=x['authored']['offset'],field=x['authored']['path']))
    provider=inputs['p4-providers']
    consumer=inputs['p4-consumers']
    cache=defaultdict(list)
    for k,ed,data in consumer.execute("""SELECT a.key,s.edition,a.data FROM asset a JOIN source s ON a.s=s.s
            WHERE s.cat=? ORDER BY a.key,s.edition""",(tag,)):
        cache[k].extend((ed,u) for u in json.loads(data)['uses'])
    for k,uses in cache.items():
        ed,x=uses[0]
        put(k,'gameplay','flat',[(e,u['flat'],u['index']) for e,u in uses],
            dict(edition=ed,label=x['label'],flat=x['flat'],index=x['index'],at=x['at'],valueAt=x['valueAt']))
    pilot=documents('trace-donor',tag)
    wanted={x['key']:x['counts']['compiledFields'] for x in pilot['rows']}
    packages=defaultdict(list)
    for k,data in provider.execute('SELECT key,data FROM occurrence WHERE cat=? ORDER BY key,pid,slot',(tag,)):
        if k not in wanted: continue
        a=json.loads(data)
        for host in a['source']:
            for f in a['refs']:
                packages[k].append((host['k'],host['sid'],a['sha'],a['slot'],f['index'],f['field'],f['offset']))
    for a in pilot['extraBindings']:
        h=a['host']
        if h.get('pid') is None:
            packages[a['target']].append((h['key'],h['sid'],h['sha'],a['importIndex'],a['component'],a['field'],a['at']))
    for k,count in wanted.items():
        vals=packages[k]
        need(len(vals)==count,'Incomplete component coverage')
        a=vals[0]
        put(k,'pilot','package',vals,dict(owner=a[0],sid=a[1],sha=a[2],slot=a[3],object=a[4],field=a[5],byte=a[6]))
    baseline={a[0]for a in provider.execute('SELECT key FROM physical WHERE cat=?',(tag,))}
    need(out.keys()==baseline,'Physical scope mismatch')
    return out


def compare_physical(rows,inputs,documents,stats,selected):
    a,b=(physical_set(c,inputs,documents)for c in (OLD,CAT))
    need(b.keys()==selected,'Incorrect fresh physical scope')
    for k,x in b.items():
        y=a.get(k)
        value=rows[k]
        stats['physical']+=1
        if y:need(y['kind']==x['kind'],'Physical field family changed')
        count=x['values'].total()
        before=y['values'].total() if y else 0
        paired=(y['values']&x['values']).total() if y else 0
        note=value['physical']=dict(group=x['group'],basis=x['kind'],now=count,prior=before,matched=paired,
            sample251=x['example'],sample25=y['example'] if y else None)
        stats[x['kind']+'Matched']+=paired
        stats[x['kind']+'Current']+=count
        stats[x['kind']+'Prior']+=before
        stats['physicalShared']+=bool(y)
        stats['physicalFull']+=count==before==paired
        if x['kind']=='package':
            left=list((y['values']-x['values']).elements())
            right=list((x['values']-y['values']).elements())
            trans=[]
            for r in right:
                earlier=next((v for v in left if v[2:]==r[2:] and v[0]!=r[0]),None)
                if earlier:
                    trans.append([earlier[0],r[0],*r[2:]])
                    left.remove(earlier)
            if trans:
                note['otherPackageOwners']=trans
                if 'state' in value:
                    value['summary']+=' A different outer owner retains an identical component package and animation field.'
        if 'state' not in value:
            need(y,'Supplemental comparison missing')
            evidence={'origin':'A numeric placement origin recurs in both builds. Its presence does not establish a load request.',
                'mesh':'Both builds contain this absent key in cooked mesh slots.',
                'animation':'Both builds retain this absent animation reference.',
                'package':'Both builds retain compiled component fields naming the absent key.',
                'baseMaterial':'Both builds retain child materials pointing to this absent parent.',
                'flat':'Both builds store the missing resource key in gameplay fields.',
                'inplace':'Both builds refer to this absent sector key.'}
            value.update(state='physical_repeat' if count==before==paired else 'physical_change',summary=evidence[x['kind']])
            if count!=before or paired!=count:
                value['summary']+=' The indexed uses differ.'
        else:
            stats['overlap']+=1


def build():
    fresh=read('fresh-imports')
    pub=json.loads((STORE/'current.json').read_bytes())
    generation=pub['generation']
    pins={tag:pub['catalogs'][tag]['snapshot']for tag in (OLD,CAT)}
    need(fresh['catalog']==CAT and fresh['generation']==generation and fresh['snapshot']==pins[CAT],'Wrong fresh snapshot')
    def document(name,tag=CAT,base=PLAN):
        doc=json.loads((base/(name+'.json')).read_bytes())
        need(doc['generation']==generation and doc['catalogs'][tag]['snapshot']==pins[tag],'Unpinned source '+name)
        return doc['catalogs'][tag]
    stats=Counter()
    selected={x['key'] for x in fresh['physical']}
    ids=selected|{x['key'] for x in fresh['missing']}
    with ExitStack() as stack:
        def open_db(path):
            return stack.enter_context(closing(open_readonly(path)))
        old,now=[open_db(current(HOME,c)) for c in (OLD,CAT)]
        for c in (OLD,CAT):
            need(current(HOME,c).stem==c+'-'+pins[c],'Catalog snapshot changed')
        inputs={x:open_db(STORE/(x+'.sqlite')) for x in ('source-gaps','repair-refs','repair-lipsync','repair-payloads',
            'repair-versions','close-dialogue','p4-consumers','p4-providers')}
        for which in ('p4-providers','p4-consumers'):
            meta=dict(inputs[which].execute('SELECT * FROM metadata'))
            need(meta['generation']==generation and all(meta[c]==pins[c] for c in pins),'Wrong supplemental index')
        rows={k:dict(providers25=old.execute('SELECT count(*) FROM providers WHERE k=?',(k,)).fetchone()[0])
              for k in sorted(ids)}
        need(not any(now.execute('SELECT 1 FROM providers WHERE k=?',(k,)).fetchone() for k in rows),'Current provider found')
        stats.update(ids=len(rows),providers25=sum(bool(v['providers25']) for v in rows.values()))
        controls=compare_imports(fresh,rows,inputs,old,now,document,stats)
        compare_physical(rows,inputs,document,stats,selected)
        scenes(rows,inputs,now,old,stats)
    states=Counter(x['state'] for x in rows.values())
    need(len(rows)==27530 and all(x['summary'] for x in rows.values()),'Incomplete population')
    need(stats['unpairedSlots']==stats['relatedSlots']+stats['extraCopies']+6+5+1==87 and
         len(controls)==stats['priorOnlySlots']==stats['collapsedVariants']==8,'Unreviewed request delta')
    return dict(schema='edgedb.evidence-history.1',catalog=CAT,snapshot=pins[CAT],generation=generation,
        priorCatalog=OLD,priorSnapshot=pins[OLD],counts=dict(stats,states=dict(states)),
        columns=dict(requests=['owner','archive','ordinal','slot','byte','flags','mode','priorArchive','priorOrdinal','priorSlot','priorByte'],
            unpaired25=['owner','archive','ordinal','slot'],firstField=['object','field','byte','type'],
            oldActor=['archive','ordinal','slot','actor','voice'],
            mainActor=['archive','ordinal','slot','actor','voice'],provider=['archive','ordinal','chunk','byte'],
            actorDelta=['scene','actor','voice','target','supplied25','supplied251'],
            otherPackageOwners=['owner25','owner251','packageSha','slot','object','field','byte']),
        scope='Stock 2.5 and 2.51 only. Scene history is distinct from build changes. Comparisons cannot provide the current missing ID.',
        suppliedControls=controls,byID=rows)


if __name__=='__main__':
    result=build()
    text=json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n'
    if '--check' in sys.argv:
        need(text.encode('utf8')==OUT.read_bytes(),'History evidence differs')
    else:
        OUT.write_text(text,encoding='utf8',newline='\n')
    print(result['counts'])
