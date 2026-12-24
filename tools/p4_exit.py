"""Phase 4 offline exit tests. A changed evidence file invalidates the signed-off generation."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.phase4 import STUDIES,PAIRED,RETURNS
from tools.p4_records import check,ROOTS
from tools.p4_predicates import DB,attach,attach_decisions,attach_predicates,_source,_visit
from edgedb.gameplay import gameplay,identifier
from edgedb.storage import HOME,current,open_readonly

REPORT=ROOT/'planning/p4-exit.json'
FILES=[n for n in STUDIES+PAIRED+RETURNS if n!='exit']
CONDITION_RESULTS=('true','false','unknown')

def signatures():
    return {n:sha256((REPORT.parent/('p4-'+n+'.json')).read_bytes()).hexdigest() for n in FILES}

def replay(cat,ed,expected):
    with closing(open_readonly(DB)) as co:
        s,pins=_source(co,cat,ed)
        check(attach(co,s,pins) and attach_decisions(co,s,pins) and attach_predicates(co,s,pins),'Incomplete condition graph')
        results=Counter()
        for k, in co.execute('select k from node where s=? order by k',(s,)):
            row=_visit(co,s,k,{},(),[512],True,True,True)
            check(row['reason'] and (row['result']=='unknown' or (row['result']=='true' and row['name']=='Prereqs.AlwaysTruePrereq')),'Unjustified empty scenario '+str(k))
            results[row['result']]+=1
        check(sum(results.values())==expected and results['true']==1,'Incomplete condition replay')
        return dict(results)

def condition_controls(rules,read):
    """Require each stored control to resolve true, false and unknown as labelled."""
    examples=rules['examples']
    check(len(examples)>=16,'Missing condition positive-control corpus')
    counts=Counter()
    evaluated=0
    for x in examples:
        trials=(x,x['alternative'],x['absent'])
        for t,expected in zip(trials,CONDITION_RESULTS,strict=True):
            check(t.get('result')==expected,'Stored condition control label changed')
            result=read('condition',key=x['id'],scenario=json.dumps(t['scenario']))
            check((result['reason'],result['result'])==(t['reason'],t['result']),'Scenario mismatch')
            check(result['result']==expected,'Condition control did not resolve '+expected+' for '+str(x['id']))
            counts[expected]+=1
            evaluated+=1
    return dict(examples=len(examples),evaluations=evaluated,
                true=counts['true'],false=counts['false'],unknown=counts['unknown'])


def item_trials(example,read):
    check({'OnEquip','statType','value','effectors','prereqRecord','statusEffect','VFX','name'}<={v['field'] for v in example['steps']}
          and example['visual']['candidates'] and example['calls'] and example['modifiers'],'Incomplete item chain')
    present=example['scenarios'][0]['scenario']
    check(present['equipment']==[example['item']['name']] and len(present['statusEffects'])==1,'Control item')
    cases=[]
    for equip in (True,False,None):
        for status in (True,False,None):
            scenario={k:present[k] if v else [] for k,v in (('equipment',equip),('statusEffects',status)) if v is not None}
            expected='false' if False in (equip,status) else 'unknown' if None in (equip,status) else 'true'
            result=read('chain',scenario=json.dumps(scenario))
            check(result['result']==expected and result['reason'] and len(result['gates'])==2,'Unexpected equipment decision')
            check({g['input'] for g in result['gates']}=={'equipment','statusEffects'},'Gate identity changed')
            expected_gates={g['input']:g['evidence'] for g in example['scenarios'][0]['gates']}
            for gate in result['gates']:
                v={'equipment':equip,'statusEffects':status}[gate['input']]
                check(gate['result']=={True:'true',False:'false',None:'unknown'}[v] and gate['reason'],'Unexplained item gate')
                ev=gate['evidence']
                check(ev==expected_gates[gate['input']],'Gate evidence changed')
                flat=read('flat',key=ev['flat'])['fields'][0]
                check(flat['flat']==ev['flat'],'Different flat ID')
                if gate['input']=='equipment':
                    step=next((v for v in example['steps'] if v['field']=='OnEquip' and v.get('flat')==ev['flat'] and v.get('idx')==ev['idx']),None)
                    check(step and 0<=ev['idx']<len(flat['value']) and flat['value'][ev['idx']]==step['value'],'Wrong equipment package')
                check(flat['at']==ev['at'] and flat['field']==ev['field'] and flat['owner']==ev.get('owner',ev['id']) and ('owner' not in ev or flat['value']==ev['id']),'Unverified gate source')
            cases.append(dict(scenario=scenario,result=expected,reason=result['reason'],gates=result['gates']))
    return cases

def run(cat,ed,r):
    path=current(HOME,cat)
    def read(g,**kw):return gameplay(path,cat,g,ed,**kw)
    def edition(n):return r[n]['editions'][ed]
    record=edition('records')
    sha=record['sha']
    check(sha==sha256((ROOTS[cat]/'r6/cache'/record['file']).read_bytes()).hexdigest(),'Changed gameplay cache')
    check(all(edition(n)['sha']==sha for n in ('resolution','spellings','chain','predicates','providers','decisions','gaps')),'Mixed cache studies')
    sc=r['scripts']
    check(record['script']==sc['sha256']==r['receivers']['sha256']==r['exclusions']['sha256']==r['predicates']['scriptSha'],'Mixed script files')
    a,b=sc['examples']['direct'],sc['examples']['virtual']
    for example in (a,b):
        fn=read('symbol',key=str(example['src']),limit=100)
        call=next(v for v in fn['calls'] if v['at']==example['at'])
        check([v['id'] for v in call['candidates']]==[v['id'] for v in example['candidates']],'Call targets changed')
    check(len(a['candidates'])==1 and a['candidates'][0]['signature'] and a['name'].startswith('ProcessAction;'),'Direct control')
    test=read('receiverSite',key=str(b['at']))
    check({c['owner'] for c in b['candidates']}=={'ApplyStatusEffectEffector','ApplyStatusEffectBasedOnStatEffector'} and
          test['original']==test['dispatch']==test['local']==sorted(c['id'] for c in b['candidates']) and b['name'].startswith('GetCount;'),'Lost virtual override')
    ec=r['exclusions']['counts']
    ex=r['receivers']['counts']
    check(ec['direct']==sc['counts']['direct'] and ec['virtual']==sc['counts']['virtual'] and
          ec['finalRetained']==r['dispatch']['counts']['afterCandidates'] and ec['ambiguous']==ex['sites']==ex['openSites']+ex['narrowedSites'] and
          ex['conflicts']==ex['uncovered']==0 and ex['auditedFrames']==r['context']['counts']['contexts'] and
          ex['auditedChains']==r['execution']['counts']['chains'],'Missing dispatch evidence')
    check(read('receivers',limit=1)['total']==ex['sites'] and read('receivers',kind='open',limit=1)['total']==ex['openSites'],'Receiver coverage')
    for x in r['receivers']['examples']:
        if 'case' in x or 'targets' in x:check(read('receiverSite',key=str(x['at']))['src']==x['id'],'Virtual receiver')
        check(read('receiver',key=str(x['id']),limit=1)['function']['id']==x['id'],'Receiver example')
    for row in r['receivers']['appended']:
        check(str(identifier(row['name']))==row['key'],'Constructed key')
        check(read('flat',key=row['key'])['fields'][0]['flat']==row['key'],'Constructed value')
    check(read('exclusions',limit=1)['total']==ec['sites'],'Exclusion census')
    for row in r['exclusions']['examples']:
        check(row in read('exclusion',key=str(row['at']))['rows'],'Missing exclusion')
    res=edition('resolution')['counts']
    gaps=edition('gaps')
    spell=edition('spellings')['counts']
    check(res['records']==record['counts']['records'] and res['flats']==record['counts']['flats'] and
          res['ids']==read('resolutions',limit=1)['total']==len(gaps['records']) and
          res['links']==record['counts']['missingRecordLinks'] and res['conflicts']==read('collisions',limit=1)['total'],'Record census')
    check(spell['unique']+spell['open']+spell['competing']==spell['unnamed']==record['counts']['unnamedRecords']==read('spellings',limit=1)['total'],'Spelling census')
    check(read('resolution',key='RTDB.NewPerkLevelData')['rows'][0]['equal']==(6 if cat=='stock251' else 5),'Tech level comparison')
    prov=edition('providers')
    check({x['key'] for x in prov['rows']}=={x['key'] for x in gaps['assets']} and
          read('providers',limit=1)['total']==len(gaps['assets']) and prov['counts']['uses']==record['counts']['missingResourceLinks'],'Asset exceptions')
    for x in prov['examples']:
        check(read('provider',key=x['key'])['asset']['key']==x['key'],'Asset support')
    for x in r['providers']['physical']['examples']:
        check(read('physical',key=x['key'],limit=1)['key']==x['key'],'Embedded support')
    rules=edition('predicates')
    c=rules['counts']
    check(c['previousBoundary']==edition('decisions')['counts']['remainingBoundary']==c['newlyModelled']+c['remainingBoundary'],'Missing boundary')
    check(read('unmodelled',limit=1)['total']==c['remainingBoundary']==sum(rules['remainingReasons'].values())==
          len(set(x['id'] for x in rules['residualLedger'])) and c['suppliedPolicy']==len(rules['timerEvidence']['checks']),'Rule evidence')
    for x in rules['residualLedger']:
        check(x['required'] and x['reason'] and read('condition',key=x['id'])['result']=='unknown','Unexplained residual')
    controls=condition_controls(rules,read)
    check(controls['true']==controls['examples'] and controls['false']==controls['examples']
          and controls['unknown']==controls['examples'],'Incomplete condition control outcomes')
    trials=item_trials(edition('chain')['example'],read)
    empty=replay(cat,ed,edition('conditions')['counts']['nodes'])
    return dict(sha=sha,conditionControls=controls,checks=[
        dict(title='Direct call',passed=True,detail=f"ActionOn names one ProcessAction signature at byte {a['at']:,}. All {ec['direct']:,} direct operands match their function indices.",symbol=a['src'],at=a['at'],targets=[x['id'] for x in a['candidates']]),
        dict(title='Virtual call',passed=True,detail=f"GetCount keeps both applicable implementations at byte {b['at']:,}. The supplied receiver determines which override can run.",symbol=b['src'],at=b['at'],targets=[x['id'] for x in b['candidates']]),
        dict(title='Item effect',passed=True,detail='Equipping the boost system with its required buff enables the branch. Removing the item excludes it. Missing observations stay unknown unless another gate rules it out.',trials=len(trials)),
        dict(title='Exclusions',passed=True,detail=f"{ec['excluded']:,} candidate removals are accounted for across {ec['sites']:,} review steps. Caller-specific choices keep their own evidence.",ledgerSha256=r['exclusions']['ledgerSha256'])],
        trials=trials,empty=empty,limits=dict(unmodelled=c['remainingBoundary'],timerPolicies=c['suppliedPolicy'],openReceivers=ex['openSites'],constructedNames=ex['openNames'],
            missingRecords=res['ids'],missingResources=prov['counts']['resourceIDs'],pilot=r['pilot']['counts']['paths']-r['pilot']['counts']['exactProviders']))

def collect():
    receipt=signatures()
    index=json.loads((HOME/'structures/current.json').read_bytes())
    studies={}
    for n in FILES:
        raw=json.loads((REPORT.parent/('p4-'+n+'.json')).read_bytes())
        check(raw['generation']==index['generation'],'Changed generation '+n)
        for cat in ROOTS:
            snap=raw['snapshots'][cat] if n in PAIRED else raw['catalogs'][cat]['snapshot']
            check(snap==index['catalogs'][cat]['snapshot'],'Changed snapshot '+n)
        if n not in PAIRED:studies[n]=raw['catalogs']
    result=dict(version='p4-exit-1',generation=index['generation'],sources=receipt,catalogs={},
                scope='Static stock data from both builds. Native execution, save state and live event delivery remain unobserved.')
    for cat,root in ROOTS.items():
        r={k:v[cat] for k,v in studies.items()}
        sha=sha256((root/'r6/cache/final.redscripts').read_bytes()).hexdigest()
        check(sha==r['scripts']['sha256'],'Script file changed')
        editions={}
        for ed in ('base','ep1'):
            editions[ed]=run(cat,ed,r)
            print(cat,ed,'verified',editions[ed]['empty'],flush=True)
        result['catalogs'][cat]=dict(snapshot=r['records']['snapshot'],scriptSha=sha,editions=editions)
    check(signatures()==receipt and index==json.loads((HOME/'structures/current.json').read_bytes()),'Inputs changed during verification')
    result['status']='complete-offline'
    return result

def main():
    body=json.dumps(collect(),allow_nan=False,indent=2)+'\n'
    if '--check' in sys.argv:check(REPORT.read_text('utf8')==body,'Rebuild exit evidence')
    else:
        p=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        p.write_text(body,encoding='utf8',newline='\n')
        p.replace(REPORT)

if __name__=='__main__':main()
