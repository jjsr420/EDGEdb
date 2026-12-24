"""Check stock gameplay resource names and source bindings without changing a cache."""
from collections import Counter,defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import argparse,json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_providers import (DICTIONARY,iter_names,depot_id,DEST,ROOTS,TYPES,search,inspect,
    HOME,open_readonly,current,require)
from tools.repair_scripts import RECORDS,EQUIPMENT,pins
from edgedb.smart import pack,unpack

REPORT=ROOT/'planning/close-resources.json'
CACHE=DEST/'close-resources.zlib'
WORD=2**64-1
REVERSE=pow(1099511628211,-1,2**64)
EXT=('ent','effect','inkwidget','inkatlas','rig','inkstyle','xbm')


def inventory(meta,refresh=False):
    stamp={**meta,'dictionary':sha256(DICTIONARY.read_bytes()).hexdigest()}
    if CACHE.exists() and not refresh:
        names=unpack(CACHE.read_bytes())
        require(names['stamp']==stamp,'Stale vocabulary, refresh inputs')
        return names
    dirs=set()
    stems=set()
    files=defaultdict(set)
    def include(path):
        folder,_,leaf=path.rpartition('\\')
        stem,sep,ext=leaf.rpartition('.')
        if folder:
            dirs.add(folder)
        if stem:
            if ext in EXT:
                files[ext].add(stem)
            if ext not in ('wem','gidata','envprobe','streamingsector','streamingsector_inplace','acousticdata') and not stem.isdigit():
                stems.add(stem)
    for path in iter_names(DICTIONARY):
        include(path)
    for cat in ROOTS:
        with closing(open_readonly(current(HOME,cat))) as db:
            for p, in db.execute("select name from names"):
                include(p)
    with closing(open_readonly(RECORDS)) as rec:
        for label, in rec.execute("select distinct name from owner where name is not null"):
            stem=label.rpartition('.')[2]
            if '_inline' not in stem:
                stems.add(stem.lower())
    names=dict(stamp=stamp,dirs=sorted(dirs),stems=sorted(stems),files={k:sorted(v) for k,v in files.items()})
    CACHE.write_bytes(pack(names))
    return names


def take(key,suffix):
    for x in reversed(suffix.encode()):
        key=((key*REVERSE)&WORD)^x
    return key


