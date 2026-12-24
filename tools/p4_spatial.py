"""Third pass on all four condition catalogs, with separate evidence for the previous pass."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.p4_conditions import DB, _visit, _source, search
from edgedb.p4_conditions_spatial import SPATIAL, VERSION, supported, values, FAMILY, attach
from edgedb.smart import unpack
from edgedb.storage import HOME, open_readonly, exclusive
from tools.p4_rules import SCRIPTS
from tools.p4_conditions import require
from tools.selection_equipment import DB as EQUIPMENT, ROOTS

REPORT=ROOT/'planning/p4-spatial.json'
SMART=HOME/'structures/smart.sqlite'
SAMPLE='depot:13849221550856283924'
DDL="""
CREATE TABLE source(s INTEGER PRIMARY KEY,cat TEXT,edition TEXT,generation TEXT,snapshot TEXT,
                    sha TEXT,scriptSha TEXT,version TEXT,UNIQUE(cat,edition));
CREATE TABLE mapping(s INTEGER,k INTEGER,newMode TEXT,family TEXT,reason TEXT,PRIMARY KEY(s,k)) WITHOUT ROWID;
CREATE TABLE ring(s INTEGER,name TEXT,id TEXT,distance REAL,tolerance REAL,at INTEGER,
                  distanceAt INTEGER,toleranceAt INTEGER,PRIMARY KEY(s,name)) WITHOUT ROWID;
