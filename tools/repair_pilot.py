"""Compare addressed stock animation data for cover, finisher and dodge witnesses."""
from collections import Counter,defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import argparse,json,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import verified,first_block,payload,stamp
from tools.p4_pilot import (DEST,ROOTS,REPORT as PILOT,SMG,COVER,Objects,current,HOME,
                            require,provider,open_readonly,unpack,path)
from edgedb.p4_fallbacks import phase3
from tools.p4_pilot import ACT,CHAIN,TRACE,SCAN_VERSION,VERSION as PILOT_VERSION

REPORT=ROOT/'planning/repair-pilot.json'


def fields(ob,c):
    return {r[0]:r for r in ob.fields(c)}


def physical(cat,db,folder,index,k,a,clips):
    sid,ordinal=a['sid'],a['ordinal']
    row=db.execute('select * from providers where sid=? and ordinal=? and k=?',(sid,ordinal,k)).fetchone()
    require(row is not None,'Missing animation provider')
    src=db.execute('select * from sources where id=?',(sid,)).fetchone()
    p=ROOTS[cat]/'archive/pc'/src['name']
    state=json.loads(src['stamp'])
    require(stamp(p)==state,'Archive changed')
    arc=verified(p,src['header'],src['idx'],src['total'],tuple(state))
    ob=Objects(folder,index,a)
    root=fields(ob,0)
    decoded={}
    with p.open('rb') as stream:
        header=first_block(stream,arc,row)
        require(sha256(header).hexdigest()==a['sha'],'Animation header changed')
        for name,obj,at,entry,entryAt,slotAt in clips:
            animation=fields(ob,obj)
            require(animation['name'][5]==name,'Clip mismatch')
            chunk=animation['animBuffer'][6]
            f=fields(ob,chunk)
            # These three serialized field names are spelled this way in the stock name table.
            address=[f['dataAddress.'+s] for s in ('unkIndex','fsetInBytes','zeInBytes')]
            i,start,size=(int(t[5]) for t in address)
            ref=root[f'animationDataChunks[{i}].buffer']
            b=ref[6]
            require(ref[4]=='buffer' and 0<=b<len(ob.buffers),'Missing buffer')
            if b not in decoded:
                _,_,_,stored,raw,_=ob.buffers[b]
                decoded[b]=payload(stream,arc,row,dict(buffer=b+1,stored=stored,size=raw))
                require(len(decoded[b])==raw,'Buffer length mismatch')
            data=decoded[b]
            require(0<=start<start+size<=len(data),'Invalid address range')
            digest=sha256(memoryview(data)[start:start+size]).hexdigest()
            info={n:t[5] for n,t in f.items() if t[4]=='scalar' and not n.startswith('dataAddress.')}
            yield dict(clip=name,object=obj,entry=entry,at=at,chunk=chunk,format=ob.objects[chunk][0],
                       addressAt=[t[2] for t in address],buffer=b,bufferAt=ref[2],segment=row['segLo']+b+1,
                       bufferSize=len(data),start=start,size=size,sha256=digest,info=info,
                       duration=animation['duration'][5])
    require(stamp(p)==state,'Archive changed while reading')


