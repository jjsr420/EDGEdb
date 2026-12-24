"""Context evidence shared by the attachment and skeleton passes. Never choose between different hosts."""
from collections import defaultdict,Counter
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import json, sqlite3, sys
from tools.p3_geometry import unpack as unpack
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.impact_join import BASE,require,read_info_for,open_readonly
from tools.p3_geometry import pack

DDL="""
create table metadata(key text primary key,value text);
create table host(cat text,child integer,definition integer,root integer,kind text);
create table slot(cat text,pid integer,obj integer,at integer,bind text,slot text,prior text,state text,bone text,answers blob);
create table part(cat text,sid integer,ordinal integer,k text,chunk integer,part text,pid integer,at integer,state text,detail blob);
create table overrides(cat text,sid integer,ordinal integer,k text,chunk integer,part text,name text,at integer,prior text,state text,detail blob);
create table scope(cat text,pid integer,bind text,variants blob,primary key(cat,pid,bind)) without rowid;
"""

def check_db(db,cat,snap,generation):
    pin=dict(db.execute('select * from metadata'))
    require(pin.get(cat)==snap and pin.get('generation',generation)==generation,'Stale P3 input')


def match_override(part,app,name,look,mask):
    """A shared identity plus the recorded change is stronger than similar spelling."""
    target=[row for row in part if name and row[1]==name]
    unique=Counter(v[2] for v in part)
    by_id=defaultdict(list)
    for item in app:
        if item[2] not in ('0',None):
            by_id[item[2]].append(item)
    matches=[]
    for p in target if target else part:
        i,n,ident,typ,base,old=p
        if unique[ident]!=1 or len(by_id.get(ident,()))!=1:
            continue
        child=by_id[ident][0]
        if child[3]!=typ:
            continue
        supplied=look is not None or mask is not None
        agree=(look is None or child[4]==look) and (mask is None or child[5]==mask)
        change=(look is not None and look!=base) or (mask is not None and mask!=old)
        matches.append(dict(id=ident,component=n,partObject=i,compiledObject=child[0],kind=typ,
                            compiledName=child[1],baseAppearance=base,baseMask=old,
                            compiledAppearance=child[4],compiledMask=child[5],
                            agrees=agree and supplied,changed=change))
    usable=[r for r in matches if r['agrees'] and r['changed']]
    if target:
        state=('named only' if look is None and mask is None else 'several changed identities' if len(usable)>1 else 'named and verified change' if len(usable)==1 else 'named and same value' if any(r['agrees'] for r in matches)
               else 'named with different output' if matches else 'named only')
    else:
        state=('unique changed identity' if len(usable)==1 else 'several changed identities' if usable
               else 'unchanged identity candidate' if any(r['agrees'] for r in matches) else 'unresolved')
    return state,usable or matches


def slot_state(answers):
    if not answers:
        return 'no linked host',None
    if any(len(g['rows'])>1 for g in answers):
        return 'multiple slots',None
    found=[g['rows'][0]['bone'] for g in answers if g['rows']]
    if not found:
        return 'no named slot',None
    if len(found)!=len(answers):
        return 'some hosts only',None
    if len(set(found))>1:
        return 'different bones',None
    return ('shared host bone' if found[0] else 'slot without bone'),found[0]


