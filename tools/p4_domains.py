"""Trace the stored gameplay links of seven independent record families in four complete caches."""
from collections import Counter, defaultdict, deque
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.p4_domains import DB, VERSION, DOMAINS, search, inspect
from edgedb.storage import HOME, current, exclusive, open_readonly
from edgedb.p4_conditions import DB as CONDITIONS, evaluate
from tools.p4_chain import read_step
from tools.selection_equipment import DB as SOURCE, compact, twid
from tools.impact_components import require
from tools.index_packages import DEST, ROOTS

REPORT=ROOT/'planning/p4-domains.json'
DDL="""
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE source(s INTEGER PRIMARY KEY,cat TEXT,edition TEXT,sha TEXT,counts TEXT,UNIQUE(cat,edition));
CREATE TABLE root(s INTEGER,k INTEGER,domain TEXT,name TEXT,kind TEXT,at INTEGER,links INTEGER,
    gates INTEGER,statuses INTEGER,triggers INTEGER,projection BLOB,PRIMARY KEY(s,k)) WITHOUT ROWID;
CREATE INDEX byDomain ON root(s,domain,name);
CREATE TABLE arc(s INTEGER,edge INTEGER,src INTEGER,field TEXT,idx INTEGER,dst INTEGER,role TEXT,
    data TEXT,PRIMARY KEY(s,edge)) WITHOUT ROWID;
CREATE INDEX bySource ON arc(s,src,field);
CREATE INDEX byDest ON arc(s,dst,src);
"""
ROOTS_BY_KIND={'WeaponItem':'Weapons','NewPerk':'Perks','Perk':'Perks','GameplayAbility':'Abilities',
               'Vehicle':'Vehicles','ConsumableItem':'Consumables','AIAction':'AI actions'}
EVENTS={'OnAttach','OnEquip','OnLooted','objectActions','itemSecondaryAction','attacks','rangedAttacks',
        'startEffects','completionEffects','subActions','startupSubActions','loopSubActions','recoverySubActions',
        'abilityPackage','dataPackage','weapons','defaultFire','chargeFire','attack','attackRecord','explosionAttack'}
GATES={'equipPrereqs','prereqRecord','prereqsForUse','prereqsForUIValidation','requiresPerks',
       'activationCondition','loopEndCondition','toNextPhaseCondition','notRepeatPhaseCondition',
       'targetActivePrereqs','targetPrereqs','instigatorPrereqs','interruptionPrereqs','condition'}
MISC={'levels','slot','item','statusEffect','statusEffects','stats','effectors','effectorToTrigger',
      'packages','VFX','equipArea','itemType','recipient','resistPool','target','weaponSlots','attackType',
      'loop','startup','recovery','cooldowns','initCooldowns','perkWeaponGroup','utility','statType'}
FIELDS=EVENTS|GATES|MISC


def domain_of(key,kind,cyber):
    if kind=='Item' and key in cyber:
        return 'Cyberware'
    return ROOTS_BY_KIND.get(kind)


def role_of(field,target,condition):
    if condition or field in GATES:
        return 'Gate'
    if target=='StatusEffect' and field in ('statusEffects','statusEffect'):
        return 'Status'
    if field in EVENTS:
        return 'Trigger'
    if field=='VFX':
        return 'Visual'
    if field in ('stats','statType'):
        return 'Stat'
    return 'Link'


def project(root,graph):
    """Expand each owner once. Keep distinct source occurrences, even on convergent branches."""
    todo=deque([root])
    expanded=set()
    path=[]
    roles=Counter()
    while todo:
        k=todo.popleft()
        if k in expanded:
            continue
        expanded.add(k)
        for edge,dst,role in graph.get(k,()):
            path.append(edge)
            roles[role]+=1
            if role!='Gate':
                todo.append(dst)
    return path,roles


