"""Reconcile static scene event references with the screenplay, independent of the dialogue maps."""
from collections import Counter,defaultdict,deque
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from functools import lru_cache
import json,re,sys,sqlite3,zlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import ROOTS,DEST
from edgedb.storage import open_readonly
from edgedb.storage import HOME as HOME, current as current
from edgedb.structures import Objects

DB=DEST/'trace-scene-events.sqlite'
VERSION='scene-consumers-v2'
DATA=DEST/'trace-scenes.sqlite'
PLAN=ROOT/'planning'
AT=re.compile(r'(entryPoints|screenplayStore\.lines|screenplayStore\.options|locStore\.vdEntries|locStore\.vpEntries)\[(\d+)\]\.(.+)')
DESTINATION=re.compile(r'outputSockets\[(\d+)\]\.destinations\[(\d+)\]\.nodeId.id')
GRAPH=re.compile(r'graph\[\d+\]')


def need(ok,label):
    if not ok:
        raise ValueError(label)


@lru_cache(1)
def index(folder):
    return open_readonly(folder/'index.sqlite')


def inspect_scene(data):
    folder,sha=data
    db=index(folder)
    obj=Objects(folder,db,dict(sha=sha))
    info=db.execute('SELECT unknownBytes,opaque FROM records WHERE sha=?',(sha,)).fetchone()
    need(obj.objects[0][0]=='scnSceneResource','unexpected scene')
    incoming=defaultdict(list)
    graph={dst for dst,src,field,_ in obj.handles if src==0 and field=='sceneGraph'}
    nodes={dst for dst,src,field,_ in obj.handles if src in graph and GRAPH.fullmatch(field)}
    for dst,src,field,at in obj.handles:
        incoming[dst].append((src,field,at))
    node_ids={}
    edges=defaultdict(list)
    entries=[]
    events=[]
    properties={}
    actors=defaultdict(list)
    refs=Counter()
    entries_by_type=defaultdict(dict)
    for i,chunk in enumerate(obj.objects):
        fields={}
        lookup=[]
        for f,t,at,n,kind,v,slot in obj.fields(i):
            if i==0:
                if f.endswith('.actorId.id') and f.startswith(('actors[','playerActors[')):
                    actors[v].append([f.split('[')[0],at])
                m=AT.fullmatch(f)
                if m and v is not None:
                    prefix,order,member=m.groups()
                    if member=='content':
                        v=len(v)
                    if member in ('itemId.id','locstringId.ruid','variantId.ruid','vpeIndex','signature.val','content',
                                'usage.playerGenderMask.mask','nodeId.id','speaker.id','name'):
                        key=prefix,int(order)
                        entries_by_type[key][member]=(v,at)
                continue
            if chunk[0]=='scnDialogLineEvent' and kind in ('scalar','enum') and f not in ('screenplayLineId.id','id.id'):
                properties.setdefault(i,{})[f]=[v,at]
            if chunk[0]=='scnChoiceNode' and (f=='mode' or f.endswith(('.type.properties','.exDataFlags')) or '.iconTagIds[' in f):
                properties.setdefault(i,{})[f]=[v,at]
            if t=='scnscreenplayItemId':
                lookup.append(f)
            if lookup and f.endswith('.id'):
                fields[f]=(v,at)
            if i in nodes:
                if f=='nodeId.id':
                    node_ids[i]=v
                if DESTINATION.fullmatch(f):
                    edges[i].append((v,at))
        for f in lookup:
            refs[chunk[0],re.sub(r'\[\d+\]','[]',f)]+=1
            value,at=fields.get(f+'.id',(None,None))
            events.append((i,chunk[0],f,value,at))
    variants=defaultdict(list)
    items=[]
    counts=Counter(nodes=len(nodes),graph=len(graph),chunks=len(obj.objects),unknownBytes=info[0],opaque=info[1])
    for (prefix,j),vals in entries_by_type.items():
        def v(k, vals=vals):
            return vals.get(k,(None,None))[0]
        if prefix=='entryPoints' and v('nodeId.id') is not None:
            entries.append((j,*vals['nodeId.id']))
        if prefix=='locStore.vdEntries':
            counts['descriptors']+=1
            vp=v('vpeIndex')
            if vp is None or v('variantId.ruid') is None or v('locstringId.ruid') is None:
                counts['missingDescriptor']+=1
                continue
            payload=entries_by_type.get(('locStore.vpEntries',int(vp)),{})
            if payload.get('variantId.ruid',(None,))[0]!=v('variantId.ruid'):
                counts['variantMismatch']+=1
                continue
            counts['paired']+=1
            length,at=payload.get('content',(0,None))
            variants[v('locstringId.ruid')].append((j,int(vp),v('variantId.ruid'),v('signature.val'),length,at))
        if prefix.startswith('screenplayStore.'):
            items.append([prefix.split('.')[-1],j,v('itemId.id'),v('locstringId.ruid'),v('speaker.id'),
                          v('usage.playerGenderMask.mask'),vals.get('itemId.id',(None,None))[1]])
    for item in items:
        item.append(variants.get(item[3],[]))
    # Match only explicit, unique node identifiers. A socket route is static evidence.
    by_id=defaultdict(list)
    for i,num in node_ids.items():
        by_id[num].append(i)
    counts['duplicateNodeIds']=sum(len(v)>1 for v in by_id.values())
    counts['missingNodeIds']=len(nodes)-len(node_ids)
    queue=deque()
    seen={}
    for j,num,at in entries:
        if len(by_id[num])==1:
            i=by_id[num][0]
            seen[i]=[None,j,at]
            queue.append(i)
    counts['entries']=len(entries)
    while queue:
        i=queue.popleft()
        for dest,offset in edges[i]:
            if len(by_id[dest])!=1:
                continue
            n=by_id[dest][0]
            if n not in seen:
                seen[n]=[i,None,offset]
                queue.append(n)
    counts['reachable']=len(seen)
    links=[]
    for event in events:
        i=event[0]
        q=deque([(i,[])])
        prior={i}
        hosts=[]
        while q:
            item,path=q.popleft()
            if item in nodes:
                hosts.append((item,node_ids.get(item),item in seen,path))
                continue
            for src,f,at in incoming[item]:
                if src>0 and src not in prior:
                    prior.add(src)
                    q.append((src,path+[(src,f,at)]))
        links.append([*event,hosts])
    result=dict(counts=counts,items=items,events=links,refs=[(*k,v) for k,v in refs.items()],
                nodes=node_ids,routes=seen,properties=properties,actors=actors)
    return sha,zlib.compress(json.dumps(result,separators=(',',':')).encode(),2)