"""


def classify(handler,fields,prior):
    if supported(handler,fields):
        return handler,FAMILY[handler],None
    if handler=='AISlotCond':
        return None,None,'equipment group, spawn or trigger mode'
    if handler=='AIMovementCond':
        return None,None,'movement policy or empty template'
    if handler=='AICommandCond':
        return None,None,'combat movement command policy'
    if handler=='TemporalPrereq':
        return None,None,'randomized or unspecified duration'
    return None,None,prior


def build():
    stage=SPATIAL.with_suffix('.'+uuid4().hex+'.sqlite')
    with closing(open_readonly(DB)) as db, closing(open_readonly(EQUIPMENT)) as src, closing(sqlite3.connect(stage)) as out:
        out.executescript(DDL)
        pins=dict(db.execute('SELECT * FROM metadata'))
        equip=dict(src.execute('SELECT * FROM metadata'))
        for s,cat,edition,file,sha,ss,raw in db.execute('SELECT * FROM source ORDER BY s'):
            require(pins[cat]==equip[cat] and pins['generation']==equip['generation'],'Condition source mismatch')
            require(src.execute('SELECT sha FROM source WHERE s=?',(s,)).fetchone()[0]==sha,'Mismatched equipment')
            out.execute('INSERT INTO source VALUES(?,?,?,?,?,?,?,?)',(s,cat,edition,pins['generation'],pins[cat],sha,ss,VERSION))
            for k,name,at,blob in src.execute("SELECT k,name,at,fields FROM definition WHERE s=? AND kind='AIRingType'",(s,)):
                props={}
                for field,_,pos,g,i in json.loads(blob):
                    if field in ('distance','tolerance'):
                        datum=src.execute('SELECT v,at FROM datum WHERE s=? AND g=? AND i=?',(s,g,i)).fetchone()
                        props[field]=json.loads(datum[0]),datum[1]
                out.execute('INSERT INTO ring VALUES(?,?,?,?,?,?,?,?)',
                            (s,name,str(k),props['distance'][0],props['tolerance'][0],at,props['distance'][1],props['tolerance'][1]))
            mapped=[]
            for k,h,fs,prior in db.execute("""SELECT k,handler,fields,boundary FROM rule CROSS JOIN node USING(s,k)
                                             WHERE s=? AND boundary IS NOT NULL AND mode='boundary' ORDER BY k""",(s,)):
                mapped.append((s,k,*classify(h,values(json.loads(fs)),prior)))
            require(len(mapped)==json.loads(raw)['counts']['boundary'],'Boundary scope changed')
            out.executemany('INSERT INTO mapping VALUES(?,?,?,?,?)',mapped)
            print(cat,edition,Counter(r[3] for r in mapped),flush=True)
        out.commit()
        require(out.execute('PRAGMA quick_check').fetchone()[0]=='ok','Spatial build integrity')
    os.replace(stage,SPATIAL)


def world(cat,src):
    with closing(open_readonly(SMART)) as db:
        row=db.execute('SELECT * FROM catalogs WHERE catalog=?',(cat,)).fetchone()
        require(row['snapshot']==src['snapshot'] and row['generation']==src['generation'],'World evidence drift')
        segment=db.execute("""SELECT sid,ordinal,k,sha,data FROM owners JOIN maps USING(sha)
                       WHERE catalog=? AND k=? ORDER BY sid,ordinal LIMIT 1""",(cat,SAMPLE)).fetchone()
        links=[dict(r) for r in db.execute(
            'SELECT * FROM links WHERE catalog=? AND target=? ORDER BY sid,ordinal,chunk,offset',(cat,SAMPLE))]
        require(bool(links),'No sector owner')
        nodes=unpack(segment['data'])['smart'][:3]
        require(len(nodes)==3 and all(n['type']=='gameCompiledCoverData' for n in nodes),'Expected three cover origins')
        p,q,r=[n['position'] for n in nodes]
        require(math.dist(p,q)<10<math.dist(p,r),'Distance fixture drift')
        summary=json.loads(row['summary'])
        return dict(provider=SAMPLE,sid=segment['sid'],ordinal=segment['ordinal'],sha=segment['sha'],
                    sectors=summary['sectors'],smartFiles=summary['checked'],records=summary['records'],
                    links=links,origins=[{k:n[k] for k in ('index','chunk','offset','position','type')} for n in nodes],
                    nearDistance=math.dist(p,q),farDistance=math.dist(p,r),
                    scope='Stored cover origins used as scenario coordinates. Actor roles are illustrative. No active route or cover assignment is implied.')


def compiled(cat,src):
    with closing(open_readonly(SCRIPTS)) as db:
        pins=dict(db.execute('SELECT * FROM metadata'))
        require(pins['generation']==src['generation'] and pins[cat]==src['snapshot'] and pins[cat+'Sha256']==src['scriptSha'],'Script revision mismatch')
        owners=('AICondition','AIActionHelper','TemporalPrereq','TemporalPrereqState','CurrentHighLevelNPCStatePrereq',
                'StatusEffectRemovedPrereq','TargetTypeHitPrereqCondition','InstigatorTypeHitPrereqCondition','SelfHitPrereqCondition')
        for owner in owners:
            for r in db.execute("""SELECT id,name,at,body,end FROM symbol WHERE cat=? AND kind='function' AND owner=? AND native=0 ORDER BY id""",(cat,owner)):
                name=r['name']
                head=name.partition(';')[0]
                if owner=='AICondition':
                    if not (head in ('CheckSpatial','CheckDistanceInternal','CheckZDiffInternal','CheckAngle2ObjInternal','CheckAngle3ObjInternal')
                            or (head=='Check' and any(h+'_Record' in name for h in FAMILY))):
                        continue
                elif owner=='AIActionHelper':
                    if 'GetDistanceRangeFromRingType' not in name or 'AIOptimalDistanceCond_Record' not in name:
                        continue
                elif head not in ('Initialize','Evaluate','IsFulfilled','CallbackRecall'):
                    continue
                calls=[dict(x) for x in db.execute('SELECT at,name,kind FROM site WHERE cat=? AND src=? ORDER BY at',(cat,r['id']))]
                yield dict(r,owner=owner,calls=calls)


def examples(db,s,world_data):
    p,q,r=[n['position'] for n in world_data['origins']]
    owner=lambda **props:dict(actors=dict(Owner=props))
    target=lambda **props:dict(actors=dict(CombatTarget=props))
    nav=lambda **props:dict(navigation={'Condition.CalculatePathStraightFullCheckToItem':props})
    mesh=lambda b:dict(navigation={'Condition.IsPlayerOnNavmesh':dict(center=True,behind=True,right=True,left=b)})
    cover=lambda k:dict(covers={'CurrentCover':dict(available=True,kind=k)})
    los=lambda b:dict(selectedCovers=[dict(id=1,ring='AIRingType.Far',usesLOS=b)])
    angle=lambda y:dict(positions=dict(Owner=[0,0,0],CombatTarget=[1,y,0]),uprightForward=dict(Owner=[1,0,0]))
    health=lambda n:owner(pools={'BaseStatPools.Health':dict(percent=n)})
    timer=lambda t:dict(timer=dict(lapsedTime=t))
    for name,yes,no in [
        ('Condition.TargetBelow10m',dict(positions=dict(Owner=p,CombatTarget=q)),dict(positions=dict(Owner=p,CombatTarget=r))),
        ('Condition.TargetBelow90deg',angle(1),angle(2)),
        ('Condition.OptimalDistanceFarRing',dict(positions=dict(Owner=p,CombatTarget=r)),dict(positions=dict(Owner=p,CombatTarget=q))),
        ('Condition.CalculatePathStraightFullCheckToItem',nav(pathFound=True,dynamicClear=True,wallHit=False),nav(pathFound=True,dynamicClear=True,wallHit=True)),
        ('Condition.IsPlayerOnNavmesh',mesh(True),mesh(False)),
        ('Condition.IsMoving',dict(movement={'isMoving':True}),dict(movement={'isMoving':False})),
        ('Condition.InLowCover',cover('Low'),cover('High')),
        ('Condition.ValidCoversWithLOSFar',los(True),los(False)),
        ('Condition.TargetIsAlive',target(present=True,isAlive=True),target(present=True,isAlive=False)),
        ('Condition.HealthBelow25perc',health(25),health(26)),
        ('Condition.HitTimeout7',owner(hitHistory=dict(time=20,last=13)),owner(hitHistory=dict(time=20,last=12))),
        ('Condition.TicketSync',dict(squad=dict(hasTickets=['AITicketType.Sync'])),dict(squad=dict(hasTickets=[]))),
        ('Condition.AICommand',owner(commands=['AICommand']),owner(commands=[])),
        ('Effectors.PlayerFinisher_inline0',timer(3),timer(2)),
    ]:
        results=[dict(_visit(db,s,name,sc,(),[512],True),scenario=sc) for sc in (yes,no,{})]
        require([r['result'] for r in results]==['true','false','unknown'],
                f'{name} unexpected results {[(r["result"],r["reason"]) for r in results]}')
        def slim(row,full=False):
            keys=['scenario','result','reason','observations','geometry','ring','query']
            if full:
                keys.extend(['id','name','kind','handler','mode','at','fields','criterion'])
            return {k:row[k] for k in keys if k in row}
        saved=slim(results[0],True)
        if name in ('Condition.TargetBelow10m','Condition.OptimalDistanceFarRing'):
            saved['world']=world_data
        yield dict(saved,alternative=slim(results[1]),absent=slim(results[2]))


def edition_summary(db,s,src,raw,w):
    old=json.loads(raw)['counts']
    by_h=defaultdict(Counter)
    new=Counter()
    remaining=defaultdict(list)
    n=0
    for k,h,fields,prior,mode,family,reason in db.execute("""SELECT k,handler,fields,boundary,newMode,family,reason FROM spatial.mapping
            JOIN node USING(s,k) JOIN rule USING(s,k) WHERE s=? ORDER BY k""",(s,)):
        n+=1
        require((mode,family,reason)==classify(h,values(json.loads(fields)),prior),'Stale condition classification')
        result=_visit(db,s,k,{},(),[512],True)
        require(result['result']=='unknown',f'Unjustified certainty on {h} {k}')
        if mode:
            new[family]+=1
            by_h[h]['newlyModelled']+=1
            require(result['mode']==mode and result.get('observations'),f'No reproducible checks for {k} ({h})')
        else:
            remaining[reason].append(str(k))
            by_h[h]['remainingBoundary']+=1
    require(n==old['boundary'],'Boundary audit scope')
    reasons={label:len(items) for label,items in sorted(remaining.items(),key=lambda r:(-len(r[1]),r[0]))}
    controls=list(examples(db,s,w))
    counts=dict(previousBoundary=n,newlyModelled=sum(new.values()),remainingBoundary=sum(reasons.values()),
                originalBoundary=old['previousBoundary'],records=old['nodes'],controls=len(controls)*3,examples=len(controls),
                missingInputReplays=n,**new)
    require(counts['newlyModelled']+counts['remainingBoundary']==n,'Record accounting')
    summary=(f"{counts['newlyModelled']:,} more records have scenario rules. {counts['remainingBoundary']:,} still need evidence. "
             f"All {n:,} records examined here return unknown when inputs are omitted.")
    findings=[
        dict(title='Distances from stored cover origins',detail=f"Three origins in one smart resource give separations of {w['nearDistance']:.3f} m and {w['farDistance']:.3f} m. The first passes the 10 m limit. These are example actor positions."),
        dict(title='Paths and obstacles are separate checks',detail='The full path check requires a route, a clear dynamic obstacle test and no wall hit. The navmesh check probes the center, behind, right and left. These inputs require observations.'),
        dict(title='Cover type and sight lines',detail='Cover availability, height and chosen exposure can affect a check. A stored cover position alone cannot prove that a squad may use it.'),
        dict(title='Conditions that still need evidence',detail='The largest remaining groups are '+', '.join(f'{label} ({count})' for label,count in list(reasons.items())[:3])+'.')
    ]
    return dict(sha=src['sha'],counts=counts,summary=summary,findings=findings,examples=controls,
                byHandler=by_h,remainingReasons=reasons,remainingIds=remaining)


def publish(check=False):
    with closing(open_readonly(SPATIAL)) as db:
        require(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','Spatial SQLite integrity')
    with closing(open_readonly(DB)) as reader:
        pins=dict(reader.execute('SELECT * FROM metadata'))
        data=dict(version=VERSION,generation=pins['generation'],catalogs={})
        for s,cat,edition,file,sha,ss,raw in reader.execute('SELECT * FROM source ORDER BY s'):
            folder=ROOTS[cat]/'r6/cache'
            require(sha256((folder/file).read_bytes()).hexdigest()==sha,'TweakDB changed')
            require(sha256((folder/'final.redscripts').read_bytes()).hexdigest()==ss,'Script cache changed')
            with closing(open_readonly(DB)) as db:
                idx,src=_source(db,cat,edition)
                require(idx==s and attach(db,s,src),'Spatial extension unavailable')
                if cat not in data['catalogs']:
                    data['catalogs'][cat]=dict(snapshot=pins[cat],scriptSha=ss,symbols=list(compiled(cat,src)),world=world(cat,src),editions={})
                catalog=data['catalogs'][cat]
                v=edition_summary(db,s,src,raw,catalog['world'])
                print(cat,edition,v['counts'],flush=True)
                require(search(cat,edition,'boundary',decisions=False)['total']==v['counts']['remainingBoundary'],'Spatial query coverage mismatch')
                catalog['editions'][edition]=v
    if check:
        require(json.loads(REPORT.read_text('utf8'))==data,'Spatial report drift')
    else:
        stage=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
        stage.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        os.replace(stage,REPORT)


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--check',action='store_true')
    args.add_argument('--report',action='store_true')
    opts=args.parse_args()
    with exclusive(HOME/'structures','p4-spatial'):
        if not (opts.check or opts.report):
            build()
        publish(opts.check)
