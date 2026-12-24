"""Join optional Phase 3 evidence to read-only impact pages under the active build pins."""
from functools import lru_cache
import json,re,zlib


def unpack(blob):
    return json.loads(zlib.decompress(blob))


def passes(rows):
    groups={}
    for path,value,at in rows:
        hit=re.fullmatch(r'techniques\[(\d+)\]\.passes\[(\d+)\]\.(.*)',path)
        if hit:
            tech,idx,field=hit.groups()
            p=groups.setdefault((tech,idx),dict(technique=int(tech),index=int(idx),values={},offsets={}))
            p['values'][field]=value
            p['offsets'][field]=at
    for p in groups.values():
        yield dict(p,label=p['values'].get('stagePassNameRegular') or 'Unspecified stage')


def bones(data):
    for i,(name,parent) in enumerate(zip(data['names'],data['parents'],strict=True)):
        yield dict(label=name,boneIndex=i,parentIndex=parent,parentName=data['names'][parent] if parent>=0 else None,
                   transform=data['transforms'][i],model=data['model'].get(str(i),{}),retargets=data['retarget'])


def extra_rows(db,page,limit):
    cat,key,name=page['catalog'],page['key'],page['filter']
    args=[cat,key]
    clauses=['f.catalog=?','f.k=?']
    if page['sid'] is not None:
        clauses+=['f.sid=?','f.ordinal=?']
        args.extend((page['sid'],page['ordinal']))
    parts=page['group']=='parts'
    if page['chunk'] is not None:
        clauses.append(('f.chunk' if parts else 'g.obj')+'=?')
        args.append(page['chunk'])
    if parts:
        clauses[0]='f.cat=?'
        if name:
            clauses.append('f.part=?')
            args.append(name)
        rows=[]
        for item in db.execute('SELECT * FROM x.part f WHERE '+' AND '.join(clauses)+
                               ' ORDER BY f.sid,f.ordinal,f.chunk,f.at LIMIT ? OFFSET ?',(*args,limit+1,page['offset'])):
            r=dict(item)
            r.update(label=r['part'],**unpack(r.pop('detail')))
            rows.append(r)
        return rows
    kind='animRig' if page['group']=='bones' else 'CMaterialTemplate'
    sql="""SELECT f.k,f.sid,f.ordinal,g.obj,g.data FROM m.file f INDEXED BY byKey
           CROSS JOIN g.objects g ON g.bid=f.bid WHERE """+' AND '.join(clauses)+' AND g.kind=? ORDER BY f.sid,f.ordinal,g.obj'
    skip=page['offset']
    rows=[]
    for k,s,o,ch,blob in db.execute(sql,(*args,kind)):
        for item in (bones if kind=='animRig' else passes)(unpack(blob)):
            if name and item['label']!=name:
                continue
            if skip:
                skip-=1
                continue
            rows.append(dict(k=k,sid=s,ordinal=o,chunk=ch,**item))
            if len(rows)>limit:
                return rows
    return rows


