"""Read-only receiver casebook, candidate provenance and native/name boundary inventories."""
from contextlib import closing,contextmanager
from functools import lru_cache
import json

from .p4_scripts import graph,_page
from .p4_context import Reader as ContextReader
from .p4_execution import DB as PRIOR
from .storage import HOME,open_readonly

DB=HOME/'structures/p4-receivers.sqlite'
VERSION='p4-receivers-1'
STATES=('all','open','new','context','local','native','constructed')
KEYS='src,at,owner,method,name,basis,state,prior,best,reason'
HEAD=KEYS+',previous,receiver,reviewed'


def positive(n):
    if type(n) is not int or not 0<n<2**32:
        raise ValueError('Expected a positive identifier')


def valid_text(q):
    if not isinstance(q,str) or len(q)>256 or '\0' in q:
        raise ValueError('Expected a search text up to 256 characters')
    return q.strip()


class Reader(ContextReader):
    def __init__(self,cat,db,src):
        super().__init__(cat,db,src)
        self.classes=lru_cache(maxsize=256)(self.classes)
        self.declaration=lru_cache(maxsize=2048)(self.declaration)

    def classes(self,k):
        return json.loads(self.db.execute('select members from cohort where cat=? and id=?',(self.cat,k)).fetchone()[0])

    def declaration(self,k):
        row=self.db.execute('select * from method where cat=? and id=?',(self.cat,k)).fetchone()
        return dict(row,native=bool(row['native']),constant=None if row['constant'] is None else bool(row['constant']))

    def search(self,q,state,limit,offset):
        q=valid_text(q)
        if state not in STATES:
            raise ValueError('Unknown receiver filter')
        boundary=state in ('native','constructed')
        table='boundary' if boundary else 'ledger'
        fields=KEYS if boundary else HEAD
        clauses=['cat=?']
        args=[self.cat]
        if state!='all':
            clauses.append('state=?')
            args.append(state)
        if q:
            clauses.append("""(instr(lower(owner||'.'||method),lower(?))>0 or instr(lower(name),lower(?))>0
                or instr(lower(basis),lower(?))>0 or cast(at as text)=? or cast(src as text)=?"""+
                ('' if boundary else ' or instr(lower(receiver),lower(?))>0')+')')
            args.extend([q]*(5 if boundary else 6))
        tail=' from '+table+' where '+' and '.join(clauses)
        n=self.db.execute('select count(*)'+tail,args).fetchone()[0]
        rows=self.db.execute('select '+fields+tail+' order by at limit ? offset ?',(*args,limit,offset))
        return dict(total=n,items=[dict(r) for r in rows],query=q,state=state,limit=limit,offset=offset)

    def route(self,r):
        d=dict(r)
        d['proof']=json.loads(d['proof'])
        d['receiverExamples']=self.classes(d['proof']['classGroup'])[:5]
        d['targets']=[self.declaration(k) for k in json.loads(d.pop('ids'))]
        d['fromSymbol']=self.symbol(r['caller'])
        d['inSymbol']=self.symbol(r['src'])
        return d

    def boundary(self,r):
        return dict(r,proof=json.loads(r['proof']))

    def compact_site(self,r):
        d=dict(r)
        for key in ('proof','original','dispatch','local'):
            d[key]=json.loads(r[key])
        d.pop('available')
        return d

    def site(self,at,limit,offset,receiver=''):
        r=self.db.execute('select * from ledger where cat=? and at=?',(self.cat,at)).fetchone()
        if r is None:
            raise ValueError('No competing virtual call at that offset')
        d=self.compact_site(r)
        groups=json.loads(r['available'])
        d.update(function=self.symbol(d['src']),targets=[],cases=[],limit=limit,offset=offset,total=d['reviewed'])
        receiver=valid_text(receiver)
        selected=[]
        for k in d['original']:
            t=self.declaration(k)
            entry=groups.get(str(k))
            members=self.classes(entry['group']) if entry else []
            if k not in d['dispatch']:
                state='dispatch exclusion'
                reason='No nearest implementation for this declaration in the typed receiver hierarchy.'
            elif k not in d['local']:
                state='assignment exclusion'
                reason='The verified local assignment has a narrower receiver hierarchy.'
            else:
                state='retained'
                reason='Retained in the general set. The listed classes select this nearest implementation.'
            d['targets'].append(dict(t,state=state,reason=reason,classes=len(members),receiverExamples=members[:5]))
            if receiver and receiver in members and k in d['local']:
                selected.append(k)
        if receiver:
            d['selection']=dict(receiver=receiver,ids=selected,
                note='Hypothetical receiver only. An empty set means there is no supported match for this exact class.')
        for row in self.db.execute("""select * from route where cat=? and at=?
                order by retained,kind,site,rowid limit ? offset ?""",(self.cat,at,limit,offset)):
            route=self.route(row)
            members=set(self.classes(route['proof']['classGroup']))
            kept={t['id'] for t in route['targets']}
            route['excluded']=[k for k in d['local'] if k not in kept]
            route['exclusionReason']='No member of this path’s compatible class set selects the excluded declarations.'
            if receiver:
                route['supportsReceiver']=receiver in members
            d['cases'].append(route)
        return d

    def result(self,k,limit,offset):
        out=dict(symbol=k,function=self.symbol(k),limit=limit,offset=offset,totals={})
        def page(name,sql,args,order,read):
            out['totals'][name]=self.db.execute('select count(*) from ('+sql+')',args).fetchone()[0]
            out[name]=[read(r) for r in self.db.execute(sql+' order by '+order+' limit ? offset ?',(*args,limit,offset))]
        page('sites','select * from ledger where cat=? and src=?',(self.cat,k),'at',self.compact_site)
        page('cases','select * from route where cat=? and (src=? or caller=?)',(self.cat,k,k),
             'retained,at,site,rowid',self.route)
        for state in ('native','constructed'):
            page(state,'select * from boundary where cat=? and src=? and state=?',(self.cat,k,state),'at',self.boundary)
        return out


@contextmanager
def reader(cat):
    with graph(cat) as (src,pins),closing(open_readonly(PRIOR)) as old,closing(open_readonly(DB)) as db:
        meta=dict(db.execute('select * from metadata'))
        prev=dict(old.execute('select * from metadata'))
        if (meta['version']!=VERSION or meta['generation']!=pins['generation'] or meta[cat]!=pins['snapshot']
            or meta[cat+'Sha256']!=pins['sha256'] or any(meta[k]!=prev[k] for k in ('generation',cat,cat+'Sha256'))
            or meta['previousVersion']!=prev['version'] or meta[cat+'Prior']!=prev[cat+'Counts']):
            raise ValueError('Stale receiver study')
        yield Reader(cat,db,src),pins


def search(cat,query='',state='all',limit=50,offset=0):
    _page(limit,offset)
    with reader(cat) as (r,pins):
        return dict(pins,**r.search(query,state,limit,offset))


def detail(cat,id,limit=50,offset=0):
    _page(limit,offset)
    positive(id)
    with reader(cat) as (r,pins):
        return dict(pins,**r.result(id,limit,offset))


def site(cat,at,limit=50,offset=0,receiver=''):
    _page(limit,offset)
    positive(at)
    with reader(cat) as (r,pins):
        return dict(pins,**r.site(at,limit,offset,receiver))
