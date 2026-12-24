"""Rebuild declaration sets from stock bytecode. Account for every removed target."""
from collections import Counter,defaultdict
from contextlib import ExitStack,closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import exclusive,open_readonly
from tools.p4_scripts import Bundle,CALL,ROOTS,DEST
from tools.p4_records import compact,check
from tools.p4_dispatch import Pass,restrict

REPORT=ROOT/'planning/p4-exclusions.json'
STORE=DEST/'p4-exclusions.sqlite'

def partition(before,kept,proof):
    old,now=set(before),set(kept)
    check(len(old)==len(before) and len(now)==len(kept) and now<=old,'Foreign or duplicate target')
    check(old==now or proof,'Unexplained exclusion')
    return sorted(old-now)

def inspect(cat,b,src,dis,rec,out):
    scan=Pass(cat,None,src,b,rec)
    counts=Counter()
    ledger=sha256()
    examples={}
    def save(stage,at,fn,name,before,after,why,receiver,evidence):
        dropped=partition(before,after,why and receiver and evidence)
        if not dropped:return
        counts[stage+'Sites']+=1
        counts[stage+'Excluded']+=len(dropped)
        proof=dict(stage=stage,at=at,src=fn,name=name,receiver=receiver,reason=why,
                   kept=sorted(after),excluded=dropped,evidence=evidence)
        text=compact(proof)
        ledger.update((text+'\n').encode())
        out.execute('insert into ledger values(?,?,?,?,?,?,?,?)',(cat,at,stage,fn,name,receiver,len(dropped),text))
        if stage not in examples or len(text)<len(compact(examples[stage])):examples[stage]=proof
    targets=defaultdict(list)
    for at,kind,dst in dis.execute('select at,kind,dst from target where cat=? order by at,kind,dst',(cat,)):
        targets[at,kind].append(dst)
    scripts=dict(src.execute("select id,signature from symbol where cat=? and kind='function'",(cat,)))
    stream=iter(src.execute("select at,dst from candidate where cat=? order by at,dst",(cat,)))
    it=next(stream,None)
    virtual=set()
    count=0
    for fn,at,kind,name,why,receiver,n,retained in src.execute(
        "select src,at,kind,name,evidence,receiver,matches,retained from site where cat=? order by at",(cat,)):
        ids=[]
        while it and it[0]==at:
            ids.append(it[1])
            it=next(stream,None)
        check(len(ids)==retained and ids and why and all(scripts.get(v) for v in ids),'Absent signature or explanation')
        count+=len(ids)
        check(b.symbols[fn].body<=at<b.symbols[fn].end,'Call outside function')
        token=CALL(b.data,at+1)[2]
        if kind=='direct':
            check(b.data[at]==36 and ids==[token] and n==1 and b.symbols[token].name==name,'Direct target mismatch')
        else:
            check(kind=='virtual' and b.data[at]==37 and b.names[token]==name,'Virtual operand mismatch')
            all_ids=b.dispatch[name]
            expected=restrict(all_ids,[receiver] if receiver else [],scan.res)
            check(len(all_ids)==n and sorted(expected)==ids,'Hierarchy mismatch')
            counts['allDeclarations']+=n
            counts['firstRetained']+=len(ids)
            virtual.add(at)
            save('declaration',at,fn,name,all_ids,ids,why,b.symbols[receiver].name if receiver else '',
                 dict(classId=receiver,ancestry=scan.res.ancestors.get(receiver,()),dispatchKey=token))
        counts[kind]+=1
    check(it is None,'Extra candidate')
    for row in dis.execute("select * from site where cat=? order by at,kind",(cat,)):
        at,fn,kind,name=row['at'],row['src'],row['kind'],row['name']
        ids=targets.pop((at,kind),[])
        check(len(ids)==row['retained'] and row['evidence'],'Target count or explanation')
        rx=[b.classes[x] for x in row['receiver'].split(', ') if x]
        proof=json.loads(row['proof'])
        if kind=='virtual':
            virtual.remove(at)
            before=scan.known[at]
            check(sorted(restrict(before,rx,scan.res))==ids and sorted(set(before)-set(ids))==proof['excluded'],'Dispatch mismatch')
            counts['finalRetained']+=len(ids)
            counts['ambiguous']+=int(len(ids)>1)
        elif kind in ('subscription','unsubscription'):
            if not row['previous']:check(not ids,'Invalid listener match');continue
            keys=[v['name'] for v in proof['byBranch'].values()] or [row['argument']]
            results={k:scan.callbacks_for(k,rx) for k in keys}
            before=sorted({v for a,t in results.values() for v in a})
            check(sorted({v for a,t in results.values() for v in t})==ids,'Listener declaration mismatch')
            for t in proof['byBranch'].values():
                check(sorted(results[t['name']][1])==sorted(t['targets']),'Lost callback branch')
        elif kind=='dispatch':
            if not row['previous']:check(not ids,'Invalid event match');continue
            before=sorted({v for t in row['argument'].split(', ') for v in scan.handlers[b.classes[t]]})
            aligned=[v for v in before if any(b.symbols[v].parent in scan.res.ancestors[k] or
                         k in scan.res.ancestors[b.symbols[v].parent] for k in rx)]
            check((aligned or before)==ids,'Payload target mismatch')
        else:
            check(not row['previous'] and not ids,'Unaudited call type')
            continue
        check(len(before)==row['previous'],'Prior alternatives changed')
        save(kind,at,fn,name,before,ids,row['evidence'],row['receiver'],dict(operand=row['argument'],**proof))
    check(not virtual and not targets,'Unmatched script site')
    counts['excluded']=sum(v for k,v in counts.items() if k.endswith('Excluded'))
    counts['sites']=sum(v for k,v in counts.items() if k.endswith('Sites'))
    check(counts['firstRetained']==counts['allDeclarations']-counts['declarationExcluded'] and
          counts['finalRetained']==counts['firstRetained']-counts['virtualExcluded'] and
          count==counts['direct']+counts['firstRetained'],'Alternative accounting')
    return dict(counts=dict(counts),examples=list(examples.values()),ledgerSha256=ledger.hexdigest())

