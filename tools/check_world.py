"""Reconcile deep coverage and verify an exact two-way route per snapshot."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.query import Reader
from edgedb.receipts import save_receipt
from edgedb.storage import HOME,current
from edgedb.world import world
from edgedb.smart import require
from edgedb.structures import bindings

FILES=('structures','smart-objects','smart-checks','sector-nodes','sector-tails',
       'sector-targets','sector-gaps','workspots')
DRONE='depot:16276890957210087814'


def audit_grid(catalog, snapshot, generation, grid, expected):
    """Recount published cells and verify the position of each source example."""
    size, layers = grid['cellSize'], grid['layers']
    require(size == 128 and layers == ['placements','cover','shooting','other'], 'Changed grid schema')
    build, = [b for b in grid['builds'] if b['catalog']==catalog]
    require(build['snapshot']==snapshot and build['generation']==generation, 'Stale world grid')
    require(not build['unplaced'] and build['counts']==expected, 'Unreconciled grid counts')
    from math import floor
    totals=Counter()
    groups={}
    for group,rows in build['worlds'].items():
        counts=Counter()
        seen=set()
        for x,y,*row in rows:
            require(len(row)==8 and (x,y) not in seen, 'Duplicate or malformed grid cell')
            seen.add((x,y))
            for i,name in enumerate(layers):
                n,example=row[i],row[i+4]
                require(isinstance(n,int) and n>=0 and bool(n)==(example is not None), 'Missing grid example')
                counts[name]+=n
                if n:
                    _,_,_,_,px,py,_=example
                    require((floor(px/size),floor(py/size))==(x,y),'Misplaced grid example')
        totals.update(counts)
        groups[group]=dict(cells=len(seen),**counts)
    require(dict(totals)==expected,'World totals disagree with published grid')
    return dict(cellSize=size, bySpaceAndArchive=groups, unplaced=build['unplaced'])


def check(catalog,receipts,grid):
    base,smart,checks,node,tail,targets,gaps,works=[s['catalogs'][catalog] for s in receipts]
    slots=receipts[5]['slotCoverage'][catalog]
    gen=receipts[0]['generation']
    require(all(s.get('generation',gen)==gen and s['catalogs'][catalog].get('generation',gen)==gen and
                s['catalogs'][catalog]['snapshot']==base['snapshot'] for s in receipts),'Stale world receipt')
    types={r['root']:r for r in base['classes']}
    a,b=types['gameSmartObjectsCompiledResource'],types['worldStreamingSector']
    require(smart['checked']==checks['checked']==a['decoded'] and
            smart['inputBytes']==smart['decodedBytes']==a['unknownBytes'] and
            smart['records']==smart['members']==smart['cover']+smart['shooting']+smart['other'] and
            smart['points']==smart['pairedPoints'] and not any(smart[k] for k in
                ('sequenceGaps','transformGaps','propertyGaps','unknownBytes')),'Incomplete point coverage')
    require(node['checked']==node['decoded']==b['decoded']==tail['checked']==targets['checked']==smart['sectors']
            and node['linked']==node['records'] and node['globalIds']==node['resolvedNodeRefs']
            and node['external']['unresolvedUses']==gaps['uses'] and
            node['external']['absent']==gaps['targets'],'Incomplete sector coverage')
    require(tail['priorUnknownBytes']==b['unknownBytes']==tail['sourceBytes']+tail['inferredBytes']+tail['unknownBytes']
            and works['originalUnknownBytes']==tail['unknownBytes'] and works['records']==works['linked']
            and slots['nonzero']+slots['empty']==targets['occurrences'],'Sector interval mismatch')
    with Reader(current(HOME,catalog)) as reader:
        require(reader.info['snapshot']==base['snapshot'],'Changed catalog')
        def read(source,group,**kwargs):
            return world(reader,HOME,source['key'],group=group,sid=source['sid'],ordinal=source['ordinal'],**kwargs)
        sector=smart['sectorExample']
        example=smart['example']
        field=read(sector,'links',chunk=sector['chunk'])['rows'][0]
        require(field['target']==example['key'] and field['offset']==sector['offset'],'Wrong smart link')
        parents=read(example,'links')['rows']
        require(any((r['target'],r['sid'],r['ordinal'],r['chunk'])==
                    (sector['key'],sector['sid'],sector['ordinal'],sector['chunk']) for r in parents),'Wrong sector')
        placement=read(sector,'nodes',chunk=sector['chunk'])['rows'][0]
        require(placement['type']=='worldCompiledSmartObjectsNode','Wrong placement owner')
        cover=read(example,'smart')['rows'][0]
        point=read(example,'points',chunk=cover['chunk'])['rows'][0]
        clip_index,=point['property']['clipCandidates']
        clip=read(example,'clips',offset=clip_index)['rows'][0]
        require(point['title']==clip['title'] and point['target']==clip['target'] and
                point['transform'] is not None,'Wrong motion match')
        unresolved=[r for r in bindings(reader,HOME,DRONE)['matches'] if r.get('worldGroup')=='rigs']
        require(len(unresolved)==checks['animationAbsent']==6 and
                not reader.db.execute('SELECT 1 FROM providers WHERE k=?',(DRONE,)).fetchone(),
                'Unmatched animation set changed')
        require(reader.name(DRONE)==r'base\animations\vehicle\special\drone_base.anims','Drone path changed')
        for r in unresolved:
            rig=read(dict(r,key=r['source']),'rigs',offset=r['worldEntry'])['rows'][0]
            require(any(x['offset']==r['offset'] and x['target']==DRONE for x in rig['animationSets']),
                    'Drone binding readback mismatch')
        for target,group,expected in [('depot:3811412219843576991','tails',217),('depot:284819763279621','nodes',None)]:
            cursor=None
            rows=[]
            for _ in range(100):
                result=bindings(reader,HOME,target,cursor)
                rows.extend(r for r in result['matches'] if r.get('worldGroup')==group)
                cursor=result['nextCursor']
                if not cursor:
                    break
            require(rows and not cursor and (expected is None or len(rows)==expected),'Reverse page lost')
            require(len({(r['sid'],r['ordinal'],r['offset']) for r in rows})==len(rows),'Repeated reverse row')
            for r in (rows[0],rows[-1]):
                item=read(dict(r,key=r['source']),group,offset=r['worldEntry'])['rows'][0]
                require(item['target']==target and item['chunk']==r['chunk'] and
                        (item['targetOffset'] if group=='tails' else item['offset']+104)==r['offset'],
                        'Reverse source mismatch')
        w=works['example']
        words=read(w,'tails',chunk=w['chunk'])['rows']
        owner=words[0]['values']['trafficParents'][0]
        handle=read(w,'tails',offset=owner['handleRecord'])['rows'][0]
        require(handle['values']['targetChunk']==w['chunk'] and handle['offset']==owner['handleOffset'],
                'Workspot handle mismatch')
        route=dict(sector=sector,sectorPath=reader.name(sector['key']),placement=placement['index'],
                   placementOffset=placement['offset'],smart=example,smartPath=reader.name(example['key']),
                   node=cover['index'],owner=cover['chunk'],pointCount=cover['pointCount'],
                   property=point['propertyId'],transform=point['transformId'],clip=clip_index,
                   animation=clip['title'],set=clip['target'],setPath=clip['targetName'])
    layers=dict(placements=node['records'],cover=smart['cover'],shooting=smart['shooting'],other=smart['other'])
    return dict(snapshot=base['snapshot'],smartResources=smart['checked'],sectors=node['checked'],
                counts=dict(**layers,linkedPlacements=node['linked'],globalIds=node['globalIds'],
                            sectorRecords=tail['records'],workspots=works['linked'],smartNodes=smart['records'],
                            pairedPointOccurrences=smart['pairedPoints'],motionSamples=smart['samples'],
                            sectorSmartFields=smart['sectorLinks'],sectorSmartIds=smart['linkedIDs'],
                            smartIds=smart['distinctIDs'],nonzeroSectorTargets=slots['nonzero']),
                atlas=audit_grid(catalog,base['snapshot'],gen,grid,layers),
                exceptions=dict(sectorsWithUnknownBytes=tail['partial'],externalPlacementIds=gaps['targets'],
                                externalPlacementUses=gaps['uses'],cookedTargetIds=slots['distinctAbsentNonzero'],
                                cookedTargetUses=slots['absentNonzero'],emptySlots=slots['empty'],
                                missingSectorSmartIds=smart['absentIDs'],missingLocalClips=checks['missingLocalClip'],
                                externalClipCandidates=checks['propertiesWithExternalCandidate'],
                                animationSetIdsAbsent=checks['animationAbsentIDs'],
                                animationSetFieldsAbsent=checks['animationAbsent'],
                                unmatchedOptionalIds=checks['auxiliaryAbsentIDs']),
                coverage=dict(originalUnknownBytes=a['unknownBytes']+b['unknownBytes'],
                              sourceLayoutBytes=smart['decodedBytes']+tail['sourceBytes'],
                              inferredLayoutBytes=tail['inferredBytes'],uninterpretedBytes=tail['unknownBytes'],
                              separatePlacementBytes=node['decodedBytes']),
                example=route,unmatchedRigSet=DRONE,unmatchedRigFields=unresolved,
                limits='Physical copies count separately. Byte framing does not prove semantics, instance selection or active behavior.')


def main(check_only=False):
    evidence=[json.loads((ROOT/'planning'/(name+'.json')).read_text('utf8')) for name in FILES]
    grid=json.loads((ROOT/'artifacts/world-grid.json').read_text('utf8'))
    report=dict(version='world-1',generation=evidence[0]['generation'],catalogs={})
    for catalog in ('stock25','stock251'):
        report['catalogs'][catalog]=check(catalog,evidence,grid)
        print(catalog,'verified',report['catalogs'][catalog]['coverage'])
    save_receipt(ROOT/'planning/world.json',json.dumps(report,indent=2,allow_nan=False)+'\n',
                 check=check_only)
    if check_only: print('planning/world.json matches.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='recompute and compare without writing')
    main(parser.parse_args().check)
