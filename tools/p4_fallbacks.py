"""Audit static alternatives for every missing gameplay resource and disputed physical links."""
from collections import Counter, defaultdict
from contextlib import ExitStack, closing
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json, sqlite3, sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME, current, exclusive, open_readonly
from edgedb.smart import unpack
from edgedb.structures import Objects
from edgedb.p4_consumers import DB as CONSUMERS
from edgedb.p4_fallbacks import VERSION, DB, search, inspect, phase3
from tools.p4_chain import read_step
from tools.p4_pilot import ACT, COVER, objects, path
from tools.p4_scripts_reader import Bundle, code, uint
from tools.index_packages import DEST, ROOTS
from tools.impact_components import require
from tools.selection_equipment import DB as SOURCE, compact, twid
from tools.p4_records import TARGET as RECORDS

REPORT=ROOT/'planning/p4-fallbacks.json'
FILES={'consumer':'planning/p4-consumers.json','material':'planning/p4-materials.json',
       'world':'artifacts/world-resolution.json','pilot':'planning/p4-pilot.json'}
DDL="""
CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT);
CREATE TABLE source(s INTEGER PRIMARY KEY,cat TEXT,edition TEXT,sha TEXT,counts TEXT,UNIQUE(cat,edition));
CREATE TABLE asset(s INTEGER,key TEXT,rank INTEGER,terms TEXT,summary TEXT,data TEXT,PRIMARY KEY(s,key)) WITHOUT ROWID;
CREATE TABLE physical(cat TEXT,kind TEXT,key TEXT,data TEXT,PRIMARY KEY(cat,kind,key)) WITHOUT ROWID;
"""
STATES=('edition peer','format twin','selector excluded','parallel context','array peer','owner only','reference only','no owner')
PARENTS={'entityTemplatePath':'SpawnableObject','libraryPath':'DeviceScreenType','atlasResourcePath':'UIIcon'}
PARALLEL={
    'mainMenuResource':['loadingScreenResource'],
    'multiplayerEntities':['entity'],
    'vfx_hitscan_trail_ricochet':['vfx_hitscan_trail','vfx_hitscan_trail_slowmo','vfx_ricochet'],
    'NPC_vfx_hitscan_trail_electric':['NPC_vfx_hitscan_trail','vfx_hitscan_trail_electric'],
    'impact_reflected_effect':['impact_main_effect','impact_underwater_effect','impact_pierce_effect']
}


def changes(c,s,other,k):
    def values(cache):
        records=c.execute('SELECT fields FROM definition WHERE s=? AND k=?',(cache,k)).fetchone()
        return {n:(flat,*c.execute('SELECT kind,v FROM datum JOIN pool USING(s,g) WHERE s=? AND g=? AND i=?',
                            (cache,g,i)).fetchone())for n,flat,at,g,i in json.loads(records[0])}
    left,right=values(s),values(other)
    return dict(fields=len(set(left)|set(right)),changed=sorted(n for n in set(left)|set(right) if left.get(n)!=right.get(n)))


def scripts(sc,cat,b):
    @lru_cache(None)
    def lookup(kind,field):
        owner=PARENTS.get(field,kind)+'_Record'
        syms=sc.execute("""SELECT id,owner,name,native,at,signature FROM symbol
                WHERE cat=? AND owner=? AND kind='function' AND name=? COLLATE NOCASE""",(cat,owner,field))
        out=[]
        for sym in syms:
            calls=[]
            for call in sc.execute("""SELECT t.src,t.at,t.kind,t.line,x.owner,x.name,x.source FROM candidate c
                 JOIN site t USING(cat,at) JOIN symbol x ON x.cat=t.cat AND x.id=t.src
                 WHERE c.cat=? AND c.dst=? ORDER BY t.at""",(cat,sym['id'])):
                r=dict(call)
                f=b.symbols[r['src']]
                ops=list(code(b.data,f.body,f.end,uint(b.data,f.body-4)))
                codes=[op for op,at,pc in ops]
                if r['name'].startswith(('GetComputerInkLibraryPath;','GetTerminalInkLibraryPath;','InitializeWidgetStyleSheet;')):
                    r['ops']=[dict(at=at,op=op,name=b.symbols[uint(b.data,at+5)].name if op==36 else
                                   b.symbols[uint(b.data,at+1)].name if op in (24,25,26) else None)
                              for op,at,pc in ops]
                    r['incoming']=[dict(t) for t in sc.execute("""SELECT t.src,t.at,t.kind,t.line,x.owner,x.name
                         FROM candidate c JOIN site t USING(cat,at) JOIN symbol x ON x.cat=t.cat AND x.id=t.src
                         WHERE c.cat=? AND c.dst=? ORDER BY t.at""",(cat,r['src']))]
                    names=[x['name'] for x in r['ops'] if x['op']==36]
                    if names==['ComputerScreenType','LibraryPath'] and codes==[41,99,41,40,25,36,38,36,38,39,24,0]:
                        r['detail']='Reads the computer resource, then returns the local string path with no assignment in this body.'
                    elif names==['TerminalScreenType','LibraryPath'] and codes==[39,41,99,41,40,25,36,38,36,38,0]:
                        r['detail']='Returns the terminal resource directly. SetDevicesMenu has a virtual call site.'
                    elif names==['GetRecord','WidgetStyleSheetPath','SetStyle'] and codes==[22,24,41,99,25,36,38,22,24,41,99,24,36,38,41,99,26,36,24,38,0]:
                        require(r['ops'][8]['name']==r['ops'][18]['name'],'Changed stylesheet local')
                        r['detail']='Passes the stylesheet local to SetStyle with no script branch in this body.'
                calls.append(r)
            out.append(dict(sym,calls=calls))
        return out
    return lookup


