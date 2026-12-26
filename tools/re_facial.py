"""Trace the two missing facial requests from typed 2.51 game setups through static load gates."""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from hashlib import sha256
import json,os,sys
from pathlib import Path
from struct import unpack_from

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.paths import fresh_root
from tools.re_record_lookup import Image,EXE_SHA,CAT,need
from tools.fresh_donor import plan,first_block,package_slots,payload,read_package,BUILD
from tools.impact_components import scalars
from tools.selection_animation import package_rows
from tools.compare_game_source import _identity,_inspect
from edgedb.storage import HOME,current,open_readonly
from edgedb.stock import approved,game_root
from edgedb.rdar import read_archive

PLAN=ROOT/'planning'
OUT=PLAN/'re-facial.json'
EXT='entAnimationSetupExtensionComponent'
ANIM='entAnimatedComponent'


def analyze(data,description,wanted,witness):
    """Each row describes one physical field, with same-owner peers kept local."""
    slots=package_rows(data,description)
    objects=description['objects']
    handles={h['index']:h['object'] for h in description['handles'] if h['field']=='controlBinding'}
    binds={i:(v,pos) for i,_,v,pos in scalars(data,[x for x in description['descriptors'] if x[1]=='bindName'])}
    override={i:bool(data[at]) for i,name,typ,at,size in description['descriptors'] if name=='isOverrideContainer'}
    rigs={r['index']:description['imports'][r['import']]['target'] for r in description['references'] if r['field']=='rig'}
    for (i,channel,slot),(key,priority,variables,at,_,_) in slots.items():
        if key not in wanted:continue
        component=objects[i]
        kind=component['type']
        need(kind in (EXT,ANIM),'Unexpected owner')
        bind,bind_at=binds.get(handles.get(i),(None,None))
        local=[t['index'] for t in objects if bind and t['name']==bind]
        if kind==ANIM:
            status='direct'
            local=[i]
        elif not bind:status='noBinding'
        elif not local:status='externalName'
        elif len(local)>1:status='multipleNames'
        elif objects[local[0]]['type']!=ANIM:status='differentType'
        else:status='localName'
        rig=rigs.get(local[0]) if len(local)==1 else None
        peer,peer_rig=wanted[key]
        supplied=[[j,r[1],r[2]] for (obj,ch,j),r in slots.items() if i==obj and channel==ch and r[0]==peer]
        game=[[j,r[1],r[2]] for (obj,ch,j),r in slots.items() if i==obj and ch=='gameplay' and r[0]==peer]
        group=dict(component=component.get('name'),kind=kind,channel=channel,slot=slot,
                   priority=priority,variables=variables,isOverrideContainer=override.get(i),
                   binding=bind,link=status,rig=rig,peerRigMatch=rig==peer_rig if rig else None,
                   sameList=supplied,gameplayPeer=game)
        yield key,group,dict(witness,object=i,at=at,bindingAt=bind_at,localObjects=local)


def replay(job):
    root,src,tasks,wanted=job
    name='archive/pc/'+src['name']
    need(name in approved(BUILD)['files'],'Unregistered archive')
    path=root/name
    state=_inspect(path)
    need(isinstance(state,tuple) and state[2]==approved(BUILD)['files'][name][0],'Different source')
    arc=read_archive(path)
    need(arc.index_sha256==src['idx'] and arc.header_sha256==src['header'],'Changed archive')
    rows=[]
    prior=None
    with path.open('rb') as f:
        need(state==_identity(os.fstat(f.fileno())),'Changed archive')
        for (ordinal,chunk),(owner,digest,scope,expected) in tasks:
            if not wanted.keys() & expected.keys():continue
            if prior!=ordinal:
                _,k,_,lo,hi,*_=arc.rows[ordinal]
                need(owner=='depot:'+k,'Unexpected host')
                provider=dict(ordinal=ordinal,segLo=lo,segHi=hi)
                package={s['chunk']:s for s in package_slots(first_block(f,arc,provider))}
                prior=ordinal
            slot=package[chunk]
            data=payload(f,arc,provider,slot)
            need(sha256(data).hexdigest()==digest,'Changed package')
            witness=dict(sid=src['id'],ordinal=ordinal,key=owner,chunk=chunk,sha256=digest,scope=scope)
            found=list(analyze(data,read_package(data,slot['owner']),wanted,witness))
            need(Counter(k for k,_,_ in found)=={k:n for k,n in expected.items() if k in wanted},'Facial field count changed')
            rows.extend(found)
        need(state==_identity(os.fstat(f.fileno()))==_inspect(path),'File changed during inspection')
    return rows


