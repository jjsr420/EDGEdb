"""Reconcile GOG public desktop build metadata and installed path inventories offline."""
import argparse
from configparser import ConfigParser
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3
from struct import unpack
import sys
from uuid import uuid4
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly,exclusive
from tools.index_packages import ROOTS
from edgedb.paths import DEFAULT_FRESH_ROOT

REPORT=ROOT/'planning/source-gog.json'
GALAXY=Path(r'C:\ProgramData\GOG.com\Galaxy\storage\galaxy-2.0.db')
PEER=DEFAULT_FRESH_ROOT
COPY=Path('E:/2077Springfield')
MAIN='1423049311'
EXPANSION='1256837418'
REDMOD='1597316373'
PRODUCTS=(MAIN,EXPANSION,REDMOD)
CACHE=('r6/cache/final.redscripts','r6/cache/tweakdb.bin','r6/cache/tweakdb_ep1.bin')


def check(ok,why):
    if not ok:raise ValueError(why)


def manifest_id(value):
    check(isinstance(value,str) and re.fullmatch('[a-f0-9]{32}',value),'Unrecognized Galaxy manifest identifier')
    return value


def public_builds(db):
    # Return only the last 32 hex characters of public manifest URLs. Never export a URL or parameter.
    sql="""SELECT json_extract(j.value,'$.build_id'),json_extract(j.value,'$.version_name'),
            json_extract(j.value,'$.generation'),json_extract(j.value,'$.date_published'),
            CASE WHEN substr(json_extract(u.value,'$.url'),-33,1)='/'
                  AND substr(json_extract(u.value,'$.url'),-32) NOT GLOB '*[^a-f0-9]*'
                 THEN substr(json_extract(u.value,'$.url'),-32) END
        FROM Builds b, json_each(b.manifest,'$.items') j, json_each(j.value,'$.urls') u
        WHERE b.productId=? AND CAST(json_extract(j.value,'$.product_id') AS TEXT)=?
        AND json_extract(j.value,'$.public')=1 AND json_extract(j.value,'$.os')='windows'
        AND json_extract(j.value,'$.version_name') IN ('2.5','2.5_RedModFix','2.51')
        ORDER BY 1"""
    result={}
    for bid,label,gen,date,token in db.execute(sql,(int(MAIN),MAIN)):
        key=str(bid)
        check(key.isdecimal() and gen==2 and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+]0000',date),
              'Unexpected public build format')
        row=dict(buildId=key,versionName=label,manifestId=manifest_id(token),published=date,generation=gen)
        if key not in result:result[key]=dict(row,endpointCount=0)
        check(all(result[key][k]==v for k,v in row.items()),'Conflicting build endpoint identifiers')
        result[key]['endpointCount']+=1
    return result


def product_manifest(db,builds):
    # Intentionally project only public product and depot metadata, never the full client manifest.
    row=db.execute("""SELECT hash,json_extract(manifest,'$.buildId'),json_extract(manifest,'$.baseProductId'),
             json_extract(manifest,'$.platform'),json_extract(manifest,'$.version'),json_array_length(manifest,'$.depots'),
             json_extract(manifest,'$.offlineDepot.manifest'),json_extract(manifest,'$.offlineDepot.size'),
             json_type(manifest,'$.files'),json_type(manifest,'$.items') FROM Manifests WHERE productId=?""",(int(MAIN),)).fetchone()
    check(row is not None,'No product manifest available')
    token,bid,product,platform,version,total,offline,size,files,items=row
    check(str(product)==MAIN and platform=='windows' and version==2 and not files and not items,'Recheck product manifest format')
    check(str(bid) in builds and manifest_id(token)==builds[str(bid)]['manifestId'],'Cached build and product manifest disagree')
    visible=[]
    ids=[]
    products={}
    for pid,mid,raw,stored,eligible,has_files,has_items in db.execute("""SELECT json_extract(d.value,'$.productId'),
        json_extract(d.value,'$.manifest'),json_extract(d.value,'$.size'),json_extract(d.value,'$.compressedSize'),
        EXISTS(SELECT 1 FROM json_each(d.value,'$.languages') lang WHERE lang.value IN ('en-US','*')),
        json_type(d.value,'$.files'),json_type(d.value,'$.items')
        FROM Manifests m,json_each(m.manifest,'$.depots') d WHERE m.productId=? ORDER BY d.key""",(int(MAIN),)):
        check(str(pid) in PRODUCTS and not has_files and not has_items and type(raw)==type(stored)==int,
              'Changed depot format or available file records')
        ids.append(manifest_id(mid))
        products[str(pid)]=products.get(str(pid),0)+1
        if eligible:visible.append(dict(productId=str(pid),manifestId=mid,bytes=raw,compressedBytes=stored))
    check(len(ids)==total,'Missing depot descriptor')
    return dict(manifestId=token,buildId=str(bid),version=version,platform=platform,depots=total,
                distinctDepotIds=len(set(ids)),byProduct=products,englishOrShared=visible,
                offlineDepot=dict(manifestId=manifest_id(offline),bytes=size),fileChecksums=0)


