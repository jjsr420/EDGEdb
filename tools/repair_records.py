"""Trace orphaned records through compiled return declarations and grouped stock loot."""
from collections import Counter,defaultdict
from contextlib import ExitStack,closing
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import argparse,json,struct,sys,zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.repair_scripts import (Bundle,ROOTS,DEST,Keys,RECORDS,EQUIPMENT,open_readonly,check,
    identifier,pins)
from tools.p4_receivers import Resolution
from tools.selection_equipment import extend

REPORT=ROOT/'planning/repair-records.json'


def suggestions(rec,s,wanted):
    # Only observed district stems and suffixes. Cross these with common faction/role forms.
    lt=[n for n, in rec.execute("select name from owner where s=? and kind='LootTable' and name like 'Loot.%' order by name",(s,))]
    districts={n[:-7]:n for n in lt if n.endswith('Gadgets')}
    suffixes={}
    for n in lt:
        stem=max((d for d in districts if n.startswith(d)),key=len,default='')
        if stem and len(n)>len(stem):
            suffixes.setdefault(n[len(stem):],n)
    hits=defaultdict(dict)
    def add(n,reason,source):
        k=str(identifier(n))
        if k in wanted:
            hits[k][n]=dict(name=n,reason=reason,sources=source)
    for stem in sorted(districts):
        for suffix in suffixes:
            add(stem+suffix,'district and category',[districts[stem],suffixes[suffix]])
    factions='Aldecaldos Animals Arasaka KangTao Kurtz Maelstrom Militech Moxies Scavengers TygerClaws Valentinos VoodooBoys Wraiths NCPD MaxTac Police Afterlife Netwatch NetWatch SixthStreet 6thStreet Barghest Scavs'.split()
    roles='FastMelee GenericMelee HeavyMelee FastRanged GenericRanged HeavyRanged Shotgun Gunner Netrunner Sniper Grenadier Techie Drone Mech Officer'.split()
    terms='Loot Parts Weapon Weapons Junk Ammo Cyberware Drop Generic Mods Normal Gang Crafting Equipment Default Misc Consumables Gadgets Components Money Clothing Ranged Melee CraftingMaterials Food Consumable Materials Currency Meds Medical'.split()
    for f in factions:
        for role in ['']+roles:
            siblings=[x for x in lt if x.startswith('Loot.'+f+role)]
            if not siblings:
                continue
            for term in terms:
                for tier in ('','T1','T2','T3','T4'):
                    add('Loot.'+f+role+term+tier,'faction, optional role, category and tier',siblings[:2])
    return hits


def bundle_uses(arc,cat,wanted):
    uses=defaultdict(list)
    n=0
    for key,sid,ordinal,page in arc.execute("""select key,sid,ordinal,body from host join summary using(sha)
              join page using(sha) where cat=? and root='gameLootResource' order by sid,ordinal,first""",(cat,)):
        for obj in json.loads(zlib.decompress(page)):
            v=obj['value']
            keys=v.get('tweakDBIDs',[])
            n+=len(keys)
            for i,k in enumerate(keys):
                if k in wanted:
                    uses[k].append(dict(key=key,sid=sid,ordinal=ordinal,node=v['nodeRefHash'],
                                        at=v['at']+1+i*8,neighbors=keys[:i]+keys[i+1:]))
    return n,uses


def absent(res,rec,raw,s,keys):
    data=[json.loads(r) for r, in res.execute("select detail from ledger where s=? and category='target' and state='absent' order by k",(s,))]
    declared=defaultdict(set)
    for (owner,method),returns in keys.getters.items():
        for _,t in returns:
            if t.endswith('_Record'):
                declared[method].add(keys.s.sy[owner].name[:-7])
    inferred={}
    rows=[]
    for _ in range(len(data)+1):
        rows=[]
        updated={}
        for d in data:
            name=d['name']
            check(identifier(name)==int(d['id']),'Orphan name mismatch')
            check(not rec.execute('select 1 from owner where s=? and k=?',(s,d['id'])).fetchone(),'Changed record directory')
            targets=set()
            incoming=[]
            for u in d['proof']['uses']:
                check(struct.unpack_from('<QI',raw,u['at'])==(int(u['flat']),u['entry']),'Moved orphan use')
                stem,_,field=u['label'].rpartition('.')
                check(identifier(u['label'])==int(u['flat']),'Changed use label')
                source=u['ownerKind'] or inferred.get(stem)
                method=field[0].upper()+field[1:]
                owners=[source] if source else sorted(declared[method])
                getters=[g for k in owners for g in keys.lookup(k,field)
                         if g['pool']==('array:TweakDBID' if u['index'] is not None else 'TweakDBID')
                         and g['type'].endswith('_Record')]
                kinds=sorted({g['type'].split(':')[-1][:-7] for g in getters})
                if len(kinds)==1:
                    targets.update(kinds)
                basis='owner' if u['ownerKind'] else 'inferred parent' if source else 'suffix only'
                incoming.append(dict(label=u['label'],at=u['at'],flat=u['flat'],index=u['index'],
                              basis=basis,owner=source,getters=getters,targets=kinds))
            kind=next(iter(targets)) if len(targets)==1 and targets.issubset(d['classes']) else None
            if kind:
                updated[name]=kind
            corroborated=[]
            for f in d['proof']['fields']:
                check(struct.unpack_from('<QI',raw,f['at'])==(int(f['key']),f['entry']),'Moved supporting flat')
                if any(g['pool']==f['type'] for g in keys.lookup(kind,f['field'])):
                    corroborated.append(f['field'])
            rows.append(dict(name=name,id=d['id'],previous=d['classes'],candidate=kind,incoming=incoming,
                             fields=d['fields'],getterFields=corroborated))
        if updated==inferred:
            return rows
        inferred=updated
    raise ValueError('Orphan class evidence did not stabilize')