def main():
    stage=STORE.with_suffix('.'+uuid4().hex+'.tmp')
    try:
        with exclusive(DEST,'p4-exclusions'),ExitStack() as stack:
            src,dis,rec=[stack.enter_context(closing(open_readonly(DEST/('p4-'+n+'.sqlite')))) for n in ('scripts','dispatch','records')]
            pins=dict(src.execute('select * from metadata'))
            result=dict(version='p4-exclusions-1',generation=pins['generation'],catalogs={})
            with closing(sqlite3.connect(stage)) as out:
                out.executescript("""create table metadata(key text primary key,value text);
                    create table ledger(cat,at,stage,src,name,receiver,n,detail,primary key(cat,at,stage)) without rowid;""")
                out.executemany('insert into metadata values(?,?)',pins.items())
                for cat,root in ROOTS.items():
                    raw=(root/'r6/cache/final.redscripts').read_bytes()
                    sha=sha256(raw).hexdigest()
                    dp=dict(dis.execute('select * from metadata'))
                    check(sha==pins[cat+'Sha256']==dp[cat+'Sha256'] and pins[cat]==dp[cat] and pins['generation']==dp['generation'],'Changed scripts')
                    study=inspect(cat,Bundle(raw),src,dis,rec,out)
                    print(cat,study['counts'],flush=True)
                    result['catalogs'][cat]=dict(snapshot=pins[cat],sha256=sha,**study)
                out.commit()
            body=json.dumps(result,indent=2)+'\n'
            if '--check' in sys.argv:
                check(REPORT.read_text('utf8')==body,'Changed exclusions')
                with closing(open_readonly(STORE)) as old,closing(open_readonly(stage)) as new:
                    for table in ('ledger','metadata'):
                        sql='select * from '+table+' order by 1,2,3' if table=='ledger' else 'select * from metadata order by 1'
                        check(all(tuple(x)==tuple(y) for x,y in zip(old.execute(sql),new.execute(sql),strict=True)),'Ledger mismatch')
            else:
                stage.replace(STORE)
                path=REPORT.with_suffix('.stage.json')
                path.write_text(body,encoding='utf8',newline='\n')
                path.replace(REPORT)
    finally:stage.unlink(missing_ok=True)
if __name__=='__main__':main()