def atlas_parts(stock,folder,idx):
    found=defaultdict(list)
    hashes={}
    for row in idx.execute("SELECT sha FROM records WHERE root='inkTextureAtlas' ORDER BY shard,meta"):
        parts=[]
        obj=Objects(folder,idx,row)
        for field,kind,at,size,mode,value,ref in obj.fields(0):
            if field.endswith('.partName') and kind=='CName' and value in ('cyber','blueprint'):
                parts.append(dict(part=value,at=at,field=field))
        if parts:
            hashes[row['sha']]=parts
    if hashes:
        for row in stock.execute('SELECT sid,ordinal,k,sha FROM inspections WHERE sha IN ('+','.join('?'*len(hashes))+')',list(hashes)):
            for p in hashes[row['sha']]:
                found[p['part']].append(dict(row,**p,name=path(stock,row['k'])))
    return found


def sibling(c,s,stock,key,field,relation,detail,idx=None,**extra):
    step=read_step(c,s,key,field,idx)
    require('raRef:CResource' in step['type'],'Expected resource')
    depot='depot:'+step['value']
    copies=[dict(x) for x in stock.execute('SELECT sid,ordinal FROM providers WHERE k=? ORDER BY sid,ordinal',(depot,))]
    return dict(key=depot,name=path(stock,depot),record=step['from'],field=field,relation=relation,
                detail=detail,step=step,providers=copies,**extra)


def ads(c,s,stock,folder,index,k):
    """Shared definition IDs plus actual CName entries in the other widget."""
    def links(id):
        return [read_step(c,s,id,'definitions',i) for i, in c.execute(
            "SELECT idx FROM reference WHERE s=? AND src=? AND field='definitions' ORDER BY idx",(s,id))]
    target=links(k)
    if not target:
        return []
    library=[read_step(c,s,int(t['to']),'libraryName') for t in target]
    variants=[]
    for peer, in c.execute("SELECT DISTINCT src FROM reference WHERE s=? AND dst=? AND field='definitions' AND src!=? ORDER BY src",
                          (s,int(target[0]['to']),k)):
        other=links(peer)
        if [x['to'] for x in target]!=[x['to'] for x in other]:
            continue
        a=sibling(c,s,stock,peer,'resource','format twin','The ordered advertisement definition IDs agree.',
                  definitions=target,otherDefinitions=other,library=library)
        if len(a['providers'])!=1:
            continue
        obj,row=objects(stock,folder,index,a['key'])
        witnesses=[dict(field=f,at=at,name=v) for f,t,at,_,_,v,_ in obj.fields(0)
                   if f.startswith('libraryItems[') and f.endswith('.name') and t=='CName']
        names={x['name'] for x in witnesses}
        a.update(sha=row['sha'],widgetItems=witnesses,matching=sum(x['value'] in names for x in library))
        a['detail']+=f" The supplied widget declares {a['matching']} of {len(library)} requested library names."
        variants.append(a)
    return variants


