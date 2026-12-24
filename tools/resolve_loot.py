"""Cross-check loot appendix IDs and template fields against physical sector placements."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import argparse,json,re,struct,sys,zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.repair_scripts import ROOTS,RECORDS,DEST,HOME,current,open_readonly,pins,identifier,check
from tools.index_packages import verified,stamp,payload,first_block
from tools.resolve_world import raw_rows
from edgedb.sector_nodes import node_ref_hash
from edgedb.structures import Objects
from edgedb.packages import read_package

REPORT=ROOT/'planning/resolve-loot.json'


def decode_id(version,raw):
    if version==4:
        check(len(raw)==8,'Numeric TweakDBID width mismatch')
        k=int.from_bytes(raw,'little')
        check(0<k<1<<40,'Unknown numeric TweakDBID layout')
        return str(k),None
    check(version in (2,3) and len(raw)>=3 and int.from_bytes(raw[:2],'little')==len(raw)-2,'Legacy TweakDBID length mismatch')
    spelling=raw[2:].decode()
    return str(identifier(spelling)),spelling


def instance_data(cat,stock,sid,ordinal,sha,ob,inst):
    child=inst[6]
    check(ob.objects[child][0]=='entEntityInstanceData','Unexpected placed entity data')
    buffer,=[f for f in ob.fields(child) if f[0]=='buffer']
    b=buffer[6]
    check(buffer[4]=='buffer' and 0<=b<len(ob.buffers),'Bad instance buffer')
    _,_,_,stored,size,_=ob.buffers[b]
    info=stock.execute('select * from sources where id=?',(sid,)).fetchone()
    p=ROOTS[cat]/'archive/pc'/info['name']
    state=json.loads(info['stamp'])
    check(stamp(p)==state,'Changed stock source')
    arc=verified(p,info['header'],info['idx'],info['total'],tuple(state))
    row=stock.execute('select * from providers where sid=? and ordinal=?',(sid,ordinal)).fetchone()
    with p.open('rb') as stream:
        check(sha256(first_block(stream,arc,row)).hexdigest()==sha,'Changed sector header')
        data=payload(stream,arc,row,dict(buffer=b+1,stored=stored,size=size))
    check(stamp(p)==state,'Source changed during read')
    pack=read_package(data)
    version=pack['version']
    observed=[]
    for obj,field,kind,at,width in pack['descriptors']:
        if kind not in ('TweakDBID','array:TweakDBID'):
            continue
        if kind=='array:TweakDBID':
            n=struct.unpack_from('<I',data,at)[0]
            check(version==4 and 4+8*n==width,'Unexpected placed TweakDBID array')
            spans=[(at+4+8*i,8,i) for i in range(n)]
        else:
            spans=[(at,width,None)]
        for pos,w,i in spans:
            k,name=decode_id(version,data[pos:pos+w])
            observed.append(dict(oid=obj,owner=pack['objects'][obj]['type'],field=field,kind=kind,
                                 at=pos,width=w,index=i,id=k,literal=name))
    return dict(handleAt=inst[2],child=child,buffer=b,bufferAt=buffer[2],sha=sha256(data).hexdigest(),
                bytes=len(data),version=version,values=observed)


def context(cat,stock,nodes,folder,idx,archive,templates):
    tagset={u['node'] for entries in archive.values() for u in entries}
    candidates=defaultdict(dict)
    for k,t in templates.items():
        for loc in t['locations']:
            for sid,ordinal,pos in stock.execute("select sid,ordinal,pos from edges where label='h' and dst=? order by sid,ordinal,pos",
                                                    (loc['provider'],)):
                candidates[sid,ordinal][pos]=(k,loc['provider'])
    links=defaultdict(list)
    entity=defaultdict(list)
    physical=[]
    # Exact string keys in the serialized node reference table narrow the placement scan.
    pattern=re.compile(rb'"(?:'+b'|'.join(n.encode() for n in sorted(tagset))+rb')":')
    for sid,ordinal,key,sha,blob in nodes.execute("""select sid,ordinal,k,sha,metadata from sectors join details using(result)
            where catalog=? order by sid,ordinal""",(cat,)):
        imports=candidates.get((sid,ordinal),{})
        meta=zlib.decompress(blob)
        if not imports and not pattern.search(meta):
            continue
        refs=json.loads(meta)['nodeRefs']
        ob=Objects(folder,idx,dict(sha=sha))
        cache={}
        for i,chunk,kind,row in raw_rows(nodes,cat,sid,ordinal):
            node=str(row[21])
            if node not in tagset and (not imports or kind!='worldEntityNode'):
                continue
            if chunk not in cache:
                cache[chunk]={t[0]:t for t in ob.fields(chunk)}
            fields=cache[chunk]
            template=fields.get('entityTemplate')
            pos=template[6] if template and template[4]=='import' else None
            direct=imports.get(pos)
            if node not in tagset and not direct:
                continue
            names=refs.get(node,[])
            check(all(node_ref_hash(t[2])==node for t in names),'Bad sector reference hash')
            target=None
            if pos is not None:
                target,=stock.execute("select dst from edges where sid=? and ordinal=? and src=? and label='h' and pos=?",
                                      (sid,ordinal,key,pos)).fetchone()
            def field(f, fields=fields):
                return fields[f][5] if f in fields else None
            record=dict(sid=sid,ordinal=ordinal,sector=key,header=sha,index=i,placementAt=i*144,chunk=chunk,
                        kind=kind,node=node,xyz=list(row[:3]),references=[dict(index=v,at=a,name=n) for v,a,n in names],
                        debug=field('debugName'),appearance=field('appearanceName'),template=target,
                        templateAt=template[2] if pos is not None else None,importSlot=pos,
                        templatePaths=[n for n, in stock.execute("select distinct name from names where k=? order by name",(target,))])
            if 'instanceData' in fields:
                record['instance']=instance_data(cat,stock,sid,ordinal,sha,ob,fields['instanceData'])
            if node in tagset:
                links[sid,node].append(len(physical))
            if direct:
                check(direct[1]==target,'Template import drift')
                entity[direct[0]].append(len(physical))
            physical.append(record)
    return physical,links,entity


def analyze(cat,nodes,rec,idx,folder,prior,full):
    ep=prior['editions']['ep1']
    archive={v['id']:full['archiveUses'][v['id']] for v in ep['archive'] if not v['proposals']}
    templates={v['id']:v for v in full['compiled'] if not v['spelling']}
    with closing(open_readonly(current(HOME,cat))) as stock:
        placements,links,entity=context(cat,stock,nodes,folder,idx,archive,templates)
    world=[]
    for k,uses in archive.items():
        rows=[dict(**u,placements=links[u['sid'],u['node']]) for u in uses]
        world.append(dict(id=k,uses=rows))
    values={t['id'] for r in placements for t in r.get('instance',{}).get('values',[])}
    itemEntries=[]
    for key,t in templates.items():
        items=[]
        for i in entity[key]:
            slot,=[v for v in placements[i]['instance']['values'] if v['owner']=='gameLootSlotSingleItem' and v['field']=='itemTDBID']
            items.append(dict(index=i,id=slot['id'],same=slot['id']==key))
        itemEntries.append(dict(id=key,locations=t['locations'],placements=items))
    editions={}
    for s,ed,file,digest in rec.execute('select s,edition,file,sha from source where cat=? order by s',(cat,)):
        check(sha256((ROOTS[cat]/'r6/cache'/file).read_bytes()).hexdigest()==digest==prior['editions'][ed]['sha'],'Changed cache')
        allIds={}
        for k in sorted(values|set(archive)|set(templates)):
            row=rec.execute('select name,kind,at from owner where s=? and k=?',(s,int(k))).fetchone()
            allIds[k]=dict(row) if row else None
        for p in placements:
            for v in p.get('instance',{}).get('values',[]):
                if v['literal'] and allIds[v['id']]:
                    check(v['literal']==allIds[v['id']]['name'],'Legacy spelling disagreement')
        c=dict(worldIds=len(archive),worldUses=sum(len(v) for v in archive.values()),
               worldLinks=sum(bool(u['placements']) for item in world for u in item['uses']),
               worldMatched=sum(all(u['placements'] for u in t['uses']) for t in world),
               worldPlacements=sum(map(len,links.values())),placements=len(placements),
               compiledIds=len(templates),compiledWithPlacements=sum(bool(v) for v in entity.values()),
               compiledPlacements=sum(map(len,entity.values())),
               placedIds=len({v['id'] for t in itemEntries for v in t['placements']}),
               placedRecords=sum(bool(allIds[v['id']]) for t in itemEntries for v in t['placements']),
               sameAsTemplate=sum(v['same'] for t in itemEntries for v in t['placements']),
               legacy=sum(v['literal'] is not None for p in placements for v in p.get('instance',{}).get('values',[])),
               missingOriginals=sum(allIds[k] is None for k in set(archive)|set(templates)))
        editions[ed]=dict(sha=digest,counts=c,records=allIds)
        print(cat,ed,c,flush=True)
    # Keep the placed values separate from the original unnamed keys even when they share a node.
    known={q['id']: [t['name'] for t in q['names']] for q in full['editions']['ep1']['archive']}
    known.update({q['id']:list(q['proposals']) for q in ep['archive'] if q['proposals']})
    proposals=[]
    for i,p in enumerate(placements):
        for v in p.get('instance',{}).get('values',[]):
            if v['field']!='lootTables':
                continue
            matches=known.get(v['id'],[])
            if p.get('debug')=='{cyberware_upgrade_shards}':
                words=p['debug'].strip('{}').split('_')
                for suffix in ('Reward','RewardTable','Table','LootTable','Loot'):
                    name='LootTables.'+''.join(w.title() for w in words)+suffix
                    if str(identifier(name))==v['id']:
                        matches=[name]
                        proposals.append(dict(id=v['id'],name=name,placement=i,at=v['at'],debug=p['debug']))
            check(all(str(identifier(x))==v['id'] for x in matches),'Placed candidate mismatch')
            v['candidateNames']=matches
    for key,value in editions.items():
        c=value['counts']
        c.update(instanceProposals=len(proposals),
                 sharedTableUses=sum(any(t['field']=='lootTables' and t['id']==row['id']
                  for i in u['placements'] for t in placements[i].get('instance',{}).get('values',[]))
                  for row in world for u in row['uses']))
        check(c['worldUses']==c['worldLinks'] and c['placedRecords']==c['compiledPlacements'] and
              c['missingOriginals']==len(archive)+len(templates),'Changed placement coverage')
    c=editions['ep1']['counts']
    examples=[]
    for item in itemEntries:
        for t in item['placements']:
            p=placements[t['index']]
            record=editions['ep1']['records'][t['id']]
            if not any(t['id']==a['item'] for a in examples):
                examples.append(dict(title=record['name'],item=t['id'],id=item['id'],
                    detail=f"{p['debug']} in archive {p['sid']}, sector ordinal {p['ordinal']}, chunk {p['chunk']}. "
                    "The instance item differs from the template key."))
    summary=(f"All {c['worldUses']} remaining archive uses link to {c['worldPlacements']} physical sector placements. "
             f"{c['compiledPlacements']} placed entities carry {c['placedIds']} distinct item IDs with stock definitions. "
             "The original 20 names remain open.")
    findings=[
        dict(title='Exact node and provider',detail="The join uses the same stock catalog, physical archive and unsigned node ID. "
             "One original table key repeats on a consumable kit in STS EP1 04. A node can carry several unrelated IDs."),
        dict(title='Text and numeric item fields',detail=f"{c['legacy']} older instance fields store complete item spellings. "
             "The others store numeric IDs. Both encodings link to stock records in each edition."),
        dict(title='Separate shard reward',detail="The Q305 bunker node labelled cyberware_upgrade_shards has a placed table key "
             "that matches LootTables.CyberwareUpgradeShardsReward. That ID differs from the original archive key and lacks a definition."),
        dict(title='Limits',detail="No direct placed item was established on the missing jacket or Fingers gun templates. "
             "The stored item IDs on the other four cases establish placement data only. Runtime delivery remains unknown.")]
    return dict(snapshot=prior['snapshot'],counts=c,editions=editions,findings=findings,summary=summary,examples=examples,
                placements=placements,world=world,compiled=itemEntries,proposals=proposals)


def build():
    meta=pins()
    earlier=[json.loads((ROOT/'planning'/name).read_bytes()) for name in ('close-loot.json','repair-records.json')]
    report=dict(version='resolve-loot-1',generation=meta['generation'],catalogs={})
    folder=DEST/meta['generation']
    with closing(open_readonly(DEST/'nodes.sqlite')) as nodes,closing(open_readonly(RECORDS)) as rec,closing(open_readonly(folder/'index.sqlite')) as idx:
        for cat in ROOTS:
            check(all(r['generation']==folder.name and r['catalogs'][cat]['snapshot']==meta[cat] for r in earlier),'Source mismatch')
            check(nodes.execute('select snapshot from info where catalog=?',(cat,)).fetchone()[0]==meta[cat],'Stale node cache')
            result=analyze(cat,nodes,rec,idx,folder,*(r['catalogs'][cat] for r in earlier))
            report['catalogs'][cat]=result
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    data=build()
    if args.check:
        check(json.loads(REPORT.read_bytes())==data,'Loot placement evidence drift')
    else:
        stage=REPORT.with_suffix('.stage.json')
        stage.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
        stage.replace(REPORT)
