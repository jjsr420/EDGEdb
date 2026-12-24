"""Pair entire stock TweakDB populations by ID, verify bytes, trace schema consumers."""
from collections import Counter,defaultdict,deque
from contextlib import ExitStack,closing
from hashlib import sha256
from pathlib import Path
import argparse,json,sqlite3,struct,sys
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_records import check,ROOTS,DEST,TARGET,DB,HOME,open_readonly,current,exclusive,pools,compact

OUT=DEST/'p4-versions.sqlite'
REPORT=ROOT/'planning/p4-versions.json'
CATS=('stock25','stock251')
VERSION='p4-versions-1'
DDL="""
create table metadata(key text primary key,value text);
create table pair(edition primary key,oldSha,newSha,report);
create table item(edition,k,name,oldClass,newClass,oldAt,newAt,status,fields,oldDepth,newDepth,oldReuse,newReuse,primary key(edition,k)) without rowid;
create index itemState on item(edition,status,name);
create table delta(edition,space,k,name,status,oldOwner,newOwner,before,after,primary key(edition,space,k)) without rowid;
create index oldField on delta(edition,oldOwner);
create index newField on delta(edition,newOwner);
create table route(s,scope,src,dst,field,idx,depth,primary key(s,scope,src)) without rowid;
"""
def ordered(left,right):
    a,b=iter(left),iter(right)
    x,y=next(a,None),next(b,None)
    while x is not None or y is not None:
        if y is None or (x is not None and x[0]<y[0]):
            yield x[0],x,None
            x=next(a,None)
        elif x is None or y[0]<x[0]:
            yield y[0],None,y
            y=next(b,None)
        else:
            yield x[0],x,y
            x,y=next(a,None),next(b,None)

def difference(a,b):
    if a is None:return 'added'
    if b is None:return 'removed'
    if a[0]!=b[0]:return 'type changed'
    if a[1]!=b[1]:return 'value changed'
    return None

def classify(old,new,fields):
    if not old:return 'added'
    if not new:return 'removed'
    if old[3]!=new[3]:return 'class changed'
    if fields:return 'fields changed'
    return 'unchanged'

def shortest(reverse,seeds):
    """A single nearest witness per consumer. Preserve array positions. Break ties by seed and edge order."""
    found={k:(None,None,None,0) for k in sorted(seeds)}
    todo=deque(found)
    while todo:
        dst=todo.popleft()
        for src,f,idx in reverse.get(dst,()):
            if src in found:continue
            found[src]=(dst,f,idx,found[dst][3]+1)
            todo.append(src)
    return found

def read_source(src,rec,cat,edition):
    info=rec.execute('select * from source where cat=? and edition=?',(cat,edition)).fetchone()
    s=info['s']
    raw=(ROOTS[cat]/'r6/cache'/info['file']).read_bytes()
    check(sha256(raw).hexdigest()==info['sha']==src.execute('select sha from source where s=?',(s,)).fetchone()[0],'Source mismatch')
    defs={}
    for k,name,t,at,h in src.execute('select k,name,kind,at,classHash from definition where s=?',(s,)):
        check(struct.unpack_from('<QI',raw,at)==(k,h),'Bad record')
        defs[k]=(name,t,at,h)
    types=[]
    for name,n,vals,start,stop in pools(raw):
        # Compare decoded values. Preserve ordered arrays, unsigned IDs and raw value spans.
        types.append([(name,compact(val),at,size) for at,size,val in vals])
    return s,defs,types,raw,json.loads(info['summary'])['counts'],info['sha']

def archive(stock,keys):
    names=dict(stock.execute('select id,name from sources'))
    results={}
    for key in sorted(keys):
        results[key]=[dict(archive=names[sid],digest=digest,bytes=size,sid=sid,ordinal=ordinal)
                      for sid,ordinal,digest,size in stock.execute('select sid,ordinal,digest,rawSize from providers where k=? order by sid,ordinal',(key,))]
    return results

def archive_identity(rows):
    return sorted((x['archive'],x['digest'],x['bytes']) for x in rows)

def typed_links(v):
    if v is None or not v[0].endswith(('TweakDBID','CResource')):return {}
    vals=json.loads(v[1])
    return {i:('depot:' if v[0].endswith('CResource') else '')+n for i,n in
            (enumerate(vals) if v[0].startswith('array:') else [(None,vals)]) if n!='0'}

