"""Join each traffic workspot direction to the persistent road and test recorded distances."""
from collections import Counter,defaultdict
from contextlib import closing
from hashlib import sha256
from itertools import pairwise
import json,math,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.traffic_geometry import BASE, load, check
from edgedb.storage import HOME,current,open_readonly
from edgedb.query import Reader
from edgedb.sector_tails import _expand
from edgedb.structures import Objects

EPS=.001

def interp(lane,d):
    line=lane['line']
    check(len(line)==len(lane['accum'])+1 and line,'Invalid lane path')
    a=0
    for i,b in enumerate(lane['accum']):
        if d<=b:
            f=max(d-a,0)/(b-a) if b>a else 0
            return [x+f*(y-x) for x,y in zip(line[i],line[i+1])]
        a=b
    return line[-1]


def nearest(point,line):
    candidates=[]
    for x,y in pairwise(line):
        delta=[b-a for a,b in zip(x,y)]
        length2=sum(d*d for d in delta)
        u=sum((a-b)*d for a,b,d in zip(point,x,delta))/length2 if length2 else 0
        q=[a+min(max(u,0),1)*d for a,d in zip(x,delta)]
        candidates.append((math.dist(point,q),q))
    check(candidates,'Missing line segment')
    return min(candidates)[1]


def explain(a,b,p,q):
    check(p['line']==q['line'][::-1] and abs(p['length']-q['length'])<=EPS,'Different reverse path')
    length=p['length']
    total=a['distance']+b['distance']
    delta=a['parentFloat53']-length
    gap=math.dist(a['vectors'][:3],b['vectors'][:3])
    residual=a['parentFloat53']-total
    error=residual-delta-gap
    check(abs(error)<=EPS,'Separating the lengths and anchors did not account for the difference')
    ca=abs(delta)>EPS
    cb=gap>EPS
    return dict(category='both' if ca and cb else 'length' if ca else 'anchor' if cb else 'within',
                recordedSum=total,parentLength=a['parentFloat53'],persistentLength=length,
                parentDifference=delta,anchorGap=gap,difference=residual,unexplained=error)


def measure(lanes,counts):
    by_key=defaultdict(list)
    for sid,group in lanes.items():
        counts['profileFiles']+=len(group['profile']['copies'])
        counts['polygonFiles']+=len(group['polygon']['copies'])
        counts['physicalProfiles']+=len(group['lanes'])*len(group['profile']['copies'])
        counts['physicalPolygons']+=len(group['lanes'])*len(group['polygon']['copies'])
        for lane in group['lanes']:
            counts['laneRows']+=1
            line=lane['line']
            check(len(line)==len(lane['accum'])+1 and len(line)>1,'Lane table mismatch')
            counts['vertices']+=len(line)
            counts['polygonPoints']+=lane['pointCount']
            counts['cumulativeDistances']+=len(lane['accum'])
            total=0
            for (a,b),v in zip(pairwise(line),lane['accum'],strict=True):
                total+=math.dist(a,b)
                counts['maxAccumGap']=max(counts['maxAccumGap'],abs(total-v))
            gap=abs(total-lane['length'])
            counts['lengthWithin1mm']+=gap<=EPS
            counts['maxLengthGap']=max(counts['maxLengthGap'],gap)
            by_key[int(sid),lane['nodeRefHash']].append(lane)
    check(counts['lengthWithin1mm']==counts['laneRows'],'Invalid lane lengths')
    return by_key


def parents(tails,db,cat,reader,idx,folder):
    result={}
    for sid,ordinal in db.execute('SELECT DISTINCT sid,ordinal FROM hits WHERE catalog=?',(cat,)):
        row=tails.execute('SELECT block,sha FROM owners o JOIN blocks b ON b.id=o.block WHERE catalog=? AND sid=? AND ordinal=?',
                       (cat,sid,ordinal)).fetchone()
        o=Objects(folder,idx,row)
        labels={}
        for page in tails.execute("SELECT * FROM pages WHERE block=? AND role='traffic'",(row['block'],)):
            for record in _expand(page,page['start'],page['stop']):
                owner=record['chunk']
                if owner not in labels:
                    labels[owner]=next((v[5] for v in o.fields(owner) if v[0]=='debugName'),None)
                result[sid,ordinal,record['index']]=(record['values'],labels[owner])
    return result


