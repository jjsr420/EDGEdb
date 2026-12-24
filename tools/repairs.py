"""Build and independently replay the offline EDGE repair reader."""
from contextlib import closing
import json
from pathlib import Path
from hashlib import sha256
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import open_readonly
from edgedb.hud import stylesheet
from edgedb.repairs import PLAN,FOLDER,study_file

STUDIES=[
 ('refs','02','External references','ids','Unmatched IDs','Only registered game files are indexed. See Source comparison for the inventory. A localized match applies only to the actors recorded in the map.'),
 ('trust','00','Source comparison','common','Missing in both builds','Every source is selected by its game inventory path and local fingerprint. The available GOG records have no publisher file checksums.'),
 ('containers','00','Archives and caches','files','Files per build','The four historical locations share one installation lineage. Their fingerprints measure agreement among copies. Independent verification is pending.'),
 ('integrity','00','Archive integrity','ownerFailures','Requester mismatches','Three video digests differ in each build. Archive checks cannot detect every repack.'),
 ('caches','00','Script and TweakDB sources','pinnedFiles','Official cache paths','The local checks cover the selected files and SDK source names. Game execution remains unverified.'),
 ('fences','04','Record rows and squad fences','withFlats','Shared gaps with fields','A matching class or stored value cannot establish how native record lookup behaves. The 24 IDs remain absent from the record tables.'),
 ('surfaces','03','Material assignments','tracedParents','Parents with a traced use','A mesh assignment or particle emitter can refer to an absent parent. No material has been substituted or rendered.'),
 ('text','02','Subtitle paths and scene text','fullyMatchedPaths','Paths with all bound IDs located','A shared string ID in another supplied file cannot establish a path redirect. Partial scene decoding may omit bindings.'),
 ('events','03','Dialogue event routes','withEvent','IDs with events','A stored path from an entry point cannot prove that the event runs. Opaque fields and native code may provide other uses.'),
 ('donor','03','Cover, face and dodge','pairedDependencies','Facial bindings traced','The underlying 12 keys remain absent. Matching an event ID or a workspot animation cannot prove an automatic replacement.'),
 ('dispatch','04','Script target reductions','single','Single targets','The results apply to the selected game hierarchy and supported control flow. Invocation and native results remain unobserved.'),
 ('videos','01','Video boundaries','validFrames','Frames checked','Three recorded digests still differ. All decoded frame boundaries are valid. The cause remains unknown.'),
 ('install','00','GOG inventory','matched','Expected archives','The 2.5 label refers to 2.5_RedModFix. GOG lists expected files here without publisher checksums.'),
 ('alternatives','02','Sector and appearance changes','exactAlternatives','Local sector matches','Equal bytes under a different path cannot establish a redirect. Partial component matches do not supply an appearance.'),
 ('scenes','02','MQ062 scene differences','extraScenes','Extra scenes','Shared dialogue IDs can have different voice assignments. The numbered scenes have their own callers and lip-sync mappings.'),
 ('dialogue','02','Dialogue and subtitles','directIds','Direct clip matches','An identical string ID or clip name identifies supplied data. Scene selection, playback and the missing source paths are separate questions.'),
 ('audio','02','Speech and clip variants','noClipsWithAudio','Speech without clips','Stored speech and animation names are separate evidence. Two map entries per build omit the string ID. Neither field selection nor playback has been verified.'),
 ('voice','02','Alternate voices','allLines','Actors with every line','These matches combine exact clip names, the same scene directory and a matching voice prefix in supplied audio. No redirect or engine choice is implied.'),
 ('reach','02','Who can reach it','reached','IDs with routes','Static paths combine all stock providers. No route from the six selected start groups still leaves room for native or dynamic callers.'),
 ('origins','02','Full source chains','explained','Additional chains','A file with no incoming references or a cycle can be a starting point in this graph. A path through stored references cannot establish activation.'),
 ('versions','02','Scene changes','additional','Extra comparisons','The revised scene supplies the animation. The earlier scene still has no direct match for that use.'),
 ('payloads','01','Payload comparison','changed bytes','Changed contents','A content difference does not establish which provider the game selects.'),
 ('identity','01','Depot names','remaining','Still unnamed','The counts start after the scene pass. The remaining files have a physical row and a root class. Their original path strings are unavailable.'),
 ('names','01','Earlier scene names','recovered','Scene names','See Depot names for the later mesh and character search and the current counts.'),
 ('structures','03','Internal fields','bounded','Buffer files','See Vegetation wind and Traffic grid for the 400 buffer files. Inferred channel offsets and unnamed parameters still need independent confirmation.'),
 ('wind','03','Vegetation wind','blocks','Numeric blocks','The byte layout is reproducible. Individual wind parameter meanings remain unverified.'),
 ('rigs','03','Indexed skin weights','maskRecovery','Mask recoveries','Stored masks limit candidate chunks. Name coverage cannot establish the selected rig, normalization policy or final pose.'),
 ('parents','03','Material inputs','sameInputs','Matching inputs','The bullet-hole material lacks three external textures. The 135 absent parent IDs remain absent. Matching inputs do not prove runtime selection.'),
 ('visuals','03','Meshes and rigs','weighted','Incomplete rigs','Library defaults and alternate rigs are comparison evidence. The selected material, deformation and draw still require engine evidence.'),
 ('spatial','03','Traffic grid','lanes','Lane matches','The exact lane and grid matches are static. Stored zero values and the engine’s active routing decisions remain unverified.'),
 ('worldnames','03','World name recovery','newPrefabs','More prefab names','Recovered names identify 710 previously unnamed placements. The 316 other placement IDs and nine meshes still lack full names. A name does not supply a missing archive file.'),
 ('prefabs','03','Placements and proxies','prefabMatches','Path candidates','Exact spellings and proxy relationships are recorded separately from a supplied original file and from live visibility.'),
 ('world','03','Traffic and workspots','singleDirections','Singles explained','The four Kabuki IDs have no direct placement. Five referenced workspots are absent. The 1,090 world exceptions remain visible in the original evidence.'),
 ('resources','04','Gameplay resource names','completeCandidates','New spellings','No missing provider was supplied. Names, class comparisons and suffixes cannot authorize substitution.'),
 ('timers','04','Cooldown starts and UI','blockedParents','Cases excluded','The explicit scenarios cover two visualizer families. All 11 open predicates and 87 native cooldown policies remain unknown outside the tested facts.'),
 ('handlers','04','Condition follow-up','remainingBoundary','Rules open','Remaining handlers still lack required operands or engine behavior. Timer duration and active cooldown queries do not determine native selection policy.'),
 ('conditions','04','Earlier condition rules','remainingBoundary','Rules open','See Condition follow-up for the current count. The 49 conversion rules still require explicit observations.'),
 ('widgets','03–04','Interface controllers','additional','Calls with examples','Eight item pairs have additional compiled controllers. Dispatch examples use shared controller classes. The selected instance and event are unobserved.'),
 ('calls','04','Script call follow-up','remaining','Without class evidence','The observations show which implementations a particular class would admit. Other receivers can still occur.'),
 ('writes','04','Receiver inputs','leads','Typed input leads','Field values may belong to other instances. An earlier write or supplied argument can be replaced or skipped. These leads cannot identify the active receiver.'),
 ('scripts','04','Earlier script calls','withoutTemplates','No template path','A stored receiver can narrow a call for one template. The native implementation and the active runtime receiver are unobserved.'),
 ('placedloot','04','Placed loot','worldLinks','World uses linked','The 14 world loot keys and six template keys still lack full names. A field on a placed object has its own key.'),
 ('loot','04','Loot names','combined','Proposed names','Full spellings reproduce the recorded IDs. The 102 world loot tables, 24 record definitions and six unnamed entity targets remain separate gaps.'),
 ('records','04','Records and loot','absent','Definitions missing','A matching spelling or a likely class cannot supply the missing record definition.'),
 ('animation','03–04','Animation selection','strictAcrossAllExactLists','Strict leaders','Wrapper writes constrain selection. They do not prove live playback, blends or priority.'),
 ('pilot','02–04','Donor resources','absent','Paths absent','Keep the original twelve paths blocked until supplied or removed and validated in the owning project.'),
 ('media','01','Media internals','groups','Opus groups','Offline container evidence cannot prove playback.'),
 ('clients','00','Stock benchmarks','comparisons','Paired checks','The adapter was tested through Node and loopback. No native installation or editor launch.'),
 ('bridge','00','Private REDbridge','archives','Archives loaded','Private process only. The shared editor connection did not respond.')]
