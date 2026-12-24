"""Pinned, paged symbol, caller, target and field lookup for REDS v14 caches."""
from contextlib import contextmanager, closing
import json
from .storage import HOME, current, open_readonly

DB = HOME/'structures'/'p4-scripts.sqlite'
VERSION = 'p4-scripts-1'


@contextmanager
def graph(cat):
    if cat not in ('stock25','stock251'):
        raise ValueError('Unknown script catalog')
    with closing(open_readonly(DB)) as db:
        meta = dict(db.execute('SELECT key,value FROM metadata'))
        active = json.loads((DB.parent/'current.json').read_bytes())
        if (meta['version'] != VERSION or meta['generation'] != active['generation'] or
                active['catalogs'][cat]['snapshot'] != meta[cat] or
                current(HOME,cat).stem != cat+'-'+meta[cat]):
            raise ValueError('Script graph is out of date')
        yield db, dict(catalog=cat,snapshot=meta[cat],generation=meta['generation'],sha256=meta[cat+'Sha256'])


def _page(limit,offset):
    if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or not 0 <= offset <= 10_000_000:
        raise ValueError('Invalid script page')


def _row(r):
    result = dict(r)
    for key in ('native','callback'):
        result[key] = bool(result[key])
    return result


def search(cat, q='', limit=50, offset=0):
    """Symbol names and signatures. Prefix a literal ID with tweak: or resource: for callers."""
    _page(limit,offset)
    if not isinstance(q,str) or len(q)>256 or '\0' in q:
        raise ValueError('Invalid script query')
    q = q.strip()
    prefix, _, value = q.partition(':')
    with graph(cat) as (db,result):
        params = [cat]
        if prefix in ('tweak','resource') and ':' in q:
            if not value.isascii() or not value.isdecimal() or len(value)>20:
                raise ValueError('Expected a decimal ID')
            where = 'id IN (SELECT src FROM literal WHERE cat=? AND kind=? AND key=?)'
            params.extend([cat,prefix,value])
        elif q:
            where = "instr(lower(owner||'.'||signature),lower(?)) OR instr(lower(name),lower(?))"
            params.extend([q,q])
        else:
            where = "kind='function'"
        sql = ' FROM symbol WHERE cat=? AND ('+where+')'
        total = db.execute('SELECT count(*)'+sql,params).fetchone()[0]
        rows = db.execute('SELECT *'+sql+' ORDER BY id LIMIT ? OFFSET ?',params+[limit,offset])
        return dict(result,total=total,rows=[_row(r) for r in rows],limit=limit,offset=offset,query=q)


def site(db, cat, row):
    targets = db.execute("""SELECT s.* FROM candidate c JOIN symbol s ON s.cat=c.cat AND s.id=c.dst
                            WHERE c.cat=? AND c.at=? ORDER BY c.dst""",(cat,row['at']))
    return dict(row,candidates=[_row(s) for s in targets])


def detail(cat, id, limit=50, offset=0):
    """Every array uses the same offset except the complete per-site candidate list."""
    _page(limit,offset)
    if type(id) is not int or not 0<id<2**32:
        raise ValueError('Expected a positive symbol ID')
    with graph(cat) as (db,result):
        sym = db.execute('SELECT * FROM symbol WHERE cat=? AND id=?',(cat,id)).fetchone()
        if not sym:
            raise ValueError('No such script symbol in this build')
        result.update(symbol=_row(sym),totals={},offset=offset,limit=limit)
        def add(key,sql,order,convert=_row):
            params = cat,id
            result['totals'][key] = db.execute('SELECT count(*) FROM ('+sql+')',params).fetchone()[0]
            rows = db.execute(sql+' ORDER BY '+order+' LIMIT ? OFFSET ?', (*params,limit,offset))
            result[key] = [convert(r) for r in rows]
        add('calls','SELECT * FROM site WHERE cat=? AND src=?','at', lambda r:site(db,cat,r))
        add('callers',"""SELECT s.*,t.at AS site,t.kind AS mode,t.evidence,t.retained FROM candidate c
                JOIN site t ON t.cat=c.cat AND t.at=c.at JOIN symbol s ON s.cat=t.cat AND s.id=t.src
                WHERE c.cat=? AND c.dst=?""",'c.at')
        add('members','SELECT * FROM symbol WHERE cat=? AND parent=?','id')
        add('overrides','SELECT * FROM symbol WHERE cat=? AND base=?','id')
        add('constants','SELECT * FROM literal WHERE cat=? AND src=?','at',dict)
        if sym['kind'] == 'field':
            add('fields',"""SELECT s.*,a.at AS site,a.access FROM access a
                JOIN symbol s ON s.cat=a.cat AND s.id=a.src WHERE a.cat=? AND a.field=?""",'a.at')
        else:
            add('fields',"""SELECT s.*,a.at AS site,a.access FROM access a
                JOIN symbol s ON s.cat=a.cat AND s.id=a.field WHERE a.cat=? AND a.src=?""",'a.at')
        return result
