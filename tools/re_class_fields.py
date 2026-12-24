"""Check every compiled RTDB class prefix against fresh numeric flat keys and named peers."""
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import struct
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.fresh_records import BUILD,CAT,FILES,PLAN,read_cache,records,require,_inventory
from tools.selection_equipment import pools,twid,extend
from edgedb.stock import game_root
from edgedb.storage import HOME,open_readonly

DB=HOME/'structures'
REPORT=PLAN/'re-class-fields.json'
CONTROLS={'SquadBase','SquadFenceBase','NewPerkLevelData','SquadBackyardBase',
          'VehicleFlatTireSimParams','CrowdSlotMovementSettingsBase','Vendor','MappinUIPreventionSettings'}


def metadata(db):
    return dict(db.execute('SELECT key,value FROM metadata'))


def inputs(owners,scripts,dictionary,profile,fresh):
    meta=metadata(owners)
    script=metadata(scripts)
    labels=metadata(dictionary)
    require(script[CAT]==meta[CAT]==fresh['snapshot'] and
            script['generation']==meta['generation']==fresh['generation'],'Mixed builds')
    require(script[CAT+'Sha256']==profile['files']['r6/cache/final.redscripts'][1],'Script fingerprint changed')
    data=(DB/'selection_equipment.schema.json').read_bytes()
    require(sha256(data).hexdigest()==meta['schema'],'Schema changed')
    schema=json.loads(data)
    desc={v['types'][0]:dict(hash=int(k),fields=set(v['fields']),lineage=v['types']) for k,v in schema.items()}
    classes={name[:-7]:dict(id=k,at=at,base=base) for k,name,at,base in scripts.execute(
        "SELECT id,name,at,base FROM symbol WHERE cat=? AND kind='class' AND name GLOB '*_Record'",(CAT,))}
    require(classes.keys()==desc.keys() and len(desc)==len(schema)==992,'Unmatched record class')
    by_id={v['id']:k for k,v in classes.items()}
    methods=defaultdict(dict)
    for parent,name,signature,k,at in scripts.execute("""SELECT parent,name,signature,id,at FROM symbol
            WHERE cat=? AND kind='function' AND owner GLOB '*_Record'""",(CAT,)):
        if parent not in by_id:
            continue
        match=re.fullmatch(re.escape(name)+r'\(\) → (.+)',signature)
        output=re.fullmatch(re.escape(name)+r'\(out outList: (array:[^)]+)\) → Void',signature)
        if not (match or output):
            continue
        result=(match or output).group(1)
        if result=='Void':
            continue
        inferred=re.sub(r'(?:wref|ref):\w+_Record$', 'TweakDBID',result)
        if inferred in ('ResRef','array:ResRef'):
            inferred=inferred.replace('ResRef','raRef:CResource')
        methods[by_id[parent]][name]=dict(id=k,at=at,result=result,expected=inferred)
    master=dict()
    glossary=defaultdict(dict)
    for k,space,name,at in dictionary.execute(
            "SELECT k,space,name,at FROM label NOT INDEXED WHERE space IN (0,1) AND name GLOB 'RTDB.*'"):
        kind,_,suffix=name[5:].partition('.')
        require(twid(name)==k, 'Dictionary key mismatch')
        if space==0:
            require(kind in classes and not suffix,'Unexpected class name')
            master[kind]=at
        elif kind in classes and suffix:
            glossary[kind][suffix]=at
    require(len(master)==960,'Record dictionary changed')
    probes={}
    for kind,v in desc.items():
        lineage=[]
        current=kind
        while current:
            require(current not in lineage,'Class inheritance cycle')
            lineage.append(current)
            current=by_id.get(classes[current]['base'])
        getters={}
        for parent in reversed(lineage):
            getters.update(methods[parent])
        # A leading capital may be the stored spelling or a getter convention.
        candidates=v['fields'] | set(glossary[kind])
        for name in getters:
            candidates.update((name, name[:1].lower()+name[1:]))
        mapping={}
        for field in sorted(candidates):
            key=twid('RTDB.'+kind+'.'+field)
            getter=getters.get(field[:1].upper()+field[1:])
            mapping[field]=dict(key=key,declared=field in v['fields'],dictionaryAt=glossary[kind].get(field),getter=getter)
        probes[kind]=dict(info=classes[kind],fields=mapping,recordLabelAt=master.get(kind),classHash=v['hash'])
    sources=dict(script=script[CAT+'Sha256'],schema=meta['schema'],dictionary=labels['raw'])
    return probes,sources


