"""Publish a separate offline comparison. Read saved receipts, never switch game roots."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.hud import stylesheet
from edgedb.stock import approved
from edgedb.storage import HOME
from tools.fresh_imports import CAT,BUILD,FRESH,need
PLAN=ROOT/'planning'
JSON=PLAN/'fresh-install.json'
PAGE=ROOT/'artifacts/FreshInstall.html'
SOURCES=('fresh-install-files','fresh-imports','fresh-donor','fresh-records','fresh-videos',
         're-record-lookup','re-import-flags','re-class-fields','re-lipmap','re-world-paths','re-orphan-groups',
         're-cover','re-facial','re-dodges','re-redirects')


def read():
    meta=json.loads((HOME/'structures/current.json').read_bytes())
    snapshot=meta['catalogs'][CAT]['snapshot']
    evidence={}
    pins={}
    for stem in SOURCES:
        file=PLAN/(stem+'.json')
        blob=file.read_bytes()
        pins[stem]=dict(file=file.name,sha256=sha256(blob).hexdigest())
        source=evidence[stem]=json.loads(blob)
        if stem!='fresh-install-files':
            need(source['catalog']==CAT and source['snapshot']==snapshot,'Mixed archive inputs in '+stem)
            need(source.get('generation',meta['generation'])==meta['generation'],'Stale generation '+stem)
    return meta,snapshot,evidence,pins


def collect():
    meta,snapshot,s,pins=read()
    files,arc,donor,records,videos,lookup,flags,classes,lip,world,orphans,cover,face,dodges,redirects=(s[name] for name in SOURCES)
    profile=approved(BUILD)
    c=arc['counts']
    need(files['build']==BUILD and files['buildId']==profile['buildId'] and files['allMatch'] and
         files['previousComparison']=='comparisonA' and files['counts']['match']==60 and
         {x['path']:[x['actualBytes'],x['actualSha256']] for x in files['files']}==profile['files'],'Incorrect build proof')
    prov=arc['provenance']
    need(prov['filesSha256']==pins['fresh-install-files']['sha256'] and prov['physicalFiles']==60 and
         prov['historicalFileMatches']==0,'Fresh file provenance changed')
    need(lip['native']['sha256']==lookup['exeSha256'],'Inconsistent executable analysis')
    need(videos['counts']['exceptions']==videos['counts']['matchedPrior']==3,'Video control changed')
    a={x['key']:x for x in arc['missing']}
    p={x['key']:x for x in arc['physical']}
    need(len(a)==c['ids'] and len(p)==c['physical'] and len(a.keys()&p.keys())==c['overlap'] and
         len(a.keys()|p.keys())==c['union'],'Unmatched ID totals')
    need(sum(len(x['slots']) for x in a.values())==flags['counts']['slots']==c['slots'],'Unmatched positions')
    need(set(lip['byID']).issubset(a) and len(lip['byID'])==lip['counts']['ids'],'Lip-sync cohort')
    byflags={x['k']:x for x in flags['targets']}
    need(byflags.keys()==a.keys(),'Unclassified import')
    for k,x in a.items():
        y=byflags[k]
        need(x['path']==y['path'] and x['uses']==y['softSlots']+y['defaultSlots']==len(x['slots']),
             'Import proof changed '+k)
        x.update(default=y['defaultSlots'],soft=y['softSlots'])
        if k in lip['byID']:x['map']=lip['byID'][k]
        if k in p:x['groups']=p[k]['groups']
    need({r['key'] for r in donor['rows']}=={k for k,x in p.items() if 'pilot' in x['groups']},
         'The vendor study does not cover all 12 physical IDs')
    need(sum(r['compiledFields'] for r in donor['rows'])==donor['counts']['compiledFields']==41390,'Package counts')
    need(all(r['k'] in a and (r['compiledKey'] not in a)==r['supplied'] for r in world['rows']),'World companion paths')
    ed=records['editions']
    shared=ed['ep1']['rows']
    baseOnly=[x for x in ed['base']['rows'] if x['state']=='edition']
    need({x['id'] for x in shared}=={x['id'] for x in ed['base']['rows'] if x['state']=='absent'}==
         {x['id'] for x in lookup['targets']} and len(baseOnly)==434,'Record editions changed')
    for edition,src in ed.items():
        need(src['sha256']==profile['files']['r6/cache/'+src['file']][1] and
             src['counts']['sharedWithFields']==24 and src['counts']['sharedUses']==57,'Record data changed')
    need(ed['base']['fence']['padding']==ed['ep1']['fence']['padding'],'Inconsistent fence comparison')
    targets={t['id']:t for t in lookup['targets']}
    nonclass={x['id']:x for x in orphans['editions']['ep1']['rows']}
    need(set(nonclass)=={k for k,v in targets.items() if not v['classPrefix']},'Nonclass targets changed')
    for x in shared:
        x['candidate']=targets[x['id']]['candidate']
        x['callerEvidence']=nonclass[x['id']]['state'] if x['id'] in nonclass else 'class prefix'
    for k in p.keys()-a.keys():
        x=p[k]
        a[k]=dict(key=k,kind='physical',path=next(iter(x['names']),None) or x.get('gameplayName') or '',
                  groups=x['groups'],uses=0,slots=[],soft=0,default=0)
    need(lookup['exeSha256']==face['native']['sha256']==cover['native']['sha256']==dodges['exeSha256']==redirects['exeSha256'],
         'Different executable in the asset studies')
    findings={}
    counts=cover['counts']
    findings[cover['key']]=dict(study='RE_COVER',fields=counts['controllers'],
        title='An empty table can be skipped',
        text='The controller can visit every table once an action database is available. Without a usable CSV or '
             'override, a fresh lookup contributes an empty result and the loop advances. The separate action '
             'database carries 114 cover rows for 1,966 controllers. The 19 exo controllers reference a database '
             'with no Cover-prefixed rows. No automatic replacement was found.',
        controllers=counts,graph=cover['selection']['counts'],sites=cover['native']['allEntries'],
        cases=cover['exoCases'],caseLabel='Controllers using the exo database')
    for x in face['rows']:
        n=x['counts']
        same=n['sameList']
        extra=n['fields']-same
        cases=[dict(sample,channel=g['channel'],slot=g['slot']) for g in x['groups'] for sample in g.get('withoutPeer',[])]
        need(len(cases)==extra,'Missing unpaired fields')
        findings[x['key']]=dict(study='RE_FACIAL',fields=n['fields'],
            title='The setup skips an unavailable key before priority',
            text=f"{same:,} of {n['fields']:,} entries list a supplied set on the same channel. "+
                 (f"{extra} have no such peer, including {n['cinematics']} cinematic slots. The missing set’s priority of 200 cannot displace a loaded set at this check. " if extra else '')+
                 'The peer has its own key and request. Playback remains unverified.',
            peer=x['peer'],setup=n,cases=cases,caseLabel='Fields without the supplied set in the same list')
    for x in dodges['rows']:
        findings[x['key']]=dict(study='RE_DODGES',fields=x['uses'],title='A failed lookup returns an empty effect handle',
            text=f"The clip {x['clip']} sends {x['label']}. Each of the {x['uses']:,} spawners has one matching "
                 'descriptor. It requests this exact effect key. The placement event ID also occurs in a shipped '
                 'particle track, but the traced selector never uses it to choose that file.',
            event={k:x[k] for k in ('clip','duration','slot','event','chunk','eventName','label','descriptorId','field')})
    need(findings.keys()=={r['key'] for r in donor['rows']},'Missing asset analysis')
    swaps=redirects['rows']
    overlap=[t for t in swaps if t['source'] in a or t['destination'] in a]
    need(len(swaps)==220 and [t['row'] for t in overlap]==[45,92] and
         all(t['source'] in a and t['destination'] not in a for t in overlap),'New content swap for a gap')
    need({t['key'] for t in redirects['donor']}==findings.keys() and redirects['counts']['donorHits']==0,
         'Updated swap list for the original twelve')
    for t in redirects['overlaps']:
        a[t['source']]['contentSwap']=t
    for r in donor['rows']:
        k=r['key']
        analysis=findings[k]
        need(analysis['fields']==r['compiledFields'],'Native study and fresh package count disagree')
        analysis['contentSwapRows']=0
        r['analysis']=analysis
        a[k]['path']=r['path']
        a[k]['analysis']=analysis
    allrows=sorted(a.values(),key=lambda x:(-x['uses'],x['key']))
    measure=Counter(g for x in p.values() for g in x['groups'])
    summary=dict(version=2,catalog=CAT,snapshot=snapshot,generation=meta['generation'],build=BUILD,
        gameFolder=str(FRESH),gameVersion=files['release'],gogBuild=files['buildId'],comparedUTC=files['completedUTC'],
        scope='Owner-reported in-place reinstall. All approved archives and caches matched local 2.51. '
              'Static game data and native code only. No activation, load success or publisher attestation.',
        provenance=prov,files=files['counts'],gameExecutable=lookup['exeSha256'],archives=c,
        directProvidersAdded=0,missingImportSlotsChanged=0,cohorts=measure,
        recordCounts={k:v['counts'] for k,v in ed.items()},recordGroups=lookup['counts']['byPrefix'],
        sharedRecordIDs=[{k:v for k,v in x.items() if k!='references'} for x in shared],fence=ed['ep1']['fence'],
        vendorCounts=donor['counts'],vendor=[{k:v for k,v in x.items() if k!='example'} for x in donor['rows']],
        videoCounts=videos['counts'],videoFiles=[x['name'] for x in videos['rows']],
        contentSwaps=dict(idsChecked=len(a),counts=redirects['counts'],overlap=redirects['overlaps']),
        imports=flags['counts'],lipSync=lip['counts'],worlds=world['counts'],
        classFields=classes['editions']['ep1']['allAbsent'],nativeChecks=lookup['counts'],
        otherRecords={k:v['counts'] for k,v in orphans['editions'].items()},sources=pins)
    view=dict(summary=summary,resources=allrows,archives=arc['sources'],slotOrder=arc['slotOrder'],
              files=files['files'],world=world['rows'],vendor=donor['rows'],videos=videos['rows'],
              records=shared,base=baseOnly,lookup=lookup)
    return summary,view


def main(check):
    summary,view=collect()
    from edgedb.classification import overlay,brief_row
    current=overlay(CAT,summary['snapshot'])
    if current:
        index,rows=current
        need(index['generation']==summary['generation'],'Classification index needs a rebuild')
        for group in ('resources','records','world','vendor'):
            def tagged(item, group=group):
                key='tdb:'+item['id'] if group=='records' else item.get('key') or item['k']
                return dict(item,classification=brief_row(rows[key]))
            view[group]=[tagged(v) for v in view[group]]
    jsondata=json.dumps(view,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    html=(ROOT/'edgedb/fresh_install.html').read_text('utf8')
    html=html.replace('<!--STYLE-->',stylesheet()).replace('<!--RESULTS-->',jsondata)
    for out,body in [(JSON,json.dumps(summary,indent=2,allow_nan=False)+'\n'),(PAGE,html)]:
        if check:need(out.read_text('utf8')==body,'Rebuild '+out.name)
        else:
            tmp=out.with_suffix(out.suffix+'.tmp')
            tmp.write_text(body,encoding='utf8',newline='\n')
            tmp.replace(out)
    print('Verified',len(view['resources']),'unique resources,',len(view['records']),'shared TweakDB IDs,',
          len(view['files']),'files and',len(summary['sources']),'local studies')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--rehash',action='store_true',help='Re-read all 60 files in the recorded fresh installation')
    args=parser.parse_args()
    if args.rehash:
        from tools.compare_game_source import compare
        files=json.loads((PLAN/'fresh-install-files.json').read_bytes())
        expected={k:v for k,v in files.items() if k not in ('startedUTC','completedUTC')}
        need(compare(FRESH,BUILD,reinstalled_in_place=True)==expected,'2.51 file comparison changed')
        print('All 60 file fingerprints reproduced.')
    main(args.check)
