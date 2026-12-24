"""Inspect 2.51 consumer objects, parent parameters, atlas selection and binary ID occurrences."""
from collections import Counter,defaultdict
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import json,sys,struct
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.structures import Objects
from edgedb.names import depot_id
from tools.classify_imports import CAT,PLAN,STORE,load,need
from tools.re_record_lookup import Image,EXE_SHA
from tools.fresh_imports import FRESH
OUT=PLAN/'classify-resources.json'


def native(pe):
    for at,name,op,offset in [(0xbb4eb1,'texture',0xbb4efa,72),(0xbb4d6e,'textureResolution',0xbb4dba,65),
                             (0xbb54a9,'slots',0xbb54f2,152),(0xbb5759,'isSingleTextureMode',0xbb57a2,296)]:
        pe.text(at,name)
        pe.check(op,'41b8'+struct.pack('<I',offset).hex())
    pe.text(0xbb49ce,'inkTextureAtlas')
    pe.text(0xbb59be,'inkTextureSlot')
    for at,op in [(0xbb6880,'66c783280100000100'),(0xbb6bd5,'33f6'),(0xbb6c55,'0fb64741'),
         (0xbb6c61,'488d0c80488b84cf98000000'),(0xbb6d86,'4038b7280100007414'),
         (0xbb6d8f,'40887741488b8798000000'),(0xbb6db0,'4038b5980000007457'),
         (0xbb6db9,'4885c0755b'),(0xbb6dbe,'488b47484c8d4748c6474101'),
         (0xbb6dd1,'4885c07543'),(0xbb6dea,'4839b0980000007509'),(0xbb6df5,'83fa0372e6'),
         (0xbb6e10,'4885c00f84'),(0xbb6e35,'488d8da0000000')]:
        pe.check(at,op)
    need(pe.relative(0xbb6e13,6)==0xbb70b7,'Atlas exit')
    pe.call(0xbb6e4f,0x3583e0)
    pe.call(0x358492,0x356500)
    pe.call(0x356530,0x356380)
    pe.check(0x356399,'488bda4c8bf1')
    pe.check(0x35641a,'4533ed')
    pe.check(0x356496,'ff5030')
    pe.check(0x35649e,'4c396c24207425')
    pe.check(0x3564e9,'4885db48891e0f94c0')
    pe.call(0x35655d,0x356e90)
    pe.text(0x389d82e,'CMaterialInstance')
    pe.text(0x389dabd,'baseMaterial')
    pe.check(0x389db09,'41b848000000')
    pe.text(0x62ea8e,'CMaterialTemplate')
    pe.text(0x634236,'CMaterialParameterTexture')
    pe.text(0x188c394,'proxyMesh')
    return dict(sha256=EXE_SHA,checks=pe.checks,atlas=dict(register='0xbb49ce',defaultSingle='0xbb6880',
        choose='0xbb6c55',single='0xbb6d86',allowFallback='0xbb6db0',emptyKey='0xbb6db9',scanThree='0xbb6dea',
        request='0xbb6e4f',loader='0x356500'),loader=dict(lookup='0x356380',source='0x356496',
        skipCacheOnZero='0x3564a3',returnKey='0x3564e9',requestNonzero='0x35655d'),
        materials=dict(instance='0x389d82e',parent='0x389dabd',template='0x62ea8e',texture='0x634236'))


def scan_keys(pe,keys):
    """Compare every unaligned little-endian ID. This identifies occurrences, not their purpose."""
    import numpy as np
    ref='depot:'+depot_id('CoverGetOut')
    numbers={int(k[6:]):k for k in keys|{ref}}
    hits=defaultdict(list)
    lookup=np.zeros(1<<22,dtype=bool)
    lookup[[k&0x3fffff for k in numbers]]=True
    for offset in range(0,len(pe.data)-7,1<<20):
        size=min((1<<20),len(pe.data)-7-offset)
        window=np.ndarray((size,),dtype='<u4',buffer=pe.data,offset=offset,strides=(1,))
        for pos in np.flatnonzero(lookup[window&0x3fffff]):
            p=offset+int(pos)
            name=numbers.get(struct.unpack_from('<Q',pe.data,p)[0])
            if name:hits[name].append(p)
    need(ref not in keys and len(hits.pop(ref))==1,'Literal survey control')
    return dict(sorted(hits.items()))


