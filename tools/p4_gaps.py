"""Revisit every missing record and typed depot link in both stock gameplay caches."""
from collections import Counter,defaultdict
from contextlib import ExitStack,closing
from hashlib import sha256
from pathlib import Path
import json,re,sys,zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_records import TARGET,DEST,DB,ROOTS,open_readonly,current,HOME,check,extend
from tools.p4_fields import DICT,DB as AUDIT
from tools.p4_labels import labels
from tools.selection_equipment import twid
from edgedb.names import depot_id

REPORT=ROOT/'planning/p4-gaps.json'

def tails(vocab):
    terms=defaultdict(list)
    for w in sorted(vocab):
        token=b'.'+w
        terms[len(token),zlib.crc32(token)^zlib.crc32(bytes(len(token)))].append(token)
    return terms

def spellings(k,owners,terms):
    # Group only observed strings by length and CRC contribution. Recompute the
    # full ID of every emitted spelling. No generated spelling is authoritative.
    for key,name in owners.items():
        n=(k>>32)-(key>>32)
        if n<2:continue
        for suffix in terms.get((n,(k&0xffffffff)^zlib.crc32(bytes(n),key&0xffffffff)),()):
            if extend(key,suffix)==k:
                full=name+suffix.decode()
                check(twid(full)==k,'Suffix join mismatch')
                yield full

def shapes(label):
    parent=label.rpartition('.')[0]
    stem=parent.rsplit('.',1)[-1].lower()
    parts=stem.split('_')
    tokens={stem,re.sub(r'^([a-z]+\d+)_',r'\1__',stem),stem.replace('_animated',''),stem.replace('_test','')}
    if len(parts)>1:
        tokens.add(parts[0]+'__'+'_'.join(parts[1:]))
        tokens.add('_'.join(parts[1:]))
    if '_weakspot_' in stem:
        who,_,part=stem.partition('_weakspot_')
        tokens.update(['weakspot_'+who+'_'+part,'weakspot_'+part,who+'_'+part])
    if stem.endswith('_weakspot'):tokens.add('weakspot_'+stem[:-9])
    return tokens

def depot_matches(rec,lit):
    paths=defaultdict(set)
    missing=defaultdict(set)
    for k,present,name in rec.execute("""select distinct a.k,p.n,p.name from asset a join provider p using(s,dst)"""):
        row=lit.execute('select name from label where space=1 and k=?',(k,)).fetchone()
        if not row:continue
        key=row[0].rsplit('.',1)[-1]
        if name and present and '\\' in name and '.' in name:
            paths[key].add((name.rsplit('\\',1)[0],name.rsplit('.',1)[-1]))
        elif not present:
            missing[key].add(row[0])
    absent={dst for dst, in rec.execute('select distinct dst from provider where n=0')}
    candidates=defaultdict(set)
    for field,keys in missing.items():
        for key in keys:
            for directory,ext in sorted(paths[field]):
                for basename in shapes(key):
                    name=directory+'\\'+basename+'.'+ext
                    target='depot:'+depot_id(name)
                    if target in absent:candidates[target].add(name)
    return candidates

def field_info(a,rec,s,k,idx,src=None,field=None):
    src0,f,at,g,i,method=rec.execute('select src,field,at,g,i,method from directory where s=? and k=?',(s,k)).fetchone()
    check(src is None or (src0,f)==(src,field),'Reference owner mismatch')
    alt=a.execute('select state,label,prefix,owner from audit where s=? and k=?',(s,k)).fetchone()
    owner=rec.execute('select name,kind from owner where s=? and k=?',(s,src0)).fetchone() if src0 else None
    label=owner[0]+'.'+f if owner and owner[0] else alt[1] if alt else None
    return dict(flat=str(k),at=at,pool=g,entry=i,index=idx,id=str(src0) if src0 else None,label=label,field=f,
                ownerKind=owner[1] if owner else None,state=alt[0] if alt else 'schema agreement',
                alternate=alt[1] if alt and alt[1]!=label else None)