def audit_lanes(db,tails,cat,reader,generation,counts):
    folder=BASE/generation
    with closing(open_readonly(folder/'index.sqlite')) as idx:
        parent=parents(tails,db,cat,reader,idx,folder)
    groups=load(cat,reader,generation)
    index=measure(groups,counts)
    lengths=defaultdict(list)
    for (sid,path),lanes in index.items():
        lengths[path].extend(l['length'] for l in lanes)
    unique=set()
    owners=set()
    bad_ids=set()
    errors=[]
    pending={}
    directionMap={}
    single=[]
    for data, in db.execute('SELECT data FROM hits WHERE catalog=? ORDER BY sid,ordinal,chunk',(cat,)):
        a=json.loads(data)
        k=(a['sid'],a['ordinal'],a['parentRecord'])
        desc,road=parent[k]
        check(desc['float53']==a['parentFloat53'] and desc['byte48']==a['parentFlag'],'Parent mismatch')
        candidates=index[a['sid'],desc['word36']]
        qualified=[v for v in candidates if abs(v['width']-desc['float49'])<=EPS and 0<=a['distance']<=v['length']+EPS and
                   math.dist(interp(v,a['distance']),a['vectors'][:3])<=EPS]
        check(len(qualified)==1,'Ambiguous lane interpolation')
        lane,=qualified
        if k in directionMap:
            check(directionMap[k]==lane['index'],'Inconsistent lane selection within one parent direction')
        directionMap[k]=lane['index']
        d=a['distance']
        first=math.dist(interp(lane,d),a['vectors'][:3])
        second=math.dist(interp(lane,d+3),a['vectors'][3:])
        check(first<=EPS and second<=EPS,'Recorded vectors do not follow lane')
        counts['maxVectorAError']=max(counts['maxVectorAError'],first)
        counts['maxVectorBError']=max(counts['maxVectorBError'],second)
        counts['compiledUses']+=1
        counts['endpointClamped']+=d+3>lane['length']
        counts['exactLaneCandidates']+=1
        counts['threeMetreMatches']+=second<=EPS
        counts['zeroWordsTested']+=2
        counts['profileFloat53Mismatches']+=abs(lane['length']-desc['float53'])>EPS
        counts['zeroLengthVector']+=a['vectors'][:3]==a['vectors'][3:]
        a.update(laneIndex=lane['index'],profileOffset=lane['offset'],polygonOffset=lane['geometryOffset'],
                 firstError=first,secondError=second)
        if 'pair' not in a:
            counts['singleDirections']+=1
            single.append(dict(a,road=road,pathRef=desc['word36'],persistentLength=lane['length']))
            continue
        pairkey=(a['sid'],a['ordinal'],a['parent'],a['globalNodeId'])
        if pairkey not in pending:
            pending[pairkey]=(a,lane)
            continue
        b,other=pending.pop(pairkey)
        if a['parentFlag']==1:
            a,b,lane,other=b,a,other,lane
        check(a['parentFlag']==0 and b['parentFlag']==1 and a['pair']['chunk']==b['chunk'] and b['pair']['chunk']==a['chunk'],
              'Invalid directional pair')
        record=explain(a,b,lane,other)
        counts['pairedDirections']+=1
        counts['reversedPolylines']+=1
        counts['maxUnexplained']=max(counts['maxUnexplained'],abs(record['unexplained']))
        counts['maxAnchorGap']=max(counts['maxAnchorGap'],record['anchorGap'])
        counts['maxParentDifference']=max(counts['maxParentDifference'],abs(record['parentDifference']))
        if abs(record['difference'])<=EPS:
            counts['originallyWithin1mm']+=1
            continue
        check(record['category']!='within','Unknown exception cause')
        counts['exceptions']+=1
        counts[record['category']+'Only' if record['category']!='both' else 'both']+=1
        counts['shorterPersistentLane']+=record['parentDifference']>EPS
        if abs(record['parentDifference'])>EPS:
            record['nearestSameRefLengthGap']=min(abs(record['parentLength']-l) for l in lengths[desc['word36']])
            counts['otherLengthMatches']+=record['nearestSameRefLengthGap']<=EPS
        counts['separatedAnchors']+=record['anchorGap']>EPS
        counts['explainedWithin1mm']+=abs(record['unexplained'])<=EPS
        counts['maxOriginalDifference']=max(counts['maxOriginalDifference'],abs(record['difference']))
        a.pop('pair');b.pop('pair')
        line=lane['line']
        closest=nearest(a['pose'][:3],line)
        anchors=[v['vectors'][:3] for v in (a,b)]
        projection=[math.dist(v,closest) for v in anchors]
        vertex=[min(math.dist(v,w) for w in line) for v in anchors]
        if record['anchorGap']>EPS:
            counts['nearestAndVertex']+=any(x<=EPS and y<=EPS for x,y in zip(projection,reversed(vertex)))
        counts['nearestPoint']+=min(projection)<=EPS
        name=reader.name(a['key'])
        spot=json.loads(db.execute('SELECT data FROM traces WHERE catalog=? AND id=?',(cat,a['globalNodeId'])).fetchone()[0])
        label=spot['nodeRefs'][0]['nodeRef'].split('#')[-1]
        uid=(a['key'],a['parent'],a['globalNodeId'])
        unique.add(uid)
        bad_ids.add(a['globalNodeId'])
        owners.add((a['key'],a['parent']))
        errors.append(dict(record,sector=name,road=road,pathRef=desc['word36'],width=desc['float49'],
                       globalNodeId=a['globalNodeId'],spot=label,forward=a,reverse=b,
                       line=line,cumulative=lane['accum'],distanceToProjection=projection,distanceToVertex=vertex))
    check(not pending,'Unpaired lane record')
    counts['exceptionIds']=len(bad_ids)
    counts['exceptionOwners']=len(owners)
    counts['exceptionIdentities']=len(unique)
    counts['parentDirections']=len(directionMap)
    counts['usedLanes']=len({(s,lane) for (s,o,k),lane in directionMap.items()})
    counts['sectorCopies']=len(set((s,o) for s,o,k in directionMap))
    counts['singleMismatches']=sum(abs(v['parentFloat53']-v['persistentLength'])>EPS for v in single)
    counts['distinctSingleIds']=len({v['globalNodeId'] for v in single})
    sources={sid:{k:v for k,v in g.items() if k!='lanes'} for sid,g in groups.items()}
    errors.sort(key=lambda row:-abs(row['difference']))
    return errors,sources,single

