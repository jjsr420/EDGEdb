"""Per-key evidence for the 2.51 supplemental world, material and TweakDB IDs."""
from collections import Counter,defaultdict
from contextlib import ExitStack,closing
from functools import lru_cache
from pathlib import Path
from struct import unpack_from
import json,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.paths import fresh_root
from tools.fresh_records import read_cache,records,FILES,BUILD,CAT,_inventory
from tools.resolve_world import raw_rows,cooked
from edgedb.storage import HOME,current,open_readonly
from edgedb.names import depot_id
from edgedb.sector_nodes import _vlq

GAME=fresh_root()
PLAN=ROOT/'planning'
PUB=HOME/'structures'
DEST=PLAN/'classify-physical.json'


def need(ok,msg):
    if not ok: raise ValueError(msg)


def read(name,base=PLAN):
    return json.loads((base/(name+'.json')).read_bytes())


def depot(path):
    return 'depot:'+depot_id(path)


def take(row,*keys):
    return {k:row[k] for k in keys if k in row}


def number(n,noun):
    return f"{n:,} {noun}"+('s' if n!=1 else '')


def worlds(stock,db,report,providers,missingParents):
    w=report('world-resolution',ROOT/'artifacts')
    q=report('quest-identities',ROOT/'artifacts')
    close=report('close-world')
    resolved={x['key']:x['path'] for x in report('resolve-world')['rows'] if x['path']}
    placement={x['key']:x for x in close['placements']}
    mesh={x['key']:x for x in close['meshes']}
    original={x['key']:x for x in w['rows']}
    origins={x['key']:x for x in q['rows']}
    result={}
    # Verify each source coordinate against the packed stock placements and tail pages.
    byHost=defaultdict(dict)
    tails=defaultdict(dict)
    nodes=db('nodes')
    tailDB=db('tails')
    for k,x in origins.items():
        for a in x['placements']:
            h=q['hosts'][a['host']]
            addr=h['sid'],h['ordinal']
            need(a['index'] not in byHost[addr],'Duplicate origin')
            byHost[addr][a['index']]=(k,a['chunk'],a['instance'])
            need(a['offset']==a['index']*144+104,'Placement offset')
            if 'cooked' in a:
                tails[addr][a['cookedIndex']]=(a['chunk'],a['instance'],a['cooked'],a['cookedOffset'],a['role'])
    for k,x in original.items():
        for a in x.get('matches',[]):
            tails[a['sid'],a['ordinal']][a['index']]=(a['chunk'],a['element'],k,a['offset'],a['role'])
    for addr,wanted in byHost.items():
        actual={i:('depot:'+str(row[23]),chunk,row[30]) for i,chunk,_,row in raw_rows(nodes,CAT,*addr) if i in wanted}
        need(actual==wanted,'Origin buffer disagreement')
    for addr,wanted in tails.items():
        actual={i:(chunk,element,k,at,role) for chunk,element,k,i,at,role,_ in cooked(tailDB,CAT,*addr) if i in wanted}
        need(actual==wanted,'Cooked target disagreement')
    for k,x in origins.items():
        aligned=Counter()
        atRisk=Counter()
        example=None
        best=None
        absentDetails=[]
        for a in x['placements']:
            host=q['hosts'][a['host']]
            owner=host['owners'][str(a['chunk'])]
            refs=owner.get('imports',[])
            slots=[i['target'] for i in refs]
            if a.get('cooked'):
                slots.append(a['cooked'])
            keys=set(slots)-{'depot:0'}
            absent={key for key in keys if not key.startswith('embedded:') and not providers(key)}
            impact={key for key in keys if key in missingParents}
            atRisk.update(absent)
            for key in sorted(absent):
                ref=next(t for t in refs if t['target']==key)
                positions=[dict(slot=pos,path=json.loads(guard)[0]) for pos,guard in stock.execute(
                    """SELECT pos,guard FROM edges WHERE dst=? AND sid=? AND ordinal=? AND label='h'
                    ORDER BY pos""",(key,host['sid'],host['ordinal']))]
                need(positions and all(depot(t['path'])==key for t in positions),'Absent asset spelling')
                absentDetails.append(dict(host=a['host'],record=a['index'],field=ref,imports=positions))
            for key in impact: aligned['materialPairs']+=1
            aligned['withMaterialParentGap']+=bool(impact)
            aligned['withAbsentLink']+=bool(absent)
            aligned['linked']+=bool(keys)
            aligned['supplied']+=bool(keys) and not absent
            aligned['sourceMatch']+=owner.get('sourcePrefabHash')==k[6:]
            aligned['questAlias']+=bool(host['questFields'])
            aligned['cooked']+=bool(a.get('cooked') and a['cooked']!='depot:0')
            rank=(bool(absent),bool(impact),bool(keys),owner.get('sourcePrefabHash')==k[6:],bool(host['questFields']))
            if best is None or rank>best:
                best=rank
                example=dict(**take(host,'key','name','sid','ordinal','family'),
                    placement=take(a,'chunk','index','offset','instance','role','cooked','cookedIndex','cookedOffset','nodeRef'),
                    node=owner,questField=next(iter(host['questFields']),None),
                    linked=[dict(key=t,providers=providers(t),missingParents=sorted(missingParents.get(t,())))
                            for t in sorted(keys)])
        need(aligned['sourceMatch']==x['sameOwner'] and x['uses']==len(x['placements']),'Owner count disagreement')
        path=resolved.get(k) or placement[k]['path']
        reason=(f"Placement origin matches the owning node's sourcePrefabHash on {x['sameOwner']}/{x['uses']} records"
                if x['sameOwner'] else ('Placement origin matches sourcePrefabHash only on other nodes' if x['sourceCount']
                else 'This placement origin appears only in cooked records'))
        if not aligned['linked']:
            reason+='. No nonzero asset link on these nodes.'
        else:
            reason+=f". Direct asset links are fully supplied on {aligned['supplied']}/{x['uses']} placement records."
            if aligned['withMaterialParentGap']:
                reason+=f" A mesh with an absent material parent appears on {number(aligned['withMaterialParentGap'],'placement')}."
            if atRisk:
                reason+=f" Separate missing links affect {number(aligned['withAbsentLink'],'placement')}."
        result[k]=dict(group='world',kind='origin',reason=reason,flags=[],path=path,
            pathBasis='inferred' if path else 'unknown',uses=x['uses'],types=x['types'],alignment=dict(aligned),
            sourceWitness=x.get('sourceExample'),absentLinks=dict(atRisk),absentDetails=absentDetails,example=example)
    for k,x in placement.items():
        if k in origins: continue
        a=original[k]
        need(a['imports'] and all(depot(z['path'])==k for z in a['imports']),'Serialized reference missing')
        candidate,=a['candidates']
        need(providers(candidate['key']) and depot(candidate['path'])==candidate['key'],'Unknown sibling')
        result[k]=dict(group='world',kind='inplace',path=x['path'],uses=x['uses'],flags=['risk'],
            reason=f"EP1 stores this sector ID on {number(x['uses'],'placement')}. The supplied base sibling shares embedded content under a different key.",
            example=a['example'],imports=a['imports'],sibling=take(candidate,'key','path','copies','sharedResources'))
    for k,x in mesh.items():
        a=original[k]
        counters=Counter()
        linked=set()
        for b in x['slots']:
            for v in b['placements']:
                counters['placed']+=1
                if b.get('visible') is False: counters['hidden']+=1
                else: counters['visibilityOpen']+=1
                if v['proxy']!='0':
                    counters['proxyPlacements']+=1
                    for proxy in close['proxyLinks'][v['proxy']]:
                        need(providers(proxy['mesh']),'Missing proxy')
                        linked.add(proxy['mesh'])
                elif b.get('visible') is not False: counters['openWithoutProxy']+=1
        need(a['placed']==counters['placed'] and a['uses']==len(x['slots']),'Mesh census changed')
        path=resolved.get(k) or x['path']
        reason=f"{number(a['uses'],'cooked mesh slot')}, {number(a['placed'],'placement')}. "
        if counters['hidden']: reason+=f"Explicit visibility is off on {number(counters['hidden'],'placement')}. "
        if linked: reason+=f"Proxy links exist for {number(counters['proxyPlacements'],'placement')}. "
        if a.get('embedded'): reason+='Matching embedded mesh exists in a different owner. '
        if counters['visibilityOpen']: reason+='No direct provider or proven substitution.'
        elif not counters['placed']: reason+='No matching placement in these sectors.'
        else: reason+='Visible use unconfirmed.'
        result[k]=dict(group='world',kind='mesh',path=path,pathBasis=(a['status'] if a['path'] else
            'inferred' if path else 'unknown'),reason=reason,flags=['risk'] if counters['visibilityOpen'] else [],
            uses=a['uses'],alignment=dict(counters),proxyMeshes=sorted(linked),embedded=a['embedded'],
            example=a['example'],ownerExample=max(x['slots'],key=lambda b:(b.get('visible') is not False,len(b['placements']))))
    drone=close['drone']
    k='depot:16276890957210087814'
    body=drone['bodies'][0]
    alt=report('world-resolution')['droneCandidate']
    gates={'walk_down_startup','walk_down_recover'}
    need(body['source']==k and body['compiled']==alt['key'] and body['rig'] in alt['rigs']
         and providers(alt['key']) and {a['name'] for a in alt['clips']}==gates,'Wyvern match')
    need(len(drone['compiled'])==133 and all(
        a['observed'][0]['body']==0 and set(a['observed'][0]['properties'])==gates for a in drone['compiled']),
        'Drone gate mismatch')
    result[k]=dict(group='world',kind='animation',path=original[k]['path'],uses=original[k]['uses'],
        flags=['compiled','risk'],reason='The authored drone animation is absent. All 133 compiled jump nodes contain both Wyvern gates and the matching Wyvern set is supplied. Other uses remain open.',
        example=drone['authored'],compiledExample=drone['compiled'][0],compiledSet=alt,body=body,
        compiledFields=original[k]['compiled'])
    need(set(result)==set(original),'World coverage')
    return result


