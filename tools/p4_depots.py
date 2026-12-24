"""Compare complete physical archive inventories, preserving duplicate depot providers."""
from collections import Counter
from contextlib import ExitStack,closing
from itertools import groupby
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_versions import CATS,REPORT as VERSIONS,ordered,archive_identity
from tools.p4_records import check,open_readonly,current,HOME,TARGET
from edgedb.query import lookup_name
REPORT=ROOT/'planning/p4-depots.json'

def records(db):
    names=dict(db.execute('select id,name from sources'))
    for key,g in groupby(db.execute('select k,sid,ordinal,digest,rawSize from providers order by k,sid,ordinal'),lambda r:r[0]):
        yield key,[dict(archive=names[s],sid=s,ordinal=i,digest=h,bytes=n) for k,s,i,h,n in g]

def collect():
    v=json.loads(VERSIONS.read_bytes())
    c=Counter()
    rows=[]
    with ExitStack() as stack:
        rec,old,new=[stack.enter_context(closing(open_readonly(p))) for p in (TARGET,*[current(HOME,k) for k in CATS])]
        pins=dict(rec.execute('select * from metadata'))
        check(v['generation']==pins['generation'] and all(v['snapshots'][k]==pins[k] and current(HOME,k).stem==k+'-'+pins[k] for k in CATS),'Depot sources')
        for k,a,b in ordered(records(old),records(new)):
            x=a[1] if a else []
            y=b[1] if b else []
            c['union']+=1
            c['oldCopies']+=len(x)
            c['newCopies']+=len(y)
            if archive_identity(x)==archive_identity(y):
                c['unchanged']+=1
                continue
            status='added' if not x else 'removed' if not y else 'changed'
            c[status]+=1
            refs=[]
            for s,cat,ed in rec.execute('select s,cat,edition from source order by s'):
                uses=rec.execute('select count(*) from asset where s=? and dst=?',(s,k)).fetchone()[0]
                if uses:refs.append(dict(catalog=cat,edition=ed,uses=uses))
            rows.append(dict(key=k,status=status,name=lookup_name(new,k) or lookup_name(old,k),before=x,after=y,gameplay=refs))
        for db,field in [(old,'oldCopies'),(new,'newCopies')]:
            check(c[field]==db.execute('select sum(total) from sources').fetchone()[0],'Archive coverage')
        for ed,d in v['editions'].items():
            check({x['key'] for x in rows if any(r['edition']==ed for r in x['gameplay'])}==
                  {x['key'] for x in d['deltas'] if x['space']=='resource'},'Resource set mismatch')
    return dict(version='p4-depots-1',generation=v['generation'],snapshots=v['snapshots'],counts=dict(c),rows=rows)

if __name__=='__main__':
    result=collect()
    if '--check' in sys.argv:check(json.loads(REPORT.read_bytes())==result,'Archive diff changed')
    else:
        tmp=REPORT.with_suffix('.stage.json')
        tmp.write_text(json.dumps(result,indent=2)+'\n','utf8')
        tmp.replace(REPORT)
    print(result['counts'])