def database_payload(raw,name):
    with ZipFile(BytesIO(raw)) as z:
        entry,=z.infolist()
        check(entry.filename==name and entry.file_size==12,'Different hash database format. Review records first.')
        words=unpack('<III',z.read(entry))
        check(words==(12,1,0),'Changed hash database payload')
    return dict(sha256=sha256(raw).hexdigest(),bytes=len(raw),payloadBytes=entry.file_size,words=list(words),fileChecksums=0)


def products(root):
    records=[]
    for key in PRODUCTS:
        info=root/f'goggame-{key}.info'
        db=info.with_suffix('.hashdb')
        if not info.is_file() and not db.is_file():continue
        raw=info.read_bytes()
        obj=json.loads(raw.decode('utf-8-sig'))
        check(str(obj['rootGameId'])==MAIN and str(obj['gameId'])==key and str(obj['buildId']).isdecimal(),
              'Unexpected installation product')
        records.append(dict(productId=key,buildId=str(obj['buildId']),infoSha=sha256(raw).hexdigest(),
                            hashDatabase=database_payload(db.read_bytes(),db.name)))
    check([r['productId'] for r in records[:2]]==[MAIN,EXPANSION] and len({r['buildId'] for r in records})==1,
          'Missing or mixed installation product IDs')
    return records


def inventory(root):
    name='goggame-galaxyFileList.ini'
    raw=(root/name).read_bytes()
    cfg=ConfigParser(interpolation=None)
    cfg.read_string(raw.decode('utf-8-sig'))
    members=[]
    groups={}
    for pid in (MAIN,EXPANSION):
        section=cfg[pid]
        n=int(section['files_counter'])
        check(set(section)=={'files_counter','dirs_counter'}|{'f'+str(i) for i in range(n)},'Changed file inventory format')
        before=len(members)
        for idx in range(n):
            value=section['F'+str(idx)].replace('\\','/')
            if value.lower().endswith('.archive') or value.lower() in CACHE:
                check(re.fullmatch(r'(?:archive/pc/(?:content|ep1)/|r6/cache/)[a-zA-Z0-9_.-]+',value),'Unexpected inventory path')
                members.append(dict(productId=pid,index=idx,path=value))
        groups[pid]=dict(files=n,selected=len(members)-before)
    paths=[x['path'] for x in members]
    check(len(paths)==len(set(paths)),'Duplicate filename in GOG inventory')
    return dict(name=name,sha256=sha256(raw).hexdigest(),sections=groups,members=members)


def compare(inventory,actual,indexed,cache):
    """Case-sensitive with Windows separators normalized by the caller."""
    expected={r['path'] for r in inventory if r['path'].lower().endswith('.archive')}
    cacheNames={r['path'] for r in inventory if r['path'].lower() in CACHE}
    return dict(missingFiles=sorted(expected-actual),extraFiles=sorted(actual-expected),
                missingSources=sorted(expected-indexed),extraSources=sorted(indexed-expected),
                missingCache=sorted(cacheNames-cache),unlistedCache=sorted(cache-cacheNames),
                cacheAbsentFromInventory=sorted(set(CACHE)-cacheNames))