def edition(cat,ed,root,rec,eq,res,keys,uses,labels,missing,compiled):
    src=rec.execute('select s,file,sha from source where cat=? and file=?',(cat,'tweakdb'+('_ep1' if ed=='ep1' else '')+'.bin')).fetchone()
    s=src['s']
    raw=(root/'r6/cache'/src['file']).read_bytes()
    check(sha256(raw).hexdigest()==missing['sha']==src['sha'],'Cache pin mismatch')
    rows=absent(res,rec,raw,s,keys)
    def missing_key(k):
        key=int(k)
        check(not rec.execute('select 1 from owner where s=? and k=?',(s,key)).fetchone(),'Definition found')
        check(not eq.execute('select 1 from query where s=? and k=?',(s,key)).fetchone(),'Query found')
        return [field for field in ('lootItems','lootGenerationType','lootTableInclusions','queries','maxItemsToLoot','minItemsToLoot')
                if rec.execute('select 1 from directory where s=? and k=?',(s,extend(key,('.'+field).encode()))).fetchone()]
    archive=[]
    for m in missing['missing']:
        k=m['id']
        suffix=missing_key(k)
        seen=uses[k]
        check(len(seen)==m['uses'] and any(all(u[f]==v for f,v in m['example'].items()) for u in seen),'Changed archive uses')
        peers=Counter(t for u in seen for t in sorted(set(u['neighbors'])))
        observed=[]
        for t,n in peers.most_common():
            row=rec.execute('select name,kind,at from owner where s=? and k=?',(s,int(t))).fetchone()
            observed.append(dict(id=t,groups=n,record=dict(row) if row else None))
        ep1=rec.execute("select name,kind,at from owner where s=? and k=?",(s+1,int(k))).fetchone() if ed=='base' else None
        archive.append(dict(id=k,uses=len(seen),names=list(labels[k].values()),coOccurrences=observed,
                            lootSuffixes=suffix,expansion=dict(ep1) if ep1 else None))
    for m in compiled:
        missing_key(m['id'])
        if m['spelling']:
            check(str(identifier(m['spelling']))==m['id'],'Changed compiled spelling')
    c=dict(archiveIds=len(archive),archiveUses=sum(t['uses'] for t in archive),archiveProposals=sum(bool(t['names']) for t in archive),
           proposedUses=sum(t['uses'] for t in archive if t['names']),expansionIds=sum(bool(t['expansion']) for t in archive),
           expansionUses=sum(t['uses'] for t in archive if t['expansion']),lootSuffixHits=sum(bool(t['lootSuffixes']) for t in archive),
           absent=len(rows),absentUses=sum(len(t['incoming']) for t in rows),classProposals=sum(bool(t['candidate']) for t in rows),
           declaredOwners=sum(u['basis']=='owner' for t in rows for u in t['incoming']),
           inferredOwners=sum(u['basis']=='inferred parent' for t in rows for u in t['incoming']),
           suffixOnly=sum(u['basis']=='suffix only' for t in rows for u in t['incoming']),
           supportingFields=sum(len(t['getterFields']) for t in rows),prefixFields=sum(t['fields'] for t in rows),
           compiledIds=len(compiled),compiledProposals=sum(bool(t['spelling']) for t in compiled))
    return dict(sha=src['sha'],counts=c,absent=rows,archive=archive)


