"""Reconcile conflicting flat keys and every dangling TweakDB ID without splicing editions."""
from collections import Counter,defaultdict
from contextlib import closing,ExitStack
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import struct
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.selection_equipment import twid,extend,compact,ROOTS,DB,DEST
from tools.p4_records import TARGET,check
from edgedb.storage import open_readonly,exclusive

REPORT=ROOT/'planning/p4-resolution.json'
STORE=DEST/'p4-resolution.sqlite'

def rank(fields,profiles,peers):
    """Most shared typed fields, then fewest differences. Retain ties and sibling counts."""
    hits=[]
    for cls,shape in profiles.items():
        shared=len(shape & fields)
        if shared:hits.append((shared,-len(shape ^ fields),cls))
    if not hits:return []
    best=max(v[:2] for v in hits)
    return [dict(kind=cls,shared=n,possible=len(profiles[cls]),peerLinks=peers[cls])
            for n,_,cls in sorted(hits) if (n,_)==best]

def compare(left,right):
    return dict(equal=sum(k in right and v==right[k] for k,v in left.items()),
                different=sorted(k for k in left.keys()&right.keys() if left[k]!=right[k]),
                onlyLeft=sorted(left.keys()-right.keys()),onlyRight=sorted(right.keys()-left.keys()))

def census(s,info,rec,db,a,gaps,out,raw):
    other=rec.execute('select s from source where cat=? and edition!=?',(info['cat'],info['edition'])).fetchone()[0]
    owners={k:(kind,name) for k,kind,name in rec.execute('select k,kind,name from owner where s=?',(s,))}
    groups=Counter(kind for kind,name in owners.values())
    types={(sid,g):name for sid,g,name in db.execute('select s,g,kind from pool')}
    uses=Counter()
    profiles=defaultdict(set)
    loose=defaultdict(dict)
    associated=defaultdict(dict)
    issues=[]
    counts=Counter()
    def put(category,key,title,status,detail):
        out.execute('insert into ledger values(?,?,?,?,?,?)',(s,category,str(key),title,status,compact(detail)))
    from functools import lru_cache
    @lru_cache(maxsize=131072)
    def value(sid,g,i):
        at,v=db.execute('select at,v from datum where s=? and g=? and i=?',(sid,g,i)).fetchone()
        return at,(types[sid,g],v)
    for key,src,f,g,m in rec.execute('select k,src,field,g,method from directory where s=?',(s,)):
        counts['flats']+=1
        if src is None:continue
        cls=owners[src][0]
        profiles[cls].add((f,g))
        uses[cls,f,g,m]+=1
    # Every known alternate name is tested against the same full key, including length.
    for x in a.execute("select * from audit where s=? and state in ('schema conflict','candidate conflict','record prefix','no record','unlabelled') order by k",(s,)):
        k,owner,f,at,g,i=x['k'],x['owner'],x['suffix'],x['at'],x['g'],x['i']
        check(struct.unpack_from('<QI',raw,at)==(k,i),'Invalid directory position')
        if x['state']=='unlabelled':continue
        check(twid(x['label'])==k,'Glossary ID drift')
        if x['state']=='no record':
            if owner:loose[owner][f]=(k,at,g,i,x['prefix'],False)
            continue
        active=owners.get(owner)
        cls=active[0] if active else None
        altSupport=uses[cls,f,g,0]+uses[cls,f,g,1]
        common=dict(flat=str(k),label=x['label'],at=at,pool=types[s,g],entry=i,dictionaryAt=x['dictionaryAt'],
                    prefixClass=cls,prefixId=str(owner) if owner else None,alternateClassUses=altSupport,
                    prefixPopulation=groups[cls],literalUses=x['uses'])
        if x['state']=='record prefix':
            associated[owner][f]=(g,i)
            counts['prefixes']+=1
            counts['prefixSupport']+=int(bool(altSupport))
            put('prefix',k,x['label'],'class supported' if altSupport else 'prefix only',common)
            continue
        src,field,method=x['src'],x['field'],x['method']
        kind,name=owners[src]
        check(extend(src,('.'+field).encode())==k,'Proposed spelling fails key test')
        proposed=name+'.'+field if name else None
        check(not proposed or twid(proposed)==k,'Source key changed')
        row=dict(**common,proposed=proposed,owner=str(src),kind=kind,field=field,
                 evidence='schema' if method==0 else 'candidate',sameClassUses=uses[kind,field,g,method]-1)
        counts['conflicts']+=1
        counts['bothNamed']+=int(bool(proposed))
        counts['prefixLive']+=int(bool(cls))
        counts['twoClasses']+=int(bool(altSupport))
        counts['repeated']+=int(row['sameClassUses']>0)
        counts['candidateConflicts']+=method
        if len(issues)<4:issues.append(row)
        put('collision',k,(proposed or str(src)+'.'+field)+' / '+x['label'],x['state'],row)
    for t in gaps['tail']:
        if len(t['candidates'])!=1:continue
        c=t['candidates'][0]
        key=int(t['flat'])
        if int(c['owner']) in owners:continue
        at,g,i=rec.execute('select at,g,i from directory where s=? and k=?',(s,key)).fetchone()
        check(twid(c['name'])==key,'Tail mismatch')
        loose[int(c['owner'])][c['suffix']]=(key,at,g,i,c['name'].rpartition('.')[0],True)
    # A peer is a resolved reference on a declared field of the same source class.
    contexts={(u['ownerKind'],u['field']) for x in gaps['records'] for u in x['uses'] if u['ownerKind']}
    siblings=defaultdict(Counter)
    by_field=defaultdict(Counter)
    standalone={t['label'].rpartition('.')[2] for v in gaps['records'] for t in v['uses'] if not t['ownerKind'] and t['label']}
    missing=Counter()
    for src,f,dst in db.execute('select src,field,dst from reference where s=?',(s,)):
        ctx=(owners[src][0],f)
        if dst not in owners:missing[dst]+=1
        else:
            if ctx in contexts:siblings[ctx][owners[dst][0]]+=1
            if f in standalone:by_field[f][owners[dst][0]]+=1
    for dst, in rec.execute('select dst from supplement where s=?',(s,)):
        if dst not in owners:missing[dst]+=1
    check(missing==Counter({int(x['id']):x['count'] for x in gaps['records']}),'Missing links changed')
    extra=defaultdict(dict)
    for src,f,g,i in rec.execute('select src,field,g,i from directory indexed by byowner where s=? and method=1',(s,)):
        extra[src][f]=(g,i)
    rows=[]
    for ref in gaps['records']:
        k=int(ref['id'])
        name=ref['name']
        check(name and twid(name)==k and k not in owners,'Unexpected record')
        fields={}
        data=[]
        for f,(key,at,g,i,prefix,proposed) in sorted(loose[k].items()):
            if prefix!=name:continue
            pos,v=value(s,g,i)
            fields[f]=v
            data.append(dict(field=f,key=str(key),at=at,type=v[0],valueAt=pos,proposed=proposed,entry=i))
        check(sum(not v['proposed'] for v in data)==ref['fields'],'Field group mismatch')
        seen=set()
        peers=Counter()
        evidence=[]
        for u in ref['uses']:
            ctx=(u['ownerKind'],u['field'])
            if ctx[0] and ctx not in seen:
                peers.update(siblings[ctx])
                evidence.append(dict(kind=ctx[0],field=ctx[1],classes=dict(sorted(siblings[ctx].items()))))
                seen.add(ctx)
        shape={(f,g) for f,(_,_,g,_,prefix,_) in loose[k].items() if prefix==name}
        ranks=rank(shape,profiles,peers)
        details=dict(uses=ref['uses'],fields=data,peers=evidence,classes=ranks,otherEdition=ref['otherEdition'])
        row=dict(id=ref['id'],name=name,uses=ref['count'],fields=len(data),proposals=len(data)-ref['fields'],
                 state='edition' if ref['otherEdition'] else 'absent',classes=[x['kind'] for x in ranks],
                 shared=ranks[0]['shared'] if ranks else 0,peerLinks=sum(x['peerLinks'] for x in ranks))
        field_votes=Counter()
        for f in sorted({u['label'].rpartition('.')[2] for u in ref['uses'] if u['label'] and not u['ownerKind']}):
            field_votes.update(by_field[f])
            evidence.append(dict(kind=None,field=f,classes=dict(sorted(by_field[f].items()))))
        row['suffixClasses']=[cls for cls in row['classes'] if field_votes[cls]]
        counts['singleWithSuffix']+=int(not ref['otherEdition'] and (len(ranks)==1 or len(row['suffixClasses'])==1))
        if ref['otherEdition']:
            cls=ref['otherEdition']['kind']
            otherName,blob=db.execute('select name,fields from definition where s=? and k=?',(other,k)).fetchone()
            check(otherName==name,'Alternate definition name')
            alt={}
            for f,key,at,g,i in json.loads(blob):
                alt[f]=value(other,g,i)[1]
            for f,g,i in rec.execute('select field,g,i from directory where s=? and src=? and method=1',(other,k)):
                alt[f]=value(other,g,i)[1]
            result=compare(fields,alt)
            details['comparison']=result
            for f,g,i in a.execute("select suffix,g,i from audit where s=? and owner=? and state='record prefix'",(other,k)):
                alt[f]=value(other,g,i)[1]
            extended=compare(fields,alt)
            details['withPrefix']=extended
            row['withPrefixEqual']=extended['equal']
            counts['withPrefixIdentical']+=int(not any(list(extended.values())[1:]))
            row.update(otherClass=cls,equal=result['equal'],differences=sum(len(v) for v in list(result.values())[1:]))
            counts['edition']+=1
            counts['editionFields']+=len(fields)
            counts['editionEqual']+=result['equal']
            counts['editionIdentical']+=int(row['differences']==0)
            counts['editionClass']+=int(cls in row['classes'])
        else:
            # Compare every actual record in all tied classes. A similar value never creates a definition.
            options=[]
            for cls in row['classes']:
                for ident,title,blob in db.execute('select k,name,fields from definition where s=? and kind=?',(s,cls)):
                    group={f:(g,i) for f,key,at,g,i in json.loads(blob)}
                    group.update(extra[ident])
                    # Same pool entry is sufficient, but distinct entries can encode the same value.
                    alt={f:fields[f] if f in fields and loose[k][f][2:4]==pair else value(s,*pair)[1] for f,pair in group.items()}
                    result=compare(fields,alt)
                    options.append((result['equal'],-sum(len(v) for v in list(result.values())[1:]),ident,title,result))
            if options:
                best=max(x[:2] for x in options)
                ties=[dict(id=str(ident),name=title) for a,b,ident,title,r in options if (a,b)==best]
                winner=next(x for x in options if x[:2]==best)
                details.update(nearest=ties,comparison=winner[-1])
                additional=associated[winner[2]]
                details['prefixOnly']=[dict(field=f,equal=value(s,*pair)[1]==fields.get(f),key=str(extend(winner[2],('.'+f).encode()))) for f,pair in sorted(additional.items())]
                row['prefixEqual']=sum(t['equal'] for t in details['prefixOnly'])
                row.update(equal=best[0],differences=-best[1],peers=len(options),ties=len(ties),nearest=ties[0])
                counts['fullTwin']+=int(best[1]==0)
            counts['common']+=1
            counts['commonFields']+=len(fields)
            counts['commonRanked']+=int(bool(ranks))
            counts['commonUniqueClass']+=int(len(ranks)==1)
            counts['commonCorroborated']+=int(bool(row['peerLinks']))
        rows.append(row)
        put('target',k,name,row['state'],dict(**row,proof=details))
    counts.update(ids=len(missing),links=sum(missing.values()),records=len(owners))
    rows.sort(key=lambda x:(x['state']!='absent',-x['uses'],x['id']))
    c=counts
    print(info['cat'],info['edition'],c,flush=True)
    return dict(sha=info['sha'],counts=dict(counts),rows=rows,conflicts=issues,
        summary=f"{c['links']:,} references point to {c['ids']} missing definitions. {c['common']} IDs lack a definition in both editions.",
        findings=[dict(title='Edition comparison',detail=f"{c['edition']} IDs have a definition only in the other edition. {c['editionIdentical']} match all of its compared fields and typed values. Each edition keeps its own record list."),
            dict(title='Shared gaps',detail=f"{c['commonUniqueClass']} of {c['common']} groups have one best class by field name and type. {c['commonCorroborated']} have support from another reference on the same source class and field. {c['fullTwin']} have an exact value match in a compared class."),
            dict(title='Competing spellings',detail=f"{c['conflicts']:,} field IDs admit conflicting evidence. Both names reproduce the ID in {c['bothNamed']:,} cases. {c['twoClasses']} alternate prefixes have an active class using that typed field. These are spelling tests, never permission to replace an ID.")])

