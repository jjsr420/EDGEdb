"""Read the in-place 2.51 reinstall independently of both selected catalog roots."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor,as_completed
from contextlib import closing
from datetime import datetime,timezone
from hashlib import sha256
import json,os
from pathlib import Path
from struct import unpack_from
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.paths import fresh_root
from edgedb.storage import current,open_readonly,HOME
from edgedb.stock import manifest,approved,game_root
from edgedb.rdar import read_archive
from edgedb.deep import inspect_segment,_key,read_part
from tools.compare_game_source import _inspect,_identity,_root
PLAN=ROOT/'planning'
DEST=HOME/'structures'
CAT='stock251'
BUILD='3.0.5832351'
FRESH=fresh_root()
OUT=PLAN/'fresh-imports.json'


def need(test,message):
    if not test: raise ValueError(message)


def source_evidence(root,inputs):
    receipt=json.loads((PLAN/'fresh-install-files.json').read_bytes())
    profile=approved(BUILD)
    need(receipt['build']==inputs['build']==BUILD and receipt['allMatch'] and
         receipt['previousComparison']=='comparisonA' and receipt['counts']['hashed']==60,'Wrong comparison')
    hashes={x['path']:[x['actualBytes'],x['actualSha256']] for x in receipt['files'] if x['status']=='match'}
    need(hashes==profile['files'] and len(receipt['files'])==60,'Incomplete fingerprint check')
    end=datetime.fromisoformat(receipt['completedUTC']).timestamp()
    def utc(t):
        return datetime.fromtimestamp(t,timezone.utc).isoformat(timespec='milliseconds')
    with closing(open_readonly(DEST/'source-files.sqlite')) as db:
        history={tuple(json.loads(s)[2:]) for s, in db.execute('select stamp from files')}
        prior={k:json.loads(s) for k,s in db.execute("select name,stamp from files where tag='comparisonA'")}
    identities=set()
    changed=0
    created=[]
    written=[]
    for name in hashes:
        path=root/name
        state=_inspect(path)
        info=path.stat()
        need(state==_identity(info) and info.st_mtime<=end and info.st_size==hashes[name][0],
             'Selected file changed after hash comparison '+name)
        identities.add(state[:2])
        changed+=state[3]!=prior[name][1]
        created.append(info.st_birthtime)
        written.append(info.st_mtime)
    need(set(prior)==set(hashes),'Incomplete history')
    return dict(physicalFiles=len(identities),historicalFileMatches=len(identities&history),
                modifiedTimesChanged=changed,createdUTC=[utc(min(created)),utc(max(created))],
                writtenUTC=[utc(min(written)),utc(max(written))],folder='comparisonA',gogBuild=profile['buildId'],
                filesSha256=sha256((PLAN/'fresh-install-files.json').read_bytes()).hexdigest())


def init_worker(providers):
    global supplied
    supplied=providers


def inspect_archive(path,s,catpath):
    sid=s['id']
    state=_inspect(path)
    archive=read_archive(path)
    need(archive.index_sha256==s['idx'] and archive.header_sha256==s['header'],'Archive index changed')
    gaps=[]
    n=Counter()
    with closing(open_readonly(catpath)) as db,path.open('rb') as stream:
        need(state==_identity(os.fstat(stream.fileno())),'File changed before decoding')
        stream.seek(archive.index_offset+28+56*len(archive.rows))
        segments=read_part(stream,16*archive.segment_count)
        prior=db.execute('select ordinal,k,status,sha,imports from inspections where sid=? order by ordinal',(sid,))
        for row,old in zip(archive.rows,prior,strict=True):
            ordinal,key,_,seg,*_=row
            owner='depot:'+key
            pos,size,raw=unpack_from('<QII',segments,16*seg)
            info,items=inspect_segment(stream,pos,size,raw)
            need(info[0] in ('decoded','other') and
                 (ordinal,owner,info[0],info[-1],info[4])==tuple(old),f'Inspection changed {sid} row {ordinal}')
            n['entries']+=1
            n['cr2w']+=info[0]=='decoded'
            if not items:continue
            n['imports']+=len(items)
            for imp in items:
                if imp['embedded']:
                    n['embedded']+=1
                    continue
                k=_key(imp['path'])
                if k not in supplied:
                    gaps.append((k,imp['path'],owner,sid,ordinal,imp['ordinal'],imp['offset'],imp['flags']))
        need(state==_identity(os.fstat(stream.fileno()))==_inspect(path),'Archive changed in decoding')
    return n,gaps


def replay(root,jobs):
    root,tag,_=_root(game_root(root),True)
    need(tag=='comparisonA','Use the recorded reinstallation path')
    inputs=manifest(root)
    history=source_evidence(root,inputs)
    meta=json.loads((DEST/'current.json').read_bytes())
    snapshot=meta['catalogs'][CAT]['snapshot']
    catpath=current(HOME,CAT)
    need(catpath.stem==CAT+'-'+snapshot,'Stale catalog')
    with closing(open_readonly(catpath)) as db:
        sources=[dict(r) for r in db.execute('select id,name,total,header,idx from sources order by id')]
    need({s['name'] for s in sources}==set(inputs['archives']) and len(sources)==57,'Wrong archive set')
    supplied=set()
    files=[]
    for s in sources:
        p=root/'archive/pc'/s['name']
        a=read_archive(p)
        need((a.header_sha256,a.index_sha256,len(a.rows))==(s['header'],s['idx'],s['total']),'Index mismatch')
        supplied.update('depot:'+x[1] for x in a.rows)
        files.append((p,s,catpath))
    print(len(files),'game archives,',len(supplied),'distinct IDs',flush=True)
    n=Counter(archives=len(files),providers=len(supplied))
    missing=[]
    with ProcessPoolExecutor(max_workers=jobs,initializer=init_worker,initargs=(supplied,)) as pool:
        work=[pool.submit(inspect_archive,*args) for args in sorted(files,key=lambda a:-a[1]['total'])]
        for i,f in enumerate(as_completed(work),1):
            counts,slots=f.result()
            n.update(counts)
            missing.extend(slots)
            if i%8==0 or i==len(files):print(i,'archives',n['entries'],'entries',len(missing),'unmatched slots',flush=True)
    need(inputs==manifest(root) and history==source_evidence(root,inputs),'Inputs changed during inspection')
    rows,physical=group(missing,supplied,n)
    need(n['entries']==592669 and n['cr2w']==467695 and n['imports']==4113596 and
         n['physical']==1412 and n['union']==27530,'Unexpected 2.51 totals')
    return dict(catalog=CAT,snapshot=snapshot,generation=meta['generation'],build=BUILD,
                scope='Selected 2.51 in-place reinstall. All archive entries and external CR2W imports reread. '
                'Physical cohorts use the earlier field study and new provider lookup. No runtime behavior inferred.',
                provenance=history,counts=n,sources=sources,physical=physical,missing=rows)


def group(missing,supplied,n):
    gaps={}
    with closing(open_readonly(DEST/'repair-refs.sqlite')) as refs:
        prior=set(tuple(r) for r in refs.execute('select k,src,sid,ordinal,pos,byte,flag from slot where cat=?',(CAT,)))
        for k,path,ext,uses,other in refs.execute('select k,path,ext,uses,otherUses from gap where cat=? order by k',(CAT,)):
            gaps[k]=dict(key=k,path=path,kind=ext,uses=uses,sharedWith25=bool(other),slots=[])
    matched=set()
    for k,path,owner,sid,ordinal,slot,byte,flag in sorted(missing):
        matched.add((k,owner,sid,ordinal,slot,byte,flag))
        need(k in gaps and gaps[k]['path']==path,'Unexpected path '+path)
        gaps[k]['slots'].append([owner,sid,ordinal,slot,byte,flag])
    need(len(matched)==len(missing) and matched==prior,'External reference slots changed')
    need(all(len(r['slots'])==r['uses'] for r in gaps.values()),'Import totals differ')
    n.update(ids=len(gaps),slots=len(missing),owners=len({(x[3],x[4]) for x in missing}),
             external=n['imports']-n['embedded'],shared=sum(r['sharedWith25'] for r in gaps.values()))
    physical=[]
    with closing(open_readonly(DEST/'p4-providers.sqlite')) as db:
        names={k:json.loads(b)['name'] for k,b in db.execute('select key,brief from asset where cat=?',(CAT,))}
        for k,s in db.execute('select key,data from physical where cat=? order by key',(CAT,)):
            x=json.loads(s)
            need(k==x['key'] and k not in supplied,'A physical provider changed '+k)
            physical.append(dict(key=k,groups=x['cohorts'],names=x['names'],gameplayName=names.get(k),external=k in gaps))
    keys={x['key'] for x in physical}
    need(len(keys)==len(physical),'Duplicate physical key')
    n.update(physical=len(keys),overlap=len(keys&gaps.keys()),union=len(keys|gaps.keys()))
    return list(gaps.values()),physical


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs',type=int,choices=range(1,9),default=4)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    data=replay(FRESH,args.jobs)
    data['slotOrder']=['owner','archive','ordinal','import','offset','flags']
    print(data['counts'])
    if args.check:
        need(data==json.loads(OUT.read_bytes()),'Fresh archive evidence changed')
    else:
        tmp=OUT.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8',newline='\n')
        tmp.replace(OUT)
