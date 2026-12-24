"""Same immutable stock inputs, two clients and two adjacency implementations."""
from array import array
from collections import defaultdict
from contextlib import closing
import ctypes
import json
from pathlib import Path
import statistics
import subprocess
import sys
import threading
from time import perf_counter_ns

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import current,open_readonly,HOME
from edgedb.service import server,dispatch
from tools.index_packages import ROOTS,DEST

REPORT=ROOT/'planning/repair-clients.json'


def peak():
    class Mem(ctypes.Structure):
        _fields_=[('cb',ctypes.c_ulong),('faults',ctypes.c_ulong)]+[(c,ctypes.c_size_t) for c in 'abcdefgh']
    stats=Mem()
    if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(stats),ctypes.sizeof(stats)):
        raise OSError('Unable to measure the worker')
    return stats.a


def test_client(cat,key):
    with server(HOME,0) as app:
        t=threading.Thread(target=app.serve_forever,daemon=True)
        t.start()
        try:
            args=dict(catalog=cat,key=key,limit=10)
            expected={name:dispatch({cat:current(HOME,cat)},op,args) for name,op in (('owner','inspect'),('uses','usedBy'))}
            script="""require('./clients/edgedb-inspector/extension.cjs').read(Number(process.argv[1]),process.argv[2],process.argv[3]).then(x=>process.stdout.write(JSON.stringify(x)))"""
            js=subprocess.run(['node.exe','-e',script,str(app.server_port),cat,key],check=True,capture_output=True,timeout=30)
            if json.loads(js.stdout)!=json.loads(json.dumps(expected)):
                raise ValueError('host client and Python results differed')
            return expected['owner']['snapshot']
        finally:
            app.shutdown()
            t.join()


def measure(cat):
    path=current(HOME,cat)
    with closing(open_readonly(path)) as db:
        ids={}
        uses=defaultdict(lambda:array('I'))
        usedby=defaultdict(lambda:array('I'))
        start=perf_counter_ns()
        count=0
        samples=[]
        for a,b in db.execute('SELECT src,dst FROM edges NOT INDEXED'):
            i=ids.setdefault(a,len(ids))
            j=ids.setdefault(b,len(ids))
            uses[i].append(j)
            usedby[j].append(i)
            if count%30013==0:
                samples.append((a,b))
            count+=1
        load=(perf_counter_ns()-start)/1e6
        names=list(ids)
        timings=defaultdict(list)
        def compare(name,left,right):
            t=perf_counter_ns()
            a=left()
            u=perf_counter_ns()
            b=right()
            v=perf_counter_ns()
            if a!=b:
                raise ValueError('memory traversal differs from SQL')
            timings[name+'RAM'].append((u-t)/1000)
            timings[name+'SQL'].append((v-u)/1000)
        def sql(k,forward=True):
            q='SELECT dst FROM edges WHERE src=? ORDER BY rowid LIMIT 20' if forward else 'SELECT src FROM edges WHERE dst=? ORDER BY rowid LIMIT 20'
            return [x[0] for x in db.execute(q,(k,))]
        for a,b in samples:
            i,j=ids[a],ids[b]
            compare('forward',lambda i=i:[names[k] for k in uses[i][:20]],lambda a=a:sql(a))
            compare('reverse',lambda j=j:[names[k] for k in usedby[j][:20]],lambda b=b:sql(b,False))
            compare('twoSteps',lambda i=i:[[names[v] for v in uses.get(k,())[:20]] for k in uses[i][:5]],
                    lambda a=a:[sql(n) for n in sql(a)[:5]])
            compare('filter',lambda i=i:[names[k] for k in uses[i] if names[k].startswith('depot:')][:20],
                    lambda a=a:[x[0] for x in db.execute("SELECT dst FROM edges WHERE src=? AND dst LIKE 'depot:%' ORDER BY rowid LIMIT 20",(a,))])
        return dict(edges=count,nodes=len(ids),samples=len(samples),comparisons=len(samples)*4,
                    fileBytes=path.stat().st_size,loadMs=round(load),peakBytes=peak(),
                    timings={k:dict(medianUs=round(statistics.median(v),2),p95Us=round(sorted(v)[int(.95*len(v))],2)) for k,v in timings.items()})


def main(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    result=dict(generation=pub['generation'],catalogs={})
    for cat in ROOTS:
        sample='depot:7502921276676023990'
        snapshot=test_client(cat,sample)
        if snapshot!=pub['catalogs'][cat]['snapshot']:
            raise ValueError('client snapshot mismatch')
        if check:
            bench=json.loads(REPORT.read_bytes())['catalogs'][cat]['benchmark']
            with closing(open_readonly(current(HOME,cat))) as db:
                if bench['edges']!=db.execute('SELECT count(*) FROM edges').fetchone()[0]:
                    raise ValueError('stock edge count changed')
        else:
            bench=json.loads(subprocess.check_output([sys.executable,__file__,'--worker',cat]))
        print(cat,bench,flush=True)
        result['catalogs'][cat]=dict(snapshot=snapshot,benchmark=bench,
            counts={k:v for k,v in bench.items() if k!='timings'},
            summary=f"{bench['edges']:,} links loaded. All {bench['comparisons']:,} sampled adjacency checks agreed with SQLite.",
            findings=[dict(title='Two client reads',detail='The Node editor adapter and direct Python client agreed on the complete inspect and reverse-reference pages for the installed lip-sync map. The actual editor host remains untested.'),
                dict(title='Measured peak',detail=f"The isolated comparison worker peaked at {bench['peakBytes']/2**20:.0f} MiB including Python and SQLite. The in-memory index took {bench['loadMs']/1000:.1f} seconds to construct.")],
            examples=[dict(title=k,detail=f"Median {v['medianUs']} µs · 95th percentile {v['p95Us']} µs") for k,v in bench['timings'].items()])
    if check:
        if result!=json.loads(REPORT.read_bytes()):
            raise ValueError('stale client receipt')
    else:
        REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    if '--worker' in sys.argv:
        print(json.dumps(measure(sys.argv[-1])))
    else:
        main('--check' in sys.argv)
