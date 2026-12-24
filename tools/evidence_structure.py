"""Structural controls for stock 2.51 missing resource IDs. Run entirely from checked indexes."""
import argparse
from array import array
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from tools.classify_imports import CAT,PLAN,STORE,load,need

OUTPUT=PLAN/'evidence-structure.json'
INDEX=re.compile(r'\[\d+\]')


def packed(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))


@lru_cache(65536)
def normalize(path):
    return INDEX.sub('[]',path)


def family(path):
    """Keep outer indices literal. Only a change to the innermost index is a sibling."""
    i=path.rfind('[')
    if i<0:return None,None
    j=path.index(']',i)
    return path[:i+1]+path[j:],int(path[i+1:j])


def shape(fields):
    """Sorted multiset of reference properties. Include embedded or differently typed siblings."""
    return tuple(sorted(Counter((normalize(path),typ) for path,typ in fields).items()))


def choose(store,test,sample):
    # Two distinct source keys suffice to find a witness outside any one caller.
    prior=store.get(test)
    if prior is None:store[test]=[sample]
    elif len(prior)==1 and prior[0][0]!=sample[0]:prior.append(sample)


def neighbor(values,index):
    if not values:return None
    j=bisect_left(values,(index,))
    nearest=min(values[max(0,j-1):j+1],key=lambda item:(abs(item[0]-index),item))
    need(nearest[0]!=index,'Duplicate array field')
    return nearest[1]


def archive_slots(stock,needed,missing):
    """Store only numeric target IDs and the two external flags for participating files."""
    by_host={}
    by_sha=defaultdict(list)
    for sid,n,src,digest,count in stock.execute('SELECT sid,ordinal,k,sha,imports FROM inspections WHERE imports>0'):
        if digest not in needed:continue
        lane=(array('Q',[0])*count,bytearray([255])*count)
        by_host[sid,n]=lane
        by_sha[digest].append((src,sid,n,*lane))
    suffix={}
    for sid,n,pos,dst,flag,path in stock.execute(
         "SELECT sid,ordinal,pos,dst,json_extract(guard,'$[1]'),json_extract(guard,'$[0]') "
         "FROM edges NOT INDEXED WHERE label='h'"):
        lane=by_host.get((sid,n))
        if lane is None:continue
        ids,flags=lane
        need(flags[pos]==255 and flag in (0,4,8),'Invalid header lane')
        flags[pos]=flag
        if flag==8:continue
        num=int(dst[6:])
        ids[pos]=num
        if num not in suffix:suffix[num]=path.rsplit('.',1)[-1].lower()
    need(all(255 not in flags for ids,flags in by_host.values()),'Incomplete header lane')
    need(all(suffix[int(k[6:])]==v['kind'] for k,v in missing.items()),'Missing path suffix changed')
    return by_sha,suffix


