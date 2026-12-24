"""Reconcile every missing import with its compiled field, exact source chain and peer checks."""
from collections import Counter,defaultdict
from contextlib import ExitStack,closing
from hashlib import sha256
from pathlib import Path
import json,re,sys,zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.names import depot_id
from tools.re_record_lookup import CAT,PLAN,need

STORE=HOME/'structures'
OUT=PLAN/'classify-imports.json'


def load(name):
    return json.loads((PLAN/(name+'.json')).read_bytes())


def build():
    inputs=load('fresh-imports')
    control=load('re-import-flags')
    source=current(HOME,CAT)
    generation=inputs['generation']
    folder=STORE/generation
    need(source.stem==CAT+'-'+inputs['snapshot'] and inputs['catalog']==CAT and
         all(inputs[t]==control[t] for t in ('catalog','snapshot','generation')),'Mixed snapshots')
    gaps={x['key']:x for x in inputs['missing']}
    wanted={}
    order=inputs['slotOrder']
    need(order==['owner','archive','ordinal','import','offset','flags'],'Unknown slot order')
    for k,r in gaps.items():
        need('depot:'+depot_id(r['path'])==k,'Different path ID')
        for owner,sid,n,pos,at,flag in r['slots']:
            need((sid,n,pos) not in wanted,'Duplicate import')
            wanted[sid,n,pos]=(owner,k,at,flag)
    byID={}
    counts=Counter()
    steps={}
    owners={}
    with ExitStack() as pool:
        db=pool.enter_context(closing(open_readonly(source)))
        index=pool.enter_context(closing(open_readonly(folder/'index.sqlite')))
        def study(name):
            return pool.enter_context(closing(open_readonly(STORE/(name+'.sqlite'))))
        refs=study('repair-refs')
        origins=study('close-origins')
        reach=study('close-reach')
        roles={(v['root'],v['type'],v['field'],v['flag']):v['index'] for v in control['roles']}
        for row in origins.execute('SELECT * FROM origin WHERE cat=? ORDER BY k',(CAT,)):
            k=row['k']
            route=json.loads(row['route'])
            labels=json.loads(row['names'])
            need(row['path']==gaps[k]['path'] and len(route)==row['depth']==len(labels),'Origin drift')
            cursor=row['source']
            routeIDs=[]
            for (src,dst,num),label in zip(route,labels,strict=True):
                need(src==cursor,'Discontinuous source route')
                cursor=dst
                stepID=str(num) if num>0 else str(num)+'/'+src+'/'+dst
                routeIDs.append(stepID)
                need(steps.setdefault(stepID,[src,dst])==[src,dst],'Conflicting hop')
                if label:owners[src]=label
            need(cursor==k,'Wrong destination')
            byID[k]=dict(origin=row['kind'],route=routeIDs,groups=[],slots=[])
        for k,group in reach.execute('SELECT k,cohort FROM path WHERE cat=? ORDER BY k,cohort',(CAT,)):
            byID[k]['groups'].append(group)
        # Verify exact catalog edge IDs and package imports without interpreting reach as activation.
        packages=study('packages')
        for edge,pair in steps.items():
            num=int(edge.split('/')[0])
            if num>0:
                need(tuple(db.execute('SELECT src,dst FROM edges WHERE rowid=?',(num,)).fetchone())==tuple(pair),
                     'Catalog edge changed')
            else:
                hit=packages.execute('''SELECT 1 FROM owners o JOIN packages p ON p.result=o.result
                    JOIN uses u ON p.id=u.package WHERE o.catalog=? AND o.k=? AND p.id=? AND u.target=?''',
                    (CAT,pair[0],-num,int(pair[1][6:])-2**63)).fetchone()
                need(hit,'Package route changed')
        print('Origin paths',len(byID),'unique edge rows',len(steps),flush=True)
        physical=defaultdict(dict)
        for row in refs.execute('SELECT * FROM slot WHERE cat=? ORDER BY sid,ordinal,pos',(CAT,)):
            sid,n,pos,flag,k=row['sid'],row['ordinal'],row['pos'],row['flag'],row['k']
            need(wanted.pop((sid,n,pos))==(row['src'],k,row['byte'],flag),'Fresh import differs')
            if row['owner']:owners[row['src']]=row['owner']
            physical[sid,n][pos]=(k,row['src'],row['byte'],flag,row['root'],json.loads(row['bindings']))
        need(not wanted and byID.keys()==gaps.keys(),'Incomplete import survey')
        digests=defaultdict(list)
        for sid,n,key,digest in db.execute('SELECT sid,ordinal,k,sha FROM inspections WHERE imports>0'):
            if (sid,n) in physical:digests[digest].append((sid,n,key))
        files={}
        objTypes=Counter()
        for digest,shard,root,refsAt,meta,length in index.execute('SELECT sha,shard,root,refs,meta,length FROM records ORDER BY shard,refs'):
            copies=digests.pop(digest,None)
            if not copies:continue
            if shard not in files:files[shard]=pool.enter_context((folder/(str(shard)+'.bin')).open('rb'))
            stream=files[shard]
            stream.seek(refsAt)
            links=json.loads(zlib.decompress(stream.read(meta-refsAt)))
            objects=json.loads(zlib.decompress(stream.read(length)))[0]
            byPos=defaultdict(list)
            for pos,*field in links:byPos[pos].append(field)
            for sid,n,owner in copies:
                for pos,(k,src,at,flag,rt,fields) in physical.pop((sid,n)).items():
                    need(fields and sorted(fields)==sorted(byPos[pos]) and rt==root and owner==src,
                         'Typed binding mismatch '+str((sid,n,pos)))
                    out=[]
                    for chunk,field,byte,kind in fields:
                        role=roles[root,kind,re.sub(r'\[\d+\]','[]',field),flag]
                        obj=objects[chunk][0]
                        out.append([chunk,obj,field,byte,role])
                        objTypes[obj]+=1
                    counts['bindings']+=len(fields)
                    counts['positions']+=1
                    byID[k]['slots'].append([src,sid,n,pos,at,flag,out])
        need(not physical and not digests,'Unverified physical position')
        for r in control['targets']:
            entry=byID[r['k']]
            entry['slots'].sort(key=lambda s:s[1:4])
            need({t[-1] for s in entry['slots'] for t in s[6]}==set(r['roles']),'Role mismatch')
            entry['controls']=r['sameFileFields']
            counts['hops']+=len(entry['route'])
            counts['grouped']+=bool(entry['groups'])
    counts.update(ids=len(byID),edges=len(steps),objects=len(objTypes))
    need((len(byID),counts['bindings'],counts['positions'])==(26185,66884,41701),'Different totals')
    return dict(catalog=CAT,snapshot=inputs['snapshot'],generation=generation,counts=counts,types=objTypes,
        columns=dict(slot=order+['bindings'],binding=['object','class','field','byte','role'],
                     edge=['source','target']),roles=control['roles'],archives=inputs['sources'],
        scope='Each route is one verified source chain. Positive hops identify catalog edges, negative hops compiled packages. '
              'A route does not establish execution. Controls count supplied fields of the same role in the same file.',
        owners=owners,edges=steps,byID=byID)


if __name__=='__main__':
    result=build()
    blob=json.dumps(result,separators=(',',':'),ensure_ascii=False).encode('utf8')+b'\n'
    if '--check' in sys.argv:need(OUT.read_bytes()==blob,'Import traces changed')
    else:OUT.write_bytes(blob)
    print(result['counts'],sha256(blob).hexdigest())
