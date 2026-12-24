"""Compare selected files to the published local baseline without replacing that baseline."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.source_files import SOURCES,entries,digest,REPORT,ROOTS,recorded_builds
from edgedb import stock as policy
from edgedb.repairs import PLAN,SOURCES as STUDIES


def pins(evidence):
    expected={}
    for cat,group in evidence['catalogs'].items():
        for item in group['files']:
            pairs={cat:item['sha256'],**{peer:x['sha256'] for peer,x in item['comparisons'].items()}}
            for tag,value in pairs.items():
                if (tag,item['path']) in expected:
                    raise ValueError('Repeated source file')
                expected[tag,item['path']]=value
    return expected


def compare(expected,jobs,roots,rehash):
    inventory={(tag,name):pin for tag,name,pin in jobs}
    if set(inventory)!=set(expected):
        diffs=sorted(set(inventory)^set(expected))
        raise ValueError('Changed source inventory '+str(diffs))
    for tag,name in inventory:
        root=roots[tag].resolve()
        path=roots[tag]/name
        if path.resolve(strict=True)!=root/name:
            raise ValueError(f'Redirected source {tag}/{name}')
    if not rehash:
        return
    # Read-only. A digest mismatch never overwrites the earlier receipt.
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures=[pool.submit(digest,(tag,path,inventory[tag,path])) for tag,path in
                 sorted(inventory,key=lambda key:(key[1],key[0]))]
        try:
            for i,future in enumerate(as_completed(futures),1):
                tag,path,_,actual=future.result()
                if expected[tag,path]!=actual:
                    raise ValueError('File contents changed '+tag+'/'+path)
                if i%30==0 or i==len(futures):
                    print('Verified file bytes',i,'of',len(futures),flush=True)
        except BaseException:
            for f in futures:
                f.cancel()
            raise


def historical_studies(evidence):
    """Check archived SDK/GOG evidence against the same build profile, without peer access."""
    for suffix in ('gog','caches'):
        path=PLAN/f'source-{suffix}.json'
        data=json.loads(path.read_bytes())
        if data['generation']!=evidence['generation']:
            raise ValueError('Historical receipt generation changed '+path.name)
        for cat,group in evidence['catalogs'].items():
            profile=policy.approved(group['build'])
            saved=data['catalogs'][cat]
            build=saved['buildId' if suffix=='gog' else 'build']
            if build!=profile['buildId'] or saved['snapshot']!=group['snapshot']:
                raise ValueError('Historical receipt identity changed '+path.name)
            if suffix=='gog':
                paths=[r['path']for r in saved['archives']+saved['cacheFiles']if r['present']]
                if sorted(paths)!=sorted(profile['files']):
                    raise ValueError('Historical GOG inventory differs from the build profile')
            else:
                cached={'r6/cache/'+r['name']:[r['bytes'],r['sha256']]for r in saved['files'].values()}
                if cached!={k:v for k,v in profile['files'].items()if k.startswith('r6/cache/')}:
                    raise ValueError('Historical cache hashes differ from the build profile')
    for receipt in (REPORT,PLAN/'source-gog.json',PLAN/'source-caches.json'):
        modified=datetime.fromtimestamp(receipt.stat().st_mtime,timezone.utc).isoformat(timespec='seconds')
        print('Historical peer evidence',receipt.name,'| receipt file modified',modified)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--rehash',action='store_true',help='Require and read all four roots in full')
    mode.add_argument('--live-peers',action='store_true',help='Recheck both comparison roots and the local GOG and SDK inputs')
    mode.add_argument('--rehash-selected',action='store_true',help='Read only both selected roots in full')
    args=parser.parse_args()
    live=args.rehash or args.live_peers
    evidence=json.loads(REPORT.read_bytes())
    recorded_builds(evidence)
    publication=json.loads((PLAN/'repairs.json').read_bytes())
    for name,suffix in STUDIES.items():
        path=PLAN/('source-'+suffix+'.json')
        fingerprint=sha256(path.read_bytes()).hexdigest()
        for cat in ROOTS:
            study=publication['catalogs'][cat]['studies'][name]
            if (study['source'],study['sha256'])!=(path.name,fingerprint):
                raise ValueError('Receipt changed since publication '+path.name)
    roots=SOURCES if live else ROOTS
    expected={k:d for k,d in pins(evidence).items() if k[0] in roots}
    compare(expected,entries(live),roots,args.rehash or args.rehash_selected)
    if not live:
        historical_studies(evidence)
    for suffix in STUDIES.values():
        if not live and suffix in ('gog','caches'):
            continue
        cmd=[sys.executable,'-B',str(ROOT/'tools'/('source_'+suffix+'.py')),'--check']
        if live and suffix=='files':
            cmd.append('--live-peers')
        subprocess.run(cmd,cwd=ROOT,check=True)
    print('Verified build profiles against all recorded archive and cache hashes.')
    print('Current roots checked',len(roots),'|',len(expected),'files |',
          'full SHA-256 replay'if args.rehash or args.rehash_selected else 'inventory and filesystem stamps only')
    print('The four known sources share a lineage. Publisher provenance remains unverified.')


if __name__=='__main__':
    main()