def index(c,cond,out,s):
    classes={k:(kind,name,at) for k,kind,name,at in
             c.execute('SELECT k,kind,name,at FROM definition WHERE s=?',(s,))}
    cyber={k for k, in c.execute("SELECT src FROM reference WHERE s=? AND field='itemType' AND dst=?",
                                   (s,twid('ItemType.Cyberware')))}
    require(classes[twid('ItemType.Cyberware')][1]=='ItemType.Cyberware','Missing cyberware type')
    conditions={k:mode for k,mode in cond.execute('SELECT k,mode FROM node WHERE s=?',(s,))}
    graph=defaultdict(list)
    records=[]
    for src,field,i,dst in c.execute('SELECT src,field,idx,dst FROM reference NOT INDEXED WHERE s=? AND field IN ('+
                                     ','.join('?'*len(FIELDS))+')',(s,*sorted(FIELDS))):
        dkind=classes.get(dst,(None,))[0]
        role=role_of(field,dkind,dst in conditions)
        graph[src].append((len(records),dst,role))
        records.append((src,field,i,dst,role))
    # Display fields alphabetically. Preserve occurrence order inside each source array.
    for refs in graph.values():
        refs.sort(key=lambda r:records[r[0]][1:3])
    results={d:Counter() for d in DOMAINS}
    used=set()
    rows=[]
    for k,(kind,name,at) in classes.items():
        domain=domain_of(k,kind,cyber)
        if not domain:
            continue
        path,roles=project(k,graph)
        used.update(path)
        stats=results[domain]
        stats.update(roots=1,links=len(path),gatedRoots=int(bool(roles['Gate'])),
                     statusRoots=int(bool(roles['Status'])),triggers=roles['Trigger'],
                     triggerRoots=int(bool(roles['Trigger'])),visualRoots=int(bool(roles['Visual'])),
                     gateLinks=roles['Gate'],statusLinks=roles['Status'],withoutLinks=int(not path))
        rows.append((s,k,domain,name,kind,at,len(path),roles['Gate'],roles['Status'],roles['Trigger'],
                     zlib.compress(compact(path).encode(),1)))
    out.executemany('INSERT INTO root VALUES(?,?,?,?,?,?,?,?,?,?,?)',rows)
    refs=defaultdict(list)
    for edge in sorted(used):
        refs[records[edge][0]].append(edge)
    pool=dict(c.execute('SELECT g,kind FROM pool WHERE s=?',(s,)))
    rows=[]
    for src,ids in refs.items():
        skind,sname,at=classes[src]
        fields={x[0]:x[1:] for x in json.loads(
            c.execute('SELECT fields FROM definition WHERE s=? AND k=?',(s,src)).fetchone()[0])}
        checked={}
        for i in ids:
            _,field,idx,dst,role=records[i]
            flat,link,g,n=fields[field]
            if field not in checked:
                offset,size,v=c.execute('SELECT at,size,v FROM datum WHERE s=? AND g=? AND i=?',(s,g,n)).fetchone()
                checked[field]=(offset,size,json.loads(v))
            offset,size,stored=checked[field]
            value=stored if idx is None else stored[idx]
            require(pool[g] in ('array:TweakDBID','TweakDBID') and str(dst)==value,'Typed field disagreement')
            kind,name,target_at=classes.get(dst,(None,None,None))
            data={'role':role,'from':sname,'id':str(src),'sourceKind':skind,'recordAt':at,
                  'field':field,'idx':idx,'to':str(dst),'target':name,'kind':kind,'targetAt':target_at,
                  'flat':str(flat),'at':link,'valueAt':offset,'size':size,'value':value,'mode':conditions.get(dst),
                  'type':pool[g],'pool':g,'entry':n}
            rows.append((s,i,src,field,idx,dst,role,compact(data)))
        if len(rows)>3000:
            out.executemany('INSERT INTO arc VALUES(?,?,?,?,?,?,?,?)',rows)
            rows.clear()
    out.executemany('INSERT INTO arc VALUES(?,?,?,?,?,?,?,?)',rows)
    totals=Counter()
    for stats in results.values():
        totals.update(stats)
    totals.update(domains=len(results),uniqueLinks=len(used),records=len(classes),
                  missingLinks=sum(records[i][3] not in classes for i in used))
    return results,dict(totals)


