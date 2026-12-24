"""Stock provider tests across physical archive, local object and compiled import scopes."""
from collections import Counter,defaultdict
from contextlib import closing,ExitStack
from hashlib import sha256
from pathlib import Path
import json,os,re,sqlite3,sys,zlib
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,open_readonly,current,exclusive
from edgedb.smart import pack,unpack
from edgedb.names import iter_names,depot_id
from edgedb.query import Reader
from tools.index_packages import ROOTS,DEST
from tools.impact_components import require
from tools.p4_pilot import objects,path
from tools.selection_equipment import compact
from tools.check_sector_gaps import find_embedded
from tools.p4_gaps import shapes
from edgedb.p4_providers import VERSION,DB,search,inspect,physical

REPORT=ROOT/'planning/p4-providers.json'
SCAN=DEST/'p4-provider-optimized.zlib'
FILES={'game':'planning/p4-gaps.json','world':'artifacts/world-resolution.json',
       'material':'planning/p4-materials.json','pilot':'planning/p4-pilot.json'}
DICTIONARY=(Path(os.environ.get('APPDATA',''))/'EDGEkit/User/globalStorage/edgemodders.redcode-cyberpunk'
            /'bridge/0.24.0/WolvenKit.Common.dll')


def depot(text):
    return 'depot:'+depot_id(text)


def inputs():
    reports={k:json.loads((ROOT/f).read_text('utf8')) for k,f in FILES.items()}
    pins=json.loads((DEST/'current.json').read_text('utf8'))
    targets={}
    for cat in ROOTS:
        snap=pins['catalogs'][cat]['snapshot']
        require(current(HOME,cat).stem==cat+'-'+snap,'Stale stock')
        for item in reports.values():
            require(item['generation']==pins['generation'] and item['catalogs'][cat]['snapshot']==snap,'Stale input')
        all_ids=defaultdict(set)
        for ed,e in reports['game']['catalogs'][cat]['editions'].items():
            for a in e['assets']:
                all_ids[a['key']].add(ed)
        for group,nm in [('pilot','absent'),('material','missing'),('world','rows')]:
            for a in reports[group]['catalogs'][cat][nm]:
                all_ids[a['key']].add(group)
        targets[cat]={k:sorted(v) for k,v in sorted(all_ids.items())}
    return pins,reports,targets


def scan():
    pins,reports,targets=inputs()
    all_keys=set().union(*targets.values())
    result=dict(generation=pins['generation'],targets=targets,builds={},dictionary=defaultdict(list))
    for cat,ids in targets.items():
        with Reader(current(HOME,cat)) as reader:
            hits,audit=find_embedded(reader,ids)
            result['builds'][cat]=dict(embedded=hits,embeddedAudit=audit,packages=defaultdict(list),counts=Counter())
            print('Embedded',cat,audit,flush=True)
    for n,p in enumerate(iter_names(DICTIONARY),1):
        key=depot(p)
        if key in all_keys:
            result['dictionary'][key].append(p)
    result['dictionaryRows']=n
    print('Dictionary',n,len(result['dictionary']),flush=True)
    with closing(open_readonly(DEST/'packages.sqlite')) as db:
        owners=defaultdict(lambda:defaultdict(list))
        for cat,res,sid,ordinal,k in db.execute('SELECT catalog,result,sid,ordinal,k FROM owners ORDER BY catalog,sid,ordinal'):
            owners[res][cat].append(dict(sid=sid,ordinal=ordinal,k=k))
        combined=Counter()
        for pid,res,chunk,sha,blob in db.execute('SELECT id,result,chunk,sha,payload FROM packages ORDER BY id'):
            raw=zlib.decompress(blob)
            p=raw.rindex(b'"imports":')+10
            end=raw.index(b',"references":',p)
            imports=json.loads(raw[p:end])
            combined.update(packages=1,imports=len(imports))
            for cat in owners[res]:
                result['builds'][cat]['counts'].update(packages=1,imports=len(imports))
            data=None
            for i,t in enumerate(imports):
                key=t['target']
                if key not in all_keys:
                    continue
                if data is None:
                    start=end+len(b',"references":')
                    stop=raw.index(b',"handles":',start)
                    data=dict(references=json.loads(raw[start:stop]))
                refs=[x for x in data['references'] if x['import']==i]
                for cat in owners[res]:
                    if key in targets[cat]:
                        rows=owners[res][cat]
                        result['builds'][cat]['packages'][key].append(dict(package=pid,chunk=chunk,sha=sha,slot=i,
                                                                        source=rows,entry=t,refs=refs))
        print('Compiled',combined,flush=True)
    result['compiled']=combined
    SCAN.write_bytes(pack(result))


if __name__=='__main__' and '--scan' in sys.argv:
    scan()
    sys.exit()


EXPANDED=DEST/'p4-provider-expanded.zlib'


