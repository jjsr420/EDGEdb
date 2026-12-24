"""Check all compiled traffic workspots against named node placements and persistent AI spots."""
from collections import Counter, defaultdict
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
from struct import pack, unpack
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.headers import MAX_BLOCK
from edgedb.query import Reader
from edgedb.sector_nodes import PAGE, INDEX_ROW, _inflate, _read_page
from edgedb.sector_tails import _expand
from edgedb.storage import HOME, open_readonly, current, exclusive
from edgedb.structures import Objects, _imports

BASE = HOME/'structures'
INPUTS = ('sector-nodes','sector-tails','workspots')
DDL = """
CREATE TABLE catalog(catalog TEXT PRIMARY KEY, generation TEXT, snapshot TEXT, summary TEXT);
CREATE TABLE hits(catalog TEXT, sid INT, ordinal INT, chunk INT, id TEXT, data TEXT,
 PRIMARY KEY(catalog,sid,ordinal,chunk)) WITHOUT ROWID;
CREATE INDEX spot_hits ON hits(catalog,id);
CREATE TABLE traces(catalog TEXT, id TEXT, data TEXT, PRIMARY KEY(catalog,id)) WITHOUT ROWID;
"""


def check(value, reason):
    if not value:
        raise ValueError(reason)


def encode(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))


def pose_match(pose, position, orientation):
    """Compiled workspot stores RIJK. Sector placement stores IJKR."""
    return (tuple(pose[:3]) == tuple(position) and
            tuple(pose[5:8])+(pose[4],) == tuple(orientation))


def lane_pair(a, b):
    # Validate the inferred direction by requiring the rest of the parent data to agree.
    x,y = a['lane'],b['lane']
    check(x['byte48']==0 and y['byte48']==1 and
          all(x[k]==y[k] for k in x if k!='byte48') and a['pose']==b['pose'],
          'Pair does not have identical poses and opposite parent flags')
    gap=abs(a['distance']+b['distance']-x['float53'])
    first=math.dist(a['vectors'][:3],b['vectors'][:3])
    return dict(sumResidual=gap,firstPointGap=first,complementAt1mm=gap<=.001)


def collect_hits(tails,words,cat,db,poses,counts):
    keys=defaultdict(dict)
    for r in words.execute('SELECT * FROM words WHERE catalog=? ORDER BY sid,ordinal,chunk',(cat,)):
        check(r['word4']==r['word32']==0,'Unknown nonzero workspot word')
        keys[r['sid'],r['ordinal']][r['chunk']]=r
    counts['workspotSectors']=len(keys)
    for (sid,ordinal),source in keys.items():
        k,block=tails.execute('SELECT k,block FROM owners WHERE catalog=? AND sid=? AND ordinal=?',
                              (cat,sid,ordinal)).fetchone()
        lanes={}
        vectors={}
        transforms={}
        handles={}
        for r in tails.execute("""SELECT * FROM pages WHERE block=? AND role IN
                ('traffic','workspotVectors','workspotPose','workspotHandle') ORDER BY start""",(block,)):
            for entry in _expand(r,r['start'],r['stop']):
                v=entry['values']
                if r['role']=='traffic':
                    lanes[entry['index']]=entry
                elif r['role']=='workspotVectors':
                    vectors[r['chunk']]=[v[k] for k in ('aX','aY','aZ','bX','bY','bZ')]
                elif r['role']=='workspotPose':
                    transforms[r['chunk']]=[v[k] for k in ('x','y','z','w','r','i','j','k')]
                else:
                    handles[entry['index']]=entry
        check(vectors.keys()==transforms.keys()==source.keys(),'Workspot count mismatch')
        paired=defaultdict(list)
        for chunk,w in source.items():
            parent,=json.loads(w['parents'])
            owner,record,at,link,linkat=parent
            check(lanes[record]['chunk']==owner and lanes[record]['offset']==at and
                  handles[link]['values']['targetChunk']==chunk and handles[link]['offset']==linkat,
                  'Traffic handle mismatch')
            node=w['word36']
            pose=transforms[chunk]
            check(poses.setdefault(node,pose)==pose,'Pose varies across physical traffic copies')
            lane=lanes[record]['values']
            distance=unpack('<f',pack('<I',w['word0']))[0]
            check(math.isfinite(distance) and distance>=0,'Unexpected prefix scalar')
            counts['compiledRecords']+=1
            counts['beyondParentBy1mm']+=distance>lane['float53']+.001
            d=math.dist(vectors[chunk][:3],vectors[chunk][3:])
            counts['vectorSegmentAtMost3m']+=d<=3.001
            counts['vectorSegmentZero']+=d==0
            item=dict(key=k,sid=sid,ordinal=ordinal,chunk=chunk,offset=w['start'],
                      parent=owner,parentRecord=record,parentOffset=at,handleRecord=link,handleOffset=linkat,
                      globalNodeId=node,distance=distance,pose=pose,vectors=vectors[chunk],lane=lane)
            paired[owner,node].append(item)
        for (_,node),items in paired.items():
            if len(items)==2:
                a,b=sorted(items,key=lambda x:x['lane']['byte48'])
                diff=lane_pair(a,b)
                counts['pairedDirections']+=1
                counts['complementAt1mm']+=diff['complementAt1mm']
                counts['firstPointWithin1mm']+=diff['firstPointGap']<=.001
                counts['largestSumResidual']=max(counts['largestSumResidual'],diff['sumResidual'])
                for item,other in ((a,b),(b,a)):
                    item.update(pair=dict(diff,chunk=other['chunk'],distance=other['distance']))
            else:
                check(len(items)==1,'More than two directions for this node and owner')
                counts['singleDirections']+=1
            for item in items:
                lane=item.pop('lane')
                item.update(parentFlag=lane['byte48'],parentFloat53=lane['float53'])
                db.execute('INSERT INTO hits VALUES(?,?,?,?,?,?)',(cat,sid,ordinal,item['chunk'],node,encode(item)))
    counts['globalIds']=len(poses)
    check(counts['compiledRecords']==2*counts['pairedDirections']+counts['singleDirections'],'Direction total')