def example(c,s,cat,edition,domain,name,title,summary,route,counts,scenario=None):
    key=twid(name)
    kind,label=c.execute('SELECT kind,name FROM definition WHERE s=? AND k=?',(s,key)).fetchone()
    require(label==name,'Changed example root')
    steps=[]
    for parent,field,idx,role in route:
        src=key if parent is None else int(steps[parent]['to'])
        step=read_step(c,s,src,field,idx)
        steps.append(dict(step,role=role))
    result=dict(domain=domain,item=dict(id=str(key),kind=kind,name=name),title=title,summary=summary,
                steps=steps,counts=dict(counts[domain]))
    if scenario:
        index,stat=scenario
        output=[]
        for value in (1,0,None):
            inputs={} if value is None else dict(stats={stat:value})
            response=evaluate(cat,edition,steps[index]['to'],inputs)
            output.append(dict(scenario=inputs,result=response['result'],reason=response['reason']))
        require([r['result'] for r in output]==['true','false','unknown'],'Changed condition')
        result['gate']=dict(id=steps[index]['to'],tests=output)
    return result


def examples(c,s,cat,edition,stats):
    def make(*args):
        return example(c,s,cat,edition,*args[:5],stats,*args[5:])
    return [
        make('Weapons','Items.Preset_Nue_Jackie','Jackie’s Nue · burning attack',
             'The fifth attack references a burning effect with one stack and a BurningTrigger resistance pool. The attack list alone cannot establish which round fires.',[
             (None,'attacks',4,'Attack option'),(0,'effectName',None,'Effect family'),(0,'effectTag',None,'Effect tag'),
             (0,'statusEffects',0,'Hit data'),(3,'resistPool',None,'Resistance pool'),
             (3,'stacksToApply',None,'Stacks'),(3,'statusEffect',None,'Burning status')]),
        make('Cyberware','Items.RavenEpicMKIII','Raven deck · data extraction',
             'A data extraction action checks the owner’s HasCyberdeck stat. The completion record names the target as recipient of WasQuickHacked. Additional target conditions remain.',[
             (None,'itemType',None,'Item class'),(None,'objectActions',0,'Device action'),
             (1,'instigatorPrereqs',0,'Owner gate'),(2,'statType',None,'Required stat'),(2,'comparisonType',None,'Comparison'),
             (2,'valueToCheck',None,'Threshold'),(1,'targetActivePrereqs',0,'Target gate'),
             (1,'completionEffects',2,'Completion'),(7,'recipient',None,'Recipient'),(7,'statusEffect',None,'Target status')],
             (2,'Owner.HasCyberdeck')),
        make('Perks','NewPerks.Cool_Left_Perk_2_1','Focus · post-hit check',
             'The first perk level has a three-part AND prerequisite. A damage event, held weapon checks and the aiming state precede the Focused status candidate.',[
             (None,'requiresPerks',0,'Required perk'),(None,'levels',0,'Level'),(1,'dataPackage',None,'Level package'),
             (2,'effectors',0,'Effector'),(3,'prereqRecord',None,'Condition'),(4,'aggregationType',None,'Operator'),
             (4,'nestedPrereqs',0,'Hit gate'),(6,'pipelineStage',None,'Hit stage'),(4,'nestedPrereqs',1,'Weapon gate'),
             (4,'nestedPrereqs',2,'Aiming gate'),(3,'statusEffect',None,'Focus status')]),
        make('Abilities','Ability.CanUseOpticalCamo','Optical camo · use and activation',
             'The owner stat gates use. A separate four-part effector condition includes a slot check. Supplying the owner stat alone leaves activation unresolved.',[
             (None,'prereqsForUse',0,'Use gate'),(0,'statType',None,'Required stat'),(0,'comparisonType',None,'Comparison'),
             (0,'valueToCheck',None,'Threshold'),(None,'abilityPackage',None,'Ability package'),
             (4,'effectors',0,'Effector'),(5,'prereqRecord',None,'Activation gate'),
             (6,'aggregationType',None,'Operator'),(6,'nestedPrereqs',1,'Slot gate'),(8,'prereqClassName',None,'Slot handler'),
             (5,'statusEffect',None,'Cloaking status')],(0,'Owner.CanUseOpticalCamo')),
        make('Vehicles','Vehicle.panam_panzer','Panam’s Panzer · cannon to explosion',
             'The first mounted weapon binds the Panzer cannon slot, the shoot_cannon animation event and a projectile. Its explosion has the tag bullet_explosion_panzer and a stored range of 7.',[
             (None,'weapons',0,'Mount'),(0,'slot',None,'Cannon slot'),(0,'weaponShootAnimEvent',None,'Animation event'),
             (0,'item',None,'Mounted item'),(3,'attacks',0,'Projectile'),(4,'explosionAttack',None,'Explosion'),
             (5,'effectName',None,'Effect family'),(5,'effectTag',None,'Effect tag'),(5,'range',None,'Stored range')]),
        make('Consumables','Items.JudyDrink1','Judy’s drink · Sated',
             'Completing the Drink action points to Sated. Separate additive modifiers store 450 for maximum duration and about 0.05 for the stamina regeneration multiplier.',[
             (None,'objectActions',0,'Use action'),(0,'actionName',None,'Action'),(0,'completionEffects',0,'Completion'),
             (2,'statusEffect',None,'Sated status'),(3,'duration',None,'Duration group'),
             (4,'statModifiers',0,'Duration modifier'),(5,'statType',None,'Duration stat'),(5,'value',None,'Duration input'),
             (3,'packages',0,'Buff package'),(8,'stats',0,'Stat modifier'),(9,'statType',None,'Regeneration stat'),
             (9,'value',None,'Regeneration input'),(5,'modifierType',None,'Duration operation'),
             (9,'modifierType',None,'Regeneration operation')]),
        make('AI actions','AbilityActions.BerserkActivation','NPC Berserk · activation guards',
             'Five activation checks include an inverted test for an existing Berserk buff. The first subaction requests that buff on the owner and names status_berserk as a visual.',[
             (None,'activationCondition',None,'Activation gate'),(0,'condition',None,'AND group'),
             (1,'AND',0,'Existing buff'),(2,'invert',None,'Inversion'),(2,'statusEffect',None,'Checked status'),
             (1,'AND',1,'Down state'),(1,'AND',2,'Health'),(1,'AND',3,'Melee states'),(1,'AND',4,'Squad ticket'),
             (None,'subActions',0,'Subaction'),(9,'target',None,'Target'),(9,'apply',None,'Apply'),
             (9,'statusEffects',0,'Requested status'),(12,'VFX',0,'Visual record'),(13,'name',None,'Visual label')])]