def catalog(key,root,pin,builds,cached):
    selected=products(root)
    bid=selected[0]['buildId']
    check(bid in builds,'Selected build missing from public Galaxy cache')
    target=builds[bid]
    source=root if key=='stock25' else PEER
    peers=[products(source),products(COPY)] if source!=root else []
    check(all(r['buildId']==bid for rows in peers for r in rows),'Peer build differs')
    inv=inventory(source)
    inventorySource='selected installation' if source==root else 'same-lineage copy with matching build ID'
    snapshot=pin['catalogs'][key]['snapshot']
    fp=current(HOME,key)
    check(fp.stem==key+'-'+snapshot,'Changed archive snapshot')
    with closing(open_readonly(fp)) as stock:
        files={'archive/pc/'+name:sid for sid,name in stock.execute('SELECT id,name FROM sources ORDER BY id')}
    actual={r['path'] for r in inv['members'] if r['path'].endswith('.archive') and (root/r['path']).is_file()}
    cache={p for p in CACHE if (root/p).is_file()}
    differences=compare(inv['members'],actual,set(files),cache)
    def marked(entry):
        path=entry['path']
        return dict(entry,present=path in actual or path in cache,sid=files.get(path))
    archives=[marked(r) for r in inv['members'] if r['path'].lower().endswith('.archive')]
    caches=[marked(r) for r in inv['members'] if r['path'].lower() in CACHE]
    n=sum(r['present'] and r['sid'] is not None for r in archives)
    dbs=len(selected)+sum(map(len,peers))
    counts=dict(archives=len(archives),indexed=len(files),physical=len(actual),matched=n,
                base=sum(r['productId']==MAIN for r in archives),ep1=sum(r['productId']==EXPANSION for r in archives),
                cacheMatched=sum(r['present'] for r in caches),hashDatabases=dbs,fileChecksums=0,
                differences=sum(len(v) for v in differences.values()))
    title=f"Galaxy identifies build {bid} as {target['versionName']}. {n} of {len(archives)} archive paths match both the installation and index. No vendor file checksums were available here."
    findings=[
        dict(title='Public build identifier',detail=f"The installed base and expansion metadata agree. Galaxy lists {target['manifestId']} as the public product manifest ID for {target['versionName']}."),
        dict(title='Which inventory was used',detail=f"The GOG inventory comes from the {inventorySource}. It lists {counts['base']} base archives and {counts['ep1']} expansion archives. The comparison found {counts['differences']} path differences across the selected files and index."),
        dict(title='Limits of the comparison',detail=f"Each of the {dbs} local hash databases contains only a 12-byte header. The file inventory can confirm expected names. A modified file can retain exactly the same name.")]
    if cached['buildId']==bid:
        findings.append(dict(title='Cached depot identifiers',detail=f"Galaxy retains a product manifest with {cached['depots']} depot descriptors. The descriptors give child manifest IDs and aggregate sizes. The individual file checksums are absent."))
    return dict(snapshot=snapshot,buildId=bid,versionName=target['versionName'],manifestId=target['manifestId'],
                cachedProductManifest=cached['buildId']==bid,products=selected,peerProducts=peers,
                inventory=dict(source=inventorySource,name=inv['name'],sha256=inv['sha256'],sections=inv['sections']),
                archives=archives,cacheFiles=caches,differences=differences,counts=counts,summary=title,findings=findings,
                examples=[dict(title=r['path'],detail=f"GOG {r['productId']} entry F{r['index']}. Present in the selected folder = {r['present']}.") for r in caches])


def audit():
    pin=json.loads((HOME/'structures/current.json').read_bytes())
    # This is the immutable main database snapshot only. Never open the live WAL or access accounts/settings.
    with closing(sqlite3.connect(GALAXY.as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        builds=public_builds(db)
        cached=product_manifest(db,builds)
    catalogs={k:catalog(k,ROOTS[k],pin,builds,cached) for k in ('stock25','stock251')}
    return dict(version='source-gog-1',generation=pin['generation'],product=MAIN,builds=list(builds.values()),
                cachedManifest=cached,catalogs=catalogs,
                boundary='Local immutable Galaxy main database and GOG installation metadata only. No live WAL, online verification, file-level GOG checksums or authenticated publisher signature.')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    with exclusive(HOME/'structures','source-gog'):
        data=audit()
        if parser.parse_args().check:check(json.loads(REPORT.read_bytes())==data,'GOG metadata or path comparison changed')
        else:
            stage=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
            stage.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
            stage.replace(REPORT)
        for key,row in data['catalogs'].items(): print(key,row['versionName'],row['counts'])
        if any(row['counts']['differences'] for row in data['catalogs'].values()):raise SystemExit('GOG path discrepancies need review')