def study(db,idx,folder,traces,ext):
    covered=Counter()
    @lru_cache(None)
    def provider(k):
        return db.execute('SELECT sid,ordinal FROM providers WHERE k=? ORDER BY sid,ordinal LIMIT 2',(k,)).fetchall()
    @lru_cache(1024)
    def document(sid,ordinal):
        key,sha=db.execute('SELECT k,sha FROM inspections WHERE sid=? AND ordinal=?',(sid,ordinal)).fetchone()
        return Objects(folder,idx,dict(sha=sha)),key
    @lru_cache(4096)
    def link(sid,ordinal,pos):
        key=document(sid,ordinal)[1]
        row=db.execute("SELECT dst,guard FROM edges WHERE src=? AND sid=? AND ordinal=? AND pos=? AND verb='imports'",
                       (key,sid,ordinal,pos)).fetchone()
        if not row:return None
        k,guard=row
        name,_,_,internal=json.loads(guard)
        return dict(key=k,path=name,state='embedded' if internal else 'supplied' if provider(k) else 'absent')
    @lru_cache(3072)
    def fields(sid,n,chunk):
        obj=document(sid,n)[0]
        return {f[0]:(f[4],f[5],f[6],f[2]) for f in obj.fields(chunk)}
    def related(sid,n,values,name):
        value=values.get(name)
        if value and value[0]=='import':return link(sid,n,value[2])
    @lru_cache(4096)
    def material(base,parameter):
        seen=set()
        chain=[]
        while base:
            if base in seen:return dict(chain=chain,stop='cycle')
            seen.add(base)
            chain.append(base)
            rows=provider(base)
            if not rows:return dict(chain=chain,stop='no external provider')
            if len(rows)>1:
                versions={v[0] for v in db.execute('SELECT sha FROM inspections WHERE k=?',(base,))}
                if len(versions)>1:return dict(chain=chain,stop='multiple versions')
            sid,n=rows[0]
            if not db.execute('SELECT sha FROM inspections WHERE sid=? AND ordinal=?',(sid,n)).fetchone()[0]:
                return dict(chain=chain,stop='unindexed')
            parentObj=document(sid,n)[0]
            root=parentObj.objects[0][0]
            matches=[]
            if root=='CMaterialInstance':
                m=fields(sid,n,0)
                for field in m:
                    if field.startswith('values[') and field.partition('].')[2]==parameter:
                        candidate=related(sid,n,m,field)
                        if candidate:matches.append(dict(candidate,chunk=0,byte=m[field][3]))
                parent=related(sid,n,m,'baseMaterial')
                base=parent['key'] if parent and parent['state']!='embedded' else None
            elif root=='CMaterialTemplate':
                for i,obj in enumerate(parentObj.objects):
                    if not obj[0].startswith('CMaterialParameter'):continue
                    m=fields(sid,n,i)
                    if m.get('parameterName',(None,None))[1]!=parameter:continue
                    for field in m:
                        candidate=related(sid,n,m,field)
                        if candidate:matches.append(dict(candidate,chunk=i,byte=m[field][3]))
                base=None
            else:return dict(chain=chain,stop=root)
            if matches:return dict(chain=chain,stop=root,definitions=matches,archive=sid,ordinal=n)
        return dict(chain=chain,stop='no ancestor resource value')

    other={k:v for k,v in ext.items() if v['kind'] not in ('anims','json')}
    results={}
    worlds={t['k']:t for t in load('re-world-paths')['rows']}
    streams={t['compiledKey']:t for t in worlds.values()}
    sectors={v['id']:v for v in load('source-alternatives')['catalogs'][CAT]['sectors']}
    for k,x in other.items():
        trace=traces['byID'][k]
        roles=Counter()
        flags=set()
        parents=Counter()
        alternatives=[]
        eligible=0
        atlas=[]
        proxy=Counter()
        typed=0
        for src,sid,n,pos,at,flag,bindings in trace['slots']:
            for chunk,cls,field,byte,role in bindings:
                roles[cls+'.'+traces['roles'][role]['field']]+=1
                typed+=1
                if cls not in ('inkTextureAtlas','CMaterialInstance','appearanceAppearanceDefinition','animAnimNode_AnimDatabase'):continue
                m=fields(sid,n,chunk)
                need(m[field][2:]==(pos,byte),'Different binding '+str((sid,n,pos,field)))
                if cls=='inkTextureAtlas':
                    tex=['texture']+[f'slots[{i}].texture' for i in range(3)]
                    if field not in tex:continue
                    states=[related(sid,n,m,t) for t in tex]
                    single=m.get('isSingleTextureMode',(0,'true'))[1]
                    atlas.append(dict(sid=sid,ordinal=n,field=field,single=single,
                         resolution=m.get('textureResolution',(None,None))[1],slots=states))
                    if any(s and s['state']=='supplied' and s['key']!=k for s in states[1:]):
                        eligible+=1
                if cls=='CMaterialInstance' and field.startswith('values['):
                    param=field.partition('].')[2]
                    base=related(sid,n,m,'baseMaterial')
                    report=material(base['key'],param) if base and base['state']!='embedded' else dict(chain=[],stop='local or absent parent')
                    parents[report['stop']]+=1
                    if any(t['state']=='supplied' and t['key']!=k for t in report.get('definitions',[])):
                        parents['suppliedParameter']+=1
                    if not alternatives or (parents['suppliedParameter']>0 and not any(
                        t['state']=='supplied' for t in alternatives[0].get('definitions',[]))):
                        alternatives=[dict(report,parameter=param,source=src,chunk=chunk,byte=byte)]
                if cls=='appearanceAppearanceDefinition' and field=='proxyMesh':
                    deps=[related(sid,n,m,f) for f in m if f.startswith('resolvedDependencies[')]
                    proxy['fields']+=1
                    proxy['otherMesh']+=any(t and t['state']=='supplied' and t['path'].endswith('.mesh') for t in deps)
                if cls=='animAnimNode_AnimDatabase' and field=='animDataBase.animDatabase':
                    if not related(sid,n,m,'animDataBase.overrideAnimDatabase'):flags.add('handled')
        principal=roles.most_common(1)[0][0]
        proof=dict(roles=roles,bindings=typed)
        # A serialized external dependency with its own RDAR entry is a stronger review signal
        # than a path in an asynchronous list. The latter needs independent evidence.
        direct=sum(s[5]==0 for s in trace['slots'])
        if direct:flags.add('risk')
        if k in worlds:
            w=worlds[k]
            proof.update(compiledKey=w['compiledKey'],compiledPath=w['compiledPath'],supplied=w['supplied'])
            if w['supplied']:
                flags.add('compiled')
                reason='The same definitions pair the source world with a supplied streaming world. Block references are present.'
            else:
                flags.add('risk')
                reason='The source world and its paired compiled streaming world both lack providers. Whether the definition runs is unknown.'
        elif k in streams:
            proof['worldKey']=streams[k]['k']
            flags.add('risk')
            reason='The compiled companion and its original world both lack providers in these definitions.'
        elif x['kind']=='streamingworld':
            need(k==load('re-world-paths')['emptyKey'],'Unknown streaming world')
            reason='A stored streaming path has an empty world name. The 25 slots supply no stem from which to identify the intended world.'
        elif atlas:
            if eligible:flags.add('conditional')
            flags.add('risk')
            proof.update(atlases=atlas,otherSlotUses=eligible)
            reason=(f'{eligible} of {len(atlas)} atlas bindings have a supplied texture in another numbered slot. '
                    'The selected resolution can change the request. A nonzero missing key bypasses the empty-key search.')
        elif parents:
            proof.update(parentStops=parents,example=alternatives[0])
            reason=(f"{parents['suppliedParameter']} of {sum(parents.values())-parents['suppliedParameter']} material overrides have a "
                    'supplied ancestor value for the same parameter. Inheritance on a failed override is unverified.')
        elif proxy:
            proof.update(proxy=proxy)
            reason=(f"{proxy['otherMesh']} of {proxy['fields']} proxy fields share an appearance with a supplied mesh dependency. "
                    "That mesh is not established as a replacement for the proxy.")
        elif k in sectors:
            t=sectors[k]
            need(t['peerTarget']['sha256']==t['localAlternative']['sha256'],'Sector comparison changed')
            proof.update(localKey=t['localAlternative']['key'],peerDigest=t['peerTarget']['sha256'])
            reason='A local sector under a different key matches the 2.5 payload byte for byte. No redirect was demonstrated.'
        elif 'handled' in flags:
            reason='The animation graph uses this CSV with no override. The traced row selector returns an empty name for a missing or incompatible table.'
        else:
            reason=explain(principal,direct,trace['groups'])
        if x['kind'] not in ('world','streamingworld') and any(name.startswith((
              'questSceneNodeDefinition.','questPhaseNodeDefinition.','questHUDVideo_NodeType.','CParticleEmitter.',
              'animAnimSet.rig','effectTrackItemParticles.','worldEntityNode.entityTemplate','worldStaticParticleNode.',
              'worldEffectNode.','gsmMainQuest.','worldStreamingSector.externInplaceResource','AIActionSpot.resource',
              'worldReflectionProbeNode.probeDataRef','entEffectDesc.effect','worldStaticOccluderMeshNode.',
              'worldInstancedOccluderNode.','gameEffectExecutor_VisualEffectAtInstigator.')) for name in roles):
            flags.add('risk')
        results[k]=dict(reason=reason,flags=sorted(flags),**proof)
        covered['bindings']+=typed
        covered['parents']+=bool(parents)
        covered['withAncestor']+=parents['suppliedParameter']>0
        covered['proxies']+=bool(proxy)
        covered['atlas']+=bool(atlas)
        covered['otherSlot']+=eligible>0
    need(len(results)==3205,'New consumer population')
    return results,covered


