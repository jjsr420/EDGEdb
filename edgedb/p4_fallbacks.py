"""Read the stock resource alternative audit with its source and field evidence."""
from contextlib import closing
import json
from .storage import HOME, current, open_readonly
from .p4_consumers import _depot, _page

DB = HOME/'structures/p4-fallbacks.sqlite'
VERSION = 'p4-fallbacks-1'


def _source(db,cat,edition):
    pins=dict(db.execute('SELECT * FROM metadata'))
    row=db.execute('SELECT s,sha FROM source WHERE cat=? AND edition=?',(cat,edition)).fetchone()
    if not row:
        raise ValueError('Unknown gameplay cache')
    if pins['version']!=VERSION or current(HOME,cat).stem!=cat+'-'+pins[cat]:
        raise ValueError('Stale fallback index')
    return row['s'],dict(catalog=cat,edition=edition,generation=pins['generation'],snapshot=pins[cat],sha=row['sha'])


def search(cat,edition,q='',limit=30,offset=0):
    _page(limit,offset)
    if not isinstance(q,str) or len(q)>256:
        raise ValueError('Invalid search string')
    with closing(open_readonly(DB)) as db:
        s,source=_source(db,cat,edition)
        where=' FROM asset WHERE s=? AND instr(lower(terms),lower(?))>0'
        args=(s,q.strip())
        total=db.execute('SELECT count(*)'+where,args).fetchone()[0]
        rows=db.execute('SELECT summary'+where+' ORDER BY rank,key LIMIT ? OFFSET ?',(*args,limit,offset))
        return dict(source=source,total=total,rows=[json.loads(r[0]) for r in rows],limit=limit,offset=offset)


def inspect(cat,edition,key):
    with closing(open_readonly(DB)) as db:
        s,source=_source(db,cat,edition)
        row=db.execute('SELECT summary,data FROM asset WHERE s=? AND key=?',(s,_depot(key))).fetchone()
        if not row:
            raise ValueError('Depot ID is outside the missing resource cohort')
        return dict(source=source,asset=json.loads(row[0]),**json.loads(row[1]))


def phase3(cat,kind,key):
    """Physical archive evidence shared by both TweakDB editions."""
    with closing(open_readonly(DB)) as db:
        _,source=_source(db,cat,'base')
        row=db.execute('SELECT data FROM physical WHERE cat=? AND kind=? AND key=?',
                       (cat,kind,_depot(key))).fetchone()
        if not row:
            raise ValueError('Unknown physical fallback cohort or ID')
        del source['edition'],source['sha']
        return dict(source=source,kind=kind,**json.loads(row[0]))