def analyze(cat,out,h,m,c):
    snap=read_info_for(cat)
    gen=dict(h.execute('select * from metadata'))['generation']
    for db in (h,m,c):
        check_db(db,cat,snap,gen)
    counts=Counter()
    inputs=dict()
    origin=defaultdict(list)
    byfile=defaultdict(list)
    parts=defaultdict(set)
    for sid,o,ch,pid,key,bid in h.execute('select sid,ordinal,chunk,pid,k,bid from package where catalog=?',(cat,)):
        inputs[sid,o,ch]=pid
        origin[pid].append((sid,o,ch))
        if not ch:
            byfile[key].append(pid)
    @lru_cache(4000)
    def components(pid):
        return [tuple(x) for x in c.execute('select obj,name,ident,kind,appearance,mask from component where pid=?',(pid,))]
    callers=defaultdict(set)
    for s,o,pid,ts,to,definition in h.execute("select sid,ordinal,pid,targetSid,targetOrdinal,definition from selection where catalog=? and status='exact'",(cat,)):
        parent=inputs.get((s,o,0))
        if pid and parent:
            callers[pid].add(parent)
        counts['exactTemplateCallers']+=1
    print(cat,'linked roots',len(callers),flush=True)
    records=m.execute("""select f.sid,f.ordinal,f.k,d.obj,d.value,d.at from detail d cross join file f indexed by physical
            on f.bid=d.bid and f.catalog=? where d.path like 'partsValues%.resource'""",(cat,))
    for s,o,key,obj,part,at in records:
        counts['declaredParts']+=1
        candidates=set(byfile[part])
        pid=next(iter(candidates)) if len(candidates)==1 else None
        app=inputs.get((s,o,obj))
        if pid and app:
            parts[pid].add(app)
        stuff={}
        if not pid:
            state='no part package' if not candidates else 'ambiguous part'
        elif not app:
            state='no definition package'
        else:
            source=components(pid)
            target=components(app)
            ids=Counter(r[2] for r in source)
            ids2=Counter(r[2] for r in target)
            shared={k for k in ids if k not in ('0',None) and ids[k]==ids2[k]==1}
            detail=[]
            for p in source:
                if p[2] in shared:
                    a=next(v for v in target if v[2]==p[2])
                    detail.append([p[2],p[0],a[0],p[1],a[1],p[3],a[3]])
            state='shared ID' if detail else 'no shared ID'
            counts['sharedIdentities']+=len(shared)
            counts['renamedIdentities']+=sum(x[3]!=x[4] for x in detail)
            counts['otherClasses']+=sum(x[5]!=x[6] for x in detail)
            stuff=dict(components=detail,definition=app)
        out.execute('insert into part values(?,?,?,?,?,?,?,?,?,?)',(cat,s,o,key,obj,part,pid,at,state,pack(stuff)))
    for s,o,key,obj,part,name,look,mask,at,prior,pid in h.execute("""select sid,ordinal,k,chunk,part,component,lookName,mask,at,status,pid
               from partOverride where catalog=?""",(cat,)):
        app=inputs.get((s,o,obj))
        candidates=set(byfile[part])
        if len(candidates)==1:
            pid=next(iter(candidates))
        state,proof=match_override(components(pid),components(app),name,look,mask)
        evidence=dict(mask=mask,appearance=look,partPackage=pid,definition=app,identities=proof)
        out.execute('insert into overrides values(?,?,?,?,?,?,?,?,?,?,?)',(cat,s,o,key,obj,part,name,at,prior,state,pack(evidence)))
    print(cat,'identity audit',dict(counts),flush=True)
    @lru_cache(None)
    def hosts(pid):
        scopes=set()
        for parent in callers.get(pid,()):
            scopes.add((pid,parent))
        for definition in parts.get(pid,()):
            for parent in callers.get(definition,()) or (None,):
                scopes.add((definition,parent))
        return sorted(scopes,key=lambda p:(p[0],p[1] or -1))

    for pid in origin:
        out.executemany('insert into host values(?,?,?,?,?)',
            [(cat,pid,defn,parent,'choice' if pid==defn else 'part') for defn,parent in hosts(pid)])
    @lru_cache(50000)
    def slot(pid,bind,label):
        return [dict(package=pid,object=o,at=pos,bone=bone) for o,pos,bone in c.execute("""select a.obj,s.at,s.bone
               from component a indexed by onName join slot s indexed by namedSlot on a.pid=s.pid and a.obj=s.obj and s.name=?
               where a.pid=? and a.name=?""",(label,pid,bind))]
    for pid,obj,bind,label,bone,prior,at in h.execute('select pid,obj,bind,slot,bone,status,at from socket where catalog=?',(cat,)):
        answers=[]
        if prior=='unresolved binding':
            for definition,parent in hosts(pid):
                options=slot(definition,bind,label) if definition!=pid else []
                if parent:
                    options=options+slot(parent,bind,label)
                answers.append(dict(definition=definition,root=parent,rows=options))
            state,bone=slot_state(answers)
        else:
            state='local '+prior
            answers=[dict(definition=pid,root=None,rows=slot(pid,bind,label))]
        out.execute('insert into slot values(?,?,?,?,?,?,?,?,?,?)',(cat,pid,obj,at,bind,label,prior,state,bone,pack(answers)))
    print(cat,'slot audit',flush=True)
    # Rig graph edges refer only to named control or transform bindings in an observed host context.
    rigs=defaultdict(list)
    for pid,obj,name,rig in c.execute('select pid,obj,name,rig from component where rig is not null'):
        if pid in origin:
            rigs[pid].append((name,rig,obj))
    controls=defaultdict(list)
    for pid,obj,field,bind in c.execute("select pid,owner,field,bind from binding where field in ('parentTransform','controlBinding')"):
        if pid in rigs and any(o==obj for _,_,o in rigs[pid]):
            controls[pid,obj].append((field,bind))

    @lru_cache(10000)
    def scope(child,definition,root,bind):
        packages=list(dict.fromkeys(p for p in (child,definition,root) if p))
        rows=[(p,n,r,o) for p in packages for n,r,o in rigs.get(p,()) if n]
        edges=[]
        reached=set()
        direct=[]
        for p,n,r,o in rows:
            if n==bind:
                reached.add((p,o))
                direct.append(r)
            for kind,b in controls.get((p,o),()):
                matches=[(pp,oo) for pp,nn,_,oo in rows if b==nn]
                if len(matches)==1:
                    edges.append(((p,o),matches[0],kind))
        current=-1
        while len(reached)!=current:
            current=len(reached)
            for a,b,_ in edges:
                if a in reached or b in reached:
                    reached.update([a,b])
        return dict(definition=definition,root=root,direct=sorted(set(direct)),linked=sorted({r for p,n,r,o in rows if (p,o) in reached}),
                    available=rows,edges=edges)
    for pid,bind in c.execute("select distinct pid,bind from binding where field='skinning' and bind is not null"):
        if pid not in origin:
            continue
        contexts=hosts(pid) or [(pid,None)]
        variants=[scope(pid,d,r,bind) for d,r in contexts]
        out.execute('insert into scope values(?,?,?,?)',(cat,pid,bind,pack(variants)))
    out.commit()
    tabs={}
    for table in ['part','overrides','slot']:
        tabs[table]=dict(out.execute('select state,count(*) from '+table+' where cat=? group by state',(cat,)))
    counts.update(physicalPackages=sum(map(len,origin.values())),hostLinks=out.execute('select count(*) from host where cat=?',(cat,)).fetchone()[0],
                   **{k+'Rows':sum(v.values()) for k,v in tabs.items()})
    previous=json.loads((ROOT/'planning/impact.json').read_text('utf8'))['catalogs'][cat]['counts']
    require(counts['overridesRows']==previous['partOverrides'] and counts['slotRows']==previous['slotReferences'],'Incomplete component census')
    print(cat,tabs,flush=True)
    return dict(snapshot=snap,counts=dict(counts),**tabs)

