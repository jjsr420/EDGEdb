"""Tiny repeatable P0 workload. No installed game or third-party modules required."""
import json
import platform
from pathlib import Path
import sqlite3
import statistics
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import tracemalloc

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edgedb.demo import demo
from edgedb.query import Reader
from edgedb.storage import ROOT, current
from tests.reference import Memory


def bench(fn, n=250):
    fn()
    timings = []
    for _ in range(n):
        start = perf_counter_ns()
        fn()
        timings.append((perf_counter_ns()-start)/1000)
    return {'medianUs':round(statistics.median(timings),2),
            'p95Us':round(sorted(timings)[int(n*.95)-1],2)}


def main():
    with TemporaryDirectory(dir=ROOT) as folder:
        home = Path(folder)
        tracemalloc.start()
        m = Memory()
        peak_mem = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        tracemalloc.start()
        info = demo(home)
        peak_build = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        db = current(home,'demo')
        results = dict(python=platform.python_version(),sqlite=sqlite3.sqlite_version,
                       diskBytes=db.stat().st_size, memoryReaderPeakPythonBytes=peak_mem,
                       builderPeakPythonBytes=peak_build, snapshot=info['snapshot'], iterations=250)
        src, dst = 'event:smg', 'effect:missing'
        with Reader(db,'smg') as r, Reader(db,'civilian') as c:
            jobs = {
                'forward':(lambda:m.neighbors(src,False,'smg'),lambda:r.neighbors(src,'uses')),
                'reverse':(lambda:m.neighbors(dst,True,'smg'),lambda:r.neighbors(dst,'usedBy')),
                'paths':(lambda:m.paths(src,dst,'smg'),lambda:r.paths(src,dst)),
                'filtered':(lambda:m.paths(src,dst,'civilian',True),lambda:c.paths(src,dst,applicable=True))}
            for name,(memory,sql) in jobs.items():
                results[name] = {'reference':bench(memory),'catalog':bench(sql)}
            expected = r.paths(src,dst)
        with Reader(db,'smg') as reopened:
            if reopened.paths(src,dst) != expected:
                raise ValueError('Changed after reopening')
        results['restart'] = 'identical'
        print(json.dumps(results,indent=2))


if __name__ == '__main__':
    main()