def explain(role,sync,roots):
    cases=[
      ('worldEntityNode.','A placed entity node names this template. Spawning requires its sector and node to become active.'),
      ('worldStaticParticleNode.','A placed particle node requests this system when activated. The sector alone cannot prove emission.'),
      ('effectTrackItem','An effect track names this resource. Playback depends on reaching that track.'),
      ('CParticle','A particle component binds this resource. The emitter and its visible lifetime determine the impact.'),
      ('CMaterial','A material directly names this input. A parent or template alone does not establish failure handling.'),
      ('Multilayer','The layer definition reads this surface input. The active layer and mask determine visible use.'),
      ('CMesh.','A mesh material list names this input. Selection depends on the active appearance and material slot.'),
      ('inkWidgetLibraryResource.externalLibraries','A widget declares an external library dependency. The UI must reach that library for its contents to matter.'),
      ('inkWidgetLibraryResource.','The widget library indexes this dependency. The selected internal item and active screen are unknown.'),
      ('entEntityTemplate.appearances','The entity lists an appearance file. The selected variant controls which file is required.'),
      ('entEntityTemplate.resolved','The entity stores this dependency in a resolved list. The active component requesting it is unconfirmed.'),
      ('appearanceAppearanceDefinition.','The appearance stores a resolved dependency. Activation of the corresponding variant remains unverified.'),
      ('worldReflectionProbe','A reflection probe points to this data. Visibility and streaming state determine its use.'),
      ('worldStreamingSector.','A streaming sector names its external in-place payload. No exact provider exists.'),
      ('AIActionSpot.','An AI action spot refers to this workspot. Use depends on an actor selecting the spot.'),
      ('AI','The AI definition needs this resource on the selected branch. No active agent was observed.'),
      ('quest','A quest graph node points to this target. Following the stored route does not establish that the node runs.'),
      ('animAnimSet.','An animation set names this rig. Matching bone names alone cannot provide the rig.'),
      ('entEffectDesc.','The effect descriptor stores this key. The exact event that selects the descriptor remains unverified.'),
      ('ink','A UI definition lists this resource. The selected screen and event determine the request.'),
      ('gameJournal','A journal entry can request the video. Opening or playing the entry remains unverified.'),
      ('scn','A scene definition stores the link. No live scene or track selection is established.'),
      ('world','A world node stores this field. Whether it streams at a particular location is unverified.')]
    for start,message in cases:
        if role.startswith(start):return message
    if sync:return 'The typed reference has an archive dependency. A request can follow this edge if its owner loads.'
    if roots:return 'A gameplay or world route leads to this stored field. Resource acquisition is conditional on its caller.'
    return 'A typed field identifies the owner. No demonstrated selection rule or alternative was found.'


