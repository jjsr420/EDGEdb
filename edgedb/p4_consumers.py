"""Read-only views of stock asset consumers, signatures and field traces."""
from contextlib import closing
import json
from .storage import HOME, current, open_readonly

DB = HOME/'structures/p4-consumers.sqlite'
VERSION = 'p4-consumers-1'
ROLES = ('owner','selection','reference')
COLS = 'key,name,label,uses,owners,roots,queries,scripts,archives,state,consumers,characters,selectors,signals'


def _source(db,cat,edition):
    pins=dict(db.execute('SELECT * FROM metadata'))
    row=db.execute('SELECT s,sha FROM source WHERE cat=? AND edition=?',(cat,edition)).fetchone()
    if not row:
        raise ValueError('Unknown gameplay cache')
    if pins['version']!=VERSION or current(HOME,cat).stem!=cat+'-'+pins[cat]:
        raise ValueError('Stale consumer index')
    return row['s'],dict(catalog=cat,edition=edition,generation=pins['generation'],snapshot=pins[cat],sha=row['sha'])


def _page(limit,offset):
    if type(limit) is not int or type(offset) is not int or not 1<=limit<=200 or not 0<=offset<=1000000:
        raise ValueError('Expected limit 1–200 and offset 0–1000000')


def _depot(key):
    if not isinstance(key,(str,int)):
        raise ValueError('Expected a depot ID')
    number=str(key).removeprefix('depot:')
    if not (number.isascii() and number.isdecimal() and len(number)<=20 and 0<int(number)<2**64):
        raise ValueError('Expected an unsigned depot ID')
    return 'depot:'+str(int(number))


def search(cat,edition,q='',limit=30,offset=0):
    _page(limit,offset)
    if not isinstance(q,str) or len(q)>256:
        raise ValueError('Invalid search string')
    with closing(open_readonly(DB)) as db:
        s,source=_source(db,cat,edition)
        clause=' FROM asset WHERE s=? AND instr(lower(terms),lower(?))>0'
        args=(s,q.strip())
        total=db.execute('SELECT count(*)'+clause,args).fetchone()[0]
        rows=db.execute('SELECT '+COLS+clause+' ORDER BY roots DESC,archives DESC,uses DESC,key LIMIT ? OFFSET ?',
                        (*args,limit,offset))
        return dict(source=source,total=total,rows=[dict(r) for r in rows],limit=limit,offset=offset)


def _decode(db,s,path):
    keys=json.loads(path)
    if not keys:
        return []
    rows={edge:json.loads(data) for edge,data in db.execute(
          'SELECT edge,data FROM step WHERE s=? AND edge IN ('+','.join('?'*len(keys))+')',(s,*keys))}
    return [rows[k] for k in keys]


def _row(db,s,row):
    result=dict(row)
    result['steps']=_decode(db,s,result.pop('path'))
    result['id']=str(result['id'])
    result['evidence']=json.loads(result['evidence'])
    return result


def inspect(cat,edition,key,limit=30,offset=0,role=''):
    """All current record consumers. Select one reproducible shortest route per start record."""
    _page(limit,offset)
    depot=_depot(key)
    if role and role not in ROLES:
        raise ValueError('Choose owner, selection or reference')
    with closing(open_readonly(DB)) as db:
        s,source=_source(db,cat,edition)
        row=db.execute('SELECT '+COLS+',data FROM asset WHERE s=? AND key=?',(s,depot)).fetchone()
        if not row:
            raise ValueError('Depot ID is outside the missing resource cohort')
        asset=dict(row)
        details=json.loads(asset.pop('data'))
        clause=" FROM consumer WHERE s=? AND key=? AND (?='' OR role=?)"
        args=(s,depot,role,role)
        total=db.execute('SELECT count(*)'+clause,args).fetchone()[0]
        rows=db.execute('SELECT id,name,kind,role,depth,path,evidence'+clause+
                        ' ORDER BY rank,depth,name,id LIMIT ? OFFSET ?',(*args,limit,offset))
        return dict(source=source,asset=asset,total=total,limit=limit,offset=offset,rows=[_row(db,s,r) for r in rows],**details)