OUT=ROOT/'artifacts/Repairs.html'


def compact(example):
    return dict(title=example.get('title') or example.get('name') or example.get('handler') or 'Source',
        id=example.get('id') or example.get('key') or '',
        detail=example.get('detail') or example.get('reason') or str(example.get('evidence',''))[:500])


def directory(name,row):
    def item(key,title,state,detail):
        return dict(key=key,title=title,state=state,detail=detail)
    if name=='trust':
        for gap in row['changed']:
            matches=gap['matches']
            mode='Scene and voice' if any(r['basis']=='voice and scene' for r in matches) else 'Typed field'
            rec=item(gap['key'],gap['path'],mode,f"{len(matches)} requests in changed files · listed as selected build → other build")
            rec['details']=[]
            for match in matches:
                if 'other' not in match:
                    rec['state']='Open'
                    rec['details'].append(match['source']+' · no field match')
                    continue
                a,b=match['here'],match['other']
                def label(x):
                    return f"archive {x['sid']} row {x['ordinal']} · slot {x['slot']} · "+', '.join(f[1] for f in x['fields'])
                rec['details'].append(match['source']+' · '+label(a)+' → '+label(b))
                if 'binding' in match:
                    rec['details'].append('Scene '+match['binding']['scene']+' · voice '+match['binding']['voice'])
            yield rec
    if name=='fences':
        base={x['key']:x for x in row['editions']['base']['rows']}
        for x in row['editions']['ep1']['rows']:
            rec=item(x['key'],x['name'],'Class prefix' if x['classPrefix'] else 'Other prefix',
                     f"{x['fields']} stored fields in EP1 · {base[x['key']]['fields']} in base · no record row in either cache")
            rec['details']=[]
            for label,y in [('Base',base[x['key']]),('EP1',x)]:
                rec['details'].append(label+' · '+str(y['uses'])+' uses · '+', '.join(f'{k} × {v}' for k,v in y['callers'].items()))
                rec['details'].append(f"{label} · {len(y['peers']):,} closest · "+', '.join(t['name'] or t['id'] for t in y['peers'][:3]))
            if x['key']==row['editions']['ep1']['fence']['id']:
                for ed,trace in row['editions'].items():
                    for owner,values in trace['fence']['padding'].items():
                        rec['details'].append(ed.upper()+' · '+owner+' · '+', '.join(f"{f} = {v['value']} @ {v['valueAt']}" for f,v in values.items()))
            yield rec
    if name=='surfaces':
        for key,states in row['parentStates'].items():
            uses=[x for x in row['uses'] if x['parent']==key]
            state=next((s for s in ('assigned','particle','unselected','standalone') if s in states),'unresolved')
            rec=item(key,uses[0]['parentName'] or key,state.capitalize(),', '.join(f'{v} {k}' for k,v in states.items()))
            rec['details']=[f"{x['name'] or x['source']} · {x['state']} · archive {x['sid']} row {x['ordinal']} @ {x['at']}" for x in uses]
            yield rec
    if name=='text':
        for x in row['groups']:
            state=', '.join(x['boundStates']) or ('Partial · no event' if x['partial'] else 'No event')
            rec=item(x['id'],x['file'],state,f"{x['scope']} · {len(x['items'])} stored items · {x['events']} event or choice bindings")
            rec['details']=[f"{y['locale']} · {y['k']} · {y['covered']} of {y['lines']} items located" for y in x['byLocale']]
            yield rec
    if name=='donor':
        for x in row['rows']:
            n=x['counts']
            state='Action CSV' if x['path'].endswith('.csv') else 'Facial animation' if x['path'].endswith('.anims') else 'Dodge effect'
            yield item(x['key'],x['path'],state,f"{n['compiledFields']:,} package fields · {n['dependencyFields']:,} dependency entries · {n['worldFields']:,} world fields")
    if name=='dispatch':
        for x in row['calls']:
            rec=item(str(x['at']),x['owner']+'.'+x['method'].split(';')[0]+' → '+x['call'].split(';')[0],
                     'Single target' if len(x['targets'])==1 else 'Narrowed',
                     f"{len(x['targets'])} of {len(x['prior'])} declarations · "+', '.join(rule['rule'] for rule in x['rules']))
            rec['details']=['Remaining declarations · '+', '.join(map(str,x['targets'])),
                            'Excluded declarations · '+', '.join(str(r['id']) for r in x['excluded'])]
            yield rec
    if name=='containers':
        for x in row['files']:
            peers=x['comparisons']
            state='No same-build copy' if not peers else 'Local copies agree' if all(v['sameBytes'] for v in peers.values()) else 'Contents differ'
            yield item(x['sha256'],x['path'],state,f"{x['size']:,} bytes · SHA-256")
    if name=='worldnames':
        for x in row['rows']:
            label='Placement' if x['kind']=='placement' else 'Mesh'
            yield item(x['key'],x['path'] or 'Unknown path',label+(' · Exact ID' if x['path'] else ' · Unknown'),
                       f"{x['uses']:,} uses · {x.get('priorClass') or label}")
    if name in ('calls','widgets'):
        for x in row['calls']:
            targets=len(x['targets'])
            state='One observed target' if targets==1 else 'Fewer targets' if targets<len(x['prior']) else 'All prior targets'
            names=', '.join(y.get('controller') or y.get('receiver') for y in x['options'])
            rec=item(str(x['at']),x['owner']+'.'+x['method'].split(';')[0]+' → '+x['call'].split(';')[0],state,
                f"{targets} of {len(x['prior'])} possible implementations · {names}")
            rec['details']=[]
            for opt in x['options']:
                cls=opt.get('controller') or opt.get('receiver')
                witness=row['witnesses'][cls]
                if name=='widgets':
                    binding=witness['inlineBinding']
                    desc=f"{witness['path']} · {witness['name']} · embedded {binding['field']} at {binding['pointer']}"
                    if 'packageBinding' in witness:
                        desc+=f" · compiled buffer {witness['buffer']} at {witness['packageBinding']['pointer']}"
                else:
                    desc=' / '.join(proof['basis']+' · '+str(proof.get('key') or proof.get('method'))+
                        (' · '+proof['edition'].upper() if 'edition' in proof else '')+
                        (' · byte '+str(proof['at']) if 'at' in proof else '') for proof in witness)
                dest=', '.join(t['owner']+' ('+str(t['id'])+')' for t in opt.get('destinations',opt.get('targets')))
                rec['details'].append(f"{cls} → {dest} · {desc}")
            yield rec
    if name=='writes':
        for x in row['calls']+row['residual']:
            labels=x['owner']+'.'+x['method'].split(';')[0]+' → '+x['call'].split(';')[0]
            state=('Typed input' if x['options'] else 'Open')+' · '+x['basis']
            detail=x['reason']
            if x['options']:
                detail=f"{x['receiver']} · symbol {x['symbol']} · {len(x['options'])} recorded inputs · {len(x['targets'])} of {len(x['prior'])} declarations"
            rec=item(str(x['at']),labels,state,detail)
            if x['options']:
                rec['details']=[f"{r['mode']} · {r['owner'] or ''}.{r['method'].split(';')[0]} at {r['at']} · {', '.join(r['value']['types'])} → {', '.join(map(str,r['targets']))}" for r in x['options']]
            yield rec
    if name=='timers':
        for edition,data in row['editions'].items():
            register=data['registrations']
            for clock,info in register['timers'].items():
                durations=', '.join(str(d)+' s' for d in info['startDurations'])
                for x in info['checks']:
                    status='No start observed' if clock in register['withoutStart'] else 'Start source'
                    yield item(x['id'],x['record'] or clock,edition.upper()+' · '+status,
                        clock+' · '+('Inverted' if x['invert'] else 'Regular')+' · '+(durations or ('Script call' if x.get('script') else 'No recorded start duration')))
    if name=='placedloot':
        for x in row['world']:
            uses=x['uses']
            places=[row['placements'][i] for i in sorted({i for u in uses for i in u['placements']})]
            labels=', '.join(sorted({p['debug'] or p['node'] for p in places}))
            yield item(x['id'],labels,'World loot',f"{len(uses)} uses in {len(places)} placements · "+', '.join(sorted({p['sector'] for p in places})))
        for x in row['compiled']:
            labels=', '.join(sorted({i['id'] for i in x['placements']}))
            paths=sorted({p for loc in x['locations'] for p in loc['paths']})
            yield item(x['id'],paths[0] if paths else 'Unknown entity','Template',f"{len(x['placements'])} placed values · "+(labels or 'No placed match'))
    if name=='voice':
        for x in row['cases']:
            state='Every line' if x['allLines'] else 'Partial' if x['proofs'] else 'No paired clip'
            label=x['label'] or 'Unknown actor'
            paths=', '.join(sorted({v['animation'] for v in x['proofs']}))
            yield item(x['key'],label+' · '+x['owner'].split('\\')[-1],state,
                       f"Actor {x['actor']} · {x['lines']} lines · {len(x['proofs'])} audio and clip matches. {paths}")
    if name=='identity':
        first=json.loads((PLAN/'repair-names.json').read_bytes())
        prior=next(v for v in first['catalogs'].values() if v['snapshot']==row['snapshot'])
        for k,x in {**prior['recovered'],**row['recovered']}.items():
            yield item(k,x['path'],'Exact ID',x['method'])
        for k,root in row['remaining'].items():
            yield item(k,root,'Unnamed','Physical file present')
    if name=='prefabs':
        for x in row['placements']:
            yield item(x['key'],x['path'] or 'Unknown placement path','Placement' if x['path'] else 'Unnamed placement',
                        f"{x['uses']:,} uses · {x['kind']}")
        for x in row['meshes']:
            yield item(x['key'],x['path'] or 'Unknown mesh path','Mesh' if x['path'] else 'Unnamed mesh',
                       f"{x['counts']['slots']:,} slots · {x['status']}")
    if name=='parents':
        for x in row['comparisons']:
            fields=', '.join(f['field'] for f in x['fields'])
            yield item(x['key'],x['name'],'Inputs agree' if x['sameInputs'] else 'Missing textures',
                       f"{x['uses'].get('parent',0):,} direct parent uses · {fields}")
        for x in row['absent']:
            yield item(x['key'],x['name'] or 'Unknown parent name','Missing parent',f"{len(x['uses'])} direct uses")
    if name in ('resources','handlers','loot'):
        for edition,data in row['editions'].items():
            if name=='handlers':
                for x in data['residualLedger']:
                    yield item(x['id'],x['name'] or x['handler'],edition.upper(),
                               f"{x['handler']} · {x['inbound']} direct callers · {x['reason']}. {x['required']}")
            if name=='resources':
                for x in data['rows']:
                    endings=', '.join(e['ending'] for e in x['endings'])
                    labels=', '.join(sorted({u['label'] for u in x['uses'] if u['label']}))
                    state='candidate' if x['paths'] else 'suffix only' if endings else 'unknown'
                    yield item(x['key'],', '.join(x['paths']) or endings or 'Unknown path',
                               edition.upper()+' · '+state,f"{len(x['uses'])} uses · {labels}")
            if name=='loot':
                prior=next(v for v in json.loads((PLAN/'repair-records.json').read_bytes())['catalogs'].values()
                           if v['snapshot']==row['snapshot'])
                for x in prior['editions'][edition]['archive']:
                    if x['names']:
                        yield item(x['id'],', '.join(a['name'] for a in x['names']),edition.upper(),
                                   f"{x['uses']} archive uses · Earlier spelling proposal")
                for x in data['archive']:
                    yield item(x['id'],', '.join(x['proposals']) or 'Unknown name',edition.upper(),
                        f"{x['uses']} archive uses · {x['location']['key']} · byte {x['location']['at']}")