def persistent(tails,cat,poses,counts):
    spots=defaultdict(list)
    for k,sid,ordinal,block in tails.execute("""SELECT k,sid,ordinal,block FROM owners o JOIN blocks b
             ON o.block=b.id WHERE catalog=? AND json_extract(b.summary,'$.groups."array:AISpotPersistentData"') IS NOT NULL""",(cat,)):
        for r in tails.execute("SELECT * FROM pages WHERE block=? AND role IN ('persistentSpot','persistentSpotYaw')",(block,)):
            for row in _expand(r,r['start'],r['stop']):
                counts['persistentRecords']+=1
                v=row['values']
                node=v['globalNodeId']
                if node not in poses:
                    continue
                xyz=[v[name]/131072 for name in ('xBits','yBits','zBits')]
                delta=math.dist(xyz,poses[node][:3])
                spots[node].append(dict(key=k,sid=sid,ordinal=ordinal,chunk=row['chunk'],index=row['index'],
                    offset=row['offset'],position=xyz,distanceToPose=delta,yaw=v.get('yaw')))
    counts['persistentIdsMatched']=len(spots)
    counts['persistentIdsMultiple']=sum(len(rows)>1 for rows in spots.values())
    counts['persistentWithin1mm']=sum(min(r['distanceToPose'] for r in rows)<=.001 for rows in spots.values())
    counts['persistentMaxNearestDifference']=max(min(r['distanceToPose'] for r in rows) for rows in spots.values())
    return spots


def ai_info(data,imports,chunk,names):
    spot=definition=None
    out={}
    for field,typ,at,size,kind,value,target in data.fields(chunk):
        if field=='spot' and kind=='handle':
            spot=target
            out.update(spot=target,spotHandleOffset=at,spotType=data.objects[target][0])
        elif field=='spotDef' and kind=='handle':
            definition=target
            out.update(definition=target,definitionType=data.objects[target][0])
        elif field=='debugName':
            out['debugName']=value
        elif field.startswith('markings['):
            out.setdefault('markings',[]).append(value)
    if spot is not None:
        for field,typ,at,size,kind,value,target in data.fields(spot):
            if field=='resource' and kind=='import':
                dest=imports[target]['target']
                out.update(resource=dest,resourceName=names(dest),resourceOffset=at,importIndex=target)
    if definition is not None:
        for field,typ,at,size,kind,value,target in data.fields(definition):
            if field in ('length','direction','nearestPointEntry','globalWorkspotNodeRef'):
                out[field]=value
    return out