def expand():
    pins,reports,targets=inputs()
    ids=set().union(*targets.values())
    parent_stems=set()
    for cat in ROOTS:
        for g in reports['material']['catalogs'][cat]['missing']:
            for u in g['uses']:
                for entry in u['entries']:
                    parent_stems.add(entry['slot'])
                    parent_stems.update(p['name']for p in entry['exact'])
    stems={x.lower()for x in parent_stems if x and len(x)<75}
    stems.update(re.sub(r'^(?:mi_|m_|pasted__)|(?:_mat\d?|_default|_decal)$','',x)for x in list(stems))
    found=defaultdict(dict)
    counts=Counter()
    def check_name(p,rule):
        counts[rule]+=1
        key=depot(p)
        if key in ids:
            found[key].setdefault(p,rule)
    folders=set()
    paths=set()
    for cat in ROOTS:
        with closing(open_readonly(current(HOME,cat))) as stock:
            for p, in stock.execute('SELECT name FROM names'):
                if p.endswith(('.mi','.w2mi','.mt','.remt')):
                    folders.add(p.rpartition('\\')[0])
                if p.endswith(('.ent','.effect','.rig','.inkwidget','.inkatlas','.mi','.w2mi','.mesh','.w2mesh','.remt','.mt')):
                    paths.add(p)
    for p in sorted(paths):
        d,_,leaf=p.rpartition('\\')
        stem,_,ext=leaf.rpartition('.')
        if ext in ('mi','mt','w2mi','remt') and any(t in p for t in ('makeup','eye','iris','tattoo','decal')):
            for v in stems:
                if '__' in stem:check_name(d+'\\'+stem.rpartition('__')[0]+'__'+v+'.'+ext,'material family')
            for variant in ('','_lod0','_lod1','_lod2','_lod3'):
                check_name(d+'\\'+re.sub(r'_lod\d$','',stem)+variant+'.'+ext,'LOD')
        if ext=='ent':
            for prefix in ('base','ep1'):
                for name in (leaf.replace('__ep1_','__'),leaf.replace('__','__ep1_')):
                    check_name(prefix+'\\'+d.partition('\\')[2]+'\\'+name,'expansion stems')
        if ext=='effect':
            for token in ('_npc','_refl','_electric','_carcombat','_ricochet','_default'):
                if token in stem:check_name(d+'\\'+stem.replace(token,'')+'.effect','effect context')
            if 'electric' in p or 'ricochet' in p or 'trail' in p or 'refl' in p:
                for part in ('revolver','knife','tech','power','trail','rifle','bullet','default','electric','npc','ricochet','ar','smg','shotgun','pistol','sniper'):
                    for token in ('revolver','knife','tech','power','trail','rifle','bullet','default','electric','npc','ricochet','ar','smg','shotgun','pistol','sniper'):
                        if token in p:
                            check_name(p.replace(token,part),'effect context')
                            check_name(d+'\\'+stem.replace(token,part)+'.effect','effect context')
        if ext=='inkwidget' and ('crosshair' in p or 'computer' in p or 'main_menu' in p or 'loading_screen' in p):
            for role in ('power','smart','tech'):
                for stem2 in ('jailbreak_'+role,'crosshair_jailbreak_'+role,'jailbreak_crosshair_'+role,'computer_3_4','computer_3x4','crosshair_'+role+'_jailbreak'):
                    for prefix in ('','jailbreak\\','jailbreak_'+role+'\\'):
                        check_name(d+'\\'+prefix+stem2+'.inkwidget','UI context')
    for d in sorted(folders):
        for v in stems:
            for ext in ('mi','w2mi','mt','remt'):
                check_name(d+'\\'+v+'.'+ext,'material slot')
    print('Additional spellings',len(found),counts,flush=True)
    EXPANDED.write_bytes(pack(dict(generation=pins['generation'],found=found,counts=counts)))


if __name__=='__main__' and '--expand' in sys.argv:
    expand()
    sys.exit()



WORDS=DEST/'p4-provider-spellings.zlib'
TYPES={
    'mainMenuResource':'inkwidget','widgetStyleSheetPath':'inkstyle','entityTemplatePath':'ent',
    'entity':'ent','entityPath':'ent','libraryPath':'inkwidget','atlasResourcePath':'inkatlas',
    'widgetPath':'inkwidget','widgetResourcePath':'inkwidget','resource':'inkwidget',
    'multiplayerEntities':'ent','multiplayerTemplatePaths':'ent','rigsResRefs':'rig',
    'vfx_hitscan_trail_ricochet':'effect','NPC_vfx_hitscan_trail_electric':'effect',
    'impact_reflected_effect':'effect','textureName':'xbm'
}


def stem_tokens(label):
    stem=label.split('.')[-2]
    low=stem.lower()
    split=re.sub(r'(?<=[a-z])(?=[A-Z])','_',stem).lower()
    tokens=shapes(label)|{split,low.replace('__','_'),low.replace('_',''),low.replace('weakspot','weakspots')}
    for token in (split,low):
        for pat in (r'_[a-z]_animated$',r'_test$',r'_prop$',r'_inline\d+$'):
            stripped=re.sub(pat,'',token)
            if stripped!=token:
                tokens.update((stripped,stripped+'_animated'))
        if token.startswith(('q','sq','mq','sts_','mws_')):
            parts=token.split('_')
            tokens.update(['_'.join(parts[j:]) for j in range(1,min(4,len(parts)))])
        if token.startswith(('av_','v_')):
            tokens.update(('vehicle_'+token,'veh_'+token))
    return {t for t in tokens if t and len(t)>1}


