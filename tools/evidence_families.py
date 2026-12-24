"""Reproduce stock path candidates from related names, never modifying a lookup."""
from collections import Counter, defaultdict
from hashlib import sha256
import re
from edgedb.names import depot_id
from tools.close_world import CACHE, unpack
from tools.close_resources import path_pairs


def key(name):
    return 'depot:'+depot_id(name)


def prefabs(paths, extra, generation, targets, record):
    # Only import filename hints from the already pinned sector inventory.
    blob=CACHE.read_bytes()
    v=unpack(blob)
    if v['generation']!=generation:
        raise ValueError('Rebuild sector vocabulary for active generation')
    active={p for k,p in paths.items() if p and extra.get(k,{}).get('group')=='placement'}
    if len(active)!=710 or any(not p.endswith('.prefab') for p in active):
        raise ValueError('Prior placement evidence changed')
    folders={}
    known=defaultdict(list)
    for p in sorted(active):
        d,_,file=p.rpartition('\\')
        folders.setdefault(d,p)
        known[file[:-7]].append(p)
    aliases={a for a in v['aliases'] if a.startswith('decoset_') and not re.search(r'_\d{3}$',a)}
    stems=sorted(known.keys() | aliases)
    # A reference name in the same folder is preferable to a cross-folder witness.
    variants=defaultdict(list)
    endings={}
    for s in stems:
        head,_,tail=s.rpartition('_')
        if head and re.fullmatch('[a-z]{3,10}',tail):
            endings.setdefault(tail,s)
        variants[s+'_deco'].append((s,'append_deco'))
        for m in re.finditer(r'(?<=_)[a-z](?=_|$)',s):
            for c in 'abcdefghijklmnopqrstuvwxyz':
                if c!=m[0]:
                    variants[s[:m.start()]+c+s[m.end():]].append((s,'letter'))
    hits=path_pairs(folders,variants,'prefab',targets)
    for k,options in sorted(hits.items()):
        for path in sorted(options):
            d,_,file=path.rpartition('\\')
            def preference(source, d=d):
                s,rule=source
                return (d+'\\'+s+'.prefab' not in active,s not in known,s,rule)
            stem,rule=min(variants[file[:-7]],key=preference)
            peers=sorted(known.get(stem,[]),key=lambda p:p.rpartition('\\')[0]!=d)
            ref=peers[0] if peers else folders[d]
            record('placement',path,rule,
                   ('Adding the decoration suffix' if rule=='append_deco' else 'Changing one variant letter')+
                   ' in '+stem+' reproduces the placement ID in a known prefab directory.',
                   [ref],stem=stem,sectorAlias=stem in aliases,directorySource=folders[d])
    n=0
    for p in sorted(active):
        d,_,file=p.rpartition('\\')
        head,_,tail=file[:-7].rpartition('_')
        if not head or tail not in endings:continue
        for word,via in sorted(endings.items()):
            if word==tail:continue
            n+=1
            new=d+'\\'+head+'_'+word+'.prefab'
            record('placement',new,'ending',
                   'Replacing the final word of '+file+' with '+word+
                   ' reproduces the placement ID in the same directory.',[p],wordSource=via)
    roots={}
    for p in sorted(active):
        d,_,file=p.rpartition('\\')
        tokens=file[:-7].split('_')
        for take in range(min(len(tokens),4)):
            head='_'.join(tokens[:len(tokens)-take])
            if head:roots.setdefault(d+'\\'+head,p)
    tails={}
    for a in sorted(v['aliases']):
        if not re.fullmatch(r'[a-z0-9_]+',a):continue
        if '_' in a:tails.setdefault(a.rpartition('_')[-1],a)
        if a.count('_')>=2 and not re.search(r'_\d{3}$',a):
            tails.setdefault('_'.join(a.split('_')[-2:]),a)
    tails.pop('',None)
    family=path_pairs(roots,tails,'prefab',targets,separator='_')
    for k,options in sorted(family.items()):
        for path in sorted(options):
            for i in (1,2):
                tokens=path[:-7].rsplit('_',i)
                head=tokens[0]
                suffix='_'.join(tokens[1:])
                if head in roots and suffix in tails:
                    record('placement',path,'sector_suffix',
                           'Combining a known prefab prefix with the ending '+suffix+
                           ' from a sector alias reproduces the placement ID.',[roots[head]],
                           prefix=head,sectorAlias=tails[suffix],suffix=suffix)
                    break
            else:raise ValueError('Missing name components '+k)
    return dict(prefixes=len(roots),suffixes=len(tails),vocabularySHA256=sha256(blob).hexdigest(),layouts=v['layouts'],priorNames=len(active),
                folders=len(folders),stems=len(stems),variants=len(variants),endingTests=n)


