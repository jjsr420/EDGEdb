"""Publish a private, offline reader from the two checked stock catalogs."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.hud import stylesheet
from edgedb.storage import HOME,current
from edgedb.smart import require

ART=ROOT/'artifacts'


def load(name,state):
    raw=(ART/(name+'.json')).read_bytes()
    data=json.loads(raw)
    receipt=json.loads((ROOT/'planning'/(name+'.json')).read_text('utf8'))
    require(data['generation']==receipt['generation']==state['generation'],'Different structural generations')
    if receipt.get('detailsSha256'):
        require(sha256(raw).hexdigest()==receipt['detailsSha256'],'Mismatched '+name+' detail digest')
    for catalog in ('stock25','stock251'):
        record=data['catalogs'][catalog]
        summary=receipt['catalogs'][catalog]
        require(record['snapshot']==summary['snapshot']==state['catalogs'][catalog]['snapshot'] and
                current(HOME,catalog).stem==catalog+'-'+record['snapshot'],'Stale '+name+' snapshot')
        rows=record['rows']
        if name=='animation-analysis':
            require(len(rows)==summary['externalProperties'] and
                    sum(r['points'] for r in rows)==summary['externalPoints'] and
                    len({(r['sid'],r['ordinal'],r['index']) for r in rows})==len(rows) and
                    all(r['sourceEntries'] and r['examplesInCityDatabase'] for r in rows),
                    'Vehicle property evidence missing or repeated')
        else:
            require(Counter(r['kind'] for r in rows)=={'placement':1039,'mesh':50,'animation':1}
                    and len({(r['kind'],r['key']) for r in rows})==len(rows) and
                    all(r['example']['group'] in ('nodes','tails','rigs') for r in rows),
                    'Unexpected world target population')
    return data


def render():
    state=json.loads((HOME/'structures/current.json').read_text('utf8'))
    clips=load('animation-analysis',state)
    world=load('world-resolution',state)
    data=dict(generation=state['generation'],catalogs={})
    for c in ('stock25','stock251'):
        source=clips['catalogs'][c]
        data['catalogs'][c]=dict(snapshot=source['snapshot'],animation=source['rows'],
                                 world=world['catalogs'][c]['rows'],owners=world['catalogs'][c]['owners'])
    encoded=json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    template=(ROOT/'tools/exceptions.html').read_text('utf8')
    text=template.replace('/*EDGE_HUD*/',stylesheet()).replace('/*DATA*/',encoded)
    stage=ART/'Exceptions.html.tmp'
    stage.write_text(text,'utf8')
    stage.replace(ART/'Exceptions.html')
    print('Verified both source catalogs and wrote artifacts/Exceptions.html')


if __name__=='__main__':
    render()