def build(out):
    out.executescript(DDL)
    with closing(open_readonly(SOURCE)) as c,closing(open_readonly(CONDITIONS)) as cond:
        c.execute('pragma cache_size=-180000')
        pins=dict(c.execute('select * from metadata'))
        cp=dict(cond.execute('select * from metadata'))
        require(cp['generation']==pins['generation'],'Condition generation mismatch')
        out.executemany('INSERT INTO metadata VALUES(?,?)',dict(version=VERSION,generation=pins['generation'],
                        **{cat:pins[cat] for cat in ROOTS}).items())
        report=dict(version=VERSION,generation=pins['generation'],catalogs={})
        for s,cat,edition,file,digest in c.execute('SELECT s,cat,edition,file,sha FROM source ORDER BY s'):
            require(current(HOME,cat).stem==cat+'-'+pins[cat] and cp[cat]==pins[cat],'Stale stock')
            require(sha256((ROOTS[cat]/'r6/cache'/file).read_bytes()).hexdigest()==digest and
                    cond.execute('SELECT sha FROM source WHERE s=?',(s,)).fetchone()[0]==digest,'Stale cache')
            demos=examples(c,s,cat,edition,defaultdict(dict))
            stats,counts=index(c,cond,out,s)
            for demo in demos:
                demo['counts']=dict(stats[demo['domain']])
            out.execute('INSERT INTO source VALUES(?,?,?,?,?)',(s,cat,edition,digest,compact(counts)))
            catdata=report['catalogs'].setdefault(cat,dict(snapshot=pins[cat],editions={}))
            gaps=missing(out,s)
            require(len(gaps)==counts['missingLinks'],'Missing target accounting')
            catdata['editions'][edition]=dict(sha=digest,counts=counts,examples=demos,missing=gaps,
                summary=f"{counts['roots']:,} starting records across seven families. {counts['statusRoots']:,} reach a status link and {counts['gatedRoots']:,} reach a condition or a required perk in the selected fields.",
                findings=[dict(title=d['title'],detail=d['summary']) for d in demos])
            print(cat,edition,counts,flush=True)
            out.commit()
        require(out.execute('pragma quick_check').fetchone()[0]=='ok','Invalid gameplay links')
        return report


