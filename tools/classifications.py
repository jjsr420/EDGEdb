"""Publish a deduplicated game-only classification index and the offline EDGE reader."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys,json,argparse
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.classification import CAT,PLAN,OUT,LABELS,PRIORITY,classify,queue
from edgedb.inkatlas import classification_reason
from edgedb.widgetdeps import classification_reason as widget_reason, select_keys
from edgedb.mesh_proxies import classification_reason as mesh_reason
from edgedb.cache_refs import classification_reason as cache_reason
from edgedb.parent_materials import classification_reason as parent_reason
from edgedb.remaining_traces import classification_reason as remaining_reason
from edgedb.appearances import classification_reason as appearance_reason
from edgedb.storage import HOME,current
from edgedb.names import depot_id
from edgedb.hud import stylesheet
from tools.re_record_lookup import need,EXE_SHA
PAGE=ROOT/'artifacts/Classifications.html'
STUDIES=('fresh-imports','fresh-install','re-record-lookup','fresh-records','classify-imports',
         'classify-physical','classify-anims','classify-json','classify-resources','lipsync-twins',
         'trace-inkatlas','trace-widgetdeps','trace-mesh-proxies','trace-cache-refs',
         'trace-parent-materials','trace-anims-selection','trace-appearances','trace-remaining',
         'p4-cpo-items','p4-triage-findings','p4-r1-lipsync-observation','p4-r1-material-sweep','p4-r1-proxy-gates','p4-r1-atlas-observation','p4-r1-atlas-consumers')
SCOPE=('Stock PC 2.51 only. Flags overlap. A missing direct provider can coexist with a handled miss or another path. '
       'Risk marks a concrete exposure for review. Retained metadata marks placement values that no archive import requests. '
       'Runtime selection, visible failure and author intent remain unverified except where a pinned live observation states otherwise: the lip-sync map selector resolution was observed live (docs/P4_R1_OBSERVATION_LIPSYNC.md).')


def data():
    meta=json.loads((HOME/'structures/current.json').read_bytes())
    snapshot=meta['catalogs'][CAT]['snapshot']
    need(current(HOME,CAT).stem==CAT+'-'+snapshot,'Wrong catalog')
    sources={}
    studies={}
    for name in STUDIES:
        raw=(PLAN/(name+'.json')).read_bytes()
        sources[name]=dict(file=name+'.json',sha256=sha256(raw).hexdigest())
        item=studies[name]=json.loads(raw)
        need(item['catalog']==CAT and item['snapshot']==snapshot and item.get('generation',meta['generation'])==meta['generation'],
             'Different stock snapshot in '+name)
    fresh=studies['fresh-imports']
    before=studies['fresh-install']
    need(before['gameExecutable']==EXE_SHA==studies['classify-resources']['native']['sha256'] and
         before['sources']['fresh-imports']==sources['fresh-imports'] and before['files']['match']==60,'Stale comparison')
    external={x['key']:x for x in fresh['missing']}
    physical={x['key']:x for x in fresh['physical']}
    union=external.keys()|physical.keys()
    need((len(external),len(physical),len(union))==(26185,1412,27530),'Inventory changed')
    donor={r['key']:r for r in before['vendor']}
    traces=studies['classify-imports']
    need(traces['byID'].keys()==external.keys(),'Wrong trace population')
    need(donor.keys()=={k for k,v in physical.items() if 'pilot' in v['groups']},'Wrong donor cohort')
    for study,population in (
        ('classify-physical',physical.keys()-donor.keys()),
        ('classify-anims',{k for k,r in external.items() if r['kind']=='anims'}),
        ('classify-json',{k for k,r in external.items() if r['kind']=='json'}),
        ('classify-resources',{k for k,r in external.items() if r['kind'] not in ('json','anims')}),
        ('lipsync-twins',{k for k,r in external.items() if r['kind']=='anims'}),
        ('trace-inkatlas',{k for k,r in external.items() if r['kind']=='inkatlas'}),
        ('trace-widgetdeps',set(select_keys({k:external[k] for k in external},traces))),
        ('trace-appearances',{k for k,r in external.items() if r['kind']=='app'}),
        ('trace-anims-selection',{k for k,r in external.items() if r['kind']=='anims'})):
        need(studies[study]['byID'].keys()==population,'Coverage drift '+study)
    need(set(studies['trace-remaining']['byID'])<=union,'Unknown remaining resource key')
    need({k for k,r in studies['trace-remaining']['byID'].items() if r['kind']=='app'}==
         set(studies['trace-appearances']['byID']),'Remaining appearance coverage differs')
    swaps={r['source']:r for r in before['contentSwaps']['overlap']}
    literal=studies['classify-resources']['keyOffsets']
    resources=[]
    for k in sorted(union):
        x=external.get(k,{})
        p=studies['classify-physical']['byID'].get(k,{})
        tr=traces['byID'].get(k)
        name=x.get('path') or p.get('path') or donor.get(k,{}).get('path')
        basis='import' if x else 'typed donor' if k in donor else p.get('pathBasis') or ('indexed' if name else 'unknown')
        if name:need('depot:'+depot_id(name)==k,'Different key for '+name)
        kind=x.get('kind') or (name.rsplit('.',1)[-1].lower() if name and '.' in name else p.get('kind','unnamed'))
        links=[]
        reasons=[]
        tags=set()
        field=owner=None
        if tr:
            s=tr['slots'][0]
            field=s[6][0][1]+'.'+s[6][0][2]
            owner=traces['owners'].get(s[0]) or s[0]
            links.append('classify-imports')
            nameOfStudy={'anims':'classify-anims','json':'classify-json'}.get(kind,'classify-resources')
            row=studies[nameOfStudy]['byID'][k]
            wd=studies['trace-widgetdeps']['byID'].get(k)
            links.append(nameOfStudy)
            if kind!='inkatlas' and wd is None:
                reasons.append(row['reason'])
            tags.update(row['flags'])
            if kind=='inkatlas':
                ta=studies['trace-inkatlas']['byID'][k]
                links.append('trace-inkatlas')
                tags.add('risk')
                reasons.append(classification_reason(ta))
            if 'atlas_base_milit' in name:
                live=studies['p4-r1-atlas-observation']
                links.append('p4-r1-atlas-observation')
                tags.discard('risk')
                tags.discard('conditional')
                tags.add('handled')
                reasons.append(live['reason'])
            cr_row=studies['classify-resources']['byID'].get(k,{})
            if ('atlas bindings' in row['reason'] and k in studies['p4-r1-atlas-consumers']['consumers']
                    and not row['reason'].startswith('0 of')):
                live=studies['p4-r1-atlas-consumers']
                links.append('p4-r1-atlas-consumers')
                tags.discard('risk')
                tags.discard('conditional')
                tags.add('handled')
                reasons.append(live['reason'])
            if wd is not None:
                links.append('trace-widgetdeps')
                tags.add('risk')
                reasons.append(widget_reason(wd))
            mp=studies['trace-mesh-proxies']['byID'].get(k)
            if mp is not None:
                links.append('trace-mesh-proxies')
                tags.add('risk')
                reasons.append(mesh_reason(mp))
            if kind=='anims':
                tw=studies['lipsync-twins']['byID'][k]
                as_row=studies['trace-anims-selection']['byID'][k]
                links.append('lipsync-twins')
                links.append('trace-anims-selection')
                if tw['twin']:
                    if tw['revision']:
                        reasons.append('A supplied localized twin exists for the same scene stem and actor. The English map requests it at the same-stem current scene with the same voice tag, while a versions folder scene here stores the legacy path.')
                    elif tw['cls']=='unmapped-twin':
                        reasons.append('A supplied localized twin exists for the same scene stem and actor, with no stored English map row.')
                twin_evidence=dict(cls=tw['cls'],twin=tw['twin'],mapRows=tw['mapRows'],covered=tw['covered'],
                                   revision=tw['revision'],other=tw['other'],versionEvidence=tw['versionEvidence'])
                anim_exposure=dict(tier=as_row['tier'],hasEvents=as_row['hasEvents'],
                                   collisionCount=as_row['collisionCount'],versionEvidence=as_row['versionEvidence'])
                if tw['twin'] and row['reason'].split('. ')[0].startswith('No English map match'):
                    live=studies['p4-r1-lipsync-observation']
                    links.append('p4-r1-lipsync-observation')
                    tags.discard('risk')
                    tags.discard('conditional')
                    tags.add('handled')
                    reasons.append(live['reason'])
        if p:
            links.append('classify-physical')
            tags.update(p['flags'])
            if p['kind']=='origin':
                need(p['group']=='world' and p['uses']>0 and not p['flags'] and not x,'Placement metadata changed')
                tags.add('metadata')
                reasons.append('Placement source metadata, not an archive import.')
            reasons.append(p['reason'])
            mp_p=studies['trace-mesh-proxies']['byID'].get(k)
            if mp_p is not None and 'trace-mesh-proxies' not in links:
                links.append('trace-mesh-proxies')
                tags.add('risk')
                reasons.append(mesh_reason(mp_p))
            cr_p=studies['trace-cache-refs']['byID'].get(k)
            if cr_p is not None:
                links.append('trace-cache-refs')
                if cr_p['hasOwner']:
                    tags.add('risk')
                reasons.append(cache_reason(cr_p))
            pm_p=studies['trace-parent-materials']['byID'].get(k)
            if pm_p is not None:
                links.append('trace-parent-materials')
                if pm_p['cls']=='assigned-mesh-slot':
                    tags.add('risk')
                reasons.append(parent_reason(pm_p))
            example=p.get('example') or {}
            if isinstance(example,dict):
                owner=owner or example.get('name') or example.get('label') or example.get('ownerName')
                field=field or example.get('field')
        if k in donor:
            analysis=donor[k]['analysis']
            links.append('fresh-install')
            reasons.insert(0,analysis['text'])
            tags.update(['handled','risk'])
        cr_reason=studies['classify-resources']['byID'].get(k,{}).get('reason','')
        if (not cr_reason.startswith('0 of')
                and 'material overrides have a supplied ancestor value for the same parameter' in cr_reason):
            live=studies['p4-r1-material-sweep']
            links.append('p4-r1-material-sweep')
            tags.discard('risk')
            tags.add('handled')
            reasons.append(live['reason'])
        owner_low=(owner or '').lower()
        if kind=='mesh' and owner_low.endswith('.app') and ('gate' in owner_low or 'shutter' in owner_low):
            live=studies['p4-r1-proxy-gates']
            links.append('p4-r1-proxy-gates')
            tags.discard('risk')
            tags.add('handled')
            reasons.append(live['reason'])
        if False:
            live=studies['p4-r1-material-sweep']
            live=studies['p4-r1-material-sweep']
            links.append('p4-r1-material-sweep')
            tags.discard('risk')
            tags.add('handled')
            reasons.append(live['reason'])
        rem=studies['trace-remaining']['byID'].get(k)
        ap=studies['trace-appearances']['byID'].get(k)
        if rem is not None:
            links.append('trace-remaining')
            if rem['hasReference']:
                tags.add('risk')
            if ap is None:
                reasons.append(remaining_reason(rem))
        if ap is not None:
            links.append('trace-appearances')
            tags.add('risk')
            reasons.append(appearance_reason(ap))
        reason=' '.join(dict.fromkeys(reasons))
        need(bool(reason),'Unexplained data omission')
        result=dict(key=k,group='resources',kind=kind,path=name,pathBasis=basis,
                    **classify(tags),reason=reason,studies=links,
                    slots=x.get('uses',0),fields=sum(len(s[6]) for s in tr['slots']) if tr else 0,
                    cohorts=physical.get(k,{}).get('groups',[]))
        if field:result['field']=str(field)
        if owner:result['owner']=str(owner)
        if k in literal:result['imageFileOffsets']=literal[k]
        if k in swaps:result['contentSwap']=swaps[k]
        if tr and kind=='anims':
            result['lipsyncTwin']=twin_evidence
            result['animExposure']=anim_exposure
        if tr:
            result['syncSlots']=sum(s[5]==0 for s in tr['slots'])
            result['groups']=tr['groups']
        if p:result['physicalKind']=p['kind']
        resources.append(result)
    records=[]
    for x in before['sharedRecordIDs']:
        state=x['callerEvidence']
        if state=='class prefix':
            reason='The engine builds a class field key independently of the record directory. Typed getters can return empty when the record is absent.'
            flags=['class','handled']
        elif state=='unlisted':
            reason='Fields exist in both caches. No path from a listed record was found. Selection and the effective record class are unknown.'
            flags=[]
        else:
            reason=('A listed record refers to this ID directly.' if state=='listed' else 'A listed caller reaches this ID through another unlisted target.')
            reason+=' Fields survive in both editions. The candidate typed getter can return an empty handle on a miss. Its invocation here remains unproven.'
            flags=['risk']
        rec_studies=['fresh-records','re-record-lookup']
        finding=None
        for study_name in ('p4-cpo-items','p4-triage-findings'):
            hit=next((r for r in studies[study_name]['records'] if r['id']==x['id']),None)
            if hit is not None:
                finding=(study_name,hit['reason'])
                rec_studies.append(study_name)
        rem_rec=studies['trace-remaining']['recordsByID'].get('tdb:'+x['id'])
        if rem_rec is not None:
            rec_studies.append('trace-remaining')
            reason=rem_rec['reason']
        if finding is not None:
            flags=['handled']
            reason=finding[1]
        records.append(dict(key='tdb:'+x['id'],id=x['id'],path=x['name'],pathBasis='record candidate',
           group='records',kind=x['candidate'] or 'untyped',slots=x['uses'],fields=x['fields'],reason=reason,
           studies=rec_studies,**classify(flags,True)))
    need(len(records)==len({x['key'] for x in records})==24,'Wrong record population')
    close=json.loads((PLAN/'owner-close-2026-12-23.json').read_bytes())
    need(close['schema']=='edgedb.owner-close.1' and close['closedBy']=='owner' and close['closedOn']=='2026-12-23','Owner-close record invalid')
    sources['owner-close-2026-12-23']=dict(file='owner-close-2026-12-23.json',
        sha256=__import__('hashlib').sha256((PLAN/'owner-close-2026-12-23.json').read_bytes()).hexdigest())
    studies['owner-close-2026-12-23']=close
    sys.path.insert(0,str(ROOT))
    from tools.close_dispositions import disposition
    closed_n=0
    for r in resources+records:
        if queue(r)!='explained':
            r['flags']=list(dict.fromkeys(r['flags']+['closed']))
            r['primary']=next(k for k in PRIORITY if k in set(r['flags']))
            r['studies']=list(dict.fromkeys(r['studies']+['owner-close-2026-12-23']))
            r['reason']=r['reason']+' '+disposition(r)
            closed_n+=1

    def counts(rows):
        for r in rows:r['review']=queue(r)
        review=Counter(r['review'] for r in rows)
        review['open']=len(rows)-review['explained']
        return dict(ids=len(rows),review=review,primary=Counter(x['primary'] for x in rows),
             flags=Counter(f for x in rows for f in x['flags']),slots=sum(x['slots'] for x in rows),
             fields=sum(x['fields'] for x in rows),kinds=Counter(x['kind'] for x in rows))
    totals=dict(resources=counts(resources),records=counts(records),overlap=len(external.keys()&physical.keys()),
                physicalOnly=len(physical.keys()-external.keys()),imports=len(external))
    need(totals['resources']['slots']==41701 and totals['resources']['fields']==66884 and
         totals['records']['slots']==57 and totals['records']['fields']==1277,'Binding totals changed')
    result=dict(schema='edgedb.classifications.1',catalog=CAT,snapshot=snapshot,generation=meta['generation'],
        build=fresh['build'],scope=SCOPE,labels=LABELS,priority=list(PRIORITY),counts=totals,
        ownerClose=dict(closed=closed_n,closedBy=close['closedBy'],closedOn=close['closedOn']),
        sources=sources,resources=resources,records=records)
    return result,studies


def write(out,blob,check):
    if check:need(out.read_bytes()==blob,'Rebuild '+out.name)
    else:
        tmp=out.with_suffix(out.suffix+'.tmp')
        tmp.write_bytes(blob)
        tmp.replace(out)


def publish(check=False,index_only=False):
    result,studies=data()
    def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    write(OUT,(compact(result)+'\n').encode('utf8'),check)
    if not index_only:
        studies.pop('fresh-imports')
        payload=compact(dict(index=result,proof=studies)).replace('<',r'\u003c')
        page=(ROOT/'edgedb/classifications.html').read_text('utf8')
        write(PAGE,page.replace('/*HUD*/',stylesheet()).replace('/*DATA*/',payload).encode('utf8'),check)
    for section in ('resources','records'):print(section,result['counts'][section]['primary'],result['counts'][section]['flags'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--index-only',action='store_true')
    args=parser.parse_args()
    publish(args.check,args.index_only)
