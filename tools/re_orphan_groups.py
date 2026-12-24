"""Trace the 19 non-class missing record IDs from the pinned 2.51 flat and reference ledgers."""
from collections import Counter
from contextlib import ExitStack,closing
from functools import lru_cache
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.fresh_records import PLAN,CAT,twid,require
from edgedb.storage import HOME,open_readonly
REPORT=PLAN/'re-orphan-groups.json'
LOOT='LootTables.cyberpsychos_reward'
BLUEPRINT='TEST.FunctionalTestCyberdeckBlueprint'


def compare(data,rec,eq,res,sc):
    s,=rec.execute('SELECT s FROM source WHERE cat=? AND sha=?',(CAT,data['sha256'])).fetchone()
    require(all(db.execute('SELECT sha FROM source WHERE s=?',(s,)).fetchone()[0]==data['sha256'] for db in [eq,res]),'Mixed caches')
    missing={x['id']:x['name'] for x in data['rows']}
    targets=[x for x in data['rows'] if x['state']=='absent' and not x['name'].startswith('RTDB.')]
    @lru_cache(None)
    def listed(k):
        hit=rec.execute('SELECT name,kind FROM owner WHERE s=? AND k=?',(s,k)).fetchone()
        if hit and hit[0]:
            require(twid(hit[0])==k,'Name drift')
        return tuple(hit) if hit else None
    def label(k):
        record=listed(int(k))
        return record[0] if record else missing.get(k,k)
    @lru_cache(None)
    def field(n,f):
        k=twid(n+'.'+f)
        row=rec.execute('SELECT g,i,at,method FROM directory WHERE s=? AND k=?',(s,k)).fetchone()
        if not row:
            return None
        g,i,at,m=row
        typ,pos,value=eq.execute('''SELECT p.kind,d.at,d.v FROM datum d JOIN pool p USING(s,g)
            WHERE s=? AND g=? AND i=?''',(s,g,i)).fetchone()
        v=json.loads(value)
        if typ.endswith('TweakDBID'):
            v=[label(x) for x in v] if isinstance(v,list) else label(v)
        return dict(key=str(k),at=at,valueAt=pos,method=m,type=typ,pool=g,entry=i,value=v)
    def val(n,f):
        return field(n,f)['value']
    def members(n):
        blob,=eq.execute('SELECT fields FROM definition WHERE s=? AND k=?',(s,twid(n))).fetchone()
        return {f:val(n,f) for f,*_ in json.loads(blob)}
    def upstream(n):
        k=twid(n)
        parents=[]
        for src,f,idx in eq.execute('SELECT src,field,idx FROM reference INDEXED BY inbound WHERE s=? AND dst=? ORDER BY src,field,idx',(s,k)):
            owner=listed(src)
            parents.append(dict(id=str(src),source=owner[0],field=f,index=idx))
        supplemental=rec.execute('SELECT count(*) FROM supplement WHERE s=? AND dst=?',(s,k)).fetchone()[0]
        queries=rec.execute('SELECT count(*) FROM membership WHERE s=? AND dst=?',(s,k)).fetchone()[0]
        compiled=eq.execute('SELECT count(*) FROM compiled WHERE cat=? AND k=?',(CAT,k)).fetchone()[0]
        return dict(id=str(k),name=n,recordPresent=bool(listed(k)),parents=parents,otherUses=supplemental,
                    queryUses=queries,compiledEquipmentUses=compiled)
    def gate(n):
        p=members(n)
        if 'nestedPrereqs' in p:
            require(p['aggregationType']=='AND','Unexpected gate operator')
            return [item for child in p['nestedPrereqs'] for item in gate(child)]
        require(p['statType']=='Level' and p['objectToCheck']=='Owner' and not p['statModifiers'],'Unexpected stat')
        return [dict(name=n,operator=p['comparisonType'],level=p['valueToCheck'],test=field(n,'valueToCheck'))]

    rows=[]
    anchors={LOOT}
    by_name={}
    for target in targets:
        n=target['name']
        refs=[]
        for use in target['references']:
            owner,f=use['label'].rsplit('.',1)
            record=listed(twid(owner))
            flat=field(owner,f)
            v=flat['value']
            if use['index'] is not None:
                v=v[use['index']]
            require(flat['at']==use['at'] and flat['key']==use['flat'] and v==n,'Caller changed')
            refs.append(dict(**use,owner=owner,sourceListed=bool(record)))
            anchors.add(owner)
        state='listed' if any(x['sourceListed'] for x in refs) else 'unlisted'
        x=dict(id=target['id'],name=n,uses=len(refs),fields=target['fields'],state=state,references=refs)
        if n.startswith('Character.'):
            if n.endswith('_Inventory'):
                item=val(n,'item')
                x['inventory']=dict(item=field(n,'item'),quantity=val(n,'quantity'),itemClass=listed(twid(item))[1])
            else:
                x['members']=field(n,'items')
        if n.startswith('TEST.') and n!=BLUEPRINT:
            detail=json.loads(res.execute("SELECT detail FROM ledger WHERE s=? AND k=? AND category='target'",(s,target['id'])).fetchone()[0])
            x['nearest']=detail['proof']['nearest']
            x['firstComparison']=detail['proof']['comparison']
        rows.append(x)
        by_name[n]=x
    reached={x['name'] for x in rows if x['state']=='listed'}
    while True:
        before=len(reached)
        for x in rows:
            if x['name'] not in reached and any(r['owner'] in reached for r in x['references']):
                reached.add(x['name'])
                x['state']='via-missing'
        if before==len(reached):
            break
    callers={n:upstream(n) for n in sorted(anchors)}
    for v in list(callers.values()):
        for parent in v['parents']:
            n=parent['source']
            if n and n not in callers:
                callers[n]=upstream(n)
    literal=Counter(key for key, in sc.execute("SELECT key FROM literal WHERE cat=? AND kind='tweak'",(CAT,)))
    for v in callers.values():
        v['scriptLiterals']=literal[v['id']]
    regina=[]
    n='Items.CapacityBoosterUncommon_Regina'
    while n!='0':
        require(n in by_name and len(regina)<9,'Invalid upgrade chain')
        peer=n.removesuffix('_Regina')
        require(not listed(twid(peer)) or listed(twid(peer))[0]==peer,'Variant name changed')
        proof=json.loads(res.execute("SELECT detail FROM ledger WHERE s=? AND k=? AND category='target'",(s,str(twid(n)))).fetchone()[0])['proof']
        diff={}
        for desc in proof['fields']:
            f=desc['field']
            left,right=field(n,f),field(peer,f)
            require(left['valueAt']==desc['valueAt'] and right and right['type']==left['type'],'Variant shape changed')
            if left['value']!=right['value']:
                diff[f]=dict(regina=left,ordinary=right)
        packages=[val(item,'OnEquip')[0] for item in (n,peer)]
        equipment=[members(x) for x in packages]
        ui=[p.pop('UIData') for p in equipment]
        content=[members(x) for x in ui]
        require(equipment[0]==equipment[1] and content[0]==content[1],'Attached fields changed')
        regina.append(dict(name=n,peer=peer,peerListed=bool(listed(twid(peer))),id=str(twid(n)),peerId=str(twid(peer)),
                       equal=len(proof['fields'])-len(diff),differences=diff,packages=packages,ui=ui,
                       matchedPackage=equipment[0],matchedUI=content[0],amount=[field(x,'amountOfCapacityGivenForRipperdocUI') for x in (n,peer)]))
        n=val(n,'nextUpgradeItem')
    reward=members(LOOT)
    slots=[]
    for i,n in enumerate(reward.pop('lootItems')):
        item=members(n)
        tests=gate(item['playerPrereqID'])
        bounds={v['operator']:v['level'] for v in tests}
        slots.append(dict(index=i,name=n,recordPresent=bool(listed(twid(item['itemID']))),fields=item,
                          minimum=bounds.get('GreaterOrEqual'),below=bounds.get('Less'),tests=tests,itemField=field(n,'itemID')))
    reward.update(name=LOOT,slots=slots,lootField=field(LOOT,'lootItems'))
    root=val(BLUEPRINT,'rootElement')
    bp=dict(root=field(BLUEPRINT,'rootElement'),record=members(root),
            children={x:members(x) for x in val(root,'childElements')})
    counts=Counter(x['state'] for x in rows)
    counts.update(ids=len(rows),uses=sum(x['uses'] for x in rows),listedUses=sum(u['sourceListed'] for x in rows for u in x['references']),
                  regina=len(regina),ordinaryListed=sum(x['peerListed'] for x in regina),rewardSlots=len(slots),rewardMissing=sum(not x['recordPresent'] for x in slots),
                  blueprintChildren=len(bp['children']))
    require(counts['ids']==19 and counts['regina']==9 and counts['rewardMissing']==8,'Groups changed')
    return dict(sha256=data['sha256'],counts=counts,rows=rows,anchors=callers,reward=reward,blueprint=bp,regina=regina)


def build():
    fresh=json.loads((PLAN/'fresh-records.json').read_bytes())
    with ExitStack() as ctx:
        dbs=[ctx.enter_context(closing(open_readonly(HOME/'structures'/(n+'.sqlite'))))
             for n in ('p4-records','selection-equipment','p4-resolution','p4-scripts')]
        for db in dbs:
            meta=dict(db.execute('SELECT key,value FROM metadata'))
            require(meta[CAT]==fresh['snapshot'] and meta['generation']==fresh['generation'],'Stale evidence')
        return dict(version=1,catalog=CAT,generation=fresh['generation'],snapshot=fresh['snapshot'],
                    scope='Static inbound TweakDB links from reported named owners. No native activation, reward, or substitution inferred.',
                    editions={ed:compare(data,*dbs) for ed,data in fresh['editions'].items()})


if __name__=='__main__':
    result=build()
    for ed,v in result['editions'].items():
        print(ed,v['counts'])
    if '--check' in sys.argv:
        require(result==json.loads(REPORT.read_bytes()),'Orphan evidence changed')
    else:
        REPORT.write_text(json.dumps(result,indent=2)+'\n','utf8')