def jobs():
    with closing(open_readonly(DEST/'close-lines.sqlite')) as src:
        return [sha for sha, in src.execute("SELECT DISTINCT sha FROM owner WHERE mode='scene' ORDER BY sha")]


def collect(fresh=False):
    meta=json.loads((DEST/'current.json').read_bytes())
    folder=DEST/meta['generation']
    with closing(sqlite3.connect(DB)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS scenes(sha TEXT PRIMARY KEY,version TEXT,blob BLOB) WITHOUT ROWID')
        known=set() if fresh else {s for s, in db.execute('SELECT sha FROM scenes WHERE version=?',(VERSION,))}
        todo=[(folder,s) for s in jobs() if s not in known]
        with ProcessPoolExecutor(max_workers=4) as pool:
            for i,(sha,data) in enumerate(pool.map(inspect_scene,todo,chunksize=12),1):
                db.execute('INSERT OR REPLACE INTO scenes VALUES(?,?,?)',(sha,VERSION,data))
                if i%500==0 or i==len(todo):
                    db.commit()
                    print('Scene payloads',i,len(todo),flush=True)


if __name__=='__main__' and '--check' not in sys.argv and '--report' not in sys.argv:
    collect('--fresh' in sys.argv)


def load_scene(db,sha):
    row=db.execute('SELECT blob FROM scenes WHERE sha=? AND version=?',(sha,VERSION)).fetchone()
    need(row is not None,'Missing scene index or wrong version')
    return json.loads(zlib.decompress(row[0]))


def validate_scene(scene):
    by_id={x[2]:x for x in scene['items']}
    need(len(by_id)==len(scene['items']) and None not in by_id,'Non-unique screenplay item')
    ids=defaultdict(list)
    for j,(chunk,cls,field,key,offset,hosts) in enumerate(scene['events']):
        need(key in by_id and offset is not None,'Missing screenplay item')
        need(cls in ('scnDialogLineEvent','scnChoiceNode'),'New binding class')
        choice=field.startswith('options[')
        need(choice==(by_id[key][0]=='options'),'Mixed choice and line')
        need(any(connected for node,num,connected,path in hosts),'No graph route for event')
        ids[key].append(j)
    return ids


ADDITIONAL=re.compile(r'additionalSpeakers\.speakers\[(\d+)\]\.actorId.id')


def secondary(scene,event):
    fields=scene['properties'].get(str(event[0]),{})
    for f,(v,at) in fields.items():
        match=ADDITIONAL.fullmatch(f)
        if match:
            tag=fields.get('additionalSpeakers.role',['unspecified'])[0]
            yield int(v),int(match[1]),at,tag


def clip_names(animation,cat):
    result=defaultdict(set)
    for key,rows in animation['catalogs'][cat]['sets'].items():
        for row in rows:
            for name,*_ in animation['shapes'][row['sha']][0]:
                if name and re.fullmatch('[mf]_[0-9a-fA-F]{8,16}',name):
                    result[key].add(name)
    return result


def process(cat,pub,src,events,li,au,dialogue,vs,out,anim):
    snapshot=pub['catalogs'][cat]['snapshot']
    need(snapshot==src.execute('SELECT snapshot FROM pin WHERE cat=?',(cat,)).fetchone()[0],'Source pin')
    actors=defaultdict(dict)
    raw=Counter()
    direct=set()
    for row in li.execute('SELECT * FROM actor WHERE cat=? ORDER BY rowid',(cat,)):
        group=actors[row['sid'],row['ordinal']]
        need(row['actor'] is not None and row['actor'] not in group,'ambiguous actor')
        group[row['actor']]=row
        raw[row['k']]+=1
        if row['present']:
            direct.add(row['k'])
    old=defaultdict(set)
    revised=set()
    for k,sid,n,a,provider in vs.execute('SELECT k,sid,ordinal,actor,provider FROM comparison WHERE cat=? AND confirmed=1',(cat,)):
        old[sid,n,a].add(provider)
        revised.add(k)
    extra_clips=clip_names(anim,cat)
    n=Counter(ids=len(raw),actorRows=sum(raw.values()))
    scores={k:Counter() for k in raw}
    samples=[]
    outcomes=Counter()
    definitions=Counter()
    aliases=Counter()
    paths={}
    references=0
    for key,path,sid,ordinal,sha in src.execute("SELECT k,path,sid,ordinal,sha FROM owner WHERE cat=? AND mode='scene' ORDER BY sid,ordinal",(cat,)):
        scene=load_scene(events,sha)
        n['files']+=1
        n.update(scene['counts'])
        lookup=validate_scene(scene)
        by_actor=actors.get((sid,ordinal),{})
        variants={r['line']:r for r in au.execute('SELECT * FROM variants WHERE cat=? AND sid=? AND ordinal=?',(cat,sid,ordinal))}
        lines={r['line']:r for r in dialogue.execute('SELECT * FROM lines WHERE cat=? AND sid=? AND ordinal=?',(cat,sid,ordinal))}
        proof=[]
        seen=set()
        n['screenplayBindings']+=len(scene['events'])
        n['filesWithBindings']+=bool(lookup)
        n['bindingsInPartial']+=len(scene['events']) if scene['counts']['unknownBytes'] or scene['counts']['opaque'] else 0
        for cls,field,num in scene['refs']:
            definitions[cls+'.'+field]+=num
        for typ,i,item,uid,speaker,mask,at,v in scene['items']:
            used=lookup.get(item,[])
            n[typ]+=1
            n[typ+'Bound']+=bool(used)
            if typ!='lines':
                continue
            row=lines[i]
            need((row['item'],row['ruid'],row['speaker'])==(item,uid,speaker),'Different screenplay')
            n['boundNoActor']+=bool(used) and speaker is None
            n['boundNoLocale']+=bool(used) and not row['locales']
            var=variants.get(i)
            if var:
                n['priorRows']+=1
                who=var['actor']
                rec=by_actor[who]
                need(rec['k']==var['k'] and str(who)==speaker and uid==var['ruid'],'Actor mismatch')
                scores[var['k']]['assigned']+=1
                if used:
                    n['usedRows']+=1
                    scores[var['k']]['primary']+=1
                    sound=var['sound']!='no primary map'
                    clip=bool(var['direct']|var['revised']|var['other'])
                    actor_type=scene['actors'].get(speaker,[])
                    need(len(actor_type)==1,'Non-unique active actor')
                    player=actor_type[0][0]=='playerActors'
                    scores[var['k']]['noClip']+=not clip
                    scores[var['k']]['speech']+=sound
                    outcomes[('player' if player else 'actor',sound,clip)]+=1
                    if sound and not clip:
                        n['speechNoClip']+=1
                        n['playerSpeechNoClip']+=player
                    if not sound and not clip:
                        n['noPrimaryOrClip']+=1
                    n['directRows']+=bool(var['direct'])
                    n['revisedRows']+=bool(var['revised'])
                    n['outsideRows']+=bool(var['other'])
                else:
                    n['noEventRows']+=1
                for j in used or [None]:
                    proof.append((cat,rec['k'],key,sid,ordinal,who,i,uid,j,'primary' if used else 'unbound',None,None,
                               var['direct'],var['revised'],var['other'],var['sound']))
                    seen.add(who)
            for j in used:
                ev=scene['events'][j]
                for who,ix,actor_at,tag in secondary(scene,ev):
                    n['extraFields']+=1
                    if who not in by_actor:
                        n['extraOutside']+=1
                        continue
                    rec=by_actor[who]
                    gap=rec['k']
                    targets=old.get((sid,ordinal,who),set())
                    exact=rev=0
                    for sex,bit in [('male',2),('female',1)]:
                        name=row[sex]
                        if name and name in extra_clips.get(rec['provider'],()):
                            exact|=bit
                        if name and any(name in extra_clips.get(p,()) for p in targets):
                            rev|=bit
                    scores[gap]['additional']+=1
                    scores[gap]['extraExact']+=bool(exact)
                    scores[gap]['extraRevised']+=bool(rev)
                    scores[gap]['onlyLipsync']+=tag=='OnlyLipsync'
                    n['extraBound']+=1
                    n['extraExact']+=bool(exact)
                    n['extraRevised']+=bool(rev)
                    aliases[tag]+=1
                    seen.add(who)
                    proof.append((cat,gap,key,sid,ordinal,who,i,uid,j,'additional',ix,actor_at,exact,rev,None,None))
                    if len(samples)<8 and exact and tag=='OnlyLipsync':
                        samples.append(dict(id=gap,title=path.split('\\')[-1],
                            detail=f"Dialogue event {ev[0]} explicitly lists actor {who} at byte {actor_at} for lip-sync only. Its mapped animation set contains a clip for string {uid}."))
        for actor,record in by_actor.items():
            if actor not in seen:
                proof.append((cat,record['k'],key,sid,ordinal,actor,None,None,None,'no assigned line',None,None,None,None,None,None))
        out.executemany('INSERT INTO uses VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',proof)
        references+=len(proof)
    n['useRows']=references
    for gap,path in out.execute('SELECT k,path FROM names WHERE cat=? ORDER BY k',(cat,)):
        if gap in scores:
            paths[gap]=path
    need(len(paths)==len(scores),'missing path')
    stats=Counter()
    for gap,x in sorted(scores.items()):
        mode='primary' if x['primary'] else 'additional' if x['additional'] else 'unbound' if x['assigned'] else 'no assigned line'
        route='mapped' if gap in direct else 'revised' if gap in revised else 'no map'
        stats[mode,route]+=1
        n['withEvent']+=mode in ('primary','additional')
        n['noEvent']+=mode in ('unbound','no assigned line')
        n['unbound']+=mode=='unbound'
        n['noLine']+=mode=='no assigned line'
        n['additionalOnly']+=mode=='additional'
        n['newClipIds']+=mode=='additional' and bool(x['extraExact'] or x['extraRevised'])
        n['noMapWithEvent']+=route=='no map' and mode in ('primary','additional')
        out.execute('INSERT INTO classification VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (cat,gap,paths[gap],mode,route,raw[gap],x['assigned'],x['primary'],x['additional'],x['onlyLipsync'],
             x['extraExact'],x['extraRevised'],x['speech'],x['noClip'],x['assigned']-x['primary']))
    print(cat,n,stats,aliases,outcomes,flush=True)
    return dict(snapshot=snapshot,counts=n,definitions=dict(definitions),additionalRoles=dict(aliases),
                groups=[dict(mode=m,route=r,ids=v) for (m,r),v in sorted(stats.items())],
                speakerEvidence=[dict(speaker=s,speech=a,clip=k,rows=v) for (s,a,k),v in sorted(outcomes.items())],
                examples=samples)


