"""Reconcile every open and explained stock 2.51 resource across six independent approaches."""
import argparse
import base64
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.reference_evidence import PLAN,INDEX,ROWS,CAT,METHODS,SCHEMA
from edgedb.hud import stylesheet
from edgedb.inkatlas import reference_summary
from edgedb.widgetdeps import reference_summary as widget_summary
from edgedb.appearances import reference_summary as appearance_summary
from edgedb.names import depot_id
from edgedb.storage import HOME,current
from tools.re_record_lookup import need

PAGE=ROOT/'artifacts/Evidence.html'
PART=96
INPUTS=('classifications','evidence-engine','evidence-history','evidence-structure','evidence-patterns',
        'classify-imports','classify-anims','classify-json','classify-physical','classify-resources',
        'fresh-install','fresh-imports','lipsync-twins','trace-inkatlas','trace-widgetdeps',
        'trace-appearances','trace-remaining')
TAGS={'restored':'Direct and revision evidence','revision':'Confirmed revision','outside':'Additional revision candidate',
      'hash':'New candidate name','unnamed':'Still unnamed','fallback':'Another actor selects this ID',
      'both':'Covered for own actors, selected by others','bothEvent':'Other actor with linked event',
      'questEvent':'Selected with quest import and event','selected':'Absent key selected in English replay',
      'versionOnly':'Selected from version-table-only scene','clipGap':'Revision clip differences',
      'prior':'Supplied only in 2.5','origin':'Placement origin','metadata':'Retained placement metadata','physical':'Additional physical check',
      'multi':'Import and physical evidence','compiled':'Compiled package use','cache':'Exact cache value',
      'pilot':'Original twelve','atlas':'Texture atlas','material':'Material parameter or parent',
      'local':'Host-local entry','swap':'Content swap','image':'Executable literal',
      'widgetAtlas':'Direct widget texture atlas','widgetDependency':'Direct widget dependency',
      'appearanceField':'Direct appearance field binding','remainingReference':'Direct remaining resource reference'}
SCOPE=('Stock PC 2.51, with 2.5 comparisons. One row per missing resource. Tests can overlap. '
       'Selection and failure paths are offline models. No live playback, defect or author intent is inferred.')


def compact(data):
    return json.dumps(data,separators=(',',':'),ensure_ascii=False,allow_nan=False)


def question(r,methods):
    b=methods['behavior']
    s=b['state']
    if 'trace-appearances' in b.get('studies',{}):return 'Which owner template requests this appearance, and what does the selected variant need?'
    if 'trace-inkatlas' in b.get('studies',{}):return 'Which active widget item requests this atlas, and what does the item show when the atlas is missing?'
    if 'trace-widgetdeps' in b.get('studies',{}):return 'Which active widget item requests this resource, and what does the widget show when it is missing?'
    if 'RE_COVER' in b['branches']:return 'Which action selects the table and what does the empty result change?'
    if 'RE_DODGES' in b['branches']:return 'Does the dodge event reach this descriptor and is the missing effect visible?'
    if 'RE_FACIAL' in b['branches']:return 'Which facial setup wins priority when this key is skipped?'
    if s.startswith('selected'):return 'Does this exact scene revision run, and what does the actor display after the lookup misses?'
    if s=='no-selection':return 'Does a different language, actor order or entry point select the stored key?'
    if s.startswith('localization-'):
        if s.endswith('noEvent'):return 'Is there a dialogue or choice event that needs this language file?'
        if s.endswith('uncovered'):return 'Does the affected line have another text source in this language?'
        return 'Does this language and content selection actually request the key, and is the content delivered?'
    if s=='physical-origin':return 'Can native or dynamic code still read this placement number as a file key?'
    if 'physical-cache' in b['branches']:return 'Which active record selects this resource value and how is an empty result handled?'
    if 'physical-parent' in b['branches'] or s=='parentStops':return 'Which active material slot needs this value, and what does a failed explicit value leave in it?'
    if s=='atlas':return 'Which slot is active after any runtime change of resolution or single-texture mode?'
    if s in ('compiledKey','worldKey'):return 'Does the active world branch need the source definition or the streaming companion?'
    if s in ('setup','workspot','compiled'):return 'Which setup, active workspot or compiled gate calls this set in the selected state?'
    if s=='proxy' or 'physical-mesh' in b['branches']:return 'Which active appearance and visibility settings request this representation?'
    if s=='localKey' or 'physical-inplace' in b['branches']:return 'What selects this exact sector resource when its block becomes active?'
    return 'Which active caller needs this key and what outcome follows a failed request?'