def materials(db,report,providers):
    m=db('materials')
    study=report('trace-materials')
    groups=defaultdict(list)
    meshes=defaultdict(set)
    result={}
    for use in study['uses']:
        k=use['parent']
        groups[k].append(use)
        sid,n,bid,owner=use['sid'],use['ordinal'],use['bid'],use['owner']
        source=m.execute('SELECT k,bid,sha FROM file WHERE catalog=? AND sid=? AND ordinal=?',(CAT,sid,n)).fetchone()
        need(tuple(source)==(use['source'],bid,use['sha']),'Wrong material provider')
        link=m.execute('SELECT bid,owner,field,target,at FROM flow WHERE rowid=?',(use['flow'],)).fetchone()
        need(tuple(link)==(bid,owner,'baseMaterial',k,use['at']),'Wrong parent link')
        for slot in use.get('slots',[]):
            a=use['entry']
            part=m.execute('''SELECT p.entry,p.at,p.name,l.name,m.owner FROM part p
                JOIN look l ON l.bid=p.bid AND l.obj=p.look
                JOIN material m ON m.bid=p.bid AND m.mesh=l.mesh AND m.entry=p.entry
                WHERE p.bid=? AND p.look=? AND p.seq=? AND l.mesh=? AND p.state='exact' ''',
                (bid,slot['look'],slot['seq'],a['mesh'])).fetchone()
            need(tuple(part)==(a['entry'],slot['at'],a['name'],slot['name'],owner),'Wrong mesh assignment')
        if use['state']=='assigned' and use['root']=='CMesh' and use['entry']['mesh']==0:
            meshes[use['source']].add(k)
    for k,uses in groups.items():
        states=Counter(u['state'] for u in uses)
        need(states==study['parentStates'][k],'Material state count')
        slots=[s for u in uses for s in u.get('slots',[])]
        routes=[r for u in uses for r in u.get('routes',[]) if r['enabled']!=0]
        named=[r for r in routes if r['state']=='selected']
        allLooks=[r for r in routes if r['state']=='every look']
        def rank(u):
            usable=[r['state'] for r in u.get('routes',[]) if r['enabled']!=0]
            return ('selected' in usable,'every look' in usable,len(u.get('slots',[])))
        u=max(uses,key=rank)
        example=dict(**take(u,'source','name','sid','ordinal','owner','bid','at','entry','effect','inbound'),
                     field='baseMaterial',addressSpace='local buffer' if u['owner']<0 else 'object')
        for route in u.get('routes',[]):
            if route['enabled']!=0 and route['state'] in ('selected','every look'):
                example['route']=route
                if route['state']=='selected': break
        if slots:
            look=example.get('route',{}).get('look')
            slot=next((a for a in u['slots'] if a['look']==look),u['slots'][0])
            example['slot']=take(slot,'look','name','seq','at','renderAt','lod','mask','nameState')
            example['slot']['triangles']=slot['span']['triangles']
            reason=f"This absent parent is referenced by {number(states['assigned'],'child material')} across {number(len(slots),'assigned appearance slot')}. "
            if named: reason+=f"A component explicitly selects the affected {named[0]['lookName']} look."
            elif allLooks: reason+='A component references a mesh affected in every stored look. Its visible use is unknown.'
            else: reason+='No named selector confirms an affected look.'
        elif states['particle']:
            need(all(providers(a['effect']['emitterMaterial']['target']) for a in uses),'Emitter control')
            reason='Three local materials in a placed fire effect need this shader. The separate generic emitter material has no proven fallback role.'
        elif states['standalone']:
            need(all(not a['inbound'] for a in uses),'Standalone reference changed')
            reason='Standalone material references this parent. No incoming stock edge reaches the child.'
        else:
            reason='The child references this parent, but no stored appearance selects that entry by name.'
        result[k]=dict(group='material',kind='parent',path=u['parentName'],uses=len(uses),reason=reason,
            flags=['risk'] if named or allLooks or states['particle'] else [],example=example,states=dict(states),
            namedComponents=len(named),allLookComponents=len(allLooks),appearanceSlots=len(slots),
            renderNameConflicts=sum(a['nameState']=='different' for a in slots),
            links=[take(a,'source','sid','ordinal','owner','at','state','flow') for a in uses])
    return result,meshes