def replay(check):
    from contextlib import ExitStack
    from itertools import zip_longest
    meta=json.loads((DEST/'current.json').read_bytes())
    result=dict(generation=meta['generation'],version=VERSION,catalogs={})
    animation=json.loads(zlib.decompress((DEST/'animation-sets.zlib').read_bytes()))
    need(animation['generation']==meta['generation'],'stale animation index')
    tmp=DATA.with_suffix('.next')
    with ExitStack() as stack:
        def read(name):
            return stack.enter_context(closing(open_readonly(DEST/(name+'.sqlite'))))
        out=stack.enter_context(closing(sqlite3.connect(':memory:' if check else tmp)))
        out.executescript("""
        DROP TABLE IF EXISTS classification; DROP TABLE IF EXISTS uses;
        CREATE TABLE classification(cat TEXT,k TEXT,path TEXT,mode TEXT,route TEXT,actors INT,assigned INT,
        primaryRows INT,additional INT,onlyLipsync INT,extraExact INT,extraRevised INT,speech INT,noClip INT,
        unbound INT,PRIMARY KEY(cat,k)) WITHOUT ROWID;
        CREATE TABLE uses(cat TEXT,k TEXT,src TEXT,sid INT,ordinal INT,actor INT,line INT,ruid TEXT,event INT,
          role TEXT,extraIndex INT,actorByte INT,direct INT,revised INT,other INT,sound TEXT);
        CREATE TEMP TABLE names(cat TEXT,k TEXT,path TEXT);
        """)
        out.executemany('INSERT INTO names VALUES(?,?,?)',read('repair-refs').execute("SELECT cat,k,path FROM gap WHERE ext='anims'"))
        dbs=[read(name) for name in ('close-lines','trace-scene-events','repair-lipsync','close-audio','close-dialogue','repair-versions')]
        for cat in ROOTS:
            with out:
                row=process(cat,meta,*dbs,out,animation)
                result['catalogs'][cat]=row
                summary(row)
        out.execute('CREATE INDEX per_target ON uses(cat,k)')
        if check:
            prior=read('trace-scenes')
            for table,order in [('classification','cat,k'),('uses','rowid')]:
                sql='SELECT * FROM '+table+' ORDER BY '+order
                for a,b in zip_longest(out.execute(sql),prior.execute(sql)):
                    need(b is not None and a==tuple(b),'Different '+table)
    report=PLAN/'trace-scenes.json'
    if check:
        need(json.loads(report.read_bytes())==result,'Different scene summary')
    else:
        tmp.replace(DATA)
        report.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n','utf8')


def summary(row):
    n=row['counts']
    row.update(summary=f"{n['withEvent']:,} of {n['ids']:,} missing scene animation IDs have at least one explicit event connection. The other {n['noEvent']:,} have no linked event in these scene fields.",
       findings=[dict(title='Graph to line',detail=f"All {n['screenplayBindings']:,} screenplay references in decoded events and choice nodes have a path from a scene entry. The scan covers {n['files']:,} physical scenes."),
                 dict(title='Additional speakers',detail=f"{n['extraBound']:,} event fields identify extra speakers with missing imports. For {n['additionalOnly']:,} IDs these are the only event links. {n['newClipIds']:,} of those IDs have an exact clip in a direct or revised map."),
                 dict(title='No event connection',detail=f"{n['noLine']:,} IDs have no explicit assigned line. Another {n['unbound']:,} have assigned lines without a linked event. Unparsed bytes and native code may contain other uses."),
                 dict(title='Speech with neither clip',detail=f"Of {n['speechNoClip']:,} linked primary speaker lines with audio and neither clip, {n['playerSpeechNoClip']:,} use a stored player actor. Playback requirements remain unverified.")])


if __name__=='__main__' and '--collect' not in sys.argv:
    replay('--check' in sys.argv)
