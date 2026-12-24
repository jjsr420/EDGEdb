"""Query package-conditioned calls, name inputs and class getter support."""
from contextlib import closing,contextmanager
from functools import lru_cache
import json

from .p4_receivers import DB as PRIOR,positive,valid_text
from .p4_scripts import graph,_page
from .storage import HOME,open_readonly

DB=HOME/'structures/repair-scripts.sqlite'
VERSION='repair-scripts-1'
KINDS=('calls','paths','names','matches','fields','conflicts')


class Reader:
    def __init__(self,db,src,cat):
        self.db,self.src,self.cat=db,src,cat
        self.sample=lru_cache(maxsize=256)(self.sample)
        self.symbol=lru_cache(maxsize=512)(self.symbol)

    def sample(self,subject,host):
        extra=" and i.host=? and i.role='component'" if host else ''
        args=[self.cat,subject]
        if host:
            args.append(host)
        row=self.db.execute("""select p.*,i.obj,i.role,i.kind,i.at,i.ident,i.host,i.source,i.handle
             from instance i join physical p on p.pid=i.pid where p.cat=? and i.kind=?"""+extra+
             ' order by i.host,i.pid,i.obj,p.sid,p.ordinal limit 1',args).fetchone()
        if not row:
            raise ValueError('Missing stock template witness')
        return dict(row)

    def symbol(self,k):
        row=self.src.execute('select id,owner,name,at,signature,native from symbol where cat=? and id=?',(self.cat,k)).fetchone()
        if not row:
            raise ValueError('Missing compiled declaration')
        return dict(row)

    def decode(self,r):
        data=dict(r)
        for k in ('proof','editions'):
            if k in data:
                data[k]=json.loads(data[k])
        if 'subject' in data:
            data['example']=self.sample(data['subject'],data['host'])
            data['target']=self.symbol(data['dst'])
        return data

    def query(self,q,kind,limit,offset,edition,at=None):
        if kind not in KINDS or edition not in ('base','ep1'):
            raise ValueError('Unknown script repair filter')
        q=valid_text(q)
        cat=self.cat
        clauses=['e.cat=?']
        params=[cat]
        order='e.at'
        if at is not None:
            clauses.append('e.at=?')
            params.append(at)
        if kind in ('fields','conflicts'):
            source='field e'
            clauses.extend(['e.kind=?','e.edition=?'])
            params.extend([kind,edition])
            fields='e.*'
            text="e.name||' '||e.alternate||' '||e.key||' '||e.type"
        else:
            source='entry e'
            entry='calls' if kind in ('calls','paths') else 'names'
            clauses.append('e.kind=?')
            params.append(entry)
            fields='e.*'
            text="e.owner||'.'||e.method||' '||e.name||' '||e.basis||' '||e.src"
            if kind in ('paths','matches'):
                table='path' if kind=='paths' else 'candidate'
                source+=f' join {table} a on a.cat=e.cat and a.at=e.at'
                order+=',a.rowid'
                fields='e.owner,e.method,e.src,e.name as operation,a.*'
                text+="||' '||a.mode||' '||"+("a.subject||' '||a.receiver" if kind=='paths' else "a.name||' '||coalesce(a.key,'')")
        if q:
            clauses.append('(instr(lower('+text+'),lower(?))>0 or cast(e.at as text)=?)')
            params.extend([q,q])
        tail=' from '+source+' where '+' and '.join(clauses)
        total=self.db.execute('select count(*)'+tail,params).fetchone()[0]
        rows=self.db.execute('select '+fields+tail+' order by '+order+' limit ? offset ?',(*params,limit,offset))
        return dict(kind=kind,edition=edition,total=total,items=[self.decode(r) for r in rows],
                    query=q,offset=offset,limit=limit)

    def detail(self,at,kind,limit,offset,edition):
        header={'paths':'calls','matches':'names'}.get(kind,kind)
        group={'calls':'paths','names':'matches'}.get(header,header)
        items=self.query('',header,1,0,edition,at)['items']
        if not items:
            raise ValueError('Missing entry for this cache and group')
        return dict(self.query('',group,limit,offset,edition,at),entry=items[0])


@contextmanager
def reader(cat):
    with graph(cat) as (src,pins),closing(open_readonly(DB)) as db,closing(open_readonly(PRIOR)) as old:
        meta=dict(db.execute('select * from metadata'))
        prev=dict(old.execute('select * from metadata'))
        if (meta['version']!=VERSION or meta['generation']!=pins['generation'] or meta[cat]!=pins['snapshot']
            or meta[cat+'Sha256']!=pins['sha256'] or meta['previousVersion']!=prev['version']
            or meta[cat+'Prior']!=prev[cat+'Counts'] or
            any(meta[k]!=prev[k] for k in ('generation',cat,cat+'Sha256',cat+'base',cat+'ep1'))):
            raise ValueError('Outdated script repair ledger')
        yield Reader(db,src,cat),pins


def search(cat,query='',kind='calls',limit=50,offset=0,edition='ep1'):
    _page(limit,offset)
    with reader(cat) as (r,pins):
        return dict(pins,**r.query(query,kind,limit,offset,edition))


def detail(cat,at,limit=50,offset=0,kind='calls',edition='ep1'):
    _page(limit,offset)
    positive(at)
    with reader(cat) as (r,pins):
        return dict(pins,**r.detail(at,kind,limit,offset,edition))
