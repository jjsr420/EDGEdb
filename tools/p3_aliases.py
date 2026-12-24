"""Check remaining bone names against full parent paths and reordered tokens in the same linked rigs."""
from pathlib import Path
import sys,json,re
from contextlib import closing,ExitStack
from functools import lru_cache
from collections import defaultdict,Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p3_contexts import BASE,open_readonly,require,unpack,check_db,read_info_for

def tokens(name):
    return tuple(sorted(t.casefold() for t in re.split(r'[_\s.-]+',name) if t))

def paths(names,parents):
    def trace(i):
        result=[]
        while i>=0:
            require(len(result)<len(names) and i<len(names),'Rig parent cycle')
            result.append(names[i])
            i=parents[i]
        return '|'.join(reversed(result))
    return [trace(i) for i in range(len(names))]

def audit(cat,gen,h,m,s,g,x):
    snap=read_info_for(cat)
    for source in (h,m,s,g,x):
        check_db(source,cat,snap,gen)
    data={}
    for k,b in m.execute("select distinct k,bid from file where catalog=? and root='animRig'",(cat,)):
        d=unpack(g.execute('select data from objects where bid=? and obj=0',(b,)).fetchone()[0])
        require(k not in data,'Divergent rig')
        data[k]=dict(zip(paths(d['names'],d['parents']),d['names']))
    @lru_cache(1200)
    def graph(keys):
        full=defaultdict(list)
        words=defaultdict(list)
        for k in keys:
            for path,n in data.get(k,{}).items():
                full[path].append([k,n])
                words[tokens(n)].append([k,n])
        return full,words
    counts=Counter()
    findings=[]
    for row in s.execute("select rid,pid,bind,evidence from skin where cat=? and prior='missing names' and linkedGap>0",(cat,)):
        rid,pid,bind,blob=row
        rec=unpack(blob)
        a=h.execute('select k,sid,ordinal,chunk,mesh,rig,obj,component,pid from route where rowid=? and catalog=?',(rid,cat)).fetchone()
        require(a['pid']==pid,'Wrong route')
        variants=unpack(x.execute('select variants from scope where cat=? and pid=? and bind=?',(cat,pid,bind)).fetchone()[0])
        shared=set.intersection(*(set(v['linked']) for v in variants))|{a['rig']}
        full,words=graph(tuple(sorted(filter(None,shared))))
        names=rec['remainingNames']
        counts['routes']+=1
        counts['missingOccurrences']+=len(names)
        candidates=[]
        for name in names:
            if '|' in name:
                counts['qualifiedNames']+=1
                hits=full.get(name)
                method='exact parent path'
            else:
                hits=words.get(tokens(name))
                method='same tokens'
            if hits:
                counts[method]+=1
                candidates.append(dict(name=name,method=method,hits=hits))
        if candidates:
            counts['routesWithCandidates']+=1
            counts['allGapsHaveCandidates']+=len(names)==len(candidates)
            findings.append(dict(routeId=rid,**dict(a),missing=len(names),candidates=candidates))
    prior=json.loads((ROOT/'planning/rig-evidence.json').read_bytes())['catalogs'][cat]
    require(prior['counts']['gapAudits']==counts['routes'],'Incomplete gap audit')
    print(cat,counts)
    return dict(snapshot=snap,counts=counts,findings=findings)

if __name__=='__main__':
    gen=json.loads((BASE/'current.json').read_bytes())['generation']
    with ExitStack() as stack:
        dbs=[stack.enter_context(closing(open_readonly(BASE/(f+'.sqlite')))) for f in ['impact','materials','skinning','geometry','contexts']]
        output=dict(generation=gen,version='rig-spellings-1',
                    limits='A qualified name must match the entire stored hierarchy. Other names can share a case-folded token multiset. These comparisons never change rig assignments.',
                    catalogs={cat:audit(cat,gen,*dbs) for cat in ('stock25','stock251')})
    (ROOT/'planning/rig-spellings.json').write_text(json.dumps(output,indent=2)+'\n','utf8')
