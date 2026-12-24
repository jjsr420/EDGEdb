"""Audit the original condition boundary, quarantine mismatched fields and replay real scenarios."""
from collections import defaultdict,Counter
from contextlib import closing
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,open_readonly,exclusive
from edgedb.p4_conditions import DB,_visit
from edgedb.p4_conditions_extra import decide,QUALITY
from tools.selection_equipment import DB as EQUIPMENT, compact, twid
from tools.p4_conditions import require,verify,report

REPORT = ROOT/'planning/p4-rules.json'
GLOSSARY = HOME/'structures/p4-dictionary.sqlite'
SCRIPTS = HOME/'structures/p4-scripts.sqlite'
REV = 'p4-rules-1'


def audit_suffix(dictionary,k,field):
    labels = [name for name, in dictionary.execute('SELECT name FROM label WHERE space=1 AND k=?',(int(field['flat']),))]
    valid = [n for n in labels if n.endswith('.'+field['field']) and twid(n.rsplit('.',1)[0])==k]
    return labels if labels and not valid else []


def threshold(src,s,field):
    key = int(field['value'][0])
    rec = src.execute("SELECT at,name,fields FROM definition WHERE s=? AND k=? AND kind='ConstantStatModifier'", (s,key)).fetchone()
    if not rec:
        return None
    at,name,blob = rec
    facts = {}
    for p,flat,pos,g,i in json.loads(blob):
        if p in ('value','modifierType'):
            v,val = src.execute('SELECT v,at FROM datum WHERE s=? AND g=? AND i=?',(s,g,i)).fetchone()
            facts[p] = dict(value=json.loads(v),flat=str(flat),at=pos,valueAt=val)
    if 'value' in facts and facts.get('modifierType',{}).get('value')=='Additive':
        return dict(id=str(key),name=name,at=at,fields=facts)


def install(db,src):
    """Run on a private stage only, preserving the original handler and boundary membership."""
    with closing(open_readonly(GLOSSARY)) as gloss:
        db.execute('CREATE TABLE rule(s INTEGER,k INTEGER,criterion TEXT,boundary TEXT,PRIMARY KEY(s,k)) WITHOUT ROWID')
        db.execute('CREATE TABLE rejected(s INTEGER,k INTEGER,field TEXT,labels TEXT)')
        for s,cat,edition,raw in db.execute('SELECT s,cat,edition,counts FROM source ORDER BY s').fetchall():
            saved = json.loads(raw)
            counts = saved['counts']
            modes = Counter(saved['byMode'])
            counts['previousBoundary'] = counts['boundary']
            counts['scriptCandidates'] = counts['scriptFields']
            counts['rejectedSuffixes'] = 0
            adjusted = []
            empty = 0
            rules = []
            for k,h,old,blob in db.execute("SELECT k,handler,mode,fields FROM node WHERE s=? AND (mode='boundary' OR fields LIKE '%scriptSuffix%')",(s,)):
                fields = {}
                changed = False
                for field in json.loads(blob):
                    if field['origin']=='scriptSuffix':
                        conflict = audit_suffix(gloss,k,field)
                        if conflict:
                            changed = True
                            counts['rejectedSuffixes']+=1
                            db.execute('INSERT INTO rejected VALUES(?,?,?,?)',(s,k,compact(field),compact(conflict)))
                            for cond,dst in db.execute('SELECT isCondition,dst FROM link WHERE s=? AND src=? AND flat=?',(s,k,int(field['flat']))).fetchall():
                                counts['conditionLinks']-=cond
                                counts['references']-=1
                                if not src.execute('SELECT 1 FROM definition WHERE s=? AND k=?',(s,dst)).fetchone():
                                    counts['missingTargets']-=1
                            db.execute('DELETE FROM link WHERE s=? AND src=? AND flat=?',(s,k,int(field['flat'])))
                            continue
                    fields[field['field']] = field
                if changed and not any(f['origin']=='scriptSuffix' for f in fields.values()):
                    empty+=1
                mode = old
                if old=='boundary':
                    rule,reason = decide(h,fields)
                    if rule and rule['mode']=='pool':
                        modifier = threshold(src,s,fields['valueToCheck'])
                        if modifier:
                            rule.update(expected=modifier['fields']['value']['value'],modifier=modifier)
                        else:
                            rule,reason = None,'nonconstant stat threshold'
                    if rule:
                        mode=rule['mode']
                        modes[mode]+=1
                        modes['boundary']-=1
                    rules.append((s,k,compact(rule) if rule else None,reason))
                if changed or old!=mode:
                    adjusted.append((mode,compact(list(fields.values())),s,k))
            require(len(rules)==counts['previousBoundary'],'Incomplete original boundary')
            db.executemany('INSERT INTO rule VALUES(?,?,?,?)',rules)
            db.executemany('UPDATE node SET mode=?,fields=? WHERE s=? AND k=?',adjusted)
            counts['fields']-=counts['rejectedSuffixes']
            counts['scriptFields']-=counts['rejectedSuffixes']
            counts['dynamicOwners']-=empty
            counts['boundary']=modes['boundary']
            counts['newlyModelled']=counts['previousBoundary']-counts['boundary']
            saved['byMode']=modes
            db.execute('UPDATE source SET counts=? WHERE s=?',(compact(saved),s))
            print(cat,edition,'updated',counts['newlyModelled'],'remaining',counts['boundary'],'quarantined',counts['rejectedSuffixes'],flush=True)
    db.execute('INSERT INTO metadata VALUES(?,?)',('rules',REV))