def materials(trial,named):
    root=r'base\characters\common\character_customisation_items\makeup'
    for part,suffix in [('eyes','d01'),('lips','a18')]:
        folder=root+'\\'+part
        stem='hx_'+part+'_makeup_'
        base=folder+'\\textures\\'+stem+'01_'+suffix+'.xbm'
        for i in range(1,10):
            path=folder+'\\'+stem+f'{i:02d}.mi'
            trial('material',path,'makeup',
                  'The numbered '+part+' makeup name from a supplied texture reproduces this parent ID as a material in the parent folder. The slot label can use another number.',[base])
    old=r'base\environment\decoration\garbage\trash\textures\street_trash.mi'
    trial('material',old.replace(r'\textures',r'\street_trash'),'mesh_directory',
          'Moving the supplied street_trash.mi name to the mesh directory reproduces the parent ID.',[old])
    old=r'base\environment\architecture\westbrook\japan_town\q108_atlantis\textures\z_glass_atlantis_yellow.mi'
    trial('material',old[:-3]+'_int.mi','material_label',
          'The supplied yellow glass filename plus the int token from L_1_D_int_yellow reproduces the parent ID.',[old])


def gameplay(trial,named):
    plate=r'base\gameplay\weakspots\puppet\smasher\weakspot_plate_base.ent'
    for i in range(1,10):
        trial('gameplay',plate.replace('_base.',f'_{i:02d}.'),'numbered_plate',
              'Replacing base with a plate number on the supplied Smasher weakspot reproduces the stored ID.',[plate])
    model=r'base\gameplay\weakspots\puppet\head\weakspot_head_nachtigall.ent'
    trial('gameplay',r'base\gameplay\weakspots\vehicle\engine\weakspot_engine_zetatech_av.ent','weakspot_owner',
          'The vehicle type, engine and Zetatech AV label fit the stock weakspot naming pattern. The stored ID matches the path without the numbered record suffix.',
          [model,r'base\vehicles\special\av_zetatech_atlus_basic_01.ent'])
    old=r'ep1\characters\entities\service\service__ep1_specialist_ma.ent'
    trial('gameplay',old.replace('service','citizen'),'class_directory',
          'The specialist filename with the citizen directory and prefix reproduces the ID. The service version is supplied separately.',
          [old,r'ep1\characters\entities\citizen\citizen__ep1_workout_ma.ent'])
    av=r'base\quest\main_quests\prologue\q001\entities\av_maxtac.ent'
    guns=r'base\quest\side_quests\sq018\entities\sq018_guns.ent'
    trial('gameplay',guns.replace('guns.ent',av.rpartition('\\')[2]),'quest_prefix',
          'Prefixing the supplied AV name with sq018 inside its quest directory reproduces the stored ID.',[av,guns])
    driller=r'base\quest\main_quests\part1\q114\entities\q114_driller_remote.ent'
    trial('gameplay',driller.replace('remote','vehicle'),'quest_vehicle',
          'Using the vehicle record type in place of remote on the q114 driller reproduces the ID.',[driller])
    for limb in ('arm','leg'):
        for label in ('nachtigall','bandage','simple'):
            part=model.replace(r'head\weakspot_head_nachtigall',limb+'s\\weakspot_'+limb+'_'+label)
            trial('gameplay',part,'weakspot_limb',
                  'The limb and weakspot label fit the supplied puppet naming pattern under a plural body-part directory.',[model])
    knife=r'base\fx\characters\_damage\impacts\character_flesh\melee\imp_character_flesh_knife.effect'
    trial('gameplay',knife.replace(r'characters\_damage','weapons'),'effect_directory',
          'The supplied character flesh knife effect under the weapons impact directory reproduces the ID.',
          [knife,r'base\fx\weapons\impacts\default\melee\imp_default_knife.effect'])
    for p in sorted(named.values()):
        if p.endswith('.effect'):
            for new,side in [(p[0]+p,'first'),(p+p[-1],'last')]:
                trial('gameplay',new,'duplicate_'+side,
                      'Duplicating the '+side+' letter of the supplied path '+p+
                      ' reproduces the stored ID. This is consistent with a typing error. No automatic correction is established.',[p])


def run(paths,extra,proofs,named,generation):
    left={k for k,v in proofs.items() if not v.get('hashMatches')}
    counts=Counter()
    matches=defaultdict(list)

    def trial(group,path,rule,summary,examples,**facts):
        counts[rule]+=1
        k=key(path)
        if k not in left or proofs[k]['group']!=group:return
        refs=[]
        for p in examples:
            t=key(p)
            status='supplied' if named.get(t)==p else 'prior candidate' if paths.get(t)==p else ''
            if not status:raise ValueError('Missing independent spelling control '+p)
            refs.append(dict(key=t,path=p,basis=status))
        matches[k].append(dict(rule=rule,path=path,summary=summary,controls=refs,**facts))

    report=prefabs(paths,extra,generation,{k for k in left if proofs[k]['group']=='placement'},trial)
    materials(trial,named)
    gameplay(trial,named)
    outcomes=Counter()
    uses=Counter()
    for k,values in sorted(matches.items()):
        p=proofs[k]
        p['families']=values
        p['hashMatches']=sorted({x['path'] for x in values})
        if len(p['hashMatches'])!=1:raise ValueError('Ambiguous family candidate '+k)
        outcomes[p['group']]+=1
        uses[p['group']]+=p['uses']
    return dict(start=len(left),remaining=len(left)-len(matches),placement=report,tests=counts,
                matched=outcomes,uses=uses)
