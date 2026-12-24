"""Search stored Ink library items and walk the handle path to each controller."""
from contextlib import closing
import json
from .storage import open_readonly
from .repairs import FOLDER,PLAN
from .query import typed


def inspect(header,q,key,kind,limit,offset):
    cat=header['catalog']
    raw=json.loads((PLAN/'resolve-widgets.json').read_bytes())
    if raw['generation']!=header['generation'] or raw['catalogs'][cat]['snapshot']!=header['snapshot']:
        raise ValueError('Stale widget report')
    if kind not in ('','both','different','inline'):
        raise ValueError('Choose both, different or inline')
    data=raw['catalogs'][cat]
    with closing(open_readonly(FOLDER/'resolve-widgets.sqlite')) as db:
        if db.execute('SELECT count(*) FROM hosts WHERE cat=?',(cat,)).fetchone()[0]!=data['counts']['files']:
            raise ValueError('Stale widget staging')
        sql="""SELECT h.k,h.path,h.sid,h.ordinal,i.item,i.name,i.at,i.buffer,i.authored,i.compiled
                 FROM hosts h JOIN items i USING(sha) WHERE h.cat=?"""
        params=[cat]
        if key:
            sql+=' AND h.k=?'
            params.append(typed(key))
        if q:
            sql+=''' AND (instr(lower(h.path),lower(?)) OR instr(lower(i.name),lower(?)) OR
                EXISTS(SELECT 1 FROM controllers c WHERE c.sha in (i.authored,i.compiled)
                   AND instr(lower(c.kind),lower(?))))'''
            params.extend([q]*3)
        if kind=='inline':
            sql+=' AND i.compiled IS NULL'
        elif kind=='both':
            sql+=' AND i.compiled IS NOT NULL'
        changed={(x['key'],x['item']) for x in data['different']}
        rows=[]
        count=0
        for record in db.execute(sql+' ORDER BY h.sid,h.ordinal,i.item',params):
            item=dict(record)
            different=(item['k'],item['item']) in changed
            if kind=='different' and not different:
                continue
            count+=1
            if not offset<count<=offset+limit:
                continue
            item['differentClasses']=different
            for key in ('authored','compiled'):
                sha=item[key]
                if not sha:
                    continue
                capture=dict(db.execute('SELECT sha,form,bytes,objects,edges,imports FROM captures WHERE sha=?',(sha,)).fetchone())
                capture['bindings']=[]
                for row in db.execute('SELECT owner,src,field,at,dst,kind,start,trace FROM controllers WHERE sha=? ORDER BY at',(sha,)):
                    entry=dict(row)
                    entry['trace']=json.loads(entry['trace'])
                    capture['bindings'].append(entry)
                item[key]=capture
            rows.append(item)
    return dict(header,total=count,rows=rows)