def placements(nodes,cat,poses,counts,folder,idx,reader):
    placed=defaultdict(list)
    refs=defaultdict(list)
    def names(target):
        if target not in resource_names:
            resource_names[target]=reader.name(target)
        return resource_names[target]
    resource_names={}
    rows=nodes.execute("""SELECT sid,ordinal,k,s.sha,d.metadata,d.dataId,b.records
                FROM sectors s JOIN details d USING(result) JOIN buffers b ON b.id=d.dataId
                WHERE s.catalog=? ORDER BY sid,ordinal""",(cat,))
    for sid,ordinal,key,sha,raw,buf,total in rows:
        meta=json.loads(_inflate(raw,MAX_BLOCK))
        counts['sectorsChecked']+=1
        counts['placementsInCheckedSectors']+=total
        match=poses.keys() & meta['nodeRefs'].keys()
        if not match:
            continue
        counts['sectorsWithReferences']+=1
        for node in match:
            for i,at,label in meta['nodeRefs'][node]:
                refs[node].append(dict(key=key,sid=sid,ordinal=ordinal,nodeRef=label,nodeRefIndex=i,nodeRefOffset=at))
        data=None
        read=0
        for page,content in nodes.execute('SELECT page,content FROM pages WHERE dataId=? ORDER BY page',(buf,)):
            check(read==page*PAGE,'Discontinuous node data pages')
            payload=_read_page(content,min(PAGE,total-read))
            for j,row in enumerate(INDEX_ROW.iter_unpack(payload)):
                read+=1
                if not row[21] or str(row[21]) not in match:
                    continue
                node=str(row[21])
                chunk=meta['chunks'][row[24]]
                if data is None:
                    data=Objects(folder,idx,dict(sha=sha))
                    imports=_imports(reader,key,dict(sid=sid,ordinal=ordinal))
                check(meta['types'][str(chunk)]==data.objects[chunk][0]=='worldAISpotNode','Unexpected target type')
                info=ai_info(data,imports,chunk,names)
                source=meta['nodeRefs'][node]
                check(len(source)==1,'Aliased NodeRef')
                index=page*PAGE+j
                placed[node].append(dict(sid=sid,ordinal=ordinal,key=key,index=index,chunk=chunk,
                      offset=144*index,nodeRef=source[0][2],nodeRefOffset=source[0][1],
                      poseEqual=pose_match(poses[node],row[:3],row[4:8]),**info))
        check(read==total,'Incomplete node data')
    counts['namedIds']=len(refs)
    counts['placedIds']=len(placed)
    counts['placeMatches']=sum(map(len,placed.values()))
    counts['placementPoseMatches']=sum(a['poseEqual'] for v in placed.values() for a in v)
    counts['placedIdsWithResource']=sum(any('resource' in a for a in v) for v in placed.values())
    counts['placedIdsMultiple']=sum(len(v)>1 for v in placed.values())
    counts['namedResources']=sum(1 for v in resource_names.values() if v)
    counts['distinctResources']=len(resource_names)
    counts['presentResources']=sum(reader.db.execute('SELECT 1 FROM providers WHERE k=? LIMIT 1',(key,)).fetchone() is not None
                                   for key in resource_names)
    print('Field shapes',Counter((a.get('spotType'),a.get('definitionType')) for v in placed.values() for a in v).most_common(12),flush=True)
    return placed,refs

def build():
    state=json.loads((BASE/'current.json').read_text('utf8'))
    folder=BASE/state['generation']
    stage=BASE/'traffic.stage.sqlite'
    with closing(open_readonly(BASE/'workspots.sqlite')) as words, closing(open_readonly(BASE/'nodes.sqlite')) as nodes, \
        closing(open_readonly(BASE/'tails.sqlite')) as tails, closing(open_readonly(folder/'index.sqlite')) as idx, \
        closing(sqlite3.connect(stage)) as db:
        db.executescript('DROP TABLE IF EXISTS hits; DROP TABLE IF EXISTS traces; DROP TABLE IF EXISTS catalog;'+DDL)
        for cat in ('stock251','stock25'):
            snapshot=state['catalogs'][cat]['snapshot']
            checks=[json.loads((ROOT/'planning'/(name+'.json')).read_text('utf8')) for name in INPUTS]
            for info in checks:
                record=info['catalogs'][cat]
                check(record['snapshot']==snapshot and info.get('generation',record.get('generation'))==state['generation'],
                      'Mismatched input generation')
            for con,table in ((nodes,'info'),(tails,'catalogs'),(words,'metadata')):
                check(con.execute('SELECT 1 FROM '+table+' WHERE catalog=? AND snapshot=?',(cat,snapshot)).fetchone(),
                      'Mismatched snapshot')
            counts=Counter()
            poses={}
            collect_hits(tails,words,cat,db,poses,counts)
            spots=persistent(tails,cat,poses,counts)
            print(cat,'persistent spots',dict(counts),flush=True)
            with Reader(current(HOME,cat)) as reader:
                check(reader.info['snapshot']==snapshot,'Mismatched stock')
                placed,refs=placements(nodes,cat,poses,counts,folder,idx,reader)
            check(counts['workspotSectors']==checks[2]['catalogs'][cat]['checked'] and
                  counts['compiledRecords']==checks[2]['catalogs'][cat]['records'] and
                  counts['sectorsChecked']==checks[0]['catalogs'][cat]['checked'] and
                  counts['placementsInCheckedSectors']==checks[0]['catalogs'][cat]['records'],'Coverage mismatch')
            for node,pose in poses.items():
                db.execute('INSERT INTO traces VALUES(?,?,?)',(cat,node,encode(dict(globalNodeId=node,persistent=spots[node],
                        placements=placed[node],nodeRefs=refs[node]))))
            print(cat,'all',dict(counts),flush=True)
            db.execute('INSERT INTO catalog VALUES(?,?,?,?)',(cat,state['generation'],snapshot,encode(dict(counts))))
            db.commit()
            del placed,refs,spots,poses
        check(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','Corrupt trace index')
    check(state==json.loads((BASE/'current.json').read_text('utf8')),'Current generation changed')


if __name__=='__main__':
    from traffic_view import publish, render
    with exclusive(BASE,'traffic'):
        build()
        publish()
        render()