def selectors(c,s,stock):
    """Character weakspot list and every indexed selection edge to the affected record classes."""
    selected=[]
    boss=twid('Character.main_boss_chimera')
    for i,dst in c.execute("SELECT idx,dst FROM reference WHERE s=? AND src=? AND field='weakspots' ORDER BY idx",(s,boss)):
        a=sibling(c,s,stock,dst,'entityTemplatePath','selected weakspot','Listed on Character.main_boss_chimera.',
                  selector=read_step(c,s,boss,'weakspots',i),slot=read_step(c,s,dst,'slotToAttach'))
        selected.append(a)
    counts=Counter()
    for kind in ('Weakspot','Crosshair','Advertisement'):
        for field,n in c.execute("""SELECT r.field,count(*) FROM definition d JOIN reference r ON r.s=d.s AND r.dst=d.k
                WHERE d.s=? AND d.kind=? GROUP BY r.field""",(s,kind)):
            counts[kind+'.'+field]=n
    return selected,counts


def build_cache(out,con,c,rec,stock,folder,index,lookup,atlas,s,cat,edition,sha):
    selected,counts=selectors(c,s,stock)
    totals=Counter(resourceIDs=0,occurrences=0,owned=0,formatTwins=0,matchedNames=0,excludedChimera=0,
                   sameFlatReplacements=0,parallelContexts=0,automaticFallbacks=0,selectedChimera=len(selected),
                   selectedChimeraPresent=sum(bool(x['providers']) for x in selected),arrayPeers=0,
                   getterTargets=0,calledGetters=0,atlasPartMatches=0)
    rows=[]
    examples=[]
    for data in con.execute("SELECT * FROM asset WHERE s=? ORDER BY roots DESC,key",(s,)):
        key=data['key']
        raw=json.loads(data['data'])
        uses=raw['uses']
        info=dict(uses=uses,selectors=[],alternatives=[],scripts=[],counterparts=[],proposals=raw['proposals'],
                  automaticFallback=False,notes=[],atlasParts=[],arraySlots=[],branches=[])
        targets=info['alternatives']
        counted=set()
        totals.update(resourceIDs=1,occurrences=len(uses),owned=int(bool(data['owners'])))
        for u in uses:
            for other,build,ed in con.execute('SELECT s,cat,edition FROM source WHERE s!=? ORDER BY s',(s,)):
                otherstep=rec.execute('''SELECT d.at,a.dst,p.n FROM directory d
                    LEFT JOIN asset a ON a.s=d.s AND a.k=d.k AND a.idx IS ?
                    LEFT JOIN provider p ON p.s=d.s AND p.dst=a.dst WHERE d.s=? AND d.k=?''',
                    (u['index'],other,int(u['flat']))).fetchone()
                result='flat absent'
                if otherstep:
                    result=('unchanged' if otherstep['dst']==key else
                            'other supplied value' if otherstep['n'] else 'other or empty value')
                info['counterparts'].append(dict(cat=build,edition=ed,flat=u['flat'],index=u['index'],result=result,
                                          other=dict(otherstep) if otherstep else None))
                totals['sameFlatReplacements']+=int(result=='other supplied value')
                if result=='other supplied value' and build==cat and u['id']:
                    alt=sibling(c,other,stock,int(u['id']),u['field'],'edition peer',
                                'Same record and flat in the other cache.',u['index'],edition=ed,
                                comparison=changes(c,s,other,int(u['id'])))
                    require(alt['providers'] and alt['key']==otherstep['dst'],'Edition comparison drift')
                    targets.append(alt)
            if not u['id']:
                continue
            k=int(u['id'])
            f=u['field']
            kind=u['ownerKind']
            if (k,f) in counted:
                continue
            counted.add((k,f))
            for method in lookup(kind,f):
                if method not in info['scripts']:
                    info['scripts'].append(method)
                    for call in method['calls']:
                        if 'detail' in call:
                            info['notes'].append(call['detail'])
            if kind in ('Advertisement','Weakspot','Crosshair'):
                incoming=[dict(src=str(src),field=n,index=i) for src,n,i in c.execute(
                    'SELECT src,field,idx FROM reference WHERE s=? AND dst=? ORDER BY src,field,idx',(s,k))]
                info['selectors'].append(dict(id=u['id'],kind=kind,population={name:n for name,n in counts.items()
                                              if name.startswith(kind+'.')},incoming=incoming))
                if kind=='Weakspot' and u['label'].startswith('Weakspots.Chimera_') and selected:
                    require(all(x['step']['id']!=str(k) for x in selected),'Chimera now selects missing template')
                    info['selectors'][-1].update(excludedFrom='Character.main_boss_chimera.weakspots',
                                                selected=selected,slot=read_step(c,s,k,'slotToAttach'))
                if kind=='Advertisement':
                    targets.extend(ads(c,s,stock,folder,index,k))
            if kind in ('UIIcon','JournalIcon'):
                part=read_step(c,s,k,'atlasPartName')
                info['atlasParts'].append(dict(step=part,matches=atlas.get(part['value'],[])))
                totals['atlasPartMatches']+=len(atlas.get(part['value'],[]))
            if kind=='ComputerScreenType':
                for parent, in c.execute("SELECT src FROM reference WHERE s=? AND dst=? AND field='computerScreenType'",(s,k)):
                    branch=read_step(c,s,parent,'terminalScreenType')
                    a=sibling(c,s,stock,int(branch['to']),'libraryPath','parallel context',
                              'The same device defines separate 3×4 computer and terminal branches.',
                              computer=read_step(c,s,parent,'computerScreenType'),terminal=branch)
                    if a['providers']:
                        targets.append(a)
            for other in PARALLEL.get(f,[]):
                vals=read_step(c,s,k,other)['value']
                for i in (range(len(vals)) if isinstance(vals,list) else [None]):
                    a=sibling(c,s,stock,k,other,'parallel context','Separate authored field on the same owner.',i)
                    if a['providers']:
                        targets.append(a)
                    else:
                        info['branches'].append(a)
            if u['index'] is not None:
                arr=read_step(c,s,k,f)
                for i,v in enumerate(arr['value']):
                    if v==key[6:]:
                        continue
                    a=sibling(c,s,stock,k,f,'array peer','Different position in the same array.',i)
                    (targets if a['providers'] else info['arraySlots']).append(a)
        totals['getterTargets']+=bool(info['scripts'])
        totals['calledGetters']+=any(t['calls'] for t in info['scripts'])
        twins=[a for a in targets if a['relation']=='format twin']
        if targets and targets[0]['relation']=='edition peer':
            state='edition peer'
            comp=targets[0]['comparison']
            detail=f"Across {comp['fields']} fields the base record differs in {', '.join(comp['changed'])}. The supplied base path is {targets[0]['name']}. No EP1 substitution rule was found."
            totals['editionPeers']+=1
        elif twins:
            state='format twin'
            match=sum(a['matching']for a in twins)
            n=sum(len(a['library'])for a in twins)
            detail=f"{twins[0]['record']} shares ordered format IDs. The supplied widget libraries contain {match} of {n} requested entries."
            totals.update(formatTwins=1,matchedNames=match)
        elif any(x.get('excludedFrom') for x in info['selectors']):
            state='selector excluded'
            detail=(f"Character.main_boss_chimera selects {len(selected)} other weakspots. "
                    f"{totals['selectedChimeraPresent']} have entity providers. This ID is outside that list.")
            totals['excludedChimera']+=1
        elif targets:
            state=targets[0]['relation']
            detail=(f"{len(targets)} supplied resources in separate contexts or slots. "
                    f"{targets[0]['record']}.{targets[0]['field']} is one example.")
            totals['parallelContexts' if state=='parallel context' else 'arrayPeers']+=1
        elif not data['owners']:
            state='no owner'
            detail='The flat survives without an owning stock record. No active selector can be inferred from its spelling.'
        elif data['consumers']>data['owners']:
            state='reference only'
            detail='Incoming record references exist. No supplied counterpart was established by the tested rules.'
        else:
            state='owner only'
            detail='No upstream record in the consumer graph. Native or dynamic lookup remains possible.'
        if info['notes']:
            detail+=' '+' '.join(info['notes'])
        brief=dict(key=key,name=data['name'],label=data['label'],state=state,uses=len(uses),owners=data['owners'],
                   alternatives=len(targets),detail=detail)
        terms=' '.join([data['terms'],state,detail]+[str(a['name'])+' '+str(a['record'])for a in targets])
        out.execute('INSERT INTO asset VALUES(?,?,?,?,?,?)',(s,key,STATES.index(state),terms,compact(brief),compact(info)))
        rows.append(brief)
        if any(u['field'] in ('widgetStyleSheetPath','libraryPath','vfx_hitscan_trail_ricochet','rigsResRefs')
               for u in uses) or state=='edition peer' or (state in ('format twin','selector excluded') and all(e['state']!=state for e in examples)):
            examples.append(dict(title=brief['label'],detail=detail,key=key,state=state))
    rows.sort(key=lambda r:(STATES.index(r['state']),r['key']))
    out.execute('INSERT INTO source VALUES(?,?,?,?,?)',(s,cat,edition,sha,compact(totals)))
    findings=[dict(title='Static alternatives',detail=f"{totals['formatTwins']} missing IDs have advertisement peers with identical ordered format IDs. Their supplied widgets contain {totals['matchedNames']} matching library entries."),
              dict(title='Version and edition checks',detail=f"Compared each resource flat and array index against the other three caches. {totals['sameFlatReplacements']} comparisons led to a supplied replacement value."),
              dict(title='Compiled script boundary',detail=f"{totals['calledGetters']} affected IDs have indexed bytecode calls to their resource getters. Getter calls alone cannot show which record was passed.")]
    if totals['excludedChimera']:
        findings.append(dict(title='Chimera selection',detail=f"{totals['excludedChimera']} missing template IDs sit outside the boss weakspot list. The list has {len(selected)} entries with {totals['selectedChimeraPresent']} supplied templates."))
    return dict(sha=sha,counts=totals,rows=rows,summary=f"{len(rows)} IDs checked. No automatic resource fallback established. Separate selectors and authored alternatives are shown with their limits.",
                findings=findings,examples=examples)


