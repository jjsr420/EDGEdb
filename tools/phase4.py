"""Reconcile the Phase 4 offline reader with the read-only local endpoints."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current
from edgedb.gameplay import gameplay,page
from tools.p4_records import check
from tools.index_packages import ROOTS

STUDIES=['records','scripts','conditions','chain','sparse','fields','rules','domains','dispatch','gaps','spatial','ownership','context','consumers','perk','states','execution','decisions','fallbacks','resolution','spellings','predicates','receivers','providers','exclusions','exit']
PAIRED=['versions','script-diff','depots']
RETURNS=['materials','loot','motion','pilot']

def public(v):
    if isinstance(v,dict):return {k:public(x) for k,x in v.items()}
    if isinstance(v,list):return list(map(public,v))
    if type(v)==int and abs(v)>2**53-1:return str(v)
    return v

def verify_deep(r,edition,read):
    audit,rule,domain,gap=(r[k]['editions'][edition] for k in ('fields','rules','domains','gaps'))
    rec=r['records']['editions'][edition]
    check(all(x['sha']==rec['sha'] for x in (audit,rule,domain,gap)),'Different cache for depth studies')
    a,b,c,g=map(lambda x:x['counts'],(audit,rule,domain,gap))
    check(a['examined']==rec['counts']['flats'] and a['unlabelled']==len(gap['tail']) and a['named']+len(gap['tail'])==a['unassigned'],'Field census')
    check(b['newlyModelled']+b['remainingBoundary']==b['previousBoundary'] and b['remainingBoundary']==r['conditions']['editions'][edition]['counts']['boundary'],'Rules census')
    check(sum(i['count'] for i in gap['assets'])==g['resourceUses']==rec['counts']['missingResourceLinks'],'Resource reconciliation')
    check(sum(i['count'] for i in gap['records'])==g['missingRecordLinks']==rec['counts']['missingRecordLinks'],'Record reconciliation')
    check(read('fields',limit=1)['total']==a['unassigned'],'Field browser')
    for entry in gap['records']:
        first=read('prefix',key=entry['id'],limit=1)
        check(first['total']==entry['fields'],'Missing field group')
    for e in rule['examples']:
        for t in [e,e['alternative'],e['absent']]:
            test=read('condition',key=e['id'],scenario=json.dumps(t['scenario']))
            check(test['result']==t['result'] and test['reason']==t['reason'],'Condition replay drift')
    check(read('domains',limit=1)['total']==c['roots'] and sum(x['counts']['roots'] for x in domain['examples'])==c['roots'],'Domain coverage')
    for x in domain['examples']:
        item=read('domain',key=x['item']['id'],limit=1)
        check(item['item']['name']==x['item']['name'],'Domain item')
        for step in x['steps']:
            f=read('flat',key=step['flat'])['fields'][0]
            v=f['value'] if step['idx'] is None else f['value'][step['idx']]
            check(f['at']==step['at'] and f['valueAt']==step['valueAt'] and v==step['value'],'Domain field')
        if 'gate' in x:
            for t in x['gate']['tests']:
                check(read('condition',key=x['gate']['id'],scenario=json.dumps(t['scenario']))['result']==t['result'],'Domain prerequisite')
    calls=r['dispatch']
    check(calls['sha256']==r['scripts']['sha256'] and calls['caches'][edition]==rec['sha'],'Mixed script graph')
    for x in calls['examples']:
        sym=read('dispatch',key=str(x['src']),limit=100)
        site=next(t for t in sym['sites'] if t['at']==x['at'] and t['kind']==x['kind'])
        check(sorted(t['id'] for t in site['candidates'])==sorted(t['id'] for t in x['targets']),'Dispatch mismatch')
    return dict(traces=len(domain['examples']),extraScenarios=b['controls'],dispatchExamples=len(calls['examples']),missingGroups=len(gap['records']))

def verify_context(r,edition,read):
    own,sp,use,gap=(r[k]['editions'][edition] for k in ('ownership','spatial','consumers','gaps'))
    script=r['context']
    perk=r['perk']['editions'][edition]
    pc=perk['counts']
    check(pc['onBuyFields']==pc['nonzero']+pc['zero'] and pc['rtdbMatches']==sum(not v.get('absent') for v in perk['tech']['keys'].values()),'Perk evidence')
    check(perk['sha']==own['sha'] and r['perk']['script']==script['sha256'],'Perk source mismatch')
    regular=read('flat',key=perk['regular']['package']['flat'])['fields'][0]
    check(regular['value']==perk['regular']['package']['value'],'Regular package')
    purchase=perk['purchaseKey']
    if purchase.get('absent'):
        check(pc['onBuyFields']==0,'Unmatched purchase field')
    else:
        check(read('flat',key=purchase['flat'])['fields'][0]['value']==purchase['value'],'Purchase package')
    check(read('record',key=perk['tech']['levels']['value'][0])['record'].get('missing'),'Tech level changed')
    rec=r['records']['editions'][edition]
    check(all(x['sha']==rec['sha'] for x in (own,sp,use,gap)),'Context cache mismatch')
    check(script['sha256']==rec['script']==r['spatial']['scriptSha']==own['scriptSha'],'Context script mismatch')
    a,b,c=own['counts'],sp['counts'],use['counts']
    check(b['newlyModelled']+b['remainingBoundary']==b['previousBoundary']==r['rules']['editions'][edition]['counts']['remainingBoundary'],'Spatial population')
    check(sum(sp['remainingReasons'].values())==b['remainingBoundary']==len({v for ids in sp['remainingIds'].values() for v in ids}),'Spatial remainder')
    for e in sp['examples']:
        for t in (e,e['alternative'],e['absent']):
            test=read('condition',key=e['id'],scenario=json.dumps(t['scenario']))
            check(test['result']==t['result'] and test['reason']==t['reason'],'Spatial condition replay')
    check(a['inspected']==sum(own['roles'].values())==read('ownership',limit=1)['total']==r['fields']['editions'][edition]['counts']['unassigned'],'Field role count')
    check(read('machines',limit=1)['total']==a['machines']==len(own['machines']),'Machine coverage')
    for x in own['examples']:
        f=read('flat',key=x['flat'])['fields'][0]
        check(f['value']==x['value'] and f['ownership']['readers']==x['readers'] and f['ownership']['role']==x['role'],'Field role mismatch')
    for m in own['machines']:
        entry=read('state',key=m['definition']+'.'+m['start'])
        check(entry['total']==1 and entry['rows'][0]['state']['name']==m['start'],'Unmatched entry state')
        for st in m['states']:
            check(all(set(t['states'])<={s['name'] for s in m['states']} for t in st['targets']),'Foreign state')
    check(c['resourceIDs']==read('consumers',limit=1)['total']==len(gap['assets']) and c['resourceUses']==gap['counts']['resourceUses'],'Missing assets')
    for x in use['examples']:
        item=read('consumer',key=x['key'],limit=1)
        check(item['asset']['key']==x['key'] and item['providers']=={k:0 for k in ROOTS},'Missing provider disagreement')
        for step in x['steps']:
            f=read('flat',key=step['flat'])['fields'][0]
            val=f['value'] if step['idx'] is None else f['value'][step['idx']]
            check((f['at'],f['valueAt'])==(step['at'],step['valueAt']) and str(val)==str(step['value']).removeprefix('depot:'),'Consumer field')
    check(script['counts']['sites']==r['dispatch']['counts']['afterAmbiguous'],'Script ambiguity population')
    for x in script['examples']:
        page=read('context',key=str(x['id']),limit=100)
        check(any(t['at']==x['at'] for k in page['totals'] for t in page[k]),'Script context control')
    return dict(machines=a['machines'],transitions=a['transitions'],spatialScenarios=b['controls'],
                scriptExamples=len(script['examples']),consumers=len(use['examples']),unassigned=a['inspected'])

def verify_all(cat,r,edition,data,read):
    states,decisions,fallbacks=(r[n]['editions'][edition] for n in ('states','decisions','fallbacks'))
    versions=data['versions']['editions'][edition]
    script=r['execution']
    record=r['records']['editions'][edition]
    check(all(x['sha']==record['sha'] for x in (states,decisions,fallbacks)) and script['editions'][edition]==record['sha'],'Fourth pass stock data')
    check(script['sha256']==record['script']==r['states']['scriptSha']==r['decisions']['scriptSha'],'Fourth pass scripts')
    for p in r['fallbacks']['phase3']['examples']:
        check(read('exception',kind=p['kind'],key=p['key'])['key']==p['key'],'Earlier exception mismatch')
    check(read('depots',limit=1)['total']==data['depots']['counts']['union']-data['depots']['counts']['unchanged'],'Missing depot rows')
    c=decisions['counts']
    check(c['previousBoundary']==r['spatial']['editions'][edition]['counts']['remainingBoundary']==c['newlyModelled']+c['remainingBoundary'],'Decision total')
    check(c['remainingBoundary']==sum(decisions['remainingReasons'].values()),'Unclassified decision')
    for e in decisions['examples']:
        for t in (e,e['alternative'],e['absent']):
            probe=read('condition',key=e['id'],scenario=json.dumps(t['scenario']))
            check((probe['result'],probe['reason'])==(t['result'],t['reason']),'Decision replay '+e['id'])
    check(len(states['overview'])==states['counts']['entries']==r['ownership']['editions'][edition]['counts']['listedStates'],'State coverage')
    for example in states['examples']:
        case=read('lifecycle',key=example['key'])['rows'][0]
        check(all(example[k]==v for k,v in case.items()),'Lifecycle readback')
    check(script['counts']['sites']==r['context']['counts']['sites'] and script['counts']['priorNarrowed']==r['context']['counts']['narrowedSites'],'Prior dispatch')
    for x in script['examples']:
        probe=read('execution',key=str(x['id']),limit=2)
        check(probe['function']['id']==x['id'] and probe['function']['owner']==x['owner'],'Script path source')
    gap=r['gaps']['editions'][edition]
    check({x['key'] for x in fallbacks['rows']}=={x['key'] for x in gap['assets']} and
         read('fallbacks',limit=1)['total']==len(fallbacks['rows']),'Alternative coverage')
    for x in fallbacks['examples']:
        case=read('fallback',key=x['key'])
        check(case['asset']['key']==x['key'] and case['asset']['state']==x['state'],'Alternative example')
    prefix='old' if cat=='stock25' else 'new'
    vc=versions['counts']
    check(versions[prefix+'Sha']==record['sha'] and vc[prefix+'Flats']==record['counts']['flats'] and
          vc[prefix+'Records']==record['counts']['records'],'Cross-build population')
    check(read('changes',limit=1)['total']==vc['direct']==len(versions['changes']) and
          read('differences',limit=1)['total']==len(versions['deltas']),'Difference coverage')
    for x in versions['examples']:
        detail=read('change',key=x['item']['id'])
        check(all(detail[k]==x[k] for k in ('item','paths','rows')),'Changed record detail')
    return dict(decisions=c['controls'],states=len(states['overview']),scriptPaths=len(script['examples']),
                resources=len(fallbacks['rows']),recordChanges=vc['direct'])

def verify(cat,r,edition,data):
    path=current(HOME,cat)
    def read(group,**args):
        return gameplay(path,cat,group,edition,**args)
    rec,cond,chain=(r[name]['editions'][edition] for name in ('records','conditions','chain'))
    script=r['scripts']
    c=rec['counts']
    extra=r['sparse']['editions'][edition]
    check(extra['sha']==rec['sha'] and extra['counts']['residual']==c['remainingFlats'],'Candidate cache mismatch')
    check(sum(extra['counts'][k] for k in ('compatible','unseen','mismatch'))==len(extra['matches']),'Candidate type accounting')
    check(c['records']==sum(rec['classes'].values())==cond['counts']['recordsScanned'],'Record counts')
    check(c['assignedFlats']+c['candidateFields']+c['remainingFlats']==c['flats']==sum(t['flats'] for t in rec['types'].values()),'Flat coverage')
    check(c['resourceLinks']==sum(c.get(k+'ResourceLinks',0) for k in ('missing','single','multiple')),'Resource coverage')
    check(rec['sha']==cond['sha']==chain['sha']==sha256((ROOTS[cat]/'r6/cache'/rec['file']).read_bytes()).hexdigest(),'Source fingerprint')
    check(rec['script']==cond['scriptSha']==chain['example']['scriptSha']==script['sha256'],'Script fingerprint')
    for k,n in [('direct',1),('virtual',2)]:
        x=script['examples'][k]
        call=next(y for y in read('symbol',key=str(x['src']),limit=100)['calls'] if y['at']==x['at'])
        check([y['id'] for y in call['candidates']]==[y['id'] for y in x['candidates']] and len(call['candidates'])>=n and (n>1 or len(call['candidates'])==1),'Call controls')
    for example in cond['examples']:
        for test in (example,example['alternative'],example['absent']):
            result=read('condition',key=example['id'],scenario=json.dumps(test['scenario']))
            check(result['reason']==test['reason'] and result['result']==test['result'],'Condition control')
    trials=chain['example']['scenarios']
    check(set(x['result'] for x in trials)=={'true','false','unknown'},'Scenario coverage')
    for test in trials:
        result=read('chain',scenario=json.dumps(test['scenario']))
        check(result['reason']==test['reason'] and result['result']==test['result'] and all(g['evidence'] and g['reason'] for g in result['gates']),'Missing scenario evidence')
    for step in chain['example']['steps']:
        f=read('flat',key=step['flat'])['fields'][0]
        check((f['owner'],f['field'],f['at'],f['valueAt'])==(step['id'],step['field'],step['at'],step['valueAt']),'Stale chain step')
        val=f['value'] if step['idx'] is None else f['value'][step['idx']]
        check(val==step['value'],'Value mismatch')
    for match in extra['matches']:
        field=read('flat',key=match['flat'])['fields'][0]
        check(field['owner'] is None and all(field[k]==match[k] for k in ('at','valueAt','type','entry','pool')),'Mismatched sparse label')
        match['value']=field['value']
    rec['sample']=read('record',key=chain['example']['item']['id'],limit=10)
    check(read('records',limit=1)['total']==c['records'] and read('queries',limit=1)['total']==c['queries'],'Browser inventory')
    for ex in rec['examples'].values():
        rr=read('resource',key=ex['key'],limit=1)
        check(len(rr['providers'])==ex['providers'] and rr['total']==ex['uses'],'Resource link')
    gate=r['exit']['editions'][edition]
    cc=gate.get('conditionControls') or {}
    check(gate['sha']==rec['sha'] and read('exit')['verification']==gate and len(gate['checks'])==4 and
          all(x['passed'] for x in gate['checks']) and cc.get('examples',0)>=16 and
          cc.get('evaluations')==cc.get('examples',0)*3 and
          cc.get('true')==cc.get('false')==cc.get('unknown')==cc.get('examples'),'Unverified phase exit')
    return dict(exitChecks=4,extended=verify_all(cat,r,edition,data,read),context=verify_context(r,edition,read),deep=verify_deep(r,edition,read),callSites=2,scenarios=len(trials),conditionEvaluations=len(cond['examples'])*3,
                tracedFields=len(chain['example']['steps']),resources=len(rec['examples']))

def collect():
    active=json.loads((HOME/'structures/current.json').read_bytes())
    data=dict(version='gameplay-5',generation=active['generation'],catalogs={},sources={},
        scope='Static stock evidence. The expansion cache includes base records. Script calls are potential paths. Scenario inputs are supplied by the reader.')
    for cat in ROOTS:
        data['catalogs'][cat]=dict(snapshot=active['catalogs'][cat]['snapshot'],followup={})
    for name in STUDIES+RETURNS+PAIRED:
        p=ROOT/'planning'/('p4-'+name+'.json')
        raw=p.read_bytes()
        proof=json.loads(raw)
        check(proof['generation']==data['generation'],name+' build generation')
        data['sources'][name]=dict(file=p.name,sha256=sha256(raw).hexdigest())
        if name=='exit':
            check(proof['status']=='complete-offline','Unverified Phase 4')
            data['verification']=proof['sources']
        if name in PAIRED:
            check(all(proof['snapshots'][cat]==stock['snapshot'] for cat,stock in data['catalogs'].items()),'Paired snapshot mismatch')
            if name=='depots':
                counts=proof['counts']
                check(counts['union']==counts['unchanged']+len(proof['rows']),'Physical depot totals')
                proof={**proof,'rows':[row for row in proof['rows'] if row['gameplay']]}
            if name=='script-diff':
                check(all(proof['sha256'][c]==r['scripts']['sha256'] for c,r in data['catalogs'].items()),'Paired script files')
                check(proof['counts']['changedBodies']==len(proof['changes']),'Script diff population')
            data[name]=proof
            continue
        for cat,r in data['catalogs'].items():
            a=proof['catalogs'][cat]
            check(a['snapshot']==r['snapshot'],name+' version mismatch')
            if name in STUDIES:r[name]=a
            else:
                r['followup'][name]={k:a[k] for k in ('counts','summary','findings')}
                if name=='materials':
                    r['followup'][name]['conflicts']=a['conflicts']
                    r['followup'][name]['missing']=[{k:v for k,v in x.items() if k!='uses'} for x in a['missing']]
    check(data['verification']=={k:v['sha256'] for k,v in data['sources'].items() if k!='exit'},'Phase 4 inputs have changed. Recheck the exit tests.')
    for cat,r in data['catalogs'].items():
        check(sha256((ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()).hexdigest()==r['scripts']['sha256'],'REDS changed')
        r['checks']={e:verify(cat,r,e,data) for e in ('base','ep1')}
        print(cat,r['checks'],flush=True)
    trace=ROOT/'planning/trace-records.json'
    raw=trace.read_bytes()
    proof=json.loads(raw)
    check(proof['generation']==data['generation'],'Record trace generation')
    data['recordSource']=dict(file=trace.name,sha256=sha256(raw).hexdigest())
    for cat,r in data['catalogs'].items():
        source=proof['catalogs'][cat]
        check(source['snapshot']==r['snapshot'],'Record trace snapshot')
        r['recordTrace']={}
        for edition in ('base','ep1'):
            group=source['editions'][edition]
            check(group['sha']==r['records']['editions'][edition]['sha'],'Record trace cache')
            index={x['key']:x for x in group['rows']}
            rows=[x for x in r['resolution']['editions'][edition]['rows'] if x['state']!='edition']
            check(len(rows)==len(index)==24 and all(x['id'] in index and x['uses']==index[x['id']]['uses']
                  and x['fields']==index[x['id']]['fields'] and x['ties']==len(index[x['id']]['peers']) for x in rows),
                  'Record comparison totals')
            r['recordTrace'][edition]=dict(counts=group['counts'],fence=group['fence'],
                byID={k:dict(classPrefix=x['classPrefix'],peers=x['peers'][:3]) for k,x in index.items()})
    for name,meta in data['sources'].items():
        check(sha256((ROOT/'planning'/meta['file']).read_bytes()).hexdigest()==meta['sha256'],'Changed study '+name)
    check(active==json.loads((HOME/'structures/current.json').read_bytes()),'Active index changed')
    return public(data)

def main():
    data=collect()
    targets=[(ROOT/'artifacts/Gameplay.html',page(data)),(ROOT/'planning/phase4.json',json.dumps(data,indent=2,allow_nan=False)+'\n')]
    for p,body in targets:
        if '--check' in sys.argv:check(p.read_text('utf8')==body,'Rebuild '+p.name)
        else:
            tmp=p.with_suffix('.'+uuid4().hex+'.tmp')
            tmp.write_text(body,encoding='utf8',newline='\n')
            tmp.replace(p)

if __name__=='__main__':main()
