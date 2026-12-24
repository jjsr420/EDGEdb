"""Read-only depot candidates and physical occurrence witnesses."""
from contextlib import closing
import json
from .storage import HOME,current,open_readonly
from .p4_consumers import _depot,_page

VERSION='p4-providers-1'
DB=HOME/'structures/p4-providers.sqlite'


def _source(db,cat,edition=None):
    pins=dict(db.execute('SELECT * FROM metadata'))
    if cat not in ('stock25','stock251') or pins.get('version')!=VERSION or current(HOME,cat).stem!=cat+'-'+pins[cat]:
        raise ValueError('Unknown or stale stock provider source')
    info=dict(catalog=cat,snapshot=pins[cat],generation=pins['generation'])
    if edition is not None:
        s=db.execute('SELECT sha FROM source WHERE cat=? AND edition=?',(cat,edition)).fetchone()
        if not s:
            raise ValueError('Unknown gameplay edition')
        info.update(edition=edition,sha=s[0])
    return info


def search(cat,edition,q='',limit=30,offset=0):
    _page(limit,offset)
    if not isinstance(q,str) or len(q)>256:
        raise ValueError('Invalid search string')
    with closing(open_readonly(DB)) as db:
        info=_source(db,cat,edition)
        clause=' FROM asset WHERE cat=? AND edition=? AND instr(lower(terms),lower(?))>0'
        args=(cat,edition,q.strip())
        total=db.execute('SELECT count(*)'+clause,args).fetchone()[0]
        rows=db.execute('SELECT brief'+clause+' ORDER BY rank,key LIMIT ? OFFSET ?',(*args,limit,offset))
        return dict(source=info,total=total,limit=limit,offset=offset,rows=[json.loads(r[0]) for r in rows])


def _details(db,cat,key):
    row=db.execute('SELECT data FROM physical WHERE cat=? AND key=?',(cat,_depot(key))).fetchone()
    if not row:
        raise ValueError('Unknown physical resource')
    return json.loads(row[0])


def inspect(cat,edition,key):
    with closing(open_readonly(DB)) as db:
        source=_source(db,cat,edition)
        row=db.execute('SELECT brief,uses FROM asset WHERE cat=? AND edition=? AND key=?',
                       (cat,edition,_depot(key))).fetchone()
        if not row:
            raise ValueError('Outside the gameplay resource cohort')
        return dict(source=source,asset=json.loads(row[0]),uses=json.loads(row[1]),**_details(db,cat,key))


def physical(cat,key,limit=30,offset=0):
    """Page all matching compiled import slots including their local owners."""
    _page(limit,offset)
    with closing(open_readonly(DB)) as db:
        source=_source(db,cat)
        info=_details(db,cat,key)
        rows=db.execute('SELECT data FROM occurrence WHERE cat=? AND key=? ORDER BY pid,slot LIMIT ? OFFSET ?',
                        (cat,_depot(key),limit,offset))
        return dict(source=source,limit=limit,offset=offset,total=info['compiledSlots'],
                    rows=[json.loads(r[0]) for r in rows],**info)

