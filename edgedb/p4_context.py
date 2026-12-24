"""Query receiver-specific paths and typed blackboard channels by compiled symbol."""
from contextlib import closing
from functools import lru_cache
import json
from .storage import HOME,open_readonly
from .p4_scripts import graph,_page
from .p4_dispatch import DB as PRIOR

DB=HOME/'structures/p4-context.sqlite'
VERSION='p4-context-1'


class Reader:
    def __init__(self,cat,db,src):
        self.cat=cat
        self.db=db
        self.src=src
        self.symbol=lru_cache(maxsize=4096)(self.symbol)
        self.event_ref=lru_cache(maxsize=512)(self.event_ref)

    def symbol(self,k):
        s=self.src.execute('select id,owner,name,signature,at,native,callback from symbol where cat=? and id=?',
                           (self.cat,k)).fetchone()
        if not s:
            raise ValueError('Missing compiled symbol')
        return dict(s,native=bool(s['native']),callback=bool(s['callback']))

    def site(self,r):
        d=dict(r)
        d['proof']=json.loads(d['proof'])
        d['targets']=[self.symbol(k) for k in json.loads(d.pop('ids'))]
        return d

    def frame(self,r):
        d=self.site(r)
        d['fromSymbol']=self.symbol(d['caller'])
        d['inSymbol']=self.symbol(d['src'])
        d['name']=self.db.execute('select name from site where cat=? and at=?',(self.cat,d['at'])).fetchone()[0]
        return d

    def event_ref(self,at):
        r=self.db.execute('''select src,at,kind,name,receiver,argument,payload,handle,ids from event
                             where cat=? and at=?''',(self.cat,at)).fetchone()
        return dict(r,source=self.symbol(r['src']),ids=json.loads(r['ids']))

    def event(self,r):
        d=self.site(r)
        d['source']=self.symbol(r['src'])
        d['links']=[]
        if r['handle']:
            d['token']=self.symbol(r['handle'])
        if r['channel']:
            d['field']=dict(self.db.execute('select id,owner,name,type,at from channel where cat=? and id=?',
                                            (self.cat,r['channel'])).fetchone())
            for tbl in ('sender','removal'):
                own,dst=('registration','at') if r['kind']=='subscription' else ('at','registration')
                for other, in self.db.execute(f'select {dst} from {tbl} where cat=? and {own}=? order by {dst}',
                                             (self.cat,r['at'])):
                    d['links'].append(dict(self.event_ref(other),relation=tbl))
        return d

    def result(self,k,limit,offset):
        result=dict(symbol=k,limit=limit,offset=offset,totals={},function=self.symbol(k))
        def add(key,sql,args,order,read):
            result['totals'][key]=self.db.execute('select count(*) from ('+sql+')',args).fetchone()[0]
            result[key]=[read(r) for r in self.db.execute(sql+' order by '+order+' limit ? offset ?',
                                                        (*args,limit,offset))]
        add('sites','select * from site where cat=? and src=?',(self.cat,k),'at',self.site)
        add('contexts','select * from frame where cat=? and (src=? or caller=?)',
            (self.cat,k,k),'retained,at,site,mode',self.frame)
        add('events','select e.* from observer o join event e using(cat,at) where o.cat=? and o.fn=?',
            (self.cat,k),'e.at',self.event)
        return result


def detail(cat,id,limit=50,offset=0):
    """Any function can be a caller, a handler, an enclosing method or an event source."""
    _page(limit,offset)
    if type(id) is not int or not 0<id<2**32:
        raise ValueError('Expected a positive symbol ID')
    with graph(cat) as (src,pins),closing(open_readonly(PRIOR)) as previous,closing(open_readonly(DB)) as db:
        meta=dict(db.execute('select key,value from metadata'))
        origin=dict(previous.execute('select key,value from metadata'))
        if (meta['version']!=VERSION or meta['generation']!=pins['generation'] or meta[cat]!=pins['snapshot']
            or meta[cat+'Sha256']!=pins['sha256'] or any(meta[key]!=origin[key] for key in ('generation',cat,cat+'Sha256'))
            or meta['previousVersion']!=origin['version'] or meta[cat+'Prior']!=origin[cat+'Counts']):
            raise ValueError('Stale call context index')
        return dict(pins,**Reader(cat,db,src).result(id,limit,offset))
