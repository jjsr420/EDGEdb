"""Audit every external CR2W gap against owner slots, archives and the opposite build."""
from collections import Counter,defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.query import Reader,lookup_name
from edgedb.structures import frame,_record
from edgedb.names import depot_id
from tools.index_packages import ROOTS,DEST

DB=DEST/'repair-refs.sqlite'
REPORT=ROOT/'planning/repair-refs.json'
DDL="""
CREATE TABLE gap(cat TEXT,k TEXT,path TEXT,ext TEXT,uses INTEGER,bindings INTEGER,
  owners INTEGER,dependencies INTEGER,hosts INTEGER,foreignProviders INTEGER,otherUses INTEGER,
  roles TEXT,flags TEXT,peerCount INTEGER,cohorts TEXT,PRIMARY KEY(cat,k)) WITHOUT ROWID;
CREATE TABLE slot(cat TEXT,k TEXT,src TEXT,owner TEXT,sid INT,ordinal INT,pos INT,
  byte INT,flag INT,root TEXT,bindings TEXT,dep INT,PRIMARY KEY(cat,sid,ordinal,pos)) WITHOUT ROWID;
CREATE TABLE local(cat TEXT,k TEXT,src TEXT,sid INT,ordinal INT,pos INT,entry TEXT);
CREATE INDEX slotID ON slot(cat,k);
CREATE INDEX localID ON local(cat,k);
CREATE INDEX leaf ON gap(cat,ext);
"""
def dump(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':'))


def build_one(work,cat,pub,reader,other):
    print('Inspecting',cat,flush=True)
    stock=reader.db
    folder=DEST/pub['generation']
    if reader.info['snapshot']!=pub['catalogs'][cat]['snapshot']:
        raise ValueError('stale structures')
    ids={k for k, in stock.execute('SELECT DISTINCT k FROM providers')}
    gaps={}
    hosts=defaultdict(list)
    dep=Counter()
    with closing(open_readonly(DEST/'p4-providers.sqlite')) as pr:
        cohorts={k:json.loads(row)['cohorts'] for k,row in pr.execute('SELECT key,data FROM physical WHERE cat=?',(cat,))}
    for target,src,sid,n,pos,byte,verb,guard in stock.execute(
            'SELECT dst,src,sid,ordinal,pos,location,verb,guard FROM edges NOT INDEXED'):
        if verb=='embeds':
            path,_,_,chunk=json.loads(guard)
            k='depot:'+depot_id(path)
            if k not in ids:
                hosts[k].append((cat,k,src,sid,n,pos,chunk))
        elif target not in ids:
            if verb is None:
                dep[target,sid,n]+=1
            elif verb=='imports':
                path,flag,_,_=json.loads(guard)
                if 'depot:'+depot_id(path)!=target or gaps.setdefault(target,path)!=path:
                    raise ValueError('conflicting import spellings')
                hosts[src,sid,n].append((target,pos,int(byte),flag))
    print(cat,len(gaps),len(dep),len(hosts),flush=True)
    peers=defaultdict(set)
    leaves={p.rsplit('\\',1)[-1] for p in gaps.values()}
    for key,path in stock.execute("SELECT DISTINCT k,name FROM names"):
        if key in ids and (leaf:=path.rsplit('\\',1)[-1]) in leaves:
            peers[leaf].add(key)
    bound=Counter()
    seen=defaultdict(set)
    roles=defaultdict(Counter)
    flags=defaultdict(Counter)
    dependency=Counter()
    for (key,_,_),count in dep.items():
        dependency[key]+=count
    if set(dependency)-gaps.keys():
        raise ValueError('unexpected dependency-only targets')
    with closing(open_readonly(folder/'index.sqlite')) as idx:
        for identity,entries in hosts.items():
            if isinstance(identity,str):
                continue
            src,sid,n=identity
            name=lookup_name(stock,src)
            sha=stock.execute('SELECT sha FROM inspections WHERE sid=? AND ordinal=?',(sid,n)).fetchone()[0]
            rec=_record(idx,sha)
            refs=frame(folder/(str(rec['shard'])+'.bin'),rec['refs'],rec['meta']-rec['refs'])
            by_slot=defaultdict(list)
            for slot,chunk,field,at,typ in refs:
                by_slot[slot].append([chunk,field,at,typ])
            for k,pos,at,flag in entries:
                matches=by_slot[pos]
                if not matches:
                    raise ValueError('unaccounted slot')
                count=dep[k,sid,n]
                work.execute('INSERT INTO slot VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                             (cat,k,src,name,sid,n,pos,at,flag,rec['root'],dump(matches),count))
                seen[k].add(src)
                flags[k][flag]+=1
                bound[k]+=len(matches)
                for _,field,_,typ in matches:
                    roles[k][typ+' / '+field.split('[')[0]]+=1
    for key,path in gaps.items():
        local=hosts.get(key,[])
        work.executemany('INSERT INTO local VALUES(?,?,?,?,?,?,?)',local)
        foreign=other.db.execute('SELECT count(*) FROM providers WHERE k=?',(key,)).fetchone()[0]
        work.execute('INSERT INTO gap VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (cat,key,path,path.rsplit('.',1)[-1],sum(flags[key].values()),bound[key],len(seen[key]),
             dependency[key],len(local),foreign,0,dump(roles[key]),dump(flags[key]),
             len(peers[path.rsplit('\\',1)[-1]]),dump(cohorts.get(key,[]))))
    if len(gaps)!=reader.info['deep']['missing'] or sum(sum(x.values()) for x in flags.values())!=reader.info['deep']['missingOccurrences']:
        raise ValueError('reference count changed')
    print(cat,len(gaps),sum(bound.values()),flush=True)


