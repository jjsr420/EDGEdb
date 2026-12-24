"""Read-only Phase 4 contract. Decimal strings protect every external identifier."""
from contextlib import closing
from functools import lru_cache
import json
from pathlib import Path
import re
import zlib

from .storage import HOME, current, open_readonly

def _page_classifications(data):
    """Embed the relevant 2.51 briefs separately from the historical Phase 4 receipt."""
    stock=data.get('catalogs',{}).get('stock251')
    if not stock:
        return {}
    from .classification import overlay,brief_row
    view=overlay('stock251',stock['snapshot'])
    if not view or view[0]['generation']!=data['generation']:
        return {}
    keys=set()
    for edition in stock['gaps']['editions'].values():
        keys.update('tdb:'+row['id'] for row in edition['records'])
        keys.update(row['key'] for row in edition['assets'])
    keys.update(row['key'] for row in stock['providers']['physical']['examples'])
    keys.update(row['key'] for row in stock['followup']['materials']['missing'])
    return {key:brief_row(view[1][key]) for key in sorted(keys & view[1].keys())}


def _classify_missing(data,context,group):
    """Annotate unresolved targets without changing the cached studies or provider counts."""
    if context['catalog']!='stock251':
        return data
    from .classification import brief

    def annotate(row,key):
        evidence=brief(context['catalog'],context['snapshot'],key)
        return dict(row,classification=evidence) if evidence else row

    def target(row):
        if row.get('missing'):
            return annotate(row,'tdb:'+row['id'])
        if row.get('key') and row.get('providers')==0:
            return annotate(row,row['key'])
        return row

    if group=='record' and data['record'].get('missing'):
        data['record']=target(data['record'])
        if 'classification' in data['record']:
            data['classification']=data['record']['classification']
    if group in ('record','flat','fields','prefix'):
        for field in data.get('fields',()):
            if field.get('targets'):
                field['targets']=[target(row) for row in field['targets']]
    if group=='query':
        data['rows']=[target(row) for row in data['rows']]
    elif group in ('resolution','resolutions'):
        data['rows']=[annotate(row,'tdb:'+row['id']) for row in data['rows']]
    elif group in ('providers','consumers','fallbacks'):
        data['rows']=[annotate(row,row['key']) for row in data['rows']]
    elif group in ('consumer','fallback'):
        data['asset']=annotate(data['asset'],data['asset']['key'])
    elif group in ('provider','physical') or (group=='resource' and not data['providers']):
        return annotate(data,data['key'])
    return data


def page(data=None):
    from .hud import stylesheet
    if data is None:
        data=json.loads((HOME.parent/'planning/phase4.json').read_bytes())
    briefs=_page_classifications(data)
    if briefs:
        data=dict(data,classifications=briefs)
    text=json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(',',':')).replace('<','\\u003c')
    return Path(__file__).with_name('gameplay.html').read_text('utf8').replace('/*REVIEW*/',Path(__file__).with_name('p4_review.js').read_text('utf8')).replace('/*EXTENSIONS*/',Path(__file__).with_name('p4_compare.js').read_text('utf8')).replace('/*EXIT*/',Path(__file__).with_name('p4_exit.js').read_text('utf8')).replace('/*HUD*/',stylesheet()).replace('/*DATA*/',text)

from .p4_closure import GROUPS as CLOSURE_GROUPS
STUDY_GROUPS=CLOSURE_GROUPS|{'dispatch','fields','prefix','domains','domain','ownership','machines','state','context','consumers','consumer','changes','change','differences','lifecycle','execution','fallbacks','fallback','exception','depots'}
GROUPS=STUDY_GROUPS|{'records','record','flat','loose','resource','query','queries','symbols','symbol','conditions','condition','chain'}
METHODS=['schema','candidate','unassigned']

def identifier(name):
    raw=name.encode('utf8')
    if not raw or len(raw)>255:raise ValueError('Expected a valid TweakDB name')
    return (len(raw)<<32)+zlib.crc32(raw)

def decimal(key,bits=40):
    if not re.fullmatch('[0-9]{1,20}',key) or int(key)>=1<<bits:
        raise ValueError('Invalid decimal identifier')
    return int(key)

def term_key(key):
    return decimal(key) if key.isdecimal() else identifier(key)

def inputs(value):
    def strict(pairs):
        if len(dict(pairs))!=len(pairs):raise ValueError('Repeated scenario input')
        return dict(pairs)
    try:
        item=json.loads(value,object_pairs_hook=strict)
        if not isinstance(item,dict) or len(json.dumps(item,allow_nan=False))>32768:
            raise ValueError('Supply a JSON object of up to 32768 characters')
        return item
    except (RecursionError,json.JSONDecodeError):
        raise ValueError('Invalid scenario JSON') from None

