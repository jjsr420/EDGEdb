"""Check pinned stock containers. Comparison copies are historical by default."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from contextlib import closing
import json,sqlite3,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import ROOTS,DEST,HOME,current,open_readonly
from tools.index_packages import stamp as stamp
from edgedb import stock as policy
from edgedb.paths import DEFAULT_FRESH_ROOT

# Historical comparison receipts refer to these exact locations.
SOURCES={**ROOTS,'comparisonA':DEFAULT_FRESH_ROOT,'comparisonB':Path(r'E:\2077Springfield')}
DB=DEST/'source-files.sqlite'
CACHES=('final.redscripts','tweakdb.bin','tweakdb_ep1.bin')
REPORT=ROOT/'planning/source-files.json'


def recorded_builds(evidence):
    """Validate every receipt against the independent, fixed build profile."""
    if set(evidence['catalogs'])!=set(ROOTS):
        raise ValueError('Source catalog list changed')
    builds={}
    for cat,group in evidence['catalogs'].items():
        peers=group['comparisonRoots']
        if cat in builds or any(t not in SOURCES or t in ROOTS or t in builds
                                or Path(name)!=SOURCES[t] for t,name in peers.items()):
            raise ValueError('Unexpected historical source identity')
        build=group['build']
        builds[cat]=build
        builds.update({tag:build for tag in peers})
        expected=policy.approved(build)['files']
        if len(group['files'])!=len(expected) or {r['path']for r in group['files']}!=set(expected):
            raise ValueError('Published source inventory differs from the build profile')
        for row in group['files']:
            name=row['path']
            if [row['size'],row['sha256']]!=expected[name] or set(row['comparisons'])!=set(peers):
                raise ValueError('Published source differs from the build profile '+cat+'/'+name)
            for tag,peer in row['comparisons'].items():
                if peer['sha256']!=expected[name][1]:
                    raise ValueError('Historical source differs from the build profile '+tag+'/'+name)
    if set(builds)!=set(SOURCES):
        raise ValueError('Missing historical source identity')
    return builds


def inventory(live_peers=False):
    builds=recorded_builds(json.loads(REPORT.read_bytes())) if REPORT.exists() else {}
    if not builds and not live_peers:
        raise ValueError('No historical comparison receipt. A complete live inventory is required.')
    states={}
    for tag,root in (SOURCES if live_peers else ROOTS).items():
        try:
            snapshot=policy.manifest(root)
        except (OSError,ValueError) as exc:
            raise ValueError('Cannot verify selected source '+tag+'. '+str(exc))from exc
        build=snapshot['build']
        if builds.setdefault(tag,build)!=build:
            raise ValueError('Selected source build changed '+tag)
        states.update({(tag,'archive/pc/'+k):v for k,v in snapshot['archives'].items()})
        states.update({(tag,'r6/cache/'+k):v for k,v in snapshot['unparsedCaches'].items()})
    pins={(tag,name):value for tag,build in builds.items()
          for name,value in policy.approved(build)['files'].items()}
    if set(states)!={key for key in pins if live_peers or key[0] in ROOTS}:
        raise ValueError('Selected paths differ from the build profile')
    return builds,states,pins


def entries(live_peers=False):
    _,states,_=inventory(live_peers)
    for (tag,name),pin in states.items():
        yield tag,name,pin


def digest(job):
    tag,name,pin=job
    if Path(name).is_absolute() or '..' in Path(name).parts:
        raise ValueError('Untrusted source location')
    actual=policy.content_digest(SOURCES[tag]/name,tuple(pin))
    return tag,name,json.dumps(pin),actual


def collect(force=False,live_peers=False):
    _,states,pins=inventory(live_peers)
    with closing(sqlite3.connect(DB)) as db,ThreadPoolExecutor(max_workers=3) as pool:
        db.execute('CREATE TABLE IF NOT EXISTS files(tag TEXT,name TEXT,stamp TEXT,digest TEXT,PRIMARY KEY(tag,name)) WITHOUT ROWID')
        jobs=[]
        for (tag,key),pin in states.items():
            row=db.execute('SELECT stamp,digest FROM files WHERE tag=? AND name=?',(tag,key)).fetchone()
            if force or row is None or json.loads(row[0])!=pin:
                jobs.append((tag,key,pin))
            elif [pin[0],row[1]]!=pins[tag,key]:
                raise ValueError('Cached source differs from the build profile '+tag+'/'+key)
        futures=[pool.submit(digest,job) for job in sorted(jobs,key=lambda j:(j[1],j[0]))]
        total=0
        for i,task in enumerate(as_completed(futures),1):
            values=task.result()
            tag,key,_,actual=values
            if [states[tag,key][0],actual]!=pins[tag,key]:
                raise ValueError('Refusing a new fingerprint outside the build profile '+tag+'/'+key)
            total+=json.loads(values[2])[0]
            with db:
                db.execute('INSERT OR REPLACE INTO files VALUES(?,?,?,?)',values)
            if i%12==0 or i==len(futures):
                print(i,len(futures),total,flush=True)


def report(check,live_peers=False):
    pub=json.loads((DEST/'current.json').read_bytes())
    result=dict(generation=pub['generation'],catalogs={})
    builds,states,pins=inventory(live_peers)
    catalog={}
    with closing(open_readonly(DB)) as db:
        if set(map(tuple,db.execute('SELECT tag,name FROM files')))!=set(pins):
            raise ValueError('Stored fingerprint inventory differs from the build profiles')
        for (tag,name),expected in pins.items():
            row=db.execute("SELECT stamp,digest FROM files WHERE tag=? AND name=?",(tag,name)).fetchone()
            pin=json.loads(row[0])
            if [pin[0],row[1]]!=expected:
                raise ValueError('Stored fingerprint differs from the build profile '+tag+'/'+name)
            if (tag,name) in states and states[tag,name]!=pin:
                raise ValueError('Source changed since the stored fingerprint '+tag+'/'+name)
            catalog.setdefault(tag,{})[name]=(pin,row[1])
    if not all(set(files)==set(catalog['stock251']) for files in catalog.values()):
        raise ValueError('Selected installation inventories differ')
    if not live_peers:
        print('Comparison copies are historical receipts. Only the selected roots were inspected.')
    for cat in ROOTS:
        comparisons=[t for t in SOURCES if t!=cat and builds[t]==builds[cat]]
        files=[]
        with closing(open_readonly(current(HOME,cat))) as stock:
            indexed={'archive/pc/'+x[0]:json.loads(x[1]) for x in stock.execute("SELECT name,stamp FROM sources")}
            if indexed!={k:v[0] for k,v in catalog[cat].items() if k.startswith('archive/pc/')}:
                raise ValueError('The checked containers differ from the snapshot')
        for path,(pin,hexdigest) in catalog[cat].items():
            record=dict(path=path,size=pin[0],sha256=hexdigest,comparisons={})
            for peer in comparisons:
                state,other=catalog[peer][path]
                record['comparisons'][peer]=dict(sameFile=state[2:]==pin[2:],sameBytes=hexdigest==other,sha256=other)
            files.append(record)
        counts=dict(files=len(files),archives=len(indexed),caches=len(CACHES),buildPeers=len(comparisons),
                    verifiedFiles=sum(bool(r['comparisons']) and all(c['sameBytes'] and not c['sameFile']
                              for c in r['comparisons'].values()) for r in files),
                    mismatches=sum(not c['sameBytes'] for r in files for c in r['comparisons'].values()),
                    comparisons=sum(len(r['comparisons']) for r in files),
                    hardlinks=sum(c['sameFile'] for r in files for c in r['comparisons'].values()),
                    bytes=sum(x['size'] for x in files))
        summary=(f"{counts['verifiedFiles']} of {len(files)} selected files match both same-build copies. The owner confirmed a common installation lineage."
                 if comparisons else f"All {len(files)} selected files were fingerprinted. There was no second complete installation of this build among the local comparison roots.")
        result['catalogs'][cat]=dict(snapshot=pub['catalogs'][cat]['snapshot'],build=builds[cat],
            comparisonRoots={k:str(SOURCES[k]) for k in comparisons},counts=counts,summary=summary,files=files,
            provenance=dict(basis="owner confirmation",copiedRoots=4,independentComparisons=0,publisherVerified=False),
            findings=[dict(title='Coverage',detail=f"{len(indexed)} game archives and three cache files. The archive names and filesystem identifiers agree with the published source list."),
              dict(title='Comparison',detail=f"{counts['comparisons']} whole-file SHA-256 comparisons, {counts['mismatches']} mismatches, {counts['hardlinks']} matching file identities."),
              dict(title='Limit',detail='The owner confirmed the four roots were copied. They provide one lineage and no independent installation comparison.')],
            examples=[dict(id=x['sha256'],title=x['path'],detail=f"{x['size']:,} bytes.") for x in files if x['path'].startswith('r6/')])
        print(cat,counts)
    if check:
        if result!=json.loads(REPORT.read_bytes()):
            raise ValueError('Changed file provenance')
    else:
        REPORT.write_text(json.dumps(result,indent=2)+'\n','utf8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live-peers',action='store_true',help='Require current access to both comparison copies')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--check',action='store_true',help='Check recorded hashes and current stamps without writing')
    mode.add_argument('--collect',action='store_true',help='Only gather content fingerprints')
    parser.add_argument('--fresh',action='store_true',help='Recompute fingerprints during collection')
    args=parser.parse_args()
    if args.check and args.fresh:
        parser.error('Use tools/check_sources.py --rehash-selected for a read-only byte replay')
    if not args.check:
        collect(args.fresh,args.live_peers)
    if not args.collect:
        report(args.check,args.live_peers)