def verify_field(raw,field):
    at=field['at']
    flat,slot=unpack_from('<QI',raw,at)
    need(flat==int(field['flat']) and slot==field['entry'],'TweakDB flat changed')
    offset=field['valueAt']
    idx=field.get('index',field.get('idx'))
    if idx is not None:
        count,offset=_vlq(raw,offset,len(raw))
        need(0<=idx<count,'Array index')
        offset+=idx*8
    key=field.get('key',field.get('value'))
    need(unpack_from('<Q',raw,offset)[0]==int(key.removeprefix('depot:')),'Pooled key changed')
    return offset


def gameplay(db,report,providers):
    caches=report('fresh-records')['editions']
    inventory=_inventory(BUILD)['files']
    consumers=db('p4-consumers')
    fallback=db('p4-fallbacks')
    names=db('p4-providers')
    result={}
    raw={}
    for ed,file in FILES.items():
        raw[ed]=read_cache(GAME/'r6/cache'/file,inventory['r6/cache/'+file])
        directory,_=records(raw[ed])
        sha=caches[ed]['sha256']
        need(sha==inventory['r6/cache/'+file][1],'Fresh database mismatch')
        def dataset(con, ed=ed, sha=sha):
            s,=con.execute('SELECT s FROM source WHERE cat=? AND edition=? AND sha=?',(CAT,ed,sha)).fetchone()
            return s
        s,fs=dataset(consumers),dataset(fallback)
        steps={i:json.loads(data) for i,data in consumers.execute('SELECT edge,data FROM step WHERE s=?',(s,))}
        for a in steps.values():
            verify_field(raw[ed],a)
        for x in consumers.execute('SELECT * FROM asset WHERE s=? ORDER BY key',(s,)):
            k=x['key']
            c=json.loads(x['data'])
            summary,f=fallback.execute('SELECT summary,data FROM asset WHERE s=? AND key=?',(fs,k)).fetchone()
            f=json.loads(f)
            state=json.loads(summary)['state']
            spelling=json.loads(names.execute('SELECT brief FROM asset WHERE cat=? AND edition=? AND key=?',
                                                (CAT,ed,k)).fetchone()[0])
            for a in c['uses']:
                need(a['key']==k and (not a['id'] or int(a['id']) in directory),'Record mismatch')
                a['exactValueAt']=verify_field(raw[ed],a)
            # Retain a concrete route including its first and last fields. Prefer a typed archive signal.
            route=None
            options=consumers.execute("""SELECT name,role,path,evidence FROM consumer
                WHERE s=? AND key=? ORDER BY role='selection' DESC,rank,id""",(s,k))
            for name,role,path,evidence in options:
                chain=[steps[i] for i in json.loads(path)]
                need(chain[-1]['value']==k and all(a['to']==b['id'] for a,b in zip(chain,chain[1:])),'Broken chain')
                evidence=json.loads(evidence)
                if not route or evidence['typed']['count']:
                    route=dict(name=name,role=role,steps=chain,evidence=evidence)
                if role=='selection' or evidence['typed']['count']: break
            calls=[take(y,'owner','at','name','source','detail') for g in f['scripts'] for y in g['calls']]
            detail=dict(fields=c['uses'],state=state,owners=x['owners'],selectionRoots=x['roots'],
                consumerArchiveUses=x['archives'],consumerScriptUses=x['scripts'],getterSites=calls,
                directImports=c['archiveUses'],route=route)
            if state=='selector excluded':
                alternative=f['selectors'][0]['selected']
                need(len(alternative)==17 and all(a['key']!=k and providers(a['key']) for a in alternative),
                    'Invalid excluded selector')
                for i,a in enumerate(alternative):
                    step=a['step']
                    selector=a['selector']
                    need(step['value']==a['key'][6:] and selector['value']==step['id'] and
                         selector['idx']==i and selector['field']=='weakspots','Selector identity')
                    verify_field(raw[ed],selector)
                    verify_field(raw[ed],step)
                detail['excludedFrom']=f['selectors'][0]['excludedFrom']
                detail['selectedKeys']=[a['key'] for a in alternative]
            if state=='edition peer':
                peer=next(y for y in f['counterparts'] if y['cat']==CAT and y['edition']=='base')
                need(peer['result']=='other supplied value' and providers(peer['other']['dst']),'Different edition peer')
                need(peer['flat']==c['uses'][0]['flat'] and unpack_from('<Q',raw['base'],peer['other']['at'])[0]==int(peer['flat']),
                    'Base template flat changed')
                alt=next(z for z in f['alternatives'] if z['key']==peer['other']['dst'])
                need(alt['step']['value']==alt['key'][6:] and alt['step']['flat']==peer['flat'] and
                     alt['step']['id']==c['uses'][0]['id'],'Invalid base edition comparison')
                valueAt=verify_field(raw['base'],alt['step'])
                detail['baseEdition']=dict(key=alt['key'],name=alt['name'],flat=peer['flat'],at=peer['other']['at'],valueAt=valueAt)
            elif f['alternatives']:
                detail['comparison']=take(f['alternatives'][0],'record','field','key','name','relation')
            row=result.setdefault(k,dict(group='gameplay',kind='cache',path=spelling['name'],pathBasis=spelling['state'],
                editions={},flags=[]))
            row['editions'][ed]=detail
    for k,row in result.items():
        ep=row['editions']['ep1']
        base=row['editions'].get('base')
        row['uses']=sum(len(a['fields']) for a in row['editions'].values())
        u=ep['fields'][0]
        label=u['label']
        state=ep['state']
        row['example']=dict(edition='ep1',**u)
        if base:
            def addresses(data):
                return {(x['flat'],x['index']) for x in data['fields']}
            row['sameFlatCount']=len(addresses(base)&addresses(ep))
        if state=='selector excluded':
            reason=f"{label} is outside the main boss list. All 17 listed weakspot templates are supplied. Other selectors remain possible."
        elif state=='edition peer':
            reason=f"{label} uses a supplied template in the base cache and this absent key in EP1. Cache selection changes the field."
            row['flags']=['conditional','risk']
        elif not ep['owners']:
            reason=f"{label} stores the key on an unowned flat. No live record selection follows from the label."
        elif state=='format twin':
            reason=f"{label} has a supplied peer with matching layout names. No automatic widget swap is established."
        elif ep['selectionRoots']:
            reason=f"{label} is reachable from {number(ep['selectionRoots'],'upstream record')}. No automatic replacement is established."
        elif ep['directImports']:
            reason=f"{label} and an archive import both name this missing key. Their runtime selection is unverified."
        elif ep['consumerArchiveUses']:
            reason=f"{label} has a record consumer in archive data. The consumer alone cannot establish a resource request."
        else:
            reason=f"{label} stores the key. The traced record graph supplies no upstream selector."
        if ep['owners'] and (ep['selectionRoots'] or ep['directImports']) and 'risk' not in row['flags']:
            row['flags'].append('risk')
        row['reason']=reason
    return result


