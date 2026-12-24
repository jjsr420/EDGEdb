"""Check animation evidence against the published raw structural and smart pages."""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.query import Reader
from edgedb.receipts import save_receipt
from edgedb.storage import HOME,open_readonly,current
from edgedb.structures import Objects,_imports
from edgedb.smart import require,unpack
from tools.animation_analysis import CATS,BASE,exact_pair,motion_signature,project_points


def audit(catalog,reader,folder,idx,smart,detail,summary):
    require(detail['snapshot']==summary['snapshot']==reader.info['snapshot'],'Stale source catalog')
    checked=Counter()
    stored={}
    documents={}
    claimed={}
    def smart_map(x):
        copy=(x['key'],x['sid'],x['ordinal'])
        if copy not in stored:
            row=smart.execute("""SELECT m.data FROM maps m JOIN owners o ON m.sha=o.sha
                             WHERE o.catalog=? AND o.k=? AND o.sid=? AND o.ordinal=?""",(catalog,*copy)).fetchone()
            require(row,'Missing smart owner')
            stored[copy]=unpack(row[0])
        return stored[copy]
    for p in detail['pairs']:
        title,key=p['animation'],p['set']
        require((title,key) not in claimed,'Duplicate pair')
        claimed[title,key]=p
        source,=p['sourceEntries']
        owner=key,source['sid'],source['ordinal']
        if owner not in documents:
            doc=reader.db.execute('SELECT sha FROM inspections WHERE k=? AND sid=? AND ordinal=?',owner).fetchone()
            objects=Objects(folder,idx,doc)
            links={(owner,path,dest,at) for dest,owner,path,at in objects.handles}
            roots={(dest,at) for dest,owner,path,at in objects.handles if owner==0 and path.startswith('animations[')}
            fields=[f for f in objects.fields(0) if f[0]=='rig' and f[4]=='import']
            field,=fields
            rig=_imports(reader,key,source)[field[6]]['target']
            documents[owner]=objects,links,roots,rig,field[2]
        objects,links,roots,rig,at=documents[owner]
        require((source['entryChunk'],source['rootOffset']) in roots and
                (source['entryChunk'],'animation',source['chunk'],source['handleOffset']) in links,
                'Source handle locations changed')
        require(objects.objects[source['chunk']][4]==source['offset'] and
                [f[5] for f in objects.fields(source['chunk']) if f[0]=='name']==[title],
                'Wrong source animation')
        require((source['rig'],source['rigOffset'])==(rig,at) and reader.name(rig) in p['rigs'],
                'Mismatched direct rig import')
        checked['confirmedSourceEntries']+=1
        if p['counts'].get('externalProperties'):
            require(len({(c['sid'],c['ordinal']) for c in p['examplesInCityDatabase']})==2,
                    'Missing world database')
            checked['vehicleRoles.'+','.join(sorted(p['rigAssociations']))]+=1
            checked['vehicleTypes.'+','.join(sorted(p['clipTypes']))]+=1
            for variables in p['overrideVariables']:
                checked['vehicleVariables.'+'+'.join(variables)]+=1
            for c in p['examplesInCityDatabase']:
                record=smart_map(c)['clips'][c['clip']]
                require((record['title'],record['target'],record['offset'])==(title,key,c['offset']) and
                        motion_signature(record)==(p['motionDigests'][0],p['payloadDigests'][0]),
                        'Wrong global animation example')
                checked['readBackCityClips']+=1
    uses={}
    for r in detail['rows']:
        doc=smart_map(r)
        props=doc['properties']
        if r['key'] not in uses:
            uses[r['key']]=project_points(doc)
        prop=props[str(r['propertyId'])]
        point=r['pointExample']
        node=doc['smart'][point['node']]
        require(not doc['clips'] and not doc['rigs'] and not prop['clipCandidates'],'Unexpected local database')
        require((r['animation'],r['set'])==exact_pair(prop) and prop['sourceAnimsetOffset']==r['offset'] and
                doc['patterns'][node['pattern']][point['point']]==r['propertyId'] and
                node['pointStart']+point['point']==point['index'] and
                node['propertyOffset']+2*point['point']==point['offset'] and
                uses[r['key']][r['propertyId']]==r['points'],'Wrong vehicle point')
        require(claimed[exact_pair(prop)]['sourceEntries']==r['sourceEntries'],'Vehicle source entry changed')
        checked['vehicleProperties']+=1
        checked['vehiclePoints']+=r['points']
    require(checked['vehicleProperties']==summary['externalProperties'] and
            checked['vehiclePoints']==summary['externalPoints'] and
            checked['confirmedSourceEntries']==summary['distinctPairs'],'Incomplete verification')
    return dict(snapshot=reader.info['snapshot'],**checked)


def main(check=False):
    raw=(ROOT/'artifacts/animation-analysis.json').read_bytes()
    detail=json.loads(raw)
    report=json.loads((ROOT/'planning/animation-analysis.json').read_text('utf8'))
    generation=json.loads((BASE/'current.json').read_text('utf8'))['generation']
    require(sha256(raw).hexdigest()==report['detailsSha256'] and
            report['generation']==detail['generation']==generation,'Animation evidence changed')
    folder=BASE/generation
    output=dict(generation=generation,detailsSha256=report['detailsSha256'],catalogs={})
    with closing(open_readonly(folder/'index.sqlite')) as index,closing(open_readonly(BASE/'smart.sqlite')) as smart:
        for c in CATS:
            with Reader(current(HOME,c)) as reader:
                output['catalogs'][c]=audit(c,reader,folder,index,smart,detail['catalogs'][c],report['catalogs'][c])
                print(c,output['catalogs'][c]['confirmedSourceEntries'],'sources verified')
    a,b=({(p['animation'],p['set']):p['payloadDigests'] for p in detail['catalogs'][c]['pairs']} for c in CATS)
    output['sameMotionGateAndBone']=sum(a[k]==b[k] for k in a.keys() & b.keys())
    save_receipt(ROOT/'planning/animation-checks.json',
                 (json.dumps(output,indent=2)+'\n').encode(),check=check)
    if check: print('planning/animation-checks.json matches.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='recompute and compare without writing')
    main(parser.parse_args().check)