def study(root):
    donor=json.loads((PLAN/'trace-donor.json').read_bytes())['catalogs'][CAT]
    typed=json.loads((PLAN/'repair-pilot.json').read_bytes())['catalogs'][CAT]
    rigs={x['key']:x['rig'] for x in typed['providerIndex']}
    wanted={}
    for a in typed['aliases']:
        peer,=a['supplied']
        wanted[a['key']]=(peer['key'],rigs[peer['key']])
    path=current(HOME,CAT)
    need(path.stem==CAT+'-'+donor['snapshot'] and donor['snapshot']==typed['snapshot'],'Stale catalog')
    with closing(open_readonly(path)) as db:
        jobs=[(root,src,tasks,wanted) for src,tasks in plan(donor,db)
              if any(wanted.keys() & x[1][-1].keys() for x in tasks)]
        for key,(peer,rig) in wanted.items():
            need(not db.execute('SELECT 1 FROM providers WHERE k=?',(key,)).fetchone(),'New missing key provider')
            need(db.execute('SELECT 1 FROM providers WHERE k=?',(peer,)).fetchone(),'Missing peer')
    groups=defaultdict(dict)
    with ProcessPoolExecutor(max_workers=4) as pool:
        for batch in pool.map(replay,jobs):
            for key,g,sample in batch:
                stored=groups[key].setdefault(json.dumps(g),dict(g,fields=0,world=0,example=sample))
                if not g['sameList']:stored.setdefault('withoutPeer',[]).append(sample)
                stored['fields']+=1
                stored['world']+=sample['scope']=='worldFields'
    return groups


def summarize(groups):
    from tools.p3_contexts import check_db
    from tools.p3_geometry import unpack
    from functools import lru_cache
    source=json.loads((PLAN/'repair-pilot.json').read_bytes())['catalogs'][CAT]
    donor=json.loads((PLAN/'trace-donor.json').read_bytes())['catalogs'][CAT]
    gen=json.loads((HOME/'structures/current.json').read_bytes())['generation']
    rig_by_key={t['key']:t['rig'] for t in source['providerIndex']}
    records=[]
    with closing(open_readonly(HOME/'structures/materials.sqlite')) as mats, \
         closing(open_readonly(HOME/'structures/geometry.sqlite')) as geometry, \
         closing(open_readonly(current(HOME,CAT))) as stock:
        for db in (mats,geometry):
            check_db(db,CAT,source['snapshot'],gen)
        bids=defaultdict(set)
        for key,bid in mats.execute("SELECT k,bid FROM file WHERE root='animRig' AND catalog=?",(CAT,)):
            bids[key].add(bid)
        @lru_cache(None)
        def shape(key):
            trees=set()
            for bid in bids[key]:
                item=unpack(geometry.execute('SELECT data FROM objects WHERE bid=? AND obj=0',(bid,)).fetchone()[0])
                names=item['names']
                trees.add(tuple((name,names[p] if p>=0 else None) for name,p in zip(names,item['parents'])))
            return next(iter(trees)) if len(trees)==1 else None
        @lru_cache(None)
        def name(key):
            row=stock.execute('SELECT name FROM names WHERE k=? ORDER BY name LIMIT 1',(key,)).fetchone()
            return row[0] if row else None
        for alias in source['aliases']:
            key=alias['key']
            peer,=alias['supplied']
            source_rig=rig_by_key[peer['key']]
            tree=shape(source_rig)
            need(tree,'Unavailable peer rig')
            prior,=[r for r in donor['rows'] if r['key']==key]
            counts=Counter()
            profiles=list(groups[key].values())
            for g in profiles:
                n=g['fields']
                match=shape(g['rig']) if g['rig'] else None
                if not match: state='unknownRig'
                elif g['rig']==source_rig:state='exactRig'
                elif tree==match:state='orderedTree'
                elif len({v[0] for v in match})!=len(match):state='repeatedNames'
                elif set(tree)<=set(match):state='allEdges'
                else:state='differentTree'
                g['comparison']=state
                g['rigName']=name(g['rig'])
                g['example']['name']=name(g['example']['key'])
                for sample in g.get('withoutPeer',[]):
                    sample['name']=name(sample['key'])
                counts['fields']+=n
                counts['world']+=g['world']
                counts[g['channel']]+=n
                counts[g['link']]+=n
                counts[state]+=n
                counts['overrideSet']+=n*bool(g['isOverrideContainer'])
                counts['serializedVariables']+=n*(g['variables'] is not None)
                counts['explicitPriority']+=n*(g['priority'] is not None)
                counts['sameList']+=n*bool(g['sameList'])
                counts['gameplayPeer']+=n*bool(g['gameplayPeer'])
                counts['worldPeer']+=g['world']*bool(g['sameList'])
                counts['priority200']+=n*(g['priority']==200)
                counts['peerExplicitPriority']+=n*any(p is not None for _,p,_ in g['sameList'])
                counts['peerVariables']+=n*any(v is not None for _,_,v in g['sameList'])
                counts['localGameplayExtension']+=n*(g['link']=='localName' and g['channel']=='gameplay')
                counts['coListedOrderedRig']+=n*(bool(g['sameList']) and state in ('orderedTree','exactRig'))
            need(counts['fields']==prior['counts']['compiledFields'] and counts['world']==prior['counts']['worldFields']
                 and counts['sameList']==alias['coListed']+counts['worldPeer'],'Coverage drift')
            records.append(dict(key=key,path=alias['name'],peer=peer,peerRig=source_rig,peerRigName=name(source_rig),
                peerBones=len(tree),counts=dict(counts),groups=profiles))
    return records