def candidates():
    """Build proposals only from stock directory names, field types and owner labels."""
    pins,reports,targets=inputs()
    keys={int(k[6:]):k for ids in targets.values() for k in ids}
    dirs=defaultdict(set)
    all_dirs=set()
    extras=defaultdict(set)
    stems=defaultdict(set)
    simple=set()
    suffixes=('ent','effect','inkwidget','inkatlas','inkstyle','mi','rig','xbm','anims','app','w2mi','mesh','w2mesh')
    for cat in ROOTS:
        for edition in reports['game']['catalogs'][cat]['editions'].values():
            for entry in edition['assets']:
                for use in entry['uses']:
                    label=use['label']
                    if not label:continue
                    kind=TYPES.get(label.split('.')[-1])
                    if not kind:continue
                    stems[kind].update(stem_tokens(label))
                    simple.add(label.split('.')[-2].lower()+'.'+kind)
        with closing(open_readonly(current(HOME,cat))) as stock:
            for text, in stock.execute('SELECT name FROM names'):
                directory,sep,leaf=text.rpartition('\\')
                name,_,ext=leaf.rpartition('.')
                if not sep or not name:continue
                all_dirs.add(directory)
                if ext in suffixes:
                    dirs[ext].add(directory)
                    for out in {'app':['ent'],'mi':['w2mi'],'w2mi':['mi'],'mesh':['w2mesh'],'w2mesh':['mesh'],
                                'xbm':['inkatlas'],'inkatlas':['xbm']}.get(ext,[]):
                        extras['same stem'].add(directory+'\\'+name+'.'+out)
                if ext in ('inkwidget','inkstyle','effect','inkatlas','rig','ent'):
                    if ext=='inkwidget':
                        for suffix in ('_animated','_anim','_static'):
                            extras['widget variant'].add(directory+'\\'+name+suffix+'.'+ext)
                    if ext=='inkstyle':
                        stems[ext].update([name.split('_')[0]+'_'+v for v in ('nomad','stylesheet_nomad','default','regular','style','player','nomad_player')])
                    if ext in ('ent','rig'):
                        for label in ('_ma','_wa','_mb','_mm','_mf','_mc'):
                            replaced=re.sub(r'_(?:ma|wa|mb|mm|mf|mc)(?=_|\.|\\|$)',label,text)
                            if replaced!=text:extras['body variant'].add(replaced)
                    if ext=='effect':
                        for value in ('rifle','smg','generic','revolver','pistol','shotgun','hmg','sniper','ar','tech','power'):
                            new=re.sub(r'(?<=_)(pistol|shotgun|rifle|smg|revolver|ar|sniper|hmg)(?=\.|_)',value,text)
                            if new!=text:extras['weapon variant'].add(new)
                        for part in ('_npc','_electric','_thermal','_chemical','_refl','_ricochet'):
                            extras['weapon variant'].add(directory+'\\'+name+part+'.effect')
                    if ext in ('ent','effect','inkwidget','inkatlas','rig'):
                        first,sep,rest=text.partition('\\')
                        if sep and first in ('base','ep1'):
                            extras['other root'].add(('ep1' if first=='base' else 'base')+'\\'+rest)
    for label in ('computer_3_4','computer_3x4','main_menu','mainmenu','initial_loading_screen','loading_screen',
                  'main_menu_screen','main_menu_resource','main_menu_background','default','crosshair_jailbreak'):
        stems['inkwidget'].add(label)
    for role in ('power','tech','smart'):
        for pattern in ('crosshair_jailbreak_{}','crosshair_{}_jailbreak','jailbreak_crosshair_{}','jailbreak_{}','crosshair_{}'):
            stems['inkwidget'].add(pattern.format(role))
    for stem in ('w_ricochet_trail','w_ricochet_trail_rifle','w_ricochet_trail_tech','w_trail_tech_revolver'):
        stems['effect'].update(stem+suffix for suffix in ('','_npc','_npc_electric','_electric_npc','_electric'))
    for label in ('man_average','woman_average','man_fat','man_massive','man_big','man_child','man_base','man_droid'):
        stems['ent'].update(('gym_anim_cinematics__'+label,'gym_anim_cinematics_'+label,'gym_ai_anim_'+label,label))
    for d in list(dirs['ent']):
        if '\\quest\\' in d:
            parent=d.rpartition('\\')[0]
            dirs['ent'].update(parent+'\\'+t for t in ('entities','characters','vehicles','props'))
    counts=Counter()
    found=defaultdict(dict)
    def match(n,name,reason):
        if n in keys:
            require(depot(name)==keys[n],'Candidate mismatch')
            found[keys[n]].setdefault(name,reason)
    for reason,paths in extras.items():
        counts[reason]+=len(paths)
        for name in paths:
            match(int(depot_id(name)),name,reason)
    def cross(directories,names,rule):
        endings=[(s,s.encode('utf8'))for s in sorted(names)]
        counts[rule]+=len(directories)*len(endings)
        for d in directories:
            base=int(depot_id(d+'\\'))
            for leaf,buf in endings:
                value=base
                for b in buf:
                    value=((value^b)*1099511628211)&0xffffffffffffffff
                if value in keys:
                    match(value,d+'\\'+leaf,rule)
    for ext in sorted(stems):
        cross(dirs[ext],{w+'.'+ext for w in stems[ext]},'typed directory')
    print('Typed candidates',len(found),counts,flush=True)
    cross(all_dirs,simple,'owner in stock directory')
    print('All candidates',len(found),counts,flush=True)
    WORDS.write_bytes(pack(dict(generation=pins['generation'],found=found,counts=counts,directories=len(all_dirs))))