def classify_tags(key,r,m):
    tags=[]
    b=m['behavior']
    x=m['explicit']
    p=m['implicit']
    n=m['negative']
    h=m['historical']
    sel=b.get('selection')
    twin=r.get('lipsyncTwin',{})
    if twin.get('versionEvidence') in ('revision-only','direct-and-revision'):
        tags.append('revision')
        if twin['covered']:tags.append('restored')
    elif twin.get('revision'):tags.append('outside')
    if p.get('hashMatches'):tags.append('hash')
    elif not (r.get('path') or p.get('path')):tags.append('unnamed')
    if sel:
        if sel['selected']:tags.append('selected')
        if sel['foreign']:tags.append('fallback')
        if sel['foreign'] and twin.get('cls')=='covered':
            tags.append('both')
            if sel['linked']:tags.append('bothEvent')
        incoming=[v for v in sel['bindings'] if v['selected']==key]
        if any(sel['scenes'][v['scene']]['group']=='quest-import' and v['events'] for v in incoming):tags.append('questEvent')
        if any(sel['scenes'][v['scene']]['group']=='version-only' for v in incoming):tags.append('versionOnly')
    if h.get('scene',{}).get('clipRequests',0)>h.get('scene',{}).get('sameClip',0):tags.append('clipGap')
    if h.get('providers25'):tags.append('prior')
    if x.get('physical') or x.get('pilot'):tags.append('physical')
    if x.get('physical',{}).get('kind')=='origin':tags.extend(['origin','metadata'])
    if x['state']=='import-and-typed':tags.append('multi')
    if x.get('pilot'):tags.append('pilot')
    if x['compiledUses']:tags.append('compiled')
    if n['cacheOccurrences']:tags.append('cache')
    if n['contentSwaps']:tags.append('swap')
    if n['localEntries']:tags.append('local')
    if n['executableOffsets']:tags.append('image')
    if 'atlas' in b['branches']:tags.append('atlas')
    if set(b['branches']) & {'parentStops','physical-parent'}:tags.append('material')
    if 'trace-inkatlas' in b.get('studies',{}):tags.append('widgetAtlas')
    if 'trace-widgetdeps' in b.get('studies',{}):tags.append('widgetDependency')
    if b.get('studies',{}).get('trace-remaining',{}).get('hasReference'):tags.append('remainingReference')
    if 'trace-appearances' in b.get('studies',{}):tags.append('appearanceField')
    return tags


def study_inputs():
    raw={}
    hashes={}
    for name in INPUTS:
        blob=(PLAN/(name+'.json')).read_bytes()
        hashes[name]=sha256(blob).hexdigest()
        raw[name]=json.loads(blob)
    data=raw['classifications']
    pins=json.loads((HOME/'structures/current.json').read_bytes())
    need(data['catalog']==CAT and data['generation']==pins['generation'] and
         current(HOME,CAT).stem==CAT+'-'+data['snapshot']==CAT+'-'+pins['catalogs'][CAT]['snapshot'],'Snapshot drift')
    for name,value in raw.items():
        need(value['catalog']==CAT and value['snapshot']==data['snapshot'] and
             value.get('generation',data['generation'])==data['generation'],'Wrong build for '+name)
    for name,item in data['sources'].items():
        need(sha256((PLAN/item['file']).read_bytes()).hexdigest()==item['sha256'],'Stale classification '+name)
    for name,value in raw['evidence-engine']['sources'].items():
        need(sha256((PLAN/(name+'.json')).read_bytes()).hexdigest()==value,'Engine source changed '+name)
    keys={x['key'] for x in raw['fresh-imports']['missing']+raw['fresh-imports']['physical']}
    need(len(keys)==len(data['resources'])==27530 and keys=={r['key'] for r in data['resources']},'ID population changed')
    for name in INPUTS[1:5]:
        need(keys==raw[name]['byID'].keys(),'Method incomplete '+name)
    raw['pilots']={r['key']:r for r in raw['fresh-install']['vendor']}
    return data,raw,hashes


