"""Read the pinned, typed Phase 4 gameplay branch index."""
from contextlib import closing
import json
import zlib
from .storage import HOME, current, open_readonly

VERSION = 'p4-domains-1'
DB = HOME/'structures/p4-domains.sqlite'
DOMAINS = ('Weapons', 'Cyberware', 'Perks', 'Abilities', 'Vehicles', 'Consumables', 'AI actions')


def _source(db,cat,edition):
    row=db.execute('SELECT s,sha FROM source WHERE cat=? AND edition=?',(cat,edition)).fetchone()
    if not row:
        raise ValueError('Unknown stock build or cache')
    metadata=dict(db.execute('SELECT * FROM metadata'))
    if metadata['version']!=VERSION or current(HOME,cat).stem!=cat+'-'+metadata[cat]:
        raise ValueError('Gameplay index is stale')
    return row['s'],dict(catalog=cat,edition=edition,sha=row['sha'],snapshot=metadata[cat],
                         generation=metadata['generation'])


def _page(limit,offset):
    if type(limit) is not int or type(offset) is not int or not (1<=limit<=200 and 0<=offset<=1000000):
        raise ValueError('Use limit 1–200 and offset 0–1000000')


def search(cat,edition,domain='',q='',limit=30,offset=0):
    """Find a starting record by name, kind or decimal ID substring."""
    _page(limit,offset)
    if domain and domain not in DOMAINS:
        raise ValueError('Unknown gameplay domain')
    if not isinstance(q,str) or len(q)>256:
        raise ValueError('Expected a search term up to 256 characters')
    with closing(open_readonly(DB)) as db:
        s,source=_source(db,cat,edition)
        clause=""" FROM root WHERE s=? AND (?='' OR domain=?) AND
                   instr(lower(coalesce(name,'')||' '||k||' '||kind),lower(?))>0"""
        args=(s,domain,domain,q.strip())
        total=db.execute('SELECT count(*)'+clause,args).fetchone()[0]
        rows=db.execute("SELECT domain,cast(k AS text) id,name,kind,links,gates,statuses,triggers"+
                        clause+" ORDER BY domain,name,k LIMIT ? OFFSET ?",(*args,limit,offset))
        return dict(source=source,rows=[dict(r) for r in rows],total=total,limit=limit,offset=offset)


def _read(db,s,key,limit,offset):
    names=db.execute('''SELECT domain,k,name,kind,at,links,gates,statuses,triggers,projection FROM root
                       WHERE s=? AND (cast(k as text)=? OR name=?)''',(s,key,key)).fetchall()
    if len(names)!=1:
        raise ValueError('Unknown or ambiguous gameplay record')
    item=dict(names[0])
    item['id']=str(item.pop('k'))
    path=json.loads(zlib.decompress(item.pop('projection')))
    ids=path[offset:offset+limit]
    rows={}
    if ids:
        sql='SELECT edge,data FROM arc WHERE s=? AND edge IN ('+','.join('?'*len(ids))+')'
        rows={i:json.loads(data) for i,data in db.execute(sql,(s,*ids))}
    if len(rows)!=len(ids) or len(path)!=item['links']:
        raise ValueError('Incomplete gameplay projection')
    return dict(item=item,steps=[rows[i] for i in ids],total=len(path),limit=limit,offset=offset)


def inspect(cat,edition,key,limit=100,offset=0):
    """Read each reachable stored edge once, in breadth-first order. No runtime assumptions."""
    _page(limit,offset)
    if type(key) not in (str,int) or len(str(key))>256:
        raise ValueError('Expected a decimal ID or an exact record name')
    with closing(open_readonly(DB)) as db:
        s,source=_source(db,cat,edition)
        return dict(source=source,**_read(db,s,str(key),limit,offset))