def archive_controls(stock,idx,folder,fresh,explicit):
    gaps={r['key']:r for r in fresh['missing']}
    need(gaps.keys()==explicit['byID'].keys(),'Different missing key set')
    missing={int(key[6:]):key for key in gaps}
    roles={(r['root'],r['type'],r['field'],r['flag']):r['index'] for r in explicit['roles']}
    roots={r[0] for r in roles}
    targets=defaultdict(dict)
    wanted=set()
    for key,entry in explicit['byID'].items():
        for j,(owner,sid,n,pos,at,flag,bindings) in enumerate(entry['slots']):
            for i,(chunk,cls,path,byte,role) in enumerate(bindings):
                targets[sid,n][pos,chunk,path,byte]=(key,j,i,role,cls)
                wanted.add((role,cls,gaps[key]['kind']))
    blocks=[row for row in idx.execute(
        'SELECT sha,root,shard,refs,meta,length FROM records WHERE bindings>0 ORDER BY shard,refs') if row[1] in roots]
    hosts,suffix=archive_slots(stock,{b[0] for b in blocks},gaps)
    print('Structural control files',sum(map(len,hosts.values())),flush=True)
    # Process missing callers first so the cross-file pass stores only relevant layouts.
    blocks=[b for b in blocks if b[0] in hosts]
    blocks.sort(key=lambda b:not any((h[1],h[2]) in targets for h in hosts[b[0]]))
    with_gaps=set(targets)
    requests=defaultdict(list)
    supplied=Counter()
    shapes=set()
    broad={}
    peers={}
    layouts={}
    coordinates={}
    with ExitStack() as pool:
        files={}
        for sha,root,shard,begin,meta,length in blocks:
            if shard not in files:files[shard]=pool.enter_context((folder/(str(shard)+'.bin')).open('rb'))
            f=files[shard]
            f.seek(begin)
            refs=json.loads(zlib.decompress(f.read(meta-begin)))
            objects=None
            for owner,sid,n,ids,flags in sorted(hosts.pop(sha),key=lambda h:h[1:3]):
                pending=targets.pop((sid,n),{})
                chunks=defaultdict(list)
                selected=[]
                for pos,chunk,path,byte,typ in refs:
                    chunks[chunk].append((path,typ))
                    role=roles.get((root,typ,normalize(path),flags[pos]))
                    if role is None:continue
                    selected.append((pos,chunk,path,byte,role))
                if not selected:
                    need(not pending,'No matching root roles')
                    continue
                if objects is None:
                    objects=json.loads(zlib.decompress(f.read(length)))[0]
                profiles={}
                local={}
                lists=defaultdict(list)
                absent=defaultdict(list)
                queries=[]
                for pos,chunk,path,byte,role in selected:
                    num=ids[pos]
                    cls=objects[chunk][0]
                    group=(role,cls,suffix[num])
                    gap=missing.get(num)
                    if not gap:
                        supplied[role]+=1
                        witness=(owner,sid,n,pos,chunk,path,byte,num)
                        choose(broad,role,witness)
                        if group not in wanted:continue
                    if chunk not in profiles:profiles[chunk]=shape(chunks[chunk])
                    profile=profiles[chunk]
                    layout=(group,profile)
                    if (sid,n) in with_gaps:
                        parent,slot=family(path)
                        address=(chunk,group,parent) if parent is not None else None
                    if gap:
                        key,j,i,expected,expected_cls=pending.pop((pos,chunk,path,byte))
                        need((gap,role,cls,owner)==(key,expected,expected_cls,explicit['byID'][key]['slots'][j][0]),
                             'Typed missing context changed')
                        shapes.add(layout)
                        queries.append((key,j,i,owner,layout,path,address,slot))
                        if address:absent[address].append((slot,gap))
                    else:
                        choose(peers,group,witness)
                        if layout in shapes or (sid,n) in with_gaps:
                            choose(layouts,layout,witness)
                            choose(coordinates,(layout,path),witness)
                        if (sid,n) in with_gaps:
                            local.setdefault(group,witness)
                            if address:lists[address].append((slot,witness))
                need(not pending,'Missing binding absent from typed context')
                for values in lists.values():values.sort()
                for key,j,i,src,layout,path,address,slot in queries:
                    linked=lists.get(address)
                    sibling=neighbor(linked,slot)
                    others=absent.get(address,())
                    co=next((k for _,k in others if k!=key),None)
                    requests[key].append((j,i,src,layout,path,sibling,local.get(layout[0]),co))
    need(not targets and not hosts and requests.keys()==gaps.keys(),'Incomplete typed survey')
    need(all(supplied[r['index']]==r['suppliedFields'] for r in explicit['roles']),'Role control census drift')
    return summarize(requests,explicit,broad,peers,layouts,coordinates)


def archive_summary(state,n,counts):
    desc={'array':'a supplied sibling in the same array','file':'a supplied peer in the same file',
          'position':'another caller with the same reference layout and field position',
          'layout':'another caller with the same reference layout',
          'role':'a supplied peer with the same field role, object class and suffix',
          'broad':'a broader field comparison in another caller'}
    if state=='none':
        return 'No supplied field matched the full role across '+str(n)+(' binding.' if n==1 else ' bindings.')
    hits=counts[state]
    subject='The binding' if n==1 else f"{hits:,} of {n:,} bindings"
    return subject+(' has ' if hits==1 else ' have ')+desc[state]+'.'