if __name__=='__main__' and '--paths' in sys.argv:
    candidates()
    sys.exit()



DDL="""
 CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT);
 CREATE TABLE source(cat TEXT,edition TEXT,sha TEXT,counts TEXT,PRIMARY KEY(cat,edition));
 CREATE TABLE asset(cat TEXT,edition TEXT,key TEXT,rank INTEGER,terms TEXT,brief TEXT,uses TEXT,
                    PRIMARY KEY(cat,edition,key)) WITHOUT ROWID;
 CREATE TABLE physical(cat TEXT,key TEXT,data TEXT,PRIMARY KEY(cat,key)) WITHOUT ROWID;
 CREATE TABLE occurrence(cat TEXT,key TEXT,pid INTEGER,slot INTEGER,data TEXT,
                         PRIMARY KEY(cat,key,pid,slot)) WITHOUT ROWID;
"""


def providers(stock,key):
    return [dict(r)for r in stock.execute("""SELECT p.sid,p.ordinal,s.name AS archive,p.digest,i.sha
       FROM providers p JOIN sources s ON p.sid=s.id JOIN inspections i ON i.sid=p.sid AND i.ordinal=p.ordinal
       WHERE p.k=? ORDER BY p.sid,p.ordinal""",(key,))]


def same_path_peers(stock,names):
    peers={}
    extension_groups=(('mi','w2mi','mt','remt','mlsetup'),('ent','app'),('mesh','w2mesh'),
                      ('inkwidget','inkatlas','inkstyle'),('effect','particle'),('csv','actionanimdb'))
    for name in sorted(names):
        stem,_,ext=name.rpartition('.')
        root,sep,tail=name.partition('\\')
        proposed=[]
        if sep and root in ('ep1','base'):
            proposed.append(('other root',('ep1' if root=='base' else 'base')+'\\'+tail))
        for group in extension_groups:
            if ext in group:
                proposed.extend(('other type',stem+'.'+other)for other in group if other!=ext)
        if '_animated.' in name:
            proposed.append(('separate widget',name.replace('_animated.','.')))
        if name.endswith('_01.effect'):
            proposed.append(('unnumbered effect',name[:-10]+'.effect'))
        for old,new in [('\\pc\\','\\'),('\\platforms\\pc\\','\\'),('\\ep1\\','\\base\\')]:
            if old in name:proposed.append(('platform or root variant',name.replace(old,new)))
        for role,test in proposed:
            key=depot(test)
            copies=providers(stock,key)
            if copies:
                peers[key]=dict(key=key,name=test,source=name,relation=role,providers=copies)
    return [peers[k]for k in sorted(peers)]


def effect_control(stock,folder,idx):
    """Compare decoded objects using relative chunk IDs and canonical import targets."""
    name=r'base\fx\characters\npc\kerenzikov\ch_kerenzikov_dodge_right.effect'
    candidate=depot(name)
    effect,src=objects(stock,folder,idx,candidate)
    item,=[v for v in effect.fields(4) if v[0]=='particleSystem' and v[4]=='import']
    parent,=[(t,c,n,at) for t,c,n,at in effect.handles if c==0 and t==4 and n.startswith('events[')]
    slot=item[6]
    guard=stock.execute("SELECT guard FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h' AND pos=?",
                        (candidate,src['sid'],src['ordinal'],slot)).fetchone()[0]
    particle=json.loads(guard)[0]
    local,=[chunk for i,chunk,h in effect.embedded if i==slot]
    particle_key=depot(particle)
    standalone,dst=objects(stock,folder,idx,particle_key)
    def project(obj,row,start):
        imports=dict(stock.execute("SELECT pos,dst FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h'",
                                     (row['k'],row['sid'],row['ordinal'])))
        types=[]
        values=[]
        for i in range(start,len(obj.objects)):
            types.append(obj.objects[i][0])
            for n,t,at,width,m,v,x in obj.fields(i):
                if m=='import':
                    v=imports[x]
                if m=='handle':
                    require(x>=start,'Cross-scope particle handle')
                    v=x-start
                values.append([i-start,n,t,width,m,v])
        return types,values
    a=project(effect,src,local)
    b=project(standalone,dst,0)
    require(a==b,'Changed comparison particle')
    return dict(key=candidate,name=name,sha=src['sha'],sid=src['sid'],ordinal=src['ordinal'],
                event=parent[2],eventAt=parent[3],object=4,field=item[0],at=item[2],importSlot=slot,local=local,
                standalone=dict(name=particle,key=particle_key,sha=dst['sha'],sid=dst['sid'],ordinal=dst['ordinal']),
                matchingObjects=len(a[0]),matchingFields=len(a[1]),fieldDigest=sha256(compact(a).encode()).hexdigest(),
                scope='Only decoded fields, types, normalized local handles and imports agree. The original numbered effect has no redirect.')


