"""Second-pass sparse label hypotheses. The published flat directory stays unchanged."""
from collections import defaultdict,Counter
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import struct
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_records import DB, OUT, SCHEMA, TARGET, ROOTS, check, candidates, current, HOME, open_readonly
from tools.p4_labels import complete_screen
from tools.selection_equipment import extend

REPORT = ROOT/'planning/p4-sparse.json'


def compare(type_name, known):
    return 'unseen' if not known else 'compatible' if type_name in known else 'mismatch'


def scan(db,src,s,cols,previous,cat,edition):
    owners={k:(kind,name) for k,kind,name in db.execute('select k,kind,name from owner where s=?',(s,))}
    loose={k:(g,i,at) for k,g,i,at in db.execute('select k,g,i,at from directory where s=? and src is null',(s,))}
    pools=dict(src.execute('select g,kind from pool where s=?',(s,)))
    # Explicitly exclude hypotheses already examined and withheld by the first pass.
    old={(kind,field) for kind,flds in previous.items() for field in flds}
    old.update(db.execute('select kind,field from evidence where s=?',(s,)))
    options={kind:{f:n for f,n in fields.items() if (kind,f) not in old} for kind,fields in cols.items()}
    hits,conflicts=candidates(((k,v[0]) for k,v in owners.items() if v[0] in cols),loose,options,{})
    # Pools present on actual schema-assigned fields of the same name are a
    # cross-class warning signal, never evidence of ownership on this class.
    seen=defaultdict(set)
    wanted={f for _,_,f,_,_ in hits.values()}
    marks=','.join('?' for f in wanted)
    if marks:
        for f,g in db.execute(f'select distinct field,g from directory where s=? and method=0 and field in ({marks})',(s,*sorted(wanted))):
            seen[f].add(pools[g])
    support=Counter((kind,f,p) for _,kind,f,p,_ in hits.values())
    matches=[]
    flags=Counter()
    for flat,(k,kind,f,p,_) in sorted(hits.items()):
        pool,i,at=loose[flat]
        check(pool==p and support[kind,f,p]>=2 and extend(k,('.'+f).encode())==flat,'Invalid sparse evidence')
        name=owners[k][1]
        value_at=src.execute('select at from datum where s=? and g=? and i=?',(s,p,i)).fetchone()[0]
        state=compare(pools[p],seen[f])
        flags[state]+=1
        matches.append(dict(id=str(k),kind=kind,name=name,field=f,flat=str(flat),at=at,pool=p,entry=i,type=pools[p],
                            valueAt=value_at,hits=support[kind,f,p],typeCheck=state,schemaTypes=sorted(seen[f]),
                            method='candidate'))
    digest=db.execute('select sha from source where s=?',(s,)).fetchone()[0]
    check(digest==src.execute('select sha from source where s=?',(s,)).fetchone()[0],'Wrong source')
    counts=dict(residual=len(loose),matches=len(matches),conflicts=conflicts,groups=len(support),owners=len({v['id'] for v in matches}),
                compatible=flags['compatible'],mismatch=flags['mismatch'],unseen=flags['unseen'])
    print(cat,edition,counts,flush=True)
    return dict(sha=digest,counts=counts,matches=matches)


def run(workers):
    labels=json.loads(OUT.read_bytes())
    schema=SCHEMA.read_bytes()
    check(sha256(schema).hexdigest()==labels['pins']['schema'],'Stale schema')
    terms={('.'+f).encode() for v in json.loads(schema).values() for f in v['fields']}
    terms.update(('.'+f).encode() for v in labels['columns'].values() for f in v)
    with closing(open_readonly(TARGET)) as db,closing(open_readonly(DB)) as src:
        meta=dict(db.execute('select * from metadata'))
        check(meta==dict(src.execute('select * from metadata'))==labels['pins'],'Stale indexes')
        union=defaultdict(set)
        for k,kind in db.execute('select k,kind from owner'):
            union[kind].add(k)
        loose={k for k, in db.execute('select k from directory where src is null')}
        print(len(terms),'terms',len(loose),'residual keys',flush=True)
        cols=complete_screen(union,terms,loose,workers)
        result=dict(version='p4-sparse-1',generation=meta['generation'],terms=len(terms),residualKeys=len(loose),
                    scope='Review candidates only. All remain unassigned. A compatible pool on another class cannot verify the owner.',
                    catalogs={})
        for cat in ROOTS:
            check(current(HOME,cat).stem==cat+'-'+meta[cat],'Stale snapshot')
            raw=(ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
            check(sha256(raw).hexdigest()==labels['scripts'][cat],'Stale script cache')
            start,size=struct.unpack_from('<II',raw,32)
            direct={m.group()[1:].decode() for m in re.finditer(rb'(?<=\0)\.[A-Za-z_][0-9A-Za-z_]*(?=\0)',raw[start:start+size])}
            # Every dotted REDS literal was already tested on every class. Do not re-admit
            # previously withheld conflicting spellings on a smaller set of residual flats.
            fresh={k:{f:n for f,n in fs.items() if f not in direct} for k,fs in cols.items()}
            editions={}
            for s,edition in db.execute('select s,edition from source where cat=? order by s',(cat,)):
                editions[edition]=scan(db,src,s,fresh,labels['columns'],cat,edition)
            check(set(editions)=={'base','ep1'},'Incomplete TweakDB edition set')
            result['catalogs'][cat]=dict(snapshot=meta[cat],editions=editions)
        return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=8)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    result=run(args.workers)
    if args.check:
        check(json.loads(REPORT.read_bytes())==result,'Sparse evidence changed')
    else:
        stage=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        stage.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')
        stage.replace(REPORT)


if __name__=='__main__':
    main()