def direct_reads(scripts):
    sites=[]
    for row in scripts.execute("""SELECT x.name,x.key,x.at,x.outerSite,x.src,y.owner,y.signature,
                  f.owner,f.signature FROM literal x JOIN symbol y ON y.cat=x.cat AND y.id=x.src
           JOIN site a ON a.cat=x.cat AND a.src=x.src AND x.outerSite=a.at AND a.kind='direct'
           JOIN candidate c ON c.cat=a.cat AND c.at=a.at
           JOIN symbol f ON f.cat=c.cat AND f.id=c.dst
           WHERE x.cat=? AND x.kind='tweak' AND x.name GLOB 'RTDB.*' ORDER BY x.at""",(CAT,)):
        name,key,at,call,src,owner,signature,target,function=row
        require(str(twid(name))==key and target=='TweakDBInterface','Script literal context changed')
        sites.append(dict(name=name,key=key,literalAt=at,callAt=call,symbol=src,owner=owner,
                          source=signature,target=target+'.'+function))
    total=scripts.execute("SELECT count(*) FROM literal WHERE cat=? AND kind='tweak' AND name GLOB 'RTDB.*'",(CAT,)).fetchone()[0]
    require(total==len(sites),'Unexplained RTDB script literal')
    return sites


def scan(raw,probes):
    ids,table=records(raw)
    directory={k:(h,table['at']+4+i*12) for i,(k,h) in enumerate(
        struct.iter_unpack('<QI',memoryview(raw)[table['at']+4:table['stop']]))}
    wanted={v['key'] for spec in probes.values() for v in spec['fields'].values()}
    # Store only pool and index for ordinary fields. Pool numbers are local to this edition.
    packed={}
    focus={}
    total=0
    for g,(kind,_,items,start,end) in enumerate(pools(raw)):
        total+=(end-start)//12
        require(len(items)<1<<24,'Pool too large')
        for i,(k,slot) in enumerate(struct.iter_unpack('<QI',memoryview(raw)[start:end])):
            if slot>=len(items):
                raise ValueError('Invalid flat entry')
            packed[k]=(g<<24)|slot
            if k in wanted:
                focus[k]=dict(pool=g,entry=slot,type=kind,at=start+i*12,valueAt=items[slot][0])
    require(total==len(packed),'Duplicate keys')
    return directory,packed,focus