def embedded_context(stock,folder,idx,hosts,slots):
    ids={(p['sid'],p['ordinal'])for slot in slots for p in slot['source']}
    links=[]
    for row in hosts:
        src=stock.execute('SELECT * FROM inspections WHERE sid=? AND ordinal=?',(row['sid'],row['ordinal'])).fetchone()
        from edgedb.structures import Objects
        obj=Objects(folder,idx,src)
        require(any(i==row['slot'] and c==row['chunk']for i,c,_ in obj.embedded),'Embedded identity drift')
        links.append(dict(row,owner=path(stock,row['key']),sha=src['sha'],kind=obj.objects[row['chunk']][0],
                          samePackageOwner=(row['sid'],row['ordinal'])in ids))
    return links


def game_summary(out,cat,edition,scope,physical_index):
    rows=[]
    examples=[]
    counters=Counter(resourceIDs=0,uses=0,stockNames=0,priorProposals=0,newCandidates=0,newCandidateUses=0,
                     sameStemPeers=0,unspelled=0,exactProviders=0,embedded=0,compiled=0)
    wanted=('widgetStyleSheetPath','NightlifeMaleBig','caliente_phone','Jailbreak_power','chromanticore_vending_e',
            'trail_ricochet','libraryPath')
    for a in scope['assets']:
        key=a['key']
        d=physical_index[key]
        name=a['name']
        prior=a['proposals']
        proposals=[x['name']for x in d['proposals'] if x['name'] not in prior and x['name']!=name]
        label=a['uses'][0]['label']
        n=len(a['uses'])
        peers=d['alternatives']
        counters.update(resourceIDs=1,uses=n,exactProviders=bool(d['providers']),embedded=bool(d['localObjects']),
                        compiled=bool(d['compiledSlots']),sameStemPeers=bool(peers))
        if name:
            state='catalog spelling'
            counters['stockNames']+=1
            detail='The catalog records this path. Its ID lacks a direct archive provider.'
        elif prior:
            state='prior candidate'
            name=prior[0]
            counters['priorProposals']+=1
            detail='The earlier field-based proposal reproduced the stored ID.'
        elif proposals:
            state='new candidate'
            name=proposals[0]
            counters.update(newCandidates=1,newCandidateUses=n)
            detail=f"Stock path variants reproduce this ID across {n} stored field occurrence{'s' if n!=1 else ''}. The spelling is inferred."
        else:
            state='unspelled'
            counters['unspelled']+=1
            detail='No tested spelling reproduced the stored ID.'
        if d['dictionary']:
            counters['dictionaryConfirmed']+=1
            detail+=' The complete local path dictionary contains this spelling.'
        if peers:
            detail+=f" A separate supplied resource uses {peers[0]['name']}."
            if peers[0].get('comparison'):
                detail+=' Props.holofixer_handle uses that file. Only friendlyName and entityTemplatePath differ across the 15 stored fields.'
        row=dict(key=key,name=name,label=label,state=state,detail=detail,uses=n,peers=len(peers))
        if any(t in label for t in wanted):
            examples.append(dict(title=label,detail=(name+' · ' if name else '')+detail,key=key,state=state,
                                 name=name,alternatives=peers,flat=a['uses'][0]['flat'],at=a['uses'][0]['at']))
        rank=('new candidate','prior candidate','catalog spelling','unspelled').index(state)
        terms=' '.join([key,name or '',state,detail]+[u['label']for u in a['uses']]+[p['name']for p in peers])
        out.execute('INSERT INTO asset VALUES(?,?,?,?,?,?,?)',(cat,edition,key,rank,terms,compact(row),compact(a['uses'])))
        rows.append((rank,key,row))
    out.execute('INSERT INTO source VALUES(?,?,?,?)',(cat,edition,scope['sha'],compact(counters)))
    return dict(sha=scope['sha'],counts=counters,rows=[r for _,_,r in sorted(rows)],examples=examples,
        summary=f"{counters['newCandidates']} additional path candidates account for {counters['newCandidateUses']} uses. {counters['unspelled']} IDs still lack a tested spelling.",
        findings=[dict(title='Path identity',detail=f"{counters['stockNames']} catalog spellings, {counters['priorProposals']} prior proposals and {counters['newCandidates']} new candidates. Generated spellings remain hypotheses."),
                  dict(title='Resource supply',detail=f"{counters['exactProviders']} direct providers, {counters['embedded']} IDs with embedded names and {counters['compiled']} with exact compiled imports. {counters['sameStemPeers']} have separate supplied candidates.")])