def data(preview=False):
    pub=json.loads((FOLDER/'current.json').read_bytes())
    result=dict(schema=1,generation=pub['generation'],phase5='complete by owner direction; P5.1-P5.5 and five scoped exit checks complete offline; all P5-scope items closed: P5.1-graph-ownership (mis-scoped), P5.1-animset-population-coverage (population-census: full decoded census of all 3,509 existing scene-referenced sets, 35,605 entries, 35,604 pairs, 86,659 events, 43,801 scene edges) and P5.1-scene-anims-absent-in-stock (absent-characterized: 17,320 keys absent across all scene copies: 17,315 named-scene + 5 unnamed-only); P5 x P6 join complete (seam.joinComplete = true, zero remaining; closed P6-scope item P6-indirect-scene-reachability with the indirect route run on the earlier 30-set sample); P5.1 smart-object index keeps 622 pairs and 3,952 event records',catalogs={})
    for cat,source in pub['catalogs'].items():
        target=result['catalogs'][cat]=dict(snapshot=source['snapshot'],studies={})
        for name,phase,title,metric,label,boundary in STUDIES:
            path=PLAN/study_file(name)
            if preview and not path.exists():
                continue
            raw=path.read_bytes()
            report=json.loads(raw)
            row=report['catalogs'][cat]
            if report['generation']!=pub['generation'] or row['snapshot']!=source['snapshot']:
                raise ValueError('Snapshot mismatch in '+name)
            if preview and 'summary' not in row:
                continue
            counts=row['counts']
            if metric and metric not in counts:
                raise ValueError('Missing metric '+metric)
            info=dict(phase=phase,title=title,metric=metric,label=label,summary=row['summary'],
                findings=row['findings'],examples=[compact(x) for x in row.get('examples',[])[:20]],
                counts=counts,open=boundary,source=path.name,sha256=sha256(raw).hexdigest())
            if name in ('conditions','handlers'):
                info['editions']={k:dict(counts=v['counts'],remaining=v['remainingReasons'],
                    ids=v['remainingIds']) for k,v in row['editions'].items()}
            entries=list(directory(name,row))
            if entries:
                info['entries']=entries
            target['studies'][name]=info
        studies=target['studies']
        if all(x in studies for x in ('structures','wind','spatial')):
            wind=studies['wind']['counts']
            spatial=studies['spatial']['counts']
            count=wind['bytes']+wind['fixedWorldBytes']+spatial['spatialBytes']+spatial['smallBytes']
            if count!=studies['structures']['counts']['newPayloadBytes']:
                raise ValueError('Retained buffers did not reconcile')
            target['bufferBytes']=dict(wind=wind['bytes'],trafficGrid=spatial['spatialBytes'],
                                       fixedWorld=wind['fixedWorldBytes'],smallTraffic=spatial['smallBytes'],accounted=count)
    return result


