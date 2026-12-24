"""Publish the traffic chain audit and offline browser from a checked private stage."""
from base64 import b64encode
from collections import defaultdict, Counter
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import json
import math
import sqlite3
import sys
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME, current, exclusive, open_readonly
from edgedb.hud import stylesheet
from edgedb.sector_nodes import _read_page, PAGE, INDEX_ROW
from edgedb.headers import MAX_BLOCK
from edgedb.sector_nodes import _inflate

BASE=HOME/'structures'
OUT=ROOT/'artifacts'


def encode(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))


def compact(v, fields):
    return {k:v[k] for k in fields.split() if k in v}


def close_placements(cat,snapshot,points,expected):
    """Check the unmatched IDs against every sector's placement extents and local coordinates."""
    results={node:[] for node in points}
    checked=read=total=0
    with closing(open_readonly(BASE/'nodes.sqlite')) as db:
        if not db.execute('SELECT 1 FROM info WHERE catalog=? AND snapshot=?',(cat,snapshot)).fetchone():
            raise ValueError('Stale sector index')
        for sid,ordinal,key,raw,buf,n in db.execute("""SELECT sid,ordinal,k,d.metadata,d.dataId,b.records
                FROM sectors s JOIN details d USING(result) JOIN buffers b ON b.id=d.dataId
                WHERE s.catalog=?""",(cat,)):
            checked+=1
            total+=n
            meta=json.loads(_inflate(raw,MAX_BLOCK))
            active=[(k,p) for k,p in points.items() if n and all(a-.01<=b<=c+.01 for a,b,c in
                     zip(meta['minPosition'],p,meta['maxPosition'],strict=True))]
            if not active:
                continue
            read+=1
            for pg,content in db.execute("SELECT page,content FROM pages WHERE dataId=?",(buf,)):
                payload=_read_page(content,min(PAGE,n-pg*PAGE))
                for j,row in enumerate(INDEX_ROW.iter_unpack(payload)):
                    for node,p in active:
                        if abs(p[0]-row[0])<=.01 and math.dist(row[:3],p)<=.01:
                            results[node].append(dict(sid=sid,ordinal=ordinal,key=key,index=pg*PAGE+j))
    if total!=expected['placementsInCheckedSectors'] or checked!=expected['sectorsChecked']:
        raise ValueError('Missing placement extents')
    return dict(allSectors=checked,sectorsWithOverlappingBounds=read,withinOneCentimetre=results)


def readout(db,cat,generation,snapshot,stats):
    counts=dict(stats)
    examples=defaultdict(list)
    archive=OUT/('traffic-'+cat+'.jsonl')
    data=archive.with_suffix('.jsonl.tmp')
    grouped=db.execute("""SELECT t.id,t.data,h.data FROM traces t JOIN hits h ON t.id=h.id AND t.catalog=h.catalog
                      WHERE t.catalog=? ORDER BY t.id,h.sid,h.ordinal,h.chunk""",(cat,))
    from itertools import groupby
    summaries=[]
    resources=Counter()
    differing=Counter()
    markerCount=Counter()
    reverse=Counter()
    digest=sha256()
    identity=sha256()
    records=0
    unplaced=[]
    availability={}
    missing={}
    missingIds=set()
    with data.open('wb') as stream, closing(open_readonly(current(HOME,cat))) as source:
        for node,rows in groupby(grouped,key=lambda r:r[0]):
            batch=list(rows)
            trace=json.loads(batch[0][1])
            occurrences=[json.loads(r[2]) for r in batch]
            records+=len(occurrences)
            entry=dict(catalog=cat,generation=generation,snapshot=snapshot,**trace,compiled=occurrences)
            payload=(encode(entry)+'\n').encode()
            digest.update(payload)
            stream.write(payload)
            nodeRefs=trace['nodeRefs']
            targets=trace['placements']
            slots=trace['persistent']
            for item in targets:
                key=item.get('resource')
                if key and key not in availability:
                    availability[key]=bool(source.execute('SELECT 1 FROM providers WHERE k=? LIMIT 1',(key,)).fetchone())
                if key and not availability[key]:
                    missing[key]=item.get('resourceName')
                    missingIds.add(node)
            if not nodeRefs or len(slots)!=1 or not all(row['poseEqual'] for row in targets):
                raise ValueError('Traffic assumptions changed, inspect before publishing')
            labels=sorted({x['nodeRef'] for x in nodeRefs})
            ids=sorted({x['resource'] for x in targets if 'resource' in x})
            flags=sorted({name for t in targets for name in t.get('markings',[])})
            markerCount.update(flags)
            reverse.update(ids)
            for item in targets:
                if 'resource' in item:
                    resources[item['resource']]+=1
            summary=dict(id=node,refs=labels,markings=flags,missing=[k for k in ids if k in missing],
                persistent=compact(slots[0],'key sid ordinal index offset position distanceToPose yaw'),
                placements=[compact(t,'key sid ordinal index chunk offset spot resource resourceName') for t in targets],
                uses=[compact(t,'key sid ordinal chunk offset handleRecord parent parentRecord parentFlag parentFloat53 distance pair')
                      for t in occurrences])
            summaries.append(summary)
            identity.update((encode([node,labels,ids,flags,occurrences[0]['pose']])+'\n').encode())
            abnormal=[x for x in occurrences if 'pair' in x and not x['pair']['complementAt1mm']]
            single=[x for x in occurrences if 'pair' not in x]
            if len(ids)>1:
                differing['differentResourceIds']+=1
            if not targets:
                unplaced.append(node)
            for key,active in (('withoutPlacement',not targets),('nonComplement',abnormal),('missingResource',summary['missing']),
                               ('oneDirection',single),('matched',targets and ids and not (abnormal or single)),
                               ('differentResources',len(ids)>1),('noResource',targets and not ids)):
                if active and len(examples[key])<4:
                    examples[key].append(summary)
    if len(summaries)!=counts['globalIds'] or records!=counts['compiledRecords']:
        raise ValueError('Trace count disagreement')
    counts.update(differentResourceIds=differing['differentResourceIds'],distinctMarkings=len(markerCount),
                  unmatchedPlacementIds=len(unplaced),nonComplementPairs=counts['pairedDirections']-counts['complementAt1mm'],
                  workspotResourceFields=sum(resources.values()),absentResources=len(missing),
                  idsWithMissingResource=len(missingIds),absentResourceFields=sum(resources[k] for k in missing))
    if len(resources)!=counts['distinctResources']:
        raise ValueError('Resource coverage disagreement')
    data.replace(archive)
    nearby=close_placements(cat,snapshot,{r['id']:r['persistent']['position'] for r in summaries
                                         if not r['placements']},counts)
    counts['nearbyPlacements']=sum(map(len,nearby['withinOneCentimetre'].values()))
    evidence=dict(snapshot=snapshot,counts=counts,unplacedIds=unplaced,
            nearbyCheck=nearby,
            absentResources=[dict(key=k,name=missing[k],fieldUses=resources[k],ids=reverse[k]) for k in sorted(missing)],
            traceFile=archive.name,traceSha256=digest.hexdigest(),identitySha256=identity.hexdigest(),
            mostFrequentResources=[dict(key=k,ids=n) for k,n in reverse.most_common(8)],
            mostFrequentMarkings=[dict(name=k,ids=n) for k,n in markerCount.most_common(8)])
    sample=dict(evidence,examples=dict(examples))
    evidence['examples']={k:[dict(globalNodeId=e['id'],compiled=e['uses'][0],placement=(
                               e['placements'][0] if e['placements'] else None)) for e in rows] for k,rows in examples.items()}
    return evidence,sample,b64encode(zlib.compress(encode(summaries).encode(),5)).decode('ascii')