def hashes():
    return {nm:sha256((ROOT/fn).read_bytes()).hexdigest() for nm,fn in FILES.items()}


def build(out):
    out.executescript(DDL)
    inputs={nm:json.loads((ROOT/fn).read_text('utf8'))for nm,fn in FILES.items()}
    with ExitStack() as stack:
        def read(path):
            db=stack.enter_context(closing(open_readonly(path)))
            db.execute('pragma cache_size=-68000')
            return db
        c,con,sc,rec=map(read,(SOURCE,CONSUMERS,DEST/'p4-scripts.sqlite',RECORDS))
        pins=dict(c.execute('SELECT * FROM metadata'))
        for db in (con,rec,sc):
            m=dict(db.execute('SELECT * FROM metadata'))
            require(all(pins[k]==m[k]for k in ('generation',*ROOTS)),'Changed database generation')
        folder=DEST/pins['generation']
        index=read(folder/'index.sqlite')
        out.executemany('INSERT INTO metadata VALUES(?,?)',dict(version=VERSION,generation=folder.name,
                        **{cat:pins[cat]for cat in ROOTS}).items())
        report=dict(version=VERSION,generation=folder.name,catalogs={},inputs=hashes())
        for cat,root in ROOTS.items():
            require(current(HOME,cat).stem==cat+'-'+pins[cat] and all(i['generation']==folder.name and
                    i['catalogs'][cat]['snapshot']==pins[cat] for i in inputs.values()),'Changed stock catalog')
            stock=read(current(HOME,cat))
            data=(root/'r6/cache/final.redscripts').read_bytes()
            require(sha256(data).hexdigest()==m[cat+'Sha256'],'Changed scripts')
            result=report['catalogs'][cat]=dict(snapshot=pins[cat],editions={})
            lookup=scripts(sc,cat,Bundle(data))
            atlas=atlas_parts(stock,folder,index)
            for s,edition,sha in con.execute('SELECT s,edition,sha FROM source WHERE cat=? ORDER BY s',(cat,)):
                require(sha==inputs['consumer']['catalogs'][cat]['editions'][edition]['sha'],'Changed consumer cache')
                result['editions'][edition]=build_cache(out,con,c,rec,stock,folder,index,lookup,atlas,s,cat,edition,sha)
                out.commit()
                print(cat,edition,result['editions'][edition]['counts'],flush=True)
        return report