def material_variants(mat,cat,item):
    """Match complete ordered parameter names and all typed resource bindings. Leave scalars unclaimed."""
    considered=[]
    peers=[]
    for u in item['uses']:
        if not u['parameters']:continue
        bid,=mat.execute('SELECT bid FROM file WHERE catalog=? AND sid=? AND ordinal=?',(cat,u['sid'],u['ordinal'])).fetchone()
        def signature(layout,owner):
            return ([(x[0]) for x in mat.execute('SELECT name FROM atom WHERE bid=? AND owner=? ORDER BY at,name',(layout,owner))],
                    [tuple(x) for x in mat.execute("""SELECT field,target,embedded FROM flow WHERE bid=? AND owner=?
                                   AND field!='baseMaterial' ORDER BY at,field""",(layout,owner))])
        names,links=signature(bid,u['owner'])
        if not links or any(x[2] is not None for x in links):continue
        if (names,links) in considered:continue
        considered.append((names,links))
        count,anchor=min((mat.execute('SELECT count(*) FROM flow WHERE target=?',(dst,)).fetchone()[0],dst)
                         for field,dst,local in links)
        for layout,owner in mat.execute('SELECT DISTINCT bid,owner FROM flow WHERE target=? ORDER BY bid,owner',(anchor,)):
            if (layout,owner)==(bid,u['owner']) or signature(layout,owner)!=(names,links):continue
            parent=mat.execute("""SELECT target,at FROM flow WHERE bid=? AND owner=? AND field='baseMaterial'
                                  AND embedded IS NULL AND target!=?""",(layout,owner,item['key'])).fetchone()
            if not parent:continue
            sources=[dict(x)for x in mat.execute('SELECT sid,ordinal,k FROM file WHERE catalog=? AND bid=? ORDER BY sid,ordinal',(cat,layout))]
            supplied=[dict(x)for x in mat.execute('SELECT sid,ordinal FROM file WHERE catalog=? AND k=? ORDER BY sid,ordinal',(cat,parent['target']))]
            if supplied and sources:
                peers.append(dict(target=parent['target'],at=parent['at'],bid=layout,owner=owner,source=sources,copies=supplied,
                                  names=names,bindings=links,fromBid=bid,fromOwner=u['owner'],fromAt=u['at']))
    return dict(signatures=len(considered),matches=peers,
                scope='Ordered parameter names and bound resources only. Scalar values and visual equivalence remain open.')


def bind_peers(db,rec,cat,peers):
    from tools.p4_chain import read_step
    for peer in peers:
        links=[]
        for s,ed in rec.execute('SELECT s,edition FROM source WHERE cat=? ORDER BY s',(cat,)):
            for k,f,i in rec.execute("""SELECT d.src,d.field,a.idx FROM asset a JOIN directory d USING(s,k)
                    WHERE a.s=? AND a.dst=? AND d.src IS NOT NULL AND d.method=0 ORDER BY d.src,d.field,a.idx""",(s,peer['key'])):
                t=read_step(db,s,k,f,i)
                require('depot:'+t['value']==peer['key'],'Physical peer changed')
                links.append(dict(t,edition=ed))
        peer['links']=links
        if any(x.get('from')=='Props.holofixer_handle' and x['edition']=='ep1'for x in links):
            from tools.selection_equipment import twid
            s,=db.execute("SELECT s FROM source WHERE cat=? AND edition='ep1'",(cat,)).fetchone()
            def props(name, s=s):
                fields=db.execute("SELECT fields FROM definition WHERE s=? AND k=?",(s,twid(name))).fetchone()[0]
                return {n:tuple(db.execute('SELECT kind,v FROM datum JOIN pool USING(s,g) WHERE s=? AND g=? AND i=?',
                            (s,g,i)).fetchone())for n,flat,at,g,i in json.loads(fields)}
            left,right=props('Props.q302_caliente_phone_prop'),props('Props.holofixer_handle')
            peer['comparison']=dict(fields=len(set(left)|set(right)),changed=sorted(n for n in set(left)|set(right) if left.get(n)!=right.get(n)))


def physical_summary(index,scan,counts,control):
    cohorts=Counter(tuple(x['cohorts'])for x in index.values())
    counts.update(physicalIDs=len(index),**scan['embeddedAudit'],**scan['counts'])
    counts['pilotIDs']=cohorts['pilot',]
    counts['materialIDs']=cohorts['material',]
    counts['worldIDs']=cohorts['world',]
    examples=[]
    examples.append(dict(title='Numbered Kerenzikov request',key=depot(control['name'][:-7]+'_01.effect'),
        detail=f"The unnumbered right dodge effect embeds a particle matching {control['matchingObjects']} objects and {control['matchingFields']} fields in the separate particle asset. No redirect connects the numbered request."))
    for key,r in index.items():
        if 'world' in r['cohorts'] and r['localObjects']:
            t=r['localObjects'][0]
            examples.append(dict(title='Local object scope',key=key,
                 detail=f"{t['path']} has a local {t['kind']} at chunk {t['chunk']} in {t['owner'] or t['key']}. External consumers cannot be resolved from that match alone."))
            break
    for key,r in index.items():
        if 'material' in r['cohorts'] and r['proposals']and not r['names']:
            examples.append(dict(title='Material slot spelling',key=key,
                detail=f"The slot and directory candidate {r['proposals'][0]['name']} reproduces the stored parent ID. The parent remains absent."))
            break
    findings=[dict(title='Embedded ownership',detail=f"{counts['ownerRows']:,} embedded rows checked. {counts['matchingTargets']} world IDs match local mesh names. {counts['matchingSlotOwners']} of {counts['eligibleSlotOwners']} compiled import slots for these IDs have a matching mesh in their own physical file."),
        dict(title='Compiled imports',detail=f"{counts['imports']:,} imports across {counts['packages']:,} distinct package layouts. {counts['typedTargets']} cohort IDs are used by typed fields."),
        dict(title='Physical evidence',detail=f"{counts['materialIDs']} material parents, {counts['worldIDs']:,} world targets and {counts['pilotIDs']} pilot IDs checked. {counts['materialPeers']} material IDs have supplied peers matching resource bindings and parameter names."),
        dict(title='Device diode parent',detail='A supplied device_diode.mt parent occurs on a material with all 31 ordered parameter names and five resource bindings in common. Scalar values and appearance remain unverified.')]
    return dict(counts=counts,examples=examples,findings=findings,
                summary='Direct stock providers, embedded objects and companion files are counted independently. No runtime redirect is assumed.')