def upgrade():
    """One-time migration of the retained Phase 4 index. Full rebuild also runs install()."""
    with closing(open_readonly(DB)) as reader:
        if dict(reader.execute('SELECT * FROM metadata')).get('rules')==REV:
            return
        stage = DB.with_suffix('.'+uuid4().hex+'.sqlite')
        with closing(sqlite3.connect(stage)) as target,closing(open_readonly(EQUIPMENT)) as src:
            reader.backup(target)
            install(target,src)
            target.commit()
    verify(stage)
    for attempt in range(20):
        try:
            os.replace(stage,DB)
            break
        except PermissionError:
            if attempt==19:
                raise
            time.sleep(.25)
    report()


def controls(db,s,edition):
    event = dict(callbackType='HitTriggered',pipelineStage='Process',pipelineType='Damage',isMiss=False,selfInflictedPressureWave=False)
    quality = 'Vendors.Gunsmith_inline37' if edition=='ep1' else 'Vendors.Gunsmith_inline52'
    tag = 'FragGrenade' if edition=='ep1' else 'EMPGrenade'
    recipe = 'LootTables.Loot_ma_wat_nid_06_inline20' if edition=='ep1' else 'LootTables.Loot_ma_wat_nid_06_inline19'
    def actor(**obs):
        return {'actors':{'Owner':obs}}
    def slot(item):
        return actor(equipment={'AttachmentSlots.WeaponLeft':item})
    def pct(number):
        return {'pools':{'Subject':{'Health':{'percent':number}}}}
    for name,good,bad in [
        ('Perks.IsWeaponMelee',dict(hit=dict(event,weaponTypes=['Melee'])),dict(hit=dict(event,weaponTypes=['Ranged']))),
        ('Perks.IsPlayerInLowHealth',pct(40),pct(41)),
        ('Condition.HasSMG_inline1',slot('Items.Preset_Pulsar_Default'),slot('Items.Preset_Nue_Jackie')),
        ('Condition.Cloaked',actor(statusEffects=['BaseStatusEffect.Cloaked']),actor(statusEffects=[])),
        ('Condition.ManBig',actor(abilities=['Ability.IsManBig']),actor(abilities=[])),
        ('Condition.InStatesEquip',actor(states=['Equip']),actor(states=[])),
        (recipe,dict(recipes=[]),dict(recipes=['Items.EpicChainswordRecipe'])),
        ('LootTables.RareQuickhacks_inline8',dict(quickhacks=[]),dict(quickhacks=['Items.BrainMeltLvl2Program'])),
        (quality,dict(firstTaggedQuality={tag:'EpicPlus'}),dict(firstTaggedQuality={tag:'Legendary'})),
        ('LootTables.QuickhackTable_inline9',dict(equippedCyberdeckQuality=6),dict(equippedCyberdeckQuality=8)),
        ('Items.SandevistanC1MK1_inline8',dict(states={'TimeDilationPSM':'Sandevistan'}),dict(states={'TimeDilationPSM':'Default'})),
        ('Prereqs.IsNotBoss_inline0',dict(npcRarity='Normal'),dict(npcRarity='Boss')),
        ('Condition.HitSignal',dict(signals=['HitSignal']),dict(signals=[])),
        ('Condition.PreviousAttackNameMove',dict(previousAttack='Move'),dict(previousAttack='Hammer')),
    ]:
        tests = [dict(_visit(db,s,name,sc,(),[512]),scenario=sc) for sc in (good,bad,{})]
        require([r['result'] for r in tests]==['true','false','unknown'],
                f'{name} expected true, false, unknown. Got {[(r["result"],r["reason"]) for r in tests]}')
        def slim(r,*keys):
            return {k:r[k] for k in ('scenario','result','reason',*keys)}
        yield dict(**slim(tests[0],'id','name','kind','handler','mode','at','fields','criterion'),
                   alternative=slim(tests[1]),absent=slim(tests[2]))


