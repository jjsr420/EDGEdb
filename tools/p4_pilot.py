"""Test the twelve retained donor gaps against game-wide script, equipment and visual evidence."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import json
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME, open_readonly, current
from edgedb.names import depot_id
from edgedb.structures import Objects
from edgedb.smart import unpack, pack
from tools.index_packages import DEST, ROOTS
from tools.impact_components import require
from tools.selection_equipment import DB as SOURCE, twid
from edgedb.p4_chain import DB as CHAIN

REPORT = ROOT/'planning/p4-pilot.json'
TRACE = ROOT/'planning/trace-donor.json'
VERSION = 'p4-pilot-2'
SCAN_VERSION = 'p4-pilot-1'
SMG = 'depot:'+depot_id(r'base\animations\npc\gameplay\man_average\gang\smg\ma_gang_smg_action_combat.anims')
TEMP = DEST/'p4-pilot-scan.zlib'
COVER = 'depot:'+depot_id(r'base\animations\anim_motion_database\cover_action.csv')
ACT = 'depot:'+depot_id(r'base\animations\anim_motion_database\action_animation.actionanimdb')
FINISH = 'depot:'+depot_id(r'base\gameplay\strike\finisher.es')


def scan(folder):
    """Inspect every animation set and every compiled package once per content layout."""
    anim = {}
    with closing(open_readonly(folder/'index.sqlite')) as idx:
        for row in idx.execute("SELECT sha FROM records WHERE root='animAnimSet' ORDER BY shard,meta"):
            ob = Objects(folder,idx,row)
            fx = []
            for obj, chunk in enumerate(ob.objects):
                if chunk[0]!='animAnimEvent_Effect':
                    continue
                fields = {r[0]:r for r in ob.fields(obj)}
                if 'effectName' not in fields:
                    continue
                name = fields['effectName'][5]
                if name and 'kerenzikov' in name.lower():
                    for dest,container,event,event_at in ob.handles:
                        if dest!=obj:
                            continue
                        for t,entry,path,entry_at in ob.handles:
                            if t!=container or path!='events':
                                continue
                            for e,root,where,slot_at in ob.handles:
                                if e!=entry or root!=0:
                                    continue
                                for clip,parent,field,at in ob.handles:
                                    if parent!=entry or field!='animation':
                                        continue
                                    fx.append(dict(object=obj,event=event,at=event_at,entry=entry,slot=where,
                                                   slotAt=slot_at,clip=ob.objects[clip][1],clipAt=at,label=name,
                                                   labelAt=fields['effectName'][2],frame=fields.get('startFrame',[None]*6)[5]))
            anim[row['sha']] = (sum(r[0]=='animAnimEvent_Effect' for r in ob.objects),fx)
        print('Scanned animation sets',len(anim),flush=True)
    cover = {}
    with closing(open_readonly(DEST/'packages.sqlite')) as db:
        for pid,blob in db.execute('SELECT id,payload FROM packages'):
            raw=zlib.decompress(blob)
            if b'animDatabaseCollection' not in raw:
                continue
            data=json.loads(raw)
            refs={(r['index'],r['field']):(data['imports'][r['import']]['target'],r['offset']) for r in data['references']}
            for (obj,path),(target,offset) in refs.items():
                if target!=COVER:
                    continue
                other=refs.get((obj,path.rpartition('.')[0]+'.overrideAnimDatabase'))
                separate=refs.get((obj,'actionAnimDatabaseRef'))
                cover.setdefault(str(pid),[]).append(dict(obj=obj,name=data['objects'][obj]['name'],field=path,at=offset,
                                                          override=other,action=separate))
        print('Cover owners',len(cover),flush=True)
    payload = dict(generation=folder.name,version=SCAN_VERSION,anim=anim,cover=cover)
    TEMP.write_bytes(pack(payload))
    return payload


if __name__=='__main__' and '--scan' in sys.argv:
    scan(DEST/json.loads((DEST/'current.json').read_text('utf8'))['generation'])
    sys.exit()


def objects(stock,folder,idx,key):
    rows=list(stock.execute('SELECT * FROM inspections WHERE k=? ORDER BY sid,ordinal',(key,)))
    require(len({r['sha'] for r in rows})==1,'Missing or ambiguous stock layout')
    return Objects(folder,idx,rows[0]), rows[0]


def provider(stock,key):
    return [dict(r) for r in stock.execute('SELECT sid,ordinal,digest FROM providers WHERE k=? ORDER BY sid,ordinal',(key,))]


def path(stock,key):
    names=[r[0] for r in stock.execute('SELECT DISTINCT name FROM names WHERE k=? ORDER BY name',(key,))]
    return names[0] if len(names)==1 else None


def animation_clip(stock,folder,idx,key,name):
    ob,ref=objects(stock,folder,idx,key)
    chunk,=[i for i,o in enumerate(ob.objects) if o[0]=='animAnimation' and o[1]==name]
    fields={r[0]:r for r in ob.fields(chunk)}
    buf=fields['animBuffer'][6]
    frame,=[r for r in ob.fields(buf) if r[0]=='numFrames']
    return dict(key=key,name=path(stock,key),sid=ref['sid'],ordinal=ref['ordinal'],sha=ref['sha'],chunk=chunk,
                frames=int(frame[5]),frameAt=frame[2],duration=float(fields['duration'][5]),durationAt=fields['duration'][2])


def face(stock,folder,idx):
    faces={}
    for mantis,leaf in ((True,'face_ma_mantisblade_finisher.anims'),(False,'face_ma_finisher_one_handed_blunt.anims')):
        choices=[name for name, in stock.execute(
            'SELECT DISTINCT name FROM names WHERE name LIKE ? AND k IN (SELECT k FROM providers)',('%\\'+leaf,))]
        require(len(choices)==1,'Missing or ambiguous supplied finisher set')
        faces[mantis]=choices[0]
    ob,ref=objects(stock,folder,idx,FINISH)
    imports=dict(stock.execute("SELECT pos,dst FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h'",
                               (FINISH,ref['sid'],ref['ordinal'])))
    scenarios=[]
    for tag,_,at,_,_,value,_ in ob.fields(0):
        if not tag.endswith('.tag') or not value.startswith(('Cyb_MantisBlades','DildoFinisher')):
            continue
        prefix=tag.partition('.')[0]+'.effectExecutors['
        executor,=[t for t,i,field,_ in ob.handles if i==0 and field.startswith(prefix)]
        scenario,=[t for t,i,field,_ in ob.handles if i==executor and field.startswith('finisherScenarios[')]
        fields={r[0]:r for r in ob.fields(scenario)}
        target=imports[fields['targetWorkspot'][6]]
        work,wref=objects(stock,folder,idx,target)
        slots=[]
        for name,row in fields.items():
            if not name.endswith('.syncAnimSlotName'):
                continue
            slot=row[5]
            chunk,=[i for i,obj in enumerate(work.objects) if obj[0]=='workExitAnim'
                    and any(f[0]=='slotName' and f[5]==slot for f in work.fields(i))]
            clip,=[r for r in work.fields(chunk) if r[0]=='animName']
            effect=fields[name.partition('.')[0]+'.effector']
            face_file=faces[value.startswith('Cyb_')]
            facial=animation_clip(stock,folder,idx,'depot:'+depot_id(face_file),clip[5])
            body_key='depot:'+depot_id(face_file.replace('\\face_ma_', '\\ma_'))
            require(stock.execute("SELECT 1 FROM edges WHERE src=? AND dst=? AND label='h'",(target,body_key)).fetchone(),
                    'Expected body import')
            body=animation_clip(stock,folder,idx,body_key,clip[5])
            require(facial['frames']==body['frames'] and abs(facial['duration']-body['duration'])<1e-5,
                    'Clip timing diverged')
            slots.append(dict(slot=slot,slotAt=row[2],chunk=chunk,clip=clip[5],clipAt=clip[2],body=body,
                              facial=facial,effector=effect[5],effectorAt=effect[2]))
        scenarios.append(dict(tag=value,at=at,source=FINISH,sid=ref['sid'],ordinal=ref['ordinal'],scenario=scenario,
                              targetAt=fields['targetWorkspot'][2],target=target,name=path(stock,target),
                              targetSid=wref['sid'],targetOrdinal=wref['ordinal'],slots=slots))
    return scenarios


def cover(stock,folder,idx,cat,hosts,scan,sc):
    route=defaultdict(list)
    for pid,refs in scan['cover'].items():
        for host in hosts.get(int(pid),[]):
            for slot in refs:
                route[slot['action'][0] if slot['action'] else None].append(dict(host=host,**slot))
    cases=[]
    for action,choices in route.items():
        ob,ref=objects(stock,folder,idx,action)
        features=Counter(r[5] for r in ob.fields(0) if r[0].endswith('.animFeatureName') and r[5].startswith('Cover'))
        cases.append(dict(database=action,name=path(stock,action),uses=len(choices),features=features,
                          rows=sum(features.values()),overrides=sum(bool(r['override']) for r in choices),
                          example=choices[0],sid=ref['sid'],ordinal=ref['ordinal']))
    calls=[]
    for r in sc.execute("""SELECT x.owner,x.name,l.src,l.at,l.outerSite,site.name as enclosingCall
                        FROM literal l JOIN symbol x ON x.cat=l.cat AND x.id=l.src
                        LEFT JOIN site ON l.cat=site.cat AND site.at=l.outerSite
                        WHERE l.cat=? AND l.name='CoverAction' ORDER BY l.at""",(cat,)):
        rec=dict(r)
        if r['outerSite'] is None:
            near=sc.execute("SELECT at,name FROM site WHERE cat=? AND src=? AND at>? ORDER BY at LIMIT 1",
                            (cat,r['src'],r['at'])).fetchone()
            if near:
                rec['nextCall']=dict(near)
        calls.append(rec)
    return dict(routes=cases,scriptLiterals=calls)


def actor_evidence(c,s,eligible):
    from tools.p4_chain import read_step
    itemtype=twid('ItemType.Wea_SubmachineGun')
    declared=read_step(c,s,itemtype,'name')
    require(declared['value']=='Wea_SubmachineGun','Weapon type mismatch')
    smgs={r[0] for r in c.execute("SELECT src FROM reference WHERE s=? AND dst=? AND field='itemType'",(s,itemtype))}
    grouped=defaultdict(list)
    for r in c.execute('SELECT * FROM route WHERE s=? ORDER BY actor,item,member',(s,)):
        if r['item'] in smgs:
            grouped[r['actor']].append(r)
    links=[]
    for actor,rows in grouped.items():
        record=read_step(c,s,actor,'entityTemplatePath')
        key='depot:'+record['value']
        if key in eligible:
            entry=dict(rows[0])
            entry={k:str(v) if type(v) is int and v>2**32 else v for k,v in entry.items()}
            links.append(dict(template=key,actor=str(actor),name=record['from'],at=record['at'],
                              valueAt=record['valueAt'],routes=len(rows),route=entry,
                              item=read_step(c,s,rows[0]['item'],'itemType')))
    regular=[r for r in links if (r['name'] or '').startswith('Character.')]
    return dict(type=declared,actors=len(links),templates=len(set(r['template'] for r in links)),
                routes=sum(r['routes'] for r in links),examples=regular[:5],characters=len(regular),
                characterRoutes=sum(r['routes'] for r in regular),
                byNamespace=dict(Counter((r['name'] or '<unnamed>').partition('.')[0] for r in links)))


def cache_evidence(c,cond,cat,eligible,effectors,labels,absent):
    from tools.p4_chain import read_step
    evidence={}
    for s,edition,digest in c.execute('SELECT s,edition,sha FROM source WHERE cat=?',(cat,)):
        require(cond.execute('SELECT sha FROM source WHERE s=?',(s,)).fetchone()[0]==digest,'Condition cache changed')
        effs=[]
        for k in sorted(effectors):
            status=read_step(c,s,int(k),'statusEffect')
            prereq=read_step(c,s,int(k),'prereqRecord')
            node=cond.execute('SELECT handler,fields FROM node WHERE s=? AND k=?',(s,prereq['to'])).fetchone()
            effect=dict(effector=k,status=status,prereq=prereq,handler=node['handler'],fields=json.loads(node['fields']))
            effs.append(effect)
        resource_set={r['key'][6:] for r in absent}
        hits=[]
        for kind,at,raw in c.execute("""SELECT kind,at,v FROM datum JOIN pool USING(s,g)
                    WHERE s=? AND kind IN ('CName','String','raRef:CResource','array:CName','array:String','array:raRef:CResource')
                    AND (v LIKE '%kerenzikov%' OR v LIKE '%cover_action%' OR v LIKE '%mantisblade_01_enemy_face%'
                        OR v LIKE '%face_one_handed_blunt_dildo_finisher%' OR kind LIKE '%CResource')""",(s,)):
            value=json.loads(raw)
            for i,v in enumerate(value if type(value)==list else [value]):
                if v in resource_set or v in labels or v in {r['path'] for r in absent}:
                    hits.append(dict(kind=kind,at=at,idx=i,value=v))
        pilot=twid('Character.Fluff_Vendor_NPC_Base')
        equipment=[read_step(c,s,pilot,f) for f in ('primaryEquipment','secondaryEquipment','defaultEquipment')]
        abilities=[read_step(c,s,pilot,'abilities',i) for i, in c.execute(
            "SELECT idx FROM reference WHERE s=? AND src=? AND field='abilities' ORDER BY idx",(s,pilot))]
        routes=c.execute('SELECT count(*) FROM route WHERE s=? AND actor=?',(s,pilot)).fetchone()[0]
        require(all(r['value']=='0' for r in equipment) and not routes,'Pilot equipment profile changed')
        evidence[edition]=dict(sha=digest,finishers=effs,smg=actor_evidence(c,s,eligible),literalHits=hits,
                               pilot=dict(equipment=equipment,abilities=abilities,routes=routes))
    return evidence


def controls(trace):
    """Accept one evidence row per original stock target with typed uses."""
    rows=trace['rows']
    require(len(rows)==len({r['key']for r in rows})==12,'Expected 12 distinct targets')
    require(Counter(r['path'].rpartition('.')[2]for r in rows)=={'csv':1,'anims':2,'effect':9},
            'Unexpected stock target categories')
    for row in rows:
        require('depot:'+depot_id(row['path'])==row['key'],'Stock target identity drift')
        require(row['counts']['compiledFields']>0 and sum(row['fields'].values())==row['counts']['compiledFields'],
                'Typed field counts differ')
        require(row['example']['kind']+'.'+row['example']['field'] in row['fields'],'Missing typed witness')
    return rows


def stock_targets(stock,cat,trace):
    rows=[]
    with closing(open_readonly(DEST/'packages.sqlite'))as db:
        for r in controls(trace):
            proof=r['example']
            host=proof['host']
            pkg=db.execute("""SELECT p.payload FROM packages p JOIN owners o INDEXED BY owner_result ON o.result=p.result
                  WHERE p.id=? AND p.sha=? AND p.chunk=? AND o.catalog=? AND o.snapshot=? AND o.sid=? AND o.ordinal=? AND o.k=?""",
                  (host['pid'],host['sha'],host['chunk'],cat,trace['snapshot'],host['sid'],host['ordinal'],host['key'])).fetchone()
            require(pkg is not None,'Missing stock witness package')
            data=json.loads(zlib.decompress(pkg[0]))
            binding,=[x for x in data['references'] if x['index']==proof['component'] and x['field']==proof['field']
                      and x['offset']==proof['at']]
            imp=data['imports'][binding['import']]
            k=imp['target']
            spelling=imp['path'] or path(stock,k)
            require(spelling==r['path'] and k==r['key']and imp['offset']==proof['importAt'],
                    'Original package import differs from stock trace')
            require(not provider(stock,k),'Stock provider gained, re-review')
            rows.append(dict(key=k,path=spelling,compiledFields=r['counts']['compiledFields'],
                             providers=[],example=proof))
    return rows


def applicability(events, active):
    """Return relevance only for a supplied, complete set of animation resources."""
    if active is None:
        return dict(result='unknown',reason='No complete animation set selection was supplied.')
    hits=[r for r in events if r['key'] in active]
    return dict(result='true' if hits else 'false',requests=len(hits),sets=len(active),
                reason=f"{len(hits)} direct requests for the missing labels in {len(active)} selected animation sets.")


def analyze(cat,folder,idx,c,v,cond,sc,scan,seq,work,trace):
    pins=dict(v.execute('SELECT * FROM metadata'))
    require(all(dict(d.execute('SELECT * FROM metadata'))['generation']==folder.name for d in (c,v,cond,sc)),
            'Generation mismatch')
    require(current(HOME,cat).stem==cat+'-'+pins[cat] and seq['snapshots'][cat]==work['snapshots'][cat]==pins[cat],
            'Catalog mismatch')
    with closing(open_readonly(current(HOME,cat))) as stock:
        require(trace['snapshot']==pins[cat],'Trace snapshot changed')
        absent=stock_targets(stock,cat,trace)
        labels={}
        hosts=defaultdict(list)
        for h in v.execute('SELECT * FROM visualHost WHERE cat=? ORDER BY sid,ordinal,chunk',(cat,)):
            hosts[h['pid']].append(dict(h))
        cover_cases=cover(stock,folder,idx,cat,hosts,scan,sc)
        face_cases=face(stock,folder,idx)
        effs={x['effector'] for r in face_cases for x in r['slots']}
        missing_fx={r['key'] for r in absent if r['path'].endswith('.effect')}
        missing_face={r['key'] for r in absent if r['path'].endswith('.anims')}
        spawners=defaultdict(set)
        all_fx=Counter()
        for pid,label,key in v.execute("SELECT pid,label,effect FROM visual WHERE label LIKE 'kerenzikov_dodge%'"):
            if hosts.get(pid):
                require(key in missing_fx,'Additional dodge provider')
                spawners[pid].add(label)
                all_fx[key]+=len(hosts[pid])
                require(label not in labels or labels[label]==key,'Competing visual')
                labels[label]=key
        require(set(labels.values())==missing_fx and len(labels)==9,'Missing visual link')
        missing_by_key={r['key']:r for r in absent}
        for label,key in labels.items():
            missing_by_key[key].update(label=label,spawners=all_fx[key])
        deps={s[role]['key']for t in face_cases for s in t['slots']for role in ('body','facial')}
        sets=events=0
        consumers=[]
        control_sets=set()
        for sid,ordinal,key,sha in stock.execute("SELECT sid,ordinal,k,sha FROM inspections WHERE status='decoded'"):
            entry=scan['anim'].get(sha)
            if entry is None:
                continue
            sets+=1
            events+=entry[0]
            if key in deps:
                control_sets.add(key)
            for hit in entry[1]:
                if hit['label'] in labels:
                    consumers.append(dict(**hit,sid=sid,ordinal=ordinal,key=key,sha=sha,
                                          target=labels[hit['label']],inControl=key in deps))
        smg_links=[]
        tracked=missing_face|{SMG}
        targets={i:[(j,x) for j,x in enumerate(slots) if x[1] in tracked]
                 for i,slots in enumerate(seq['sequences']) if any(x[1] in tracked for x in slots)}
        face_links=Counter()
        for pid,obj,kind,name,channel,sequence,offsets in seq['groups']:
            if pid not in hosts:
                continue
            for j,(slot,target,priority,variables) in targets.get(sequence,[]):
                if target in missing_face:
                    face_links[target]+=len(hosts[pid])
                if target==SMG:
                    for host in hosts[pid]:
                        smg_links.append(dict(host=host,component=obj,channel=channel,slot=slot,
                            at=offsets[j][0],variables=variables,variablesAt=offsets[j][2],
                            allMissingLabels=spawners.get(pid)==set(labels)))
        for key in missing_face:
            missing_by_key[key]['setupUses']=face_links[key]
        work_links=[dict(key=r['key'],chunk=r['chunk'],sid=r['sid'],ordinal=r['ordinal'],slot=x[0],at=x[4],variables=x[3])
                    for r in work['catalogs'][cat]['work'] for x in r['rows'] if x[1]==SMG]
        matches={r['host']['depot'] for r in smg_links if r['allMissingLabels'] and r['variables']==['Wea_SubmachineGun']}
        cache=cache_evidence(c,cond,cat,matches,effs,set(labels),absent)
        for record in cache.values():
            for example in record['smg']['examples']:
                sample=next(r for r in smg_links if r['host']['depot']==example['template'] and r['allMissingLabels'])
                example['setup']=sample
                example['visual']=dict(v.execute(
                    'SELECT * FROM visual WHERE pid=? AND label=? ORDER BY handleAt LIMIT 1',
                    (sample['host']['pid'],consumers[0]['label'])).fetchone())
                require(example['visual']['effect']==consumers[0]['target'],'Inconsistent spawner target')
            require({r['status']['target'] for r in record['finishers']}==
                    {'BaseStatusEffect.ForceKill','BaseStatusEffect.Unconscious'} and
                    all(r['handler']=='TemporalPrereq' and any(f['field']=='duration' and f['value']==3.0
                        for f in r['fields']) for r in record['finishers']),'Unexpected finisher effects')
        script_hits=[dict(r) for r in sc.execute('SELECT src,at,name,kind FROM literal WHERE cat=?',(cat,))
                     if r['name'] in labels or r['name'] in {x['path'] for x in absent}]
        counts=dict(paths=len(absent),compiledFields=sum(r['compiledFields'] for r in absent),exactProviders=0,
                    coverControllers=sum(r['uses'] for r in cover_cases['routes']),
                    coverOverrides=sum(r['overrides'] for r in cover_cases['routes']),
                    scriptCoverLiterals=len(cover_cases['scriptLiterals']),facialSetupEntries=sum(face_links.values()),
                    finisherScenarios=len(face_cases),syncSlots=sum(len(f['slots']) for f in face_cases),
                    animationSets=sets,effectEvents=events,smgEvents=len(consumers),controlSets=len(control_sets),
                    controlEvents=sum(r['inControl'] for r in consumers),dodgeSpawners=sum(all_fx.values()),
                    smgSetupSlots=len(smg_links),smgWorkspotSlots=len(work_links),linkedTemplates=len(matches),
                    linkedEp1Actors=cache['ep1']['smg']['actors'],linkedEp1Routes=cache['ep1']['smg']['routes'],
                    characterRecords=cache['ep1']['smg']['characters'],characterRoutes=cache['ep1']['smg']['characterRoutes'],
                    exactScriptLiterals=len(script_hits),exactCacheLiterals=sum(len(r['literalHits']) for r in cache.values()))
        require({r['key'] for r in consumers}=={SMG} and not counts['controlEvents'] and counts['controlSets']==len(deps)==4,
                'Changed animation control')
        require(counts['syncSlots']==9 and counts['finisherScenarios']==5,'Changed facial control')
        require(not counts['coverOverrides'] and not script_hits and not counts['exactCacheLiterals'],
                'New override or literal evidence')
        require({r['rows'] for r in cover_cases['routes']}=={0,114} and counts['scriptCoverLiterals']==4,
                'Changed cover control')
        direct=applicability(consumers,control_sets)
        smg_only=applicability(consumers,{SMG})
        require(direct['result']=='false' and smg_only['requests']==9,'Pilot applicability changed')
        return dict(snapshot=pins[cat],counts=counts,
            summary='All 12 original IDs remain absent. Independent cover and finisher routes exist. The stored SMG set requests all nine missing dodge effects.',
            findings=[
                dict(title='Cover database',detail=f"{counts['coverControllers']:,} compiled controller slots retain the missing table. None has a stored override. The normal action database contains 114 Cover features and variants. The exo database has none. All four script literals occur in state-machine contexts."),
                dict(title='Facial finishers',detail='Five scenarios share nine sync slots with matching body and facial clip timing. Mantis and blunt finishers reference different gameplay effects, ForceKill and Unconscious. Their 3.0 duration inputs do not prove actual playback.'),
                dict(title='Kerenzikov dodge effects',detail=f"Only the SMG control requests the nine names across {sets:,} sets. {len(matches):,} templates pair the SMG variable with all nine descriptors. {counts['characterRecords']:,} Character records on those templates have matching expansion-inclusive equipment candidates."),
                dict(title='Stock comparison',detail='The four body and facial finisher sets carry no matching dodge requests. All four stock caches list zero primary, secondary and default equipment IDs for Character.Fluff_Vendor_NPC_Base. This record alone cannot determine dynamic requests.')],
            absent=absent,cover=cover_cases,finishers=face_cases,editions=cache,scriptHits=script_hits,
            smg=dict(key=SMG,name=path(stock,SMG),events=consumers,exampleSlots=smg_links[:5],workspots=work_links,
                     controlSets=sorted(control_sets),applicability=dict(finishers=direct,smg=smg_only,unspecified=applicability(consumers,None))))


def main():
    folder=DEST/json.loads((DEST/'current.json').read_text('utf8'))['generation']
    data=unpack(TEMP.read_bytes()) if '--reuse' in sys.argv and TEMP.is_file() else scan(folder)
    require(data['generation']==folder.name and data['version']==SCAN_VERSION,'Changed scan')
    trace=json.loads(TRACE.read_bytes())
    require(trace['version']=='trace-donor-1' and trace['generation']==folder.name,'Stock trace generation drift')
    seq=unpack((DEST/'selection-animation-1.zlib').read_bytes())
    work=unpack((DEST/'selection-animation-1-work.zlib').read_bytes())
    result=dict(version=VERSION,generation=folder.name,traceSha=sha256(TRACE.read_bytes()).hexdigest(),catalogs={})
    with closing(open_readonly(folder/'index.sqlite')) as idx, closing(open_readonly(SOURCE)) as c, \
         closing(open_readonly(CHAIN)) as v, closing(open_readonly(DEST/'p4-conditions.sqlite')) as cond, \
         closing(open_readonly(DEST/'p4-scripts.sqlite')) as sc:
        for cat in ROOTS:
            report=analyze(cat,folder,idx,c,v,cond,sc,data,seq,work,trace['catalogs'][cat])
            print(cat,report['counts'],flush=True)
            result['catalogs'][cat]=report
    if '--check' in sys.argv:
        # Fresh scans retain tuple-valued targets. The cached form uses JSON arrays.
        stored=json.loads(REPORT.read_text('utf8'))
        require(json.loads(json.dumps(result,allow_nan=False))==stored,'Stale pilot report')
    else:
        pending=REPORT.with_suffix('.stage.json')
        pending.write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')
        pending.replace(REPORT)


if __name__=='__main__':
    main()

