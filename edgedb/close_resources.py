"""Read-only gameplay path proposals and field comparisons from the offline report."""
from contextlib import closing
from pathlib import Path
import json

from .storage import open_readonly
from .p4_providers import DB,_source
from .p4_consumers import _depot,_page

REPORT=Path(__file__).resolve().parents[1]/'planning/close-resources.json'


def _read(cat,edition):
    with closing(open_readonly(DB)) as db:
        source=_source(db,cat,edition)
    data=json.loads(REPORT.read_bytes())
    catalog=data['catalogs'].get(cat,{})
    section=catalog.get('editions',{}).get(edition)
    if (data.get('version')!='close-resources-1' or data.get('generation')!=source['generation']
        or catalog.get('snapshot')!=source['snapshot'] or not section or section.get('sha')!=source['sha']):
        raise ValueError('Stale gameplay spelling report')
    return source,section


def search(cat,edition,q='',limit=30,offset=0):
    """Search the original labels and keys, candidate paths and supplied peer names."""
    _page(limit,offset)
    if not isinstance(q,str) or len(q)>256:
        raise ValueError('Invalid resource search')
    source,data=_read(cat,edition)
    needle=q.strip().casefold()
    result=[]
    for row in data['rows']:
        names=sorted({u['label'] for u in row['uses']})
        endings=[v['ending'] for v in row['endings']]
        state='candidate' if row['paths'] else 'ending only' if endings else 'open'
        links=[p for item in row['comparisons'] for p in item['peers']]
        peers=[data['bindings'][p['ref']] for p in links]
        terms=[row['key'],state,*names,*row['paths'],*endings]
        for p in peers:
            terms.extend([p['name'] or '',p['key'],*p['paths']])
        if not any(needle in text.casefold() for text in terms):
            continue
        result.append(dict(key=row['key'],labels=names,state=state,paths=list(row['paths']),
                           endings=endings,uses=len(row['uses']),links=len(links),
                           exact=sum(not p['differences'] for p in links)))
    return dict(source=source,counts=data['counts'],limit=limit,offset=offset,total=len(result),
                rows=result[offset:offset+limit])


def inspect(cat,edition,key,limit=30,offset=0):
    """Page the peer links and retain every original use, including uses with no peers."""
    _page(limit,offset)
    source,data=_read(cat,edition)
    key=_depot(key)
    row=next((v for v in data['rows'] if v['key']==key),None)
    if row is None:
        raise ValueError('Outside the prior unspelled resource set')
    comparisons=[]
    links=[]
    for i,record in enumerate(row['comparisons']):
        peers=record.pop('peers')
        comparisons.append(dict(record,links=len(peers)))
        for peer in peers:
            links.append(dict(use=i,differences=peer['differences'],binding=data['bindings'][peer['ref']]))
    return dict(source=source,key=key,providers=[],uses=row['uses'],paths=row['paths'],
                endings=row['endings'],comparisons=comparisons,total=len(links),
                limit=limit,offset=offset,rows=links[offset:offset+limit])
