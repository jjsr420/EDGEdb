"""Trace cover controllers, generic graph choices and the separate smart-object action path offline."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from hashlib import sha256
import json, os, sys
from pathlib import Path
from struct import unpack_from
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.names import depot_id
from edgedb.stock import approved, game_root
from edgedb.storage import HOME, current, open_readonly
from edgedb.rdar import read_archive
from edgedb.structures import Objects
from edgedb.deep import read_part,decode_kark,MAX_BLOCK
from edgedb.packages import package_slots,read_package
from tools.impact_components import scalars
from tools.index_packages import payload
from tools.compare_game_source import _identity,_inspect
from tools.fresh_imports import FRESH
from tools.re_record_lookup import Image,EXE_SHA,BUILD,CAT,PLAN,need
from tools.trace_donor import COVER,ACT,path
OUT=PLAN/'re-cover.json'
NODE='animAnimNode_AnimDatabase'
SLOT='animDatabaseCollection.animDatabases[0].'
LABEL='CoverAction'
CSV=r'base\animations\anim_motion_database\cover_action.csv'
EXO='depot:16735708235567236498'


def controller(data,pkg,expected):
    entries=defaultdict(dict)
    for r in pkg['references']:
        entries[r['index']][r['field']]=pkg['imports'][r['import']]
    out=[]
    for comp,refs in entries.items():
        if refs.get(SLOT+'animDatabase',{}).get('target')!=COVER: continue
        need(pkg['objects'][comp]['type']=='entAnimationControllerComponent' and
             refs[SLOT+'animDatabase']['sync'] and SLOT+'overrideAnimDatabase' not in refs,'Different CSV consumer')
        names={k:v for i,k,v,*_ in scalars(data,[d for d in pkg['descriptors'] if d[0]==comp
                and d[1].startswith('animDatabaseCollection.') and d[1].endswith('.name')])}
        need(names[SLOT+'name']==LABEL,'Different cover label')
        others=[]
        for k,value in sorted(refs.items()):
            if k.startswith('animDatabaseCollection.') and k.endswith('.animDatabase') and k!=SLOT+'animDatabase':
                prefix=k[:-12]
                others.append((names.get(prefix+'name'),value['target'],refs.get(prefix+'overrideAnimDatabase',{}).get('target')))
        out.append((refs['actionAnimDatabaseRef']['target'],tuple(others)))
    need(len(out)==expected,'Controller count drift')
    return out


def scan(job):
    root,dbfile,src,planned=job
    archive='archive/pc/'+src['name']
    entry=approved(BUILD)['files'][archive]
    p=root/archive
    stamp=_inspect(p)
    need(isinstance(stamp,tuple) and stamp[2]==entry[0] and archive.endswith('.archive'),'Wrong input')
    arc=read_archive(p)
    need(arc.header_sha256==src['header'] and arc.index_sha256==src['idx'],'Directory changed')
    controllers=Counter()
    hits=defaultdict(list)
    checked=0
    exo=[]
    with closing(open_readonly(dbfile)) as db,p.open('rb') as f:
        need(stamp==_identity(os.fstat(f.fileno())),'Input changed')
        f.seek(arc.index_offset+28+56*len(arc.rows))
        segments=read_part(f,16*arc.segment_count)
        for ordinal,key,sha in db.execute("SELECT ordinal,k,sha FROM inspections WHERE sid=? AND status='decoded' ORDER BY ordinal",(src['id'],)):
            _,target,_,segment,end,*_=arc.rows[ordinal]
            pos,stored,raw=unpack_from('<QII',segments,16*segment)
            need(key=='depot:'+target and 0<stored<=MAX_BLOCK and 0<raw<=MAX_BLOCK,'Unexpected resource')
            f.seek(pos)
            block=read_part(f,stored)
            if block.startswith(b'KARK'):block=decode_kark(block,MAX_BLOCK)
            need(len(block)==raw and sha256(block).hexdigest()==sha,'Header changed')
            checked+=1
            for term,needle in ((NODE,b'animAnimNode_AnimDatabase\0'),(LABEL,b'\0CoverAction\0'),('csv',b'cover_action.csv\0')):
                if needle in block:hits[term].append(sha)
            if ordinal not in planned:continue
            slots={r['chunk']:r for r in package_slots(block)}
            for chunk,digest,n in planned[ordinal]:
                slot=slots[chunk]
                data=payload(f,arc,dict(ordinal=ordinal,segLo=segment,segHi=end),slot)
                need(sha256(data).hexdigest()==digest,'Controller package changed')
                pkg=read_package(data,slot['owner'])
                rows=controller(data,pkg,n)
                controllers.update(rows)
                if any(action==EXO for action,_ in rows):
                    for comp in pkg['references']:
                        if comp['field']!=SLOT+'animDatabase':continue
                        if pkg['imports'][comp['import']]['target']!=COVER:continue
                        if not any(r['index']==comp['index'] and r['field']=='actionAnimDatabaseRef' and
                              pkg['imports'][r['import']]['target']==EXO for r in pkg['references']):continue
                        exo.append(dict(sid=src['id'],ordinal=ordinal,chunk=chunk,key=key,name=path(db,key),
                                        object=comp['index'],at=comp['offset'],sha256=digest))
        need(stamp==_identity(os.fstat(f.fileno()))==_inspect(p),'Input changed during replay')
    return checked,hits,controllers,exo


def inputs(root,dbfile,db):
    query="""SELECT o.sid,o.ordinal,p.chunk,p.sha,u.occurrences FROM uses u JOIN packages p ON p.id=u.package
          JOIN owners o INDEXED BY owner_result ON o.result=p.result WHERE o.catalog=? AND u.target=?"""
    jobs=defaultdict(lambda:defaultdict(list))
    with closing(open_readonly(HOME/'structures/packages.sqlite')) as packages:
        for sid,ordinal,chunk,sha,n in packages.execute(query,(CAT,int(COVER[6:])-2**63)):
            jobs[sid][ordinal].append((chunk,sha,n))
    tasks=[(root,dbfile,dict(src),dict(jobs[src['id']])) for src in db.execute('SELECT * FROM sources ORDER BY id')]
    hits=defaultdict(list)
    checked=0
    controllers=Counter()
    with ProcessPoolExecutor(max_workers=5) as pool:
        exo=[]
        for n,values,controls,cases in pool.map(scan,tasks):
            exo.extend(cases)
            checked+=n
            for key,rows in values.items():hits[key].extend(rows)
            controllers.update(controls)
    return checked,hits,controllers,exo


def native(root,action):
    pe=Image(root/'bin/x64/Cyberpunk2077.exe')
    def branch(at,to,opcode='0f84'):
        pe.check(at,opcode)
        dest=pe.relative(at,6) if len(opcode)==4 else at+2+unpack_from('<b',pe.read(at,2),1)[0]
        need(dest==to,'Different branch at '+hex(at))
    def member(at,offset):
        pe.check(at,'41b8'+offset.to_bytes(4,'little').hex())
    def key(at,s):
        need(pe.read(at,8)==int(depot_id(s)).to_bytes(8,'little'),'Different key '+s)
    def typecheck(addr,registration):
        pe.check(addr,'488b15')
        pe.check(registration,'48893d' if pe.read(registration,3)==bytes.fromhex('48893d') else '488935')
        need(pe.relative(addr,7)==pe.relative(registration,7),'Type registration differs')
    pe.text(0x18ac04e,'entAnimationControllerComponent')
    pe.text(0x18ac2b4,'actionAnimDatabaseRef')
    member(0x18ac2fc,0xf8)
    pe.text(0x18ac41b,'animDatabaseCollection')
    member(0x18ac469,0x110)
    pe.text(0x813c6d,'animDatabases')
    pe.text(0x8135cb,'animDatabase')
    member(0x813619,8)
    pe.text(0x813817,'overrideAnimDatabase')
    member(0x81385f,0x20)
    pe.text(0x999f6e,'animActionAnimDatabase')
    pe.text(0x812b4e,'animGenericAnimDatabase')
    pe.text(0x4297ce,'C2dArray')
    # First read the action database. The null edge exits before the collection walk.
    pe.call(0x18989af,0x18b05c0)
    pe.check(0x18b05cf,'488d99f8000000')
    pe.call(0x18b05dc,0x355e80)
    typecheck(0x18b060a,0x999fe5)
    pe.call(0x18b0614,0x3055d0)
    pe.check(0x18989b9,'4d85c9')
    branch(0x18989bc,0x18989c6,'75')
    pe.check(0x18989be,'4532f6e9')
    need(pe.relative(0x18989c1,5)==0x1898b14,'Changed exit')
    pe.call(0x1898a24,0x18987a0)
    pe.call(0x1898a38,0x18b06b0)
    pe.check(0x18b086e,'458bb71c010000')
    pe.check(0x18b0886,'498b9f10010000')
    pe.call(0x18b08ae,0x793550)
    pe.check(0x793576,'488b420848894108')
    pe.check(0x793596,'488b422048894120')
    pe.call(0x1898a6d,0x814110)
    pe.call(0x1898a85,0x18987a0)
    pe.check(0x18987aa,'498b01')
    pe.check(0x18987b6,'4885c0')
    branch(0x18987b9,0x18987c6,'75')
    pe.check(0x18987c5,'c3')
    pe.check(0x1898ac6,'4883c360483bdf')
    branch(0x1898acd,0x1898a60,'75')
    # No usable +0x20 override. Build auxiliary arrays from +8 on first access.
    pe.check(0x814128,'4883c120')
    pe.call(0x81412f,0x355e80)
    pe.check(0x81414d,'4533ff')
    typecheck(0x814164,0x812bc5)
    pe.call(0x81416e,0x3055d0)
    for at in (0x814158,0x814175):branch(at,0x814204)
    pe.check(0x81420d,'44387d38')
    branch(0x814211,0x81421f,'75')
    pe.call(0x814216,0x8148f0)
    pe.check(0x814906,'4c8d7908')
    pe.call(0x814910,0x355e80)
    pe.call(0x355f00,0x356500)
    typecheck(0x81493d,0x429845)
    pe.call(0x814947,0x3055d0)
    for at in (0x814931,0x81494e):branch(at,0x814d05)
    pe.check(0x814d05,'0f57c0')
    pe.check(0x814d22,'c3')
    pe.check(0x81421b,'c64538018b555c')
    branch(0x814227,0x8141ce,'74')
    pe.check(0x8141ce,'4c897e084c893e')
    # Four direct calls to the independent per-row selector on the reviewed build.
    pe.text(0x949786,NODE)
    pe.text(0x949bea,'animDataBase')
    member(0x949c39,0xf8)
    pe.check(0x94a3ff,'498d8ff8000000')
    pe.call(0x94a416,0x8143f0)
    pe.text(0x153e7f,'crowd_bumps')
    key(0x153ea6,'crowd_bumps')
    key(0x153ed6,'crowd_bumps')
    need(pe.relative(0x153ec7,7)==pe.relative(0x153ede,7)==pe.relative(0x29f1f54,7),'Different crowd key')
    pe.text(0x2a75c78,'hit')
    key(0x2a75c6e,'hit')
    pe.text(0x2a76b0e,'Dodging')
    key(0x2a76b23,'Dodging')
    for collection,match,transfer,call in [(0x29f1f29,0x29f1f63,0x29f202e,0x29f2045),
              (0x2a75c5d,0x2a75cc8,0x2a75d72,0x2a75d86),(0x2a76dc0,0x2a76e27,0x2a76f1b,0x2a76f2f)]:
        pe.call(collection,0x18b06b0)
        branch(match,transfer)
        pe.call(call,0x8143f0)
    pe.check(0x814408,'4883c120')
    pe.call(0x81440f,0x355e80)
    typecheck(0x814441,0x812bc5)
    for at in (0x814435,0x814452):branch(at,0x814522)
    pe.call(0x81453e,0x814570)
    pe.check(0x81458a,'4c8d6908')
    pe.call(0x814597,0x355e80)
    pe.check(0x8145b5,'33f6')
    typecheck(0x8145d6,0x429845)
    for at in (0x8145ca,0x8145e7):branch(at,0x8148ad)
    pe.check(0x8148be,'488b456f488930')
    # Independent motion database in the smart object constructor.
    pe.text(0x2863c2e,'gameSmartObjectDefinition')
    pe.text(0x2864096,'actions')
    member(0x28640de,0x68)
    pe.text(0x28641d6,'motionActionDatabase')
    member(0x286421e,0x50)
    need(pe.lea(0x28649f3)==0x4856358 and unpack_from('<Q',pe.read(0x4856358,8))[0]==0x142863bd0
         and pe.relative(0x2863bd0,7)==pe.relative(0x2863ca5,7),'Unexpected constructor')
    pe.text(0x14a1ce,action)
    descriptor=pe.lea(0x14a241)
    pe.call(0x14a24b,0x3628b0)
    pe.check(0x28649b4,'4533e4')
    pe.text(0x2864af8,'CoverGetOut')
    key(0x2864aee,'CoverGetOut')
    pe.call(0x2864b46,0x306b80)
    need(pe.relative(0x2864b76,7)==pe.relative(0x2864b9b,7)==descriptor+16,'Wrong global')
    pe.check(0x2864b7d,'4885c9')
    pe.check(0x2864b86,'8b415885c0')
    pe.check(0x2864b91,'4438615c')
    for at in (0x2864b80,0x2864b8b):branch(at,0x2864c20)
    branch(0x2864b95,0x2864c20,'0f85')
    pe.check(0x2864bef,'488d5750')
    pe.call(0x2864bf7,0x355d90)
    pe.check(0x2864c43,'c3')
    pe.text(0x247b12f,'gamePlayerStateMachine')
    pe.text(0x247b39b,LABEL)
    pe.call(0x247b3e0,0x3153a0)
    return dict(sha256=EXE_SHA,checks=pe.checks,controller='0x18ac04e',
        fields=dict(action='0xf8',collection='0x110',csv='0x08',override='0x20'),
        allEntries=dict(actionGate='0x18989b9',collection='0x18b06b0',entry='0x814110',csv='0x8148f0',
            nullOrWrongType='0x814d05',emptyPair='0x8141ce',ignoreNull='0x18987b6',advance='0x1898ac6'),
        rowSelector=dict(entry='0x8143f0',csv='0x814570',emptyName='0x8148be',
            graph='0x94a416',byLabel={'crowd_bumps':'0x29f2045','hit':'0x2a75d86','Dodging':'0x2a76f2f'}),
        smartObject=dict(type='gameSmartObjectDefinition',registration='0x14a1ce',descriptor=hex(descriptor),
            constructor='0x2864990',feature='CoverGetOut',onReady='0x2864bef',otherwise='0x2864c20'),
        literal=dict(standaloneCoverAction=pe.data.count(b'\0CoverAction\0'),enumSite='0x247b39b',
            path=pe.data.count(CSV.encode()),key=pe.data.count(int(COVER[6:]).to_bytes(8,'little')),
            nameKey=pe.data.count(int(depot_id(LABEL)).to_bytes(8,'little'))))


def review(db,idx,folder,hits):
    wanted={r['sha']:r for r in idx.execute("SELECT * FROM records WHERE root='animAnimGraph'")}
    for sha in set(hits[NODE]+hits[LABEL]):
        wanted[sha]=idx.execute('SELECT * FROM records WHERE sha=?',(sha,)).fetchone()
    groups=defaultdict(list)
    for sid,ordinal,k,sha in db.execute("SELECT sid,ordinal,k,sha FROM inspections WHERE status='decoded' ORDER BY sid,ordinal"):
        if sha in wanted:groups[sha].append((sid,ordinal,k))
    nodes=[]
    features=[]
    graphs=Counter()
    for sha,owners in groups.items():
        source=wanted[sha]
        obj=Objects(folder,idx,dict(sha=sha))
        isgraph=source['root']=='animAnimGraph'
        if isgraph:graphs.update(dict(layouts=1,copies=len(owners),opaque=source['opaque'],unknownBytes=source['unknownBytes']))
        for i,o in enumerate(obj.objects):
            if o[0]!=NODE:continue
            need(sha in hits[NODE],'Node not caught by raw survey')
            fields={r[0]:r for r in obj.fields(i)}
            bindings={}
            for field in ['animDataBase.animDatabase','animDataBase.overrideAnimDatabase']:
                if field not in fields:continue
                _,kind,at,_,mode,_,pos=fields[field]
                need(mode=='import','Unexpected database')
                edges=set()
                for sid,ordinal,k in owners:
                    dst,guard=db.execute("SELECT dst,guard FROM edges WHERE src=? AND sid=? AND ordinal=? AND pos=? AND verb='imports'",
                                         (k,sid,ordinal,pos)).fetchone()
                    edges.add((dst,json.loads(guard)[0]))
                need(len(edges)==1,'Disagreeing physical imports')
                k,filename=edges.pop()
                need('depot:'+depot_id(filename)==k,'Different graph table path')
                supplied=bool(db.execute('SELECT 1 FROM providers WHERE k=?',(k,)).fetchone())
                bindings[field]=dict(key=k,path=filename,offset=at,slot=pos,type=kind,supplied=supplied)
            need('animDataBase.animDatabase' in bindings,'Missing table')
            nodes.append(dict(sha=sha,root=source['root'],chunk=i,owners=owners,
                name=fields['animDataBase.name'][5] if 'animDataBase.name' in fields else None,bindings=bindings))
        if sha in hits[LABEL]:
            fields=[dict(chunk=i,type=o[0],field=r[0],offset=r[2]) for i,o in enumerate(obj.objects)
                    for r in obj.fields(i) if r[5]==LABEL]
            feature=next(r for r in obj.fields(0) if r[0]=='animFeatures[17].className')
            need(feature[5]=='AnimFeature_CoverAction' and len(fields)==15 and sha not in hits[NODE],'Unexpected feature')
            features.append(dict(sha=sha,path=path(db,owners[0][2]),owners=owners,feature=feature[5],fields=fields))
    counts=Counter(n['root'] for n in nodes)
    graphs.update(dict(nodes=counts['animAnimGraph'],workspotNodes=counts['workWorkspotResource'],
        missingTableNodes=sum(not n['bindings']['animDataBase.animDatabase']['supplied'] for n in nodes),
        physicalNodes=sum(len(n['owners']) for n in nodes),hit=sum(n['name']=='hit' for n in nodes),
        unnamed=sum(n['name'] is None for n in nodes),namedCover=sum(n['name']==LABEL for n in nodes),
        linkedCover=sum(any(f['key']==COVER for f in n['bindings'].values()) for n in nodes)))
    need(len(nodes)==graphs['hit']+graphs['unnamed']==127 and len(features)==2,'Review node choices')
    return dict(counts=graphs,features=features,nodes=nodes)


def action_rows(db,idx,folder,k,n):
    shas={r[0] for r in db.execute("SELECT sha FROM inspections WHERE k=?",(k,))}
    sha,=shas
    obj=Objects(folder,idx,dict(sha=sha))
    need(obj.objects[0][0]=='animActionAnimDatabase','Unexpected database type')
    fields={r[0]:r[5] for r in obj.fields(0)}
    features=Counter()
    clips=set()
    for f,name in fields.items():
        if f.endswith('.animFeatureName') and name.startswith('Cover'):
            features[name]+=1
            clips.add(fields[f.rpartition('.')[0]+'.animationData.animationName'])
    return dict(key=k,path=path(db,k),sha=sha,controllers=n,rows=int(fields['rows']),coverRows=sum(features.values()),
                coverClips=len(clips),features=features)


def build(root):
    root=game_root(root)
    dbfile=current(HOME,CAT)
    meta=json.loads((HOME/'structures/current.json').read_bytes())
    folder=HOME/'structures'/meta['generation']
    snapshot=meta['catalogs'][CAT]['snapshot']
    need(dbfile.stem==CAT+'-'+snapshot and 'depot:'+depot_id(CSV)==COVER,'Different stock catalog')
    with closing(open_readonly(dbfile)) as db,closing(open_readonly(folder/'index.sqlite')) as idx:
        need(not db.execute('SELECT 1 FROM providers WHERE k=?',(COVER,)).fetchone(),'CSV supplied')
        pe=native(root,path(db,ACT))
        checked,hits,controllers,exo=inputs(root,dbfile,db)
        need(len(exo)==19,'Wrong number of exo cases')
        reviewdata=review(db,idx,folder,hits)
        actions=Counter()
        combos=[]
        overrides=0
        for (action,other),n in sorted(controllers.items(),key=lambda x:str(x[0])):
            actions[action]+=n
            (label,key,override),=other
            need(label=='crowd_bumps','Different sibling')
            combos.append(dict(action=action,sibling=label,table=path(db,key),
                               override=path(db,override) if override else None,controllers=n))
            if override:overrides+=n
        dbs=[action_rows(db,idx,folder,k,actions[k]) for k in [ACT,EXO]]
    counts=dict(cr2w=checked,controllers=sum(controllers.values()),otherOverrides=overrides,
                primary=actions[ACT],exo=actions[EXO],coverRows=dbs[0]['coverRows'],coverClips=dbs[0]['coverClips'],
                exoCoverRows=dbs[1]['coverRows'],rawNameHeaders=len(hits[LABEL]),csvTextHeaders=len(hits['csv']),
                databaseNodeHeaders=len(hits[NODE]),nodeLayouts=len(set(hits[NODE])),checkedInstructions=pe['checks'])
    need((checked,actions[ACT],actions[EXO],overrides,counts['coverRows'],counts['coverClips'],counts['exoCoverRows'])
         ==(467695,1966,19,1942,114,80,0),'Controller or database results changed')
    return dict(catalog=CAT,snapshot=snapshot,generation=meta['generation'],path=CSV,key=COVER,counts=counts,
        combinations=combos,exoCases=exo,databases=dbs,selection=reviewdata,native=pe,
        scope='2.51 first segments and targeted compiled controller packages. Counts separate physical copies from '
        'layouts. Static native branches only. No proof of live selection, redirection, fallback or author intent.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path,nargs='?',default=FRESH)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    result=build(args.root)
    body=json.dumps(result,indent=2,allow_nan=False)+'\n'
    if args.check:need(OUT.read_text('utf8')==body,'Cover evidence changed')
    else:OUT.write_text(body,encoding='utf8',newline='\n')
    print(result['counts'],result['selection']['counts'])