def summarize(requests,explicit,broad,peers,layouts,coordinates):
    names=['array','file','position','layout','role','broad','none']
    controls={}
    by_id={}
    totals=Counter()
    for key,tests in sorted(requests.items()):
        counts=Counter()
        best=None
        for j,i,src,layout,path,sibling,local,co in sorted(tests,key=lambda t:t[:2]):
            group,profile=layout
            def other(bucket,match, src=src):
                return next((w for w in bucket.get(match,()) if w[0]!=src),None)
            found=[sibling,local,other(coordinates,(layout,path)),other(layouts,layout),
                   other(peers,group),other(broad,group[0]),None]
            for label,value in zip(names,found):
                if value:counts[label]+=1
            if co:counts['coMissing']+=1
            rank=next((n for n,w in enumerate(found) if w),6)
            order=(rank,not bool(co),j,i)
            if best is None or order<best[0]:
                best=(order,found[rank],co,group[0],profile)
        (rank,_,j,i),control,co,role,profile=best
        a=len(tests)
        state=names[rank]
        coarse=explicit['byID'][key]['controls']
        need(counts['array']<=counts['file']<=coarse and
             counts['position']<=counts['layout']<=counts['role']<=counts['broad'],'Impossible peer coverage')
        text=archive_summary(state,a,counts)
        row=dict(state=state,summary=text,fields=a,broadFile=coarse,coverage=dict(counts),
                 example=[j,i,role,sum(n for _,n in profile)])
        if co:row['otherMissing']=co
        if control:
            row['control']=controls.setdefault(control,len(controls))
        by_id[key]=row
        totals.update(counts)
        totals['broadFile']+=coarse
        totals['fields']+=a
    need(totals['fields']==66884 and totals['broadFile']==35287,'Different comparison coverage')
    return by_id,dict(totals),[[*w[:-1],'depot:'+str(w[-1])] for w in controls]



