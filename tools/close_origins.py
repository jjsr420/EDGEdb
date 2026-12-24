"""Trace each unmatched ID to a source component of the full stored resource graph."""
from collections import Counter,defaultdict
from contextlib import closing
from itertools import zip_longest
import json
from pathlib import Path
import sqlite3
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.close_reach import build_graph,walk,witness,ROOTS,DEST
from edgedb.storage import current,HOME,open_readonly

DB=DEST/'close-origins.sqlite'
PLAN=ROOT/'planning/close-origins.json'


def source_components(graph):
    """Find all zero-indegree nodes, then the remaining source SCCs, including self loops."""
    singles=set(graph)
    for links in graph.values():
        for b,_ in links:
            singles.discard(b)
    # Components downstream of a singleton source cannot themselves be sources.
    reached=walk(graph,singles)
    other=set(graph)-reached.keys()
    del reached
    reverse=defaultdict(list)
    for start in sorted(other):
        for node,_ in graph[start]:
            if node in other:
                reverse[node].append(start)
    # Iterative DFS avoids a recursion limit on long chains.
    seen=set()
    order=[]
    for start in sorted(other):
        if start in seen:
            continue
        stack=[(start,False)]
        while stack:
            a,leaving=stack.pop()
            if leaving:
                order.append(a)
            elif a not in seen:
                seen.add(a)
                stack.append((a,True))
                stack.extend((b,False) for b,_ in graph[a] if b in other and b not in seen)
    labels={}
    islands={}
    for start in reversed(order):
        if start in labels:
            continue
        incoming=False
        pending=[start]
        members=[]
        while pending:
            a=pending.pop()
            if a in labels:
                incoming|=labels[a]!=start
                continue
            labels[a]=start
            members.append(a)
            pending.extend(reverse.get(a,()))
        if not incoming:
            component=sorted(members)
            for member in component:
                islands[member]=component
    return singles,islands


def analyze(cat,stock,out):
    ids,graph,n,missing,*_=build_graph(cat,stock)
    keys=list(ids)
    seeds,cycles=source_components(graph)
    n.update(zeroIncoming=len(seeds),cycleSources=len({v[0] for v in cycles.values()}),
             cycleMembers=len(cycles),ids=len(missing))
    via=walk(graph,seeds|set(cycles))
    if not set(graph)<=via.keys() or not set(missing)<=via.keys():
        raise ValueError('unexplained graph component')
    with closing(open_readonly(DEST/'close-reach.sqlite')) as first:
        pending={k for k, in first.execute("SELECT k FROM gap WHERE cat=? AND cohorts='[]'",(cat,))}
    n.update(previouslyUntraced=len(pending),explained=0,cycleStart=0,singleStart=0)
    names={}
    def name(k):
        if k not in names:
            row=stock.execute('SELECT name FROM names WHERE k=? ORDER BY name LIMIT 1',(k,)).fetchone()
            names[k]=row[0] if row else None
        return names[k]
    groups=Counter()
    examples=[]
    seen=set()
    for node,path in missing.items():
        steps=witness(via,node,keys)
        k=keys[node]
        key=steps[0][0]
        root=ids[key]
        members=[keys[i] for i in cycles.get(root,())]
        label=name(key)
        previous=k in pending
        kind='cycle' if members else 'single'
        ext=label.rsplit('.',1)[-1] if label and '.' in label else 'unknown'
        n[kind+'Start']+=1
        seen.add(key)
        if previous:
            n['explained']+=1
            groups[ext]+=1
        if previous or members:
            examples.append((bool(members),len(steps),key,k,path,label))
        out.execute('INSERT INTO origin VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                    (cat,k,path,key,label,kind,len(steps),previous,json.dumps(members),
                     json.dumps(steps),json.dumps([name(x) for x,_,_ in steps])))
    if n['explained']!=len(pending):
        raise ValueError('untraced import')
    n['selectedSources']=len(seen)
    selected=[]
    examples.sort(reverse=True)
    for cycle,depth,key,k,path,label in examples:
        if key in {x['source'] for x in selected}:
            continue
        selected.append(dict(title=(label or key).split('\\')[-1],source=key,id=k,
             detail=f"{label or key} reaches {path} in {depth} links. "+('The first ID belongs to a source cycle.' if cycle else 'No indexed resource points to this first ID.')))
        if len(selected)==8:
            break
    print(cat,n,groups.most_common(12),flush=True)
    return dict(counts=n,snapshot=json.loads((DEST/'current.json').read_bytes())['catalogs'][cat]['snapshot'],
        examples=selected,byExtension=dict(groups.most_common()),
        summary=f"All {n['ids']:,} imports trace back to a starting file or cycle. This includes {len(pending):,} IDs outside the six selected gameplay and world groups.",
        findings=[dict(title='Starting files',detail=f"{n['singleStart']:,} shortest routes start with a file that has no incoming import, compiled package link or media link."),
                  dict(title='Starting cycles',detail=f"{n['cycleStart']:,} routes begin inside a cycle. Every member can reach every other member. No file outside that cycle points into it."),
                  dict(title='Previously untraced',detail='The most frequent starting file types in this group are '+', '.join(f"{ext} ({count:,})" for ext,count in groups.most_common(5))+'. Ties use stable catalog order.')])


def run(check):
    tmp=DB.with_suffix('.building')
    result=dict(generation=json.loads((DEST/'current.json').read_bytes())['generation'],catalogs={})
    with closing(sqlite3.connect(':memory:' if check else tmp)) as out:
        out.executescript("""DROP TABLE IF EXISTS origin;
        CREATE TABLE origin(cat TEXT,k TEXT,path TEXT,source TEXT,name TEXT,kind TEXT,depth INT,
              previous INT,members TEXT,route TEXT,names TEXT,PRIMARY KEY(cat,k)) WITHOUT ROWID;""")
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat))) as stock,out:
                result['catalogs'][cat]=analyze(cat,stock,out)
        if check:
            with closing(open_readonly(DB)) as old:
                sql='SELECT * FROM origin ORDER BY cat,k'
                if any(b is None or a!=tuple(b) for a,b in zip_longest(out.execute(sql),old.execute(sql))):
                    raise ValueError('origin drift')
            if result!=json.loads(PLAN.read_bytes()):
                raise ValueError('report drift')
    if not check:
        tmp.replace(DB)
        PLAN.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    run('--check' in sys.argv)
