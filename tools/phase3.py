"""Reconcile the six Phase 3 studies and read their clickable examples through the public API."""
import json,sys
from pathlib import Path
from hashlib import sha256
from contextlib import closing
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.investigations import check, safe_ids, CATALOGS
from edgedb.storage import HOME,published,open_readonly
from edgedb.service import dispatch
from edgedb.hud import stylesheet
from edgedb.evidence import unpack

SOURCES=dict(quests='quest-identities',components='component-contexts',rigs='rig-evidence',
             materials='render-evidence',traffic='traffic-exceptions',animation='animation-semantics')
READERS=dict(quests='QuestIdentities',traffic='TrafficExceptions',animation='AnimationSemantics')
CASES={
 'components':[('attachments','642026419774476157',40,0),('overrides','10193113560071498966',454,0),('parts','10193113560071498966',454,0),('equipment','1925576907472423714',0,1),('loot','948076956119145290',0,3)],
 'rigs':[('components','1925576907472423714',0,1),('bones','1707357870198610305',0,0)],
 'materials':[('materials','17550195990415026491',None,0),('fields','3279866675148157797',0,0),('passes','9714784765942412',0,0)]
}


def cases(paths,cat,record):
    result={}
    for name,examples in CASES.items():
        result[name]=[]
        for group,key,ch,i in examples:
            query=dict(catalog=cat,key=key,group=group)
            if ch is not None:
                query['chunk']=ch
            data=dispatch(paths,'impact',query)
            check(data['snapshot']==record['snapshot'] and data['group']==group,'Stale example')
            row=data['rows'][i]
            check(row['label'] in data['report'],'Missing plain text')
            result[name].append(dict(query=dict(query,focus=i),name=data['name'],record=row))
    a,b,c,e,l=[item['record'] for item in result['components']]
    check(e['slotID'] and e['paramName'] and l['path']=='itemTDBID' and l['value'],'Equipment and loot readback')
    check(a['hostEvidence']['state']=='shared host bone' and b['identityEvidence']['state']=='unique changed identity'
          and c['components'],'Component readback')
    r,s=[item['record'] for item in result['rigs']]
    check(r['skinEvidence']['state']=='linked weighted subset' and r['skinEvidence']['linkedGap']==0
          and s['retargets'] and s['parentIndex']==-1,'Rig readback')
    a,b,c=[item['record'] for item in result['materials']]
    check(a['renderLayout']['ordinalMatch'] and a['renderMask'] and b['parentDifferences'] and c['offsets'],'Material readback')
    return result


def validate(r):
    q,t,a=[r[k]['counts'] for k in ('quests','traffic','animation')]
    c=r['components']
    g=r['rigs']
    m=r['materials']
    p=g['counts']
    x=m['counts']
    check(q['ids']==q['sameOwnerIds']+q['otherNodeIds']+q['cookedOnlyIds'] and q['descriptorHashMatches']==q['descriptorNodeRefs'],'Quest coverage')
    for key in ('slot','part','overrides'):
        check(sum(c[key].values())==c['counts'][key+'Rows'],'Unreconciled '+key)
    check(p['routes']==sum(g['status'].values()) and p['missingNameRoutes']==sum(g['previous']['missing names'].values())
          and p['rigBones']==p['parentEdges']+p['rootBones'],'Rig coverage')
    check(x['meshes']==p['meshObjects'] and x['chunks']==p['renderChunks']==sum(m['renderMasks'].values())
          and x['divergentEdges']==x['allDifferentNamesReplaced']+x['differencesRemain']==sum(i['uses'] for i in m['parents'])
          and x['baseEdges']==x['oneTemplateLayout']+x.get('severalTemplateLayouts',0)+x['incompleteChains'],'Material census')
    check(t['lengthOnly']+t['anchorOnly']+t['both']==t['exceptions']==t['explainedWithin1mm']
          and t['threeMetreMatches']==t['compiledUses'] and t['maxUnexplained']<.001,'Traffic geometry')
    check(a['groupsWithCoexistingAlternatives']==a['competingGroups'] and a['neverListedWithSpatialSupport']<=a['neverListed']
          and a['unsupportedNavigationLinks']+a['authoredPositionLinks']==a['matchedCoordinates'],'Navigation census')