def analyze(out,src,rec,stocks,edition):
    files=[read_source(src,rec,c,edition) for c in CATS]
    (s0,old,p0,b0,c0,h0),(s1,new,p1,b1,c1,h1)=files
    totals=Counter(oldRecords=len(old),newRecords=len(new),oldFlats=c0['flats'],newFlats=c1['flats'])
    changed=defaultdict(set)
    evidence=Counter()
    categories=defaultdict(Counter)
    def put(space,key,name,status,before,after,x=None,y=None):
        out.execute('insert into delta values(?,?,?,?,?,?,?,?,?)',(edition,space,str(key),name,status,x,y,compact(before),compact(after)))
        categories[space][status]+=1
    def flat(x,defs,v):
        if x is None:return None
        k,owner,f,at,g,i,m=x
        return dict(owner=str(owner) if owner else None,record=defs[owner][0] if owner else None,field=f,
                    method=('schema','candidate','unassigned')[m],type=v[0],value=json.loads(v[1]),at=at,valueAt=v[2],size=v[3])
    def nameOf(x):
        if x is None:return None
        return (x['record']+'.'+x['field'] if x['record'] and x['field'] else x['field'])
    def listing(s):
        return rec.execute('select k,src,field,at,g,i,method from directory where s=? order by k',(s,))
    audited=struct.Struct('<QI').unpack_from
    for k,x,y in ordered(listing(s0),listing(s1)):
        a=b=None
        if x is not None:
            a=p0[x[4]][x[5]]
            check(audited(b0,x[3])==(k,x[5]),'Old directory mismatch')
        if y is not None:
            b=p1[y[4]][y[5]]
            check(audited(b1,y[3])==(k,y[5]),'New directory mismatch')
        status=difference(a,b)
        if x and y:
            totals['sharedFlats']+=1
            if x[1]!=y[1] or x[2]!=y[2] or x[6]!=y[6]:
                totals['attributionChanges']+=1
                if not status:status='attribution only'
        if not status:continue
        bef,aft=flat(x,old,a),flat(y,new,b)
        put('flat',k,nameOf(aft) or nameOf(bef),status,bef,aft,x[1] if x else None,y[1] if y else None)
        if status=='attribution only':continue
        totals['changedFlats']+=1
        for owner in {r[1] for r in (x,y) if r and r[1]}:changed[owner].add(k)
        if not any(r and r[1] for r in (x,y)):totals['looseChanges']+=1
        evidence['schema' if any(r and r[6]==0 for r in (x,y)) else
                 'candidate' if any(r and r[6]==1 for r in (x,y)) else 'unassigned']+=1
        left,right=typed_links(a),typed_links(b)
        for pos in left.keys()|right.keys():
            if left.get(pos)!=right.get(pos):
                totals['oldLinksReplaced']+=pos in left
                totals['newLinksIntroduced']+=pos in right
    check(totals['sharedFlats']+categories['flat']['removed']==c0['flats'] and
          totals['sharedFlats']+categories['flat']['added']==c1['flats'],'Flat population')
    print(edition,'flat census',totals,flush=True)
    for typ,col in [('query','targets'),('tag','v')]:
        def rows(s, col=col, typ=typ):
            return src.execute(f'select k,at,{col} from {typ} where s=? order by k',(s,))
        def info(x, typ=typ):
            if not x:return None
            value=[str(z) for z in json.loads(x[2])] if typ=='query' else x[2]
            return dict(at=x[1],value=value)
        for k,x,y in ordered(rows(s0),rows(s1)):
            totals[typ+'IDs']+=1
            if x and y and x[2]==y[2]:continue
            label=rec.execute('select name from membership where s in (?,?) and k=? limit 1',(s0,s1,k)).fetchone() if typ=='query' else None
            status='added' if not x else 'removed' if not y else 'changed'
            if x and y and typ=='query' and Counter(json.loads(x[2]))==Counter(json.loads(y[2])):status='order only'
            put(typ,k,label[0] if label else (new.get(k) or old.get(k) or [None])[0],status,info(x),info(y))
    keys=dict(rec.execute('select dst,max(name) from provider where s in (?,?) group by dst',(s0,s1)))
    ar0,ar1=(archive(st,keys) for st in stocks)
    totals['resourceIDs']=len(keys)
    for k,name in keys.items():
        if archive_identity(ar0[k])!=archive_identity(ar1[k]):
            status='provider added' if not ar0[k] else 'provider removed' if not ar1[k] else 'payload or archive changed'
            put('resource',k,name,status,ar0[k],ar1[k])
    ids=sorted(old.keys()|new.keys())
    statuses={k:classify(old.get(k),new.get(k),changed.get(k)) for k in ids}
    populations=Counter(statuses.values())
    direct={k for k in ids if statuses[k]!='unchanged'}
    reused={k for k in ids if statuses[k]=='class changed'}
    check(len(old)+populations['added']==len(new)+populations['removed']==len(ids),'Record population')
    routes=[]
    for prefix,s,defs,declared in [('old',s0,old,c0),('new',s1,new,c1)]:
        reverse=defaultdict(list)
        n=0
        for dst,owner,f,idx in src.execute('select dst,src,field,idx from reference where s=? order by dst,rowid',(s,)):
            reverse[dst].append((owner,f,idx))
            n+=1
        check(n==declared['references'],'Missing references')
        totals[prefix+'SchemaEdges']=n
        for scope,seeds in [('change',direct),('class',reused)]:
            paths=shortest(reverse,seeds & defs.keys())
            out.executemany('insert into route values(?,?,?,?,?,?,?)',((s,scope,k,*v) for k,v in paths.items()))
            routes.append({k:v[3] for k,v in paths.items()})
            totals[prefix+scope.title()+'Consumers']=sum(v[3]>0 for v in paths.values())
        del reverse,paths
    kinds=defaultdict(Counter)
    def items():
        for k in ids:
            x=old.get(k,(None,)*4)
            y=new.get(k,(None,)*4)
            status=statuses[k]
            kinds[y[1] or x[1]][status]+=1
            depths=[v.get(k) for v in routes]
            indirect=status=='unchanged' and any(depths)
            totals['indirect']+=indirect
            totals['indirectClass']+=status=='unchanged' and bool(depths[1] or depths[3])
            yield edition,k,y[0] or x[0],x[1],y[1],x[2],y[2],status,len(changed.get(k,())),depths[0],depths[2],depths[1],depths[3]
    out.executemany('insert into item values(?,?,?,?,?,?,?,?,?,?,?,?,?)',items())
    totals.update(records=len(ids),direct=len(direct),reused=len(reused))
    return dict(oldSha=h0,newSha=h1,counts=dict(totals),records=dict(populations),fields=dict(evidence),
                differences={k:dict(v) for k,v in categories.items()},classes={k:dict(v) for k,v in sorted(kinds.items())})

