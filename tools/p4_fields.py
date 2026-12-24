"""Check every TweakDB flat against all three WolvenKit name tables and stock script literals."""
from collections import Counter,defaultdict
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import struct
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_dictionary import DICT,twid
from tools.p4_records import check,TARGET,ROOTS,DEST,open_readonly,exclusive,compact
from edgedb.storage import HOME,current

DB=DEST/'p4-fields.sqlite'
REPORT=ROOT/'planning/p4-fields.json'
DDL="""
create table metadata(key text primary key,value text);
create table source(s integer primary key,cat,edition,sha,script,summary,unique(cat,edition));
create table audit(s,k,method,src,field,at,g,i,label,owner,prefix,suffix,state,uses,dictionaryAt,primary key(s,k)) without rowid;
create table scriptUse(cat,k,src,at,name);
create index on_owner on audit(s,owner,k);
create index on_state on audit(s,state,k);
create index on_source on audit(s,src,k);
create index on_script on scriptUse(cat,k);
"""

def classify(method,src,owner_name,field,k,label,owner,active):
    if label is None:return ('schema only','candidate only','unlabelled')[method]
    if method==2:
        if not owner or not active:return 'no record'
        if owner_name and owner_name!=label.rpartition('.')[0]:return 'prefix conflict'
        return 'record prefix' if owner_name else 'unnamed prefix'
    if src!=owner or field!=label.rpartition('.')[2] or (owner_name and owner_name+'.'+field!=label):
        return 'schema conflict' if method==0 else 'candidate conflict'
    return 'schema agreement' if method==0 else 'candidate agreement'

def summary_row(row):
    s,k,method,src,f,at,g,i,label,owner,prefix,suffix,state,uses,pos=row
    return dict(flat=str(k),at=at,pool=g,entry=i,label=label,proposed=str(src) if src else None,
                field=f,prefix=prefix,owner=str(owner) if owner else None,suffix=suffix,state=state,scriptUses=uses,dictionaryAt=pos)

def analyze(out,rec,lit,cat,edition,info,labels,raw,sparse):
    s=info['s']
    owners=dict(rec.execute("select k,name from owner where s=?",(s,)))
    suffix=Counter()
    stats=Counter()
    buckets=defaultdict(Counter)
    samples=defaultdict(list)
    scripts=Counter(k for k, in out.execute('select k from scriptUse where cat=?',(cat,)))
    rows=[]
    unpack=struct.Struct('<QI').unpack_from
    proposals={int(v['flat']):v for v in sparse['matches']}
    for _,k,src,f,at,g,i,method in rec.execute('select * from directory where s=? order by k',(s,)):
        check(unpack(raw,at)==(k,i),'Flat identity mismatch')
        stats['examined']+=1
        full=labels.get(k)
        if method==0 and full and owners[src] and owners[src]+'.'+f==full[0]:
            stats['schema agreement']+=1
            continue
        label,pos=full if full else (None,None)
        prefix,sep,end=label.rpartition('.') if label else (None,'',None)
        owner=twid(prefix) if sep and prefix else None
        state=classify(method,src,owners.get(src or owner),f,k,label,owner,owner in owners)
        stats[state]+=1
        if state=='schema agreement':continue
        if k in proposals:
            p=proposals[k]
            check(method==2,'Unexpected sparse assignment')
            matched=label and owner==int(p['id']) and end==p['field'] and state!='prefix conflict'
            stats['sparseAgree' if matched else 'sparseDisagree' if label else 'sparseAbsent']+=1
        if method==2:
            stats['unassigned']+=1
            if label:stats['named']+=1
            if scripts[k]:stats['literalKeys']+=1
            buckets[state][prefix.partition('.')[0] if prefix else '—']+=1
        if method==1 and state=='candidate agreement':suffix[end]+=1
        row=(s,k,method,src,f,at,g,i,label,owner,prefix,end,state,scripts[k],pos)
        if len(samples[state])<5:samples[state].append(summary_row(row))
        rows.append(row)
        if len(rows)==10000:
            out.executemany('insert into audit values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',rows)
            rows.clear()
    out.executemany('insert into audit values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',rows)
    for state in ('unlabelled','candidate conflict','schema conflict','candidate only','schema only','record prefix','unnamed prefix','no record','prefix conflict','sparseAbsent','sparseAgree','sparseDisagree'):
        stats[state]+=0
    c=json.loads(info['summary'])['counts']
    check(stats['examined']==c['flats'] and stats['unassigned']==c['remainingFlats'] and stats['named']+stats['unlabelled']==stats['unassigned'],'Lost fields')
    check(sum(stats[k] for k in ('candidate agreement','candidate only','candidate conflict'))==c['candidateFields'],'Lost candidates')
    check(sum(stats[k] for k in ('schema agreement','schema only','schema conflict'))==c['assignedFlats'],'Lost schema fields')
    check(stats['sparseAgree']+stats['sparseDisagree']+stats['sparseAbsent']==len(proposals),'Lost sparse case')
    result=dict(sha=info['sha'],counts=dict(stats),samples=dict(samples),byState={k:dict(v.most_common()) for k,v in buckets.items()},
                summary=f"The flat dictionary supplies spellings for {stats['named']:,} of {stats['unassigned']:,} formerly unassigned fields.",
                findings=[dict(title='Record ownership',detail=f"{stats['record prefix']:,} have the exact prefix of an existing named record. {stats['no record']:,} have no matching record in this cache. Those names remain available for flat lookup."),
                    dict(title='Competing spellings',detail=f"{stats['candidate agreement']:,} provisional names match the glossary. {stats['candidate conflict']:,} conflict with another spelling and are withheld from confirmed ownership. {stats['candidate only']:,} lack glossary support."),
                    dict(title='Sparse field checks',detail=f"Of {len(proposals):,} separate proposals, {stats['sparseAgree']} agree, {stats['sparseDisagree']} differ and {stats['sparseAbsent']} lack a spelling. The typed flat value stays available in every case.")])
    out.execute('insert into source values(?,?,?,?,?,?)',(s,cat,edition,info['sha'],info['script'],compact(result)))
    print(cat,edition,stats,flush=True)
    return result

