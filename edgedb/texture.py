"""Reverse a changed texture through scoped material edges to actual component selections."""
from functools import lru_cache

GROUPS={
    'applicable':'Texture · applicable variants','possible':'Texture · possible variants',
    'indirect':'Texture · indirect users','excluded':'Texture · excluded paths'}
NOTES={
    'applicable':'An exact named look, exposed variant and compiled component reach this texture through an uncontested stored parameter and a set scene bit. Unspecified enable defaults and runtime conditions remain unknown.',
    'possible':'The texture is on a component path, but missing masks, omitted choices, multiple providers, part projections or unknown placement prevent a precise match.',
    'indirect':'These paths pass through secondary resources, header-only references or material graphs without a component route. Inspect sources and sector uses for other consumers.',
    'excluded':'A closer parameter, explicit disable, clear bit or missing scene flag excludes this specific path in the stored-value model. Other paths can still use the texture.'}


def value_name(field):
    return field.partition('].')[2].split('.')[0] if field.startswith('values[') else ''


def path_type(*,disabled,selection,origin,mask,scene,aligned,called,uncertain,indirect,shadowed):
    if shadowed:
        return 'excluded','Closer material defines the same parameter'
    if disabled:
        return 'excluded','Explicitly disabled component'
    if aligned and mask=='clear':
        return 'excluded','Cleared component bit'
    if aligned and scene==0:
        return 'excluded','Scene flag absent on this chunk'
    if indirect:
        return 'indirect','Secondary resource or header reference'
    if uncertain:
        return 'possible','Competing or unresolved provider'
    if selection!='exact':
        return 'possible','Mesh look · '+selection
    if origin!='compiled':
        return 'possible','Part projection requires a compiled selection'
    if not called:
        return 'possible','No unambiguous exposed template choice'
    if not aligned:
        return 'possible','No verified slot correspondence'
    if mask!='set' or scene!=1:
        return 'possible','Mask or render flags unspecified'
    return 'applicable','Exact exposed variant and set scene bit'


