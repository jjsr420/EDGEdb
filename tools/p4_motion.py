"""Connect host-specific Phase 3 gaps to TweakDB, typed script calls and other mesh uses."""
from collections import defaultdict, Counter
from contextlib import closing, ExitStack
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import argparse
import json
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_scripts import pins, ROOTS, DEST, check, open_readonly, HOME, current
from tools.p4_scripts_reader import Bundle, uint
from tools.p3_contexts import unpack
from edgedb.p4_scripts import graph

REPORT = ROOT/'planning/p4-motion.json'
ODA = 'OdaCybMalfunctionWrapper'
MESH = 'depot:10851751156104992718'


def pinned(stack, file, meta, cat):
    db = stack.enter_context(closing(open_readonly(DEST/(file+'.sqlite'))))
    saved = dict(db.execute('select * from metadata'))
    check(all(saved[k]==meta[k] for k in ('generation',cat)), 'Different '+file+' snapshot')
    return db


def literal_suffix(bundle, seq):
    # Restrict to the final scalar immediately before the matched argument terminator.
    if not seq:
        return {}
    op,at,_ = seq[-1]
    if op == 12:
        return dict(valueAt=at,value=unpack_from('<f',bundle.data,at+1)[0])
    if op in (19,20):
        return dict(valueAt=at,value=op==19)
    if op == 25:
        return dict(parameterAt=at,parameter=bundle.symbols[uint(bundle.data,at+1)].name)
    return {}


