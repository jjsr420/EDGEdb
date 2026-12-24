"""Read compiled call paths, event lifecycle candidates and constructed-name evidence."""
from contextlib import closing
from functools import lru_cache
import json

from .p4_context import DB as PRIOR,Reader as ContextReader
from .p4_scripts import graph,_page
from .storage import HOME,open_readonly

DB=HOME/'structures/p4-execution.sqlite'
RECORDS=HOME/'structures/p4-records.sqlite'
VERSION='p4-execution-1'


class Reader(ContextReader):
    def __init__(self,cat,db,src):
        super().__init__(cat,db,src)
        self.edge=lru_cache(maxsize=2048)(self.edge)

    def edge(self,src,at,dst):
        row=self.db.execute('select * from edge where cat=? and at=? and dst=?',(self.cat,at,dst)).fetchone()
        if not row or row['src']!=src:
            raise ValueError('Missing path operand')
        return self.call(row)

    def call(self,r):
        return dict(r,fromSymbol=self.symbol(r['src']),target=self.symbol(r['dst']))

    def chain(self,r):
        steps=[self.edge(*e) for e in json.loads(r['steps'])]
        targets=[self.symbol(k) for k in json.loads(r['ids'])]
        item=dict(r,targets=targets,added=bool(r['added']),steps=steps,classes=json.loads(r['classes']),
                  name=targets[0]['name'],inSymbol=self.symbol(r['src']),fromSymbol=steps[0]['fromSymbol'],
                  evidence='This sequence retains the same receiver after entry. Other callers may select different methods.')
        del item['ids']
        return item

    def lifetime(self,r):
        item=dict(r,fromSymbol=self.symbol(r['src']),removalSymbol=self.symbol(r['removedBy']),
                  targets=[self.symbol(k) for k in json.loads(r['ids'])])
        del item['ids']
        return item

    def expansion(self,r):
        steps=[self.edge(*e) for e in json.loads(r['steps'])]
        fn=self.symbol(r['src'])
        return dict(r,steps=steps,proof=json.loads(r['proof']),matches=json.loads(r['matches']),
                    fromSymbol=steps[0]['fromSymbol'] if steps else fn,inSymbol=fn)

    def paths(self,k):
        node=self.db.execute('select * from node where cat=? and id=?',(self.cat,k)).fetchone()
        paths={}
        for mode in ('native','direct','callback'):
            raw=node[mode+'Path'] if node else None
            if raw is None:
                paths[mode]=None
                continue
            steps=[]
            cur=k
            for at,other in json.loads(raw):
                src,dst=(other,cur) if mode=='callback' else (cur,other)
                steps.append(self.edge(src,at,dst))
                cur=other
            paths[mode]=steps[::-1] if mode=='callback' else steps
        return paths

    def result(self,k,limit,offset):
        out=dict(symbol=k,function=self.symbol(k),paths=self.paths(k),totals={},limit=limit,offset=offset)
        def add(key,sql,order,read):
            args=(self.cat,k)
            out['totals'][key]=self.db.execute('select count(*) from ('+sql+')',args).fetchone()[0]
            out[key]=[read(r) for r in self.db.execute(sql+' order by '+order+' limit ? offset ?',
                                                       (*args,limit,offset))]
        for table,key,fn,order in (
            ('chain','chains',self.chain,'r.added desc,r.retained,r.at,l.item'),
            ('expansion','names',self.expansion,'r.at,l.item'),
            ('lifetime','lifetimes',self.lifetime,'r.at,l.item')):
            add(key,f"""select r.* from related l join {table} r on r.rowid=l.item and r.cat=l.cat
                        where l.cat=? and l.fn=? and l.kind='{table}'""",order,fn)
        add('operations','select * from dynamic where cat=? and src=?','at',
            lambda r:dict(r,template=json.loads(r['template'])))
        add('calls','select * from edge where cat=? and src=?','at,dst',self.call)
        add('callers','select * from edge where cat=? and dst=?','at,src',self.call)
        return out


def detail(cat,id,limit=50,offset=0):
    """One symbol and independent pages of graph edges, path witnesses and related studies."""
    _page(limit,offset)
    if type(id) is not int or not 0<id<2**32:
        raise ValueError('Expected a positive symbol ID')
    with graph(cat) as (src,pins),closing(open_readonly(PRIOR)) as ctx,closing(open_readonly(DB)) as db, \
         closing(open_readonly(RECORDS)) as records:
        meta=dict(db.execute('select * from metadata'))
        old=dict(ctx.execute('select * from metadata'))
        hashes=dict(records.execute('select edition,sha from source where cat=?',(cat,)))
        if (meta['version']!=VERSION or meta['generation']!=pins['generation'] or meta[cat]!=pins['snapshot']
            or meta[cat+'Sha256']!=pins['sha256'] or any(meta[k]!=old[k] for k in ('generation',cat,cat+'Sha256'))
            or meta['previousVersion']!=old['version'] or meta[cat+'Prior']!=old[cat+'Counts']
            or any(meta[cat+e]!=hashes.get(e) for e in ('base','ep1'))):
            raise ValueError('Stale script execution index')
        return dict(pins,**Reader(cat,db,src).result(id,limit,offset))