def placements(snapshot,rows,providers,nodes,tails,world):
    from tools.resolve_world import raw_rows,cooked
    def receipt(name):
        result=json.loads((ROOT/'artifacts'/(name+'.json')).read_bytes())['catalogs'][CAT]
        need(result['snapshot']==snapshot,'Wrong world receipt')
        return result
    for db,table in ((nodes,'info'),(tails,'catalogs')):
        need(db.execute('SELECT snapshot FROM '+table+' WHERE catalog=?',(CAT,)).fetchone()[0]==snapshot,
             'Wrong sector index')
    places=receipt('world-resolution')
    quest=receipt('quest-identities')
    by_host=defaultdict(Counter)
    for r in places['rows']:
        if r['kind']=='placement':
            for loc in r['locations']:
                by_host[loc['owner']][r['key']]+=loc['count']
    out={}
    for host,expected in sorted(by_host.items()):
        src=places['owners'][host]
        typed={}
        exact={}
        targets=[]
        for i,chunk,typ,record in raw_rows(nodes,CAT,src['sid'],src['ordinal']):
            key='depot:'+str(record[23])
            if key in expected:targets.append((key,i,chunk,typ))
            elif key in providers:
                typed.setdefault(typ,[key,i,chunk])
                exact.setdefault((typ,chunk),[key,i,chunk])
        need(Counter(t[0] for t in targets)==expected,'Source placement mismatch')
        for key,i,chunk,typ in targets:
            entry=out.setdefault(key,dict(kind=rows[key]['kind'],uses=0,sameType=0,sameChunk=0))
            entry['uses']+=1
            peer=exact.get((typ,chunk))
            entry['sameChunk']+=int(bool(peer))
            peer=peer or typed.get(typ)
            if peer:
                entry['sameType']+=1
                entry.setdefault('peer',[host,i,chunk,typ,*peer])
    groups={}
    contexts=[]
    for r in quest['rows']:
        key=r['key']
        for a in r['placements']:
            owner=quest['hosts'][a['host']]['owners'][str(a['chunk'])]
            fields=[(u['field'],u['target']) for u in owner.get('imports',[])]
            if a.get('cooked'):fields.append((a['role'],a['cooked']))
            if not fields or any(t not in providers for _,t in fields):continue
            layout=(owner['type'],tuple(sorted(fields)))
            item=(key,a['host'],a['index'])
            choose(groups,layout,item)
            contexts.append((item,layout))
    for (key,host,i),layout in contexts:
        peer=next((p for p in groups[layout] if p[0]!=key),None)
        if peer:
            out[key]['shared']=out[key].get('shared',0)+1
            out[key].setdefault('companion',[host,i,*peer,*layout])
    for key,e in out.items():
        n=e['uses']
        need(n==rows[key]['uses'],'Wrong origin multiplicity')
        if e['kind']=='inplace':
            sibling=rows[key]['sibling']['key']
            need(sibling in providers,'Missing base sibling')
            subject='One placement uses' if n==1 else f"{n} placements use"
            e.update(state='sector',sibling=sibling,summary=subject+" the EP1 ID. The base sector has a different key.")
        elif e.get('shared'):
            e.update(state='companions',summary=f"Another missing origin shares the node type and supplied asset links on {e['shared']}/{n} placement records.")
        else:
            e.update(state='origin',summary=f"The sector contains a same-type supplied source ID for {e['sameType']}/{n} placement records.")
    slots=defaultdict(dict)
    for r in world['meshes']:
        for a in r['slots']:
            slots[a['sid'],a['ordinal']][a['index']]=(r['key'],a['chunk'],a['offset'],a['role'])
    for (sid,n),want in sorted(slots.items()):
        local={}
        looks={}
        queries=[]
        for chunk,element,key,i,at,role,look in cooked(tails,CAT,sid,n):
            if i in want:
                need(want.pop(i)==(key,chunk,at,role),'Different mesh slot')
                queries.append((key,i,chunk,role,look))
            elif key in providers:
                local.setdefault((chunk,role),[key,i,at])
                if look not in ('0',None):looks.setdefault((chunk,role,look),[key,i,at])
        need(not want,'Missing mesh slots')
        for key,i,chunk,role,look in queries:
            e=out.setdefault(key,dict(kind='mesh',uses=0,sameChunk=0,sameLook=0))
            e['uses']+=1
            peer=looks.get((chunk,role,look))
            if peer:e['sameLook']+=1
            peer=peer or local.get((chunk,role))
            if peer:
                e['sameChunk']+=1
                if 'peer' not in e or (e['sameLook']==1 and (chunk,role,look) in looks):
                    e['peer']=[sid,n,i,chunk,role,look,*peer]
    for key,e in out.items():
        if e['kind']!='mesh':continue
        need(e['uses']==rows[key]['uses'],'Cooked slot total')
        e.update(state='mesh',summary=f"A supplied mesh shares the chunk and role in {e['sameChunk']}/{e['uses']} cooked slots. The appearance hash also matches in {e['sameLook']}.")
    drone=world['drone']
    body=drone['bodies'][0]
    key=body['source']
    gates={'walk_down_startup','walk_down_recover'}
    hits=sum(any(x['body']==body['index'] and gates<=x['properties'].keys() for x in node['observed'])
             for node in drone['compiled'])
    need(hits==len(drone['compiled'])==133 and rows[key]['body']==body and body['compiled'] in providers and
         rows[key]['compiledSet']['key']==body['compiled'],'Different drone gate coverage')
    out[key]=dict(kind='animation',state='gates',body=body,gates=sorted(gates),hits=hits,
                  summary=f"All {hits} compiled drone jumps contain both gates for body zero. This comparison covers the jump context only.")
    return out