def leftovers(s,a,rec,src,lit,terms):
    owners=dict(lit.execute('select k,name from label where space=0'))
    owners.update(a.execute("select owner,prefix from audit where s=? and state='no record'",(s,)))
    answer=[]
    for k,g,i,at in a.execute("select k,g,i,at from audit where s=? and state='unlabelled' order by k",(s,)):
        candidates=[]
        for name in spellings(k,owners,terms):
            parent,_,suffix=name.rpartition('.')
            sibling=a.execute("select count(*) from audit where s=? and owner=? and prefix=?",(s,twid(parent),parent)).fetchone()[0]
            candidates.append(dict(name=name,owner=str(twid(parent)),suffix=suffix,siblingFlats=sibling))
        pool=src.execute('select kind from pool where s=? and g=?',(s,g)).fetchone()[0]
        valueAt,value=src.execute('select at,v from datum where s=? and g=? and i=?',(s,g,i)).fetchone()
        answer.append(dict(flat=str(k),at=at,pool=pool,index=i,value=json.loads(value),valueAt=valueAt,candidates=candidates))
    return answer

def analyze(cat,info,rec,a,src,lit,sc,stocks,candidates,terms):
    s=info['s']
    expected=json.loads(info['summary'])['counts']
    other=rec.execute("select s from source where cat=? and edition!=?",(cat,info['edition'])).fetchone()[0]
    active=set(k for k, in rec.execute('select k from owner where s=?',(s,)))
    uses=defaultdict(list)
    for owner,f,i,dst in src.execute('select src,field,idx,dst from reference where s=?',(s,)):
        if dst not in active:
            uses[dst].append(field_info(a,rec,s,extend(owner,('.'+f).encode()),i,owner,f))
    for k,i,dst in rec.execute('select k,idx,dst from supplement where s=?',(s,)):
        if dst not in active:uses[dst].append(field_info(a,rec,s,k,i))
    records=[]
    counts=Counter()
    for target,refs in sorted(uses.items()):
        row=lit.execute('select name from label where space=0 and k=?',(target,)).fetchone()
        name=row[0] if row else None
        otherRow=rec.execute('select name,kind,at from owner where s=? and k=?',(other,target)).fetchone()
        subset=a.execute("""select prefix,count(*) n from audit where s=? and owner=? and state='no record'
                            group by prefix order by n desc,prefix""",(s,target)).fetchall()
        flats=sum(n for prefix,n in subset if name and prefix==name)
        counts['missingRecordLinks']+=len(refs)
        counts['otherCache']+=len(refs) if otherRow else 0
        counts['withFieldSet']+=len(refs) if flats else 0
        counts['relatedFields']+=flats
        counts['missingIDs']+=1
        counts['otherIDs']+=int(bool(otherRow))
        query=rec.execute('select count(*) from membership where s=? and k=?',(s,target)).fetchone()[0]
        literals=[dict(x) for x in a.execute('select src,at,name from scriptUse where cat=? and k=?',(cat,target))]
        records.append(dict(id=str(target),name=name,fields=flats,otherEdition=dict(otherRow) if otherRow else None,
                           scriptUses=literals,queryMembers=query,uses=refs,count=len(refs)))
    assets=[]
    for dst,name in rec.execute('select dst,name from provider where s=? and n=0 order by dst',(s,)):
        refs=[field_info(a,rec,s,k,i) for k,i in rec.execute('select k,idx from asset where s=? and dst=? order by k,idx',(s,dst))]
        headers=[dict(v) for v in stocks[cat].execute("select src,sid,ordinal,pos from edges where dst=? order by sid,ordinal,pos",(dst,))]
        copies={c:stock.execute("select count(*) from providers where k=?",(dst,)).fetchone()[0] for c,stock in stocks.items()}
        direct=[dict(x) for x in sc.execute("select src,at,name from literal where cat=? and kind='resource' and key=?",(cat,dst[6:]))]
        choices=sorted(candidates[dst]-{name})
        check(all('depot:'+depot_id(p)==dst for p in choices),'Depot mismatch')
        assets.append(dict(key=dst,name=name,proposals=choices,providers=copies,headerUses=headers,scriptUses=direct,uses=refs,count=len(refs)))
        counts['resourceIDs']+=1
        counts['resourceUses']+=len(refs)
        counts['resourceKeysWithOwner']+=int(any(t['id'] for t in refs))
        counts['resourceNamed']+=int(bool(name))
        counts['resourceProposed']+=int(bool(choices))
        counts['sourceLabels']+=sum(bool(t['label']) for t in refs)
        counts['headerUses']+=len(headers)
        counts['literalUses']+=len(direct)
        counts['otherProviders']+=int(any(copies.values()))
    tail=leftovers(s,a,rec,src,lit,terms)
    counts.update(remaining=len(tail),withSpelling=sum(bool(v['candidates']) for v in tail),
                  competing=sum(len(v['candidates'])>1 for v in tail))
    check(counts['missingRecordLinks']==expected['missingRecordLinks'] and counts['resourceUses']==expected['missingResourceLinks'],'Missing consumer')
    c=counts
    records.sort(key=lambda x:(-x['count'],x['id']))
    assets.sort(key=lambda x:(-bool(x['proposals']),-x['count'],x['key']))
    print(cat,info['edition'],c,flush=True)
    return dict(sha=info['sha'],counts=c,records=records,assets=assets,tail=tail,
        summary=f"{c['withFieldSet']:,} of {c['missingRecordLinks']:,} links without a record row lead to a name with stored fields in this cache.",
        findings=[dict(title='Fields without a record row',detail=f"{c['missingIDs']} IDs have {c['relatedFields']:,} matching fields in total. {c['otherIDs']} IDs have a record in the other gameplay cache of this build. The browser keeps those editions separate."),
            dict(title='Missing resources',detail=f"{c['resourceUses']} uses refer to {c['resourceIDs']} archive IDs. {c['resourceNamed']} already have a path. Another {c['resourceProposed']} have candidate paths from sibling names that reproduce the exact depot ID. These are missing files."),
            dict(title='Beyond the dictionary',detail=f"{c['withSpelling']} of {c['remaining']} remaining flat IDs have a possible spelling from observed names. {c['competing']} have competing spellings. None was promoted.")])

