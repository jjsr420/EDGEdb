"""Paged gameplay evidence for record gaps, dispatch choices and physical exceptions."""
from contextlib import closing
import json
from .storage import open_readonly

GROUPS={'resolutions','resolution','collisions','collision','exclusions','exclusion','spellings',
        'unmodelled','receivers','receiver','receiverSite','providers','provider','physical','exit'}

def source_check(metadata,ctx):
    cat=ctx['catalog']
    if metadata['generation']!=ctx['generation'] or metadata[cat]!=ctx['snapshot']:
        raise ValueError('Stale gameplay evidence')

def report(base,ctx,study):
    from .gameplay import _hypotheses
    file=base.parent.parent/'planning'/('p4-'+study+'.json')
    raw=_hypotheses(file,file.stat().st_mtime_ns)
    entry=raw['catalogs'][ctx['catalog']]
    edition=entry['editions'][ctx['edition']]
    if (raw['generation']!=ctx['generation'] or entry['snapshot']!=ctx['snapshot'] or
        edition['sha']!=ctx['sha'] or entry.get('scriptSha',ctx['scriptSha'])!=ctx['scriptSha']):
        raise ValueError('Outdated gameplay study')
    return edition

def local(base,ctx,s,group,key,q,kind,limit,offset):
    from .gameplay import decimal,term_key
    cat=ctx['catalog']
    exclusion=group in ('exclusion','exclusions')
    file='p4-exclusions.sqlite' if exclusion else 'p4-resolution.sqlite'
    with closing(open_readonly(base/file)) as db:
        meta=dict(db.execute('select * from metadata'))
        source_check(meta,ctx)
        if exclusion:
            if meta[cat+'Sha256']!=ctx['scriptSha']:raise ValueError('Stale script evidence')
            sql=' from ledger where cat=?'
            args=[cat]
            if group=='exclusion':
                sql+=' and at=?'
                args.append(decimal(key,32))
            if kind:
                sql+=' and stage=?'
                args.append(kind)
            if q:
                sql+=' and (instr(lower(name),lower(?)) or instr(lower(receiver),lower(?)) or at=? or src=?)'
                v=decimal(q,32) if q.isdecimal() else -1
                args.extend((q,q,v,v))
            order=' order by at,stage'
        else:
            row=db.execute('select cat,edition,sha from source where s=?',(s,)).fetchone()
            if not row or tuple(row)!=(cat,ctx['edition'],ctx['sha']):raise ValueError('Stale record comparison')
            category='target' if group.startswith('resol') else 'collision'
            sql=' from ledger where s=? and category=?'
            args=[s,category]
            if group in ('resolution','collision'):
                sql+=' and k=?'
                args.append(str(term_key(key)))
            if kind:
                sql+=' and state=?'
                args.append(kind)
            if q:
                sql+=' and (instr(lower(title),lower(?)) or k=?)'
                args.extend((q,q))
            order=' order by k'
        n=db.execute('select count(*)'+sql,args).fetchone()[0]
        rows=[json.loads(x[0]) for x in db.execute('select detail'+sql+order+' limit ? offset ?',(*args,limit,offset))]
        if group=='resolutions':rows=[{k:v for k,v in row.items() if k!='proof'} for row in rows]
        return dict(total=n,rows=rows)

def review(base,ctx,s,group,key,q,kind,limit,offset):
    from .gameplay import decimal
    from .p4_review import check_source
    cat,ed=ctx['catalog'],ctx['edition']
    if group in ('providers','provider','physical'):
        from . import p4_providers as p
        if group=='providers':r=p.search(cat,ed,q,limit,offset)
        elif group=='provider':r=p.inspect(cat,ed,key)
        else:r=p.physical(cat,key,limit,offset)
        check_source(r['source'],ctx)
        return r
    if group in ('receivers','receiver','receiverSite'):
        from . import p4_receivers as p
        if group=='receivers':r=p.search(cat,q,kind or 'all',limit,offset)
        elif group=='receiverSite':r=p.site(cat,decimal(key,32),limit,offset,kind)
        else:r=p.detail(cat,decimal(key,32),limit,offset)
        if r['sha256']!=ctx['scriptSha']:raise ValueError('Stale receiver evidence')
        check_source(r,ctx)
        return r
    if group=='exit':
        return dict(verification=report(base,ctx,'exit'))
    if group in ('spellings','unmodelled'):
        study=report(base,ctx,'spellings' if group=='spellings' else 'predicates')
        rows=study['rows' if group=='spellings' else 'residualLedger']
        rows=[t for t in rows if (not kind or t['kind']==kind) and
              (not q or q.casefold() in json.dumps(t,ensure_ascii=False).casefold())]
        return dict(total=len(rows),rows=rows[offset:offset+limit])
    return local(base,ctx,s,group,key,q,kind,limit,offset)
