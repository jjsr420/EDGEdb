"""Read pinned workspot links on world pages. Runtime choices remain unobserved."""
from contextlib import closing
import json
from .storage import open_readonly


def _project(row, keys):
    return {key:row[key] for key in keys if key in row}


def _detail(trace, occurrence):
    targets=[_project(v, ('key','sid','ordinal','index','chunk','nodeRef','poseEqual','spot','resource','resourceName',
                          'resourceOffset','markings')) for v in trace['placements']]
    result=dict(globalNodeId=trace['globalNodeId'],persistent=trace['persistent'],placements=targets,
                evidence='Global node ID matched. Archive copies remain separate. Active selection is unknown.')
    if not targets:
        result['nodeRefs']=trace['nodeRefs']
        result['evidence']='Named reference and persistent AI spot only. No placement carries this ID.'
    if occurrence:
        result.update(distanceCandidate=occurrence['distance'],parentFloat53=occurrence['parentFloat53'],
                      directionFlag=occurrence['parentFlag'],pair=occurrence.get('pair'),
                      interpretation='Distance along traffic path inferred from opposite pairs. Units and traversal unverified.')
    return result


def enrich_traffic(home,catalog,snapshot,generation,sid,ordinal,group,rows):
    """Join compiled chunks, handles, AI spot placements and persistence rows by the pinned index."""
    path=home/'structures'/'traffic.sqlite'
    if group not in ('tails','nodes') or not path.is_file():
        return
    with closing(open_readonly(path)) as db:
        if not db.execute('SELECT 1 FROM catalog WHERE catalog=? AND snapshot=? AND generation=?',
                          (catalog,snapshot,generation)).fetchone():
            return
        memo={}
        for row in rows:
            occurrence=None
            if row.get('type')=='AITrafficWorkspotCompiled' or row.get('role')=='workspotHandle':
                chunk=row['values']['targetChunk'] if row.get('role')=='workspotHandle' else row['chunk']
                found=db.execute('SELECT data FROM hits WHERE catalog=? AND sid=? AND ordinal=? AND chunk=?',
                                 (catalog,sid,ordinal,chunk)).fetchone()
                if not found:
                    continue
                occurrence=json.loads(found[0])
                key=occurrence['globalNodeId']
            elif row.get('type')=='worldAISpotNode':
                key=row.get('globalNodeId')
            elif row.get('role') in ('persistentSpot','persistentSpotYaw'):
                key=row['values'].get('globalNodeId')
            else:
                continue
            if key not in memo:
                found=db.execute('SELECT data FROM traces WHERE catalog=? AND id=?',(catalog,key)).fetchone()
                if not found:
                    continue
                memo[key]=json.loads(found[0])
            row['traffic']=_detail(memo[key],occurrence)
            if occurrence and row.get('role')=='unresolved' and 'interpretation' in row['values']:
                row['values']['interpretation']=(
                    'Word at +36 matches the persistent AI spot global node ID. The zero at +32 remains unexplained.'
                    if 'wordAt36' in row['values'] else
                    'The float at +0 is a candidate path distance. The zero at +4 remains unexplained.')
            if not occurrence:
                row['traffic']['compiledUses']=[_project(json.loads(v),('key','sid','ordinal','chunk','offset','parent',
                                  'parentRecord','handleRecord')) for v, in db.execute(
                    'SELECT data FROM hits WHERE catalog=? AND id=? ORDER BY sid,ordinal,chunk',(catalog,key))]
