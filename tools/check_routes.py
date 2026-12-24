"""Verify every serialized path independently against stock source and target rows."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import open_readonly,current,HOME
STAGE=HOME/'structures'


def require(valid,reason):
    if not valid:
        raise ValueError(reason)


def verify(cat,stock,packages,origins,routes,records):
    groups=defaultdict(set)
    for edition,dst in records.execute("SELECT DISTINCT edition,dst FROM source JOIN asset USING(s) WHERE cat=?",(cat,)):
        groups[edition].add(dst)
    for cohort,ext in [('quest','quest'),('world','streamingworld'),('sector','streamingsector'),('game','game')]:
        groups[cohort].update(k for k, in stock.execute("""SELECT DISTINCT n.k FROM names n
            WHERE name LIKE ? AND EXISTS(SELECT 1 FROM providers p WHERE p.k=n.k)""",('%.'+ext,)))
    allids=set()
    via=set()
    originsByType={}
    routeCount=0
    catalog=set()
    uses=set()
    hops=0
    def trace(k,depth,raw):
        nonlocal hops
        steps=json.loads(raw)
        require(len(steps)==depth,'wrong hop count')
        cursor=k
        for src,dst,num in reversed(steps):
            require(dst==cursor,'broken chain')
            (catalog if num>0 else uses).add((abs(num),src,dst))
            cursor=src
            hops+=1
        return cursor
    for k,group,depth,raw in routes.execute('SELECT k,cohort,depth,route FROM path WHERE cat=?',(cat,)):
        require(trace(k,depth,raw) in groups[group],'wrong seed')
        routeCount+=1
        via.add(k)
    for k,root,kind,depth,raw,previous,members in origins.execute(
            'SELECT k,source,kind,depth,route,previous,members FROM origin WHERE cat=?',(cat,)):
        require(depth and trace(k,depth,raw)==root,'incorrect starting file')
        require(bool(previous)==(k not in via),'inconsistent group status')
        members=json.loads(members)
        require((kind=='cycle' and root in members) or (kind=='single' and not members),'cycle drift')
        originsByType[root]=set(members)
        allids.add(k)
    with closing(open_readonly(STAGE/'repair-refs.sqlite')) as refs:
        require(allids=={k for k, in refs.execute('SELECT k FROM gap WHERE cat=?',(cat,))},'lost import')
    require(via<=allids,'unknown group import')
    expected={num:(src,dst) for num,src,dst in catalog}
    require(len(expected)==len(catalog),'conflicting catalog edge')
    incoming=defaultdict(set)
    for rowid,src,dst in stock.execute("SELECT rowid,src,dst FROM edges NOT INDEXED WHERE verb IN ('imports','media')"):
        if rowid in expected:
            require(expected.pop(rowid)==(src,dst),'incorrect catalog evidence')
        if dst in originsByType:
            incoming[dst].add(src)
    require(not expected,'unknown catalog edge')
    # Match owners to the physical package result before treating a link as evidence.
    needed={pid for pid,_,_ in uses}
    relevant={int(k[6:])-(1<<63):k for k in originsByType if k.startswith('depot:')}
    extra=defaultdict(set)
    observed=set()
    for pid,target in packages.execute('SELECT package,target FROM uses NOT INDEXED'):
        if pid in needed:
            observed.add((pid,'depot:'+str(target+(1<<63))))
        if target in relevant:
            extra[pid].add(relevant[target])
    hosts=defaultdict(set)
    for pid,key in packages.execute('SELECT p.id,o.k FROM packages p JOIN owners o USING(result) WHERE o.catalog=?',(cat,)):
        if pid in needed:
            hosts[pid].add(key)
        for dst in extra.get(pid,()):
            incoming[dst].add(key)
    require(all(src in hosts[pid] and (pid,dst) in observed for pid,src,dst in uses),'incorrect compiled package evidence')
    for root,members in originsByType.items():
        require(incoming[root]<=members and bool(incoming[root])==bool(members),'outside caller at source')
    print(cat,'full chains',len(allids),'selected paths',routeCount,'hops',hops,
          'distinct edge rows',len(catalog),'compiled links',len(uses),'starting IDs',len(originsByType),flush=True)


if __name__=='__main__':
    with closing(open_readonly(STAGE/'packages.sqlite')) as pk,closing(open_readonly(STAGE/'close-origins.sqlite')) as src,\
         closing(open_readonly(STAGE/'close-reach.sqlite')) as paths,closing(open_readonly(STAGE/'p4-records.sqlite')) as rec:
        for cat in ('stock25','stock251'):
            with closing(open_readonly(current(HOME,cat))) as stock:
                verify(cat,stock,pk,src,paths,rec)
