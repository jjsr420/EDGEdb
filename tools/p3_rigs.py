"""Correlate positive skin-weight lanes, exact rig graphs, named bones and model-space A poses."""
from collections import Counter,defaultdict
from contextlib import closing
from functools import lru_cache
from math import sqrt
import sys,json,sqlite3
from pathlib import Path
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p3_contexts import BASE,pack,unpack,check_db,require,read_info_for,open_readonly


def alias_key(s):
    return ''.join(c for c in s.casefold() if c.isalnum())


def position_error(row,t):
    """Residual under the row-vector inverse-bind interpretation."""
    return sqrt(sum((row[12+i]+sum(t[j]*row[4*j+i] for j in range(3)))**2 for i in range(3)))


def weight_state(p):
    if p['status']!='decoded':
        return p['status']
    if p['zeroWeight'] or max(abs(p['minSum']-255),abs(p['maxSum']-255))>p['lanes']:
        return 'weight sum exception'
    return 'checked'


def mesh_stats(a):
    names=a['names']
    matrices=a['matrices']
    positives=set()
    valid=True
    facts=Counter(meshObjects=1,renderChunks=len(a['parts']),meshBones=len(names),
                  withBones=int(bool(names)),bindMatrices=len(matrices),unequalMatrixCount=int(len(names)!=len(matrices)),
                  incompleteMatrices=sum(None in r for r in matrices))
    for p in a['parts']:
        state=weight_state(p)
        facts['chunk '+state]+=1
        facts['vertices']+=int(p.get('numVertices',0))
        if state=='checked':
            positives.update(p['positive'])
            facts['weightedVertices']+=int(p['numVertices'])
        elif state not in ('empty','static'):
            valid=False
    return dict(facts),sorted(positives),bool(valid and positives)