def main():
    stage=BASE/(uuid4().hex+'.context.stage.sqlite')
    with closing(sqlite3.connect(stage)) as out,closing(open_readonly(BASE/'impact.sqlite')) as h,closing(open_readonly(BASE/'materials.sqlite')) as m,closing(open_readonly(BASE/'components.sqlite')) as c:
        out.executescript(DDL)
        pins=dict(h.execute('select * from metadata'))
        out.executemany('insert into metadata values(?,?)',pins.items())
        summary=dict(generation=pins['generation'],version='context-1',catalogs={})
        for cat in ('stock25','stock251'):
            summary['catalogs'][cat]=analyze(cat,out,h,m,c)
        out.executescript("""create index slots on slot(cat,pid,obj,at);
        create index over on overrides(cat,sid,ordinal,chunk,at);
        create index parts on part(cat,sid,ordinal,chunk);
        create index caller on host(cat,child);
        create index exceptions on slot(cat,state);""")
        require(out.execute('pragma quick_check').fetchone()[0]=='ok','Context integrity')
    stage.replace(BASE/'contexts.sqlite')
    summary['limits']='Template and part contexts are stored selections. A unique changed component is a candidate for an obsolete override name. Runtime choices remain unobserved.'
    (ROOT/'planning/component-contexts.json').write_text(json.dumps(summary,indent=2)+'\n','utf8')
if __name__=='__main__':
    main()