def materials(fresh,rows,providers,db,study):
    meta=dict(db.execute('SELECT key,value FROM metadata'))
    need((meta[CAT],meta['generation'])==(fresh['snapshot'],fresh['generation']),'Wrong materials')
    by_file=defaultdict(list)
    for u in study['uses']:by_file[u['bid']].append(u)
    out={}
    for bid,uses in sorted(by_file.items()):
        names=defaultdict(list)
        for owner,name in db.execute('SELECT owner,name FROM atom WHERE bid=?',(bid,)):
            names[owner].append(('value',name))
        bases={}
        for owner,field,target,at,embedded in db.execute(
                'SELECT owner,field,target,at,embedded FROM flow WHERE bid=? ORDER BY owner,at',(bid,)):
            if field=='baseMaterial' and embedded is None:bases[owner,at]=target
            elif field!='baseMaterial':names[owner].append(('link',field))
        shape={o:tuple(sorted(xs)) for o,xs in names.items()}
        local={}
        matches={}
        for (o,at),key in bases.items():
            if key not in providers:continue
            local.setdefault(o<0,[key,o,at])
            if o in shape:matches.setdefault((o<0,shape[o]),[key,o,at])
        for u in uses:
            key,o,at=u['parent'],u['owner'],u['at']
            need(bases[o,at]==key,'Parent changed')
            e=out.setdefault(key,dict(kind='parent',uses=0,sameStorage=0,sameNames=0))
            e['uses']+=1
            peer=matches.get((o<0,shape.get(o)))
            if peer:e['sameNames']+=1
            if peer or (o<0) in local:
                e['sameStorage']+=1
                if 'peer' not in e or (peer and e['sameNames']==1):
                    e['peer']=[u['source'],bid,o,at,*(peer or local[o<0]),len(shape.get(o,()))]
    for key,e in out.items():
        need(e['uses']==rows[key]['uses'],'Parent multiplicity')
        e.update(state='parent',summary=f"A child with a supplied parent shares the file and storage kind in {e['sameStorage']}/{e['uses']} cases. Override names agree in {e['sameNames']}.")
    return out



def gameplay(rows,providers,db,editions):
    flats={}
    groups={}
    for edition,stamp in editions.items():
        s,sha=db.execute('SELECT s,sha FROM source WHERE cat=? AND edition=?',(CAT,edition)).fetchone()
        need(sha==stamp['sha256'],'Changed cache')
        for flat,i,key,src,field,at,kind in db.execute("""
            SELECT a.k,a.idx,a.dst,d.src,d.field,d.at,o.kind FROM asset a
            JOIN directory d ON d.s=a.s AND d.k=a.k LEFT JOIN owner o ON o.s=a.s AND o.k=d.src
            WHERE a.s=? ORDER BY a.k,a.idx""",(s,)):
            group=(edition,kind,field,i is not None)
            flats[edition,str(flat),i]=(key,src,group,at)
            if src and kind and field and key in providers:
                choose(groups,group,(str(src),str(flat),i,key,at))
    out={}
    for key,r in rows.items():
        if r['kind']!='cache':continue
        e=out[key]=dict(kind='cache',uses=0,role=0,otherEdition=0)
        for ed,values in r['editions'].items():
            for f in values['fields']:
                flat,i=f['flat'],f['index']
                target,src,group,at=flats[ed,flat,i]
                need(key==target and at==f['at'],'Different cache resource')
                e['uses']+=1
                peer=next((a for a in groups.get(group,()) if a[0]!=str(src)),None)
                if peer:
                    e['role']+=1
                    e.setdefault('peer',[ed,flat,i,str(src),group[1],group[2],*peer])
                other='ep1' if ed=='base' else 'base'
                match=flats.get((other,flat,i))
                if match and match[0] in providers:
                    e['otherEdition']+=1
                    e.setdefault('alternate',[ed,flat,i,other,match[0],match[3]])
        e.update(state='cache',summary=f"Another record of the same kind uses a supplied ID in the same field in {e['role']}/{e['uses']} cases. The other edition supplies a value at the same flat and index in {e['otherEdition']}.")
    return out