def main():
    with ExitStack() as stack:
        def read(p):return stack.enter_context(closing(open_readonly(p)))
        rec,a,src,lit,sc=[read(p) for p in (TARGET,AUDIT,DB,DICT,DEST/'p4-scripts.sqlite')]
        pins=dict(a.execute('select * from metadata'))
        check(pins['glossary']==dict(lit.execute('select * from metadata'))['raw'],'Wrong glossary')
        stocks={cat:read(current(HOME,cat)) for cat in ROOTS}
        for d in (rec,src,sc):
            meta=dict(d.execute('select * from metadata'))
            check(all(meta[k]==pins[k] for k in ['generation',*ROOTS]),'Mixed inputs')
        words=set(s.encode() for s, in a.execute('select distinct suffix from audit where suffix is not null'))
        for cat,root in ROOTS.items():
            script=(root/'r6/cache/final.redscripts').read_bytes()
            check(dict(sc.execute('select * from metadata'))[cat+'Sha256']==sha256(script).hexdigest(),'Stale scripts')
            words.update(labels(script))
        terms=tails(words)
        candidates=depot_matches(rec,lit)
        result=dict(version='p4-gaps-1',generation=pins['generation'],catalogs={})
        for cat in ROOTS:
            editions={}
            for info in rec.execute('select * from source where cat=? order by s',(cat,)):
                editions[info['edition']]=analyze(cat,info,rec,a,src,lit,sc,stocks,candidates,terms)
            result['catalogs'][cat]=dict(snapshot=pins[cat],editions=editions)
        stage=REPORT.with_suffix('.stage.json')
        stage.write_text(json.dumps(result,indent=2)+'\n','utf8')
        stage.replace(REPORT)
if __name__=='__main__':main()
