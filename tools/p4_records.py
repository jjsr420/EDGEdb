"""Reconcile all TweakDB directories, both named and unmatched, against stock archives."""
from collections import defaultdict,Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import struct
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.selection_equipment import ROOTS, DB, DEST, SCHEMA, names, extend, compact, pools
from tools.p4_labels import OUT
from edgedb.storage import HOME, current, open_readonly, exclusive
from edgedb.query import lookup_name

TARGET=DEST/'p4-records.sqlite'
REPORT=ROOT/'planning/p4-records.json'
DDL="""
create table metadata(key text primary key,value text);
create table source(s integer primary key,cat,edition,file,sha,script,summary, unique(cat,edition));
create table owner(s,k,kind,name,at,n,extra, primary key(s,k)) without rowid;
create table directory(s,k,src,field,at,g,i,method, primary key(s,k)) without rowid;
create table supplement(s,src,field,idx,dst,k);
create table membership(s,k,name,at,idx,dst);
create table marker(s,k,at,v);
create table asset(s,k,idx,dst);
create table provider(s,dst,name,n,primary key(s,dst)) without rowid;
create table evidence(s,kind,field,pool,hits,literalAt,primary key(s,kind,field,pool)) without rowid;
"""
INDEXES="""
create index owners on owner(s,kind,name);
create index byname on owner(s,name collate nocase);
create index byowner on directory(s,src) where method=1;
create index loose on directory(s,field,k) where src is null;
create index bydst on supplement(s,dst);
create index bymember on membership(s,dst);
create index byquery on membership(s,k,idx);
create index bymarker on marker(s,k);
create index reverseasset on asset(s,dst);
create index byasset on asset(s,k);
"""
def check(ok,message):
    if not ok:raise ValueError(message)

def candidates(rows,unbound,columns,literals):
    """Keep only unambiguous, type-consistent suffixes independently repeated in this cache."""
    groups=defaultdict(list)
    maybe=defaultdict(list)
    for k,kind in rows:
        groups[kind].append(k)
    for kind,keys in groups.items():
        if len(keys)<2:continue
        terms=set(literals)
        terms.update(('.'+x).encode() for x in columns.get(kind,{}))
        for suffix in terms:
            hits=defaultdict(list)
            for key in keys:
                flat=extend(key,suffix)
                if flat in unbound:hits[unbound[flat][0]].append((flat,key))
            for pool,values in hits.items():
                if len(values)<2:continue
                for flat,key in values:
                    maybe[flat].append((key,kind,suffix[1:].decode(),pool,literals.get(suffix)))
    labels={f:v[0] for f,v in maybe.items() if len(v)==1}
    counts=Counter(x[1:] for x in labels.values())
    return {f:v for f,v in labels.items() if counts[v[1:]]>=2},sum(len(v)>1 for v in maybe.values())

def targets(value):
    if isinstance(value,list):return enumerate(value)
    return [(None,value)]