def collect():
    base=HOME/'structures'
    active=json.loads((base/'current.json').read_bytes())
    paths=published(HOME)
    out=dict(version='phase3-1',generation=active['generation'],sources=SOURCES,readers=READERS,
             receiptHashes={},detailsHashes={},catalogs={})
    for cat in CATALOGS:
        out['catalogs'][cat]=dict(snapshot=active['catalogs'][cat]['snapshot'])
    for name,stem in SOURCES.items():
        raw=(ROOT/'planning'/(stem+'.json')).read_bytes()
        receipt=json.loads(raw)
        check(receipt['generation']==out['generation'],'Stale '+stem)
        out['receiptHashes'][name]=sha256(raw).hexdigest()
        if name in READERS:
            check((ROOT/'artifacts'/(READERS[name]+'.html')).is_file(),'Missing '+name+' reader')
            digest=sha256((ROOT/'artifacts'/(stem+'.json')).read_bytes()).hexdigest()
            check(receipt.get('detailsSha256',digest)==digest,'Stale '+stem+' records')
            out['detailsHashes'][name]=digest
        for cat,r in out['catalogs'].items():
            item=receipt['catalogs'][cat]
            check(item['snapshot']==r['snapshot'],'Incorrect build '+stem)
            r[name]=item
    parents=(ROOT/'planning/chain-gaps.json').read_bytes()
    out['receiptHashes']['chainGaps']=sha256(parents).hexdigest()
    gaps=json.loads(parents)
    check(gaps['generation']==out['generation'],'Stale material chain details')
    for cat,r in out['catalogs'].items():
        r['chainGaps']=gaps['catalogs'][cat]
        check(r['chainGaps']['snapshot']==r['snapshot'] and
              sum(t['fields'] for t in r['chainGaps']['targets'])==r['materials']['counts']['incompleteChains'],'Missing parents')
        for extra,stem in [('spellings','rig-spellings'),('equipment','equipment')]:
            raw=(ROOT/'planning'/(stem+'.json')).read_bytes()
            related=json.loads(raw)
            out['receiptHashes'][extra]=sha256(raw).hexdigest()
            r[extra]=related['catalogs'][cat]
            check(related['generation']==out['generation'] and r[extra]['snapshot']==r['snapshot'],'Stale '+stem)
        check(r['spellings']['counts']['routes']==r['rigs']['counts']['gapAudits'],'Missing rig spellings')
        equip=r['equipment']
        e=equip['counts']
        candidates={v['slotID'] for v in equip['spellings']}
        check(e['params']==sum(v['uses'] for v in equip['pairs']) and e['spelledIDs']==len(candidates)
              and e['spelledRows']==sum(v['uses'] for v in equip['pairs'] if v['slotID'] in candidates),'Equipment census')
        validate(r)
        r['cases']=cases(paths,cat,r)
        with closing(open_readonly(base/'render.sqlite')) as db:
            r['copies']=[]
            for key,blob in db.execute('select k,data from parents where cat=? order by k',(cat,)):
                parent=unpack(blob)
                for p in parent['providers']:
                    for field in ('values','offsets'):
                        p[field]={n:p[field].get(n) for n in parent['differences']}
                r['copies'].append(parent)
            check(len(r['copies'])==r['materials']['counts']['differentInstanceIds'],'Incomplete parent comparison')
    for name,stem in {**SOURCES,'chainGaps':'chain-gaps','spellings':'rig-spellings','equipment':'equipment'}.items():
        check(sha256((ROOT/'planning'/(stem+'.json')).read_bytes()).hexdigest()==out['receiptHashes'][name],
              stem+' changed during assembly')
    check(json.loads((base/'current.json').read_bytes())==active,'Generation changed during assembly')
    return safe_ids(out)


def main():
    data=collect()
    raw=json.dumps(data,allow_nan=False,separators=(',',':')).replace('<','\\u003c')
    html=(ROOT/'tools/phase3.html').read_text('utf8').replace('/*HUD*/',stylesheet()).replace('/*DATA*/',raw)
    for path,s in [(ROOT/'artifacts/Phase3.html',html),(ROOT/'planning/phase3.json',json.dumps(data,indent=2,allow_nan=False)+'\n')]:
        if '--check' in sys.argv:
            check(path.read_text('utf8')==s,'Rebuild '+str(path))
        else:
            stage=path.with_suffix(path.suffix+'.tmp')
            stage.write_text(s,encoding='utf8',newline='\n')
            stage.replace(path)
    print('Phase 3 · 6 studies, 2 catalogs, 20 API readbacks, 88 material comparisons verified')


if __name__=='__main__':
    main()