def missing(db,s):
    # A dictionary label can explain an ID. Its cache definition remains independently required.
    with closing(open_readonly(DEST/'p4-dictionary.sqlite')) as labels:
        gaps=[]
        for raw, in db.execute("SELECT data FROM arc WHERE s=? AND data LIKE '%\"targetAt\":null%'",(s,)):
            step=json.loads(raw)
            names=[dict(r) for r in labels.execute('SELECT name,at,ord FROM label WHERE k=? AND space=0',(step['to'],))
                   if twid(r['name'])==int(step['to'])]
            gaps.append(dict(step=step,dictionary=names,reason='No target record in this cache. Label only.'))
        return gaps


def check():
    data=json.loads(REPORT.read_text('utf8'))
    with closing(open_readonly(SOURCE)) as c, closing(open_readonly(DB)) as db:
        require(db.execute('pragma quick_check').fetchone()[0]=='ok','Domains integrity failed')
        pins=dict(db.execute('SELECT * FROM metadata'))
        require(pins['generation']==data['generation'] and pins['version']==data['version']==VERSION,
                'Report version mismatch')
        require(db.execute('SELECT count(*) FROM source').fetchone()[0]==4,'Missing cache')
        for s,cat,edition,digest,counts in db.execute('SELECT * FROM source'):
            source=data['catalogs'][cat]['editions'][edition]
            require(source['counts']==json.loads(counts) and source['sha']==digest,'Stale counts')
            cache=c.execute('SELECT file,sha FROM source WHERE s=? AND cat=? AND edition=?',(s,cat,edition)).fetchone()
            require(cache and cache['sha']==digest==sha256((ROOTS[cat]/'r6/cache'/cache['file']).read_bytes()).hexdigest(),
                    'Cache no longer matches this index')
            require(pins[cat]==data['catalogs'][cat]['snapshot'],'Report snapshot mismatch')
            require(missing(db,s)==source['missing'],'Changed missing targets')
            stats={d['domain']:d['counts'] for d in source['examples']}
            require(set(stats)==set(DOMAINS),'Missing family')
            # Audit every page projection, including shared nodes, empty roots and cyclic links.
            roles=dict(db.execute('SELECT edge,role FROM arc WHERE s=?',(s,)))
            seen=set()
            for row in db.execute('SELECT links,gates,statuses,triggers,projection FROM root WHERE s=?',(s,)):
                ids=json.loads(zlib.decompress(row['projection']))
                actual=Counter(roles[edge] for edge in ids)
                require(len(set(ids))==len(ids)==row['links'] and row['gates']==actual['Gate']
                        and row['statuses']==actual['Status'] and row['triggers']==actual['Trigger'],
                        'Stored projection totals disagree')
                seen.update(ids)
            require(len(seen)==len(roles)==source['counts']['uniqueLinks'],'Unaccounted reference')
            demos=examples(c,s,cat,edition,stats)
            require(demos==source['examples'],'Changed trace fields')
            for d in demos:
                found=search(cat,edition,d['domain'],d['item']['name'])
                page=inspect(cat,edition,d['item']['id'])
                require(found['total'] and page['item']['name']==d['item']['name'],'Missing example query')
                require(search(cat,edition,d['domain'])['total']==d['counts']['roots'],'Root count discrepancy')
                require(all(r['recordAt'] and r['valueAt'] and r['flat'] for r in page['steps']),'Missing evidence')
    print('Verified all 28 traces, 24 gate scenarios, typed source positions and root counts.')


if __name__=='__main__':
    with exclusive(DEST,'p4-domains'):
        if '--check' not in sys.argv:
            stage=DEST/(uuid4().hex+'.domains.stage.sqlite')
            with closing(sqlite3.connect(stage)) as out:
                result=build(out)
            stage.replace(DB)
            pending=REPORT.with_suffix('.stage.json')
            pending.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')
            pending.replace(REPORT)
        check()