def search(d,s,group,q,kind,limit,offset):
    params=[s]
    clause=' where s=?'
    if group=='records':
        source='owner'
        cols='k id,kind,name,at,n,extra'
        if kind:
            clause+=' and kind=?'
            params.append(kind)
        if q:
            clause+=' and (k=? or instr(lower(name),lower(?)) or instr(lower(kind),lower(?)))'
            params.extend([decimal(q) if q.isdecimal() else -1,q,q])
    elif group=='loose':
        source='directory'
        cols='k id,field name,at,g,i'
        clause+=' and src is null'
        if q:
            clause+=' and (k=? or instr(lower(field),lower(?)))'
            params.extend([decimal(q) if q.isdecimal() else -1,q])
    else:
        source='(select s,k,name,min(at)-case when min(idx)=0 then 12 else 0 end at,count(dst) members from membership where s=? group by s,k)'
        params.append(s)
        cols='k id,name,at,members'
        if q:
            clause+=' and (k=? or instr(lower(name),lower(?)))'
            params.extend([decimal(q) if q.isdecimal() else -1,q])
    sql=' from '+source+clause
    total=d.execute('select count(*)'+sql,params).fetchone()[0]
    rows=d.execute('select '+cols+sql+' order by name is null,name,k limit ? offset ?',params+[limit,offset])
    return dict(rows=[dict(r,id=str(r['id'])) for r in rows],total=total)

def tag(d,s,k):
    r=d.execute('select k,kind,name,at,n,extra from owner where s=? and k=?',(s,k)).fetchone()
    return dict(id=str(k),kind=r[1],name=r[2],at=r[3],schema=r[4],candidates=r[5]) if r else dict(id=str(k),missing=True)

def flat_info(d,src,s,row):
    _,key,owner,f,at,g,i,how=row
    data=src.execute('select p.kind,x.at,x.size,x.v from datum x join pool p using(s,g) where x.s=? and x.g=? and x.i=?',(s,g,i)).fetchone()
    if data is None:raise ValueError('Flat value absent from its pool; rebuild the gameplay index')
    typ,pos,size,v=data
    v=json.loads(v)
    info=dict(flat=str(key),owner=str(owner) if owner else None,field=f,method=METHODS[how],at=at,
              type=typ,value=v,valueAt=pos,size=size,pool=g,entry=i)
    if how==1:
        support=d.execute("""select hits,literalAt from evidence e join owner o on o.kind=e.kind and o.s=e.s
          where e.s=? and o.k=? and e.field=? and e.pool=?""",(s,owner,f,g)).fetchone()
        if support is None:raise ValueError('Candidate flat has no evidence row; rebuild the gameplay index')
        info['support']=dict(support)
    if typ.endswith(('CResource','TweakDBID')):
        refs=[]
        for ix,z in (enumerate(v) if isinstance(v,list) else [(None,v)]):
            if z=='0':continue
            if typ.endswith('CResource'):
                dst='depot:'+z
                r=d.execute('select name,n from provider where s=? and dst=?',(s,dst)).fetchone()
                target=dict(key=dst,name=r[0],providers=r[1])
            else:target=tag(d,s,int(z))
            refs.append(dict(target,index=ix))
        info['targets']=refs
    return info

def incoming(d,src,s,k,offset,limit):
    base=src.execute('select count(*) from reference where s=? and dst=?',(s,k)).fetchone()[0]
    extra=d.execute('select count(*) from supplement where s=? and dst=?',(s,k)).fetchone()[0]
    rows=[]
    for owner,field,ix in src.execute('select src,field,idx from reference where s=? and dst=? order by rowid limit ? offset ?',(s,k,limit,offset)):
        suffix=('.'+field).encode()
        flat=zlib.crc32(suffix,owner&0xffffffff)+(((owner>>32)+len(suffix))<<32)
        hit=d.execute('select at from directory where s=? and k=?',(s,flat)).fetchone()
        if hit is None:raise ValueError('Referenced flat absent from the directory; rebuild the gameplay index')
        at=hit[0]
        rows.append(dict(tag(d,s,owner),field=field,index=ix,flat=str(flat),at=at,method='schema'))
    for owner,field,ix,f,at in d.execute("""select a.src,a.field,a.idx,a.k,b.at from supplement a join directory b using(s,k)
            where a.s=? and a.dst=? order by a.rowid limit ? offset ?""",(s,k,limit-len(rows),max(0,offset-base))):
        row=tag(d,s,owner) if owner else {}
        rows.append(dict(row,field=field,index=ix,flat=str(f),at=at,method='candidate' if owner else 'unassigned'))
    return dict(incoming=rows,total=base+extra)