def build(pub):
    tmp=DB.with_suffix('.building')
    with closing(sqlite3.connect(tmp)) as w:
        w.executescript("DROP TABLE IF EXISTS gap; DROP TABLE IF EXISTS slot; DROP TABLE IF EXISTS local;"+DDL)
        with Reader(current(HOME,'stock25')) as a, Reader(current(HOME,'stock251')) as b,w:
            build_one(w,'stock25',pub,a,b)
            build_one(w,'stock251',pub,b,a)
            for cat,other in [('stock25','stock251'),('stock251','stock25')]:
                w.execute('UPDATE gap SET otherUses=coalesce((SELECT uses FROM gap g WHERE g.cat=? AND g.k=gap.k),0) WHERE cat=?',(other,cat))
    with closing(sqlite3.connect(tmp)) as db:
        db.execute('VACUUM')
    tmp.replace(DB)


if __name__=='__main__' and '--check' not in sys.argv:
    build(json.loads((DEST/'current.json').read_bytes()))


def summary(cat,db,li):
    stats=Counter()
    for query,keys in [
        ("""SELECT count(*),sum(uses),sum(bindings),sum(dependencies>0),sum(dependencies),
           sum(hosts>0),sum(hosts),sum(foreignProviders>0),sum(otherUses=0)
           FROM gap WHERE cat=?""",'ids slots fields dependencyIds dependencySlots localIds localCopies otherBuild unique'),
        ("""SELECT count(*),sum(flag=0 AND dep>0),sum((flag=0)!=(dep>0)),sum(bindings='[]'),
         sum(bindings LIKE '%lipsyncAnimSets%'),count(distinct case when bindings like '%subtitleFile%' then k end)
         FROM slot WHERE cat=?""",'checked dependencyAligned disagreement unbound lipSlots subtitleIds'),
        ("""SELECT count(*) FROM slot s WHERE s.cat=? AND EXISTS(SELECT 1 FROM local l WHERE l.cat=s.cat AND l.k=s.k
             AND l.sid=s.sid AND l.ordinal=s.ordinal)""",'sameHost')]:
        stats.update(dict(zip(keys.split(),db.execute(query,(cat,)).fetchone(),strict=True)))
    if stats['unbound'] or stats['checked']!=stats['slots'] or stats['disagreement']:
        raise ValueError('import field or dependency mismatch')
    rows=li.execute("""SELECT count(distinct k),count(*),count(distinct src),
        count(distinct case when present then k end),sum(present),sum(role<>'unmatched' AND present=0)
        FROM actor WHERE cat=?""",(cat,)).fetchone()
    stats.update(dict(zip(('lipIds','actors','scenes','localeIds','localeUses','localeAbsent'),rows)))
    stats['mixedLocale']=li.execute("""SELECT count(*) FROM (SELECT k FROM actor WHERE cat=?
         GROUP BY k HAVING min(present)=0 AND max(present)=1)""",(cat,)).fetchone()[0]
    stats['localeOnly']=stats['localeIds']-stats['mixedLocale']
    stats['sceneNames']=li.execute('SELECT count(*) FROM recovered WHERE cat=?',(cat,)).fetchone()[0]
    examples=[]
    for k,path,src in li.execute('SELECT k,spelling,source FROM recovered WHERE cat=? ORDER BY k',(cat,)):
        if 'depot:'+depot_id(path)!=k:
            raise ValueError('bad scene name')
        examples.append(dict(id=k,title='Recovered scene',detail=path))
    for k,voice,name,owner,ix,slot in li.execute("""SELECT k,voice,path,owner,entry,slot FROM actor
          WHERE cat=? AND present=1 ORDER BY k,src,voice LIMIT 3""",(cat,)):
        examples.append(dict(id=k,title=f'English lip-sync · map row {ix}',detail=f'{owner} · reference {slot} · voice {voice} → {name}'))
    for k,name,n in db.execute("SELECT k,path,bindings FROM gap WHERE cat=? AND cohorts LIKE '%pilot%' ORDER BY k",(cat,)):
        examples.append(dict(id=k,title='Pilot dependency',detail=f'{name} · {n:,} field uses'))
    return dict(counts=stats,
        summary=f"{stats['fields']:,} field uses traced for {stats['ids']:,} unmatched imports. {stats['localeIds']:,} IDs have at least one actor with a supplied English mapping.",
        findings=[dict(title='Scene and voice match',detail=f"{stats['localeUses']:,} actor occurrences match a supplied English animation via the scene and voice tag. {stats['mixedLocale']:,} IDs also have unmatched contexts. The original import is still absent."),
            dict(title='Archive dependencies',detail=f"All {stats['dependencySlots']:,} dependency entries account for {stats['dependencyIds']:,} missing IDs. All matched imports have flag 0. The remaining unmatched imports carry flag 4."),
            dict(title='Embedded objects',detail=f"{stats['localIds']} IDs have {stats['localCopies']} local names in other files. {stats['sameHost']} occurrences have an embedded match in their own provider."),
            dict(title='Build and language',detail=f"{stats['otherBuild']} IDs have a physical provider in the other build. {stats['subtitleIds']:,} IDs are subtitle references.")],
        examples=examples)


def report(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    result=dict(generation=pub['generation'],catalogs={})
    with closing(open_readonly(DB)) as db,closing(open_readonly(DEST/'repair-lipsync.sqlite')) as li:
        for cat in ROOTS:
            row=summary(cat,db,li)
            row['snapshot']=pub['catalogs'][cat]['snapshot']
            result['catalogs'][cat]=row
            print(cat,row['counts'])
    if check:
        if result!=json.loads(REPORT.read_bytes()):
            raise ValueError('stale reference report')
    else:
        REPORT.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n','utf8')


if __name__=='__main__':
    if '--check' not in sys.argv:
        from tools.repair_lipsync import build as build_maps
        build_maps()
    report('--check' in sys.argv)