def script_trace(cat, db, meta):
    data = (ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
    check(sha256(data).hexdigest() == meta[cat+'Sha256'],'Script source mismatch')
    bundle = Bundle(data)
    calls = ('ActivateAnimationWrapperOverrides','DeactivateAnimationWrapperOverrides','SetAnimationWrapperOverrides',
             'AnimationWrapperOverrides','GetAnimationWrapperOverridesCount','SetAnimWrapperWeight',
             'QueueEvent','QueueEventToChildItems','SetForcedVisible','SetForcedVisibleOnlyInFrustum',
             'HasActiveRequestsForForcedVisibilityOnlyInFrustumInAnimSystem','HasActiveRequestsForForcedVisibilityInAnimSystem')
    owners = ('TweakAIActionAbstract','AnimationControllerComponent','OdaComponent','AnimationSystemForcedVisibilityManager')
    out = []
    for f,ops in bundle.bodies():
        owner = bundle.symbols[f.parent].name
        if owner not in owners:
            continue
        for i,(op,at,pc) in enumerate(ops):
            if op != 36:
                continue
            tid = uint(data,at+5)
            target = bundle.symbols[tid]
            method = target.name.split(';')[0]
            if method not in calls or (owner=='AnimationControllerComponent' and
                                       f.name!='SetAnimWrapperWeight;GameObjectCNameFloat'):
                continue
            if owner=='OdaComponent' and method!='SetAnimWrapperWeight':
                continue
            endpoint = pc+unpack_from('<h',data,at+1)[0]+3
            j = next(j for j in range(i+1,len(ops)) if ops[j][2]==endpoint-1)
            check(ops[j][0]==38,'Parameter boundary changed')
            args = ops[i+1:j]
            row = db.execute('select src from site join candidate using(cat,at) where cat=? and at=? and dst=?',
                             (cat,at,tid)).fetchone()
            check(row and row[0]==f.id,'Dispatch mismatch')
            out.append(dict(id=f.id,owner=owner,method=f.name,at=at,target=tid,targetOwner=bundle.symbols[target.parent].name,
                        call=method,native=bool(target.flags&16),**literal_suffix(bundle,args),
                        names=[bundle.names[uint(data,a+1)] for o,a,_ in args if o==14]))
    check({t.get('value') for t in out if t['call']=='SetAnimationWrapperOverrides'}=={1.0,0.0},'AI weights')
    check({t['call'] for t in out if t['targetOwner']=='AIAction_Record'} >=
          {'AnimationWrapperOverrides','GetAnimationWrapperOverridesCount'},'AI getters')
    check(sum(t['call']=='SetAnimWrapperWeight' and t.get('parameter')=='value'
              and t['owner']=='TweakAIActionAbstract' for t in out)==2,'AI setter')
    check({t.get('value') for t in out if t['names']==['OdaSearchingCustom']}=={0.0,1.0},'Oda event weights')
    for name in ('SetForcedVisible','SetForcedVisibleOnlyInFrustum'):
        check({t.get('value') for t in out if t['call']==name and t['native']}=={False,True},'Animation flags')
    return out


def actions(cat, db, script, variables):
    fields = []
    by_name = defaultdict(list)
    records = {}
    for s,edition,digest,file in db.execute('select s,edition,sha,file from source where cat=? order by s',(cat,)):
        check(sha256((ROOTS[cat]/'r6/cache'/file).read_bytes()).hexdigest()==digest,'TweakDB source mismatch')
        examined = 0
        active = 0
        for k,kind,name,at,blob in db.execute("""select k,kind,name,at,fields from definition
              where s=? and kind in ('AIAction','GameplayLogicPackage') order by kind,k""",(s,)):
            examined += 1
            for field,flat,loc,g,i in json.loads(blob):
                if field != 'animationWrapperOverrides':
                    continue
                value,where = db.execute('select v,at from datum where s=? and g=? and i=?',(s,g,i)).fetchone()
                names = json.loads(value)
                if not names:
                    continue
                active += 1
                desc = dict(edition=edition,id=str(k),kind=kind,name=name,at=at,flat=str(flat),flatAt=loc,valueAt=where,
                            field=field,values=names)
                fields.append(desc)
                for v in names:
                    by_name[v].append(len(fields)-1)
                if ODA in names:
                    desc['parents'] = [dict(field=f,index=j,id=str(src),name=n,kind=t) for f,j,src,n,t in db.execute("""
                        select r.field,r.idx,r.src,d.name,d.kind from reference r join definition d on d.s=r.s and d.k=r.src
                        where r.s=? and r.dst=? order by r.src,r.field,r.idx""",(s,k))]
                    desc['prerequisites'] = [dict(field=f,id=str(dst),name=n,kind=t) for f,dst,n,t in db.execute("""
                        select r.field,r.dst,d.name,d.kind from reference r left join definition d on d.s=r.s and d.k=r.dst
                        where r.s=? and r.src=? and r.field in ('activationCondition','activateCondition','ability')
                        order by r.field,r.dst""",(s,k))]
        records[edition] = dict(sha256=digest,examined=examined,withOverrides=active)
    literals = defaultdict(list)
    for n,src,at,site in script.execute("""select l.name,l.src,l.at,t.at from literal l join site t on t.cat=l.cat and t.at=l.outerSite
            where l.cat=? and l.kind='cname' and t.name in ('SetAnimWrapperWeight;GameObjectCNameFloat',
            'SetAnimWrapperWeightOnOwnerAndItems;GameObjectCNameFloat') order by l.at""",(cat,)):
        literals[n].append(dict(id=src,at=at,callAt=site))
    matches = {k:dict(profiles=sorted(v),overrideRows=by_name.get(k,[]),weightCallLiterals=literals.get(k,[]))
               for k,v in sorted(variables.items())}
    return dict(caches=records,overrides=fields,matches=matches)


def minimum_provider_sets(branches, missing, rigs):
    """Keep only single-rig witnesses from already complete independent host branches."""
    witnesses = defaultdict(set)
    for rid, keys in branches:
        for key in keys:
            if key in rigs and missing <= rigs[key]:
                witnesses[key].add(rid)
    return [dict(rig=k,witnessRoutes=sorted(v)) for k,v in sorted(witnesses.items())]


def skeletons(cat,db,m,g,stock):
    names = defaultdict(set)
    for key,bid in m.execute("select k,bid from file where catalog=? and root='animRig'",(cat,)):
        names[key].add(bid)
    rigs = {}
    for key,values in names.items():
        if len(values) == 1:
            row = g.execute('select data from objects where bid=? and obj=0',(next(iter(values)),)).fetchone()
            rigs[key] = frozenset(unpack(row[0])['names'])

    @lru_cache(4096)
    def variants(scope):
        return unpack(db.execute('select variants from scope where id=?',(scope,)).fetchone()[0])

    @lru_cache(8192)
    def weights(mid):
        mesh = unpack(db.execute('select detail from mesh where id=?',(mid,)).fetchone()[0])
        check(mesh['checked'] and mesh['active'],'No verified skinning evidence')
        return frozenset(mesh['active'])

    def label(k):
        row = stock.execute('select name from names where k=? order by name limit 1',(k,)).fetchone()
        return row[0] if row else k

    gaps = defaultdict(list)
    missing = defaultdict(set)
    masks = defaultdict(dict)
    totals = Counter()
    for rid,k,mid,scope,status in db.execute("""select rid,mesh,geometry,scope,status from route
            where cat=? and status in ('weighted names missing','no rig link') order by rid""",(cat,)):
        totals['checkedRoutes'] += 1
        gaps[k,mid].append((rid,scope,status))
        if status=='weighted names missing':
            totals['weightedGaps'] += 1
            for v in variants(scope):
                for branch in v['branches']:
                    keys = tuple(sorted(branch['rigs']))
                    if keys and all(key in rigs for key in keys):
                        lack = weights(mid).difference(*(rigs[key] for key in keys))
                        if lack:
                            missing[k,mid].add(lack)
                            masks[k,mid][rid] = keys
    witnesses = defaultdict(list)
    for rid,k,mid,scope in db.execute("""select rid,mesh,geometry,scope from route where cat=? and status='all hosts'
            order by rid""",(cat,)):
        if (k,mid) not in gaps:
            continue
        witnesses[k,mid].append((rid,scope))
    evidence = []
    for key,rows in sorted(gaps.items()):
        if key not in witnesses:
            continue
        k,mid = key
        totals['withSameMeshControl'] += len(rows)
        totals['meshesWithControl'] += 1
        seen = [rid for rid,_ in witnesses[key]]
        if key not in missing:
            continue
        totals['weightedWithSameMeshControl'] += sum(state=='weighted names missing' for _,_,state in rows)
        branches = [(rid,br['rigs']) for rid,scope in witnesses[key] for v in variants(scope) for br in v['branches']]
        candidates = []
        for lack in sorted(missing[key],key=lambda v:sorted(v)):
            supplied = minimum_provider_sets(branches,lack,rigs)
            for item in supplied:
                item['name'] = label(item['rig'])
            candidates.append(dict(missing=sorted(lack),suppliers=supplied))
        evidence.append(dict(mesh=k,name=label(k),geometry=mid,completeRoutes=seen,weightedRoutes=sorted(masks[key]),
                             candidateGroups=candidates))
    coat = next(e for e in evidence if e['mesh']==MESH)
    q303 = []
    for rid,k,at,pid in db.execute("""select rid,k,at,pid from route where cat=? and mesh=? and status='weighted names missing'
                 and previous='no identified rig' order by rid""",(cat,MESH)):
        q303.append(dict(rid=rid,source=label(k),key=k,meshAt=at,package=pid))
    check(len(q303)==10 and all('paradise_npc_instances' in r['source'] for r in q303),'Q303 control group')
    check(any('woman_base_deformations.rig' in v['name'] and len(v['witnessRoutes'])==6
              for a in coat['candidateGroups'] if len(a['missing'])==4 for v in a['suppliers']),'Coat companion rig')
    return dict(counts=totals,comparisons=evidence,coat=coat,q303=q303)


def visibility(cat,db):
    groups = {}
    for r in db.execute("""select rid,bid,mesh,look,n,variant,mask from link where cat=? and state='unaligned'
                            order by rid""",(cat,)):
        row = dict(r)
        key = r['bid'],r['mesh']
        if key not in groups:
            chunks = [dict(q) for q in db.execute("""select seq,at,role,lod,scene,shadow from render r
                    join flag f on f.id=r.flag where bid=? and mesh=? order by seq""",key)]
            groups[key] = dict(bid=key[0],mesh=key[1],chunks=chunks,links=[])
        groups[key]['links'].append(row)
    return list(groups.values())


def analyze(cat,meta,anim):
    with ExitStack() as stack:
        db,r = stack.enter_context(graph(cat))
        check(anim['snapshot']==r['snapshot']==meta[cat],'Animation snapshot')
        script = script_trace(cat,db,meta)
        source = actions(cat,pinned(stack,'selection-equipment',meta,cat),db,anim['variables'])
        stock = stack.enter_context(closing(open_readonly(current(HOME,cat))))
        rigs = skeletons(cat,*(pinned(stack,name,meta,cat) for name in ('selection-rigs','materials','geometry')),stock)
        visible = visibility(cat,pinned(stack,'visibility',meta,cat))
    oda = [f for f in source['overrides'] if ODA in f['values'] and f['edition']=='ep1']
    local = [f for f in oda if (f['name'] or '').startswith('OdaBoss.')]
    c = dict(variables=len(source['matches']),withOverride=sum(bool(m['overrideRows']) for m in source['matches'].values()),
             withLiteral=sum(bool(m['weightCallLiterals']) for m in source['matches'].values()),odaActions=len(oda),
             odaBossActions=len(local),scriptSites=len(script),unalignedRoutes=sum(len(g['links']) for g in visible),
             unalignedSlots=sum(r['n'] for g in visible for r in g['links']),**rigs['counts'])
    check(len(local)==3 and c['unalignedRoutes']==17 and c['unalignedSlots']==435,'Control census')
    summary = (f"{len(local)} Oda sprint actions carry the exact animation variable. The compiled action scripts pass "
               "weights of 1 and 0. The selected jump clip still depends on engine state.")
    findings = [
        dict(title='What sets the Oda wrapper',detail=f"Among {len(oda)} expansion-inclusive actions with OdaCybMalfunctionWrapper, "
             f"{len(local)} belong to Oda. Activation and deactivation feed the override list to the weight setter. "
             "Oda’s status callbacks separately change OdaSearchingCustom. Neither path proves which jump plays.",
             records=local,script=[t for t in script if t['owner']!='AnimationSystemForcedVisibilityManager']),
        dict(title='The four shoulder joints',detail="All ten animation-set gaps for the coat shadow mesh are Q303 Paradise crowd templates. "
             "Six fully covered uses of that same mesh have woman_base_deformations.rig, which supplies all four joints. "
             "No corresponding binding has been established in the ten crowd templates.",control=rigs['coat'],sources=rigs['q303']),
        dict(title='Visibility switches',detail="The animation manager can enable or disable forced visibility separately for all views "
             "and the camera frustum. These calls reach native code. They do not establish shadow rendering. "
             f"{len(visible)} mesh payloads account for the 435 unmatched slots. Their material and chunk counts differ.",
             script=[t for t in script if t['owner']=='AnimationSystemForcedVisibilityManager'])]
    return dict(snapshot=meta[cat],sha256=meta[cat+'Sha256'],counts=c,summary=summary,findings=findings,
                wrappers=source,rigEvidence=rigs,unaligned=visible)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    opts=parser.parse_args()
    meta = pins()
    raw = (ROOT/'artifacts/selection-animation.json').read_bytes()
    receipt = json.loads((ROOT/'planning/selection-animation.json').read_bytes())
    check(sha256(raw).hexdigest()==receipt['detailsSha256'],'Assignment data changed')
    assignments = json.loads(raw)
    check(assignments['generation']==meta['generation'],'Stale assignment source')
    result = dict(version='p4-motion-1',generation=meta['generation'],catalogs={})
    for cat in ROOTS:
        a = analyze(cat,meta,assignments['catalogs'][cat])
        result['catalogs'][cat] = a
        print(cat,a['counts'],flush=True)
    check(meta==pins(),'Input changed')
    if opts.check:
        check(result==json.loads(REPORT.read_bytes()),'Stale motion receipt')
    else:
        stage=REPORT.with_suffix('.'+uuid4().hex+'.json')
        stage.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        stage.replace(REPORT)


if __name__=='__main__':
    main()