def build(db,src,stock,info,labels,mapdata,raw,script):
    s,cat,edition,file,sha,counts=info
    counts=Counter(json.loads(counts))
    data=script[116:116+struct.unpack_from('<I',script,36)[0]]
    literal={}
    for m in re.finditer(rb'(?<=\0)\.[A-Za-z_][0-9A-Za-z_]*(?=\0)',data):
        literal.setdefault(m.group(),116+m.start())
    unbound={k:(g,i,at) for k,g,i,at in src.execute('select k,g,i,at from unbound where s=?',(s,))}
    records=dict(src.execute('select k,kind from definition where s=?',(s,)))
    found,counts['conflictingCandidates']=candidates(records.items(),unbound,mapdata['columns'],literal)
    evidence=Counter(x[1:] for x in found.values())
    db.executemany('insert into evidence values(?,?,?,?,?,?)',((s,kind,field,g,n,at) for (kind,field,g,at),n in sorted(evidence.items())))
    counts.update(candidateFields=len(found),remainingFlats=len(unbound)-len(found),classes=len(set(records.values())))
    print(cat,edition,counts['candidateFields'],'additional fields',flush=True)
    fields={}
    more=Counter(v[0] for v in found.values())
    people=[]
    types=Counter()
    for k,kind,name,at,ch,blob in src.execute('select k,kind,name,at,classHash,fields from definition where s=?',(s,)):
        check(struct.unpack_from('<QI',raw,at)==(k,ch),'Record mismatched')
        contents=json.loads(blob)
        people.append((s,k,kind,name,at,len(contents),more[k]))
        types[kind]+=1
        for f,key,pos,g,i in contents:
            fields[key]=(k,f,pos,g,i,0)
    check(len(fields)==counts['assignedFlats'],'Repeated key')
    for key,(g,i,at) in unbound.items():
        owner,field=(found[key][0],found[key][2]) if key in found else (None,labels.get(key))
        fields[key]=(owner,field,at,g,i,1 if owner else 2)
    check(len(fields)==counts['flats'],'Flat directory mismatch')
    db.executemany('insert into owner values(?,?,?,?,?,?,?)',people)
    db.executemany('insert into directory values(?,?,?,?,?,?,?,?)',((s,k,*fields[k]) for k in sorted(fields)))
    type_counts={}
    assets=[]
    extra=[]
    for g,(kind,declared,items,begin,stop) in enumerate(pools(raw)):
        ct=Counter(flats=(stop-begin)//12,storedValues=len(items))
        for j,(key,slot) in enumerate(struct.iter_unpack('<QI',memoryview(raw)[begin:stop])):
            owner,field,pos,pool,i,method=fields[key]
            check((j*12+begin,g,slot)==(pos,pool,i) and i<len(items),'Bad flat slot')
            if kind.endswith('CResource') or kind.endswith('TweakDBID'):
                for idx,dst in targets(items[i][2]):
                    if int(dst)==0:
                        ct['emptyIDs']+=1
                    elif kind.endswith('CResource'):
                        assets.append((s,key,idx,'depot:'+dst))
                        ct['references']+=1
                    else:
                        if method!=0:extra.append((s,owner,field,idx,int(dst),key))
                        ct['references']+=1
                        if int(dst) not in records:ct['missingRecords']+=1
        type_counts[kind]=dict(ct)
    check(counts['references']+len(extra)==sum(t.get('references',0) for k,t in type_counts.items() if k.endswith('TweakDBID')),'Reference accounting')
    counts['allRecordLinks']=counts['references']+len(extra)
    counts['missingRecordLinks']=sum(t.get('missingRecords',0) for t in type_counts.values())
    db.executemany('insert into supplement values(?,?,?,?,?,?)',extra)
    db.executemany('insert into asset values(?,?,?,?)',assets)
    hist=Counter(v[3] for v in assets)
    examples={}
    for dst,n in sorted(hist.items(),key=lambda v:(-v[1],v[0])):
        providers=stock.execute('select count(*) from providers where k=?',(dst,)).fetchone()[0]
        name=lookup_name(stock,dst)
        db.execute('insert into provider values(?,?,?,?)',(s,dst,name,providers))
        outcome='missing' if not providers else 'multiple' if providers>1 else 'single'
        counts[outcome+'ResourceLinks']+=n
        if outcome not in examples and name:
            key=next(a for a in assets if a[3]==dst)[1]
            examples[outcome]=dict(key=dst,name=name,uses=n,providers=providers,flat=str(key),record=str(fields[key][0] or ''),field=fields[key][1])
    counts.update(resourceLinks=len(assets),resourceKeys=len(hist),withCandidateFields=len(more),
                  recordsWithoutFields=sum(not (row[5] or row[6]) for row in people),
                  namedStandalone=sum(key not in found and bool(labels.get(key)) for key in unbound))
    del fields
    for key,at,ids in src.execute('select k,at,targets from query where s=?',(s,)):
        members=json.loads(ids)
        db.executemany('insert into membership values(?,?,?,?,?,?)',((s,key,labels.get(key),at+12+8*idx,idx,dst) for idx,dst in enumerate(members)))
        if not members:db.execute('insert into membership values(?,?,?,?,null,null)',(s,key,labels.get(key),at))
    db.executemany('insert into marker values(?,?,?,?)',src.execute('select * from tag where s=?',(s,)))
    summary=dict(sha=sha,script=sha256(script).hexdigest(),file=file,counts=dict(counts),types=type_counts,
                 classes=dict(types.most_common()),examples=examples,
                 candidates=[dict(kind=kind,field=f,pool=g,hits=n,literalAt=at) for (kind,f,g,at),n in evidence.most_common()])
    db.execute('insert into source values(?,?,?,?,?,?,?)',(s,cat,edition,file,sha,summary['script'],compact(summary)))
    print(cat,edition,len(assets),'resource references',counts['missingResourceLinks'],'without provider',flush=True)
    return summary

def main():
    mapdata=json.loads(OUT.read_bytes())
    labels=names()
    stage=TARGET.with_suffix('.'+uuid4().hex+'.tmp')
    with exclusive(DEST,'p4-records'),closing(open_readonly(DB)) as src,closing(sqlite3.connect(stage)) as db:
        pins=dict(src.execute('select * from metadata'))
        check(pins==mapdata['pins'] and pins['schema']==sha256(SCHEMA.read_bytes()).hexdigest(),'Mismatched input')
        db.executescript('pragma journal_mode=off;pragma synchronous=off;pragma cache_size=-180000;'+DDL)
        db.executemany('insert into metadata values(?,?)',pins.items())
        report=dict(version='records-1',generation=pins['generation'],schema=pins['schema'],catalogs={})
        for cat,root in ROOTS.items():
            path=current(HOME,cat)
            check(path.stem==cat+'-'+pins[cat],'Snapshot changed')
            script=(root/'r6/cache/final.redscripts').read_bytes()
            check(sha256(script).hexdigest()==mapdata['scripts'][cat],'Script mismatch')
            with closing(open_readonly(path)) as stock:
                editions={}
                for info in src.execute('select * from source where cat=? order by s',(cat,)):
                    raw=(root/'r6/cache'/info['file']).read_bytes()
                    check(sha256(raw).hexdigest()==info['sha']==mapdata['sources'][str(info['s'])],'Cache mismatch')
                    editions[info['edition']]=build(db,src,stock,info,labels,mapdata,raw,script)
                    db.commit()
                report['catalogs'][cat]=dict(snapshot=pins[cat],editions=editions)
        db.executescript(INDEXES)
        db.execute('analyze')
        db.commit()
        check(db.execute('pragma quick_check').fetchone()[0]=='ok','Stage corrupt')
    stage.replace(TARGET)
    target=REPORT.with_suffix('.tmp')
    target.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8',newline='\n')
    target.replace(REPORT)
    print('Reconciled all records, field offsets, typed links and query members in four caches.')

if __name__=='__main__':main()