def script_evidence(cat):
    with closing(open_readonly(SCRIPTS)) as db:
        for owner,function in [('RPGManager','ConvertQualityToCombinedValue'),('PlayerDoesntHaveRecipePrereq','IsFulfilled'),
           ('PlayerDoesntHaveQuickhackPrereq','IsFulfilled'),('RarityOfEquippedConsumableItemPrereq','IsFulfilled'),
           ('RarityOfEquippedCyberdeckPrereq','IsFulfilled'),('NPCRarityPrereq','IsFulfilled'),
           ('PlayerStateMachinePrereq','Evaluate'),('GenericHitPrereqState','Evaluate'),
           ('AttackTypeHitPrereqCondition','Evaluate'),('WeaponTypeHitPrereqCondition','Evaluate'),
           ('StatPoolPrereq','CompareValues')]:
            found = db.execute("""SELECT id,name,at,body,end FROM symbol WHERE cat=? AND kind='function' AND owner=?
                   AND (name=? OR name LIKE ?)""",(cat,owner,function,function+';%')).fetchall()
            require(len(found)==1,'Ambiguous rule evidence for '+owner)
            d = dict(found[0])
            d['owner'] = owner
            d['calls'] = [dict(r) for r in db.execute('SELECT name,kind,at FROM site WHERE cat=? AND src=? ORDER BY at',(cat,d['id']))]
            yield d


def edition_report(db,s,cat,edition,sha,raw):
    original = json.loads(raw)['counts']
    old = original['previousBoundary']
    handlers = defaultdict(Counter)
    modes,reasons = Counter(),Counter()
    ids = defaultdict(list)
    for k,h,mode,why,criterion in db.execute("""SELECT k,handler,mode,boundary,criterion FROM rule
                     JOIN node USING(s,k) WHERE s=? ORDER BY k""",(s,)):
        handlers[h]['previousBoundary']+=1
        if criterion:
            require(json.loads(criterion)['mode']==mode and not why,'Mode mismatch')
            modes[mode]+=1
            handlers[h]['newlyModelled']+=1
        else:
            require(why and mode=='boundary','No boundary reason')
            handlers[h]['remainingBoundary']+=1
            reasons[why]+=1
            ids[why].append(str(k))
        # Replay every original record without inputs, including nested checks.
        require(_visit(db,s,k,{},(),[512])['result']=='unknown','Missing inputs produced certainty for '+str(k))
    require(sum(reasons.values())+sum(modes.values())==old,'Lost boundary records')
    require(sum(reasons.values())==original['boundary'],'Boundary count mismatch')
    examples = list(controls(db,s,edition))
    quarantined = [dict(id=str(k),candidate=json.loads(field),dictionary=json.loads(labels))
                   for k,field,labels in db.execute('SELECT k,field,labels FROM rejected WHERE s=? ORDER BY k',(s,))]
    counts = dict(previousBoundary=old,newlyModelled=sum(modes.values()),remainingBoundary=sum(reasons.values()),
                  records=original['nodes'],handlers=len(handlers),examples=len(examples),controls=3*len(examples),
                  missingInputReplays=old,rejectedSuffixes=len(quarantined),retainedSuffixes=original['scriptFields'])
    summary = (f"{counts['newlyModelled']:,} of {old:,} previously unsupported conditions now have scenario rules. "
               f"{counts['remainingBoundary']:,} still lack rules. All {old:,} stay unknown without observations.")
    findings = [
        dict(title='An observed hit still has conditions',detail=f"{modes['hitEvent']:,} callback checks now compare event type, pipeline and stage. A failed operand blocks the group. Missing shot history stays unknown when required."),
        dict(title='Cyberdeck quality tests equality',detail='The compiled check compares the deck quality value to minimumQuality using equality. Quality 6 passes the example while 8 fails. The consumable check uses a separate ordered quality scale.'),
        dict(title='Checks keep the correct actor',detail=f"{modes['actorStatus']:,} effect checks read an explicit target such as Owner or CombatTarget. Supplying a status for another actor leaves the result unknown."),
        dict(title='Conflicting field names removed',detail=f"{len(quarantined)} script suffixes reproduced a flat ID belonging to a different full name. Their original evidence is retained in the audit.")
    ]
    return dict(sha=sha,counts=counts,summary=summary,findings=findings,examples=examples,
                modes=modes,byHandler=handlers,remainingReasons=reasons,remainingIds=ids,quarantined=quarantined)


def publish(check=False):
    with closing(open_readonly(DB)) as db:
        pins = dict(db.execute('SELECT * FROM metadata'))
        require(pins['rules']==REV,'Unexpected condition revision')
        data = dict(version=REV,generation=pins['generation'],catalogs={},qualityOrder=QUALITY)
        for s,cat,edition,sha,ss,raw in db.execute('SELECT s,cat,edition,sha,scriptSha,counts FROM source ORDER BY s'):
            if cat not in data['catalogs']:
                data['catalogs'][cat] = dict(snapshot=pins[cat],scriptSha=ss,symbols=list(script_evidence(cat)),editions={})
            v = edition_report(db,s,cat,edition,sha,raw)
            data['catalogs'][cat]['editions'][edition] = v
            print(cat,edition,v['counts'],flush=True)
    if check:
        require(REPORT.read_text('utf8')==json.dumps(data,ensure_ascii=False,indent=2)+'\n','Stale rule audit')
    else:
        stage = REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        stage.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        os.replace(stage,REPORT)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    options=parser.parse_args()
    with exclusive(HOME/'structures','p4-conditions'):
        if not options.check:
            upgrade()
        publish(options.check)