def index(report):
    result={}
    with closing(open_readonly(FOLDER/'repair-refs.sqlite')) as gaps,closing(open_readonly(FOLDER/'repair-lipsync.sqlite')) as li:
        for cat in report['catalogs']:
            matches={k:[count,total] for k,count,total in li.execute(
                "SELECT k,sum(present),count(*) FROM actor WHERE cat=? GROUP BY k",(cat,))}
            with closing(open_readonly(FOLDER/'repair-versions.sqlite')) as vs:
                historic={k for k, in vs.execute("SELECT DISTINCT k FROM comparison WHERE confirmed=1 AND cat=?",(cat,))}
            rows=[]
            for k,path,n,fields,dep,local,other in gaps.execute(
                    """SELECT k,path,uses,bindings,dependencies,hosts,foreignProviders
                    FROM gap WHERE cat=? ORDER BY bindings DESC,k""",(cat,)):
                rows.append([k,path,n,fields,dep,local,other,*matches.get(k,[0,0]),int(k in historic)])
            expected=report['catalogs'][cat]['studies']['refs']['counts']
            if len(rows)!=expected['ids'] or sum(r[3] for r in rows)!=expected['fields'] or sum(r[7] for r in rows)!=expected['localeUses']:
                raise ValueError('Index drift')
            result[cat]=rows
    return result