def material_evidence(out,cat,mat,imp,material):
    bymesh=defaultdict(set)
    counts=Counter(materialParents=0,materialUses=0,meshAssignments=0,componentMatches=0,
                   alternateAssignments=0,suppliedOtherParents=0)
    for missing in material['missing']:
        counts.update(materialParents=1,materialUses=len(missing['uses']))
        refs=[]
        for u in missing['uses']:
            bymesh[u['source']].add(missing['key'])
            bid,=mat.execute('SELECT bid FROM file WHERE catalog=? AND sid=? AND ordinal=?',(cat,u['sid'],u['ordinal'])).fetchone()
            for e in u['entries']:
                for p in e['exact']:
                    counts['meshAssignments']+=1
                    routes=[dict(t)for t in imp.execute('''SELECT sid,ordinal,k,chunk,pid,obj,component,lookName,mask,origin,at,selection
                        FROM route WHERE catalog=? AND meshBid=? AND look=? AND meshObj=? AND mesh=? ORDER BY sid,ordinal,chunk,obj''',
                        (cat,bid,p['look'],e['mesh'],u['source']))]
                    counts['componentMatches']+=len(routes)
                    peers=[]
                    for t in mat.execute('''SELECT l.obj,l.name,p.at,p.entry,m.name AS slot,f.target,f.at AS targetAt
                           FROM look l JOIN part p ON p.bid=l.bid AND p.look=l.obj
                           JOIN material m ON m.bid=l.bid AND m.mesh=l.mesh AND m.entry=p.entry
                           JOIN flow f ON f.bid=m.bid AND f.owner=m.owner AND f.field='baseMaterial'
                           WHERE l.bid=? AND l.mesh=? AND p.seq=? AND p.entry!=? AND f.target!=?
                           ORDER BY l.obj,p.entry''',(bid,e['mesh'],p['seq'],e['entry'],missing['key'])):
                        supplied=mat.execute('SELECT sid,ordinal FROM file WHERE catalog=? AND k=? ORDER BY sid,ordinal',(cat,t['target'])).fetchall()
                        peers.append(dict(t,copies=[dict(x)for x in supplied]))
                    counts['alternateAssignments']+=len(peers)
                    counts['suppliedOtherParents']+=sum(bool(t['copies'])for t in peers)
                    refs.append(dict(key=u['source'],sid=u['sid'],ordinal=u['ordinal'],bid=bid,owner=u['owner'],at=u['at'],
                                     mesh=e['mesh'],entry=e['entry'],slot=e['slot'],part=p,routes=routes,peers=peers))
        put(out,cat,'material',dict(key=missing['key'],name=missing['name'],uses=missing['uses'],assignments=refs,
                  detail='Alternative looks use the same part position. A matching component identifies a stored route and does not establish visibility.'))
    return counts,bymesh