def assemble(row,s):
    k=row['key']
    tests=dict(s['evidence-engine']['byID'][k])
    for name,study in [('implicit','patterns'),('historical','history'),('structural','structure')]:
        tests[name]=dict(s['evidence-'+study]['byID'][k])
    need(set(tests)==set(METHODS) and all(x['state'] and x['summary'].strip() for x in tests.values()),'Empty test '+k)
    x=tests['explicit']
    b=tests['behavior']
    st=tests['structural']
    p=tests['implicit']
    if 'control' in st and st['control'] is not None:
        st['controlRecord']=s['evidence-structure']['controls'][st['control']]
    if k in s['classify-imports']['byID']:
        source=s['classify-imports']
        tr=source['byID'][k]
        x['trace']=dict(tr,route=[[i,*source['edges'][i]] for i in tr['route']])
        owners=set(x['incomingToOwners'])|{h[1] for h in x['trace']['route']}
        x['owners']={v:source['owners'].get(v) for v in sorted(owners)}
    if k in s['pilots']:x['pilotEvidence']=s['pilots'][k]
    if k in s['classify-physical']['byID']:x['physicalEvidence']=s['classify-physical']['byID'][k]
    for name in ('classify-anims','classify-json','classify-resources','lipsync-twins','trace-inkatlas','trace-widgetdeps','trace-appearances','trace-remaining'):
        if k in s[name]['byID']:
            b.setdefault('studies',{})[name]=s[name]['byID'][k]
    wa=s['trace-inkatlas']['byID'].get(k)
    if wa:
        b['summary']=reference_summary(wa)
    wd=s['trace-widgetdeps']['byID'].get(k)
    if wd:
        b['summary']=widget_summary(wd)
    rm=s['trace-remaining']['byID'].get(k)
    if rm and rm.get('hasReference'):
        b['summary']=rm['reason']
    ap=s['trace-appearances']['byID'].get(k)
    if ap:
        b['summary']=appearance_summary(ap)
    a=s['classify-anims']['byID'].get(k,{})
    if 'revisionRows' in a:
        need(sum(bool(v['confirmed']) for v in a['revisionRows'])==tests['historical'].get('scene',{}).get('actor',0),
             'Independent revision evidence mismatch '+k)
    # Put a real caller in the prose, not only in the raw slot table.
    if x.get('trace'):
        owner,sid,ordinal,pos,at,flag,bindings=x['trace']['slots'][0]
        first=bindings[0]
        label=(x['owners'].get(owner) or owner).split('\\')[-1]
        x['summary']+=f" Example · {label} imports this key at byte {at:,} for {first[1]}.{first[2]}."
    elif 'physicalEvidence' in x:
        example=x['physicalEvidence'].get('example',{})
        label=example.get('name') or example.get('label') or example.get('key') or example.get('source')
        if label:x['summary']+=' Example · '+label.split('\\')[-1]+'.'
    elif x.get('pilot'):
        x['summary']+=' See the compiled pilot field trace in '+x['pilot']['study']+'.'
    if b.get('selection'):
        sel=b['selection']
        selected=[v for v in sel['bindings'] if v['selected']==k]
        if selected:
            item=max(selected,key=lambda v:(bool(v['events']),v['original']!=k))
            scene=sel['scenes'][item['scene']]
            label=(scene.get('path') or item['scene']).split('\\')[-1]
            source={'version-only':'only version records refer to that scene',
                    'no-edges':'there is no stored edge to that scene',
                    'quest-import':'a quest phase imports that scene',
                    'other-incoming':'other stored callers refer to that scene'}[scene['group']]
            b['summary']+=f" For example, actor {item['actor']} in {label} selects it and {source}."
    if 'scene' in tests['historical']:
        info=tests['historical']['scene']
        if info.get('clipRequests'):
            tests['historical']['summary']+=f" Matching historical clip requests · {info['sameClip']:,} of {info['clipRequests']:,}."
    paths=p.get('hashMatches',[])
    need(all('depot:'+depot_id(name)==k for name in paths),'Invalid spelling '+k)
    tags=classify_tags(k,row,tests)
    result={name:row[name] for name in ('key','kind','review','flags','path','pathBasis')}
    result.update(tags=tags,candidate=paths[0] if paths else None)
    if paths:
        result['pathBasis']='candidate spelling'
    focus=tests['behavior']['summary']
    if 'hash' in tags:focus=p['summary']
    if 'restored' in tags:focus='A direct mapping and a confirmed revision both refer to this ID.'
    if 'both' in tags:focus='Every original binding is covered. A different actor can still select this absent key by index.'
    if 'outside' in tags:focus='The same voice and localized path match a different scene ID outside the confirmed actor comparisons.'
    if 'prior' in tags:focus=tests['historical']['summary']
    result.update(focus=focus,states={name:tests[name]['state'] for name in METHODS})
    full=dict(result,schema=SCHEMA,catalog=CAT,snapshot=s['classifications']['snapshot'],methods=tests,question=question(row,tests))
    return result,full


