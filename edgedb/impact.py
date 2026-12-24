"""Read-only, snapshot-bound appearance, material, slot and geometry evidence."""
from contextlib import closing
from functools import lru_cache
import json
from .query import typed
from .evidence import augment,extra_rows,unpack
from . import texture
from .storage import open_readonly
from .sector_tails import tail_users

LIMIT=30
GROUPS={**texture.GROUPS,'equipment':'Equipment parameters','loot':'Loot assignments','parts':'Declared parts','bones':'Rig hierarchy','passes':'Shader passes','choices':'Template choices','components':'Component meshes','materials':'Mesh materials',
        'fields':'Material fields','sources':'Material consumers','users':'Mesh users',
        'skinning':'Rig users','attachments':'Attachment slots','overrides':'Part overrides',
        'sectors':'Sector mesh fields','cooked':'Cooked sector uses'}
NOTES={**texture.NOTES,
 'equipment':'Compiled attachment parameters can name a slot ID or leave it absent. Candidate spellings are hypotheses. A parameter name alone cannot establish the equipped item.',
 'loot':'Stored fields from compiled loot slot components. Random selection and game state remain unknown.',
 'parts':'Component IDs are compared within the declared part and its compiled appearance. Source selection and live equipment are separate questions.',
 'bones':'Follow the stored rig parent index, transforms and explicit retarget sources. A parent of −1 marks a root.',
 'passes':'Recorded template stages and flags. Omitted flags remain unknown. Live draw calls are outside this index.',
 'choices':'Match the internal name on a single physical target. Missing names have no automatic fallback.',
 'components':'Compiled fields use decoded package offsets. Part overrides use first-segment offsets. Omitted look names and masks remain unknown.',
 'overrides':'A part override matches by part resource and component name. The recorded fields may omit a look or a mask.',
 'materials':'Slot names match entries of the same mesh. A buffered value uses the decoded local material buffer. Inherited names describe stored parameters only.',
 'sources':'Direct stored material fields, including those inside local mesh buffers. Follow the source again to trace another layer.',
 'fields':'A stored value on a child can shadow the same name on its parent. Repeated parameter names alone cannot establish shader evaluation.',
 'users':'These are recorded mesh consumers. Look names and masks describe stored selections. Runtime visibility remains unknown.',
 'skinning':'A subset means the chosen rig contains all named mesh bones. It does not establish compatible weights, bind poses or deformation.',
 'attachments':'Match the binding name and slot within one compiled package. An unresolved name may be supplied by another component or template.',
 'sectors':'Direct fields and placement counts. One owner may contain several references. Runtime visibility and instance priority remain unknown.',
 'cooked':'Each row is a nonzero cooked reference. The byte belongs to the decoded sector first segment.'}


def mask_state(mask,index):
    if mask is None or not 0<=index<64:
        return 'unknown'
    return 'set' if int(mask)&(1<<index) else 'clear'


def page_text(page):
    lines=[page['title'],page['name'] or page['key'],page['catalog']+' · '+page['snapshot'],page['note']]
    for n,row in enumerate(page['rows'],page['offset']+1):
        lines.append('\n'+str(n)+'. '+row['label'])
        for k,v in row.items():
            if k!='label' and v is not None:
                lines.append('  '+k+' = '+(json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else str(v)))
    if not page['rows']:
        lines.append('No stored matches in this view.')
    if page['nextOffset'] is not None:
        lines.append('Continue with --offset '+str(page['nextOffset']))
    return '\n'.join(lines)+'\n'


def attach(db,base,filename,alias,cat,snapshot,gen):
    path=base/(filename+'.sqlite')
    if not path.is_file():
        raise ValueError('Missing '+filename+' index')
    db.execute('ATTACH DATABASE ? AS '+alias,(path.as_uri()+'?mode=ro&immutable=1',))
    data=dict(db.execute('SELECT * FROM '+alias+'.metadata'))
    if data.get(cat)!=snapshot or (alias!='c' and data.get('generation')!=gen):
        raise ValueError('Stale '+filename+' index')