def summarize(kind,spec,flat,focused,members,listed,clashes):
    prefix='RTDB.'+kind
    present=twid(prefix) in listed
    fields={}
    excluded=[]
    missing=[]
    for name,probe in spec['fields'].items():
        key=probe['key']
        if key not in focused:
            if probe['declared']:
                missing.append(name)
            continue
        row=dict(key=str(key),**focused[key],schema=probe['declared'],dictionaryAt=probe['dictionaryAt'],
                 getter=probe['getter'],typedMembers=0,sameEntryMembers=0)
        if probe['getter']:
            row['getterAgrees']=probe['getter']['expected']==row['type']
        if key in clashes:
            excluded.append(dict(field=name,conflict=clashes[key],**row))
        elif probe['getter'] or probe['declared']:
            fields[name]=row
        else:
            excluded.append(dict(field=name,**row))
    # Dictionary-only names whose full numeric key matches can be aliases.
    # Require a class property or a compiled getter for positive membership.
    candidates=[(('.'+field).encode(),row,(row['pool']<<24)|row['entry']) for field,row in fields.items()]
    counts=Counter(namedMembers=len(members),matchedMembers=0,completeMembers=0,exactMembers=0)
    best=None
    tied=0
    examples=[]
    rank=(-1,-1)
    for key,label in members:
        if not candidates:
            break
        same=typed=0
        differences=[]
        for suffix,row,expected in candidates:
            observed=flat.get(extend(key,suffix))
            if observed is not None and observed>>24==row['pool']:
                row['typedMembers']+=1
                typed+=1
            if expected==observed:
                row['sameEntryMembers']+=1
                same+=1
            elif kind in CONTROLS:
                differences.append(suffix.decode()[1:])
        counts['matchedMembers']+=same>0
        counts['completeMembers']+=typed==len(fields)
        counts['exactMembers']+=same==len(fields)
        if (same,typed)>=rank:
            peer=dict(name=label,id=str(key),same=same,typed=typed)
            if kind in CONTROLS:
                peer['differences']=differences
            if (same,typed)>rank:
                best=peer
                rank=same,typed
                tied=0
                examples=[]
            tied+=1
            if kind in CONTROLS and len(examples)<20:
                examples.append(peer)
    counts.update(excluded=len(excluded),declared=sum(f['declared'] for f in spec['fields'].values()),schemaMatched=sum(f['schema'] for f in fields.values()),
                  typed=len(fields),getterMatched=sum(bool(f['getter']) for f in fields.values()),
                  getterAgrees=sum(f.get('getterAgrees',False) for f in fields.values()),
                  memberBacked=sum(f['typedMembers']>0 for f in fields.values()),
                  shared=sum(f['sameEntryMembers']>0 for f in fields.values()))
    return dict(name=prefix,id=str(twid(prefix)),recordLabelAt=spec['recordLabelAt'],
                recordPresent=present,symbol=spec['info'],counts=counts,best=best,bestCount=tied,bestExamples=examples,
                missing=missing,fields=fields,unconfirmed=excluded)


def totals(rows):
    stats=[r['counts'] for r in rows]
    return dict(classes=len(stats),withFields=sum(s['typed']>0 for s in stats),
        withSchemaFields=sum(s['schemaMatched']>0 for s in stats),
        fullSchema=sum(0<s['declared']==s['schemaMatched'] for s in stats),
        withCompiledGetter=sum(s['getterAgrees']>0 for s in stats),
        withMembers=sum(s['namedMembers']>0 for s in stats),
        withTypedMember=sum(s['memberBacked']>0 for s in stats),
        withSharedEntry=sum(s['shared']>0 for s in stats),
        withExactMember=sum(s['exactMembers']>0 for s in stats),
        withExactMultiFieldMember=sum(s['exactMembers']>0 and s['typed']>=2 for s in stats),
        **{k:sum(s[k] for s in stats) for k in stats[0]})


