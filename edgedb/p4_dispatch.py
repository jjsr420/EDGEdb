"""Read typed dispatch evidence alongside the original REDS graph."""
from contextlib import closing
import json
from .p4_scripts import graph, _page
from .storage import HOME, open_readonly

DB=HOME/'structures/p4-dispatch.sqlite'
VERSION='p4-dispatch-1'


def targets(db,src,cat,row):
    ids=[r[0] for r in db.execute(
        'select dst from target where cat=? and at=? and kind=? order by dst',(cat,row['at'],row['kind']))]
    if not ids:
        return []
    symbols=src.execute(f"""select id,owner,name,signature,at,native,callback,base,parent from symbol where cat=?
                    and id in ({','.join('?' for _ in ids)}) order by id""",(cat,*ids))
    return [dict(row,native=bool(row['native']),callback=bool(row['callback'])) for row in symbols]


def detail(cat,id,limit=50,offset=0):
    """Any script symbol can be queried. Candidate and evidence lists stay complete per call."""
    _page(limit,offset)
    if type(id) is not int or not 0<id<2**32:
        raise ValueError('Expected a positive symbol ID')
    with graph(cat) as (src,result),closing(open_readonly(DB)) as db:
        meta=dict(db.execute('select key,value from metadata'))
        if (meta['version']!=VERSION or meta['generation']!=result['generation'] or
            result['snapshot']!=meta[cat] or result['sha256']!=meta[cat+'Sha256']):
            raise ValueError('Stale dispatch review')
        if not src.execute('select 1 from symbol where cat=? and id=?',(cat,id)).fetchone():
            raise ValueError('Unknown symbol')
        result.update(symbol=id,limit=limit,offset=offset,totals={},caches=json.loads(meta[cat+'Caches']))
        def add(key,sql,order,reader):
            result['totals'][key]=db.execute('select count(*) from ('+sql+')',(cat,id)).fetchone()[0]
            rows=db.execute(sql+' order by '+order+' limit ? offset ?',(cat,id,limit,offset))
            result[key]=[reader(row) for row in rows]
        def outgoing(r):
            return dict(r,proof=json.loads(r['proof']),candidates=targets(db,src,cat,r))
        def incoming(r):
            owner,name=src.execute('select owner,name from symbol where cat=? and id=?',(cat,r['src'])).fetchone()
            return dict(r,owner=owner,method=name)
        add('sites','select * from site where cat=? and src=?','at,kind',outgoing)
        add('incoming','''select s.src,s.at,s.kind,s.name,s.evidence,s.state,s.retained,s.receiver,s.argument
                    from target t join site s using(cat,at,kind) where t.cat=? and t.dst=?''','s.at,s.kind',incoming)
        add('names','''select p.at as site,e.* from pattern p join expansion e using(cat,prefix,enum)
                       where p.cat=? and p.src=?''','p.at,e.member',dict)
        return result