def augment(db,page,label,available):
    q=db.execute
    cat=page['catalog']
    group=page['group']

    @lru_cache(128)
    def source(pid):
        rows=q('SELECT k,sid,ordinal,chunk FROM package INDEXED BY pk WHERE catalog=? AND pid=? ORDER BY sid,ordinal,chunk',(cat,pid)).fetchall()
        if rows:
            return dict(rows[0],name=label(rows[0]['k']),copies=len(rows))

    @lru_cache(128)
    def conflict(key):
        rec=q('SELECT data FROM v.parents WHERE cat=? AND k=?',(cat,key)).fetchone()
        if rec:
            data=unpack(rec[0])
            for p in data['providers']:
                for f in ('values','offsets'):
                    p[f]={n:p[f].get(n) for n in data['differences']}
            return data

    @lru_cache(128)
    def layout(bid,obj,look):
        rec=q('SELECT * FROM v.layout WHERE bid=? AND obj=?',(bid,obj)).fetchone()
        if not rec:
            return None,[]
        item=dict(rec)
        flags=unpack(item.pop('info'))
        if look is not None:
            seq=[r[0] for r in q('SELECT seq FROM m.part WHERE bid=? AND look=? ORDER BY seq',(bid,look))]
            item['ordinalMatch']=seq==list(range(len(flags)))
        return item,flags

    for r in page['rows']:
        if group=='parts':
            r.update(label=label(r['part']),partSource=source(r['pid']))
        elif group=='attachments' and 'x' in available:
            row=q("""SELECT state,bone,answers FROM x.slot WHERE cat=? AND pid=? AND obj=? AND at IS ?
                     AND bind IS ? AND slot IS ? AND prior=?""",
                  (cat,r['pid'],r['obj'],r['at'],r['bind'],r['slot'],r['status'])).fetchone()
            if row is None:
                raise ValueError('Attachment evidence requires a rebuild')
            state,bone,data=row
            answers=unpack(data)
            for item in answers[:8]:
                for slot in item['rows']:
                    slot['source']=source(slot['package'])
            r.update(hostEvidence=dict(state=state,bone=bone,contexts=len(answers),examples=answers[:8]))
        elif group=='overrides' and 'x' in available:
            row=q("""SELECT state,detail FROM x.overrides WHERE cat=? AND sid=? AND ordinal=? AND chunk=? AND at IS ?
                     AND part IS ? AND name IS ?""",(cat,r['sid'],r['ordinal'],r['chunk'],r['at'],r['part'],r['component'])).fetchone()
            if row is None:
                raise ValueError('Override evidence requires a rebuild')
            rec=unpack(row[1])
            rec.update(state=row[0],partSource=source(rec['partPackage']))
            r['identityEvidence']=rec
        elif group in ('components','skinning','users'):
            if 's' in available:
                row=q("""SELECT bind,state,bones,active,directGap,linkedGap,declaredGap,contexts,evidence FROM s.skin
                         WHERE rid=? AND cat=? AND pid IS ? AND obj IS ? AND bid IS ? AND meshObj IS ? AND prior IS ?""",
                      (r['routeId'],cat,r['pid'],r['obj'],r['meshBid'],r['meshObj'],r['boneStatus'])).fetchone()
                if row is None:
                    raise ValueError('Skin evidence requires a rebuild')
                rec=dict(row)
                rec.update(unpack(rec.pop('evidence')))
                rec['providerNames']=[label(k) for k in rec['providers']]
                if 'x' in available:
                    v=q('SELECT variants FROM x.scope WHERE cat=? AND pid=? AND bind=?',(cat,r['pid'],rec['bind'])).fetchone()
                    rec['hostExamples']=unpack(v[0])[:3] if v else []
                r['skinEvidence']=rec
            if 'v' in available:
                r['renderLayout']=layout(r['meshBid'],r['meshObj'],r['look'])[0]
        elif group=='sectors' and 'v' in available and r['lookState']=='omitted':
            if r['embedded'] is None:
                lookup=q('SELECT state FROM v.omitted WHERE cat=? AND k=?',(cat,r['mesh'])).fetchone()
            else:
                lookup=q("""SELECT l.state FROM m.file f INDEXED BY byKey JOIN v.layout l ON f.bid=l.bid
                        WHERE f.catalog=? AND f.k=? AND f.sid=? AND f.ordinal=? AND l.obj=?""",
                         (cat,r['k'],r['sid'],r['ordinal'],r['embedded'])).fetchone()
            r['lookOptions']=lookup[0] if lookup else 'no mesh'
        if group in ('fields','materials','sources') and 'v' in available:
            if group=='materials':
                item,flags=layout(r['bid'],r['meshObj'],r['chunk'])
                r['renderLayout']=item
                if item and item['ordinalMatch']:
                    r['renderMask'],r['lodMask']=flags[r['seq']]
                targets=[f['target'] for l in r.get('layers',[]) for f in l['fields'] if f.get('target')]
            else:
                targets=[r.get('target'),r.get('k')]
            r['parentDifferences']=[conflict(k) for k in dict.fromkeys(targets) if k and conflict(k)]