def packages(snapshot,donor,db):
    study={r['key']:r for r in donor['rows']}
    keys=[int(k[6:])-2**63 for k in study]
    hosts=defaultdict(dict)
    for sid,n,host,snap,pid,chunk,target,uses in db.execute("""
        SELECT o.sid,o.ordinal,o.k,o.snapshot,p.id,p.chunk,u.target,u.occurrences FROM packages p
        JOIN uses u ON p.id=u.package JOIN owners o INDEXED BY owner_result ON o.result=p.result
        WHERE o.catalog=? AND u.target IN ("""+','.join('?' for _ in keys)+') ORDER BY o.sid,o.ordinal,p.chunk,p.id,u.target',
        (CAT,*keys)):
        need(snap==snapshot,'Package snapshot mismatch')
        hosts[host,sid,n,chunk,pid]['depot:'+str(target+2**63)]=uses
    out={}
    for key,r in study.items():
        suffix=r['path'].split('.')[-1]
        family={k for k,v in study.items() if k!=key and v['path'].endswith('.'+suffix)}
        e=out[key]=dict(kind='package',uses=0,packages=0,worldFields=r['worldFields'],together=0)
        overlap=Counter()
        for host,fields in hosts.items():
            if key not in fields:continue
            e['uses']+=fields[key]
            e['packages']+=1
            overlap.update(k for k in fields if k!=key)
            group=family or (study.keys()-{key})
            if family and family<=fields.keys():
                e['together']+=1
                e.setdefault('example',list(host))
            if not family and group.intersection(fields):
                e['together']+=1
                e.setdefault('example',list(host))
        e['overlap']=dict(overlap)
        need(e['uses']==r['indexedFields'] and e['uses']+e['worldFields']==r['compiledFields'],'Package totals changed')
        label={'anims':'both missing facial sets','effect':'all nine missing effects','csv':'another missing donor ID'}
        e.update(state='package',summary=f"{e['together']:,} of {e['packages']:,} indexed packages containing this ID also contain {label[suffix]}.")
    return out



COLUMNS={
    'example':['importSlotIndex','bindingIndex','roleIndex','objectReferenceCount'],
    'control':['source','archive','ordinal','import','object','field','byte','target'],
    'origin.peer':['host','placement','chunk','type','target','peerPlacement','peerChunk'],
    'inplace.peer':['host','placement','chunk','type','target','peerPlacement','peerChunk'],
    'origin.companion':['host','placement','otherOrigin','otherHost','otherPlacement','type','links'],
    'mesh.peer':['archive','ordinal','slot','chunk','role','appearance','target','peerSlot','peerOffset'],
    'parent.peer':['source','file','child','at','target','peer','peerAt','childNameCount'],
    'cache.peer':['edition','flat','index','record','kind','field','peerRecord','peerFlat','peerIndex','target','peerAt'],
    'cache.alternate':['edition','flat','index','otherEdition','target','otherAt'],
    'package.example':['source','archive','ordinal','chunk','package']
}

DEFINITIONS={
    'array':'Same object and literal property except for the innermost array index. The witness is the nearest supplied sibling.',
    'file':'Same physical file, role, concrete class and target suffix.',
    'position':'Another source ID matches the reference layout and literal field path including array indices.',
    'layout':'Another source ID matches role, class, suffix and the multiset of normalized reference paths and types on the object.',
    'role':'Another source ID matches import role, concrete class and target suffix.',
    'broad':'Another source ID matches root, reference type, normalized field and import flag. Class and suffix may differ.',
    'broadFile':'The broad test in the same file.',
    'none':'No supplied peer in the strict file or broad other-source tests.',
    'coMissing':'The same array contains another missing target ID.',
    'companions':'Another missing placement origin with the same node type and nonempty supplied links.',
    'origin':'Same-sector comparison on placement source ID and node type.',
    'sector':'In-place placement compared with its supplied base sibling.',
    'mesh':'Same sector, chunk and cooked role. Appearance requires a matching nonzero hash.',
    'gates':'Authored and compiled drone body-zero gate comparison.',
    'parent':'Same file and child storage kind. Names compare nonempty property and link multisets.',
    'cache':'Another record in the same edition with the same owner kind, field and scalar or array form.',
    'package':'Co-occurrence in indexed packages only. World package fields are counted separately.'
}