def world_evidence(out,cat,stock,world,bymesh):
    totals=Counter(worldIDs=0,distinctCookedTargets=0,withMissingParent=0,worldMaterialIntersections=0,
                   cookedMeshIDs=0,cookedIDsWithProviders=0)
    copies={}
    for r in world['rows']:
        totals['worldIDs']+=1
        companion=[]
        for key,n in r.get('companions',{}).items():
            if key=='depot:0':
                continue
            if key not in copies:
                copies[key]=[dict(x) for x in stock.execute('SELECT sid,ordinal,sha FROM inspections WHERE k=? ORDER BY sid,ordinal',(key,))]
                totals['distinctCookedTargets']+=1
                totals['cookedIDsWithProviders']+=bool(copies[key])
                totals['cookedMeshIDs']+=bool(copies[key] and str(path(stock,key)).endswith('.mesh'))
            companion.append(dict(key=key,uses=n,name=path(stock,key),copies=copies[key],missingParents=sorted(bymesh.get(key,()))))
        affected=[p for p in companion if p['missingParents']]
        totals['withMissingParent']+=bool(affected)
        totals['worldMaterialIntersections']+=sum(p['uses']for p in affected)
        put(out,cat,'world',dict(key=r['key'],scope=r['kind'],status=r['status'],detail=r['evidence'],
                   companions=companion,candidates=r.get('candidates',[]),example=r.get('example'),otherCopies=r.get('otherCopies',[])))
    return totals


