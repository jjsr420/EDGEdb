"""Compute reproducible shortest structural witnesses to every unmatched resource."""
from collections import Counter,defaultdict,deque
from contextlib import closing
from pathlib import Path
import json
import sqlite3
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import ROOTS,DEST
from edgedb.storage import HOME,current,open_readonly
DB=DEST/'close-reach.sqlite'
REPORT=ROOT/'planning/close-reach.json'


def walk(adjacency,seeds):
    via={s:None for s in sorted(seeds)}
    queue=deque(via)
    while queue:
        head=queue.popleft()
        for node,witness in adjacency.get(head,()):
            if node not in via:
                via[node]=(head,witness)
                queue.append(node)
    return via


def witness(via,node,names):
    if node not in via:
        return []
    route=[]
    while via[node] is not None:
        back,e=via[node]
        route.append([names[back],names[node],e])
        node=back
    return route[::-1]


def build_graph(cat,stock):
    ids={}
    graph=defaultdict(list)
    def index(k):
        return ids.setdefault(k,len(ids))
    n=Counter()
    with closing(open_readonly(DEST/'repair-refs.sqlite')) as refs:
        missing={index(k):path for k,path in refs.execute('SELECT k,path FROM gap WHERE cat=? ORDER BY k',(cat,))}
        origins={index(k):v for k,v in refs.execute('SELECT src,count(*) FROM slot WHERE cat=? GROUP BY 1',(cat,))}
        marker={index(k) for k, in refs.execute("SELECT k FROM gap WHERE cat=? AND dependencies>0",(cat,))}
    inbound=Counter()
    for rowid,src,dst in stock.execute("SELECT rowid,src,dst FROM edges NOT INDEXED WHERE verb IN ('imports','media') ORDER BY rowid"):
        a,b=index(src),index(dst)
        graph[a].append((b,rowid))
        if b in origins:
            inbound[b]+=1
        n['archiveLinks']+=1
    with closing(open_readonly(DEST/'packages.sqlite')) as packages:
        hosts=defaultdict(list)
        for pid,k in packages.execute("""SELECT p.id,o.k FROM packages p JOIN owners o USING(result)
                         WHERE o.catalog=? ORDER BY p.id,o.sid,o.ordinal""",(cat,)):
            hosts[pid].append(index(k))
        for target,pid in packages.execute('SELECT target,package FROM uses NOT INDEXED ORDER BY rowid'):
            b=index('depot:'+str(target + (1<<63)))
            for a in hosts.get(pid,()):
                graph[a].append((b,-pid))
                if b in origins:
                    inbound[b]+=1
                n['packageLinks']+=1
    n['graphProviderIds']=sum(1 for k, in stock.execute('SELECT DISTINCT k FROM providers') if k in ids)
    return ids,graph,n,missing,origins,marker,inbound