def preliminary(cat,state):
    generation=state['generation']
    snapshot=state['catalogs'][cat]['snapshot']
    prev=json.loads((ROOT/'planning/traffic-analysis.json').read_text('utf8'))
    check(prev['generation']==generation and prev['catalogs'][cat]['snapshot']==snapshot,'Stale traffic analysis')
    baseline=prev['catalogs'][cat]['counts']
    counts=Counter()
    with Reader(current(HOME,cat)) as reader,closing(open_readonly(BASE/'traffic.sqlite')) as db, \
            closing(open_readonly(BASE/'tails.sqlite')) as tails,closing(open_readonly(BASE/'workspots.sqlite')) as words:
        check(reader.info['snapshot']==snapshot,'Stale stock catalog')
        for con,table in ((db,'catalog'),(tails,'catalogs'),(words,'metadata')):
            row=con.execute(f'SELECT * FROM {table} WHERE catalog=? AND snapshot=?',(cat,snapshot)).fetchone()
            check(row and (row['generation'] if 'generation' in row.keys() else json.loads(row['summary'])['generation'])==generation,'Stale '+table)
        counts['zeroWordRecords'],counts['nonzeroWordRecords']=words.execute(
            'SELECT count(*),sum(word4!=0 OR word32!=0) FROM words WHERE catalog=?',(cat,)).fetchone()
        errors,sources,single=audit_lanes(db,tails,cat,reader,generation,counts)
    check(counts['nonzeroWordRecords']==0 and counts['compiledUses']==counts['zeroWordRecords']==baseline['compiledRecords']
          and counts['pairedDirections']==baseline['pairedDirections'] and counts['originallyWithin1mm']==baseline['complementAt1mm']
          and counts['singleDirections']==baseline['singleDirections'] and counts['exceptions']==len(errors)==counts['explainedWithin1mm'],
          'Traffic totals changed')
    check(counts['separatedAnchors']==counts['nearestAndVertex'] and counts['shorterPersistentLane']==counts['lengthOnly']+counts['both'],'Exception classification changed')
    print(cat,dict(counts),flush=True)
    result=dict(generation=generation,snapshot=snapshot,counts=counts,pairs=errors,lanes=sources,singles=single,version=1)
    tmp=BASE/(cat+'-lanes.tmp')
    tmp.write_text(json.dumps(result,separators=(',',':'),allow_nan=False),'utf8')
    tmp.replace(BASE/(cat+'-lanes.json'))
    return result