def traces(report):
    # Deduplicate path strings across both builds. Keep typed depot IDs as strings.
    pool={}
    def intern(s):
        return pool.setdefault(s,len(pool))
    traces={}
    provenance={}
    with closing(open_readonly(FOLDER/'source-gaps.sqlite')) as audit:
        for cat in report['catalogs']:
            proof=provenance[cat]={k:[mode,same,exact,peer] for k,mode,same,exact,peer in audit.execute(
                'SELECT k,classification,sameOwner,identical,peerProviders FROM attribution WHERE cat=? ORDER BY k',(cat,))}
            if len(proof)!=report['catalogs'][cat]['studies']['refs']['counts']['ids']:
                raise ValueError('Incomplete source comparison')
    with closing(open_readonly(FOLDER/'repair-refs.sqlite')) as db,closing(open_readonly(FOLDER/'repair-lipsync.sqlite')) as li:
        for cat in report['catalogs']:
            stats=report['catalogs'][cat]['studies']['refs']['counts']
            names=dict(li.execute("SELECT k,spelling FROM recovered WHERE cat=?",(cat,)))
            refs={}
            count=0
            with closing(open_readonly(FOLDER/'source-gaps.sqlite')) as audit:
                slots={(k,sid,n,pos,src):[same,identical,fault] for k,sid,n,pos,src,same,identical,fault in
                       audit.execute('SELECT k,sid,ordinal,slot,src,sameOwner,identical,digestMismatch FROM owners WHERE cat=?',(cat,))}
            for k,src,owner,sid,n,pos,at,flags,bindings in db.execute("SELECT k,src,owner,sid,ordinal,pos,byte,flag,bindings FROM slot WHERE cat=? ORDER BY sid,ordinal,pos",(cat,)):
                rows=[[chunk,intern(path),byte,intern(t)] for chunk,path,byte,t in json.loads(bindings)]
                refs.setdefault(k,[[],[]])[0].append([intern(src),intern(owner or names.get(src) or src),sid,n,pos,at,flags,rows,*slots.pop((k,sid,n,pos,src))])
                count+=len(rows)
            if slots or refs.keys()!=provenance[cat].keys() or len(refs)!=stats['ids'] or count!=stats['fields']:
                raise ValueError('missing field traces')
            for k,src,sid,n,slot,actor,voice,name,entry,provider,path,present in li.execute(
                  'SELECT k,src,sid,ordinal,slot,actor,voice,label,entry,provider,path,present FROM actor WHERE cat=? ORDER BY rowid',(cat,)):
                refs[k][1].append([intern(src),sid,n,slot,actor,intern(voice),intern(name),entry,intern(provider),intern(path),present])
            traces[cat]=refs
    changes={}
    with closing(open_readonly(FOLDER/'repair-versions.sqlite')) as db:
        for cat in report['catalogs']:
            data=changes[cat]={}
            for k,src,sid,n,slot,actor,voice,revision,main,path,entry,target,asset in db.execute(
              'SELECT k,src,sid,ordinal,slot,actor,voice,revision,main,path,entry,provider,asset FROM comparison WHERE cat=? AND confirmed=1 ORDER BY rowid',(cat,)):
                data.setdefault(k,[]).append([intern(src),sid,n,slot,actor,intern(voice),revision,intern(main),intern(path),entry,intern(target),intern(asset)])
    starts={}
    with closing(open_readonly(FOLDER/'close-reach.sqlite')) as db:
        for cat in report['catalogs']:
            table=starts[cat]={}
            for k,cohort,route in db.execute('SELECT k,cohort,route FROM path WHERE cat=? ORDER BY k,cohort',(cat,)):
                table.setdefault(k,[]).append([cohort,[[intern(x),intern(y),index] for x,y,index in json.loads(route)]])
    dialogue={}
    with closing(open_readonly(FOLDER/'close-dialogue.sqlite')) as db:
        for cat in report['catalogs']:
            table=dialogue[cat]={}
            for k,sid,n,slot,actor,lines,requested,direct,revised,other,examples in db.execute(
                   'SELECT k,sid,ordinal,slot,actor,lines,requested,direct,revised,other,examples FROM voice WHERE cat=? ORDER BY rowid',(cat,)):
                samples=[[i,intern(uid),intern(name),mode,intern(peer),obj,byte] for i,uid,name,mode,peer,obj,byte in json.loads(examples)]
                table.setdefault(k,[]).append([sid,n,slot,actor,lines,requested,direct,revised,other,samples])
            for k,locale,scene,lines,located in db.execute('SELECT k,locale,scene,dialogue,located FROM subtitle WHERE cat=? ORDER BY k',(cat,)):
                table[k]=dict(locale=locale,scene=scene,lines=lines,located=located)
    sounds={}
    with closing(open_readonly(FOLDER/'close-audio.sqlite')) as db:
        for cat in report['catalogs']:
            table=sounds[cat]={}
            for k,lines,supplied,shared,noClip,first in db.execute("""SELECT k,count(*),sum(sound<>'no primary map'),
                      sum(sound='shared'),sum(sound<>'no primary map' AND (direct|revised|other)=0),
                      min(CASE WHEN sound<>'no primary map' AND (direct|revised|other)=0 THEN ruid END)
                  FROM variants WHERE cat=? GROUP BY k ORDER BY k""",(cat,)):
                table[k]=[lines,supplied,shared,noClip,first]
            counts=report['catalogs'][cat]['studies']['audio']['counts']
            for i,field in enumerate(('lines','primary','shared','noClipsWithAudio')):
                if sum(r[i] for r in table.values())!=counts[field]:
                    raise ValueError('speech drift')
    origins={}
    with closing(open_readonly(FOLDER/'close-origins.sqlite')) as db:
        for cat in report['catalogs']:
            table=origins[cat]={}
            for k,members,route,names in db.execute('SELECT k,members,route,names FROM origin WHERE cat=? ORDER BY k',(cat,)):
                table[k]=[[intern(x) for x in json.loads(members)],
                          [[intern(x),intern(y),num,intern(label)] for (x,y,num),label in zip(json.loads(route),json.loads(names),strict=True)]]
            if len(table)!=report['catalogs'][cat]['studies']['refs']['counts']['ids']:
                raise ValueError('untraced origin')
    events={}
    with closing(open_readonly(FOLDER/'trace-scenes.sqlite')) as db:
        for cat in report['catalogs']:
            events[cat]={k:[mode,primary,additional,only,clips,rev,unbound] for k,mode,primary,additional,only,clips,rev,unbound in db.execute(
                'SELECT k,mode,primaryRows,additional,onlyLipsync,extraExact,extraRevised,unbound FROM classification WHERE cat=? ORDER BY k',(cat,))}
            if len(events[cat])!=report['catalogs'][cat]['studies']['events']['counts']['ids']:
                raise ValueError('Incomplete event evidence')
    return dict(events=events,pool=list(pool),traces=traces,changes=changes,starts=starts,dialogue=dialogue,origins=origins,sounds=sounds,provenance=provenance)