def compare(raw,owners,scripts,audit,probes,fresh,ed):
    digest=sha256(raw).hexdigest()
    require(fresh['sha256']==digest,'Fresh receipt changed')
    source,=owners.execute('SELECT s FROM source WHERE cat=? AND edition=? AND sha=?',(CAT,ed,digest)).fetchone()
    listed,flat,focused=scan(raw,probes)
    members=defaultdict(list)
    owner_count=0
    for k,name,kind,at in owners.execute('SELECT k,name,kind,at FROM owner WHERE s=? ORDER BY k',(source,)):
        require(listed[k]==(probes[kind]['classHash'],at),'Class hash or record offset differs')
        owner_count+=1
        if name and not name.startswith('RTDB.'):
            require(twid(name)==k,'Listed peer key changed')
            members[kind].append((k,name))
    require(owner_count==len(listed),'Missing record row')
    clashes={}
    for k,label,src,field,at,state in audit.execute('''SELECT k,label,src,field,at,state FROM audit
            WHERE s=? AND label GLOB 'RTDB.*' AND state IN ('schema conflict','candidate conflict')''',(source,)):
        peer,=owners.execute('SELECT name FROM owner WHERE s=? AND k=?',(source,src)).fetchone()
        require(twid(label)==k and extend(src,('.'+field).encode())==k==twid(peer+'.'+field),
                'Competing field spelling changed')
        require(focused[k]['at']==at,'Competing flat offset changed')
        clashes[k]=dict(label=peer+'.'+field,owner=str(src),state=state)
    rows=[summarize(kind,probes[kind],flat,focused,members[kind],listed,clashes) for kind in sorted(probes)]
    inline=[r for r in rows if r['recordPresent']]
    require(len(inline)==20 and all(re.fullmatch(r'RTDB\..+_inline\d+',r['name']) for r in inline),'New listed class key')
    absent=[r for r in rows if not r['recordPresent']]
    named=[r for r in absent if r['recordLabelAt'] is not None]
    extra=[r for r in absent if r['recordLabelAt'] is None]
    require(len(named)==940 and len(extra)==32,'Class partition changed')
    require(sum(len(r['unconfirmed']) for r in absent)==len(clashes)==13,'Conflicting labels changed')
    require(all(f['getter'] for r in absent for f in r['fields'].values()),'No compiled getter')
    require(all(f['getterAgrees'] or (f['type'],f['getter']['expected'])==('gamedataLocKeyWrapper','CName')
                for r in absent for f in r['fields'].values()),'Unexplained type comparison')
    controls={r['name']:r for r in absent if r['name'][5:] in CONTROLS}
    squad=controls['RTDB.SquadBase']
    require(squad['best']['name']=='Squads.DefaultSquad' and squad['best']['same']==squad['counts']['typed']==9,
            'Default squad comparison changed')
    fence=controls['RTDB.SquadFenceBase']
    require(fence['counts']['shared']==0 and fence['counts']['typed']==2 and fence['counts']['completeMembers']==2,
            'Fence controls changed')
    for key in fresh['fence']['offsets']['RTDB.SquadFenceBase']:
        old=fresh['fence']['offsets']['RTDB.SquadFenceBase'][key]
        require(fence['fields'][key]['valueAt']==old['valueAt'],'Fence field moved')
    sites=direct_reads(scripts)
    for site in sites:
        owner,suffix=site['name'].rsplit('.',1)
        field=controls[owner]['fields'][suffix]
        require(site['key']==field['key'] and site['target'].endswith(' → '+field['type']),'Script type differs')
        site.update(at=field['at'],valueAt=field['valueAt'],type=field['type'])
    return dict(sha256=digest,counts=totals(named),additional=totals(extra),allAbsent=totals(absent),
                listedInline=totals(inline),scriptSites=sites,rows=rows)


def build(root):
    root=game_root(root)
    profile=_inventory(BUILD)
    fresh=json.loads((PLAN/'fresh-records.json').read_bytes())
    editions={}
    with ExitStack() as stack:
        def db(name):
            return stack.enter_context(closing(open_readonly(DB/(name+'.sqlite'))))
        owners,scripts,dictionary,audit=map(db,['p4-records','p4-scripts','p4-dictionary','p4-fields'])
        require(metadata(audit)['generation']==fresh['generation'] and metadata(audit)[CAT]==fresh['snapshot'],
                'Stale alias audit')
        probes,sources=inputs(owners,scripts,dictionary,profile,fresh)
        for ed,name in FILES.items():
            path='r6/cache/'+name
            raw=read_cache(root/path,profile['files'][path])
            editions[ed]=compare(raw,owners,scripts,audit,probes,fresh['editions'][ed],ed)
            print(ed,editions[ed]['counts'],editions[ed]['additional'],flush=True)
    def shape(edition):
        return {r['name']:{name:v['type'] for name,v in r['fields'].items()}
                for r in edition['rows'] if not r['recordPresent']}
    require(shape(editions['base'])==shape(editions['ep1']),'Edition field shape changed')
    return dict(version=1,build=BUILD,catalog=CAT,generation=fresh['generation'],snapshot=fresh['snapshot'],
                sources=sources,scope='Class-prefix fields and listed peers. Numeric key matches and shared value entries do not establish native inheritance, activation or fallback.',
                editions=editions)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    result=build(args.root)
    if args.check:
        require(json.loads(REPORT.read_bytes())==result,'Class evidence changed')
    else:
        REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')
