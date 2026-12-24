"""Census of stored item events with a replayable conditional cyberware branch."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.p4_chain import DB, VERSION, evaluate, evaluate_control
from edgedb.storage import HOME, current, open_readonly, exclusive
from tools.selection_equipment import DB as SOURCE, compact, twid
from tools.index_packages import DEST, ROOTS
from tools.impact_components import require
from tools.p4_chain_visuals import build_visuals, VERSION as VIS_VERSION

REPORT = ROOT/'planning/p4-chain.json'
ITEM = 'Items.AdvancedKerenziovBoostSystemLegendaryPlus'
EVENTS = ('OnAttach','OnEquip','OnLooted')
DDL = """
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE source(s INTEGER PRIMARY KEY,cat TEXT,edition TEXT,sha TEXT,counts TEXT,control TEXT,
                    UNIQUE(cat,edition));
CREATE TABLE itemEvent(s INTEGER,item INTEGER,event TEXT,idx INTEGER,package INTEGER);
CREATE TABLE action(s INTEGER,item INTEGER,event TEXT,idx INTEGER,package INTEGER,
                    ordinal INTEGER,effector INTEGER,kind TEXT,prereq INTEGER,status INTEGER,
                    nStats INTEGER,nVFX INTEGER);
CREATE TABLE edge(s INTEGER,src INTEGER,field TEXT,idx INTEGER,dst INTEGER);
CREATE TABLE fx(s INTEGER,record INTEGER,label TEXT,flat INTEGER,at INTEGER,valueAt INTEGER);
CREATE INDEX byItem ON action(s,item);
CREATE INDEX byStatus ON action(s,status);
CREATE INDEX bySource ON edge(s,src);
CREATE INDEX byTarget ON edge(s,dst);
CREATE INDEX byEvent ON itemEvent(s,item,event);
CREATE INDEX byFx ON fx(s,record);
"""


def census(c, s, out):
    """Bounded direct branches. Retain original ordinals and duplicate occurrences."""
    items = {k for k, in c.execute("SELECT k FROM definition WHERE s=? AND family='Items'",(s,))}
    records = {k:kind for k,kind in c.execute('SELECT k,kind FROM definition WHERE s=?',(s,))}
    look = defaultdict(list)
    fields = (*EVENTS,'stats','effectors','prereqRecord','statusEffect','packages','VFX','equipArea','equipPrereqs')
    for src, field, idx, dst in c.execute('''SELECT src,field,idx,dst FROM reference NOT INDEXED
            WHERE s=? AND field IN (''' + ','.join('?'*len(fields))+')', (s,*fields)):
        look[src,field].append((idx,dst))
    out.executemany('INSERT INTO edge VALUES(?,?,?,?,?)',
                    ((s,k,f,i,d) for (k,f),rows in look.items() for i,d in rows))
    events, paths = [], []
    counts = Counter(items=len(items))
    stats = Counter()
    for key in sorted(items):
        for event in EVENTS:
            for idx, package in look.get((key,event),()):
                events.append((s,key,event,idx,package))
                counts[event] += 1
                if records.get(package) != 'GameplayLogicPackage':
                    counts['otherEventTargets'] += 1
                    continue
                for ordinal, eff in look.get((package,'effectors'),()):
                    prereq = look.get((eff,'prereqRecord'),[])
                    status = look.get((eff,'statusEffect'),[])
                    require(len(prereq)<=1 and len(status)<=1,'Unexpected scalar cardinality')
                    pre = prereq[0][1] if prereq else None
                    dst = status[0][1] if status else None
                    n_stats = sum(len(look.get((glp,'stats'),())) for _,glp in look.get((dst,'packages'),()))
                    n_fx = len(look.get((dst,'VFX'),()))
                    paths.append((s,key,event,idx,package,ordinal,eff,records.get(eff),pre,dst,n_stats,n_fx))
                    if dst:
                        stats[event] += 1
                        counts['withPrereq'] += int(bool(pre))
                        counts['withVisual'] += int(bool(n_fx))
                        counts['withStats'] += int(bool(n_stats))
                        counts['withAll'] += int(bool(n_fx and n_stats and pre))
                        counts['statusMissing'] += int(dst not in records)
                        counts['applyPaths'] += int(records.get(eff)=='ApplyStatusEffectEffector')
    counts.update(eventLinks=len(events),eventItems=len({r[1] for r in events}),effectorPaths=len(paths),
                  statusPaths=sum(stats.values()),statusItems=len({r[1] for r in paths if r[9]}),
                  statuses=len({r[9] for r in paths if r[9]}))
    out.executemany('INSERT INTO itemEvent VALUES(?,?,?,?,?)',events)
    out.executemany('INSERT INTO action VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',paths)
    for k,kind in records.items():
        if kind=='StatusEffectFX':
            step = read_step(c,s,k,'name')
            out.execute('INSERT INTO fx VALUES(?,?,?,?,?,?)',(s,k,step['value'],step['flat'],step['at'],step['valueAt']))
            counts['fxRecords'] += 1
    return dict(counts), dict(stats)


def read_step(c, s, key, field, idx=None):
    rec = c.execute('SELECT name,kind,fields,at FROM definition WHERE s=? AND k=?',(s,key)).fetchone()
    rows = [row for row in json.loads(rec['fields']) if row[0]==field]
    require(len(rows)==1, f'Expected one {key}.{field} flat')
    _, flat, at, g, i = rows[0]
    raw = c.execute('SELECT v,at,size,kind FROM datum JOIN pool USING(s,g) WHERE s=? AND g=? AND i=?',
                    (s,g,i)).fetchone()
    value = json.loads(raw['v'])
    if idx is not None:
        require(type(value) is list and 0<=idx<len(value),'Unexpected array ordinal')
        value = value[idx]
    dst = target = None
    kind = raw['kind']
    if kind in ('TweakDBID','array:TweakDBID') and value not in ('0', []):
        require(not isinstance(value,list),'Select a single reference ordinal')
        dst = str(value)
        require(c.execute('SELECT count(*) FROM reference WHERE s=? AND src=? AND field=? AND idx IS ? AND dst=?',
                          (s,key,field,idx,dst)).fetchone()[0]==1,'Reference disagreement')
        kind,target = c.execute('SELECT kind,name FROM definition WHERE s=? AND k=?',(s,dst)).fetchone()
    return {'id':str(key),'from':rec['name'],'recordAt':rec['at'],'field':field,'idx':idx,'to':dst,
            'target':target,'kind':kind,'flat':str(flat),'at':at,'valueAt':raw['at'],'size':raw['size'],
            'value':value,'type':raw['kind'],'pool':g,'entry':i}


def calls(cat, generation, handlers):
    links = []
    wanted = {'StatusEffectPrereq':{'Initialize':['StatusEffect','CheckType','Invert'],
                                    'IsFulfilled':['HasStatusEffect']},
              'ApplyStatusEffectEffector':{'ActionOn':['ProcessAction'], 'Initialize':['StatusEffect'],
                                            'ProcessAction':['ApplyStatusEffect'],
                                            'ApplyStatusEffect':['ApplyStatusEffect']}}
    require(set(wanted)==handlers,'Unexpected script class')
    with closing(open_readonly(DEST/'p4-scripts.sqlite')) as sc:
        pins = dict(sc.execute('SELECT * FROM metadata'))
        require(pins['generation']==generation,'Script version mismatch')
        for handler,methods in wanted.items():
            for r in sc.execute("""SELECT s.owner,s.name,s.signature,t.src,t.at,x.id dst,x.owner target,
                           x.name method,x.signature targetSignature,x.native
                   FROM symbol z CROSS JOIN symbol s ON s.cat=z.cat AND s.parent=z.id
                   CROSS JOIN site t ON t.cat=s.cat AND t.src=s.id
                   CROSS JOIN candidate a ON a.cat=t.cat AND a.at=t.at
                   CROSS JOIN symbol x ON x.cat=a.cat AND x.id=a.dst
                   WHERE z.cat=? AND z.name=? AND z.kind='class' AND t.kind='direct'
                   ORDER BY t.at""",(cat,handler)):
                if r['method'].split(';')[0] in methods.get(r['name'].split(';')[0],[]):
                    links.append(dict(r))
        needed = {(owner,name,method) for owner,methods in wanted.items()
                  for name,x in methods.items() for method in x}
        require(needed == {(r['owner'],r['name'].split(';')[0],r['method'].split(';')[0])
                           for r in links},'Script evidence changed')
        return pins[cat+'Sha256'], links


def visual(db, cat, label):
    choices = []
    with closing(open_readonly(current(HOME,cat))) as stock:
        rows = db.execute("""SELECT * FROM visual indexed by byLabel CROSS JOIN visualHost indexed by byPID USING(pid)
                          WHERE label=? AND cat=? ORDER BY sid,ordinal,chunk,component,handleAt""",(label,cat))
        candidates = defaultdict(list)
        for r in rows:
            candidates[r['effect']].append(dict(r))
        for effect, group in candidates.items():
            names = [r[0] for r in stock.execute('SELECT DISTINCT name FROM names WHERE k=? ORDER BY name',(effect,))]
            providers = [dict(r) for r in stock.execute(
                'SELECT sid,ordinal,digest FROM providers WHERE k=? ORDER BY sid,ordinal',(effect,))]
            choices.append(dict(effect=effect,name=names[0] if len(names)==1 else None,names=names,
                                providers=providers,uses=len(group),hosts=len({r['depot'] for r in group}),
                                example=group[0]))
    return dict(label=label,candidates=choices,
                reason='Only the effect name links the TweakDB visual to these spawners. The active host is unknown.')


def example(c, s, cat, db, generation):
    steps = []
    def take(src, field, role, idx=None):
        row = read_step(c,s,src,field,idx)
        steps.append(dict(row,role=role))
        return int(row['to']) if row['to'] else row['value']

    item = twid(ITEM)
    take(item,'equipArea','Equipment area')
    package = take(item,'OnEquip','Equip package',0)
    equip = steps[-1]
    stat = take(package,'stats','Package modifier',0)
    take(stat,'statType','Time scale')
    take(stat,'modifierType','Operation')
    amount = take(stat,'value','Equip value')
    effector = take(package,'effectors','Conditional action',0)
    handler = take(effector,'effectorClassName','Effector class')
    require(take(effector,'inverted','Effector inversion') is False,'Inverted effect')
    prereq = take(effector,'prereqRecord','Condition')
    predicate = take(prereq,'prereqClassName','Condition class')
    require(take(prereq,'checkType','Comparison')==twid('CheckType.Record'),'Record check expected')
    require(take(prereq,'invert','Condition inversion') is False,'Inverted prerequisite')
    take(prereq,'statusEffect','Required buff')
    need = steps[-1]
    status = take(effector,'statusEffect','Applied buff')
    effect = steps[-1]
    package2 = take(status,'packages','Buff package',0)
    modifiers = []
    for (idx,) in c.execute("SELECT idx FROM reference WHERE s=? AND src=? AND field='stats' ORDER BY idx",(s,package2)):
        row = read_step(c,s,package2,'stats',idx)
        mod = int(row['to'])
        modifiers.append([dict(row,role='Buff modifier'),dict(read_step(c,s,mod,'statType'),role='Affected stat'),
                          dict(read_step(c,s,mod,'modifierType'),role='Operation'),
                          dict(read_step(c,s,mod,'value'),role='Buff value')])
    steps.extend(modifiers[0])
    fx = take(status,'VFX','Visual record',0)
    label = take(fx,'name','Visual label')
    control = dict(equipment=dict(id=str(item),name=ITEM,flat=equip['flat'],at=equip['at'],field='OnEquip',idx=0),
                   statusEffects=dict(id=need['to'],name=need['target'],flat=need['flat'],at=need['at'],
                                      field=need['field'],owner=need['id']))
    scenarios = []
    for title, scenario in [('Equipped with buff',dict(equipment=[ITEM],statusEffects=[need['target']])),
                            ('Unequipped',dict(equipment=[],statusEffects=[need['target']])),
                            ('Buff absent',dict(equipment=[ITEM],statusEffects=[])),
                            ('Buff unknown',dict(equipment=[ITEM])),
                            ('Equipment unknown',dict(statusEffects=[need['target']]))]:
        scenarios.append(dict(label=title,**evaluate_control(control,scenario)))
    digest, links = calls(cat,generation,{handler,predicate})
    vis = visual(db,cat,label)
    require(steps[0]['from']==ITEM and vis['candidates'],'Example missing')
    require([r['result'] for r in scenarios]==['true','false','false','unknown','unknown'],'Wrong scenario result')
    return control, dict(item=dict(id=str(item),kind='Item',name=ITEM),event='OnEquip',
        summary=f'The equip package adds {amount:.2f} to the Kerenzikov time-scale stat. With {need["target"]}, its effector can apply {effect["target"]} with {len(modifiers)} stamina cost modifiers and the visual label {label}.',
        steps=steps,modifiers=modifiers,scenarios=scenarios,scriptSha=digest,calls=links,visual=vis,
        boundary='Stored class names match script handlers. Calls inside those handlers are direct. Engine binding, actor selection and playback remain unobserved.')


def build(out):
    out.row_factory = sqlite3.Row
    out.executescript(DDL)
    with closing(open_readonly(SOURCE)) as c:
        c.execute('pragma cache_size=-120000')
        pins = dict(c.execute('SELECT * FROM metadata'))
        visual_pins = dict(out.execute('SELECT * FROM visualMetadata'))
        require(visual_pins['version']==VIS_VERSION and all(
            visual_pins[k]==pins[k] and current(HOME,k).stem==k+'-'+pins[k] for k in ROOTS),'Stock mismatch')
        report = dict(version=VERSION,generation=pins['generation'],catalogs={})
        out.executemany('INSERT INTO metadata VALUES(?,?)',dict(version=VERSION,generation=pins['generation'],
                        **{k:pins[k] for k in ROOTS}).items())
        for s,cat,edition,file,digest in c.execute('SELECT s,cat,edition,file,sha FROM source ORDER BY s'):
            require(sha256((ROOTS[cat]/'r6/cache'/file).read_bytes()).hexdigest()==digest,'Changed TweakDB cache')
            counts, events = census(c,s,out)
            control, demo = example(c,s,cat,out,pins['generation'])
            out.execute('INSERT INTO source VALUES(?,?,?,?,?,?)',(s,cat,edition,digest,compact(counts),compact(control)))
            row = report['catalogs'].setdefault(cat,dict(snapshot=pins[cat],editions={}))
            row['editions'][edition] = dict(sha=digest,file=file,counts=counts,statusByEvent=events,example=demo)
            print(cat,edition,counts,flush=True)
        require(len(report['catalogs'])==2 and all(set(row['editions'])=={'base','ep1'}
                for row in report['catalogs'].values()),'Incomplete sources')
        out.commit()
        require(out.execute('PRAGMA quick_check').fetchone()[0]=='ok','Chain integrity')
        return report


def verify():
    from edgedb.p4_conditions import evaluate as evaluate_condition
    report = json.loads(REPORT.read_text('utf8'))
    with closing(open_readonly(DB)) as db, closing(open_readonly(SOURCE)) as c:
        require(db.execute('pragma quick_check').fetchone()[0]=='ok','Database integrity')
        for s,cat,edition,sha,counts in db.execute('SELECT s,cat,edition,sha,counts FROM source'):
            record = report['catalogs'][cat]['editions'][edition]
            require(record['sha']==sha and record['counts']==json.loads(counts),'Changed source')
            result = example(c,s,cat,db,report['generation'])[1]
            require(result==record['example'],'Changed evidence')
            for row in result['scenarios']:
                check = evaluate(cat,edition,row['scenario'])
                require(all(check[k]==row[k] for k in ('result','reason','gates','state')),'Replay failed')
                gate = check['gates'][1]
                replay = evaluate_condition(cat,edition,gate['evidence']['owner'],row['scenario'])
                require(replay['result']==gate['result'],'Shared prerequisite evaluator mismatch')
    print('Verified two builds, four caches, direct handler calls, visual candidates and 20 scenarios.')


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--check',action='store_true')
    p.add_argument('--reuse-visuals',action='store_true')
    args = p.parse_args()
    with exclusive(DEST,'p4-chain'):
        if not args.check:
            stage = DEST/(uuid4().hex+'.p4-chain.stage.sqlite')
            with closing(sqlite3.connect(stage)) as out:
                if args.reuse_visuals:
                    with closing(open_readonly(DEST/'p4-chain-visual.stage.sqlite')) as prior:
                        prior.backup(out)
                else:
                    build_visuals(out)
                report = build(out)
            stage.replace(DB)
            pending = REPORT.with_suffix('.stage.json')
            pending.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
            pending.replace(REPORT)
        verify()