def build():
    sparse=json.loads((ROOT/'planning/p4-sparse.json').read_bytes())
    stage=DB.with_suffix('.'+uuid4().hex+'.tmp')
    with closing(open_readonly(DICT)) as lit,closing(open_readonly(TARGET)) as rec,closing(open_readonly(DEST/'p4-scripts.sqlite')) as sc,closing(sqlite3.connect(stage)) as out:
        pins=dict(rec.execute('select * from metadata'))
        glossary=dict(lit.execute('select * from metadata'))
        scripts=dict(sc.execute('select * from metadata'))
        check(scripts['generation']==sparse['generation']==pins['generation'],'Mixed scans')
        report=dict(version='p4-fields-1',generation=pins['generation'],glossary=glossary,catalogs={})
        labels={k:(name,pos) for k,name,pos in lit.execute('select k,name,at from label where space=1')}
        check(len(labels)==json.loads(glossary['counts'])[1],'Ambiguous glossary input')
        out.executescript('pragma journal_mode=off;pragma synchronous=off;pragma cache_size=-240000;'+DDL)
        out.executemany('insert into metadata values(?,?)',dict(pins,glossary=glossary['raw']).items())
        for cat,root in ROOTS.items():
            check(current(HOME,cat).stem==cat+'-'+pins[cat] and pins[cat]==scripts[cat]==sparse['catalogs'][cat]['snapshot'],'Stale build')
            out.executemany('insert into scriptUse values(?,?,?,?,?)',((cat,int(k),src,at,name) for k,src,at,name in sc.execute(
                "select key,src,at,name from literal where cat=? and kind='tweak'",(cat,))))
            ed={}
            for info in rec.execute('select * from source where cat=? order by s',(cat,)):
                edition=info['edition']
                data=(root/'r6/cache'/info['file']).read_bytes()
                extra=sparse['catalogs'][cat]['editions'][edition]
                check(sha256(data).hexdigest()==info['sha']==extra['sha'] and scripts[cat+'Sha256']==info['script'],'Changed cache')
                ed[edition]=analyze(out,rec,lit,cat,edition,info,labels,data,extra)
                out.commit()
            report['catalogs'][cat]=dict(snapshot=pins[cat],editions=ed)
        check(out.execute('pragma quick_check').fetchone()[0]=='ok','Bad audit')
    stage.replace(DB)
    tmp=REPORT.with_suffix('.stage.json')
    tmp.write_text(json.dumps(report,indent=2)+'\n','utf8')
    tmp.replace(REPORT)

if __name__=='__main__':
    with exclusive(DEST,'p4-fields'):build()