def analyze(cat,stock,db):
    ids,graph,n,missing,origins,marker,inbound=build_graph(cat,stock)
    def index(k):
        return ids.setdefault(k,len(ids))
    roots={}
    with closing(open_readonly(DEST/'p4-records.sqlite')) as record:
        for edition in ('base','ep1'):
            roots[edition]={index(k) for k, in record.execute("""SELECT DISTINCT dst FROM asset JOIN source USING(s)
                    WHERE cat=? AND edition=? ORDER BY dst""",(cat,edition))}
    for category,ext in [('quest','quest'),('world','streamingworld'),('sector','streamingsector'),('game','game')]:
        roots[category]={index(k) for k, in stock.execute("""SELECT DISTINCT n.k FROM names n
             WHERE name LIKE ? AND EXISTS(SELECT 1 FROM providers p WHERE p.k=n.k) ORDER BY n.k""",('%.'+ext,))}
    names=list(ids)
    bykey=defaultdict(list)
    cohort={}
    examples=[]
    print(cat,'edges',n,flush=True)
    for category,seeds in roots.items():
        via=walk(graph,seeds)
        count=Counter(seeds=len(seeds),visited=len(via))
        for key,path in missing.items():
            if key not in via:
                continue
            route=witness(via,key,names)
            bykey[key].append(category)
            count['ids']+=1
            count['dependencies']+=key in marker
            count['longest']=max(count['longest'],len(route))
            count['over12']+=len(route)>12
            db.execute('INSERT INTO path VALUES(?,?,?,?,?)',(cat,category,names[key],len(route),json.dumps(route,separators=(',',':'))))
        n[category+'Targets']=count['ids']
        cohort[category]=count
        print(cat,category,count,flush=True)
    for key,path in missing.items():
        db.execute('INSERT INTO gap VALUES(?,?,?,?)',(cat,names[key],path,json.dumps(bykey.get(key,[]))))
    n.update(ids=len(missing),reached=len(bykey),noWitness=len(missing)-len(bykey),owners=len(origins),
             noCaller=sum(k not in inbound for k in origins),indexedOwners=sum(k in inbound for k in origins))
    for rid,count in origins.items():
        db.execute('INSERT INTO owner VALUES(?,?,?,?)',(cat,names[rid],count,inbound[rid]))
    for category in roots:
        item=db.execute('SELECT k,depth,route FROM path WHERE cat=? AND cohort=? ORDER BY depth DESC,k LIMIT 1',(cat,category)).fetchone()
        if item:
            k,depth,raw=item
            src=json.loads(raw)[0][0] if depth else k
            examples.append(dict(title=category+' · '+str(depth)+' links',id=k,detail=f'{src} reaches {missing[ids[k]]} by stored relationships.'))
    return dict(counts=n,cohorts=cohort,examples=examples,
       summary=f"{n['reached']:,} of {n['ids']:,} unmatched imports have a static route from a selected root group. {n['noWitness']:,} have no such route.",
       findings=[dict(title='Gameplay caches',detail=f"Starting from every typed resource field, base reaches {n['baseTargets']:,} missing IDs and EP1 reaches {n['ep1Targets']:,}. All physical copies are considered."),
           dict(title='Quest and world paths',detail=f"{n['questTargets']:,} reachable from quest files, {n['sectorTargets']:,} from sectors, {n['worldTargets']:,} from streaming worlds. Groups overlap."),
           dict(title='Owner checks',detail=f"{n['noCaller']:,} of {n['owners']:,} direct owners have no indexed incoming import, compiled package use or media reference. They may still be entry points.")])


def run(check):
    tmp=DB.with_suffix('.building')
    pub=json.loads((DEST/'current.json').read_bytes())
    result=dict(generation=pub['generation'],catalogs={})
    with closing(sqlite3.connect(':memory:' if check else tmp)) as db:
        db.executescript("""DROP TABLE IF EXISTS path; DROP TABLE IF EXISTS gap; DROP TABLE IF EXISTS owner;
           CREATE TABLE path(cat TEXT,cohort TEXT,k TEXT,depth INT,route TEXT,PRIMARY KEY(cat,cohort,k)) WITHOUT ROWID;
           CREATE TABLE gap(cat TEXT,k TEXT,path TEXT,cohorts TEXT,PRIMARY KEY(cat,k)) WITHOUT ROWID;
           CREATE TABLE owner(cat TEXT,k TEXT,slots INT,inbound INT,PRIMARY KEY(cat,k)) WITHOUT ROWID;""")
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat))) as stock,db:
                item=analyze(cat,stock,db)
                item['snapshot']=pub['catalogs'][cat]['snapshot']
                result['catalogs'][cat]=item
        if check:
            from itertools import zip_longest
            with closing(open_readonly(DB)) as old:
                for table in ('gap','path','owner'):
                    sql='SELECT * FROM '+table+' ORDER BY 1,2,3'
                    if any(b is None or a!=tuple(b) for a,b in zip_longest(db.execute(sql),old.execute(sql))):
                        raise ValueError('witness drift')
            if result!=json.loads(REPORT.read_bytes()):
                raise ValueError('stale routes')
    if not check:
        tmp.replace(DB)
        REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    run('--check' in sys.argv)