def build():
    meta=pins()
    result=dict(version='repair-records-1',generation=meta['generation'],catalogs={})
    with ExitStack() as stack:
        def connect(file):
            db=stack.enter_context(closing(open_readonly(file)))
            pins_db=dict(db.execute('select * from metadata'))
            for k in ('generation',*ROOTS):
                check(meta[k]==pins_db[k],'Source pin mismatch')
            return db
        rec=connect(RECORDS)
        eq=connect(EQUIPMENT)
        res=connect(DEST/'p4-resolution.sqlite')
        arc=connect(DEST/'repair-structures.sqlite')
        def report(path):
            data=json.loads((ROOT/'planning'/path).read_bytes())
            check(data['generation']==meta['generation'],'Report pin mismatch')
            return data['catalogs']
        loot=report('p4-loot.json')
        stats=report('repair-structures.json')
        for cat,root in ROOTS.items():
            data=(root/'r6/cache/final.redscripts').read_bytes()
            sha=sha256(data).hexdigest()
            check(sha==meta[cat+'Sha256']==loot[cat]['scriptSha'],'Script pin mismatch')
            check(meta[cat]==loot[cat]['snapshot']==stats[cat]['snapshot'],'Archive pin mismatch')
            b=Bundle(data)
            keys=Keys(SimpleNamespace(b=b,sy=b.symbols,anc=Resolution(b).ancestors))
            old=loot[cat]['missing']
            prior=stats[cat]['loot']
            wanted={v['id'] for e in prior['editions'].values() for v in e['missing']}
            check(not wanted.intersection(t['id'] for t in old),'Shared loot keys require deduplication')
            n,uses=bundle_uses(arc,cat,wanted)
            check(n==prior['uses'] and set(uses)==wanted,'Appendix coverage drift')
            editions={}
            for ed,m in prior['editions'].items():
                s=rec.execute('select s from source where cat=? order by s',(cat,)).fetchall()[int(ed=='ep1')][0]
                labels=suggestions(rec,s,{q['id'] for q in m['missing']})
                editions[ed]=edition(cat,ed,root,rec,eq,res,keys,uses,labels,m,old)
            ep=editions['ep1']
            c=ep['counts'].copy()
            for k in ('expansionIds','expansionUses'):
                c[k]=editions['base']['counts'][k]
            c['allArchiveUses']=n
            c['unlabelledCompiled']=c['compiledIds']-c['compiledProposals']
            summary=(f"{c['archiveProposals']} candidate spellings cover {c['proposedUses']:,} of {c['archiveUses']:,} "
                     f"archive uses missing from both caches. Getter declarations support {c['classProposals']} "
                     f"of {c['absent']} absent target classes. Definitions remain absent.")
            lead=max((t for t in ep['archive'] if t['names']),key=lambda t:t['uses'])
            findings=[
                dict(title='District templates',detail=f"{lead['names'][0]['name']} fits the key in {lead['uses']} groups. "
                    f"{lead['coOccurrences'][0]['record']['name']} occurs alongside it {lead['coOccurrences'][0]['groups']} times. "
                    "A matching spelling cannot supply the missing table contents."),
                dict(title='Expansion coverage',detail=f"{c['expansionIds']} additional archive IDs have EP1 definitions for "
                     f"{c['expansionUses']} uses. {c['lootSuffixHits']} remaining IDs have any of six ordinary loot-table field keys."),
                dict(title='Inventory class evidence',detail="The Character itemGroups getter returns InventoryItemGroup references. "
                      "That class has an Items getter for InventoryItem references. These declarations support the CPO chain "
                      "even though the parent records are absent."),
                dict(title='Separate entity loot',detail=f"{c['compiledProposals']} prior names for {c['compiledIds']} entity keys "
                      f"still match. {c['unlabelledCompiled']} remain unnamed. No entity key overlaps this archive gap.")]
            examples=[dict(title=t['names'][0]['name'],id=t['id'],detail=f"{t['uses']} archive uses. {t['names'][0]['reason'].capitalize()}.")
                      for t in sorted(ep['archive'],key=lambda t:-t['uses']) if t['names']]
            result['catalogs'][cat]=dict(snapshot=meta[cat],sha256=sha,counts=c,summary=summary,findings=findings,
                                  examples=examples,editions=editions,archiveUses=uses,compiled=old)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    data=build()
    if args.check:
        check(json.loads(REPORT.read_bytes())==data,'Record repair report drift')
    else:
        stage=REPORT.with_suffix('.stage.json')
        stage.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
        stage.replace(REPORT)
    for name,item in data['catalogs'].items():
        print(name,item['counts'])