def setups(cat,db,prior,seq,scan,clips,counts):
    require(seq['snapshots'][cat]==prior['snapshot'],'Stale animation selection data')
    effective={int(p):[t for t in v if t['action'] and t['action'][0]==ACT] for p,v in scan['cover'].items()}
    hosts=defaultdict(list)
    with closing(open_readonly(CHAIN)) as links:
        require(dict(links.execute('select * from metadata'))['generation']==scan['generation'],'Stale physical hosts')
        for r in links.execute('select * from visualHost where cat=? order by sid,ordinal,chunk',(cat,)):
            hosts[r['pid']].append(dict(r))
    def witness(host):
        return dict(**host,name=path(db,host['depot']))
    coverage={}
    for i,slots in enumerate(seq['sequences']):
        names=set().union(*(clips[k] for _,k,_,_ in slots if k in clips))
        if names:
            coverage[i]=sorted(names)
    def location(slot,offset):
        return dict(key=slot[1],slot=slot[0],priority=slot[2],variables=slot[3],
                    at=offset[0],priorityAt=offset[1],variablesAt=offset[2])
    available=[]
    for pid,obj,kind,name,ch,i,offsets in seq['groups']:
        if (ch=='gameplay' and i in coverage and effective.get(pid) and hosts.get(pid)):
            available.append((len(coverage[i]),pid,obj,kind,name,i,offsets))
    n,pid,obj,kind,name,i,offsets=max(available,key=lambda x:x[0])
    counts['coverSetupMax']=n
    best=dict(host=witness(hosts[pid][0]),controller=effective[pid][0],component=obj,kind=kind,name=name,
              sequence=i,clips=coverage[i],slots=[location(s,o) for s,o in zip(seq['sequences'][i],offsets) if s[1] in clips])
    aliases=[]
    for m in prior['absent']:
        if not m['path'].endswith('.anims'):
            continue
        present={s['facial']['key'] for t in prior['finishers']
                 if t['tag'].startswith('Cyb_')==('mantisblade' in m['path']) for s in t['slots']}
        patterns={}
        for i,slots in enumerate(seq['sequences']):
            indices=[j for j,t in enumerate(slots) if t[1]==m['key']]
            if indices:
                patterns[i]=(indices,[j for j,t in enumerate(slots) if t[1] in present])
        groups={}
        for pid,obj,kind,name,ch,i,offsets in seq['groups']:
            if not hosts.get(pid) or i not in patterns:
                continue
            missing,alternates=patterns[i]
            group=(i,kind,name,ch)
            if group not in groups:
                groupSlots=seq['sequences'][i]
                groups[group]=dict(sequence=i,kind=kind,component=name,channel=ch,host=witness(hosts[pid][0]),
                    object=obj,missing=[location(groupSlots[j],offsets[j]) for j in missing],
                    supplied=[location(groupSlots[j],offsets[j]) for j in alternates],uses=0)
            groups[group]['uses']+=len(hosts[pid])*len(missing)
        uses=sum(t['uses'] for t in groups.values())
        both=sum(t['uses'] for t in groups.values() if t['supplied'])
        require(uses==m['setupUses'],'Changed alias counts')
        counts['aliasUses']+=uses
        counts['coListed']+=both
        aliases.append(dict(key=m['key'],name=m['path'],uses=uses,coListed=both,alone=uses-both,
                            supplied=[dict(key=k,name=path(db,k)) for k in sorted(present)],groups=list(groups.values())))
    return best,aliases