def build():
    fresh=read('fresh-imports')
    selected={a['key']:a for a in fresh['physical'] if a['groups']!=['pilot']}
    snapshot,generation=fresh['snapshot'],fresh['generation']
    path=current(HOME,CAT)
    need(fresh['catalog']==CAT and path.stem==CAT+'-'+snapshot and
         json.loads((PUB/'current.json').read_bytes())['generation']==generation,'Publication changed')
    def report(name,base=PLAN):
        j=read(name,base)
        need(j.get('generation',generation)==generation,'Generation mismatch')
        j=j['catalogs'][CAT] if 'catalogs' in j else j
        need(j['snapshot']==snapshot,'Catalog mismatch')
        return j
    with ExitStack() as stack:
        stock=stack.enter_context(closing(open_readonly(path)))
        def db(name):
            return stack.enter_context(closing(open_readonly(PUB/(name+'.sqlite'))))
        @lru_cache(None)
        def providers(k):
            return stock.execute('SELECT count(*) FROM providers WHERE k=?',(k,)).fetchone()[0]
        need(len(selected)==1400 and not any(providers(k) for k in selected),'Physical set changed')
        mat,parents=materials(db,report,providers)
        game=gameplay(db,report,providers)
        world=worlds(stock,db,report,providers,parents)
        rows=dict(sorted((mat|game|world).items()))
        need(len(mat)==135 and len(game)==175 and len(world)==1090 and rows.keys()==selected.keys(),'Set coverage')
        external={i['key']for i in fresh['missing']}
        for k,x in rows.items():
            need(not x['path'] or depot(x['path'])==k,'Path mismatch '+k)
            x['external']=selected[k]['external']
            need(x['external']==(k in external),'Invalid overlap')
            need(set(x['flags'])<={'compiled','risk','conditional'} and x.get('example') and x['reason'],'Invalid evidence')
            if x['kind']=='origin':
                need(not x['flags'],'Placement metadata marked as request')
        origin=[x for x in rows.values() if x['kind']=='origin']
        counts=dict(ids=len(rows),world=len(world),material=len(mat),gameplay=len(game),
            external=sum(x['external'] for x in rows.values()),kinds=dict(Counter(x['kind'] for x in rows.values())),
            flags=dict(Counter(f for x in rows.values() for f in x['flags'])),unflagged=sum(not x['flags'] for x in rows.values()),
            materialUses=sum(x['uses'] for x in mat.values()),appearanceSlots=sum(x['appearanceSlots'] for x in mat.values()),
            gameplayUses=sum(x['uses'] for x in game.values()),sameFlatCount=sum(x.get('sameFlatCount',0) for x in game.values()),
            origins=sum(x['uses'] for x in origin),linked=sum(x['alignment']['linked'] for x in origin),
            supplied=sum(x['alignment']['supplied'] for x in origin),complete=sum(x['alignment']['supplied']==x['uses'] for x in origin),
            withAbsentLink=sum(x['alignment']['withAbsentLink'] for x in origin),
            missingLinks=len({k for x in origin for k in x['absentLinks']}),
            parentGapOrigins=sum(bool(x['alignment']['withMaterialParentGap']) for x in origin),
            parentGapPlacements=sum(x['alignment']['withMaterialParentGap'] for x in origin))
        need((counts['external'],counts['materialUses'],counts['appearanceSlots'],counts['gameplayUses'],counts['origins'])==
            (65,477,770,553,38173),'Occurrence mismatch')
        need((counts['linked'],counts['supplied'],counts['complete'],counts['withAbsentLink'],counts['missingLinks'],
              counts['parentGapOrigins'],counts['parentGapPlacements'])==(34048,34040,807,8,5,17,59),'Origin joins changed')
        need(counts['sameFlatCount']==264 and counts['flags']=={'risk':84,'conditional':2,'compiled':1},'Scope changed')
        return dict(catalog=CAT,snapshot=snapshot,generation=generation,counts=counts,byID=rows,
            scope='Stock physical supplement without the twelve pilot keys. Flags apply only to the traced uses. No runtime activation or automatic fallback is asserted.')


if __name__=='__main__':
    data=build()
    if '--check' in sys.argv:
        need(json.loads(DEST.read_bytes())==data,'Physical classification changed')
    else:
        DEST.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8',newline='\n')
    print(data['counts'])