def trace_targets(cat,result):
    from edgedb.structures import bindings
    old=json.loads((ROOT/'planning/traffic-analysis.json').read_text('utf8'))['catalogs'][cat]
    counts=result['counts']
    absent={p['key']:dict(p,traces=[],fields=[],headers=[],sameFilename=[]) for p in old['absentResources']}
    names={v['name'].split('\\')[-1].lower():v for v in absent.values()}
    missing=set(old['unplacedIds'])
    kabuki=[]
    with Reader(current(HOME,cat)) as reader,closing(open_readonly(BASE/'traffic.sqlite')) as db:
        check(reader.info['snapshot']==result['snapshot']==old['snapshot'],'Stale stock catalog')
        for data, in db.execute('SELECT data FROM traces WHERE catalog=?',(cat,)):
            trace=json.loads(data)
            i=trace['globalNodeId']
            if i in missing:
                check(not trace['placements'],'Unexpected Kabuki placement')
                trace['uses']=uses=[]
                pos,=trace['persistent']
                for row, in db.execute('SELECT data FROM hits WHERE catalog=? AND id=?',(cat,i)):
                    a=json.loads(row)
                    a['anchorBelow']=pos['position'][2]-a['vectors'][2]
                    a['poseError']=math.dist(pos['position'],a['pose'][:3])
                    a['anchorDistance']=math.dist(pos['position'],a['vectors'][:3])
                    a['yawError']=abs((math.degrees(2*math.atan2(a['pose'][7],a['pose'][4]))-pos['yaw']+180)%360-180)
                    uses.append(a)
                kabuki.append(trace)
            for key in {v.get('resource') for v in trace['placements']}.intersection(absent):
                absent[key]['traces'].append(trace)
        for k,name in reader.db.execute("SELECT k,name FROM names WHERE name LIKE '%.workspot'"):
            target=names.get(name.split('\\')[-1].lower())
            if target and reader.db.execute('SELECT 1 FROM providers WHERE k=?',(k,)).fetchone():
                target['sameFilename'].append(dict(key=k,name=name))
        for key,v in absent.items():
            check(not reader.db.execute('SELECT 1 FROM providers WHERE k=?',(key,)).fetchone(),'Provider found')
            v['headers']=[dict(r) for r in reader.db.execute("SELECT src,sid,ordinal,pos FROM edges WHERE dst=? AND label='h'",(key,))]
            offsets={(p['sid'],p['ordinal'],p['resourceOffset']) for t in v['traces'] for p in t['placements'] if p.get('resource')==key}
            check(len(offsets)==v['fieldUses'] and len(v['traces'])==v['ids'],'Resource field scope mismatch')
            cursor=None
            while True:
                page=bindings(reader,HOME,key,cursor)
                check(not page.get('reason'),'Structure index required')
                for row in page['matches']:
                    row['trafficPlacement']=(row['sid'],row['ordinal'],row['offset']) in offsets
                    v['fields'].append(row)
                cursor=page['nextCursor']
                if not cursor:
                    break
            check(sum(f['trafficPlacement'] for f in v['fields'])==len(offsets),'Missing traffic field')
    u=[h for spot in kabuki for h in spot['uses']]
    check(len(kabuki)==len(missing) and u,'Incomplete Kabuki scope')
    counts.update(dict(kabukiIds=len(kabuki),kabukiUses=len(u),
        kabukiMaxPoseError=max(h['poseError'] for h in u),kabukiMaxYawError=max(h['yawError'] for h in u),
        kabukiMinBelow=min(h['anchorBelow'] for h in u),kabukiMaxBelow=max(h['anchorBelow'] for h in u),
        missingResources=len(absent),missingIds=sum(v['ids'] for v in absent.values()),
        missingTrafficFields=sum(v['fieldUses'] for v in absent.values()),
        missingHeaderImports=sum(len(v['headers']) for v in absent.values()),
        missingAllFields=sum(len(v['fields']) for v in absent.values()),
        namedAlternatives=sum(len(v['sameFilename']) for v in absent.values())))
    result.update(kabuki=kabuki,resources=list(absent.values()))
    print(cat,list(counts.items())[-12:],flush=True)

