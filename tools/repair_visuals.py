"""Separate explicit bindings, library defaults, and independent stock witnesses."""
from collections import defaultdict,Counter
from contextlib import ExitStack,closing
from functools import lru_cache
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import DEST,ROOTS
from tools.selection_equipment import BRIDGE
from edgedb.storage import open_readonly,current,HOME

REPORT=ROOT/'planning/repair-visuals.json'
DB=DEST/'repair-visuals.sqlite'


def unpack(value):
    return json.loads(zlib.decompress(value))


def schema(kinds):
    lib=BRIDGE/'WolvenKit.RED4.dll'
    path=Path(__file__).with_name('repair_defaults.ps1')
    result=subprocess.run(['pwsh.exe','-NoProfile','-NonInteractive','-Command',
           '$input | & $env:EDGEDB_DEFAULTS_SCRIPT -Library $env:EDGEDB_RED4_DLL'],input=json.dumps(kinds)+'\n',
           env=dict(os.environ,EDGEDB_DEFAULTS_SCRIPT=str(path),EDGEDB_RED4_DLL=str(lib)),
           capture_output=True,text=True)
    if result.returncode:
        raise ValueError(result.stderr[:600])
    return json.loads(result.stdout)


def masks(cat,out,vis,components,materials,geo,stock,defaults,n):
    component={(pid,obj):kind for pid,obj,kind in components.execute('SELECT pid,obj,kind FROM component WHERE mesh IS NOT NULL')}
    byclass=Counter()
    for rid,pid,obj,origin,state,size,unknown in vis.execute("""SELECT rid,pid,obj,origin,state,n,unspecified
                FROM link WHERE cat=? AND selection='exact' AND mask IS NULL AND unspecified>0""",(cat,)):
        kind=component.get((pid,obj),'unknown')
        byclass[kind]+=unknown
        default=defaults['classes'].get(kind,{}).get('mask')
        n['omittedSlots']+=unknown
        if origin!='compiled':
            n['overrideSlots']+=unknown
            if default and default.isdigit():
                n['ifInherited']+=min(size,64)
                if out:
                    out.execute('INSERT INTO mask VALUES(?,?,?,?,?,?,?)',(cat,rid,kind,default,size,min(size,64),'if inherited'))
            continue
        if state=='unaligned' or not default or not default.isdigit():
            n['noSchema']+=unknown
            continue
        supported=min(size,64)
        n['modelledSlots']+=supported
        n['over64']+=size-supported
        n['defaultSet']+=(int(default)&((1<<supported)-1)).bit_count()
        if out:
            out.execute('INSERT INTO mask VALUES(?,?,?,?,?,?,?)',(cat,rid,kind,default,size,supported,state))
    n['explicitBeyond64']=vis.execute("SELECT sum(unspecified) FROM link WHERE cat=? AND mask IS NOT NULL",(cat,)).fetchone()[0]
    cases=[]
    for bid,mesh,look,total,num in vis.execute("""SELECT bid,mesh,look,n,count(*) FROM link WHERE cat=? AND state='unaligned'
              GROUP BY bid,mesh,look,n ORDER BY bid,mesh,look""",(cat,)):
        parts=unpack(geo.execute('SELECT data FROM objects WHERE bid=? AND obj=?',(bid,mesh)).fetchone()[0])['parts']
        entries=[s for s, in materials.execute('SELECT name FROM part WHERE bid=? AND look=? ORDER BY seq',(bid,look))]
        lod=[]
        for p in parts:
            v=p.get('lodMask')
            if not lod or lod[-1][0]!=v:
                lod.append([v,0])
            lod[-1][1]+=1
        period=next((i for i in range(1,total+1) if total%i==0 and entries[:i]*(total//i)==entries),total)
        key=materials.execute('SELECT k FROM file WHERE catalog=? AND bid=? LIMIT 1',(cat,bid)).fetchone()[0]
        label=stock.execute('SELECT name FROM names WHERE k=? LIMIT 1',(key,)).fetchone()[0]
        n['unequalSlots']+=num*total
        n['unequalRoutes']+=num
        n['surplus']+=num*(total-len(parts))
        n['periodicRoutes']+=num*(period<total)
        n['equalRuns']+=num*(period<total and all(x==period for _,x in lod))
        cases.append(dict(id=key,title=label.split('\\')[-1],look=look,routes=num,period=period,
               names=entries[:period],lodRuns=lod,
               detail=f'{total} slots, {len(parts)} chunks. The first {period} names repeat {total//period} times. Contiguous LOD group sizes are '+', '.join(str(x) for _,x in lod)+'.'))
    return byclass,cases


def rigs(cat,out,rr,m,geo,stock,n):
    bones={bid:set(unpack(raw)['names']) for bid,raw in geo.execute("SELECT bid,data FROM objects WHERE kind='animRig' AND obj=0")}
    raw=defaultdict(list)
    for k,bid in m.execute("SELECT DISTINCT k,bid FROM file WHERE catalog=? AND root='animRig'",(cat,)):
        if bid in bones:
            raw[k].append(bones[bid])
    # A name is certified on a rig ID only when every installed variant supplies it.
    catalog={k:set.intersection(*bs) for k,bs in raw.items()}
    byname=defaultdict(set)
    for k,names in catalog.items():
        for name in names:
            byname[name].add(k)
    @lru_cache(None)
    def supports(names):
        if not names:
            return set()
        return set.intersection(*(byname[name] for name in names))
    @lru_cache(256)
    def variants(index):
        return unpack(rr.execute('SELECT variants FROM scope WHERE id=?',(index,)).fetchone()[0])
    @lru_cache(None)
    def active(index):
        return frozenset(unpack(rr.execute('SELECT detail FROM mesh WHERE id=?',(index,)).fetchone()[0])['active'])
    samples=[]
    for rid,key,scope,mid,mesh,detail,reason in rr.execute("""SELECT rid,k,scope,geometry,mesh,detail,reason FROM route
                WHERE cat=? AND status='weighted names missing' ORDER BY rid""",(cat,)):
        n['weighted']+=1
        hosts=variants(scope)
        observations=unpack(detail)['hosts']
        whole=supports(active(mid))
        n['wholeRig']+=bool(whole)
        n['uniqueWhole']+=len(whole)==1
        possible=set()
        independent=set()
        local=set()
        gaps=set()
        for host,obs in zip(hosts,observations,strict=True):
            for branch in obs['branches']:
                if 'missing' not in branch:
                    continue
                names=frozenset(branch['missing'])
                gaps.update(names)
                options=supports(names)
                possible.update(options)
                for pid,name,k,obj in host['available']:
                    if k in options:
                        local.add((pid,obj,k))
                    if k in whole:
                        independent.add((pid,obj,k))
        n['supplement']+=bool(possible)
        n['inHost']+=bool(local)
        n['inHostComplete']+=bool(independent)
        n['noIndependent']+=not bool(whole)
        if out:
            out.execute('INSERT INTO rig VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                (cat,rid,key,mesh,json.dumps(sorted(gaps)),len(whole),json.dumps(sorted(whole)[:20]),
                 len(possible),json.dumps(sorted(possible)[:20]),json.dumps(sorted(local)),json.dumps(sorted(independent))))
        if (local or reason=='animation set') and len(samples)<6:
            samples.append(dict(id=mesh,title=f'Rig comparison {rid}',detail=f'{len(whole)} stock rigs cover all active names. {len(local)} components already in a recorded host cover at least one missing group.'))
    return samples


def materials_pass(cat,out,links,stock,n):
    # Stored package byte differences are important even when all field names match.
    sql="""SELECT k FROM source WHERE cat=? AND kind='CMaterialInstance' AND payloads>1 ORDER BY k"""
    with ExitStack() as ctx:
        files=ctx.enter_context(closing(open_readonly(DB.with_name('repair-payloads.sqlite'))))
        mat=ctx.enter_context(open_readonly(DEST/'materials.sqlite'))
        samples=[]
        for key, in links.execute(sql,(cat,)):
            copies=[]
            for sid,num,bid in mat.execute('SELECT sid,ordinal,bid FROM file WHERE catalog=? AND k=? ORDER BY sid,ordinal',(cat,key)):
                sha=files.execute('SELECT sha FROM files WHERE cat=? AND sid=? AND ordinal=? AND k=?',(cat,sid,num,key)).fetchone()[0]
                archive=stock.execute('SELECT name FROM sources WHERE id=?',(sid,)).fetchone()[0]
                copies.append([archive,num,bid,sha])
            n['competingMaterials']+=1
            n['distinctBytes']+=len({x[-1] for x in copies})>1
            n['withinArchive']+=any(len({x[-1] for x in copies if x[0]==a})>1 for a in {x[0] for x in copies})
            if out:
                out.execute('INSERT INTO material VALUES(?,?,?)',(cat,key,json.dumps(copies)))
            if len(samples)<2:
                samples.append(dict(id=key,title=stock.execute('SELECT name FROM names WHERE k=? LIMIT 1',(key,)).fetchone()[0].split('\\')[-1],
                        detail=f'{len(copies)} physical copies with {len({x[-1] for x in copies})} distinct decoded payloads.'))
    return samples


def main(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    tmp=DB.with_suffix('.building')
    with ExitStack() as ctx:
        vis,c,m,g,rr,links=[ctx.enter_context(closing(open_readonly(DEST/(key+'.sqlite')))) for key in
                              ('visibility','components','materials','geometry','selection-rigs','precedence')]
        kinds=sorted({kind for kind, in c.execute('SELECT DISTINCT kind FROM component WHERE mesh IS NOT NULL AND mask IS NULL')})
        defaults=schema(kinds)
        out=None if check else ctx.enter_context(closing(sqlite3.connect(tmp)))
        if out:
            out.executescript("""
              DROP TABLE IF EXISTS mask; DROP TABLE IF EXISTS rig; DROP TABLE IF EXISTS material;
              CREATE TABLE mask(cat TEXT,rid INT,kind TEXT,mask TEXT,n INT,modelled INT,state TEXT,PRIMARY KEY(cat,rid)) WITHOUT ROWID;
              CREATE TABLE rig(cat TEXT,rid INT,k TEXT,mesh TEXT,gaps TEXT,whole INT,examples TEXT,supplements INT,
                 candidates TEXT,local TEXT,independent TEXT,PRIMARY KEY(cat,rid)) WITHOUT ROWID;
              CREATE TABLE material(cat TEXT,k TEXT,copies TEXT,PRIMARY KEY(cat,k)) WITHOUT ROWID;
            """)
        report=dict(generation=pub['generation'],catalogs={},schema=defaults)
        for cat in ROOTS:
            n=Counter()
            stock=ctx.enter_context(closing(open_readonly(current(HOME,cat))))
            byclass,cases=masks(cat,out,vis,c,m,g,stock,defaults,n)
            examples=rigs(cat,out,rr,m,g,stock,n)
            samples=materials_pass(cat,out,links,stock,n)
            if n['defaultSet']>n['modelledSlots'] or n['omittedSlots']!=n['overrideSlots']+n['modelledSlots']+n['over64']+n['noSchema']:
                raise ValueError('mask accounting')
            print(cat,n,flush=True)
            report['catalogs'][cat]=dict(snapshot=pub['catalogs'][cat]['snapshot'],counts=n,classes=byclass,unequal=cases,
                summary=f"{n['modelledSlots']:,} omitted mask slots have an independent RED4 library default. {n['inHostComplete']:,} incomplete rig routes have a full name match elsewhere in a host.",
                findings=[dict(title='Mask provenance',detail=f"{n['defaultSet']:,} bits set under the library defaults. {n['overrideSlots']:,} override slots are kept separate. A game draw remains unverified."),
                    dict(title='Unequal lists',detail=f"{n['periodicRoutes']} of {n['unequalRoutes']} routes repeat material groups. {n['equalRuns']} match every stored LOD run size. {n['surplus']} surplus slots remain unbound."),
                    dict(title='Rig comparisons',detail=f"Of {n['weighted']:,} incomplete routes, {n['wholeRig']:,} have a stock rig covering every weighted name. {n['uniqueWhole']:,} have exactly one such rig. No binding changes."),
                    dict(title='Material conflicts',detail=f"{n['distinctBytes']} of {n['competingMaterials']} competing material IDs have different decoded bytes, including {n['withinArchive']} with disagreement within an archive.")],
                examples=cases[:1]+cases[-2:]+examples+samples)
            if out:
                out.commit()
    if not check:
        tmp.replace(DB)
        REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf8')
    elif report!=json.loads(REPORT.read_bytes()):
        raise ValueError('stale visual report')


if __name__=='__main__':
    main('--check' in sys.argv)
