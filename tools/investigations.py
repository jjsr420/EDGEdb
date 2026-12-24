"""Build one offline view from four verified stock analysis receipts."""
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from edgedb.hud import stylesheet
from edgedb.storage import HOME

CATALOGS=('stock25','stock251')
ANALYSES={'traffic':'traffic-analysis','world':'world-resolution',
          'animation':'animation-analysis','impact':'impact','reach':'impact-checks','sectors':'sector-looks'}
IMPACT='''meshFiles meshLooks materialEntries materialSlots matchedSlots appearanceChoices exactChoices
componentMeshes namedLooks matchedLooks partOverrides matchedOverrides explicitMasks checkedSkeletons
subsetSkeletons slotReferences matchedSlotsByName materialFields textureFields maskFields'''.split()


def check(test,message):
    if not test:
        raise ValueError(message)


def validate(s):
    t,w,a,i=s['traffic']['counts'],s['world']['counts'],s['animation'],s['impact']['counts']
    check(t['placedIds']+t['unmatchedPlacementIds']==t['globalIds']==t['persistentIdsMatched'] and
          t['presentResources']+t['absentResources']==t['distinctResources'],'Incomplete traffic totals')
    check(w['placement']['ids']+w['mesh']['ids']+1==s['world']['population'] and
          w['animation']['animationSetsChecked']==a['animationSets'],'Inconsistent world coverage')
    for k in ('placement','mesh'):
        item=w[k]
        check(sum(item['statuses'].values())==item['ids'] and
              sum(item['usesByStatus'].values())==item['uses'],'Missing resolution class')
    check(a['points']==a['externalPoints']+a['localPoints'] and
          a['localProperties']+a['externalProperties']==a['properties'] and
          a['externalPairsWithOneSourceEntry']==a['distinctExternalPairs'] and
          a['externalRowsWithMatch']==a['externalProperties'] and a['externalFiles']==2 and
          a['externalPairsBothCityCopies']==a['distinctExternalPairs']==a['stableExternalMotionPairs'],
          'Incomplete motion totals')
    r=s['reach']['counts']
    sec=s['sectors']
    check(r['routes']==i['matchedLooks'] and r['slots']==r['clear']+r['set']+r['unknown'],'Incomplete mask analysis')
    check(sec['counts']['references']==sum(sec['states'].values()) and sec['counts']['noPlacements']==0,'Unreconciled sector fields')
    check(all(type(i.get(key))==int and i[key]>=0 for key in IMPACT),'Incomplete impact totals')
    check(0 < i['matchedSlots'] <= i['materialSlots'] and i['exactChoices']<=i['appearanceChoices'],
          'Inconsistent impact totals')


def collect():
    active=json.loads((HOME/'structures/current.json').read_text('utf8'))
    data=dict(version='investigations-1',generation=active['generation'],sources=ANALYSES,
              receiptHashes={},catalogs={})
    for c in CATALOGS:
        data['catalogs'][c]=dict(snapshot=active['catalogs'][c]['snapshot'])
    for name,stem in ANALYSES.items():
        raw=(ROOT/'planning'/(stem+'.json')).read_bytes()
        data['receiptHashes'][name]=sha256(raw).hexdigest()
        receipt=json.loads(raw)
        check(receipt['generation']==active['generation'],f'{stem} belongs to another generation')
        for c in CATALOGS:
            audit=receipt['catalogs'][c]
            target=data['catalogs'][c]
            check(audit['snapshot']==target['snapshot'],f'Stale {c} receipt for {stem}')
            target[name]=audit
    for c,record in data['catalogs'].items():
        validate(record)
        check(record['world']['counts']['animation']['setsWithBothGatesAndRig']==1,
              f'Unexpected rig candidate count for {c}')
    return data


def safe_ids(data):
    # Preserve full decimal IDs when an input contains integers outside the JS range.
    if isinstance(data,dict):
        return {k:safe_ids(v) for k,v in data.items()}
    if isinstance(data,list):
        return [safe_ids(x) for x in data]
    if type(data)==int and abs(data)>=2**53:
        return str(data)
    return data


def render(data):
    template=(ROOT/'tools/investigations.html').read_text('utf8')
    raw=json.dumps(safe_ids(data),separators=(',',':'),allow_nan=False)
    return template.replace('/*HUD*/',stylesheet()).replace('/*DATA*/',raw.replace('<','\\u003c'))


if __name__=='__main__':
    data=collect()
    target=ROOT/'artifacts/Investigations.html'
    html=render(data)
    summary=ROOT/'planning/investigations.json'
    payload=json.dumps(safe_ids(data),indent=2,allow_nan=False)+'\n'
    if sys.argv[1:]==['--check']:
        check(target.is_file() and target.read_text('utf8')==html,'Regenerate the investigations dashboard')
        check(summary.read_text('utf8')==payload,'Regenerate the investigations JSON')
        print('Dashboard and consolidated JSON match all current receipts.')
        sys.exit()
    if sys.argv[1:]:
        raise SystemExit('Usage: python tools/investigations.py [--check]')
    stage=target.with_suffix('.html.tmp')
    stage.write_text(html,encoding='utf8')
    for name,stem in ANALYSES.items():
        digest=sha256((ROOT/'planning'/(stem+'.json')).read_bytes()).hexdigest()
        check(digest==data['receiptHashes'][name],f'{stem} changed during rendering')
    check(json.loads((HOME/'structures/current.json').read_text('utf8'))['generation']==data['generation'],
          'Structural generation changed while rendering')
    export=summary.with_suffix('.json.tmp')
    export.write_text(payload,encoding='utf8')
    export.replace(summary)
    stage.replace(target)
    print('Investigations.html built for both catalogs and four analyses.')