def signature(catalog):
    rows=sorted((p['globalNodeId'],p['sector'],p['pathRef'],p['forward']['parent'],p['category'],
                 p['forward']['distance'],p['reverse']['distance'],p['parentLength'],p['persistentLength'],p['anchorGap'])
                for p in catalog['pairs'])
    return sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest()

def main(reuse=False):
    state=json.loads((BASE/'current.json').read_text('utf8'))
    data=dict(generation=state['generation'],version=1,toleranceMetres=EPS,catalogs={})
    summary=dict(data,catalogs={})
    for cat in ('stock251','stock25'):
        result=json.loads((BASE/(cat+'-lanes.json')).read_text('utf8')) if reuse else preliminary(cat,state)
        check(result.get('version')==1 and result['generation']==state['generation'] and state['catalogs'][cat]['snapshot']==result['snapshot'],'Stale lane data')
        trace_targets(cat,result)
        data['catalogs'][cat]=result
        summary['catalogs'][cat]=dict(snapshot=result['snapshot'],counts=result['counts'],pairDigest=signature(result),
             missing=[dict(key=v['key'],ids=v['ids'],trafficFields=v['fieldUses'],allFields=len(v['fields']),
                 headerImports=len(v['headers'])) for v in result['resources']])
    summary['samePairMeasurements']=len({v['pairDigest'] for v in summary['catalogs'].values()})==1
    data['samePairMeasurements']=summary['samePairMeasurements']
    body=json.dumps(data,separators=(',',':'),allow_nan=False)
    from edgedb.hud import stylesheet
    html=(ROOT/'tools/traffic-exceptions.html').read_text('utf8')
    html=html.replace('/*HUD*/',stylesheet()).replace('/*DATA*/',body.replace('<','\\u003c'))
    for rel,value in [('artifacts/traffic-exceptions.json',body),('artifacts/TrafficExceptions.html',html),
                      ('planning/traffic-exceptions.json',json.dumps(summary,indent=2,allow_nan=False)+'\n')]:
        path=ROOT/rel
        tmp=path.with_suffix('.tmp')
        tmp.write_text(value,'utf8')
        tmp.replace(path)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--reuse',action='store_true',help='Reuse matching measured pairs from this generation')
    main(parser.parse_args().reuse)
