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


# Exact historical overlay SHA-256, verified public file SHA-256 and edition.
# Ten files changed only their schema prefix. Five public receipts also omit
# private observations or local details. Never normalize arbitrary input bytes.
_PUBLIC_SOURCES = {
    'lipsync-twins': (
        'aeeb9a3f61944cd44657977af09c58484a810532ac973cf7e3af959bfa3f1ef6',
        'ff01ec88de6bc10fdb56226b915d06cdc7aed877e12a5f39260690060388e5cc', 'schema-prefix-rename'),
    'owner-close-2026-12-23': (
        '8b3aedb6e9c6024db036721988666f3772a6faee0876918de9e1a6ac7419d4ea',
        '18edec77216f4045dbe2670f432737a2fda069b558af9c92cc3d0ffb25b8e0be', 'redacted-public-copy'),
    'p4-r1-atlas-consumers': (
        'd1d6f993adb21905744daed3400d94307d590791e92f53dddfdff0d8dce0268b',
        'cb03f72922fbd3003212485f757c22e4a6e3d89910ae51c4b0172c02501ffbc7', 'schema-prefix-rename'),
    'p4-r1-atlas-observation': (
        '0103db85c6986a13eeb6ba0bc6712f6dc66a9e5bb8acef1332d7cd30b3fdfb71',
        '769d914340d49bb969095c1dd6fdf26d12de4597b497c309418d6b55edea8bb0', 'redacted-public-copy'),
    'p4-r1-lipsync-observation': (
        'acf61d9f846143499ec14ec8d3b69bbf70e9c7f75b8d2620ec11c329ab66ba1f',
        'f2ab61287d434601b13831b3bb748f2742b3c51ed3efa4477cce1678d67329fa', 'redacted-public-copy'),
    'p4-r1-material-sweep': (
        '39a4ae506dc1239f6516824e7d8016e3916641caab3b83b3e5174b16fe2c9fa4',
        '3077d829864664af8884ee45d6939c51e463985496c46d7beee9bdc883467a47', 'redacted-public-copy'),
    'p4-r1-proxy-gates': (
        'd7c14b3ddc4845de5193d511e47de7863f39b14a95ad92ab52edc0eacabaad77',
        '828c73241809546f0876fd63ed8b5dc75fe2eb320ebb74145e760494ffb91fb7', 'redacted-public-copy'),
    'trace-anims-selection': (
        'a7bbf31565a2d839b19bb92dee34901d228014b0dd6193f8ce40687bea7f947c',
        '687de7917b95369000e174fb1e70fd5634f3fabf3debb322254475df6186b04b', 'schema-prefix-rename'),
    'trace-appearances': (
        '7182fcc058a72eeed23ca8ae7de733e360e3e6a50df903cf0255f300a91e7ca9',
        '00618d3fb4338e5c5cbf9679a2fe3b61c223a8b35d2f41252de54cb918897105', 'schema-prefix-rename'),
    'trace-cache-refs': (
        'e47e1dc6653a68e89cff66c24ecb11b580367a4565d0d19ebceee6710a8d0fb1',
        '383d0ef7daadd3b0c2f3f6856d86deba587747ea2a5942882df8f3a1e025d7d5', 'schema-prefix-rename'),
    'trace-inkatlas': (
        'ef0fe2cbce69c8480435a4746bd34bd4e54e2fafb45a440e9d96d2e4276bf6c4',
        '36f1b0be039526f3d34e4c66d91a2acd571b0fc9254f63730ade9c62ee624a94', 'schema-prefix-rename'),
    'trace-mesh-proxies': (
        '31b64b0f9a20b025e93be3a86dffb375516075644c6d9c079135c3b1d8c13d3a',
        '801132e348fd03be3451550fe0355670e47657beb6880c1c86dd855bbf84ebef', 'schema-prefix-rename'),
    'trace-parent-materials': (
        'd080b2ada048bc1d36aea16aef11458a6e21aa095e0c97a1c5df9af2f77daf80',
        '5b6b049794c8dcc6900773baa2fee3d5b93630dbe7736c1fa3d25376072ba174', 'schema-prefix-rename'),
    'trace-remaining': (
        'c3a00d82835faba3593701e319c196539cfc88a1ffffbdbe03c69d47eb5a3e4e',
        '5f2e8fbe423f58d6b455e03c43a8b109a9ddaca06dbdb0bcbc8c63859ecef6f5', 'schema-prefix-rename'),
    'trace-widgetdeps': (
        'd93fb09f5cac6f66d022097a7988ca26eca72a286fdeedf9154cc2490cc51c52',
        '3bd13597edd0b4288e37cd964a587616388a87cd58f46d04bd106877c1a74a5d', 'schema-prefix-rename'),
}


@lru_cache(7)
def _parse_source(payload):
    return json.loads(payload)


def _source(name,digest,provenance=None):
    # Cache only parsing. A previously valid path can be overwritten in place.
    payload=(PLAN/(name+'.json')).read_bytes()
    actual=sha256(payload).hexdigest()
    if actual!=digest:
        public=_PUBLIC_SOURCES.get(name)
        if not public or public[:2]!=(digest,actual):
            raise ValueError('Classification evidence changed. Rebuild the overlay.')
        if provenance is not None:
            provenance[name]=dict(edition=public[2],historicalSha256=digest,publicSha256=actual)
    return _parse_source(payload)


def detail(row,data,source=None):
    """One self-contained record, with the names and edge data needed to decode the route."""
    provenance={}
    if source is None:
        def source(name):return _source(name,data['sources'][name]['sha256'],provenance)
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
        elif name in ('p4-r1-atlas-observation','p4-r1-proxy-gates',
                      'p4-r1-material-sweep','p4-r1-lipsync-observation'):
            # Keep a publication summary distinct from the original witness's words.
            note='ownerNote' if 'ownerNote' in item else 'visualSummary'
            proof[name]={k:item[k] for k in ('reason','session','outcome','ownerVerdict',note)}
            if note=='visualSummary' and not (isinstance(item[note],str) and item[note].strip()):
                raise ValueError('Invalid visual summary in classification evidence')
        else:proof[name]=item['byID'][row['key']]
    result=dict(row,evidence=proof)
    if provenance:result['evidenceProvenance']=provenance
    return result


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
        for name,pin in r.get('evidenceProvenance',{}).items():
            lines.append(f"Public evidence · {name} · {pin['edition']} · "
                         f"public SHA-256 {pin['publicSha256']} · historical SHA-256 {pin['historicalSha256']}")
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
