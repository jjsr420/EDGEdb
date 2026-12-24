"""Compare historic callers with explicit before/after links in scenesversions databases."""
from collections import Counter,defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import ROOTS,DEST
from edgedb.storage import HOME,current,open_readonly
from edgedb.structures import Objects

DB=DEST/'repair-versions.sqlite'
REPORT=ROOT/'planning/repair-versions.json'


def versions(folder,idx,stock):
    for k,sid,n,sha in stock.execute("""SELECT DISTINCT n.k,i.sid,i.ordinal,i.sha FROM names n JOIN inspections i USING(k)
               WHERE n.name LIKE '%.scenesversions' ORDER BY i.sid,i.ordinal"""):
        imports={pos:(key,json.loads(guard)[0]) for pos,key,guard in stock.execute(
            "SELECT pos,dst,guard FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h'",(k,sid,n))}
        scenes={}
        revisions={}
        links=[]
        for field,t,at,size,kind,value,slot in Objects(folder,idx,dict(sha=sha)).fields(0):
            if field=='currentVersion':
                active=int(value)
            m=re.fullmatch(r'scenes\[(\d+)\]\.(scene|sceneChanges\[(\d+)\]\.(changeInVersion|sceneBeforeChange))',field)
            if not m:
                continue
            i=int(m[1])
            if m[2]=='scene':
                scenes[i]=(*imports[slot],at)
            elif m[4]=='changeInVersion':
                revisions[i,int(m[3])]=int(value)
            else:
                links.append((i,int(m[3]),*imports[slot],at))
        for i,j,before,oldPath,offset in links:
            main,path,at=scenes[i]
            yield (k,sid,n,i,j,active,revisions.get((i,j)),before,oldPath,offset,main,path,at)


def analyze(cat,folder,idx,stock,li,out):
    links=defaultdict(list)
    rows=[]
    for row in versions(folder,idx,stock):
        links[row[7]].append(row)
        rows.append((cat,*row))
    supplied=defaultdict(set)
    for src,voice,target,path in li.execute("SELECT DISTINCT src,voice,provider,path FROM actor WHERE cat=? AND present=1",(cat,)):
        supplied[src,voice].add((target,path))
    maps=defaultdict(list)
    for src,voice,entry,target,path in li.execute("SELECT scene,voice,entry,provider,path FROM mapping WHERE cat=? AND present=1 GROUP BY scene,voice,entry,provider,path ORDER BY min(rowid)",(cat,)):
        maps[src,voice].append((entry,target,path))
    findings=[]
    counters=Counter(databases=len({r[1] for r in rows}),links=len(rows),historicScenes=len(links))
    matched=set()
    peers=set()
    ids=set()
    distinct=set()
    actual={k for k, in li.execute("SELECT DISTINCT k FROM actor WHERE cat=? AND present=1",(cat,))}
    for k,src,sid,n,slot,actor,voice,at in li.execute("""SELECT k,src,sid,ordinal,slot,actor,voice,slotByte FROM actor
               WHERE cat=? AND role='unmatched' ORDER BY rowid""",(cat,)):
        if src not in links:
            continue
        counters['priorRows']+=1
        ids.add(k)
        if not voice or voice=='0':
            counters['noTag']+=1
            continue
        related=False
        same=False
        for db,dsid,dn,i,j,active,revision,before,oldPath,offset,main,path,primaryAt in links[src]:
            for entry,target,asset in maps.get((main,voice),()):
                supported=(target,asset) in supplied[main,voice]
                findings.append((cat,k,src,sid,n,slot,at,actor,voice,db,dsid,dn,i,j,revision,main,path,entry,target,asset,int(supported)))
                related=True
                same|=supported
        if related:
            matched.add(k)
            distinct.add(src)
            counters['sameTag']+=1
        if same:
            peers.add(k)
            counters['actorConfirmed']+=1
    counters.update(ids=len(ids),oldWithMap=len(matched),oldWithActor=len(peers),
                    additional=len(peers-actual),overlap=len(peers&actual),pairedScenes=len(distinct),traces=len(findings))
    if out:
        out.executemany('INSERT INTO version VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',rows)
        out.executemany('INSERT INTO comparison VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',findings)
    examples=[]
    for _,k,src,sid,n,slot,at,actor,voice,db,dsid,dn,i,j,version,main,path,entry,target,asset,confirmed in findings:
        if confirmed and k not in actual:
            examples.append(dict(title=path.split('\\')[-1],id=k,detail=f"Before change {version}, scene {src} uses reference {slot}. The related scene and voice {voice} point to {asset} through map row {entry}."))
            if len(examples)==4:
                break
    return dict(counts=counters,examples=examples,
           summary=f"{counters['actorConfirmed']:,} previously unmatched actor rows have a verified comparison in the related scene. {len(peers-actual):,} import IDs have this evidence only through a scene change.",
           findings=[dict(title='Version records',detail=f"{len(rows):,} explicit before-change links across {counters['databases']} databases identify {len(links):,} earlier scenes. A similar path alone receives no credit."),
                     dict(title='Second voice check',detail=f"{len(matched):,} import IDs have a matching voice in the related scene’s map. For {len(peers):,} the related scene also declares that actor and links to the same provider."),
                     dict(title='Scope',detail=f"{len(peers&actual):,} of these IDs also have direct matches elsewhere. An animation supplied to a revised scene cannot satisfy the original import without a selection rule.")])


def main(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    folder=DEST/pub['generation']
    tmp=DB.with_suffix('.building')
    result=dict(generation=pub['generation'],catalogs={})
    with closing(sqlite3.connect(':memory:' if check else tmp)) as out,closing(open_readonly(folder/'index.sqlite')) as idx,closing(open_readonly(DEST/'repair-lipsync.sqlite')) as li:
        out.executescript("""
        DROP TABLE IF EXISTS version; DROP TABLE IF EXISTS comparison;
        CREATE TABLE version(cat,db,sid,ordinal,sceneIndex,changeIndex,active,revision,before,oldPath,byte,main,path,mainByte);
        CREATE TABLE comparison(cat,k,src,sid,ordinal,slot,byte,actor,voice,db,dsid,dn,sceneIndex,changeIndex,revision,main,path,entry,provider,asset,confirmed);
        CREATE INDEX import_id ON comparison(cat,k);
        """)
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat))) as stock,out:
                page=analyze(cat,folder,idx,stock,li,out)
                page['snapshot']=pub['catalogs'][cat]['snapshot']
                result['catalogs'][cat]=page
                print(cat,page['counts'])
        if check:
            if json.loads(REPORT.read_bytes())!=result:
                raise ValueError('stale scene change report')
            with closing(open_readonly(DB)) as actual:
                for table in ('version','comparison'):
                    query='SELECT * FROM '+table+' ORDER BY rowid'
                    if list(map(tuple,out.execute(query)))!=list(map(tuple,actual.execute(query))):
                        raise ValueError('scene evidence drift')
    if not check:
        tmp.replace(DB)
        REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    main('--check' in sys.argv)