def build():
    tmp=OUT.with_suffix('.'+uuid4().hex+'.tmp')
    with ExitStack() as stack:
        src,rec,*stocks=[stack.enter_context(closing(open_readonly(p))) for p in (DB,TARGET,*[current(HOME,c) for c in CATS])]
        pins=dict(src.execute('select * from metadata'))
        check(pins==dict(rec.execute('select * from metadata')) and all(current(HOME,c).stem==c+'-'+pins[c] for c in CATS),'Version pin mismatch')
        out=stack.enter_context(closing(sqlite3.connect(tmp)))
        out.executescript('pragma journal_mode=off;pragma synchronous=off;pragma cache_size=-120000;'+DDL)
        out.executemany('insert into metadata values(?,?)',dict(pins,version=VERSION).items())
        for ed in ('base','ep1'):
            data=analyze(out,src,rec,stocks,ed)
            out.execute('insert into pair values(?,?,?,?)',(ed,data['oldSha'],data['newSha'],compact(data)))
            out.commit()
            print(ed,data['counts'],data['records'],data['differences'],flush=True)
        check(out.execute('pragma quick_check').fetchone()[0]=='ok','Version build failed')
    tmp.replace(OUT)



def report():
    from edgedb.p4_versions import item,detail,delta
    from edgedb.gameplay import identifier
    with closing(open_readonly(OUT)) as out,closing(open_readonly(TARGET)) as rec,closing(open_readonly(DB)) as src:
        pins=dict(out.execute('select * from metadata'))
        check(all(pins[k]==v for k,v in rec.execute('select * from metadata') if k!='version') and pins['version']==VERSION,'Stale comparison')
        result=dict(version=VERSION,generation=pins['generation'],snapshots={cat:pins[cat] for cat in CATS},editions={})
        for ed in ('base','ep1'):
            d=json.loads(out.execute('select report from pair where edition=?',(ed,)).fetchone()[0])
            c=d['counts']
            statuses=d['records']
            sides={}
            for cat,prefix in zip(CATS,('old','new')):
                check(current(HOME,cat).stem==cat+'-'+pins[cat],'Stale comparison snapshot')
                sid,filename=rec.execute('select s,file from source where cat=? and edition=?',(cat,ed)).fetchone()
                sides[cat]=sid
                raw=(ROOTS[cat]/'r6/cache'/filename).read_bytes()
                check(sha256(raw).hexdigest()==d[prefix+'Sha'],'Stale comparison source')
                # Verify every stored shortest path by its original typed edge, including repeated array positions.
                targets={int(k):s for k,s in out.execute('select k,status from item where edition=?',(ed,))}
                for scope in ('class','change'):
                    paths={k:(dest,f,ix,z) for k,dest,f,ix,z in out.execute('select src,dst,field,idx,depth from route where s=? and scope=?',(sid,scope))}
                    for k,(dest,f,ix,depth) in paths.items():
                        if depth==0:
                            check(targets[k]!='unchanged' and (scope!='class' or targets[k]=='class changed'),'Invalid root')
                        else:
                            check(paths[dest][-1]+1==depth and src.execute(
                                'select 1 from reference indexed by outbound where s=? and src=? and field=? and idx is ? and dst=? limit 1',
                                (sid,k,f,ix,dest)).fetchone(),'Missing comparison edge')
                    check(sum(x[3]>0 for x in paths.values())==c[prefix+scope.title()+'Consumers'],'Impact total')
                for key,info in out.execute('select k,'+('before' if prefix=='old' else 'after')+" from delta where edition=? and space='flat'",(ed,)):
                    val=json.loads(info)
                    if val is None:
                        check(not rec.execute('select 1 from directory where s=? and k=?',(sid,int(key))).fetchone(),'Missing claimed absence')
                        continue
                    k,ix=struct.unpack_from('<QI',raw,val['at'])
                    ref=rec.execute('select g,i,at from directory where s=? and k=?',(sid,k)).fetchone()
                    check(k==int(key) and ix==ref['i'] and ref['at']==val['at'],'Bad changed field')
                    pos,size,v=src.execute('select at,size,v from datum where s=? and g=? and i=?',(sid,ref['g'],ix)).fetchone()
                    check((pos,size,json.loads(v))==(val['valueAt'],val['size'],val['value']),'Changed value mismatch')
            changed=[item(r) for r in out.execute("select * from item where edition=? and status<>'unchanged' order by name,k",(ed,))]
            check(len(changed)==c['direct'] and statuses==dict(out.execute('select status,count(*) from item where edition=? group by status',(ed,))),'Version totals')
            rows=[delta(r) for r in out.execute("select * from delta where edition=? order by space,k",(ed,))]
            check(len(rows)==sum(sum(v.values()) for v in d['differences'].values()),'Version difference totals')
            cases=[
                ('Guard equipment','Character.mq062_ncpd_guard_mb_defender','The same inline ID moves from archetypeData in 2.5 to primaryEquipment in 2.51. Compare each destination class before reusing a field.'),
                ('Cool perk','NewPerks.Cool_Central_Milestone_2_inline3','The same ID changes from ApplyStatusEffectEffector to Effector. The purchase branch in the perk comparison supplies the script context.'),
                ('Ricochet stat','BaseStats.BonusRicochetDamage','The stored flags change from an empty list to a list containing EquipOnPlayer. This does not supply a missing ricochet effect.'),
                ('Sword ability','Items.SihilSwordWeaponModAbility','The ability changes its UI data and effectors. Two former inline records now contain hit conditions.'),
                ('Indirect link','LootTables.ariadne_witcher_clothes','The loot table retains its own fields. A longer reference chain reaches a reused ID in both builds. This is a dependency to review, independent of whether the item drops.'),
                ('Removed modifier','BaseStatusEffect.DoubleTroubleLogic_inline12','A stock modifier definition is present in 2.5 and absent in 2.51. Removal of an inline record does not establish removal of its parent feature.')]
            examples=[dict(title=title,detail=text,**detail(out,rec,ed,sides,identifier(n))) for title,n,text in cases]
            check(all(x['item']['name']==n for x,(_,n,_) in zip(examples,cases)),'Wrong example name')
            d.update(examples=examples,changes=changed,deltas=rows,
                summary=f"{c['direct']:,} record IDs differ across {c['records']:,} distinct IDs in the two builds. {c['indirect']:,} other records have a schema path to a direct change.",
                findings=[dict(title='Class changes',detail=f"{c['reused']} retained IDs change their record class. {c['indirectClass']:,} otherwise unchanged records reach at least one of these IDs."),
                          dict(title='Field identity',detail=f"{c['changedFlats']:,} flat IDs were added, removed or changed. Field locations and pool indexes can move without a change in value."),
                          dict(title='What a path proves',detail='The shortest path follows typed record references. A comparison, prerequisite or exclusion can refer to a record without ever selecting it.')])
            result['editions'][ed]=d
        check(out.execute('pragma quick_check').fetchone()[0]=='ok','Version index integrity')
        return result

def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--report',action='store_true')
    args=parser.parse_args()
    with exclusive(DEST,'p4-versions'):
        if not (args.report or args.check):build()
        result=report()
        if args.check:check(result==json.loads(REPORT.read_bytes()),'Version report drift')
        else:
            stage=REPORT.with_suffix('.stage.json')
            stage.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')
            stage.replace(REPORT)
        print('Both version comparisons verified.')

if __name__=='__main__':main()
