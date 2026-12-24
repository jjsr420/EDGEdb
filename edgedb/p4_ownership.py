"""Read-only player state and unassigned field evidence."""
from contextlib import closing
import json
from .storage import open_readonly
from .gameplay import _hypotheses,flat_info

def state_query(base,context,group,key,q,limit,offset):
    report=base.parent.parent/'planning/p4-ownership.json'
    root=_hypotheses(report,report.stat().st_mtime_ns)
    cat=root['catalogs'][context['catalog']]
    edition=cat['editions'][context['edition']]
    if (root['generation'],cat['snapshot'],edition['sha'],edition['scriptSha'])!=tuple(
            context[k] for k in ('generation','snapshot','sha','scriptSha')):
        raise ValueError('Stale machine inventory')
    machines=edition['machines']
    if group=='machines':
        rows=[dict({k:v for k,v in x.items() if k!='states'},states=len(x['states']),
                   transitions=sum(len(i['targets']) for i in x['states'])) for x in machines
              if q.lower() in ' '.join(str(x[k]) for k in ('definition','name','package')).lower()]
        return dict(rows=rows[offset:offset+limit],total=len(rows))
    # A package may be used by multiple machines. Keep each context separate.
    result=[]
    for m in machines:
        for state in m['states']:
            if key!=state['prefix'] and key!=m['definition']+'.'+state['name']:continue
            incoming=[dict(name=x['name'],prefix=x['prefix'],index=t['index'],token=t['token'],basis=t['basis'])
                      for x in m['states'] for t in x['targets'] if state['name'] in t['states']]
            result.append(dict(machine={k:v for k,v in m.items() if k!='states'},state=state,incoming=incoming))
    if not result:raise ValueError('Supply a listed state such as playerStateMachineLocomotion.sprint')
    return dict(rows=result[offset:offset+limit],total=len(result))

def field_query(base,context,rec,src,s,data,group,q,kind,limit,offset):
    with closing(open_readonly(base/'p4-ownership.sqlite')) as db:
        meta=dict(db.execute('select * from metadata'))
        row=db.execute('select cat,edition,sha,script from source where s=?',(s,)).fetchone()
        if not row or (*row,meta[context['catalog']],meta['generation'])!=tuple(
                context[k] for k in ('catalog','edition','sha','scriptSha','snapshot','generation')):
            raise ValueError('Stale ownership evidence')
        if group=='ownership':
            sql=' from evidence where s=?'
            args=[s]
            if kind:
                sql+=' and role=?'
                args.append(kind)
            if q:
                sql+=' and (instr(lower(label),lower(?)) or cast(k as text)=? or owner=?)'
                args.extend([q,q,q])
            total=db.execute('select count(*)'+sql,args).fetchone()[0]
            hits=db.execute('select k'+sql+' order by k limit ? offset ?',(*args,limit,offset))
            data=dict(total=total,fields=[flat_info(rec,src,s,rec.execute('select * from directory where s=? and k=?',(s,k)).fetchone()) for k, in hits])
        for f in data.get('fields',()):
            if f['method']!='unassigned':continue
            item=db.execute('select * from evidence where s=? and k=?',(s,int(f['flat']))).fetchone()
            if not item or any(item[k]!=f[k] for k in ('at','valueAt','type')):raise ValueError('Unmatched field evidence')
            f['ownership']=dict(role=item['role'],readers=json.loads(item['readers']),other=json.loads(item['other']),
                                profile=json.loads(item['profile']))
    return data