def impact(reader,home,key,*,group=None,name=None,sid=None,ordinal=None,chunk=None,offset=0):
    key=typed(key)
    cat,snapshot=reader.info['id'],reader.info['snapshot']
    if (group is not None and group not in GROUPS) or len(name or '')>256 or (sid is None)!=(ordinal is None) or any(
            v is not None and not 0<=v<2**32 for v in (sid,ordinal,chunk,offset)):
        raise ValueError('Invalid view, copy, filter or page')
    base=home/'structures'
    if not (base/'impact.sqlite').is_file():
        raise ValueError('Build the stock impact index first')
    generation=json.loads((base/'current.json').read_text('utf8'))['generation']
    with closing(open_readonly(base/'impact.sqlite')) as db:
        q=db.execute
        pin=dict(q('SELECT * FROM metadata'))
        if pin.get(cat)!=snapshot or pin.get('generation')!=generation:
            raise ValueError('Impact index belongs to another generation')
        attach(db,base,'materials','m',cat,snapshot,generation)
        attach(db,base,'components','c',cat,snapshot,generation)
        source=q('SELECT root FROM m.file INDEXED BY byKey WHERE catalog=? AND k=? LIMIT 1',(cat,key)).fetchone()
        if not group:
            group={'CMesh':'materials','entEntityTemplate':'choices','appearanceAppearanceResource':'components',
                   'animRig':'skinning'}.get(source[0] if source else None,'fields' if source else 'sources')
        if group in ('cooked','sectors') and (sid is not None or name or chunk is not None):
            raise ValueError('Sector views take a target key and page only')
        page=dict(version='impact-1',catalog=cat,snapshot=snapshot,generation=generation,key=key,name=reader.name(key),
                  group=group,title=GROUPS[group],offset=offset,note=NOTES[group],filter=name,chunk=chunk,sid=sid,ordinal=ordinal)
        @lru_cache(1024)
        def label(k):
            return reader.name(k) or k if k else None

        def local(bid,owner,resource,at,field,emb,source):
            data=dict(field=field,offset=at)
            if emb is not None:
                slot=int(resource.rsplit(':',1)[1])
                rec=q('SELECT target,name FROM local WHERE catalog=? AND sid=? AND ordinal=? AND slot=?',
                      (cat,*source,slot)).fetchone()
                data.update(embeddedChunk=emb,embeddedName=rec[1] if rec else None,
                            embeddedKey=rec[0] if rec else None)
            else:
                data.update(target=resource,targetName=label(resource))
            return data

        @lru_cache(512)
        def material_fields(bid,owner,s,o):
            result=[]
            for field,t,at,emb in q('SELECT field,target,at,embedded FROM m.flow WHERE bid=? AND owner=? LIMIT 81',(bid,owner)):
                result.append(local(bid,owner,t,at,field,emb,(s,o)))
            return result

        @lru_cache(256)
        def layers(bid,owner,s,o):
            layers=[]
            seen=set()
            claimed=set()
            while len(layers)<12 and (bid,owner) not in seen:
                seen.add((bid,owner))
                rows=material_fields(bid,owner,s,o)
                params={k for k, in q('SELECT name FROM m.atom WHERE bid=? AND owner=?',(bid,owner)) if '.' not in k}
                item=dict(sid=s,ordinal=o,owner=owner,fields=rows[:80],moreFields=len(rows)>80,
                          repeatedNames=sorted(params & claimed),newNames=sorted(params-claimed))
                claimed.update(params)
                layers.append(item)
                edge=next((r for r in rows if r['field']=='baseMaterial' or r['field'].startswith('externalMaterials[')),None)
                if edge is None:
                    break
                if 'embeddedChunk' in edge:
                    owner=edge['embeddedChunk']
                else:
                    copies=q('SELECT bid,sid,ordinal,root FROM m.file INDEXED BY byKey WHERE catalog=? AND k=? ORDER BY sid,ordinal',
                             (cat,edge['target'])).fetchall()
                    item['parentProviders']=len(copies)
                    if not copies or len({r[0] for r in copies})!=1 or copies[0][3]!='CMaterialInstance':
                        break
                    bid,s,o,_=copies[0]
                    owner=0
                if (bid,owner) in seen:
                    item['cycle']=True
                    break
                if len(layers)==12:
                    item['depthLimit']=True
            return layers

        def query(sql,params,tests=()):
            args=list(params)
            for field,value in tests:
                if value is not None and value!='':
                    sql+=' AND '+field+'=?'
                    args.append(value)
            return [dict(row) for row in q(sql+' ORDER BY '+order+' LIMIT ? OFFSET ?',(*args,LIMIT+1,offset))]

        src=(('a.sid',sid),('a.ordinal',ordinal),('a.chunk',chunk))
        order='a.rowid'
        rows=[]
        available=set()
        for file,alias,groups in [
            ('equipment','e',('equipment','loot')),
            ('contexts','x',('parts','attachments','overrides','users','components','skinning')),
            ('skinning','s',('users','components','skinning')),
            ('render','v',('users','components','skinning','materials','fields','sources','sectors')),
            ('geometry','g',('passes','bones'))]:
            if group in groups and (group in ('parts','passes','bones','equipment','loot') or (base/(file+'.sqlite')).is_file()):
                attach(db,base,file,alias,cat,snapshot,generation)
                available.add(alias)
        if group in texture.GROUPS:
            attach(db,base,'visibility','u',cat,snapshot,generation)
            attach(db,base,'precedence','z',cat,snapshot,generation)
            rows=texture.changes(db,page,LIMIT,label)
        elif group in ('parts','bones','passes'):
            rows=extra_rows(db,page,LIMIT)
        elif group in ('equipment','loot'):
            param=group=='equipment'
            definitions=(base/'selection-equipment.sqlite').is_file()
            if definitions:
                attach(db,base,'selection-equipment','e2',cat,snapshot,generation)
            origin='SELECT a.k,a.sid,a.ordinal,a.chunk,a.buffer,a.appearance,'
            if param:
                col='b.paramName'
                sql=origin+"""c.pid,c.obj,c.name,c.params,c.at,b.idx,b.slotID,b.slotAt,b.paramName,b.paramAt,b.slotMatches,b.candidate
                       FROM e.origin a CROSS JOIN e.component c ON c.pid=a.pid
                       LEFT JOIN e.param b ON b.pid=c.pid AND b.obj=c.obj
                       WHERE c.kind='gameAttachmentSlots' AND a.cat=? AND a.k=?"""
                order='a.sid,a.ordinal,a.chunk,c.obj,b.idx'
            else:
                col='b.path'
                sql=origin+'b.* FROM e.origin a CROSS JOIN e.loot b ON b.pid=a.pid WHERE a.cat=? AND a.k=?'
                order='a.sid,a.ordinal,a.chunk,b.obj,b.at'
            rows=query(sql,(cat,key),(*src,(col,name)))
            for r in rows:
                if definitions:
                    value=r['slotID'] if param else r['value'] if r['kind']=='TweakDBID' else None
                    r['definitions']=[]
                    if value and value.isdecimal() and int(value)<2**63:
                        for hit in q("""SELECT s.edition,s.file,d.kind,d.name,d.at,t.entitySlotName,t.hits
                             FROM e2.source s CROSS JOIN e2.definition d ON d.s=s.s AND d.k=?
                             LEFT JOIN e2.slotCheck t ON t.s=s.s AND t.k=d.k AND t.pid=? AND t.obj=? AND t.sid=?
                               AND t.ordinal=? AND t.at=?
                             WHERE s.cat=? ORDER BY s.edition""",
                             (int(value),r['pid'],r['obj'],r['sid'],r['ordinal'],r.get('slotAt'),cat)):
                            rec=dict(hit)
                            rec['hits']=json.loads(rec['hits'] or '[]')
                            r['definitions'].append(rec)
                if param:
                    r['label']=r['paramName'] or ('Empty attachment component' if not r['params'] else 'Unnamed parameter')
                    r['spellings']=[dict(v) for v in q('SELECT name,source FROM e.spelling WHERE cat=? AND slotID=? ORDER BY name,source',(cat,r['slotID']))]
                else:
                    r['label']=r['path']
        elif group in ('users','components','skinning'):
            col={'users':'mesh','components':'k','skinning':'rig'}[group]
            idx={'users':'meshes','components':'components','skinning':'byRig'}[group]
            f='a.lookName' if group=='users' else 'a.variant'
            rows=query('SELECT a.rowid AS routeId,a.* FROM route a INDEXED BY '+idx+' WHERE a.catalog=? AND a.'+col+'=?',(cat,key),(*src,(f,name)))
            for r in rows:
                r['label']=r['component'] or 'Unnamed component'
                r['meshName']=label(r['mesh'])
                r['rigName']=label(r['rig'])
                where=q('SELECT k,sid,ordinal,chunk,buffer FROM package INDEXED BY pk WHERE catalog=? AND pid=? ORDER BY sid,ordinal',
                        (cat,r['pid'])).fetchall()
                r['packageSources']=[dict(v) for v in where]
                component=q('SELECT kind,ident,meshAt,appearance,appearanceAt,mask,maskAt,enabled FROM c.component WHERE pid=? AND obj=?',
                            (r['pid'],r['obj'])).fetchone()
                r['compiled']=dict(component)
                r['bindings']=[dict(v) for v in q('SELECT field,bind,slot,at FROM c.binding WHERE pid=? AND owner=?',(r['pid'],r['obj']))]
                if r.get('example'):
                    r['example']=json.loads(r['example'])
                if r['look'] is not None:
                    parts=q('SELECT seq,name,state FROM m.part WHERE bid=? AND look=? ORDER BY seq LIMIT 17',(r['meshBid'],r['look'])).fetchall()
                    r['slots']=[dict(v,maskBit=mask_state(r['mask'],v['seq'])) for v in parts[:16]]
                    r['moreSlots']=len(parts)>16
        elif group=='choices':
            rows=query('SELECT a.* FROM selection a INDEXED BY fromTemplate WHERE a.catalog=? AND a.k=?',(cat,key),
                       (('a.sid',sid),('a.ordinal',ordinal),('a.name',name)))
            for r in rows:
                r.update(label=r['name'] or 'Unnamed choice',targetName=label(r['target']))
        elif group=='overrides':
            rows=query('SELECT a.* FROM partOverride a INDEXED BY overrideKey WHERE a.catalog=? AND a.k=?',(cat,key),(*src,('a.variant',name)))
            for r in rows:
                r.update(label=r['component'] or 'Unnamed override',partName=label(r['part']))
        elif group=='attachments':
            order='a.sid,a.ordinal,a.chunk,b.rowid'
            rows=query("""SELECT a.k,a.sid,a.ordinal,a.chunk,a.appearance,b.* FROM package a INDEXED BY filekey
                      CROSS JOIN socket b INDEXED BY sockets ON b.pid=a.pid AND b.catalog=a.catalog
                      WHERE a.catalog=? AND a.k=?""",(cat,key),(*src,('a.appearance',name)))
            for r in rows:
                r['label']=r['slot'] or 'Unnamed slot'
        elif group=='materials':
            order='f.sid,f.ordinal,l.mesh,l.obj,p.seq'
            rows=query("""SELECT f.k,f.sid,f.ordinal,f.bid,l.obj AS chunk,l.mesh AS meshObj,l.name AS lookName,
                       p.seq,p.name,p.state,p.at,p.entry,t.kind,t.slot,t.owner,t.offset FROM m.file f INDEXED BY byKey
                       CROSS JOIN m.look l INDEXED BY by_look ON l.bid=f.bid
                       CROSS JOIN m.part p INDEXED BY by_part ON p.bid=l.bid AND p.look=l.obj
                       LEFT JOIN m.material t INDEXED BY by_material ON t.bid=l.bid AND t.mesh=l.mesh AND t.entry=p.entry
                       WHERE f.catalog=? AND f.k=?""",(cat,key),(('f.sid',sid),('f.ordinal',ordinal),('l.obj',chunk),('l.name',name)))
            for r in rows:
                r['label']=r['name'] or 'Empty material slot'
                if r['owner'] is not None:
                    r['layers']=layers(r['bid'],r['owner'],r['sid'],r['ordinal'])
        elif group in ('sources','fields'):
            order='a.rowid,f.sid,f.ordinal' if group=='sources' else 'f.sid,f.ordinal,a.rowid'
            sql=('m.flow a INDEXED BY target CROSS JOIN m.file f INDEXED BY physical ON f.bid=a.bid WHERE f.catalog=? AND a.target=?'
                 if group=='sources' else 'm.file f INDEXED BY byKey CROSS JOIN m.flow a INDEXED BY by_flow ON a.bid=f.bid WHERE f.catalog=? AND f.k=?')
            rows=query('SELECT f.sid,f.ordinal,f.k,f.root,a.* FROM '+sql,(cat,key),
                        (('f.sid',sid),('f.ordinal',ordinal),('a.owner',chunk),('a.field',name)))
            for r in rows:
                r['label']=r['field']
                r.update(sourceName=label(r['k']))
                r.update(local(r['bid'],r['owner'],r.pop('target'),r['at'],r['field'],r.pop('embedded'),(r['sid'],r['ordinal'])))
                r['materials']=[dict(v) for v in q("""SELECT t.name,t.mesh,l.name AS lookName,l.obj AS look,p.seq
                    FROM m.material t INDEXED BY by_material
                    CROSS JOIN m.part p INDEXED BY fromLook ON p.bid=t.bid AND p.entry=t.entry
                    JOIN m.look l INDEXED BY by_look ON l.bid=t.bid AND l.mesh=t.mesh AND l.obj=p.look
                    WHERE t.bid=? AND t.owner=? ORDER BY l.obj,p.seq LIMIT 17""",(r['bid'],r['owner']))]
                r['moreSlots']=len(r['materials'])>16
                r['materials']=r['materials'][:16]
        elif group=='sectors':
            attach(db,base,'sector-looks','w',cat,snapshot,generation)
            order='a.sid,a.ordinal,a.chunk,a.at'
            rows=query('SELECT a.* FROM w.refs a INDEXED BY by_mesh WHERE a.catalog=? AND a.mesh=?',(cat,key))
            for r in rows:
                r['label']=label(r['k'])
        elif group=='cooked':
            result=tail_users(home,cat,snapshot,key,offset=offset,limit=LIMIT+1)
            if result is None:
                raise ValueError('No matching cooked sector index')
            rows=result['matches']
            for r in rows:
                r['label']=label(r['k'])
        if group=='sectors' and (base/'world-visible.sqlite').is_file():
            attach(db,base,'world-visible','y',cat,snapshot,generation)
            for item in rows:
                r=q("SELECT props FROM y.node WHERE cat=? AND sid=? AND ordinal=? AND chunk=?",
                    (cat,item['sid'],item['ordinal'],item['chunk'])).fetchone()
                if not r:
                    raise ValueError('Missing owner visibility evidence')
                item['worldVisibility']=[dict(field=f,type=t,value=v,at=a) for f,t,v,a in unpack(r[0])] if r[0] else []
        if group in ('users','components','skinning') and (base/'visibility.sqlite').is_file():
            attach(db,base,'visibility','u',cat,snapshot,generation)
            for item in rows:
                r=q("""SELECT state,n,positive,negative,unspecified,scene,shadow,exposed FROM u.link
                     WHERE cat=? AND rid=? AND pid=? AND obj=? AND mask IS ? AND selection=?""",
                     (cat,item['routeId'],item['pid'],item['obj'],item['mask'],item['selection'])).fetchone()
                if not r:
                    raise ValueError('Stale component visibility evidence')
                item['visibility']=dict(r)
        if group in ('users','components','skinning') and (base/'selection-rigs.sqlite').is_file():
            attach(db,base,'selection-rigs','r2',cat,snapshot,generation)
            for item in rows:
                r=q("""SELECT status,reason,coverage,hosts,possibly FROM r2.route
                    WHERE cat=? AND rid=? AND pid=? AND obj=? AND sid=? AND ordinal=? AND chunk=? AND mesh IS ?""",
                    (cat,item['routeId'],item['pid'],item['obj'],item['sid'],item['ordinal'],item['chunk'],item['mesh'])).fetchone()
                if not r:
                    raise ValueError('Stale skeleton host evidence')
                item['skeletonHosts']=dict(r)
        page.update(nextOffset=offset+LIMIT if len(rows)>LIMIT else None,rows=rows[:LIMIT])
        for row in page['rows']:
            if row.get('k'):
                row['sourceName']=label(row['k'])
        augment(db,page,label,available)
        return dict(page,report=page_text(page))
