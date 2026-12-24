"""Trace missing material parents to stored selectors, render chunks and particle emitters."""
import argparse
from array import array
from collections import Counter,defaultdict
from contextlib import ExitStack,closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.headers import MAX_BLOCK
from edgedb.impact import mask_state
from edgedb.query import lookup_name
from edgedb.sector_nodes import _inflate,_little_endian
from edgedb.structures import Objects
from tools.index_packages import DEST,HOME,ROOTS,current,exclusive,first_block,open_readonly,payload,stamp,verified
from tools.p3_contexts import unpack,require,check_db

PLAN=ROOT/'planning'
REPORT=PLAN/'trace-materials.json'


def indices(data,base,size,desc,part,seq,first_stop):
    fmt={'IBCT_IndexUShort':'H','IBCT_IndexUInt':'I'}[desc['pe']]
    n=int(part['numIndices'])
    nv=int(part['numVertices'])
    needed=array(fmt).itemsize*n
    require(0<=base<base+size<=len(data) and n>0 and n%3==0,'Invalid render index header')
    if 'teOffset' in desc:
        relative=int(desc['teOffset'])
        origin='explicit'
    else:
        # The first span consumes the entire gap to the next offset or the end, up to word alignment.
        require(seq==0 and first_stop in (needed,(needed+3)&~3),'Unbounded first index span')
        relative=0
        origin='first span' if first_stop==needed else 'first span with alignment'
    require(0<=relative and relative+needed<=size and relative%array(fmt).itemsize==0,'Invalid index span')
    at=base+relative
    values=_little_endian(array(fmt,data[at:at+needed]))
    require(max(values)<nv,'Vertex index outside chunk')
    distinct=sum(i!=j and i!=k and j!=k for i,j,k in zip(*[iter(values)]*3))
    return dict(at=at,origin=origin,type=desc['pe'],vertices=nv,indices=n,maxIndex=max(values),
                triangles=n//3,distinctIndexTriples=distinct,sha256=sha256(data[at:at+needed]).hexdigest())


def render_info(obj,geometry,raw):
    if geometry.get('digest'):
        require(sha256(raw).hexdigest()==geometry['digest'],'Skin buffer digest changed')
    desc=defaultdict(dict)
    names=defaultdict(list)
    fields={}
    for p,t,at,n,kind,v,i in obj.fields(geometry['render']):
        if p in ('header.indexBufferOffset','header.indexBufferSize'):
            fields[p]=int(v)
        if m:=re.fullmatch(r'header\.renderChunkInfos\[(\d+)\]\.chunkIndices\.(pe|teOffset)',p):
            desc[int(m[1])][m[2]]=v
        if m:=re.fullmatch(r'header\.renderChunkInfos\[(\d+)\]\.materialId\[(\d+)\]',p):
            names[int(m[1])].append(dict(index=int(m[2]),name=v,at=at))
    size=fields['header.indexBufferSize']
    stop=min([size]+[int(d['teOffset']) for d in desc.values() if 'teOffset' in d])
    return dict(sha256=sha256(raw).hexdigest(),base=fields['header.indexBufferOffset'],size=size,
                firstStop=stop,descriptors=desc,names=names)


def route_state(selection,chosen,matched,looks):
    if selection=='exact':
        require(chosen in looks,'Exact selection outside mesh')
        return 'selected' if chosen in matched else 'other'
    if selection=='omitted':
        return 'every look' if matched and matched==looks else 'subset' if matched else 'none'
    return 'ambiguous'


def selectors(cat,src,mesh,looks,slots,db):
    vis,impact,sector=db['visibility'],db['impact'],db['sector-looks']
    matched={row['look'] for row in slots}
    routes=[]
    for rid,look,sel,en,mask in vis.execute("""SELECT c.rid,c.look,l.selection,l.enabled,l.mask
            FROM candidate c JOIN link l USING(cat,rid)
            WHERE c.cat=? AND c.bid=? AND c.mesh=? ORDER BY c.rid""",(cat,src['bid'],mesh)):
        r=dict(impact.execute("""SELECT sid,ordinal,k,chunk,pid,obj,component,variant,mesh,lookName,origin,at,selection
            FROM route WHERE catalog=? AND rowid=?""",(cat,rid)).fetchone())
        # Byte-identical meshes under other keys cannot establish a caller of this source.
        if mesh and (r['sid'],r['ordinal'])!=(src['sid'],src['ordinal']): continue
        if not mesh and r['mesh']!=src['source']: continue
        require(r['selection']==sel,'Stale component route')
        state=route_state(sel,look,matched,set(looks))
        bits=[mask_state(mask,s['seq']) for s in slots if sel=='omitted' or look==s['look']]
        if state=='selected':
            c=dict(db['components'].execute('SELECT * FROM component WHERE pid=? AND obj=?',(r['pid'],r['obj'])).fetchone())
            require(r['origin']=='compiled' and (c['mesh'],c['meshAt'],c['appearance'],c['mask'],c['enabled'])==
                    (r['mesh'],r['at'],looks[look],mask,en) and c['appearanceAt'] is not None,'Component field mismatch')
            r.update(compiled=c,sourceName=lookup_name(db['stock'],r['k']))
        routes.append(dict(r,rid=rid,look=look,enabled=en,mask=mask,state=state,bits=bits))
    sectors=[]
    if not mesh:
        for row in sector.execute("""SELECT sid,ordinal,k,chunk,field,at,appearance,placements,lookState FROM refs INDEXED BY by_mesh
              WHERE catalog=? AND mesh=? AND embedded IS NULL ORDER BY sid,ordinal,chunk,at""",(cat,src['source'])):
            chosen=[i for i,v in looks.items() if v==row['appearance']]
            state=route_state(row['lookState'],chosen[0] if len(chosen)==1 else None,matched,set(looks))
            sectors.append(dict(row,state=state))
    return routes,sectors


def embedded(obj,chunk,imports):
    slot,=[slot for slot,j,h in obj.embedded if j==chunk]
    row=imports[slot]
    require(row['verb']=='embeds','Missing local resource')
    return dict(slot=slot,name=json.loads(row['guard'])[0],at=row['location'])


def particle(cat,x,obj,imports,db,folder):
    chain=[]
    child=x['owner']
    for typ,path in [('CParticleEmitter','localMaterialInstance'),('CParticleSystem',r'emitters\[\d+\]')]:
        step,=[dict(owner=o,target=i,field=p,at=a) for i,o,p,a in obj.handles
               if i==child and obj.objects[o][0]==typ and re.fullmatch(path,p)]
        chain.append(step)
        child=step['owner']
    system,emitter=child,chain[0]['owner']
    local=embedded(obj,system,imports)
    track,=[dict(obj=j,field=p,at=at) for j,row in enumerate(obj.objects) if row[0]=='effectTrackItemParticles'
            for p,t,at,n,k,v,i in obj.fields(j) if k=='import' and p=='particleSystem' and i==local['slot']]
    event,=[dict(field=p,at=at) for i,o,p,at in obj.handles if i==track['obj'] and o==0 and p.startswith('events[')]
    other,=[dict(target=imports[i]['dst'],name=json.loads(imports[i]['guard'])[0],at=at)
            for p,t,at,n,k,v,i in obj.fields(emitter) if p=='material' and k=='import']
    worlds=[]
    for src,s,o,pos in db['stock'].execute("""SELECT src,sid,ordinal,pos FROM edges
          WHERE dst=? AND label='h' ORDER BY sid,ordinal,pos""",(x['source'],)):
        sha,meta,num,buf=db['nodes'].execute("""SELECT s.sha,d.metadata,b.records,b.nodeIndices
            FROM sectors s JOIN details d USING(result) JOIN buffers b ON b.id=d.dataId
            WHERE s.catalog=? AND s.sid=? AND s.ordinal=? AND s.k=?""",(cat,s,o,src)).fetchone()
        nodes=json.loads(_inflate(meta,MAX_BLOCK))
        ids=_little_endian(array('I',_inflate(buf,4*num)))
        require(len(ids)==num,'World placement count mismatch')
        sector=Objects(folder,db['idx'],dict(sha=sha))
        for j,row in enumerate(sector.objects):
            if row[0]!='worldEffectNode':continue
            for p,t,at,n,k,v,i in sector.fields(j):
                if i==pos and k=='import' and p=='effect':
                    worlds.append(dict(source=src,name=lookup_name(db['stock'],src),sid=s,ordinal=o,chunk=j,
                        field=p,at=at,slot=pos,records=[u for u,idx in enumerate(ids) if nodes['chunks'][idx]==j]))
    require(worlds,'Missing typed world effect evidence')
    return dict(chain=chain,embedded=local,track=track,event=event,emitterMaterial=other,sectors=worlds)


def mesh_use(cat,x,entry,obj,imports,db,read):
    vis,mat=db['visibility'],db['materials']
    b,j=x['bid'],entry['mesh']
    geometry=unpack(db['geometry'].execute("SELECT data FROM objects WHERE bid=? AND obj=? AND kind='CMesh'",(b,j)).fetchone()[0])
    raw,info=read(j,geometry)
    looks=dict(mat.execute('SELECT obj,name FROM look WHERE bid=? AND mesh=? ORDER BY handleAt',(b,j)))
    slots=[]
    unresolved=[]
    n=0
    for look,name in looks.items():
        count,ok=vis.execute('SELECT count,ok FROM concordance WHERE bid=? AND mesh=? AND look=?',(b,j,look)).fetchone()
        require(ok and count==len(geometry['parts']),'Unaligned render slots')
        parts=mat.execute('SELECT seq,name,at,entry,state FROM part WHERE bid=? AND look=? ORDER BY seq',(b,look)).fetchall()
        require([p[0] for p in parts]==list(range(count)),'Invalid appearance ordinals')
        n+=count
        for seq,slot,at,index,state in parts:
            if state!='exact':
                unresolved.append(dict(look=look,seq=seq,name=slot,at=at,state=state))
                continue
            if index!=entry['entry']: continue
            part=geometry['parts'][seq]
            owner,mask,lod,offset=vis.execute("""SELECT p.owner,f.role,f.lod,r.at FROM piece p
                    JOIN flag f ON f.id=p.flag JOIN render r USING(bid,mesh,seq)
                    WHERE p.bid=? AND p.mesh=? AND p.look=? AND p.seq=?""",(b,j,look,seq)).fetchone()
            require((owner,slot,mask,lod,offset)==(x['owner'],entry['name'],part['renderMask'],part['lodMask'],part['offset']),
                    'Material piece or render mismatch')
            tags=info['names'].get(seq,[])
            link='omitted' if not tags else 'matched' if any(t['name']==slot for t in tags) else 'different'
            tri=indices(raw,info['base'],info['size'],info['descriptors'][seq],part,seq,info['firstStop'])
            slots.append(dict(look=look,name=name,seq=seq,at=at,renderAt=offset,mask=mask,lod=lod,
                          renderNames=tags,nameState=link,span=tri))
    direct=[dict(t,seq=i) for i,rows in info['names'].items() for t in rows if t['name']==entry['name'] and entry['name']]
    if slots:state='assigned'
    elif unresolved or not entry['name'] or direct or not n:state='unresolved'
    else:state='unselected'
    routes,sectors=selectors(cat,x,j,looks,slots,db)
    return dict(state=state,entry=entry,embedded=embedded(obj,j,imports) if j else None,
                render=geometry['render'],buffer=geometry['buffer'],bufferSha=info['sha256'],looks=len(looks),
                checkedSlots=n,unresolved=unresolved,allLooks=bool(slots) and {r['look'] for r in slots}==set(looks),
                directNames=direct,slots=slots,routes=routes,sectors=sectors)


def scan(cat,folder,prior,db):
    stock,mat=db['stock'],db['materials']
    pending=defaultdict(lambda:defaultdict(list))
    for item in prior['absent']:
        require(not stock.execute('SELECT 1 FROM providers WHERE k=?',(item['key'],)).fetchone(),'Parent provider found')
        for u in item['uses']:
            pending[u['sid']][u['ordinal']].append(dict(source=u['source'],sid=u['sid'],ordinal=u['ordinal'],
                     owner=u['owner'],at=u['at'],parent=item['key'],parentName=item['name']))
    uses=[]
    for sid,files in sorted(pending.items()):
        src=stock.execute('SELECT * FROM sources WHERE id=?',(sid,)).fetchone()
        path=ROOTS[cat]/'archive/pc'/src['name']
        archive=verified(path,src['header'],src['idx'],src['total'],tuple(json.loads(src['stamp'])))
        with path.open('rb') as stream:
            for ordinal,rows in sorted(files.items()):
                b,key,root,sha=mat.execute('SELECT bid,k,root,sha FROM file WHERE catalog=? AND sid=? AND ordinal=?',
                                           (cat,sid,ordinal)).fetchone()
                row=stock.execute('SELECT * FROM providers WHERE k=? AND sid=? AND ordinal=?',(key,sid,ordinal)).fetchone()
                require(sha256(first_block(stream,archive,row)).hexdigest()==sha,'Stale source bytes')
                obj=Objects(folder,db['idx'],dict(sha=sha))
                imports={v['pos']:v for v in stock.execute("""SELECT pos,dst,guard,verb,location FROM edges INDEXED BY by_source
                    WHERE src=? AND sid=? AND ordinal=? AND label='h'""",(key,sid,ordinal))}
                cache={}
                def read(j,g, archive=archive, cache=cache, obj=obj, row=row):
                    if j not in cache:
                        i=g['buffer']
                        raw=payload(stream,archive,row,dict(buffer=i+1,stored=obj.buffers[i][3],size=obj.buffers[i][4]))
                        cache[j]=raw,render_info(obj,g,raw)
                    return cache[j]
                for x in sorted(rows,key=lambda u:(u['owner'],u['at'])):
                    require(key==x['source'],'Source mismatch')
                    x.update(root=root,bid=b,sha=sha,name=lookup_name(stock,key))
                    ref,=mat.execute("""SELECT rowid FROM flow WHERE bid=? AND owner=? AND field='baseMaterial'
                                  AND target=? AND at=? AND embedded IS NULL""",(b,x['owner'],x['parent'],x['at'])).fetchone()
                    x['flow']=ref
                    require(not db['precedence'].execute('SELECT 1 FROM arc WHERE cat=? AND b=? AND obj=?',
                            (cat,b,x['owner'])).fetchone(),'Indirect material consumer needs tracing')
                    entries=[dict(r) for r in mat.execute('SELECT * FROM material WHERE bid=? AND owner=?',(b,x['owner']))]
                    if entries:
                        entry,=entries
                        x.update(mesh_use(cat,x,entry,obj,imports,db,read))
                    elif root=='worldEffect':
                        x.update(state='particle',effect=particle(cat,x,obj,imports,db,folder))
                    else:
                        require(root=='CMaterialInstance' and x['owner']==0,'Unexpected material owner')
                        inbound=stock.execute('SELECT count(*) FROM edges WHERE dst=?',(key,)).fetchone()[0]
                        require(not inbound,'Unhandled instance consumer')
                        x.update(state='standalone',inbound=inbound)
                    uses.append(x)
        require(stamp(path)==json.loads(src['stamp']),'Archive changed while reading')
    require(len(uses)==len({(x['sid'],x['ordinal'],x['owner'],x['at']) for x in uses})==prior['counts']['missingUses'],
            'Parent use inventory mismatch')
    return uses


def build():
    meta=json.loads((DEST/'current.json').read_bytes())
    generation=meta['generation']
    folder=DEST/generation
    raw=(PLAN/'close-materials.json').read_bytes()
    prior=json.loads(raw)
    require(generation==prior['generation'],'Stale material study')
    out=dict(generation=generation,version='trace-materials-1',priorSha=sha256(raw).hexdigest(),catalogs={})
    for cat in ROOTS:
        snap=meta['catalogs'][cat]['snapshot']
        require(current(HOME,cat).stem==cat+'-'+snap and prior['catalogs'][cat]['snapshot']==snap,'Stale catalog')
        with ExitStack() as stack:
            def connect(path):return stack.enter_context(closing(open_readonly(path)))
            db={k:connect(DEST/(k+'.sqlite')) for k in ('materials','geometry','precedence','visibility','impact','sector-looks','components')}
            for d in db.values():check_db(d,cat,snap,generation)
            db.update(idx=connect(folder/'index.sqlite'),stock=connect(current(HOME,cat)),nodes=connect(DEST/'nodes.sqlite'))
            require(db['nodes'].execute('SELECT 1 FROM info WHERE catalog=? AND snapshot=?',(cat,snap)).fetchone(),'Stale node index')
            uses=scan(cat,folder,prior['catalogs'][cat],db)
            result=summarize(snap,uses)
            print(cat,result['counts'],flush=True)
            out['catalogs'][cat]=result
    return out


def summarize(snap,uses):
    groups=defaultdict(list)
    states=defaultdict(Counter)
    for x in uses:
        groups[x['state']].append(x)
        states[x['parent']][x['state']]+=1
    assigned=groups['assigned']
    slots=[s for x in assigned for s in x['slots']]
    chunks={}
    for x in assigned:
        for row in x['slots']:
            k=x['sid'],x['ordinal'],x['entry']['mesh'],row['seq']
            require(chunks.setdefault(k,row['span'])==row['span'],'Same chunk has different index data')
    routes=[(x,r) for x in assigned for r in x['routes']]
    exact=[(x,r) for x,r in routes if r['state']=='selected']
    sectors=[r for x in assigned for r in x['sectors']]
    particles=groups['particle']
    c=dict(parents=len(states),uses=len(uses),sources=len({(x['sid'],x['ordinal']) for x in uses}),
           assignedParents=sum(bool(v['assigned']) for v in states.values()),assignedUses=len(assigned),
           embeddedUses=sum(bool(x['embedded']) for x in assigned),everyLookUses=sum(x['allLooks'] for x in assigned),
           alignedSlots=len(slots),triangleSlots=sum(s['span']['distinctIndexTriples']>0 for s in slots),
           physicalChunks=len(chunks),triangleTriples=sum(t['triangles'] for t in chunks.values()),
           distinctIndexTriples=sum(t['distinctIndexTriples'] for t in chunks.values()),
           explicitOffsets=sum(s['span']['origin']=='explicit' for s in slots),
           alignedFirstOffsets=sum(s['span']['origin']=='first span with alignment' for s in slots),
           sceneSlots=sum('MCF_RenderInScene' in s['mask'].split(' | ') for s in slots),
           matchingNames=sum(s['nameState']=='matched' for s in slots),
           differingNames=sum(s['nameState']=='different' for s in slots),
           omittedNames=sum(s['nameState']=='omitted' for s in slots),
           namedRoutes=len({r['rid'] for x,r in exact}),
           selectedUses=len({(x['sid'],x['ordinal'],x['flow']) for x,r in exact}),
           omittedEveryLookRoutes=len({r['rid'] for x,r in routes if r['state']=='every look' and r['enabled']!=0}),
           disabledEveryLookRoutes=len({r['rid'] for x,r in routes if r['state']=='every look' and r['enabled']==0}),
           namedSectors=sum(s['state']=='selected' for s in sectors),
           subsetSectorPairs=sum(s['state']=='subset' for s in sectors),
           tracedParents=sum(bool(v['assigned'] or v['particle']) for v in states.values()),
           unselectedOnlyParents=sum(set(v)=={'unselected'} for v in states.values()),
           standaloneOnlyParents=sum(set(v)=={'standalone'} for v in states.values()),
           particleUses=len(particles),standaloneUses=len(groups['standalone']),
           unselectedUses=len(groups['unselected']),unresolvedUses=len(groups['unresolved']))
    require(sum(c[k+'Uses'] for k in ('assigned','particle','standalone','unselected','unresolved'))==len(uses),'Use partition')
    require(c['tracedParents']+c['unselectedOnlyParents']+c['standaloneOnlyParents']==c['parents'],'Parent partition')
    require(c['namedRoutes']==2 and c['namedSectors']==0 and all(r['mask'] is None and r['enabled'] is None
                for x,r in exact),'Stored selectors changed')
    findings=[
        dict(title='Index data behind the assignments',detail=f"{c['triangleSlots']} slots map to {len(chunks)} physical chunks with in-range triangle indices. {c['sceneSlots']} slots have a scene flag. The stored materialId matches {c['matchingNames']} names and differs for {c['differingNames']}. {c['omittedNames']} have no render name."),
        dict(title='What the stored selectors choose',detail=f"{c['namedRoutes']} compiled components select affected looks. Both omit enable and mask fields. {c['omittedEveryLookRoutes']} more omit the look, have no explicit disable and use meshes where every stored look includes an affected entry. No named sector selection matched an affected slot."),
        dict(title='Outside the assigned mesh slots',detail=f"{len(particles)} children reach particle emitters in a placed fire effect. {c['unselectedUses']} named entries are absent from all stored looks on their meshes. {c['unresolvedUses']} unnamed proxy entries cannot be bound. {c['standaloneUses']} standalone instances have no incoming stock edges."),
        dict(title='Which parents have a stored use?',detail=f"{c['tracedParents']} missing IDs reach mesh slots or emitters. Of the rest, {c['unselectedOnlyParents']} occur only on unselected entries and {c['standaloneOnlyParents']} occur only on standalone instances with no incoming stock edges.")]
    examples=[]
    for x,r in exact:
        selected=[s for s in x['slots'] if s['look']==r['look']]
        examples.append(dict(id=x['parent'],title=r['component']+' / '+r['lookName'],
            detail=f"Compiled {r['compiled']['kind']} appearance at byte {r['compiled']['appearanceAt']} selects {x['entry']['name']}. Chunk {selected[0]['seq']} has {selected[0]['span']['triangles']:,} index triples."))
    x=particles[0]
    s=x['effect']['sectors'][0]
    examples.append(dict(id=x['parent'],title='Fire effect in a streaming sector',
        detail=f"World effect node {s['chunk']} has placement record {s['records'][0]}. Three emitters reference local instances with this missing shader parent. A separate generic material is also recorded."))
    for x in assigned:
        for slot in x['slots']:
            if slot['nameState']=='different':
                examples.append(dict(id=x['parent'],title=x['name'].split('\\')[-1],
                    detail=f"Look slot {slot['seq']} names {x['entry']['name']}. The render header names {slot['renderNames'][0]['name']}. Priority is unverified."))
    summary=f"{c['assignedParents']} of {c['parents']} missing parents reach stored mesh assignments through {len(assigned)} of {len(uses)} children. All parents remain absent. Runtime visibility is unverified."
    return dict(snapshot=snap,counts=c,summary=summary,findings=findings,examples=examples,
                parentStates=dict(states),uses=uses)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    with exclusive(DEST,'trace-materials'):
        check=parser.parse_args().check
        report=build()
        if check:require(report==json.loads(REPORT.read_bytes()),'Material evidence changed')
        else:
            pending=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
            pending.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
            pending.replace(REPORT)