def path_pairs(dirs,stems,ext,wanted,*,separator='\\'):
    """Compare exact depot IDs across a directory or name boundary. Confirm the joined name independently."""
    import numpy as np
    prefix=defaultdict(set)
    for d in dirs:
        prefix[int(depot_id(d+separator))].add(d)
    ks=sorted(prefix)
    a=np.array(ks+[2**64-1],dtype='uint64')
    targets=sorted(wanted)
    ends=np.array([take(int(t[6:]),'.'+ext) for t in targets],dtype='uint64')
    buckets=defaultdict(list)
    for w in stems:
        buckets[len(w.encode())].append(w)
    found=defaultdict(set)
    for n,values in sorted(buckets.items()):
        width=max(1,min(4096,1_000_000//max(1,len(targets))))
        for start in range(0,len(values),width):
            part=values[start:start+width]
            chars=np.frombuffer(''.join(part).encode(),dtype='uint8').reshape(len(part),n).T[::-1].copy()
            h=np.broadcast_to(ends[:,None],(len(targets),len(part))).copy()
            for b in chars:
                h*=np.uint64(REVERSE)
                h^=b
            for row,col in zip(*np.nonzero(a[np.searchsorted(a,h)]==h)):
                for d in prefix[int(h[row,col])]:
                    p=d+separator+part[col]+'.'+ext
                    require('depot:'+depot_id(p)==targets[row],'Depot path mismatch')
                    found[targets[row]].add(p)
    return found


def original(cat,ed):
    todo=search(cat,ed,'unspelled',200)
    require(todo['total']==len(todo['rows']),'Unspelled list incomplete')
    return {v['key']:inspect(cat,ed,v['key'])['uses'] for v in todo['rows'] if v['state']=='unspelled'}


def namespace(population):
    by=defaultdict(set)
    for k,uses in population.items():
        for u in uses:
            name=u['label']
            by[TYPES[name.rpartition('.')[2]]].add(k)
    return by


def folders():
 roots={'base','gyms','test','multi','user','ep1','base\\gameplay','base\\characters','base\\vehicles','test\\gameplay','base\\animations','base\\quest\\main_quests\\part1\\q114','base\\quest\\main_quests\\part1\\q114\\entities','test\\animation','test\\animations','base\\characters\\entities','base\\gameplay\\weakspots','base\\gameplay\\weakspots\\puppet','base\\entities','base\\items','base\\gameplay\\gui','base\\gameplay\\gui\\widgets','base\\gameplay\\gui\\fullscreens','base\\gameplay\\gui\\fullscreen'}
 words="""ai anim animation animations gameplay puppet puppets characters character item items npc npcs avatars player players actor actors template templates npc_templates entity entities test tests testing debug temp prototype tutorial ai_test ai_tests generic combat gym gyms marketing showcase boss bosses gym_ai gym_ai_anim gym_anim gym_animation gym_ai_animation gym_ai_test gym_crowd gym_crowds gym_cinematics gym_anim_cinematics gym_gameplay gym_locomotion gym_cloth gym_vehicles gym_character gym_characters vehicles vehicle guns weapon weapons av cars car gameplay crowd crowds light_crowd crowd_test crowds_test crowd_tests npc_crowd gym_npc_crowd generic_ranged default equipment gang gangs scavenger scavengers maelstrom corpo common man_average male female man ma woman wa advanced locomotion locomotion_test locomotion_tests mp multi multiplayer game health health_box npc_spawner spawner spawners props prefab prefabs blueprint blueprints quest quests q114 q003 q001 gun_wagon militech attachments components character_templates inventory pickups pickup ammo bullets ammo_boxes ammo_box ammunition loot rocket rockets projectiles projectile ammo_rockets ammo_bullets consumables health_boxes medical health_pack gun_weapon puppet_npc puppet_player player_character player_puppet spawnable spawnable_objects enemies enemy human humans humanoid humanoids public private dev development weakspots weakspot weak_spots arm arms arm_simple puppet_weakspot engine ad ads adverts menu main_menu mainmenu menus initial_loading_screen initial_loading loading loading_screen loading_screens loadingscreen loadingscreens startup preload screens widgets fullscreen fullscreens vehicles cars vehicles_demo car_demo gym_vehicle demo marketing_actors marketing_shots shots scenes cinematics cinematic trailers demos gamescom e3 events server client libraries library ui gui icons effects trails particles fx styles background display armor armour group groups behavior behaviours action actions materials atlas atlases""".split()
 dirs=set(roots)
 for d in roots:
  for a in words:
   dirs.add(d+'\\'+a)
 return dirs,words
def leaves(u):
 label=u['label']
 t=label.split('.')[-2].lower()
 out={t}
 for piece in ('_test','_prop','_spawner','_weakspot','_inline0'):
  if t.endswith(piece):out.add(t[:-len(piece)])
 if label.startswith('Multiplayer.'):
  for prefix in ('','mp_','multi_'):
   for q in ('','_server','_client','_player','_npc','_spawner','_proxy','_local','_remote'):
    out.add(prefix+t+q)
 if label.startswith('Weakspots.'):
  for z in list(out):out.update(('weakspot_'+z,z.replace('_weakspot','')))
 if label.startswith('Character.gym_anim_cinematics'):
  stem=t.split('__')[-1]
  out.update([stem,'gym_anim_cinematics_'+stem,'gym_anim_'+stem,'cinematics_'+stem])
 if label.startswith('Character.marketing'):
  out.add(t[10:])
  if 'actors' in t:out.update(['marketing_actors_ma_wa','marketing_actors','marketing_actors_female','marketing_actors_male'])
 if label.startswith('Character.Player_Puppet'):
  out.update(('player_ma_tpp','player_ma_fpp','player_wa_tpp','player_wa_fpp','player_fpp','player_tpp','player','player_client','player_server','player_remote'))
 if label.startswith('Vehicle.'):
  out.update([t.removeprefix('v_'),t.removeprefix('av_'),'vehicle_'+t,'veh_'+t,'av_'+t,t+'_av'])
 if label.endswith('.mainMenuResource'):
  out.update(('loading_screen','loading_screen_main','main_menu','main_menu_screen','mainmenu','initial_loading_screen','loading','loading_screens','ls_01','main_menu_background','loading_screen_main_menu','loading_screen_menu','main_menu_loading_screen','mainmenuloadingscreen','loading_screen_01','loading_screen_init','init_loading_screen'))
 return out


def directories(allnames):
 ds={''}
 for d in allnames:
  while d and d not in ds:
   ds.add(d)
   d=d.rpartition('\\')[0]
 return ds

def variants(prefixes,hyp,segments):
 import numpy as np
 prefix=defaultdict(list)
 for d in prefixes:
  prefix[int(depot_id(d+'\\')) if d else 14695981039346656037].append(d)
 a=np.array(sorted(prefix)+[2**64-1],dtype='uint64')
 tails=sorted(hyp)
 states=np.array([take(int(k[6:]),leaf) for k,leaf in tails],dtype='uint64')
 grouped=defaultdict(list)
 for sg in sorted(set(segments)):
  b=(sg+'\\').encode() if sg else b''
  grouped[len(b)].append(b)
 result=defaultdict(set)
 for n,words in sorted(grouped.items()):
  width=max(1,1000000//len(states))
  for j in range(0,len(words),width):
   pieces=words[j:j+width]
   arr=np.frombuffer(b''.join(pieces),dtype='uint8').reshape(len(pieces),n).T[::-1].copy()
   vals=np.broadcast_to(states[:,None],(len(states),len(pieces))).copy()
   for b in arr:
    vals*=np.uint64(REVERSE)
    vals^=b
   for t,u in zip(*np.nonzero(a[np.searchsorted(a,vals)]==vals)):
    k,s=tails[t]
    for d in prefix[int(vals[t,u])]:
     p=(d+'\\' if d else '')+pieces[u].decode()+s
     require('depot:'+depot_id(p)==k,'Invalid tested path')
     result[k].add(p)
 return result


def cases(data,by):
 tags={k:','.join(u['label'] for u in uses) for k,uses in data.items()}
 def of(*terms):
  return {k for k,v in tags.items() if any(q.lower() in v.lower() for q in terms)}
 def rooted(prefix,tokens):
  return {prefix+'\\'+t for t in tokens}
 def combinations(a,b,c):
  return {f'{x}{y}{z}' for x in a for y in b for z in c}
 def add(dirs,stems,targets,ext='ent'):
  for k,paths in path_pairs(dirs,stems,ext,targets).items():
   out[k].update(paths)
 out=defaultdict(set)
 root='test\\entities\\multiplayer'
 body=('rocket','projectile','prop','gun','weapon','rocket_launcher','rockets','inventory','explosive','rocket_projectile','character','man','male','npc','v','template','player','player_puppet','puppet','puppet_player','puppet_base','player_character','player_ma','player_wa','base','actor','player_man','player_woman','npc_ma','puppet_ma','player_base','player_male')
 dirs={root,'multi\\characters','base\\characters\\entities\\player','test\\entities','base\\characters\\entities','multi\\entities'}|rooted(root,body+('players','human','characters','weapons','projectiles','puppets','ammo','inventory_item'))
 suffixes=['','_server','_client','_remote','_third_person','_first_person','_tpp','_fpp','_proxy','_ma','_wa','_local','_host','_puppet','_man','_woman']
 stems=combinations(['','mp_','multi_','multiplayer_'],body,suffixes)
 stems|=combinations(['mp_player_','player_','mp_puppet_','mp_'],('ma','wa','tpp','fpp','server','client','remote','local'),suffixes)
 add(dirs,stems,of('Multiplayer.','player_puppet_base'))
 wp='base\\gameplay\\weakspots'
 dirs={wp,wp+'\\puppet'}|{wp+'\\'+p+s for p in ('','puppet\\','vehicle\\','vehicles\\','av\\','puppet\\smasher\\') for s in ('arms','legs','armor','plates','chest','av','jet','engines','engine','zetatech','smasher','head','boss','test','weakspot','body','torso','base','simple','nachtigall')}
 stems=combinations(['','weakspot_','ws_','smasher_','weakspot_smasher_','weakspot_engine_'],('smasher_plate','plate','plate_smasher','armor_plate','armor','smasher','zetatech_av','zetatech','engine','av_zetatech','engine_zetatech_av','engine_av_zetatech','engine_zetatech','av_engine','zetatech_av_engine','av','engine_av','test','simple','base'),['','_weakspot','_01','_02','_default','_01_a','_plate'])
 add(dirs,stems,of('Weakspots.'))
 return out



MATCHES=DEST/'close-resource-hits.zlib'


def search_paths(meta,data,by,refresh=False):
    stamp={**meta,'input':sha256(json.dumps(data,sort_keys=True).encode()).hexdigest(),
           'code':sha256(Path(__file__).read_bytes().split(b'\n# End vocabulary')[0]).hexdigest(),
           'dictionary':sha256(DICTIONARY.read_bytes()).hexdigest()}
    if not refresh and MATCHES.exists():
        cache=unpack(MATCHES.read_bytes())
        if cache['stamp']==stamp:
            return cache
    names=inventory(meta,refresh)
    proposals=defaultdict(dict)
    def collect(result,rule):
        for k,paths in sorted(result.items()):
            for p in sorted(paths):
                require(depot_id(p)==k[6:],'Candidate does not match the requested ID')
                proposals[k].setdefault(p,[]).append(rule)
    for ext,targets in by.items():
        collect(path_pairs(names['dirs'],names['stems'],ext,targets),'observed directory and stored stem')
    dirs,words=folders()
    prefixes=directories(set(names['dirs'])|dirs)
    hyp={(k,v+'.'+ext) for ext,targets in by.items() for k in targets for u in data[k] for v in leaves(u)}
    segments={d.rpartition('\\')[2] for d in prefixes}|{w+'\\'+x for w in words for x in words}|{''}
    collect(variants(prefixes,hyp,segments),'owner or variant with tested subdirectories')
    collect(cases(data,by),'role and folder variants')
    cache=dict(stamp=stamp,proposals=proposals,counts=dict(directories=len(names['dirs']),
               stems=len(names['stems']),prefixes=len(prefixes),segments=len(segments),hypotheses=len(hyp)))
    MATCHES.write_bytes(pack(cache))
    return cache


# End vocabulary

def population():
    meta=pins()
    data={(cat,ed):original(cat,ed) for cat in ROOTS for ed in ('base','ep1')}
    allUses=defaultdict(list)
    for d in data.values():
        for k,uses in d.items():
            for u in uses:
                if u not in allUses[k]:
                    allUses[k].append(u)
    return meta,data,allUses


if __name__=='__main__' and '--scan' in sys.argv:
    meta,_,data=population()
    found=search_paths(meta,data,namespace(data),True)
    print(found['counts'],len(found['proposals']))
    sys.exit()


from functools import lru_cache
from tools.repair_scripts import identifier


def groups(rows):
    """An unresolved shared prefix can be tested without assuming a literal directory."""
    labels=defaultdict(set)
    for key,r in rows.items():
        if r['paths']:
            continue
        for u in r['uses']:
            name,_,field=u['label'].rpartition('.')
            leaf=name.rpartition('.')[2].lower()+'.'+TYPES[field]
            labels[take(int(key[6:]),leaf)].add((key,leaf))
    family=[]
    for token,items in sorted(labels.items()):
        if len({k for k,_ in items})<2:
            continue
        family.append(dict(prefixState=str(token),members=[dict(key=k,ending=p) for k,p in sorted(items)]))
        for k,p in items:
            rows[k]['endings'].append(dict(ending=p,prefixState=str(token)))
    return family


def peer_screen(s,rows,eq,rec,audit,stock):
    """Compare all indexed field assignments within the same edition, class and array slot."""
    classes=defaultdict(list)
    @lru_cache(maxsize=65536)
    def providers(key):
        if key=='depot:0':
            return []
        return [dict(r) for r in stock.execute(
            'select sid,ordinal,digest from providers where k=? order by sid,ordinal',(key,))]
    @lru_cache(maxsize=65536)
    def resource(key):
        return sorted({n for n, in stock.execute('select name from names where k=?',(key,))})
    @lru_cache(maxsize=65536)
    def value(g,i):
        pos,raw=eq.execute('select at,v from datum where s=? and g=? and i=?',(s,g,i)).fetchone()
        return pos,json.loads(raw)
    def table(k,blob):
        out={f:(g,i,at) for f,flat,at,g,i in json.loads(blob)}
        for f,g,i,at in rec.execute('select field,g,i,at from directory where s=? and src=? and method=1',(s,k)):
            require(f not in out,'Duplicate supplemental field')
            out[f]=(g,i,at)
        return out
    def signature(data,field):
        return tuple(sorted((f,g,i) for f,(g,i,at) in data.items() if f!=field))
    def target(g,i,index):
        at,raw=value(g,i)
        if index is not None:
            if type(raw) is not list or index>=len(raw):
                return None
            raw=raw[index]
        return 'depot:'+str(raw)
    for key,row in rows.items():
        for u in row['uses']:
            name,_,field=u['label'].rpartition('.')
            index=u['index']
            role=u['ownerKind']
            info=dict(source=name,field=field,index=index,flat=u['flat'],at=u['at'],kind=role,
                      owner=u['id'],scope='record' if role else 'dictionary prefix',
                      fields=0,comparisons=0,peers=[])
            row['comparisons'].append(info)
            require(target(u['pool'],u['entry'],index)==key,'Resource pool address mismatch')
            if role:
                owner=int(u['id'])
                entry=eq.execute('select name,kind,fields from definition where s=? and k=?',(s,owner)).fetchone()
                require((entry['name'],entry['kind'])==(name,role),'Owner mismatch')
                src=table(owner,entry['fields'])
            else:
                # Only use the prior flat audit's exact prefix and explicitly ownerless labels.
                src={r['suffix']:(r['g'],r['i'],r['at']) for r in audit.execute(
                   "select suffix,g,i,at from audit where s=? and owner=? and prefix=? and state='no record'",(s,identifier(name),name))}
                role='Character' if name.startswith('Character.') else None
            if not role or field not in src:
                continue
            require(src[field]==(u['pool'],u['entry'],u['at']),'Resource slot mismatch')
            sig=signature(src,field)
            if not sig:
                continue
            info.update(fields=len(sig),comparedKind=role)
            classes[role].append((field,index,sig,info))
    for kind,cohort in classes.items():
        # Two equal halves catch every pair with at most one different pool entry.
        byField=defaultdict(lambda:defaultdict(list))
        for f,index,sig,info in cohort:
            for side in (0,1):
                byField[f,index][side,sig[side::2]].append((sig,info))
        examined=Counter()
        for k,n,at,blob in eq.execute('select k,name,at,fields from definition indexed by byClass where s=? and kind=? order by k',(s,kind)):
            other=table(k,blob)
            for (f,index),part in byField.items():
                if f not in other:
                    continue
                g,i,flatAt=other[f]
                key=target(g,i,index)
                if not key or not providers(key):
                    continue
                examined[f,index]+=1
                sig=signature(other,f)
                for side in (0,1):
                    for source,info in part.get((side,sig[side::2]),()):
                        if side and source[::2]==sig[::2]:
                            continue
                        if len(source)!=len(sig) or any(a[0]!=b[0] or a[1]!=b[1] for a,b in zip(source,sig)):
                            continue
                        diff=[dict(field=a[0],pool=a[1],sourceEntry=a[2],peerEntry=b[2])
                              for a,b in zip(source,sig) if a[2]!=b[2]]
                        if len(diff)>1 or (diff and len(sig)<2):
                            continue
                        info['peers'].append(dict(owner=str(k),name=n,at=at,key=key,paths=resource(key),
                            providers=providers(key),differences=diff,flatAt=flatAt,pool=g,entry=i,valueAt=value(g,i)[0]))
        for f,index,sig,info in cohort:
            info['comparisons']=examined[f,index]
            if info['peers']:
                shortest=min(len(v['differences']) for v in info['peers'])
                info['peers']=[v for v in info['peers'] if len(v['differences'])==shortest]


def cache(cat,ed,s,sha,samples,found,eq,rec,audit,stock):
    rows={}
    for k,uses in sorted(samples.items()):
        names=found['proposals'].get(k,{})
        require(all('depot:'+depot_id(p)==k for p in names),'Candidate no longer matches')
        require(not stock.execute('select 1 from providers where k=?',(k,)).fetchone(),'Request now has a provider')
        rows[k]=dict(key=k,uses=uses,paths=names,endings=[],comparisons=[])
    family=groups(rows)
    peer_screen(s,rows,eq,rec,audit,stock)
    c=Counter(ids=len(rows),uses=sum(len(r['uses']) for r in rows.values()),families=len(family))
    for k,r in rows.items():
        supported=[q for q in r['comparisons'] if q['peers']]
        exact=[q for q in supported if not q['peers'][0]['differences']]
        c['completeCandidates']+=bool(r['paths'])
        c['candidateUses']+=len(r['uses']) if r['paths'] else 0
        c['endingOnly']+=bool(r['endings'])
        c['comparedIds']+=any(q['comparisons'] for q in r['comparisons'])
        c['peerIds']+=bool(supported)
        c['exactPeerIds']+=bool(exact)
        c['exactPeerUses']+=len(exact)
        c['singleExactPeers']+=sum(len(q['peers'])==1 for q in exact)
        c['peerOnly']+=bool(supported) and not r['paths']
        c['ambiguousPeerUses']+=sum(len(q['peers'])>1 for q in supported)
    c['unspelled']=len(rows)-c['completeCandidates']
    return dict(sha=sha,counts=dict(c),families=family,rows=list(rows.values()))


def compact_edition(edition):
    """One peer can be tied with many records. Store its binding and byte evidence once."""
    refs={}
    for row in edition['rows']:
        for comparison in row['comparisons']:
            for item in comparison['peers']:
                label=item['owner']+'@'+str(item['flatAt'])+'#'+str(comparison['index'])
                diff=item.pop('differences')
                require(refs.setdefault(label,dict(item))==item,'Peer address collision')
                item.clear()
                item.update(ref=label,differences=diff)
    edition['bindings']=refs
    return edition


def build():
    meta,pop,allUses=population()
    found=search_paths(meta,allUses,namespace(allUses))
    report=dict(version='close-resources-1',generation=meta['generation'],catalogs={},
                dictionary=found['stamp']['dictionary'],vocabulary=found['counts'])
    with closing(open_readonly(EQUIPMENT)) as eq,closing(open_readonly(RECORDS)) as rec,closing(open_readonly(DEST/'p4-fields.sqlite')) as audit:
        for db in (eq,rec,audit):
            require(dict(db.execute('select * from metadata'))['generation']==meta['generation'],'Stale field sources')
        for cat,root in ROOTS.items():
            editions={}
            with closing(open_readonly(current(HOME,cat))) as stock:
                for s,ed,file,digest in rec.execute('select s,edition,file,sha from source where cat=? order by s',(cat,)):
                    require(sha256((root/'r6/cache'/file).read_bytes()).hexdigest()==digest,'Gameplay source changed')
                    item=cache(cat,ed,s,digest,pop[cat,ed],found,eq,rec,audit,stock)
                    print(cat,ed,item['counts'],flush=True)
                    editions[ed]=compact_edition(item)
            c=editions['ep1']['counts'].copy()
            c.update(baseIds=editions['base']['counts']['ids'],baseCandidates=editions['base']['counts']['completeCandidates'],
                     baseUnspelled=editions['base']['counts']['unspelled'])
            summary=(f"{c['baseCandidates']} of {c['baseIds']} base and {c['completeCandidates']} of {c['ids']} EP1 IDs "
                     f"have additional full spelling candidates. {c['unspelled']} EP1 IDs still lack a full path. "
                     "All requested IDs still lack a provider.")
            findings=[
                dict(title='Complete paths',detail=f"The new EP1 proposals cover {c['candidateUses']} uses. "
                     "They include crowd templates, multiplayer objects, Scavenger templates, weakspots, the SQ024 Trauma Team AV and the SQ018 gloves."),
                dict(title='Shared endings',detail=f"{c['endingOnly']} further EP1 IDs fit a common prefix followed by distinct record names and an extension. "
                     "The directory remains unknown. These endings stay out of the full spelling count."),
                dict(title='Supplied peers',detail=f"{c['exactPeerIds']} EP1 IDs have a record or dictionary-prefix comparison with all other assigned fields equal. "
                     f"{c['singleExactPeers']} uses have one such supplied peer. Ties remain visible."),
                dict(title='Why peers cannot replace a resource',detail="The EP1 follower and mercenary in STS EP1 02 share all 92 other fields. "
                     "The Q003 inhaler also agrees with a cable record on all 92. The matching gameplay fields do not establish visual or functional equivalence.")]
            examples=[dict(title=name,detail=f"{row['uses'][0]['label']} · {len(row['uses'])} stored uses. "
                           "The complete spelling reproduces the key. No exact stock provider.",id=row['key'])
                      for row in editions['ep1']['rows'] for name in row['paths']]
            report['catalogs'][cat]=dict(snapshot=meta[cat],summary=summary,findings=findings,
                                         counts=c,examples=examples,editions=editions)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scan',action='store_true',help='Rebuild the vocabulary and matching stages')
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    report=build()
    if args.check:
        require(json.loads(REPORT.read_bytes())==report,'Resource report mismatch')
    else:
        stage=REPORT.with_suffix('.stage.json')
        stage.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
        stage.replace(REPORT)