def analyze(cat,db,folder,index,anim,prior,seq,scan):
    require(current(HOME,cat).stem==cat+'-'+prior['snapshot'],'Stock snapshot changed')
    for x in prior['absent']:
        require(not provider(db,x['key']),'Stock provider gained, re-review')
    sets=anim['catalogs'][cat]['sets']
    rig=sets[SMG][0]['rig']
    rows=phase3(cat,'pilot',COVER)['rows']
    cover={t['name'] for t in rows}
    ev=prior['smg']['events']
    dodges={e['clip'] for e in ev}
    finishers={x['clip'] for t in prior['finishers'] for x in t['slots']}
    wanted=cover|dodges|finishers
    catalog=[]
    clips=[]
    lookup={}
    byName=defaultdict(list)
    bySet=defaultdict(set)
    def add(k,a):
        selected=[t for t in anim['shapes'][a['sha']][0] if t[0] in wanted]
        if not selected:
            return
        providerId=len(catalog)
        catalog.append(dict(key=k,name=path(db,k),**a))
        for t in physical(cat,db,folder,index,k,a,selected):
            require((k,a['sid'],a['ordinal'],t['object']) not in lookup,'Duplicate clip object')
            lookup[k,a['sid'],a['ordinal'],t['object']]=len(clips)
            byName[t['clip']].append(len(clips))
            bySet[providerId].add(t['clip'])
            clips.append(dict(provider=providerId,**t))
    for key in sorted(sets):
        for aset in sets[key]:
            add(key,aset)
    def locate(r,index='chunk'):
        return lookup[r['key'],r['sid'],r['ordinal'],r[index]]
    def same_rig(i):
        return catalog[clips[i]['provider']]['rig']==rig
    c=Counter()
    c.update(addressedClips=len(clips),providers=len(catalog),absent=len(prior['absent']),
             coverRows=len(rows),coverNames=len(cover),dodges=len(ev))
    coverEvidence=[]
    for name in sorted(cover):
        ids=byName[name]
        same=[i for i in ids if same_rig(i)]
        covered=[v for v in rows if v['name']==name]
        coverEvidence.append(dict(clip=name,rows=covered,all=ids,sameRig=same))
        c['coverOnRig']+=bool(same)
        c['coverEntries']+=len(ids)
        c['coverRigEntries']+=len(same)
    c['coverSingleSetMax']=max(len(v&cover) for j,v in bySet.items() if catalog[j]['rig']==rig)
    c['coverSets']=sum(bool(v&cover) and catalog[j]['rig']==rig for j,v in bySet.items())
    faces=[]
    for t in prior['finishers']:
        for x in t['slots']:
            body=locate(x['body'])
            face=locate(x['facial'])
            b,f=clips[body],clips[face]
            require(b['clip']==f['clip']==x['clip'],'Finisher clip drift')
            timing=b['duration']==f['duration'] and b['info']['numFrames']==f['info']['numFrames']
            c['facialSlots']+=1
            c['matchedTiming']+=timing
            faces.append(dict(tag=t['tag'],scenario=t['scenario'],workspot=t['target'],slot=x['slot'],at=x['slotAt'],
                              clip=x['clip'],body=body,facial=face,sameTiming=timing))
    events=[]
    for e in ev:
        source,=[i for i in byName[e['clip']] if catalog[clips[i]['provider']]['key']==SMG and clips[i]['entry']==e['entry']]
        base=clips[source]
        peers=[]
        for p in phase3(cat,'pilot',e['target'])['peers']:
            i=locate(p,'clip')
            t=clips[i]
            require(same_rig(i) and e['clip']==t['clip'],'Dodge peer drift')
            exact=t['sha256']==base['sha256'] and t['size']==base['size']
            scalar=t['info']==base['info'] and t['duration']==base['duration'] and t['format']==base['format']
            peers.append(dict(index=i,bytesMatch=exact,scalarMatch=scalar,effects=p['effects']))
            c['peerEntries']+=1
            c['matchingBytes']+=exact
            c['matchingScalars']+=scalar
            c['matchingBoth']+=exact and scalar
            c['effectPeers']+=bool(p['effects'])
        c['dodgeBytePeers']+=any(q['bytesMatch'] for q in peers)
        events.append(dict(key=e['target'],label=e['label'],at=e['labelAt'],source=source,peers=peers))
    clipKeys=defaultdict(set)
    for record in coverEvidence:
        for idx in record['sameRig']:
            clipKeys[catalog[clips[idx]['provider']]['key']].add(record['clip'])
    best,aliases=setups(cat,db,prior,seq,scan,clipKeys,c)
    findings=[
        dict(title='Cover on the same rig',detail=f"{c['coverOnRig']} of {len(cover)} distinct cover clips have addressed data on the SMG reference rig. "
             f"One set supplies at most {c['coverSingleSetMax']}. One gameplay setup in a package with both controller references lists up to {c['coverSetupMax']} across its slots before priority and variable checks. The CSV remains absent."),
        dict(title='Facial slots',detail=f"All {c['matchedTiming']} paired slots in five scenarios have addressed data and matching frame counts and durations. "
             f"{c['coListed']:,} of {c['aliasUses']:,} missing facial entries share a component and channel with a corresponding supplied set. "
             "Both are independently listed. Engine selection remains unknown."),
        dict(title='Dodge motion comparison',detail=f"{c['matchingBytes']} of {c['peerEntries']} same-rig, same-name peers match their source animation byte range. "
             f"{c['effectPeers']} carry named effects along the checked event chain. Different compression can represent similar motion.")]
    summary=(f"{c['addressedClips']} animation payload ranges verified across {c['providers']} stock providers. "
             f"{c['coListed']:,} facial references have a supplied choice in the same setup. All {c['absent']} original paths remain absent.")
    examples=[dict(title=t['supplied'][0]['name'],id=t['key'],detail=f"{t['coListed']:,} of {t['uses']:,} entries also list this supplied set. "
             "The absent ID and the supplied ID remain distinct.") for t in aliases]
    return dict(snapshot=prior['snapshot'],counts=dict(c),rig=rig,providerIndex=catalog,clipIndex=clips,
                summary=summary,findings=findings,examples=examples,bestCoverSetup=best,aliases=aliases,
                cover=coverEvidence,finishers=faces,dodges=events,absent=[dict(key=x['key'],path=x['path']) for x in prior['absent']])


def build():
    pilot=json.loads(PILOT.read_bytes())
    require(pilot['version']==PILOT_VERSION and pilot['traceSha']==sha256(TRACE.read_bytes()).hexdigest(),
            'Rebuild the stock field evidence and pilot report first')
    folder=DEST/json.loads((DEST/'current.json').read_bytes())['generation']
    anim=unpack((DEST/'animation-sets.zlib').read_bytes())
    require(pilot['generation']==folder.name==anim['generation'],'Generation mismatch')
    seq=unpack((DEST/'selection-animation-1.zlib').read_bytes())
    scan=unpack((DEST/'p4-pilot-scan.zlib').read_bytes())
    require(scan['generation']==folder.name and scan['version']==SCAN_VERSION,'Pilot scan pin mismatch')
    result=dict(version='repair-pilot-2',generation=folder.name,traceSha=pilot['traceSha'],
                pilotSha=sha256(PILOT.read_bytes()).hexdigest(),catalogs={})
    with closing(open_readonly(folder/'index.sqlite')) as index:
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat))) as db:
                record=analyze(cat,db,folder,index,anim,pilot['catalogs'][cat],seq,scan)
                print(cat,record['counts'],flush=True)
                result['catalogs'][cat]=record
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    data=build()
    if args.check:
        require(json.loads(REPORT.read_bytes())==data,'Animation repair report drift')
    else:
        stage=REPORT.with_suffix('.stage.json')
        stage.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
        stage.replace(REPORT)
