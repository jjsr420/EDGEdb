"""Versioned offline classification overlay. Provider resolution always remains independent."""
from functools import lru_cache
from contextlib import closing
from hashlib import sha256
import json
from .storage import ROOT,open_readonly

PLAN=ROOT/'planning'
OUT=PLAN/'classifications.json'
CAT='stock251'
LABELS={'missing':'Physically missing','compiled':'Compiled counterpart available',
        'conditional':'Conditional alternative available','handled':'Handled lookup failure',
        'class':'Class field storage','risk':'Potentially broken dependency',
        'metadata':'Retained metadata','unexplained':'Unexplained',
        'closed':'Established'}
PRIORITY=('closed','class','risk','compiled','conditional','handled','metadata','unexplained','missing')


def classify(flags,record=False):
    values=set(flags)
    if (values-LABELS.keys() or ('class' in values and not record) or
        ('missing' in values and record) or ('metadata' in values and record)):
        raise ValueError('Invalid evidence classification')
    if 'closed' in values and values-{'closed','missing','risk','unexplained','conditional','handled','compiled','metadata'}:
        raise ValueError('Invalid evidence classification')
    if not record:values.add('missing')
    if not values-{'missing'}:values.add('unexplained')
    if 'unexplained' in values and values-{'unexplained','missing'}:
        raise ValueError('Conflicting classification')
    return dict(primary=next(k for k in PRIORITY if k in values),flags=[k for k in LABELS if k in values])


def queue(row):
    flags=set(row['flags'])
    if 'closed' in flags:return 'explained'
    if 'unexplained' in flags:return 'unexplained'
    if 'risk' not in flags:return 'explained'
    return 'mixed' if flags & {'conditional','handled','compiled'} else 'priority'


def brief_row(row):
    return dict(key=row['key'],primary=row['primary'],flags=list(row['flags']),
                labels=[LABELS[x] for x in row['flags']],reason=row['reason'])


@lru_cache(1)
def _load(stamp):
    data=json.loads(OUT.read_bytes())
    if data['catalog']!=CAT or data['schema']!='edgedb.classifications.1' or data['labels']!=LABELS:
        raise ValueError('Unsupported classification overlay')
    rows={r['key']:r for r in data['resources']+data['records']}
    if len(rows)!=len(data['resources'])+len(data['records']):raise ValueError('Duplicate classification key')
    return data,rows


def overlay(catalog,snapshot):
    if catalog!=CAT:return None
    try:stat=OUT.stat()
    except FileNotFoundError:return None
    data,rows=_load((stat.st_mtime_ns,stat.st_size))
    return (data,rows) if data['snapshot']==snapshot else None


def brief(catalog,snapshot,key):
    view=overlay(catalog,snapshot)
    if view and key in view[1]:return brief_row(view[1][key])


@lru_cache(7)
def _source(name,digest):
    payload=(PLAN/(name+'.json')).read_bytes()
    if sha256(payload).hexdigest()!=digest:raise ValueError('Classification evidence changed. Rebuild the overlay.')
    return json.loads(payload)


def detail(row,data,source=None):
    """One self-contained record, with the names and edge data needed to decode the route."""
    if source is None:
        def source(name):return _source(name,data['sources'][name]['sha256'])
    proof={}
    for name in row['studies']:
        item=source(name)
        if name=='classify-imports':
            trace=item['byID'][row['key']]
            steps=[[step,*item['edges'][step]] for step in trace['route']]
            files={s[1] for s in trace['slots']}
            keys={s[0] for s in trace['slots']}|{s[1] for s in steps}
            roles={f[-1] for s in trace['slots'] for f in s[-1]}
            proof[name]=dict(trace,route=steps,columns=item['columns'],
                  owners={k:item['owners'].get(k) for k in sorted(keys)},
                  archives={s['id']:s['name'] for s in item['archives'] if s['id'] in files},
                  roles=[item['roles'][i] for i in sorted(roles)])
        elif name=='fresh-install':
            proof[name]=next(x for x in item['vendor'] if x['key']==row['key'])
        elif name=='re-record-lookup':
            proof[name]=next(x for x in item['targets'] if x['id']==row['id'])
        elif name=='fresh-records':
            proof[name]={ed:next(x for x in info['rows'] if x['id']==row['id'])
                         for ed,info in item['editions'].items()}
        elif name=='trace-remaining' and row['group']=='records':
            proof[name]=item['recordsByID'][row['key']]
        elif name=='owner-close-2026-12-23':
            proof[name]={k:item[k] for k in ('decision','verbatimOrder','closedBy','closedOn','scope') if k in item}
        elif name in ('p4-cpo-items','p4-triage-findings'):
            proof[name]=next(x for x in item['records'] if x['id']==row['id'])
        elif name=='p4-r1-atlas-consumers':
            proof[name]={k:item[k] for k in ('reason','consumerTitles') if k in item}
        elif name=='p4-r1-atlas-observation':
            proof[name]={k:item[k] for k in ('reason','session','outcome','ownerVerdict','ownerNote')}
        elif name=='p4-r1-proxy-gates':
            proof[name]={k:item[k] for k in ('reason','session','outcome','ownerVerdict','ownerNote')}
        elif name=='p4-r1-material-sweep':
            proof[name]={k:item[k] for k in ('reason','session','outcome','ownerVerdict','ownerNote')}
        elif name=='p4-r1-lipsync-observation':
            proof[name]={k:item[k] for k in ('reason','session','outcome','ownerVerdict','ownerNote')}
        else:proof[name]=item['byID'][row['key']]
    return dict(row,evidence=proof)


