"""Build the versioned Phase 3 decision report after all five catalogs and the exit checks agree."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sys,json
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.investigations import check,safe_ids
from edgedb.hud import stylesheet
from edgedb.storage import HOME,open_readonly,current
from edgedb.query import lookup_name

BASE=HOME/'structures'
SOURCES=dict(materials='selection-materials',equipment='selection-equipment',animation='selection-animation',
             rigs='selection-rigs',visibility='selection-visibility',world='selection-world',shadows='selection-shadow',exit='phase3-exit')
READERS=dict(animation='AnimationSelection',rigs='RigSelection',equipment='EquipmentSelection')


def validate(cat,r):
    m,e,a,g,v,w,y,f=[r[k]['counts'] for k in SOURCES]
    check(m['baseFields']==sum(m[k] for k in ('baseExternalAgreement','baseEmbedded','baseNoProvider','baseConflicts')),'Material population')
    check(m['conflictFields']==m['oneColocatedCopy']+m['noColocatedCopy']+m['severalColocatedCopies']==sum(sum(t['origins'].values()) for t in r['materials']['review']),'Material copies')
    check(m['conflictKeys']==len(r['materials']['review']),'Missing parent')
    for edition in ('base','ep1'):
        c=r['equipment']['editions'][edition]['counts']
        check(c['records']>=c['selectionRecords'] and c['equipmentRoutes']==c['routesWithSlotRecord']==c['routesWithItemRecord']
              and c['flats']==c['assignedFlats']+c['unboundFlats'] and c['compiledSlotIDs']==c['resolvedSlotIDs'],'Equipment definitions')
    check(a['competingGroups']==a['groupsOnlyAcrossLists']+a['groupsInSameList'] and a['rigNameGroups']==a['competingGroups']+a['singleSetGroups'],'Animation ranking')
    check(g['routes']==v['routes']==sum(r['visibility']['states'].values())==sum(r['rigs']['byState'].values()),'Physical routes')
    check(g['hostChecks']==g['actualHostChecks'] and g['contextDependent']==g['allHosts']+g['someHosts']+g['noHost'],'Host checks')
    check(v['slots']==sum(v[x] for x in ('unknown','set','clear','unalignedSlots')),'Visibility slots')
    check(w['references']==y['references'] and all(sum(d.values())==w['references'] for d in r['shadows']['modes'].values()),'World fields')
    check(f['differentIDs']==3 and f['variantChecks']==3 and f['rejectedMissingChoice']==1 and r['exit']['status']=='passed'
          and r['exit']['forwardComparison']=='exact multiset' and f['forwardSlots']==sum(len(a['slots']) for a in r['applicable']),'Phase 3 gate')


def collect():
    active=json.loads((BASE/'current.json').read_bytes())
    gen=active['generation']
    out=dict(version='selection-1',generation=gen,phase=3,status='passed',scope='Two pinned stock builds. Structural selection only.',
             sources=SOURCES,readers=READERS,receiptHashes={},detailHashes={},catalogs={},limits={})
    for cat in ('stock25','stock251'):
        out['catalogs'][cat]=dict(snapshot=active['catalogs'][cat]['snapshot'])
    for name,stem in SOURCES.items():
        raw=(ROOT/'planning'/(stem+'.json')).read_bytes()
        rec=json.loads(raw)
        check(rec['generation']==gen,'Stale '+stem)
        out['receiptHashes'][name]=sha256(raw).hexdigest()
        if 'limits' in rec:out['limits'][name]=rec['limits']
        for cat,r in out['catalogs'].items():
            item=rec['catalogs'][cat]
            check(item['snapshot']==r['snapshot'],'Wrong snapshot '+stem)
            r[name]=item
        if name in READERS:
            check((ROOT/'artifacts'/(READERS[name]+'.html')).is_file(),'Missing '+name+' reader')
        if name in ('exit','animation'):
            filename='changed-texture.json' if name=='exit' else 'selection-animation.json'
            detail=(ROOT/'artifacts'/filename).read_bytes()
            digest=sha256(detail).hexdigest()
            check(digest==rec['detailsSha256'],'Stale '+filename)
            out['detailHashes'][filename]=digest
        if name=='exit':
            evidence=json.loads(detail)
            out.update(pilot=rec['pilot'],structures=rec['structures'])
            for cat,r in out['catalogs'].items():
                controls=evidence['catalogs'][cat]
                for group in ('applicable','possible','indirect','excluded'):
                    check(len(controls[group])==r[name]['counts'][group],'Changed texture '+group)
                r['applicable']=controls['applicable']
    for cat,r in out['catalogs'].items():
        validate(cat,r)
        with closing(open_readonly(current(HOME,cat))) as stock,closing(open_readonly(BASE/'sector-looks.sqlite')) as db:
            example=r['world']['examples']['differentGlobal']
            s,o,ch=example['sid'],example['ordinal'],example['chunk']
            k,key,owner,at=db.execute('select k,mesh,owner,at from refs where catalog=? and sid=? and ordinal=? and chunk=?',(cat,s,o,ch)).fetchone()
            before=db.execute('select count(*) from refs where catalog=? and mesh=? and (sid,ordinal,chunk,at)<(?,?,?,?)',(cat,key,s,o,ch,at)).fetchone()[0]
            r['worldSample']=dict(source=k,key=key,sourceName=lookup_name(stock,k),mesh=lookup_name(stock,key),owner=owner,at=at,
                                  query=dict(catalog=cat,key=key,group='sectors',offset=30*(before//30),focus=before%30))
            for entry in r['materials']['review']:
                for p in entry['providers']:
                    p['resolved']={field:[lookup_name(stock,v[2]) or v[2] if v[1]=='import' and v[2].startswith('depot:') else v[2] for v in values or []]
                                   for field,values in p['values'].items()}
    for name,stem in SOURCES.items():
        check(sha256((ROOT/'planning'/(stem+'.json')).read_bytes()).hexdigest()==out['receiptHashes'][name],'Receipt changed during report')
    check(active==json.loads((BASE/'current.json').read_bytes()),'Generation changed')
    return safe_ids(out)


def main():
    data=collect()
    text=json.dumps(data,allow_nan=False,separators=(',',':')).replace('<','\\u003c')
    template=(ROOT/'tools/selection.html').read_text('utf8')
    html=template.replace('/*HUD*/',stylesheet()).replace('/*DATA*/',text)
    for path,payload in [(ROOT/'artifacts/Selection.html',html),(ROOT/'planning/selection.json',json.dumps(data,indent=2,allow_nan=False)+'\n')]:
        if '--check' in sys.argv:
            check(path.read_text('utf8')==payload,'Rebuild '+path.name)
        else:
            stage=path.with_suffix('.'+uuid4().hex+'.tmp')
            stage.write_text(payload,'utf8',newline='\n')
            stage.replace(path)
    print('Two stock builds, five domains and four Phase 3 exit tests reconciled.')
if __name__=='__main__':main()