def classifications(report,refs):
    """Optional reader overlay. The original study receipts remain independent."""
    path=PLAN/'classifications.json'
    if not path.is_file():
        return None
    source=json.loads(path.read_bytes())
    if (source['snapshot']!=report['catalogs']['stock251']['snapshot'] or
            source['generation']!=report['generation'] or source.get('catalog','stock251')!='stock251'):
        raise ValueError('Stale or incompatible 2.51 classifications')
    labels=source['labels']
    byID={}
    for row in source['resources']+source.get('records',[]):
        k=row['key']
        if (k in byID or row['primary'] not in row['flags'] or not row['reason'] or
                any(not labels.get(flag) for flag in row['flags'])):
            raise ValueError('Invalid classification for '+k)
        byID[k]=[row['primary'],row['flags'],row['reason']]
    if any(row[0] not in byID for row in refs['stock251']):
        raise ValueError('Incomplete 2.51 classifications for the repairs index')
    return dict(labels=labels,byID=byID)


def main(check,preview=False,reader_only=False):
    result=data(preview)
    refs=index(result)
    overlay=classifications(result,refs)
    payload=json.dumps(dict(report=result,refs=refs,classifications=overlay,**traces(result)),ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    html=(ROOT/'edgedb/repairs.html').read_text('utf8').replace('/*EDGE_HUD*/',stylesheet()).replace('/*DATA*/',payload).encode('utf8')
    summary=PLAN/'repairs.json'
    if check:
        if html!=OUT.read_bytes() or result!=json.loads(summary.read_bytes()):
            raise ValueError('Rebuild the offline repairs reader')
    else:
        if reader_only:
            if result!=json.loads(summary.read_bytes()):
                raise ValueError('Study receipts changed. Rebuild the repair studies first.')
        else:
            summary.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')
        OUT.write_bytes(html)
    print(len(result['catalogs']['stock251']['studies']),'studies each,',len(html),'bytes')


if __name__=='__main__':
    main('--check' in sys.argv,'--preview' in sys.argv,'--reader-only' in sys.argv)