def changes(db,page,limit,label):
    q=db.execute
    cat=page['catalog']
    key=page['key']
    filtername=page['filter']
    if any(page[k] is not None for k in ('sid','ordinal','chunk')):
        raise ValueError('Texture paths take a key, an optional exact exposed name and a page')
    target=q('select kind,copies,payloads from z.source where cat=? and k=?',(cat,key)).fetchone()
    page['texture']=dict(target) if target else None
    if target and target[0] not in ('CBitmapTexture','CCubeTexture','CTextureArray','Multilayer_Mask'):
        raise ValueError('Select a texture or layer mask to trace a change')

    @lru_cache(8192)
    def where(b):
        return [dict(k=k,sid=s,ordinal=o,root=cls) for k,s,o,cls in q(
            'select k,sid,ordinal,root from m.file indexed by physical where bid=? and catalog=? order by sid,ordinal',(b,cat))]

    @lru_cache(8192)
    def parameters(b,j):
        return frozenset(k.split('.')[0] for k, in q('select name from m.atom where bid=? and owner=?',(b,j)))

    @lru_cache(8192)
    def callers(s,o,ch):
        result=[]
        for k,sid,ord_,idx,name,at in q("""select k,source,atRow,idx,name,at from u.caller
                where cat=? and sid=? and ordinal=? and chunk=? order by k,source,atRow,idx""",(cat,s,o,ch)):
            if filtername and name!=filtername:continue
            count=q("select count(*) from selection indexed by fromTemplate where catalog=? and k=? and name=?",(cat,k,name)).fetchone()[0]
            result.append(dict(key=k,sid=sid,ordinal=ord_,index=idx,name=name,at=at,unique=bool(name and count==1)))
        return result

    def step(b,j,field,at,t):
        return dict(payload=b,owner=j,field=field,offset=at,target=t,sources=where(b))

    def walk(b,j,chain,parameter,blocked,uncertain,indirect,seen):
        if (b,j) in seen:
            raise ValueError('Cyclic material path. Inspect the material sources directly.')
        if len(chain)>32:
            raise ValueError('Material path exceeds the supported depth')
        yield b,j,chain,blocked,uncertain,indirect
        for parent,obj,ambiguous,field,at,t in q("""select a.parent,a.owner,a.ambiguous,f.field,f.at,f.target
                from z.arc a indexed by incoming cross join m.flow f on a.ref=f.rowid and f.bid=a.parent and f.owner=a.owner
                where a.cat=? and a.b=? and a.obj=? order by a.ref""",(cat,b,j)):
            base=field=='baseMaterial'
            external=field.startswith('externalMaterials[')
            shadow=base and parameter and parameter in parameters(parent,obj)
            param=parameter if base else value_name(field)
            yield from walk(parent,obj,chain+[step(parent,obj,field,at,t)],param,
                            blocked or bool(shadow),uncertain or bool(ambiguous),indirect or not (base or external),seen|{(b,j)})

    def paths():
        for b,j,field,at in q("""select bid,owner,field,at from m.flow indexed by target
                   where target=? and embedded is null order by bid,rowid""",(key,)):
            if not where(b):continue
            scoped=q('select 1 from z.contained where cat=? and bid=? and k=? limit 1',(cat,b,key)).fetchone()
            secondary=not field.startswith('values[')
            yield from walk(b,j,[step(b,j,field,at,key)],value_name(field),False,
                            bool(scoped) or not target or target[2]!=1,secondary,set())

    @lru_cache(4096)
    def candidates(b,mesh,look):
        return [tuple(r) for r in q("""select a.rid,r.sid,r.ordinal,r.chunk,r.k,r.component,r.variant,r.mesh,r.lookName,
            r.obj,r.origin,r.mask,r.selection,l.enabled,l.ident,r.pid,r.at
            from u.candidate a indexed by candidates cross join u.link l on l.rid=a.rid
            cross join route r on r.rowid=a.rid and r.pid=l.pid and r.obj=l.obj and r.catalog=a.cat
            where a.cat=? and a.bid=? and a.mesh=? and (a.look=? or a.look is null) order by a.rid""",(cat,b,mesh,look))]

    def generate():
        from .impact import mask_state
        for b,j,chain,blocked,uncertain,indirect in paths():
            groups={}
            for mesh,look,seq,entry,flags,scene,lod in q("""select p.mesh,p.look,p.seq,p.entry,f.role,f.scene,f.lod
                  from u.piece p indexed by byMaterial left join u.flag f on f.id=p.flag
                  where p.bid=? and p.owner=? order by p.mesh,p.look,p.seq""",(b,j)):
                groups.setdefault((mesh,look),[]).append((seq,entry,flags,scene,lod))
            if not groups and not filtername and not q('SELECT 1 FROM z.arc WHERE cat=? AND b=? AND obj=? LIMIT 1',(cat,b,j)).fetchone():
                bucket='excluded' if blocked else 'indirect'
                if bucket==page['group']:
                    yield dict(where(b)[0],label=chain[-1]['field'],chunk=max(0,j),classification=bucket,
                               reason='Closer material defines the same parameter' if blocked else 'Stored field without a downstream material slot',
                               layersToTexture=chain[::-1],slots=[])
            for (mesh,look),slots in groups.items():
                rows=candidates(b,mesh,look)
                if not rows and not filtername and page['group']==('excluded' if blocked else 'indirect'):
                    w=where(b)[0]
                    appearance=q('select name from m.look where bid=? and mesh=? and obj=?',(b,mesh,look)).fetchone()[0]
                    yield dict(w,label=appearance or 'Unnamed material look',chunk=look,meshObj=mesh,lookName=appearance,
                               classification=page['group'],reason='Closer material defines the same parameter' if blocked else 'Material look with no matching component route',layersToTexture=chain[::-1],
                               slots=[dict(seq=a,entry=e,render=f,lod=l) for a,e,f,s,l in slots])
                for rid,s,o,ch,k,component,variant,meshkey,lname,obj,origin,mask,selection,enabled,ident,pid,offset in rows:
                    options=callers(s,o,ch)
                    if filtername and not options:continue
                    for caller in options or [None]:
                        by_reason={}
                        for seq,entry,flags,scene,lod in slots:
                            bit=mask_state(mask,seq) if flags else 'unknown'
                            state,reason=path_type(disabled=enabled==0,selection=selection,origin=origin,
                               mask=bit,scene=scene,aligned=flags is not None,called=caller and caller['unique'],
                               uncertain=uncertain,indirect=indirect,shadowed=blocked)
                            if state==page['group']:
                                by_reason.setdefault(reason,[]).append(dict(seq=seq,entry=entry,maskBit=bit,render=flags,lod=lod))
                        for reason,subset in by_reason.items():
                            yield dict(label=(caller['name'] if caller else variant) or component or 'Unnamed component',
                                  classification=page['group'],reason=reason,caller=caller,k=k,sid=s,ordinal=o,chunk=ch,variant=variant,
                                  routeId=rid,component=component,componentId=ident,pid=pid,obj=obj,origin=origin,at=offset,
                                  mesh=meshkey,meshName=label(meshkey),meshObj=mesh,lookName=lname,look=look,selection=selection,
                                  enabled=enabled,mask=mask,slots=subset,layersToTexture=chain[::-1])
    from itertools import islice
    return list(islice(generate(),page['offset'],page['offset']+limit+1))
