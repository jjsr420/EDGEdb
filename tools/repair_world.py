"""Full directed lane census and independent stock workspot evidence."""
from collections import Counter,defaultdict
from contextlib import closing
from pathlib import Path
import json,math,re,sys,zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.structures import Objects
from edgedb.smart import unpack
from edgedb.names import depot_id
from edgedb.sector_nodes import node_ref_hash
from edgedb.repair_structures import DB as REPAIRED
from tools.impact_components import require
from tools.index_packages import ROOTS,DEST
from tools.traffic_exceptions import parents,interp
from tools.p4_pilot import path

REPORT=ROOT/'planning/repair-world.json'
VERSION='repair-world-1'
TOLERANCE=.001
TERMS={
    'generic__stand_ground_cigarette__smoke__03':r'stand.*(?:cigarette|smoke)|(?:cigarette|smoke).*stand',
    'man_stand_drink_coffee':r'coffee',
    'master_generic__stand_rail_lean_back___01':r'rail.*lean|lean.*rail',
    'man_stand_piss':r'(?:^|_)(?:piss|pissing|pee|peeing|urinate)(?:_|$)',
    'q105_braindance_patrol_scavenge_drone_parts':r'scavenge|drone.*part'
}
SPECIFIC=dict(zip(TERMS,(
    r'stand__.*(?:cigarette.*(?:puff|smoke)|smoke.*cigarette)',
    r'stand.*(?:drink.*coffee|coffee.*drink)',
    r'stand.*rail.*lean_+back',
    r'stand.*(?:piss|pee|urinate)',
    r'scavenge.*(?:drone.*part|part.*drone)'
)))


def spot_scan(folder,idx):
    """Search actual clip fields. Keep only handles from the active root entry."""
    result={}
    searches={key:re.compile(pattern,re.I) for key,pattern in TERMS.items()}
    for row in idx.execute("SELECT sha FROM records WHERE root='workWorkspotResource' ORDER BY shard,meta"):
        ob=Objects(folder,idx,row)
        trees=[x[0]for x in ob.handles if x[1]==0 and x[2]=='workspotTree']
        graph=defaultdict(list)
        for dst,owner,field,at in ob.handles:
            graph[owner].append(dst)
        todo=trees[:]
        seen=set()
        found=defaultdict(list)
        clips=0
        while todo:
            obj=todo.pop()
            if obj in seen:continue
            seen.add(obj)
            todo.extend(graph[obj])
            for field,kind,at,_,_,v,_ in ob.fields(obj):
                if field!='animName' or kind!='CName' or not v:continue
                clips+=1
                for key,search in searches.items():
                    if search.search(v):
                        specific=bool('__to__' not in v and re.search(SPECIFIC[key],v,re.I))
                        found[key].append(dict(clip=v,chunk=obj,at=at,kind=ob.objects[obj][0],specific=specific))
        hand=[]
        if found:
            for tree in trees:
                for name,kind,at,_,mode,_,slot in ob.fields(tree):
                    if mode=='import' and name.startswith('finalAnimsets[') and 'animAnimSet' in kind:
                        hand.append(dict(tree=tree,field=name,at=at,slot=slot))
        result[row['sha']]=dict(trees=len(trees),clips=clips,found=found,hand=hand)
    return result


def connections(cat):
    with closing(open_readonly(REPAIRED))as db:
        nodes={}
        source={}
        for sid,ordinal,key,digest in db.execute("""SELECT sid,ordinal,key,sha FROM host JOIN summary USING(sha) WHERE
                cat=? AND root='worldTrafficPersistentLaneConnectionsResource'""",(cat,)):
            source[sid]=dict(sid=sid,ordinal=ordinal,key=key,sha=digest)
            for page, in db.execute('SELECT body FROM page WHERE sha=? ORDER BY first',(digest,)):
                for entry in json.loads(zlib.decompress(page)):
                    v=entry['value']
                    if v.get('empty'):continue
                    key=(sid,v['index'])
                    require(key not in nodes,'Duplicate local connection')
                    nodes[key]=v
    return nodes,source


