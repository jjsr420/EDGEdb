"""Query paired 2.5 → 2.51 TweakDB snapshots without assuming ID stability."""
import zlib
import json
from .gameplay import term_key
from .storage import current

def item(row):
    if not row:raise ValueError('Record is absent from both editions of the comparison')
    return dict(id=str(row['k']),**{k:row[k] for k in row.keys() if k not in ('edition','k')})

def delta(r):
    return dict(space=r['space'],key=r['k'],name=r['name'],status=r['status'],
                before=json.loads(r['before']),after=json.loads(r['after']))

def witness(db,rec,edition,s,scope,key,depth):
    if depth is None:return None
    steps=[]
    k=key
    while depth:
        edge=db.execute('select * from route where s=? and scope=? and src=?',(s,scope,k)).fetchone()
        if edge is None or edge['depth']!=depth:raise ValueError('Unverified dependency path')
        dst=edge['dst']
        who,what=[rec.execute('select name,kind from owner where s=? and k=?',(s,z)).fetchone() for z in (k,dst)]
        part=('.'+edge['field']).encode()
        flat=zlib.crc32(part,k&0xffffffff)+(((k>>32)+len(part))<<32)
        f=rec.execute('select at,src,field,method from directory where s=? and k=?',(s,flat)).fetchone()
        if not f or (f['src'],f['field'],f['method'])!=(k,edge['field'],0):raise ValueError('Unmatched schema witness')
        steps.append(dict(id=str(k),name=who['name'],kind=who['kind'],field=edge['field'],idx=edge['idx'],
                          target=what['name'],to=str(dst),flat=str(flat),at=f['at']))
        k=dst
        depth-=1
    terminal=item(db.execute('select * from item where edition=? and k=?',(edition,k)).fetchone())
    return dict(steps=steps,terminal=terminal)

def detail(db,rec,edition,sides,k):
    r=item(db.execute('select * from item where edition=? and k=?',(edition,k)).fetchone())
    rows=[delta(x) for x in db.execute('select * from delta where edition=? and (oldOwner=? or newOwner=?) order by k',(edition,k,k))]
    paths={}
    for prefix,cat in [('old','stock25'),('new','stock251')]:
        s=sides[cat]
        if r[prefix+'Class'] is None:continue
        paths[cat]={mode:witness(db,rec,edition,s,mode,k,r[prefix+suffix]) for mode,suffix in (('class','Reuse'),('change','Depth'))}
    return dict(item=r,rows=rows,paths=paths)

def query(db,rec,edition,sides,group,q,kind,key,limit,offset):
    if group=='change':return detail(db,rec,edition,sides,term_key(key))
    args=[edition]
    if group=='changes':
        clause=' from item where edition=?'
        if kind=='indirect':clause+=" and status='unchanged' and (oldDepth>0 or newDepth>0)"
        elif kind=='class path':clause+=" and status='unchanged' and (oldReuse>0 or newReuse>0)"
        elif kind in ('added','removed','class changed','fields changed','unchanged'):
            clause+=' and status=?'
            args.append(kind)
        elif kind and kind!='all':raise ValueError('Invalid record change filter')
        elif not kind:clause+=" and status<>'unchanged'"
        text="coalesce(name,'')||' '||coalesce(oldClass,'')||' '||coalesce(newClass,'')"
        order="case status when 'class changed' then 0 when 'removed' then 1 when 'fields changed' then 2 else 3 end,name,k"
        convert=item
    else:
        clause=' from delta where edition=?'
        if kind:
            if kind not in ('flat','tag','query','resource'):raise ValueError('Invalid difference filter')
            clause+=' and space=?'
            args.append(kind)
        text="coalesce(name,'')||' '||status"
        order="space,name,k"
        convert=delta
    if q:
        clause+=' and (cast(k as text)=? or instr(lower('+text+'),lower(?))>0)'
        args.extend([q,q])
    total=db.execute('select count(*)'+clause,args).fetchone()[0]
    rows=db.execute('select *'+clause+' order by '+order+' limit ? offset ?',(*args,limit,offset))
    return dict(rows=[convert(r) for r in rows],total=total)

def version_query(db,rec,base,ctx,group,q,kind,key,limit,offset):
    pins=dict(db.execute('select * from metadata'))
    if pins.get('version')!='p4-versions-1' or pins.get('generation')!=ctx['generation']:raise ValueError('Stale version index')
    edition=ctx['edition']
    comparison={}
    sides={}
    pair=db.execute('select oldSha,newSha from pair where edition=?',(edition,)).fetchone()
    for idx,cat in enumerate(('stock25','stock251')):
        row=rec.execute('select s,sha from source where cat=? and edition=?',(cat,edition)).fetchone()
        if not pair or row['sha']!=pair[idx] or current(base.parent,cat).stem!=cat+'-'+pins[cat]:
            raise ValueError('Version comparison requires both pinned snapshots')
        comparison[cat]=dict(sha=row['sha'],snapshot=pins[cat])
        sides[cat]=row['s']
    return dict(comparison=comparison,**query(db,rec,edition,sides,group,q,kind,key,limit,offset))

def lifecycle(db,ctx,s,key):
    m=dict(db.execute('select * from metadata'))
    source=db.execute('select cat,edition,sha,script from source where s=?',(s,)).fetchone()
    if (m.get('version')!='p4-states-1' or m.get('generation')!=ctx['generation'] or m.get(ctx['catalog'])!=ctx['snapshot']
        or not source or tuple(source)!=tuple(ctx[t] for t in ('catalog','edition','sha','scriptSha'))):
        raise ValueError('State evidence is stale')
    result=[json.loads(r[0]) for r in db.execute('select data from state where s=? and (k=? or prefix=?) order by k',(s,key,key))]
    if not result:raise ValueError('Expected a listed state such as playerStateMachineLocomotion.slide')
    return dict(rows=result)