def compressed(chunk):
    return base64.b64encode(gzip.compress(chunk,compresslevel=3,mtime=0)).decode('ascii')


def build(tmp,check):
    data,s,hashes=study_inputs()
    rows=[]
    seen=Counter()
    stats={m:Counter() for m in METHODS}
    pages=[]
    lines=[]
    path=tmp/ROWS.name
    checksum=sha256()
    with path.open('wb') as file:
        for row in data['resources']:
            preview,record=assemble(row,s)
            for method,state in preview['states'].items():stats[method][state]+=1
            seen.update(preview['tags'])
            line=(compact(record)+'\n').encode('utf8')
            preview.update(offset=file.tell(),length=len(line),sha256=sha256(line).hexdigest())
            file.write(line)
            checksum.update(line)
            rows.append(preview)
            lines.append(line)
            if len(lines)==PART:
                pages.append(compressed(b''.join(lines)))
                lines.clear()
        if lines:pages.append(compressed(b''.join(lines)))
    expected=dict(restored=2724,revision=8354,outside=30,both=542,bothEvent=313,selected=10929,
                  prior=3,origin=1026,metadata=1026,physical=1412,multi=67,pilot=12,compiled=257,cache=175,local=17,swap=2,image=2,
                  widgetAtlas=67,widgetDependency=37,remainingReference=116,appearanceField=30)
    need(all(seen[k]==v for k,v in expected.items()),'Joint count changed '+str(seen))
    need(all(sum(c.values())==len(rows) for c in stats.values()),'Missing method')
    columns={k:s[k]['columns'] for k in INPUTS[1:5]+('classify-imports',) if 'columns' in s[k]}
    labels=dict(archives=s['classify-imports']['archives'],roles=s['classify-imports']['roles'],
                structure=s['evidence-structure'].get('definitions',{}))
    result=dict(schema=SCHEMA,catalog=CAT,build=data['build'],snapshot=data['snapshot'],generation=data['generation'],
                scope=SCOPE,methods=METHODS,states=stats,tags=TAGS,sources=hashes,bytes=path.stat().st_size,
                sha256=checksum.hexdigest(),file=ROWS.name,columns=columns,labels=labels,
                counts=dict(ids=len(rows),tests=len(rows)*len(METHODS),tags=dict(seen),
                            selection=s['evidence-engine']['selection'],sceneCallers=s['evidence-engine']['sceneCallerCounts'],
                            cacheScan=s['evidence-engine']['cacheScan']),rows=rows)
    (tmp/INDEX.name).write_bytes((compact(result)+'\n').encode('utf8'))
    view={k:v for k,v in result.items() if k not in ('rows','columns','labels')}
    for r in rows:
        for key in ('offset','length','sha256'):del r[key]
    view.update(rows=rows,part=PART)
    ui=(ROOT/'edgedb/evidence.html').read_text('utf8')
    page=ui.replace('/*HUD*/',stylesheet()).replace('/*INDEX*/',compact(view).replace('<',r'\u003c')).replace('/*BLOCKS*/',compact(pages))
    (tmp/PAGE.name).write_bytes(page.encode('utf8'))
    for name,value in hashes.items():
        need(sha256((PLAN/(name+'.json')).read_bytes()).hexdigest()==value,'Input changed during build '+name)
    for target in (ROWS,PAGE,INDEX):
        staged=tmp/target.name
        if check:need(sha256(target.read_bytes()).digest()==sha256(staged.read_bytes()).digest(),'Rebuild '+target.name)
        else:staged.replace(target)
    print(result['counts']['tags'],result['bytes'],len(page))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    with tempfile.TemporaryDirectory(dir=ROOT/'artifacts') as folder:
        build(Path(folder),parser.parse_args().check)