def publish(check=False):
    fresh=load('fresh-imports')
    snap=fresh['snapshot']
    gen=fresh['generation']
    folder=STORE/gen
    source=current(HOME,CAT)
    need(fresh['catalog']==CAT and source.stem==CAT+'-'+snap and
         json.loads((STORE/'current.json').read_bytes())['generation']==gen,'Wrong stock snapshot')
    digests={}
    def pinned(name):
        path=PLAN/(name+'.json')
        data=path.read_bytes()
        digests[name]=sha256(data).hexdigest()
        obj=json.loads(data)
        v=obj['catalogs'][CAT] if 'catalogs' in obj else obj
        need(obj.get('catalog',CAT)==CAT and v['snapshot']==snap and
             (name=='fresh-donor' or obj['generation']==gen),'Different '+name+' input')
        return v
    explicit=pinned('classify-imports')
    with ExitStack() as stack:
        def connect(path):
            return stack.enter_context(closing(open_readonly(path)))
        def db(name):
            return connect(STORE/(name+'.sqlite'))
        stock=connect(source)
        by_id,coverage,controls=archive_controls(stock,connect(folder/'index.sqlite'),folder,fresh,explicit)
        providers={r[0] for r in stock.execute('SELECT k FROM providers')}
        need(len(providers)==fresh['counts']['providers'] and all(w[-1] in providers for w in controls),
             'Invalid control provider')
        base=pinned('classify-physical')['byID']
        physical=placements(snap,base,providers,db('nodes'),db('tails'),pinned('close-world'))
        physical.update(materials(fresh,base,providers,db('materials'),pinned('trace-materials')))
        physical.update(gameplay(base,providers,db('p4-records'),pinned('fresh-records')['editions']))
        need(physical.keys()==base.keys(),'Incomplete non-package cases')
        physical.update(packages(snap,pinned('fresh-donor'),db('packages')))
    expected={r['key']:r['external'] for r in fresh['physical']}
    need(physical.keys()==expected.keys() and all((k in by_id)==v for k,v in expected.items()),'Physical union drift')
    common=len(by_id.keys() & physical.keys())
    n=len(by_id)
    for k,r in physical.items():
        by_id.setdefault(k,dict(state=r['state'],summary=r['summary']))['physical']=r
    need(not providers.intersection(by_id) and (len(by_id),n,len(physical),common)==(27530,26185,1412,67),'Union drift')
    counts=dict(ids=len(by_id),imports=n,physical=len(physical),overlap=common,physicalOnly=len(physical)-common,
                controls=len(controls),coverage=coverage,states=dict(Counter(r['state'] for r in by_id.values())),
                physicalStates=dict(Counter(r['state'] for r in physical.values())))
    digests['fresh-imports']=sha256((PLAN/'fresh-imports.json').read_bytes()).hexdigest()
    doc=dict(schema='evidence-structure-1',catalog=CAT,snapshot=snap,generation=gen,counts=counts,
             limits='Structural comparisons only. Coverage counts overlap. A peer is another value, with no proof of selection, loading or fallback.',
             columns=COLUMNS,definitions=DEFINITIONS,inputs=digests,controls=controls,byID=dict(sorted(by_id.items())))
    data=(packed(doc)+'\n').encode('utf-8')
    if check:need(data==OUTPUT.read_bytes(),'Structural evidence changed')
    else:OUTPUT.write_bytes(data)
    print('Verified' if check else 'Built',len(data),'bytes',packed(counts))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    publish(check=parser.parse_args().check)