def record(d,src,s,k,offset,limit):
    rec=tag(d,s,k)
    body=incoming(d,src,s,k,offset,limit)
    rec['tags']=[dict(r) for r in d.execute('select at,v from marker where s=? and k=?',(s,k))]
    rec['queries']=[dict(r,id=str(r['id'])) for r in d.execute('select k id,name,idx,at from membership where s=? and dst=? order by at',(s,k))]
    columns=[]
    if 'missing' not in rec:
        definition=src.execute('select classHash,fields from definition where s=? and k=?',(s,k)).fetchone()
        if definition is None:raise ValueError('Record definition absent; rebuild the gameplay index')
        ch,blob=definition
        rec['classHash']=str(ch)
        columns=[(s,key,k,f,at,g,i,0) for f,key,at,g,i in json.loads(blob)]
        columns.extend(d.execute('select * from directory where s=? and src=? and method=1',(s,k)))
    return dict(body,record=rec,fields=[flat_info(d,src,s,c) for c in sorted(columns,key=lambda a:a[4])],
                inheritance='The cache stores effective values. An authored parent or inheritance order is unavailable.')

def lookup(d,src,s,group,key,offset,limit,path):
    if group=='resource':
        dst='depot:'+str(decimal(key.removeprefix('depot:'),64))
        total=d.execute('select count(*) from asset where s=? and dst=?',(s,dst)).fetchone()[0]
        rows=[]
        for row in d.execute("""select f.*,a.idx from asset a join directory f using(s,k)
            where a.s=? and a.dst=? order by a.rowid limit ? offset ?""",(s,dst,limit,offset)):
            val=tag(d,s,row['src']) if row['src'] else {}
            rows.append(dict(val,field=row['field'],index=row['idx'],flat=str(row['k']),at=row['at'],method=METHODS[row['method']]))
        with closing(open_readonly(path)) as stock:
            providers=[dict(r) for r in stock.execute("""select name archive,sid,ordinal,digest from providers p join sources u
                         on p.sid=u.id where k=? order by sid,ordinal""",(dst,))]
        return dict(key=dst,rows=rows,total=total,providers=providers)
    k=term_key(key)
    if group=='flat':
        row=d.execute('select * from directory where s=? and k=?',(s,k)).fetchone()
        if not row:raise ValueError('Flat ID absent in this cache')
        return dict(fields=[flat_info(d,src,s,row)])
    if group=='query':
        name,n,found=d.execute('select max(name),count(dst),count(*) from membership where s=? and k=?',(s,k)).fetchone()
        if not found:raise ValueError('No such query in this cache')
        rows=[dict(tag(d,s,r[0]),index=r[1],memberAt=r[2]) for r in d.execute(
            'select dst,idx,at from membership where s=? and k=? and dst is not null order by idx limit ? offset ?',(s,k,limit,offset))]
        return dict(id=str(k),name=name,total=n,rows=rows)
    return record(d,src,s,k,offset,limit)

@lru_cache(maxsize=5)
def _hypotheses(path,mtime):
    return json.loads(path.read_bytes())

def proposals(base,context,data):
    """Keep cross-class guesses out of canonical fields and traversal."""
    path=base.parent.parent/'planning/p4-sparse.json'
    proof=_hypotheses(path,path.stat().st_mtime_ns)
    cat=proof['catalogs'][context['catalog']]
    e=cat['editions'][context['edition']]
    if proof['generation']!=context['generation'] or cat['snapshot']!=context['snapshot'] or e['sha']!=context['sha']:
        raise ValueError('Stale sparse label study')
    if 'record' in data:
        return [m.copy() for m in e['matches'] if m['id']==data['record']['id']]
    return [m.copy() for m in e['matches'] if m['flat']==data['fields'][0]['flat']]