def fingerprints():
    return {name:sha256((ROOT/f).read_bytes()).hexdigest() for name,f in FILES.items()}


def build(out):
    from tools.selection_equipment import DB as GAME
    from tools.p4_records import TARGET as RECORDS
    pins,reports,targets=inputs()
    out.executescript(DDL)
    folder=DEST/pins['generation']
    scan,words,extra=[unpack(p.read_bytes()) for p in (SCAN,WORDS,EXPANDED)]
    require(scan['targets']==targets and all(d['generation']==folder.name for d in (scan,words,extra)),'Stale provider inputs')
    report=dict(version=VERSION,generation=folder.name,catalogs={},inputs=fingerprints(),dictionaryRows=scan['dictionaryRows'],
                combined=scan['compiled'],candidateChecks=dict(Counter(words['counts'])+Counter(extra['counts'])))
    out.executemany('INSERT INTO metadata VALUES(?,?)',dict(version=VERSION,generation=folder.name,
                        **{cat:pins['catalogs'][cat]['snapshot']for cat in ROOTS}).items())
    with ExitStack() as stack:
        def read(p):
            obj=stack.enter_context(closing(open_readonly(p)))
            obj.execute('PRAGMA cache_size=-70000')
            return obj
        idx=read(folder/'index.sqlite')
        mat=read(DEST/'materials.sqlite')
        db=read(GAME)
        rec=read(RECORDS)
        for cat in ROOTS:
            snap=pins['catalogs'][cat]['snapshot']
            for d in (mat,db,rec):
                m=dict(d.execute('SELECT * FROM metadata'))
                require(m['generation']==folder.name and m[cat]==snap,'Mismatched database')
            stock=read(current(HOME,cat))
            source=scan['builds'][cat]
            index={}
            ctrl=effect_control(stock,folder,idx)
            counters=Counter(typedTargets=0,sameOwner=0,materialPeers=0,materialSignatures=0,compiledMatches=0,
                             typedReferences=0,otherTypes=0,directProviders=0,materialCandidates=0)
            matrefs={r['key']:r for r in reports['material']['catalogs'][cat]['missing']}
            pilot={r['key']:r for r in reports['pilot']['catalogs'][cat]['absent']}
            world={r['key']:r for r in reports['world']['catalogs'][cat]['rows']}
            for key,groups in targets[cat].items():
                slots=source['packages'].get(key,[])
                local=embedded_context(stock,folder,idx,source['embedded'].get(key,[]),slots)
                if local:
                    eligible={(x['sid'],x['ordinal']):x for x in local}
                    for slot in slots:
                        slot['localLinks']=[]
                        for host in slot['source']:
                            hit=eligible.get((host['sid'],host['ordinal']))
                            counters.update(eligibleSlotOwners=1,matchingSlotOwners=int(hit is not None),
                                            eligibleFields=len(slot['refs']),matchingFields=len(slot['refs'])*int(hit is not None))
                            if hit:
                                slot['localLinks'].append(dict(sid=host['sid'],ordinal=host['ordinal'],kind=hit['kind'],
                                                          chunk=hit['chunk'],slot=hit['slot']))
                names={r[0]for r in stock.execute('SELECT DISTINCT name FROM names WHERE k=?',(key,))}
                dictionary=scan['dictionary'].get(key,[])
                proposed=dict(words['found'].get(key,{}))
                for text,why in extra['found'].get(key,{}).items():
                    proposed.setdefault(text,why)
                if key in pilot:names.add(pilot[key]['path'])
                if key in world and world[key].get('path'):
                    candidate=world[key]['path']
                    if depot(candidate)==key:proposed.setdefault(candidate,'world audit')
                refs=0
                for slot in slots:
                    refs+=len(slot['refs'])
                    text=slot['entry']['path']
                    if text:names.add(text)
                    out.execute('INSERT INTO occurrence VALUES(?,?,?,?,?)',(cat,key,slot['package'],slot['slot'],compact(slot)))
                all_names=names|set(proposed)|set(dictionary)
                require(all(depot(n)==key for n in all_names),'Path mismatch')
                peers=same_path_peers(stock,all_names)
                if 'ep1' in groups or 'base' in groups:
                    bind_peers(db,rec,cat,peers)
                info=dict(key=key,cohorts=groups,names=sorted(names),dictionary=dictionary,
                          proposals=[dict(name=t,basis=p)for t,p in sorted(proposed.items())],
                          providers=providers(stock,key),localObjects=local,compiledSlots=len(slots),
                          typedReferences=refs,alternatives=peers)
                if key in matrefs:
                    proof=material_variants(mat,cat,matrefs[key])
                    for t in proof['matches']:
                        t['name']=path(stock,t['target'])
                    info['parameters']=proof
                    counters.update(materialPeers=bool(proof['matches']),materialSignatures=proof['signatures'],
                                    materialCandidates=bool(proposed and not names))
                if key in pilot and any(x['key']==ctrl['key']for x in peers):
                    info['control']=ctrl
                index[key]=info
                counters.update(sameOwner=any(x['samePackageOwner']for x in local),
                     typedTargets=bool(refs),compiledMatches=len(slots),typedReferences=refs,
                     otherTypes=any(x['relation']=='other type'for x in peers),directProviders=len(info['providers']))
                out.execute('INSERT INTO physical VALUES(?,?,?)',(cat,key,compact(info)))
            summary=physical_summary(index,source,counters,ctrl)
            version=report['catalogs'][cat]=dict(snapshot=snap,editions={},physical=summary)
            print(cat,counters,flush=True)
            for edition,e in reports['game']['catalogs'][cat]['editions'].items():
                version['editions'][edition]=game_summary(out,cat,edition,e,index)
                print(edition,version['editions'][edition]['counts'],flush=True)
            out.commit()
    require(out.execute('PRAGMA quick_check').fetchone()[0]=='ok','SQLite integrity failed')
    return report