def ledger_hash(db):
    h=sha256()
    for r in db.execute("select * from ledger order by s,category,k"):
        h.update((compact(list(r))+'\n').encode())
    return h.hexdigest()

def main():
    stage=STORE.with_suffix('.'+uuid4().hex+'.tmp')
    try:
        with exclusive(DEST,'p4-resolution'),ExitStack() as st:
            rec,db,a=[st.enter_context(closing(open_readonly(p))) for p in (TARGET,DB,DEST/'p4-fields.sqlite')]
            pins=dict(rec.execute('select * from metadata'))
            for conn in (db,a):
                meta=dict(conn.execute('select * from metadata'))
                check(all(meta[k]==pins[k] for k in ('generation',*ROOTS)),'Index mismatch')
            gaps=json.loads((ROOT/'planning/p4-gaps.json').read_bytes())
            result=dict(version='p4-resolution-1',generation=pins['generation'],catalogs={})
            check(pins['generation']==gaps['generation'],'Gaps changed')
            with closing(sqlite3.connect(stage)) as out:
                out.executescript("""create table ledger(s,category,k,title,state,detail,primary key(s,category,k)) without rowid;
                    create table metadata(key text primary key,value text);
                    create table source(s integer primary key,cat,edition,sha,summary,unique(cat,edition));""")
                for cat,root in ROOTS.items():
                    editions={}
                    for info in rec.execute('select * from source where cat=? order by s',(cat,)):
                        edition=info['edition']
                        gap=gaps['catalogs'][cat]['editions'][edition]
                        raw=(root/'r6/cache'/info['file']).read_bytes()
                        check(sha256(raw).hexdigest()==info['sha']==gap['sha'],'Stale cache')
                        item=editions[edition]=census(info['s'],info,rec,db,a,gap,out,raw)
                        out.execute('insert into source values(?,?,?,?,?)',(info['s'],cat,edition,info['sha'],compact(item)))
                    result['catalogs'][cat]=dict(snapshot=pins[cat],editions=editions)
                result['ledgerSha256']=ledger_hash(out)
                out.executemany('insert into metadata values(?,?)',dict(pins,ledgerSha256=result['ledgerSha256']).items())
                out.commit()
            body=json.dumps(result,indent=2)+'\n'
            if '--check' in sys.argv:
                with closing(open_readonly(STORE)) as prior:
                    check(ledger_hash(prior)==result['ledgerSha256']==dict(prior.execute('select * from metadata'))['ledgerSha256'],'Changed resolutions')
                check(REPORT.read_text('utf8')==body,'Changed report')
            else:
                stage.replace(STORE)
                p=REPORT.with_suffix('.stage.json')
                p.write_text(body,encoding='utf8',newline='\n')
                p.replace(REPORT)
    finally:stage.unlink(missing_ok=True)
if __name__=='__main__':main()