def search(path,catalog,*,q='',key='',flag='',kind='',group='resources',review='',limit=40,offset=0):
    from .query import read_info,typed
    if review and review not in ('open','priority','mixed','unexplained','explained'):raise ValueError('Unknown review queue')
    if flag and flag not in LABELS:raise ValueError('Unknown classification')
    if group not in ('resources','records','all') or not 1<=limit<=200 or not 0<=offset<=2**31-1 or len(q)>512 or len(kind)>100:
        raise ValueError('Invalid classification filters')
    with closing(open_readonly(path)) as db:info=read_info(db)
    view=overlay(catalog,info['snapshot'])
    if not view or catalog!=info['id'] or info.get('build')!=view[0]['build']:
        raise ValueError('Classifications require the matching stock251 snapshot')
    data,index=view
    result={k:data[k] for k in ('schema','catalog','snapshot','generation','scope','counts','labels','sources')}
    if key:
        if group=='records' and key.isdecimal():key='tdb:'+key
        if key.startswith('tdb:'):
            value=key[4:]
            if not value.isascii() or not value.isdecimal() or len(value)>20 or int(value)>=2**64:
                raise ValueError('Expected a decimal TweakDB identifier')
            target=key
        elif group=='records':target=next((r['key'] for r in data['records'] if r['path']==key),'')
        else:target=typed(key)
        row=index.get(target)
        rows=[row] if row else []
        if target.startswith('tdb:'):group='records'
    else:rows=data['resources']+data['records']
    words=q.casefold().split()
    def include(r):
        if group!='all' and group!=r['group']:return False
        if review and (r['review']=='explained' if review=='open' else r['review']!=review):return False
        if flag and flag not in r['flags'] or kind and kind!=r['kind']:return False
        if not words:return True
        text=' '.join((r['key'],r['path'] or '',r['kind'],r['reason'],r.get('owner') or '',r.get('field') or '')).casefold()
        return all(w in text for w in words)
    hits=[r for r in rows if include(r)]
    page=hits[offset:offset+limit]
    if key:page=[detail(r,data) for r in page]
    return dict(result,total=len(hits),offset=offset,matches=page,
                nextOffset=offset+limit if offset+limit<len(hits) else None)


def report(result):
    noun='match' if result['total']==1 else 'matches'
    lines=['# EDGEdb · 2.51 reference classifications','',result['scope'],'',
           f"{result['total']:,} {noun} · {len(result['matches']):,} in this page"]
    for r in result['matches']:
        lines.extend(['','## '+(r.get('path') or r['key']),r['key']+' · '+r['pathBasis'],
                      ' · '.join(LABELS[k] for k in r['flags']),r['reason']])
        if r.get('owner'):lines.append('Owner · '+r['owner'])
        if r.get('field'):lines.append('Field · '+r['field'])
        trace=r.get('evidence',{}).get('classify-imports')
        if trace:
            lines+=['','Source chain']+['- '+(trace['owners'].get(src) or src) for _,src,_ in trace['route']]
            lines+=['- '+(r.get('path') or r['key'])]
            for src,sid,n,pos,at,flag,bindings in trace['slots']:
                lines.append(f"Archive {sid} · row {n} · import {pos} · byte {at} · flag {flag}")
                lines+= [f"- Object {chunk} · {obj}.{field} · byte {byte}" for chunk,obj,field,byte,_ in bindings]
    return '\n'.join(lines)+'\n'


def annotate(page,index):
    """Attach only IDs present on this page. Never mutate consumer-specific selection fields."""
    if not index:return page
    found={}
    def visit(x):
        if isinstance(x,dict):
            for v in x.values():visit(v)
        elif isinstance(x,(list,tuple)):
            for v in x:visit(v)
        elif isinstance(x,str) and x.startswith('depot:') and x in index:
            found[x]=brief_row(index[x])
    visit(page)
    if found:
        page['referenceClassifications']=found
        if isinstance(page.get('report'),str):
            page['report']+='\n\n## Reference classifications\n\n'+'\n'.join(
                '- '+k+' · '+' · '.join(r['labels'])+' · '+r['reason'] for k,r in found.items())+'\n'
    return page