def build():
    fresh=load('fresh-imports')
    traces=load('classify-imports')
    ext={r['key']:r for r in fresh['missing']}
    keys=set(ext)|{r['key'] for r in fresh['physical']}
    pe=Image(FRESH/'bin/x64/Cyberpunk2077.exe')
    proof=native(pe)
    literals=scan_keys(pe,keys)
    print('Checked binary IDs',len(keys),'raw matches',len(literals),flush=True)
    cat=current(HOME,CAT)
    folder=STORE/fresh['generation']
    need(cat.stem==CAT+'-'+fresh['snapshot'] and all(fresh[n]==traces[n] for n in ('catalog','snapshot','generation')),
         'Different snapshot')
    with closing(open_readonly(cat)) as db,closing(open_readonly(folder/'index.sqlite')) as idx:
        for k in keys:
            need(not db.execute('SELECT 1 FROM providers WHERE k=?',(k,)).fetchone(),'Unexpected provider '+k)
        results,covered=study(db,idx,folder,traces,ext)
    covered.update(ids=len(results),binaryIDs=len(keys),literalIDs=len(literals))
    return dict(catalog=CAT,snapshot=fresh['snapshot'],generation=fresh['generation'],counts=covered,native=proof,
        keyOffsets=literals,byID=results,scope='Byte offsets into the pinned image are literal occurrences only. '
         'Dynamic path construction remains possible. Parent parameters and sibling meshes are comparison evidence.')


if __name__=='__main__':
    result=build()
    body=json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n'
    if '--check' in sys.argv:need(OUT.read_text('utf8')==body,'Consumer analysis changed')
    else:OUT.write_text(body,encoding='utf8',newline='\n')
    print(result['counts'])