def finish(out,report):
    inputs={nm:json.loads((ROOT/fn).read_text('utf8'))for nm,fn in FILES.items()}
    folder=DEST/report['generation']
    anim=unpack((DEST/'animation-sets.zlib').read_bytes())
    require(anim['generation']==folder.name,'Changed animation sets')
    with closing(open_readonly(folder/'index.sqlite')) as idx,closing(open_readonly(DEST/'materials.sqlite')) as mat, \
            closing(open_readonly(DEST/'impact.sqlite')) as imp:
        for cat,version in report['catalogs'].items():
            with closing(open_readonly(current(HOME,cat))) as stock:
                def source(kind, cat=cat):
                    return inputs[kind]['catalogs'][cat]
                pilot=source('pilot')
                counts=animation_evidence(out,cat,stock,folder,idx,pilot,anim)
                cm,bymesh=material_evidence(out,cat,mat,imp,source('material'))
                counts.update(cm)
                counts.update(world_evidence(out,cat,stock,source('world'),bymesh))
                print(cat,counts,flush=True)
                findings=[
                    dict(title='Clip fallback fields',detail=f"{counts['coverRows']} cover rows name their own animation as fallback. {counts['otherDistinctFallbacks']} other rows use a different clip. The cover CSV still has no provider."),
                    dict(title='Kerenzikov events',detail=f"{counts['sameRigPeers']} other entries have the same rig and clip names. {counts['repeatedLabels']} repeat a missing event label. The selected animation set matters."),
                    dict(title='Material assignments',detail=f"{counts['materialParents']} missing parents map to {counts['meshAssignments']} exact part assignments. {counts['componentMatches']} component routes match. {counts['suppliedOtherParents']} other look assignments have a supplied different parent at that position."),
                    dict(title='World companions',detail=f"{counts['worldIDs']} exceptions checked. {counts['distinctCookedTargets']} distinct nonzero cooked companions include {counts['cookedIDsWithProviders']} with physical inspections. {counts['withMissingParent']} world IDs have a companion with a missing material parent.")
                ]
                ids=[('pilot',COVER),('pilot',pilot['smg']['events'][0]['target']),('material',source('material')['missing'][0]['key']),
                     ('world',source('world')['rows'][0]['key'])]
                version['phase3']=dict(counts=counts,findings=findings,
                    summary='Physical archive evidence applies to both gameplay cache editions. No automatic resource redirect was established.',
                    examples=[dict(f,key=key,kind=kind)for f,(kind,key) in zip(findings,ids)])
            for ed,cache in version['editions'].items():
                for example in cache['examples']:
                    details=json.loads(out.execute('SELECT data FROM asset JOIN source USING(s) WHERE cat=? AND edition=? AND key=?',
                                            (cat,ed,example['key'])).fetchone()[0])
                    choices=details['alternatives'] or [x for t in details['selectors']for x in t.get('selected',[])]
                    example['alternatives']=[dict({k:a[k]for k in ('key','name','record','field','relation','detail')},
                           **{k:a['step'][k]for k in ('at','valueAt','flat','idx')})for a in choices[:3]]
    out.commit()
    require(out.execute('PRAGMA quick_check').fetchone()[0]=='ok','SQLite integrity failed')
    return report



def put(out,cat,kind,row):
    out.execute('INSERT INTO physical VALUES(?,?,?,?)',(cat,kind,row['key'],compact(row)))


def animation_evidence(out,cat,stock,folder,idx,pilot,anim):
    obj,row=objects(stock,folder,idx,ACT)
    fields={r[0]:r for r in obj.fields(0)}
    cover=[]
    totals=Counter(coverRows=0,distinctCoverFallbacks=0,otherDistinctFallbacks=0)
    for i in range(int(fields['rows'][5])):
        name=f'rows[{i}].'
        f=fields[name+'animFeatureName']
        main=fields[name+'animationData.animationName']
        fallback=fields[name+'animationData.fallbackAnimationName']
        if not f[5].startswith('Cover'):
            totals['otherDistinctFallbacks']+=main[5]!=fallback[5]
            continue
        cover.append(dict(index=i,feature=f[5],at=f[2],name=main[5],nameAt=main[2],
                          fallback=fallback[5],fallbackAt=fallback[2]))
        totals['coverRows']+=1
        totals['distinctCoverFallbacks']+=main[5]!=fallback[5]
    put(out,cat,'pilot',dict(key=COVER,database=ACT,sha=row['sha'],sid=row['sid'],ordinal=row['ordinal'],
          rows=cover,detail='The action database stores clip fallback names. These fields cannot supply a missing CSV.'))
    for item in pilot['absent']:
        if item['path'].endswith('.anims'):
            mantis='mantisblade' in item['path']
            matches=[r for r in pilot['finishers'] if r['tag'].startswith('Cyb_')==mantis]
            slots=[x for r in matches for x in r['slots']]
            for slot in slots:
                for kind in ('body','facial'):
                    ob,_=objects(stock,folder,idx,slot[kind]['key'])
                    buf=next(t[6] for t in ob.fields(slot[kind]['chunk']) if t[0]=='animBuffer')
                    slot[kind]['buffer']=dict(chunk=buf,type=ob.objects[buf][0])
            totals['pairedSlots']+=len(slots)
            put(out,cat,'pilot',dict(key=item['key'],name=item['path'],scenarios=matches,
                  detail='Matching named and timed body and facial clips have stored animation buffers. The missing alias has no demonstrated redirect.'))
    sets=anim['catalogs'][cat]['sets']
    source=pilot['smg']['key']
    rig=sets[source][0]['rig']
    wanted={ev['clip'] for ev in pilot['smg']['events']}
    hits=defaultdict(list)
    for key,providers in sets.items():
        if key==source:
            continue
        for aset in providers:
            if aset.get('rig')!=rig:
                continue
            clips=[x for x in anim['shapes'][aset['sha']][0] if x[0] in wanted]
            if not clips:
                continue
            other=Objects(folder,idx,aset)
            for name,obj,at,entry,entryAt,slotAt in clips:
                events=[]
                for child,parent,field,hook in other.handles:
                    if parent!=entry or field=='animation':
                        continue
                    for dst,owner,route,offset in other.handles:
                        if owner!=child or route!='events' or other.objects[dst][0]!='animAnimEvent_Effect':
                            continue
                        events.extend(dict(at=v[2],name=v[5],object=dst)for v in other.fields(dst)if v[0]=='effectName')
                hits[name].append(dict(key=key,name=path(stock,key),**aset,clip=obj,at=at,entry=entry,
                                       entryAt=entryAt,slotAt=slotAt,effects=events))
    for event in pilot['smg']['events']:
        peers=hits[event['clip']]
        totals['sameRigPeers']+=len(peers)
        totals['repeatedLabels']+=sum(event['label']==v['name'] for p in peers for v in p['effects'])
        totals['otherEffects']+=sum(len(p['effects']) for p in peers)
        put(out,cat,'pilot',dict(key=event['target'],event=event,rig=rig,peers=peers,
              detail='These other animation entries share the exact rig and clip name. Only events on each entry are compared.'))
    return totals