def native(image):
    """Pinned manual interpretation. Verify call targets, metadata offsets and control-flow joins."""
    props={}
    for label,site,op,offset in [
        ('animations',0x18a7fb0,0x18a7ff9,0x98),
        ('controlBinding',0x18a82ea,0x18a8339,0xc0),
        ('isOverrideContainer',0x18a810c,0x18a8159,0x90),
        ('cinematics',0x85c81d,0x85c869,0),
        ('gameplay',0x85c96c,0x85c9b9,0x10),
        ('animSet',0x85c28f,0x85c2d9,0),
        ('priority',0x85c12d,0x85c179,0x18),
        ('variableNames',0x85c3d9,0x85c421,8),
        ('animations',0x18338c0,0x1833909,0x190)]:
        image.text(site,label)
        image.check(op,'4533c0' if offset==0 else '41b8'+offset.to_bytes(4,'little').hex())
        props['animated.animations' if offset==0x190 else label]=dict(registration=hex(site),offset=offset)
    def ptr(rva):return unpack_from('<Q',image.read(rva,8))[0]-0x140000000
    image.text(0x18a7d76,EXT)
    image.text(0x1833206,ANIM)
    image.text(0x18a9006,'entAnimationExtensionAttachment')
    image.text(0x88b11e,'animAnimSet')
    image.text(0x183858c,'Anim_BuildRuntimeAnimSetup')
    image.text(0x85d173,'Anim/LoadAnimSets')
    # The link factory recognizes this source and extension pair. The collector tests the result type.
    for a,b in [(0x183327b,0x16daac8),(0x18a7deb,0x16daaf0),(0x18a9079,0x1839086),(0x88b197,0x861ae4)]:
        need(image.relative(a,7)==image.relative(b,7),'Different class token')
    need(ptr(image.lea(0x16dab1b))==0x18a8f70 and image.relative(0x18a8f70,7)==image.relative(0x1839086,7),
         'Changed attachment type')
    need(ptr(image.lea(0x18a8b41)+0x168)==0x18a88f0,'Changed dependency callback')
    for site in (0x16daad2,0x16daafa,0x1839090,0x861aee):image.call(site,0x3055d0)
    image.call(0x183804a,0x1838fa0)
    for site in (0x18390f6,0x1839106,0x183912a,0x183913a):image.call(site,0x85f4e0)
    for site in (0x1839143,0x183914b):image.call(site,0x85d9b0)
    image.call(0x18383b5,0x85cf70)
    for site in (0x85d061,0x85d09a):image.call(site,0x85cd30)
    image.call(0x85ce09,0x356500)
    need(image.lea(0x85d20f)==0x861a50,'Changed completion callback')
    image.call(0x861b48,0x860730)
    image.call(0x1838b0f,0x85df10)
    for site in (0x85e169,0x85e1a7):image.call(site,0x85d530)
    for site,code in ((0x18390ec,'488d9398000000'),(0x18390fb,'488d93a8000000'),
        (0x1839120,'488d9690010000'),(0x183912f,'488d96a0010000'),(0x18383a0,'498d96b8010000'),
        (0x1838b01,'498d88b8010000'),(0x85d030,'488b4e108b461c'),(0x85d066,'488b0e'),
        (0x85cd90,'4d8b0f4d85c9'),(0x85ce40,'4885f6'),(0x861ad1,'488b4e284885c9'),
        (0x861b34,'488b5048'),(0x861b96,'4883c310'),(0x85d584,'4d8d6214'),(0x85d5a0,'4d8b4424ec'),
        (0x85d668,'4439500475064c394008740c'),(0x85d6a4,'410fb67c2404'),(0x85d926,'410fb67c2404'),
        (0x85d8e9,'4983c420')):
        image.check(site,code)
    for site,target in [(0x85cd96,0x85cf22),(0x85ce43,0x85cf0f),(0x861ad8,0x861b83),(0x861af5,0x861b83),
                        (0x85d5db,0x85d8e9),(0x85d652,0x85d8e9),(0x85d687,0x85d8e9)]:
        image.check(site,'0f84')
        need(image.relative(site,6)==target,'Changed skip edge')
    image.check(0x85d67b,'e9')
    need(image.relative(0x85d67b,5)==0x85d8e9,'Missing table probe no longer skips')
    # Unlike gameplay, the cinematic path has two literal length tests in this image.
    image.call(0x18a892b,0x16c0170)
    image.check(0x16c0182,'4885db7463')
    image.check(0x16c01db,'48895cc8f8')
    image.check(0x18a8905,'488b99a8000000')
    image.check(0x18a8939,'4c8db6980000004032ed')
    names=[image.text(a,v) for a,v in ((0x18a8964,'base\\animations\\facial\\'),
            (0x18a8970,'ep1\\animations\\facial\\'))]
    image.check(0x18a8980,'488b3b33c048ffc0803c080075f785c07518')
    image.check(0x18a89b0,'48ffc0803c100075f785c00f85')
    need(image.relative(0x18a89bb,6)==0x18a8a41,'Different cinematic branch')
    image.check(0x18a8a41,'4883c320')
    image.check(0x18a8a64,'4084ed7534')
    image.check(0x18a8a95,'41c7460c00000000')
    return dict(sha256=EXE_SHA,checks=image.checks,properties=props,facialPrefixes=names,
        sites=dict(dependencyCallback='0x18a88f0',gameplayAppend='0x18a892b',cinematicClear='0x18a8a95',
                   extensionFactory='0x16da9d0',merge='0x1838fa0',requestLists='0x85cf70',request='0x85ce09',
                   complete='0x861a50',insert='0x861b48',build='0x85df10',filter='0x85d530',skip='0x85d8e9'),
        rules=['The attachment collector copies extension lists and then the animated component lists.',
               'On the load path each nonzero key is requested independently. An empty returned handle is skipped.',
               'The completion loop requires a nonnull animAnimSet object before inserting it in the loaded table.',
               'On the build path an absent exact key advances to the next entry before priority processing.',
               'In the separate extension dependency callback, gameplay keys are collected. Both nonempty prefix literals take the skip branches and the cinematic count is cleared.'])


def build(root):
    root=game_root(root)
    evidence=native(Image(root/'bin/x64/Cyberpunk2077.exe'))
    rows=summarize(study(root))
    totals=Counter()
    for r in rows:totals.update(r['counts'])
    return dict(catalog=CAT,snapshot=current(HOME,CAT).stem[len(CAT)+1:],counts=dict(totals),native=evidence,rows=rows,
        scope='2.51 static request and selection paths, fresh compiled package inputs and indexed rig comparisons. '
              'No runtime attachment, load outcome, cache state, substitution or playback observed.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path,nargs='?',default=fresh_root())
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    report=build(args.root)
    if args.check:
        need(json.loads(OUT.read_bytes())==report,'Facial replay changed')
    else:
        OUT.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8',newline='\n')
    print(report['counts'])
