"""Gameplay joins for the second Phase 4 reader. Keep names and typed evidence separate."""
from contextlib import closing

from .storage import open_readonly
from .gameplay import decimal, term_key, flat_info

def check_source(result,context):
    if any(context[k]!=v for k,v in result.items() if k in context):
        raise ValueError('Gameplay inputs do not belong to the same stock snapshot')

def audit(db,s,k):
    x=db.execute('select label,owner,prefix,suffix,state,uses,dictionaryAt from audit where s=? and k=?',(s,k)).fetchone()
    if not x:return dict(state='schema agreement')
    return dict(x,owner=str(x['owner']) if x['owner'] else None)

def review(base,rec,src,s,context,group,data,key,q,kind,limit,offset):
    cat,edition=context['catalog'],context['edition']
    from . import p4_closure
    if group in p4_closure.GROUPS:return p4_closure.review(base,context,s,group,key,q,kind,limit,offset)
    if group=='resource' and data.get('gapEvidence'):
        study=p4_closure.report(base,context,'providers')
        data['providerEvidence']=next((x for x in study['rows'] if x['key']==data['key']),None)
    if group=='depots':
        from .gameplay import _hypotheses
        from .storage import current
        path=base.parent.parent/'planning/p4-depots.json'
        proof=_hypotheses(path,path.stat().st_mtime_ns)
        if context['generation']!=proof['generation'] or any(
                current(base.parent,c).stem!=c+'-'+snap for c,snap in proof['snapshots'].items()):
            raise ValueError('Stale archive comparison')
        term=q.casefold()
        hits=[r for r in proof['rows'] if (not kind or r['status']==kind) and
              (not term or term in r['key'] or term in (r['name'] or '').casefold())]
        return dict(total=len(hits),rows=hits[offset:offset+limit],snapshots=proof['snapshots'])
    if group in ('changes','change','differences'):
        from .p4_versions import version_query
        with closing(open_readonly(base/'p4-versions.sqlite')) as v:
            return version_query(v,rec,base,context,group,q,kind,key,limit,offset)
    if group=='lifecycle':
        from .p4_versions import lifecycle
        with closing(open_readonly(base/'p4-states.sqlite')) as v:
            return lifecycle(v,context,s,key)
    if group in ('fallbacks','fallback','exception'):
        from . import p4_fallbacks as f
        if group=='exception':
            result=f.phase3(cat,kind,key)
        else:
            result=f.inspect(cat,edition,key) if group=='fallback' else f.search(cat,edition,q=q,limit=limit,offset=offset)
        check_source(result.get('source',result),context)
        return result
    if group in ('machines','state'):
        from .p4_ownership import state_query
        return state_query(base,context,group,key,q,limit,offset)
    if group in ('context','execution'):
        if group=='execution':from .p4_execution import detail
        else:from .p4_context import detail
        result=detail(cat,decimal(key,32),limit,offset)
        if result['sha256']!=context['scriptSha']:raise ValueError('Stale script context')
        check_source(result,context)
        return result
    if group in ('consumers','consumer'):
        from . import p4_consumers
        result=(p4_consumers.search(cat,edition,q=q,limit=limit,offset=offset) if group=='consumers'
                else p4_consumers.inspect(cat,edition,key,limit=limit,offset=offset,role=kind))
        check_source(result['source'],context)
        return result
    if group=='dispatch':
        from .p4_dispatch import detail
        result=detail(cat,decimal(key,32),limit,offset)
        if result['caches'][edition]!=context['sha'] or result['sha256']!=context['scriptSha']:
            raise ValueError('Stale script dispatch evidence')
        check_source(result,context)
        return result
    if group in ('domains','domain'):
        from . import p4_domains
        result=(p4_domains.search(cat,edition,kind,q,limit,offset) if group=='domains'
                else p4_domains.inspect(cat,edition,key,limit,offset))
        check_source(result['source'],context)
        return result
    with closing(open_readonly(base/'p4-fields.sqlite')) as db:
        pin=dict(db.execute('select * from metadata'))
        source=db.execute('select * from source where s=?',(s,)).fetchone()
        if not source or (source['cat'],source['edition'],source['sha'],source['script'],pin[cat],pin['generation'])!=(
            cat,edition,context['sha'],context['scriptSha'],context['snapshot'],context['generation']):
            raise ValueError('Stale field review')
        if group in ('fields','prefix'):
            clause=' from audit where s=?'
            args=[s]
            if group=='prefix':
                owner=term_key(key)
                clause=' from audit indexed by on_owner where s=?'
                clause+=" and owner=? and state in ('no record','record prefix','unnamed prefix')"
                args.append(owner)
            else:
                if kind:
                    clause+=' and state=?'
                    args.append(kind)
                else:clause+=' and method=2'
                if q:
                    clause+=' and (instr(lower(label),lower(?))>0 or instr(lower(field),lower(?))>0 or cast(k as text)=?)'
                    args.extend([q,q,q])
            total=db.execute('select count(*)'+clause,args).fetchone()[0]
            rows=db.execute('select k'+clause+' order by k limit ? offset ?',(*args,limit,offset))
            data=dict(total=total,fields=[flat_info(rec,src,s,rec.execute('select * from directory where s=? and k=?',(s,k)).fetchone()) for k, in rows])
        if group=='record':
            owner=int(data['record']['id'])
            if not data['record'].get('name') and not data['record'].get('missing'):
                study=p4_closure.report(base,context,'spellings')
                data['spellingEvidence']=next((x for x in study['rows'] if int(x['id'])==owner),None)
            if data.get('gapEvidence'):
                study=p4_closure.report(base,context,'resolution')
                data['comparison']=next((x for x in study['rows'] if int(x['id'])==owner),None)
            data['prefixCount']=db.execute("""select count(*) from audit where s=? and owner=? and state in
                         ('no record','record prefix','unnamed prefix')""",(s,owner)).fetchone()[0]
        if group=='flat':
            data['scriptUses']=[dict(row) for row in db.execute('select src,at,name from scriptUse where cat=? and k=? order by at',(cat,int(data['fields'][0]['flat'])))]
        if group=='ownership' or any(f['method']=='unassigned' for f in data.get('fields',())):
            from .p4_ownership import field_query
            data=field_query(base,context,rec,src,s,data,group,q,kind,limit,offset)
        for f in data.get('fields',()):
            f['nameEvidence']=audit(db,s,int(f['flat']))
        for ref in data.get('incoming',[]):
            ref['nameEvidence']=audit(db,s,int(ref['flat']))
        for ref in data.get('rows',[]):
            if ref.get('flat'):ref['nameEvidence']=audit(db,s,int(ref['flat']))
        return data