def render():
    meta=json.loads((ROOT/'planning/traffic-analysis.json').read_text('utf8'))
    pack=json.loads((BASE/'traffic-view.json').read_text('utf8'))
    if pack['generation']!=meta['generation'] or any(pack['digests'][k]!=r['traceSha256']
            for k,r in meta['catalogs'].items()):
        raise ValueError('Rebuild the traffic view for the new records')
    page=(ROOT/'tools/traffic.html').read_text('utf8').replace('/*HUD*/',stylesheet())
    page=page.replace('/*META*/',encode(meta).replace('<','\\u003c')).replace('/*ROWS*/',encode(pack['encoded']))
    tmp=OUT/'Traffic.html.tmp'
    tmp.write_text(page,encoding='utf8')
    tmp.replace(OUT/'Traffic.html')


def publish(staged=True):
    state=json.loads((BASE/'current.json').read_text('utf8'))
    catalogData={}
    samples={}
    packed={}
    generation=state['generation']
    source=BASE/('traffic.stage.sqlite' if staged else 'traffic.sqlite')
    if not source.is_file():
        raise ValueError('Missing traffic stage')
    OUT.mkdir(exist_ok=True)
    with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':
            raise ValueError('Invalid traffic index')
        for cat in ('stock251','stock25'):
            snapshot=state['catalogs'][cat]['snapshot']
            rec=db.execute('SELECT summary FROM catalog WHERE catalog=? AND generation=? AND snapshot=?',
                           (cat,generation,snapshot)).fetchone()
            if not rec or current(HOME,cat).stem!=cat+'-'+snapshot:
                raise ValueError('Stale traffic index')
            info,examples,packed[cat]=readout(db,cat,generation,snapshot,json.loads(rec[0]))
            catalogData[cat]=info
            samples[cat]=examples
            print(cat,info['counts'],flush=True)
    meta=dict(generation=generation,version='traffic-1',catalogs=catalogData,
        identityFields=['globalNodeId','uniqueNodeRefSpellings','resourceIds','markings','compiledPose'],
        identitiesEqual=catalogData['stock25']['identitySha256']==catalogData['stock251']['identitySha256'],
        limits='The +36 match is a global node ID cross-check. The +0 scalar is a candidate distance. '
               'The two always-zero words remain uninterpreted. No activation or path choice was observed.')
    sample=dict(meta,catalogs=samples)
    pack=dict(generation=generation,encoded=packed,digests={k:r['traceSha256'] for k,r in catalogData.items()})
    if state!=json.loads((BASE/'current.json').read_text('utf8')):
        raise ValueError('Structural generation changed during publication')
    if staged:
        source.replace(BASE/'traffic.sqlite')
    for path,data in ((ROOT/'planning/traffic-analysis.json',json.dumps(meta,allow_nan=False,indent=2)+'\n'),
                      (OUT/'traffic-analysis.json',json.dumps(sample,allow_nan=False,indent=2)+'\n'),
                      (BASE/'traffic-view.json',encode(pack))):
        tmp=path.with_suffix(path.suffix+'.tmp')
        tmp.write_text(data,encoding='utf8')
        tmp.replace(path)


if __name__=='__main__':
    with exclusive(BASE,'traffic'):
        if '--render' not in sys.argv:
            publish('--stage' in sys.argv)
        if '--index' not in sys.argv:
            render()