def verify():
    report=json.loads(REPORT.read_text('utf8'))
    require(report['version']==VERSION and report['inputs']==hashes(),'Input report changed')
    with closing(open_readonly(DB)) as db,closing(open_readonly(SOURCE)) as c,closing(open_readonly(CONSUMERS)) as con:
        require(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','Fallback DB failed integrity check')
        require(db.execute('SELECT count(*) FROM source').fetchone()[0]==4,'Cache count')
        for cat,v in report['catalogs'].items():
            for kind,fn in FILES.items():
                if kind=='consumer':
                    continue
                original=json.loads((ROOT/fn).read_text('utf8'))['catalogs'][cat]
                ch={'world':'rows','material':'missing','pilot':'absent'}[kind]
                found={key for key, in db.execute('SELECT key FROM physical WHERE cat=? AND kind=?',(cat,kind))}
                require(found=={r['key']for r in original[ch]},'Dropped physical ID')
                for ex in v['phase3']['examples']:
                    require(phase3(cat,ex['kind'],ex['key'])['key']==ex['key'],'Physical example mismatch')
            with closing(open_readonly(current(HOME,cat)))as stock:
                for ed,r in v['editions'].items():
                    s,sha,counts=db.execute('SELECT s,sha,counts FROM source WHERE cat=? AND edition=?',(cat,ed)).fetchone()
                    require(sha==r['sha'] and json.loads(counts)==r['counts'],'Cache disagreement')
                    found=search(cat,ed,limit=200)
                    require(found['rows']==r['rows'] and found['total']==len(r['rows']),'Asset pagination disagreement')
                    expected={key for key, in con.execute('SELECT key FROM asset WHERE s=?',(s,))}
                    require(expected=={a['key']for a in found['rows']},'Dropped resource IDs')
                    for row in r['rows']:
                        d=inspect(cat,ed,row['key'])
                        require(d['asset']==row and not d['automaticFallback'],'Missing ID promoted')
                        require(len(d['counterparts'])==3*row['uses'],'Missing cache comparison')
                        require(len(d['alternatives'])==row['alternatives'],'Incomplete alternatives')
                        selected=[x for t in d['selectors']for x in t.get('selected',[])]
                        for a in d['alternatives']+selected:
                            src=db.execute('SELECT s FROM source WHERE cat=? AND edition=?',(cat,a.get('edition',ed))).fetchone()[0]
                            step=a['step']
                            require(step==read_step(c,src,int(step['id']),step['field'],step['idx']),'Field evidence changed')
                            require(stock.execute('SELECT count(*) FROM providers WHERE k=?',(a['key'],)).fetchone()[0]
                                    ==len(a['providers'])>0,'Missing supplied alternative')
                            if a['relation']=='format twin':
                                require([x['to']for x in a['definitions']]==[x['to']for x in a['otherDefinitions']]
                                        and a['matching']==len(a['library']),'Format twin does not cover all requested names')
    print('All four stock caches, alternative fields, provider counts and physical exception cohorts verified.')


if __name__=='__main__':
    with exclusive(DEST,'p4-fallbacks'):
        if '--check' not in sys.argv:
            stage=DEST/(uuid4().hex+'.fallbacks.stage.sqlite')
            with closing(sqlite3.connect(stage)) as out:
                report=finish(out,build(out))
            stage.replace(DB)
            pending=REPORT.with_suffix('.stage.json')
            pending.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')
            pending.replace(REPORT)
        verify()