def actions(d,base,context,record_id):
    """Retain package order and all competing effectors on the selected item."""
    with closing(open_readonly(base/'p4-chain.sqlite')) as chain:
        pin=dict(chain.execute('select * from metadata'))
        src=chain.execute('select s,sha from source where cat=? and edition=?',(context['catalog'],context['edition'])).fetchone()
        if not src or pin['generation']!=context['generation'] or pin[context['catalog']]!=context['snapshot'] or src['sha']!=context['sha']:
            raise ValueError('Stale item graph')
        s=src['s']
        sid=d.execute('select s from source where cat=? and edition=?',(context['catalog'],context['edition'])).fetchone()[0]
        items=[]
        for row in chain.execute("""select e.event,e.idx,e.package,a.ordinal,a.effector,a.kind,a.prereq,a.status,a.nStats,a.nVFX
            from itemEvent e left join action a on a.s=e.s and a.item=e.item and a.event=e.event and a.idx=e.idx and a.package=e.package
            where e.s=? and e.item=? order by e.event,e.idx,a.ordinal""",(s,int(record_id))):
            entry=dict(row)
            for k in ('package','effector','prereq','status'):
                if entry[k]:entry[k]=tag(d,sid,entry[k])
            items.append(entry)
        return items

def gameplay(path,catalog,group='records',edition='ep1',key='',q='',kind='',limit=30,offset=0,scenario='{}'):
    if catalog not in ('stock25','stock251') or edition not in ('base','ep1') or group not in GROUPS:
        raise ValueError('Select a stock build, edition and gameplay operation')
    if not (0<limit<=100 and 0<=offset<=10_000_000) or any(len(v)>256 or '\0' in v for v in (q,key,kind)):
        raise ValueError('Invalid page or search term')
    if path!=current(HOME,catalog):raise ValueError('Unpinned gameplay catalog')
    base=path.parent/'structures'
    with closing(open_readonly(base/'p4-records.sqlite')) as d, closing(open_readonly(base/'selection-equipment.sqlite')) as src:
        pins=dict(d.execute('select * from metadata'))
        active=json.loads((base/'current.json').read_bytes())
        source=d.execute('select s,file,sha,script from source where cat=? and edition=?',(catalog,edition)).fetchone()
        if not source or pins!=dict(src.execute('select * from metadata')) or pins['generation']!=active['generation'] or path.stem!=catalog+'-'+pins[catalog]:
            raise ValueError('Outdated gameplay index')
        s,file,digest,script=source
        if digest!=src.execute('select sha from source where s=?',(s,)).fetchone()[0]:raise ValueError('Stale gameplay cache')
        context=dict(catalog=catalog,snapshot=pins[catalog],edition=edition,generation=pins['generation'],sha=digest,cache=file,scriptSha=script)
        if group in STUDY_GROUPS:
            data={}
        elif group in {'records','loose','queries'}:
            data=search(d,s,group,q,kind,limit,offset)
        elif group in {'symbol','symbols'}:
            from . import p4_scripts
            data=p4_scripts.detail(catalog,decimal(key,32),limit,offset) if group=='symbol' else p4_scripts.search(catalog,q,limit,offset)
            if data['sha256']!=script:raise ValueError('Stale script file')
        elif group in {'conditions','condition','chain'}:
            from . import p4_conditions,p4_chain
            if group=='chain':data=p4_chain.evaluate(catalog,edition,inputs(scenario))
            elif group=='conditions':data=p4_conditions.search(catalog,edition,q,limit,offset)
            else:data=p4_conditions.evaluate(catalog,edition,key,inputs(scenario))
            if any(context[k]!=v for k,v in data['source'].items() if k in context):raise ValueError('Stale condition graph')
        else:data=lookup(d,src,s,group,key,offset,limit,path)
        if group in ('record','flat'):
            data['hypotheses']=proposals(base,context,data)
        if group=='record':
            data['actions']=actions(d,base,context,data['record']['id'])
        if (group=='record' and data['record'].get('missing')) or (group=='resource' and not data['providers']):
            evidence=base.parent.parent/'planning/p4-gaps.json'
            gaps=_hypotheses(evidence,evidence.stat().st_mtime_ns)
            stock=gaps['catalogs'][catalog]
            proof=stock['editions'][edition]
            if stock['snapshot']!=pins[catalog] or gaps['generation']!=pins['generation'] or proof['sha']!=digest:
                raise ValueError('Stale gameplay gap evidence')
            data['gapEvidence']=next((r for r in proof['records'] if r['id']==data['record']['id']),None) if group=='record' else next(
                (r for r in proof['assets'] if r['key']==data['key']),None)
        if group in STUDY_GROUPS|{'flat','record','resource'}:
            from .p4_review import review
            data=review(base,d,src,s,context,group,data,key,q,kind,limit,offset)
        data=_classify_missing(data,context,group)
        return dict(data,source=context,group=group,limit=limit,offset=offset)
