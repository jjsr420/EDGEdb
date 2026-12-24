"""Inspect a private sidecar without altering the generic CR2W reader."""
from contextlib import closing
import json,zlib
from .storage import HOME,current,open_readonly
from .p4_consumers import _page,_depot

DB=HOME/'structures/repair-structures.sqlite'
VERSION='repair-structures-1'


def _source(db,cat):
    pins=dict(db.execute('SELECT * FROM metadata'))
    if cat not in ('stock25','stock251') or pins.get('version')!=VERSION or current(HOME,cat).stem!=cat+'-'+pins[cat]:
        raise ValueError('Unknown stock build or stale structure sidecar')
    return dict(catalog=cat,generation=pins['generation'],snapshot=pins[cat])


def search(cat,q='',limit=30,offset=0):
    _page(limit,offset)
    if not isinstance(q,str) or len(q)>256:
        raise ValueError('Invalid search string')
    with closing(open_readonly(DB)) as db:
        source=_source(db,cat)
        clause=""" FROM host JOIN summary USING(sha) WHERE cat=? AND
         instr(lower(key||' '||ifnull(name,'')||' '||root||' '||state),lower(?))>0"""
        total=db.execute('SELECT count(*)'+clause,(cat,q.strip())).fetchone()[0]
        rows=db.execute('SELECT key,name,sid,ordinal,root,sha,state,n,bytes,typed,payload'+clause+
                 ' ORDER BY typed DESC,sid,ordinal LIMIT ? OFFSET ?',(cat,q.strip(),limit,offset))
        return dict(source=source,total=total,limit=limit,offset=offset,rows=[dict(t)for t in rows])


def inspect(cat,key,sid=None,ordinal=None,offset=0,limit=50):
    _page(limit,offset)
    if (sid is None)!=(ordinal is None):
        raise ValueError('Select a physical archive and ordinal together')
    with closing(open_readonly(DB)) as db:
        source=_source(db,cat)
        rows=db.execute("""SELECT key,name,sid,ordinal,root,sha,state,n,bytes,typed,payload,stats
              FROM host JOIN summary USING(sha) WHERE cat=? AND key=? AND (? IS NULL OR (sid=? AND ordinal=?))
              ORDER BY sid,ordinal""",(cat,_depot(key),sid,sid,ordinal)).fetchall()
        if not rows:
            raise ValueError('Resource outside the structure repair cohort')
        if len(rows)>1:
            raise ValueError('Multiple providers. Select sid and ordinal.')
        host=dict(rows[0])
        stats=json.loads(host.pop('stats'))
        result=[]
        for start,page in db.execute('SELECT first,body FROM page WHERE sha=? AND first<? AND stop>? ORDER BY first',
                                (host['sha'],offset+limit,offset)):
            items=json.loads(zlib.decompress(page))
            result.extend(items[max(0,offset-start):offset+limit-start])
        return dict(source=source,asset=host,stats=stats,rows=result,total=host['n'],offset=offset,limit=limit)