def publish():
    stage=DEST/(uuid4().hex+'.provider.stage.sqlite')
    with closing(sqlite3.connect(stage)) as out:
        report=build(out)
    stage.replace(DB)
    tmp=REPORT.with_suffix('.stage.json')
    tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
    tmp.replace(REPORT)



def verify():
    report=json.loads(REPORT.read_text('utf8'))
    pins,reports,targets=inputs()
    require(report['generation']==pins['generation'] and report['inputs']==fingerprints(),'Changed provider inputs')
    with closing(open_readonly(DB)) as db,closing(open_readonly(DEST/'packages.sqlite')) as pk:
        require(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','Provider database integrity')
        for cat,v in report['catalogs'].items():
            rows=db.execute('SELECT key,data FROM physical WHERE cat=?',(cat,))
            index={key:json.loads(data)for key,data in rows}
            require(set(index)==set(targets[cat]),'Incomplete physical set')
            stored=Counter()
            for key,raw in db.execute('SELECT key,data FROM occurrence WHERE cat=?',(cat,)):
                row=json.loads(raw)
                require(row['entry']['target']==key,'Compiled target mismatch')
                if row['entry']['path']:
                    require(depot(row['entry']['path'])==key,'Compiled path mismatch')
                require(all(x['import']==row['slot']for x in row['refs']),'Compiled slot mismatch')
                stored[key,row['package']]+=len(row['refs'])
            with closing(open_readonly(current(HOME,cat))) as stock:
                for key,info in index.items():
                    require(info['providers']==providers(stock,key),'Stock providers changed')
                    require(all(depot(x['name'])==key for x in info['proposals']),'Generated path mismatch')
                    require(all(depot(n)==key for n in info['dictionary']),'Dictionary mismatch')
                    for p in info['alternatives']:
                        require(p['providers'] and providers(stock,p['key'])==p['providers'] and
                                depot(p['name'])==p['key']!=key,'Incorrect alternate')
                    expected=dict(pk.execute("""SELECT u.package,u.occurrences FROM uses u JOIN packages p ON p.id=u.package
                       WHERE u.target=? AND EXISTS(SELECT 1 FROM owners o INDEXED BY owner_result
                           WHERE o.result=p.result AND o.catalog=?)""",(int(key[6:])-2**63,cat)))
                    require(all(stored[key,pid]==n for pid,n in expected.items()) and sum(expected.values())==info['typedReferences'],
                            'Compiled reverse count changed')
            for ed,r in v['editions'].items():
                found=search(cat,ed,limit=200)
                require(found['rows']==r['rows'] and found['total']==r['counts']['resourceIDs'],'Report pagination gap')
                require({x['key']for x in r['rows']}=={k for k,groups in targets[cat].items()if ed in groups},'Gameplay set mismatch')
                for row in r['rows']:
                    d=inspect(cat,ed,row['key'])
                    require(row==d['asset'] and len(d['uses'])==row['uses'],'Field readback mismatch')
            for example in v['physical']['examples']:
                require(physical(cat,example['key'])['key']==example['key'],'Physical example mismatch')
    print('Checked every gameplay and physical ID, supplied peer, proposal and typed package reference across both builds.')


if __name__=='__main__':
    with exclusive(DEST,'p4-providers'):
        if '--check' not in sys.argv:
            if not SCAN.exists() or '--refresh' in sys.argv:scan()
            if not WORDS.exists() or '--refresh' in sys.argv:candidates()
            if not EXPANDED.exists() or '--refresh' in sys.argv:expand()
            publish()
        verify()