def lane_graph(lanes,nodes):
    require(set(lanes)==set(nodes),'Geometry and graph disagree')
    outgoing=Counter()
    incoming=Counter()
    flags=Counter()
    byroad=defaultdict(list)
    for (sid,i),lane in lanes.items():
        byroad[sid,lane['nodeRefHash']].append(i)
        for edge in nodes[sid,i]['outgoing']:
            outgoing[sid,i,edge['lane']]+=1
        for source in nodes[sid,i]['incoming']:
            incoming[sid,source,i]+=1
    require(outgoing==incoming,'Incoming/outgoing lane mismatch')
    mirrors={}
    special=[]
    for (sid,i),v in sorted(lanes.items()):
        candidates=[k for k in byroad[sid,v['nodeRefHash']] if k!=i and
                    lanes[sid,k]['line'][0]==v['line'][-1] and lanes[sid,k]['line'][-1]==v['line'][0]]
        flags[bool(int(v.get('flags',0))&2),len(candidates)]+=1
        require(len(candidates)<=1,'Ambiguous endpoint counterpart')
        if not candidates:continue
        j=candidates[0]
        mirrors[sid,i]=j
        other=lanes[sid,j]
        if i<j and v['line']!=other['line'][::-1]:
            same=len(v['line'])==len(other['line'])
            special.append(dict(sid=sid,index=i,reverse=j,road=v['nodeRefHash'],offset=v['offset'],
                reverseOffset=other['offset'],length=v['length'],reverseLength=other['length'],
                vertices=len(v['line']),reverseVertices=len(other['line']),
                maxDeviation=max(math.dist(a,b)for a,b in zip(v['line'],reversed(other['line']))) if same else None))
    require(all(mirrors[sid,j]==i for (sid,i),j in mirrors.items()),'Nonreciprocal endpoint')
    require(not flags[True,0] and not flags[False,1],'Flag no longer matches all endpoint pairs')
    return mirrors,byroad,special,Counter(laneRows=len(lanes),reciprocalLinks=sum(outgoing.values()),
          distinctDirectedLinks=len(outgoing),withReverse=flags[True,1],withoutReverse=flags[False,0],
          reversedPairs=len(mirrors)//2,shapeDifferences=len(special))



def compiled(cat,idx,folder,lanes,mirrors,byroad,nodes,prior):
    prev={(v['sid'],v['ordinal'],v['chunk']):v for v in prior['singles']}
    with closing(open_readonly(DEST/'tails.sqlite'))as tails,closing(open_readonly(DEST/'traffic.sqlite'))as tr:
        mapping=parents(tails,tr,cat,None,idx,folder)
        route={}
        singles=defaultdict(list)
        linked={}
        rows=Counter()
        for data, in tr.execute('SELECT data FROM hits WHERE catalog=? ORDER BY sid,ordinal,chunk',(cat,)):
            spot=json.loads(data)
            sid=spot['sid']
            slot=(sid,spot['ordinal'],spot['chunk'])
            owner=(sid,spot['ordinal'],spot['parentRecord'])
            desc,road=mapping[owner]
            same_ref=byroad[sid,desc['word36']]
            if owner not in route:
                eligible=[]
                for i in same_ref:
                    lane=lanes[sid,i]
                    if (abs(lane['width']-desc['float49'])<=TOLERANCE and
                            0<=spot['distance']<=lane['length']+TOLERANCE and
                            math.dist(interp(lane,spot['distance']),spot['vectors'][:3])<=TOLERANCE):
                        eligible.append(i)
                require(len(eligible)==1,'Ambiguous directed road')
                route[owner]=eligible[0]
            i=route[owner]
            lane=lanes[sid,i]
            require(math.dist(interp(lane,spot['distance']),spot['vectors'][:3])<=TOLERANCE and
                    math.dist(interp(lane,spot['distance']+3),spot['vectors'][3:])<=TOLERANCE,'Anchor drift')
            pair=spot.get('pair')
            rows['directions']+=1
            if pair:
                require((sid,i) in mirrors,'Missing reverse geometry')
                counterpart=(sid,spot['ordinal'],pair['chunk'])
                linked[slot]=(counterpart,spot['globalNodeId'],i,spot['parentFlag'])
            else:
                require(slot in prev and prev[slot]['laneIndex']==i and not spot['parentFlag'] and
                        i==same_ref[0] and len(same_ref)==1 and (sid,i)not in mirrors,'Unexpected singleton')
                singles[sid,i].append(dict(id=spot['globalNodeId'],sector=spot['key'],ordinal=spot['ordinal'],road=road,
                                       chunk=spot['chunk'],at=spot['offset'],parent=spot['parent'],parentAt=spot['parentOffset'],
                                       length=spot['parentFloat53'],distance=spot['distance']))
        for here,(other,ident,i,flag) in linked.items():
            sid=here[0]
            require(linked[other]==(here,ident,mirrors[sid,i],1-flag),'Nonreciprocal workspot pair')
        details=[]
        identities=set()
        for (sid,i),group in sorted(singles.items()):
            lane=lanes[sid,i]
            conn=nodes[sid,i]
            details.append(dict(sid=sid,index=i,roadRef=lane['nodeRefHash'],flags=int(lane['flags']),profileAt=lane['offset'],
                                polygonAt=lane['geometryOffset'],connectionAt=conn['at'],length=lane['length'],
                                incoming=conn['incoming'],outgoing=[t['lane']for t in conn['outgoing']],uses=group))
            rows['singleLengthGaps']+=sum(abs(x['length']-lane['length'])>TOLERANCE for x in group)
            rows['singleDirections']+=len(group)
            identities.update(x['id']for x in group)
        rows.update(matchedPairs=len(linked)//2,singleIDs=len(identities),singleLanes=len(details),
                    usedLanes=len({(sid,i)for(sid,o,c),i in route.items()}))
        require(rows['singleDirections']==len(prev) and rows['directions']==rows['singleDirections']+len(linked),'Workspot coverage')
        return rows,details


def workspots(cat,stock,atlas,anim,physical):
    sets=anim['catalogs'][cat]['sets']
    families=defaultdict(list)
    counts=Counter()
    targets={r['name'].split('\\')[-1][:-9]:r for r in physical['resources']}
    require(set(targets)==set(TERMS),'Workspot controls changed')
    for sid,ordinal,key,digest in stock.execute("SELECT sid,ordinal,k,sha FROM inspections WHERE status='decoded'"):
        if digest not in atlas:continue
        layout=atlas[digest]
        counts.update(spotCopies=1,clipFields=layout['clips'])
        if not layout['found']:continue
        names=path(stock,key)
        slots=dict(stock.execute("SELECT pos,dst FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h'",(key,sid,ordinal)))
        available={}
        for h in layout['hand']:
            ds=slots[h['slot']]
            for source in sets.get(ds,[]):
                for clip,obj,at,entry,entryAt,slotAt in anim['shapes'][source['sha']][0]:
                    available.setdefault(clip,(ds,h,source,obj,at,entry,entryAt,slotAt))
        for category,hits in layout['found'].items():
            valid=[u for u in hits if u['clip'] in available]
            if not valid:continue
            target=targets[category]
            have=target['name'].rsplit('\\',1)[0]+'\\'
            def rank(v):
                return (not v['specific'],'__to__' in v['clip'],len(v['clip']),v['at'])
            record=min(valid,key=rank)
            ds,h,src,obj,at,entry,entryAt,slotAt=available[record['clip']]
            families[category].append(dict(key=key,name=names,sid=sid,ordinal=ordinal,sha=digest,local=bool(names and names.startswith(have)),
                matching=len(valid),field=record,handle=h,animation=dict(key=ds,name=path(stock,ds),obj=obj,at=at,
                                entry=entry,entryAt=entryAt,slotAt=slotAt,**src)))
    results=[]
    for category,items in targets.items():
        key=items['key']
        require('depot:'+depot_id(items['name'])==key and not stock.execute('SELECT 1 FROM providers WHERE k=?',(key,)).fetchone(),
                'Missing target changed')
        peers=sorted(families[category],key=lambda p:(not p['field']['specific'],not p['local'],-p['matching'],p['key'],p['sid'],p['ordinal']))
        specific={p['key']for p in peers if p['field']['specific']}
        counts.update(missingResources=1,missingFieldUses=len(items['fields']),missingTrafficFields=items['fieldUses'],
                      familiesWithWitness=int(bool(peers)),familiesWithSpecific=int(bool(specific)),witnessCopies=len(peers))
        results.append(dict(key=key,name=items['name'],trafficUses=items['fieldUses'],allUses=len(items['fields']),
                  ids=[v['globalNodeId']for v in items['traces']],pattern=TERMS[category],peerIDs=len({x['key']for x in peers}),
                  specificIDs=len(specific),specificPattern=SPECIFIC[category],peers=peers))
    counts.update(witnessIDs=len({p['key']for values in families.values()for p in values}),
                  distinctWitnessCopies=len({(p['sid'],p['ordinal'])for values in families.values()for p in values}))
    return counts,results


def run(cat,folder,idx,atlas,anim,physical):
    generation=folder.name
    with closing(open_readonly(current(HOME,cat)))as stock:
        snap=json.loads((DEST/'current.json').read_text('utf8'))['catalogs'][cat]['snapshot']
        raw=zlib.decompress((DEST/f'{cat}-traffic-geometry.cache').read_bytes())
        geo=json.loads(raw)
        baseline=json.loads((DEST/f'{cat}-lanes.json').read_text('utf8'))
        require(current(HOME,cat).stem==cat+'-'+snap and
                all(x['snapshot']==snap and x['generation']==generation for x in (geo,baseline,physical)),
                'Changed world snapshot')
        lanes={(int(sid),v['index']):v for sid,group in geo['groups'].items()for v in group['lanes']}
        nodes,sources=connections(cat)
        reverse,byroad,differences,counts=lane_graph(lanes,nodes)
        matched,singles=compiled(cat,idx,folder,lanes,reverse,byroad,nodes,baseline)
        counts.update(matched)
        counts2,spots=workspots(cat,stock,atlas,anim,physical)
        counts.update(counts2)
        counts['unplacedKabuki']=len(physical['kabuki'])
        for trace in physical['kabuki']:
            require(trace['nodeRefs'] and not trace['placements'] and all(
                str(node_ref_hash(row['nodeRef']))==trace['globalNodeId'] for row in trace['nodeRefs']),
                'Kabuki resource ID discrepancy')
        findings=[
            dict(title='Directional exceptions',detail=f"All {counts['singleDirections']} singles belong to {counts['singleLanes']} lanes whose road reference has one lane in that archive. All {counts['matchedPairs']:,} stored pairs agree with reversed endpoint geometry."),
            dict(title='Stored lane flag',detail=f"The 0x0002 bit agrees with an opposite lane on the same road for all {counts['laneRows']:,} lanes. {counts['shapeDifferences']} reverse pairs differ at intermediate points. This is an observed relation."),
            dict(title='Topology',detail=f"All {counts['reciprocalLinks']:,} outgoing connections have an incoming counterpart in the same archive. The counts preserve direction."),
            dict(title='Workspot evidence',detail=f"{counts['familiesWithSpecific']} of {counts['missingResources']} activity searches match specific terms in another workspot and its imported animation set. Broader matches include other poses. No automatic substitution was found.")]
        examples=[dict(title=v['name'].rsplit('\\',1)[-1],key=v['key'],detail=f"{v['peerIDs']} other workspot IDs match broad terms. {v['specificIDs']} also match narrower terms. No replacement established.")for v in spots]
        print(cat,counts,flush=True)
        return dict(snapshot=snap,counts=counts,findings=findings,examples=examples,source=sources,
            summary=f"All {counts['directions']:,} stored traffic directions agree with the lane pairing test. {counts['missingResources']} workspot resources and {counts['unplacedKabuki']} Kabuki placements remain absent.",
            singles=singles,shapeExceptions=differences,missing=spots)



def build():
    pins=json.loads((DEST/'current.json').read_text('utf8'))
    folder=DEST/pins['generation']
    physical=json.loads((ROOT/'artifacts/traffic-exceptions.json').read_text('utf8'))['catalogs']
    anim=unpack((DEST/'animation-sets.zlib').read_bytes())
    require(anim['generation']==folder.name,'Changed animation index')
    result=dict(version=VERSION,generation=folder.name,catalogs={})
    with closing(open_readonly(folder/'index.sqlite')) as idx:
        atlas=spot_scan(folder,idx)
        result['stockWorkspotLayouts']=len(atlas)
        for cat in ROOTS:
            result['catalogs'][cat]=run(cat,folder,idx,atlas,anim,physical[cat])
    return result


if __name__=='__main__':
    result=build()
    if '--check' in sys.argv:
        require(json.loads(REPORT.read_text('utf8'))==json.loads(json.dumps(result,allow_nan=False)),'Traffic evidence changed')
        print('Rebuilt every direction, counterpart, physical link and workspot witness.')
    else:
        tmp=REPORT.with_suffix('.pending.json')
        tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
        tmp.replace(REPORT)