def analyze(cat,out,h,c,m,g,x):
    gen=dict(h.execute('select * from metadata'))['generation']
    snap=read_info_for(cat)
    for db in (h,c,m,g,x):
        check_db(db,cat,snap,gen)
    totals=Counter()
    count=Counter()
    assignments=defaultdict(set)
    rigs={}
    retargets=[]
    for k,b,cls,sid,o in m.execute('select k,bid,root,sid,ordinal from file where catalog=?',(cat,)):
        count[b]+=1
        if cls=='animRig':
            totals['rigFiles']+=1
            assignments[k].add(b)
            if b not in rigs:
                d=unpack(g.execute('select data from objects where bid=? and obj=0',(b,)).fetchone()[0])
                names=d['names']
                model={}
                for idx,v in d['model'].items():
                    vals=[v.get('aPoseMS.Translation.'+axis) for axis in 'XYZ']
                    if None not in vals:
                        model[names[int(idx)]]=vals
                rigs[b]=frozenset(names),model,d
            names,model,d=rigs[b]
            totals['rigBones']+=len(d['names'])
            totals['aPoseBones']+=len(model)
            totals['parentEdges']+=sum(i>=0 for i in d['parents'])
            totals['rootBones']+=d['parents'].count(-1)
            totals['rigsWithRepeatedNames']+=len(names)!=len(d['names'])
            totals['maxDepth']=max(totals['maxDepth'],d['depth'])
            for p,target,at in d['retarget']:
                retargets.append(dict(key=k,sid=sid,ordinal=o,field=p,target=target,offset=at))
    totals['explicitRetargetFields']=len(retargets)
    names_by_rig={k:rigs[next(iter(bs))][0] for k,bs in assignments.items() if len(bs)==1}
    totals['rigIds']=len(assignments)
    for ref in retargets:
        ref['knownTarget']=ref['target'] in names_by_rig
        ref['commonNames']=len(names_by_rig.get(ref['target'],set()) & names_by_rig.get(ref['key'],set()))
    if not out.execute('SELECT 1 FROM mesh LIMIT 1').fetchone():
        for bid,obj,blob in g.execute("select bid,obj,data from objects where kind='CMesh'"):
            a=unpack(blob)
            stats,positive,valid=mesh_stats(a)
            out.execute('insert into mesh values(?,?,?,?,?)',(bid,obj,json.dumps(stats),pack(positive),valid))
        out.commit()
    for bid,stats,checked in out.execute('select bid,stats,checked from mesh'):
        multi=count.get(bid,0)
        if not multi:
            continue
        for k,n in json.loads(stats).items():
            totals[k]+=n*multi
        totals['meshesWithCheckedWeights']+=checked*multi
    print(cat,'geometry',totals,flush=True)
    @lru_cache(3500)
    def mesh(bid,obj):
        row=out.execute('select positive,checked from mesh where bid=? and obj=?',(bid,obj)).fetchone()
        if not row:
            return (),(),False,{}
        data=unpack(g.execute('select data from objects where bid=? and obj=?',(bid,obj)).fetchone()[0])
        names=data['names']
        return frozenset(names),frozenset(names[i] for i in unpack(row[0])),bool(row[1]),dict(zip(names,data['matrices']))

    @lru_cache(60000)
    def links(pid,bind):
        r=x.execute('select variants from scope where cat=? and pid=? and bind=?',(cat,pid,bind)).fetchone()
        if not r:
            return (),(),0
        combinations=unpack(r[0])
        groups=[set(row['linked']) for row in combinations]
        return tuple(sorted(set.intersection(*groups))),tuple(sorted(set.union(*groups))),len(groups)

    @lru_cache(12000)
    def pose(bid,obj,rig):
        if len(assignments.get(rig,set()))!=1:
            return {}
        _,active,checked,matrices=mesh(bid,obj)
        translations=rigs[next(iter(assignments[rig]))][1]
        errors=[]
        if checked:
            for bone in active:
                row=matrices.get(bone)
                if row and None not in row and bone in translations:
                    errors.append(position_error(row,translations[bone]))
        if not errors:
            return {}
        return dict(comparable=len(errors),within1mm=sum(e<=.001 for e in errors),maxMetres=max(errors))

    @lru_cache(30000)
    def joined(group):
        return frozenset().union(*(names_by_rig.get(k,()) for k in group))

    # Explicitly separate rigs outside the binding graph from eligible providers.
    carriers=defaultdict(set)
    for key,names in names_by_rig.items():
        for name in names:
            carriers[name].add(key)
    @lru_cache(1000)
    def spellings(group):
        d=defaultdict(set)
        for n in joined(group):
            d[alias_key(n)].add(n)
        return d

    @lru_cache(5000)
    def investigate(gaps,group):
        local=spellings(group)
        aliases={v:sorted(local[alias_key(v)]) for v in gaps if local.get(alias_key(v))}
        single=set.intersection(*(carriers.get(v,set()) for v in gaps))
        never=[v for v in gaps if not carriers.get(v)]
        return dict(aliasCandidates=aliases,otherRigCount=len(single),otherRigExamples=sorted(single)[:5],
                    absentFromCatalog=never,remainingNames=list(gaps))

    def evaluate(pid,bind,bid,obj,rig,prior):
        allnames,active,checked,matrices=mesh(bid,obj)
        common,anyhost,contexts=links(pid,bind)
        direct=names_by_rig.get(rig,set())
        target=active if checked else set()
        shared=set(common)
        if rig in names_by_rig:
            shared.add(rig)
        union=joined(tuple(sorted(shared)))
        missing=target-direct
        absent=missing-union
        others=sorted(shared-{rig})
        supplying=[k for k in others if missing.intersection(names_by_rig.get(k,()))]
        if not bind:
            state='no skinning'
        elif not checked:
            state='unverified weights'
        elif not missing:
            state='direct weighted subset'
        elif not absent:
            state='linked weighted subset'
        elif not (absent-joined(anyhost)):
            state='context dependent'
        elif not union:
            state='no identified rig'
        else:
            state='remaining weighted names'
        extra={}
        if state=='context dependent':
            blob=x.execute('select variants from scope where cat=? and pid=? and bind=?',(cat,pid,bind)).fetchone()[0]
            covered=sum(not (missing-joined(tuple(v['linked']))) for v in unpack(blob))
            extra['completeHosts']=covered
            totals['allHostsCovered' if covered==contexts else 'someHostsCovered' if covered else 'noSingleHost']+=1
            if prior=='missing names':
                totals['allHostsWithPriorGap' if covered==contexts else 'someHostsWithPriorGap' if covered else 'noSingleHostWithPriorGap']+=1
        if prior=='missing names' and absent:
            extra.update(investigate(tuple(sorted(absent)),tuple(sorted(shared))))
            totals['gapAudits']+=1
            totals['candidateAliasRoutes']+=bool(extra['aliasCandidates'])
            totals['aliasesCoverGap']+=len(extra['aliasCandidates'])==len(absent)
            totals['oneOtherRigHasGapNames']+=extra['otherRigCount']==1
            totals['severalOtherRigsHaveGapNames']+=extra['otherRigCount']>1
            totals['namesOutsideCatalog']+=bool(extra['absentFromCatalog'])
        more={}
        if checked and rig:
            more=pose(bid,obj,rig)
        if checked and supplying:
            alt=sorted((pose(bid,obj,k).get('within1mm',0),k) for k in supplying)[-1][1]
            more=dict(more,alternate=alt,alternatePose=pose(bid,obj,alt))
        return (state,len(allnames),len(active) if checked else None,len(missing) if checked else None,len(absent) if checked else None,
                len(allnames-union) if allnames else None,contexts,
                pack(dict(boneExamples=sorted(absent)[:8],providers=supplying,pose=more,**extra)))

    prev=defaultdict(Counter)
    examples={}
    bindings={(pid,obj):name for pid,obj,name in c.execute("select pid,owner,bind from binding where field='skinning'")}
    for rid,pid,obj,bid,mb,rig,prior in h.execute('select rowid,pid,obj,meshBid,meshObj,rig,boneStatus from route where catalog=?',(cat,)):
        bind=bindings.get((pid,obj))
        result=evaluate(pid,bind,bid,mb,rig,prior)
        state=result[0]
        prev[prior][state]+=1
        totals['routes']+=1
        if prior=='missing names':
            totals['missingNameRoutes']+=1
            totals['allDeclaredCoveredByGraph']+=result[5]==0
        more=unpack(result[-1])['pose']
        if more.get('comparable'):
            totals['poseTestedRoutes']+=1
            totals['poseWithin1mmRoutes']+=more['within1mm']==more['comparable']
            totals['poseTests']+=more['comparable']
            totals['poseMatches']+=more['within1mm']
        out.execute('insert into skin values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(rid,cat,pid,obj,bid,mb,bind,prior,*result))
        examples.setdefault(prior+'/'+state,rid)
    counts=dict(out.execute('select state,count(*) from skin where cat=? group by state',(cat,)))
    out.commit()
    baseline=json.loads((ROOT/'planning/impact.json').read_text('utf8'))['catalogs'][cat]
    require(totals['routes']==baseline['counts']['componentMeshes'] and totals['missingNameRoutes']==baseline['skeletons']['missing names'],'Unreconciled routes')
    require(totals['parentEdges']+totals['rootBones']==totals['rigBones'],'Incomplete parent hierarchy')
    print(cat,'routes',totals,prev['missing names'],flush=True)
    return dict(snapshot=snap,counts=dict(totals),status=counts,previous=prev,explicitRetargets=retargets,examples=examples)


def main():
    stage=BASE/(uuid4().hex+'.skinning.stage.sqlite')
    with closing(sqlite3.connect(stage)) as out,closing(open_readonly(BASE/'impact.sqlite')) as h,closing(open_readonly(BASE/'materials.sqlite')) as m,closing(open_readonly(BASE/'components.sqlite')) as c,closing(open_readonly(BASE/'geometry.sqlite')) as g,closing(open_readonly(BASE/'contexts.sqlite')) as x:
        out.executescript("""create table metadata(key text primary key,value text);
        create table mesh(bid integer,obj integer,stats text,positive blob,checked integer,primary key(bid,obj)) without rowid;
        create table skin(rid integer primary key,cat text,pid integer,obj integer,bid integer,meshObj integer,bind text,prior text,state text,bones integer,active integer,
        directGap integer,linkedGap integer,declaredGap integer,contexts integer,evidence blob);""")
        pins=dict(h.execute('select * from metadata'))
        out.executemany('insert into metadata values(?,?)',pins.items())
        summary=dict(generation=pins['generation'],version='skinning-2',catalogs={})
        for cat in ('stock25','stock251'):
            summary['catalogs'][cat]=analyze(cat,out,h,c,m,g,x)
        out.executescript("""create index missing on skin(cat,prior,state);create index state on skin(cat,state);""")
        require(out.execute('pragma quick_check').fetchone()[0]=='ok','Skinning index integrity')
    stage.replace(BASE/'skinning.sqlite')
    summary['limits']='Stored positive weights and exact names. A common graph is the direct rig plus linked rigs shared across every recorded host. A pose test counts only comparable active bone translations. No runtime deformation or retargeting verified.'
    (ROOT/'planning/rig-evidence.json').write_text(json.dumps(summary,indent=2)+'\n','utf8')
if __name__=='__main__':
    main()
