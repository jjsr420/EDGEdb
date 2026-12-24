"""Independent readback and typed extensions to the published first-block layout."""
from pathlib import Path
from collections import Counter,defaultdict
from contextlib import closing
from hashlib import sha256
import json, math, sqlite3, struct, sys, zlib
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly,exclusive
from edgedb.structures import Objects,frame
from tools.index_packages import ROOTS,DEST
from tools.impact_components import require
from tools.selection_equipment import compact

REPORT=ROOT/'planning/repair-structures.json'
STAGE=DEST/'repair-structures-ranges.sqlite'
PINS=DEST/'current.json'


def inventory():
    pins=json.loads(PINS.read_text('utf8'))
    folder=DEST/pins['generation']
    stage=DEST/(uuid4().hex+'.structures.stage.sqlite')
    with closing(open_readonly(folder/'index.sqlite')) as idx,closing(sqlite3.connect(stage))as db:
        db.executescript("""
            CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT);
            CREATE TABLE layout(sha TEXT PRIMARY KEY,root TEXT,opaque INT,bytes INT);
            CREATE TABLE span(sha TEXT,chunk INT,owner TEXT,path TEXT,kind TEXT,at INT,size INT,digest TEXT);
        """)
        db.execute('INSERT INTO metadata VALUES(?,?)',('generation',folder.name))
        currentShard=None
        stream=None
        for n,(digest,root,opaque,total,shard,start,length) in enumerate(idx.execute("""SELECT sha,root,opaque,unknownBytes,
               shard,meta,length FROM records WHERE unknownBytes>0 OR opaque>0 ORDER BY shard,meta""")):
            if shard!=currentShard:
                if currentShard is not None:stream.close()
                currentShard=shard
                stream=(folder/(str(shard)+'.bin')).open('rb')
            def block(pos,size,stream=stream):
                stream.seek(pos)
                return json.loads(zlib.decompress(stream.read(size)))
            spans=[]
            pages={}
            for i,o in enumerate(block(start,length)[0]):
                if o[11]:
                    spans.append((digest,i,o[0],'','$tail',o[12],o[4]+o[5]-o[12],o[11]))
                if o[15]:
                    groups=[(p,size,None) for _,_,p,size in o[16]] if len(o)>16 and o[16] else [o[8:11]]
                    for p,size,offset in groups:
                        if p not in pages:pages[p]=block(p,size)
                        for name,t,at,width,mode,value,_ in (pages[p] if offset is None else pages[p][offset]):
                            if mode=='opaque':
                                spans.append((digest,i,o[0],name,t,at,width,value[7:]))
            require(sum(t[6]for t in spans)==total and sum(t[4]!='$tail' for t in spans)==opaque,'Range accounting drift')
            db.execute('INSERT INTO layout VALUES(?,?,?,?)',(digest,root,opaque,total))
            db.executemany('INSERT INTO span VALUES(?,?,?,?,?,?,?,?)',spans)
            if n%10000==0:
                db.commit()
                print(n,root,flush=True)
        if stream is not None:stream.close()
        db.execute('CREATE INDEX bysha ON span(sha,at)')
        db.execute('CREATE INDEX bytype ON span(kind,owner)')
        db.commit()
    stage.replace(STAGE)


if __name__=='__main__' and '--inventory' in sys.argv:
    inventory()
    sys.exit()


CACHED=DEST/'repair-structures-values.sqlite'
KONPEKI='depot:9803108648990846434'
SPECIAL=('worldStreamingSector','gameSmartObjectsCompiledResource')


def strings(data):
    base,length=struct.unpack_from('<II',data,40)
    at,n=struct.unpack_from('<II',data,52)
    names=[]
    for i in range(n):
        p=base+struct.unpack_from('<I',data,at+8*i)[0]
        require(base<=p<base+length,'Invalid name reference')
        q=data.index(b'\0',p,base+length)
        names.append(data[p:q].decode('utf8'))
    return names


def capture():
    from tools.index_packages import first_block,verified,stamp
    pins=json.loads(PINS.read_text('utf8'))
    folder=DEST/pins['generation']
    stage=DEST/(uuid4().hex+'.strvalues.stage.sqlite')
    with closing(open_readonly(STAGE)) as db,closing(sqlite3.connect(stage))as out,closing(open_readonly(folder/'index.sqlite')):
        require(dict(db.execute('SELECT * FROM metadata'))['generation']==folder.name,'Range generation changed')
        out.executescript("""
          CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT);
          CREATE TABLE source(cat TEXT,sid INT,ordinal INT,k TEXT,sha TEXT,imports INT,root TEXT,
                      PRIMARY KEY(cat,sid,ordinal)) WITHOUT ROWID;
          CREATE INDEX bysha ON source(sha);
          CREATE TABLE payload(sha TEXT PRIMARY KEY,body BLOB,names BLOB) WITHOUT ROWID;
          CREATE TABLE control(cat TEXT PRIMARY KEY,sha TEXT,data BLOB);
        """)
        out.execute('INSERT INTO metadata VALUES(?,?)',('generation',folder.name))
        layouts=dict(db.execute('SELECT sha,root FROM layout'))
        needed={sha for sha,t in layouts.items() if t not in SPECIAL}
        done=set()
        for cat,root in ROOTS.items():
            jobs=defaultdict(list)
            with closing(open_readonly(current(HOME,cat)))as stock:
                snap=pins['catalogs'][cat]['snapshot']
                require(current(HOME,cat).stem==cat+'-'+snap,'Stale stock')
                out.execute('INSERT INTO metadata VALUES(?,?)',(cat,snap))
                for sid,ordinal,key,digest,count in stock.execute("SELECT sid,ordinal,k,sha,imports FROM inspections WHERE status='decoded'"):
                    if digest in layouts:
                        out.execute('INSERT INTO source VALUES(?,?,?,?,?,?,?)',(cat,sid,ordinal,key,digest,count,layouts[digest]))
                    if (digest in needed and digest not in done) or key==KONPEKI:
                        jobs[sid].append((ordinal,digest,key))
                        done.add(digest)
                for sid,tasks in sorted(jobs.items()):
                    src=stock.execute('SELECT * FROM sources WHERE id=?',(sid,)).fetchone()
                    path=root/'archive/pc'/src['name']
                    require(path.resolve().is_relative_to((root/'archive/pc').resolve()),'Stock path bounds')
                    arc=verified(path,src['header'],src['idx'],src['total'],tuple(json.loads(src['stamp'])))
                    with path.open('rb') as f:
                        for ordinal,digest,key in sorted(tasks):
                            row=stock.execute('SELECT * FROM providers WHERE k=? AND sid=? AND ordinal=?',(key,sid,ordinal)).fetchone()
                            data=first_block(f,arc,row)
                            require(sha256(data).hexdigest()==digest,'Stock source changed')
                            if key==KONPEKI:
                                out.execute('INSERT INTO control VALUES(?,?,?)',(cat,digest,data))
                                continue
                            parts=[]
                            table=False
                            for offset,count,expected,kind,owner in db.execute('SELECT at,size,digest,kind,owner FROM span WHERE sha=? ORDER BY at',(digest,)):
                                part=data[offset:offset+count]
                                require(len(part)==count and sha256(part).hexdigest()==expected,'Raw range differs')
                                parts.append(part)
                                table|=kind.startswith('array:') or owner in ('scnAnimName','physicsMaterialLibraryResource','gameDeviceResourceData')
                            names=strings(data) if table else []
                            out.execute('INSERT INTO payload VALUES(?,?,?)',(digest,zlib.compress(b''.join(parts),1),zlib.compress(compact(names).encode(),1)))
                    require(stamp(path)==json.loads(src['stamp']),'Source changed during readback')
                    out.commit()
                    print(cat,sid,len(tasks),len(done),len(needed),flush=True)
        require(needed.issubset(done),'Some stock layouts missing')
    stage.replace(CACHED)


if __name__=='__main__' and '--capture' in sys.argv:
    capture()
    sys.exit()



from edgedb.repair_structures import DB,VERSION,search,inspect

class Read:
    """A cursor is confined to one earlier opaque range."""
    def __init__(self,data,at=0):
        self.data=data
        self.base=at
        self.pos=0

    def get(self,fmt):
        values=struct.unpack_from('<'+fmt,self.data,self.pos)
        self.pos+=struct.calcsize('<'+fmt)
        return values[0] if len(values)==1 else values

    def take(self,n):
        require(0<=n<=len(self.data)-self.pos,'Out of bounds')
        start=self.pos
        self.pos+=n
        return self.data[start:self.pos]

    def vlq(self,signed=False):
        word=self.get('B')
        require(signed or word<128,'Negative count')
        neg=word&128
        more=word&64
        n=word&63
        shift=6
        while more:
            require(shift<32,'Oversized count')
            word=self.get('B')
            n|=(word&127)<<shift
            shift+=7
            more=word&128
        require(n<=len(self.data),'Count exceeds range')
        return -n if neg else n

    def string(self):
        n=self.vlq(True)
        return self.take(-n).decode('utf8') if n<0 else self.take(2*n).decode('utf-16le')

    def pos_at(self):
        return self.pos+self.base

    def finish(self):
        require(self.pos==len(self.data),'Trailing bytes')


def finite(values):
    require(all(math.isfinite(x) for x in values),'Nonfinite float')
    return values


def physics(r,names,kind):
    count=r.get('I')
    require(count<=len(r.data)//3,'Invalid physics row count')
    geometry=kind=='array:physicsGeometryKey'
    allowed={'pe':'Uint8','ta':'[12]Uint8'} if geometry else {'entrySize':'Uint32','entryOffset':'Uint32'}
    for i in range(count):
        at=r.pos_at()
        require(r.get('B')==0,'Unexpected row marker')
        values={}
        fields={}
        while True:
            token=r.get('H')
            if not token:break
            prop=names[token]
            t=names[r.get('H')]
            require(prop not in values and allowed.get(prop)==t,'Unexpected physics property')
            size=r.get('I')-4
            fields[prop]=r.pos_at()
            start=r.pos
            if t=='[12]Uint8':
                require(r.get('I')==12,'Unexpected physics key size')
                values[prop]=r.take(12).hex()
            elif t=='Uint8':values[prop]=r.get('B')
            else:values[prop]=r.get('I')
            require(r.pos-start==size,'Wrong property length')
        yield dict(index=i,at=at,fields=fields,**values)


def curve(r,kind):
    t=kind.partition(':')[2]
    n={'Float':2,'HDRColor':5,'Vector2':3,'Vector3':4,'Vector4':5}[t]
    if kind.startswith('['):
        size=int(kind[1:kind.index(']')])
        require(r.get('I')==size,'Curve array count')
    else:size=1
    for j in range(size):
        at=r.pos_at()
        count=r.get('I')
        require(count<=len(r.data)//(4*n),'Invalid key count')
        keys=[finite(r.get(str(n)+'f'))for _ in range(count)]
        interpolation,link=r.get('BB')
        yield dict(index=j,at=at,interpolation=interpolation,link=link,keys=keys)


def multi(r):
    count,interp,link,alignment,n=r.get('IBBIi')
    require(0<count<=256 and alignment==4 and n==len(r.data)-14,'Unsupported multi-channel header')
    # The channel table is an observed layout. Require every byte after the table
    # to be covered by one array and retain the interpolation and alignment flags.
    rows=[r.get('III') for _ in range(count)]
    arrays=sorted((offset,length) for length,x,y in rows for offset in (x,y))
    cursor=12*count
    for offset,length in arrays:
        require(offset==cursor and cursor+length*4<=n,'Noncontiguous channel table')
        cursor+=length*4
    require(cursor==n,'Unmatched channel bytes')
    data=r.data[14:]
    r.take(n-count*12)
    for i,(length,x,y) in enumerate(rows):
        values=lambda p,length=length:finite(struct.unpack_from('<'+str(length)+'f',data,p))
        yield dict(index=i,at=r.base+14+i*12,interpolation=interp,link=link,alignment=alignment,
                   firstAt=r.base+14+x,secondAt=r.base+14+y,first=values(x),second=values(y),inferred=True)


def parse(r,kind,owner,names,mode=None,buffers=0):
    if 'curveData:' in kind:
        yield from curve(r,kind)
    elif kind=='multiChannelCurve:Float':
        yield from multi(r)
    elif kind=='LocalizationString':
        yield dict(unk1=str(r.get('Q')),value=r.string())
    elif kind.startswith('array:physics'):
        yield from physics(r,names,kind)
    elif kind!='$tail':
        raise ValueError('Unknown field '+kind)
    elif owner=='scnAnimName':
        vals=[r.get('H')for _ in range(len(r.data)//2)]
        if mode in ('reference','container'):
            yield dict(mode=mode,indices=vals)
        else:
            yield dict(mode=mode,names=[names[i] for i in vals])
    elif owner=='C2dArray':
        headers=[r.string() for _ in range(r.vlq())]
        yield dict(headers=headers)
        for i in range(r.vlq()):
            yield dict(index=i,at=r.pos_at(),cells=[r.string()for _ in range(r.vlq())])
    elif owner=='gameLootResourceData':
        n=r.vlq()
        require(n<=len(r.data)//8,'Invalid loot count')
        ids=[(r.pos_at(),str(r.get('Q')))for _ in range(n)]
        for i,(at,h) in enumerate(ids):
            yield dict(index=i,hashAt=at,at=r.pos_at(),nodeRefHash=h,
                       tweakDBIDs=[str(r.get('Q'))for _ in range(r.get('B')+1)])
    elif owner=='gameDeviceResourceData':
        size,n=r.get('ii')
        require(size==len(r.data) and 0<=n<=size//24,'Invalid device table size')
        for i in range(n):
            at=r.pos_at()
            key,name=r.get('QH')
            children,parents=r.vlq(),r.vlq()
            yield dict(index=i,at=at,hash=str(key),className=names[name],
                       children=[str(r.get('Q'))for _ in range(children)],
                       parents=[str(r.get('Q'))for _ in range(parents)],position=finite(r.get('fff')))
    elif owner=='worldTrafficPersistentLaneConnectionsResource':
        count=r.get('I')
        require(count<=65536,'Invalid lane count')
        seen=set()
        for _ in range(count):
            at=r.pos_at()
            lane=r.get('H')
            require(lane<count and lane not in seen,'Lane index bounds')
            seen.add(lane)
            links=[]
            for _ in range(r.vlq()):
                p=r.pos_at()
                k,prob,sharp,exit_,entry=r.get('HBBff')
                require(k<count and sharp<=1,'Lane link bounds')
                finite([exit_,entry])
                links.append(dict(at=p,lane=k,probabilityCompressed=prob,sharpAngle=bool(sharp),
                                  exitPosition=exit_,entryPosition=entry))
            incoming=[r.get('H')for _ in range(r.vlq())]
            require(all(k<count for k in incoming),'Invalid in-lane')
            yield dict(at=at,index=lane,outgoing=links,incoming=incoming)
    elif owner=='worldTrafficPersistentLanePolygonResource':
        from tools.traffic_geometry import polygons
        for i,data in polygons(r.data,[0,0,0,0,0,len(r.data),len(r.data)]):
            yield dict(index=i,at=r.base+data['geometryOffset'],vertices=len(data['line']),points=data['pointCount'])
        r.pos=len(r.data)
    elif owner=='physicsMaterialLibraryResource':
        n=r.vlq()
        labels=[names[r.get('H')]for _ in range(n)]
        for i,v in enumerate(labels):
            yield dict(index=i,name=v,at=r.pos_at(),storedHandle=r.get('I'))
    elif owner=='CPhysicsDecorationResource':
        unknown,buf=r.get('iI')
        require(buf==0 or 0x80000000<=buf<=0x80000000+buffers,'Unknown decoration buffer')
        slot=buf & 0x7fffffff
        yield dict(unk1=unknown,raw=buf,buffer=slot-1 if slot else None)
    else:
        raise ValueError('No decoder for '+owner)
    r.finish()



DDL="""
CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT);
CREATE TABLE host(cat TEXT,key TEXT,sid INT,ordinal INT,name TEXT,sha TEXT,PRIMARY KEY(cat,sid,ordinal)) WITHOUT ROWID;
CREATE INDEX bykey ON host(cat,key);
CREATE TABLE summary(sha TEXT PRIMARY KEY,root TEXT,state TEXT,n INT,bytes INT,typed INT,payload INT,stats TEXT) WITHOUT ROWID;
CREATE TABLE page(sha TEXT,first INT,stop INT,body BLOB,PRIMARY KEY(sha,first)) WITHOUT ROWID;
"""

BUFFERS={'worldTrafficPersistentSpatialResource','meshMeshParamSpeedTreeWind','worldTrafficPersistentResource',
         'gameLocationResource','worldStreamingWorld','worldTrafficLanesSpotsResource'}


def summarize(out,sha,root,state,n,total,counts):
    require(counts.get('typed',0)+counts.get('inferred',0)+counts.get('opaqueBytes',0)==total,'Reconciliation')
    out.execute('INSERT INTO summary VALUES(?,?,?,?,?,?,?,?)',
                (sha,root,state,n,total,counts.get('typed',0),counts.get('opaqueBytes',0),compact(counts)))


def add_value(out,ranges,idx,folder,sha,root,total,body,table):
    entry=Read(zlib.decompress(body))
    names=json.loads(zlib.decompress(table))
    obj=None
    pages=[]
    count=0
    stats=Counter()
    grouped=defaultdict(Counter)
    def flush():
        if pages:
            out.execute('INSERT INTO page VALUES(?,?,?,?)',(sha,count-len(pages),count,zlib.compress(compact(pages).encode(),1)))
            pages.clear()
    for row in ranges.execute('SELECT * FROM span WHERE sha=? ORDER BY at',(sha,)):
        owner,kind,chunk,at,width=row['owner'],row['kind'],row['chunk'],row['at'],row['size']
        label=owner if kind=='$tail' else kind
        data=entry.take(width)
        require(sha256(data).hexdigest()==row['digest'],'Value changed')
        if kind=='$tail' and owner in BUFFERS:
            values=[dict(buffer=True,digest=row['digest'])]
            mode='opaqueBytes'
        else:
            kind_field=None
            if owner=='CPhysicsDecorationResource' and obj is None:
                obj=Objects(folder,idx,dict(sha=sha))
            if owner=='scnAnimName':
                if not obj:obj=Objects(folder,idx,dict(sha=sha))
                kind_field=next((v[5]for v in obj.fields(chunk) if v[0]=='type'),'omitted')
            try:
                values=list(parse(Read(data,at),kind,owner,names,kind_field,len(obj.buffers)if obj else 0))
            except Exception as e:
                raise ValueError(f'{root} {sha} {owner} {kind} {chunk} at {at} size={width} {e}')from e
            mode='inferred' if kind=='multiChannelCurve:Float' else 'typed'
        group=grouped[label]
        group.update(spans=1,records=len(values),bytes=width)
        if kind!='$tail':stats['opaqueFields']+=1
        stats[mode]+=width
        if owner=='gameLootResourceData':
            stats['lootIDs']+=sum(len(v['tweakDBIDs'])for v in values)
        if owner=='worldTrafficPersistentLaneConnectionsResource':
            stats['outgoing']+=sum(len(v['outgoing'])for v in values)
            stats['incoming']+=sum(len(v['incoming'])for v in values)
        if kind=='LocalizationString':stats['locKeys']+=sum(v['value'].startswith('LocKey#')for v in values)
        if 'curveData:' in kind:stats['keyframes']+=sum(len(v['keys'])for v in values)
        for value in values or [dict(empty=True)]:
            pages.append(dict(chunk=chunk,owner=owner,field=row['path'],kind=label,rangeAt=at,rangeSize=width,
                              at=value.get('at',at),value=value))
            count+=1
            if len(pages)>=256:flush()
    flush()
    entry.finish()
    require(entry.pos==total,'Payload size drift')
    if root=='physicsGeometryCache':
        require(grouped['array:physicsGeometryKey']['records']==grouped['array:physicsSectorCacheEntry']['records'],
                'Unpaired physics arrays')
    state='buffer retained' if stats['opaqueBytes'] else 'typed and inferred' if stats['inferred'] else 'typed'
    summarize(out,sha,root,state,count,total,dict(stats,groups=grouped))


def repair_values():
    pins=json.loads(PINS.read_text('utf8'))
    folder=DEST/pins['generation']
    stage=DEST/(uuid4().hex+'.values.stage.sqlite')
    with closing(open_readonly(STAGE)) as ranges,closing(open_readonly(CACHED))as data, \
            closing(open_readonly(folder/'index.sqlite'))as idx,closing(sqlite3.connect(stage))as out:
        out.executescript(DDL)
        for d in (ranges,data):
            require(dict(d.execute('SELECT * FROM metadata'))['generation']==folder.name,'Capture generation mismatch')
        out.executemany('INSERT INTO metadata VALUES(?,?)',dict(version=VERSION,**dict(data.execute('SELECT * FROM metadata'))).items())
        layouts={d:(r,n)for d,r,n in ranges.execute('SELECT sha,root,bytes FROM layout')}
        for i,(digest,body,table) in enumerate(data.execute('SELECT sha,body,names FROM payload ORDER BY sha')):
            root,total=layouts[digest]
            add_value(out,ranges,idx,folder,digest,root,total,body,table)
            if i%2500==0:
                print(i,root,flush=True)
                out.commit()
        out.commit()
    stage.replace(DEST/'repair-structures-next.sqlite')


if __name__=='__main__' and '--values' in sys.argv:
    repair_values()
    sys.exit()



NEXT=DEST/'repair-structures-next.sqlite'


def specialist(out,db,folder):
    remaining={r[0]:r[1] for r in db.execute('SELECT sha,bytes FROM layout WHERE root IN (?,?)',SPECIAL)}
    for title,table,q in [(SPECIAL[0],'tails','SELECT sha,summary FROM blocks'),(SPECIAL[1],'smart','SELECT sha,stats FROM maps')]:
        with closing(open_readonly(DEST/(table+'.sqlite')))as source:
            for c in source.execute('SELECT * FROM catalogs'):
                require(out.execute('SELECT v FROM metadata WHERE k=?',(c['catalog'],)).fetchone()[0]==c['snapshot'],'Specialist snapshot changed')
            for sha,data in source.execute(q):
                if sha not in remaining:continue
                expected=remaining.pop(sha)
                s=json.loads(data)
                if table=='smart':
                    require(expected==s['inputBytes'],'Smart range mismatch')
                    source_bytes=s['decodedBytes']
                else:
                    require(expected==s['priorUnknownBytes'],'Sector range mismatch')
                    source_bytes=s['sourceBytes']
                summary=dict(specialist=table,typed=source_bytes,inferred=s.get('inferredBytes',0),
                             opaqueBytes=s['unknownBytes'],opaqueFields=s.get('opaqueFields',0),records=s.get('records',0))
                summarize(out,sha,title,'world specialist',0,expected,summary)
    require(not remaining,'Partial layout missed by specialized readers')


def embedded(cat,stock,idx,folder,source,out):
    from edgedb.headers import parse_header
    sha,data=source.execute('SELECT sha,data FROM control WHERE cat=?',(cat,)).fetchone()
    row=stock.execute('SELECT * FROM inspections WHERE k=? AND sha=?',(KONPEKI,sha)).fetchone()
    require(row is not None and sha256(data).hexdigest()==sha,'Material owner mismatch')
    layout=idx.execute('SELECT * FROM records WHERE sha=?',(sha,)).fetchone()
    obj=Objects(folder,idx,layout)
    bindings=frame(obj.path,layout['refs'],layout['meta']-layout['refs'])
    header=parse_header(data)
    missing=set(range(len(header['imports'])))-{t[0]for t in bindings}
    require(missing=={7} and obj.embedded==[[7,1,'0']],'Unexpected local ownership')
    resource=header['imports'][7]
    require(resource['embedded']==[dict(chunk=1,pathHash='0')] and obj.objects[1][0]=='CBitmapTexture','Wrong local resource')
    start,n=struct.unpack_from('<II',data,40+12*6)
    require(n==1 and struct.unpack_from('<IIQ',data,start)==(8,1,0),'Unexpected embedded table')
    fields={f[0]:f for f in obj.fields(1)}
    ref=fields['renderTextureResource.renderResourceBlobPC']
    require(ref[6]==2 and obj.objects[2][0]=='rendRenderTextureBlobPC','Missing PC object')
    info=dict(key=KONPEKI,sha=sha,fieldSlots=sorted({x[0]for x in bindings}),ownerAt=start,slot=7,importAt=resource['offset'],
              resource=resource['path'],chunk=1,objectAt=obj.objects[1][4],renderBlob=2,handleAt=ref[2],
              width=int(fields['width'][5]),height=int(fields['height'][5]),fieldConsumer=False)
    if not out.execute('SELECT 1 FROM summary WHERE sha=?',(sha,)).fetchone():
        summarize(out,sha,'CMaterialInstance','local ownership',1,0,info)
        out.execute('INSERT INTO page VALUES(?,?,?,?)',(sha,0,1,zlib.compress(compact([info]).encode())))
    return dict(info,sid=row['sid'],ordinal=row['ordinal'])


def catalog(out,cat,source,idx,folder,pins):
    base=pins['catalogs'][cat]
    totals=Counter(partial=0,repaired=0,bounded=0,worldSpecialist=0,priorUnknownBytes=0,typedBytes=0,inferredBytes=0,
                   payloadBytes=0,opaqueFields=0,worldOpaque=0,unclassifiedImportSlots=0,fieldlessOwnerSlots=1)
    groups=defaultdict(Counter)
    samples={}
    with closing(open_readonly(current(HOME,cat)))as stock:
        require(current(HOME,cat).stem==cat+'-'+base['snapshot'],'Snapshot changed')
        local=embedded(cat,stock,idx,folder,source,out)
        def add_host(key,sid,ordinal,sha):
            names=[r[0]for r in stock.execute('SELECT DISTINCT name FROM names WHERE k=?',(key,))]
            name=names[0] if len(names)==1 else None
            out.execute('INSERT INTO host VALUES(?,?,?,?,?,?)',(cat,key,sid,ordinal,name,sha))
            return name
        add_host(KONPEKI,local['sid'],local['ordinal'],local['sha'])
        for r in source.execute('SELECT * FROM source WHERE cat=? ORDER BY sid,ordinal',(cat,)):
            sha=r['sha']
            name=add_host(r['k'],r['sid'],r['ordinal'],sha)
            state,n,size,meta=out.execute('SELECT state,n,bytes,stats FROM summary WHERE sha=?',(sha,)).fetchone()
            t=json.loads(meta)
            payload=t.get('opaqueBytes',0)
            if state=='world specialist':
                totals.update(worldSpecialist=1,worldOpaque=payload,worldBytes=size)
            else:
                totals.update(bounded=bool(payload),repaired=not payload,newTypedBytes=t.get('typed',0),
                              newInferredBytes=t.get('inferred',0),newPayloadBytes=payload,
                              lootIDs=t.get('lootIDs',0),keyframes=t.get('keyframes',0),locationKeys=t.get('locKeys',0),
                              outgoing=t.get('outgoing',0),incoming=t.get('incoming',0))
            totals.update(partial=1,priorUnknownBytes=size,typedBytes=t.get('typed',0),inferredBytes=t.get('inferred',0),
                          payloadBytes=payload,opaqueFields=t.get('opaqueFields',0))
            for label,values in t.get('groups',{}).items():
                groups[label].update(values)
                if label in ('gameDeviceResourceData','gameLootResourceData','array:physicsGeometryKey','worldTrafficPersistentLaneConnectionsResource','LocalizationString'):
                    if label not in samples or samples[label]['records']<values['records']:
                        samples[label]=dict(title=label,key=r['k'],sid=r['sid'],ordinal=r['ordinal'],name=name,
                            records=values['records'],detail=f"{values['records']:,} entries across {values['spans']:,} stored ranges in {name or r['k']}.")
        require(base['unbound']==1,'Unexpected import condition')
    require(totals['partial']==base['partial'] and totals['priorUnknownBytes']==base['unknownBytes'] and
            totals['opaqueFields']==base['opaque'],'Incomplete physical coverage')
    require(totals['repaired']+totals['bounded']+totals['worldSpecialist']==totals['partial'],'Classification mismatch')
    require(totals['typedBytes']+totals['inferredBytes']+totals['payloadBytes']==totals['priorUnknownBytes'],'Byte mismatch')
    require(groups['array:physicsGeometryKey']['records']==groups['array:physicsSectorCacheEntry']['records'],'Physics counts changed')
    summary=f"All {totals['partial']:,} partial files revisited. {totals['repaired']:,} additional files have a complete structural readback under the supported layouts. {totals['bounded']:,} retain buffer contents."
    findings=[
      dict(title='Embedded texture ownership',detail='Slot 7 of konpeki_exterior_glass_a.mi declares a local 1024 × 256 texture. The texture links to PC blob 2. No material field selects slot 7.'),
      dict(title='Large arrays',detail=f"{groups['array:physicsGeometryKey']['records']:,} physics keys pair by position with an equal number of cache entries. Both arrays exceeded the generic reader limit."),
      dict(title='Game data',detail=f"{groups['gameDeviceResourceData']['records']:,} device rows, {totals['lootIDs']:,} loot ID occurrences, and {totals['outgoing']:,} outgoing lane links have field-level positions."),
      dict(title='Remaining bytes',detail=f"{totals['newPayloadBytes']:,} explicit buffer bytes remain opaque outside the world readers. World coverage retains {totals['worldOpaque']:,} bytes in its original open category. Inferred layouts stay separate.")]
    return dict(snapshot=base['snapshot'],counts=totals,groups=groups,summary=summary,findings=findings,
                embedded=local,examples=[dict(findings[0],key=KONPEKI,sid=local['sid'],ordinal=local['ordinal']),*samples.values()])


def publish():
    pins=json.loads(PINS.read_text('utf8'))
    folder=DEST/pins['generation']
    report=dict(version=VERSION,generation=folder.name,catalogs={})
    stage=DEST/(uuid4().hex+'.repair.stage.sqlite')
    with closing(sqlite3.connect(stage))as out,closing(open_readonly(NEXT))as decoded,closing(open_readonly(CACHED))as source, \
            closing(open_readonly(STAGE))as db,closing(open_readonly(folder/'index.sqlite'))as idx:
        decoded.backup(out)
        specialist(out,db,folder)
        for cat in ROOTS:
            result=catalog(out,cat,source,idx,folder,pins)
            report['catalogs'][cat]=result
            print(cat,result['counts'],flush=True)
            out.commit()
        require(out.execute('PRAGMA quick_check').fetchone()[0]=='ok','Database integrity')
    stage.replace(DB)
    pending=REPORT.with_suffix('.pending.json')
    pending.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
    pending.replace(REPORT)



def loot_details(cat):
    from tools.p4_records import TARGET
    uses=Counter()
    examples={}
    with closing(open_readonly(CACHED))as src,closing(open_readonly(TARGET))as records,closing(open_readonly(STAGE))as ranges:
        pins=dict(src.execute('SELECT * FROM metadata'))
        require(dict(records.execute('SELECT * FROM metadata'))[cat]==pins[cat],'Loot source changed')
        for r in src.execute("SELECT * FROM source WHERE root='gameLootResource' AND cat=? ORDER BY sid,ordinal",(cat,)):
            sha=r['sha']
            raw=zlib.decompress(src.execute('SELECT body FROM payload WHERE sha=?',(sha,)).fetchone()[0])
            at=ranges.execute("SELECT at FROM span WHERE sha=? AND owner='gameLootResourceData'",(sha,)).fetchone()[0]
            for row in parse(Read(raw,at),'$tail','gameLootResourceData',[]):
                for i,key in enumerate(row['tweakDBIDs']):
                    pos=row['at']+1+i*8
                    require(str(struct.unpack_from('<Q',raw,pos-at)[0])==key,'Loot offset drift')
                    uses[key]+=1
                    examples.setdefault(key,dict(key=r['k'],sid=r['sid'],ordinal=r['ordinal'],at=pos,node=row['nodeRefHash']))
        result={}
        for s,ed,sha in records.execute('SELECT s,edition,sha FROM source WHERE cat=? ORDER BY s',(cat,)):
            known={str(k)for k, in records.execute('SELECT k FROM owner WHERE s=?',(s,))}
            query={str(k)for k, in records.execute('SELECT DISTINCT k FROM membership WHERE s=?',(s,))}
            unknown=sorted(set(uses)-known-query)
            result[ed]=dict(sha=sha,defined=len(set(uses)&known),queryOnly=len((set(uses)&query)-known),
                            unresolved=len(unknown),unresolvedUses=sum(uses[k]for k in unknown),
                            missing=[dict(id=k,uses=uses[k],example=examples[k])for k in unknown])
    original=json.loads((ROOT/'planning/p4-loot.json').read_text('utf8'))['catalogs'][cat]
    return dict(uses=sum(uses.values()),ids=len(uses),editions=result,
                earlierLootOverlap=sorted(set(uses)&{r['id']for r in original['missing']}))


def enrich():
    report=json.loads(REPORT.read_text('utf8'))
    for cat,r in report['catalogs'].items():
        with closing(open_readonly(DB)) as db:
            bystate=dict(db.execute('SELECT state,count(*) FROM host JOIN summary USING(sha) WHERE cat=? GROUP BY state',(cat,)))
        require(bystate['typed']+bystate['typed and inferred']==r['counts']['repaired'],'Inferred coverage changed')
        r['counts'].update(fullyTyped=bystate['typed'],includesInference=bystate['typed and inferred'])
        r['summary']=(f"Rechecked {r['counts']['partial']:,} partial files. {bystate['typed']:,} additional files now have typed layouts, "
                      f"{bystate['typed and inferred']:,} include inferred channel tables, and {bystate['buffer retained']:,} retain opaque buffers.")
        loot=r['loot']=loot_details(cat)
        require(loot['uses']==r['counts']['lootIDs'],'Loot occurrence mismatch')
        keys=loot['editions']['ep1']
        r['findings']=[x for x in r['findings'] if x['title']!='Loot appendix identities']
        r['findings'].append(dict(title='Loot appendix identities',
            detail=f"Of {loot['ids']:,} distinct IDs, {keys['defined']:,} have EP1 records. {keys['unresolved']} IDs across {keys['unresolvedUses']:,} uses have neither a record nor a populated query match. This set is separate from compiled loot."))
    tmp=REPORT.with_suffix('.pending.json')
    tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
    tmp.replace(REPORT)


def verify():
    pins=json.loads(PINS.read_text('utf8'))
    report=json.loads(REPORT.read_text('utf8'))
    require(report['generation']==pins['generation'] and report['version']==VERSION,'Stale structure report')
    with closing(open_readonly(DB))as db:
        require(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','Structure DB integrity')
        for cat,r in report['catalogs'].items():
            c=r['counts']
            vals=db.execute("""SELECT count(*),sum(bytes),sum(typed),sum(payload) FROM host JOIN summary USING(sha)
                WHERE cat=? AND state!='local ownership'""",(cat,)).fetchone()
            require(tuple(vals)==(c['partial'],c['priorUnknownBytes'],c['typedBytes'],c['payloadBytes']),'Structural accounting drift')
            require(r['loot']==loot_details(cat),'Loot readback drift')
            require(search(cat,'',1)['total']==c['partial']+1,'Provider count drift')
            for e in r['examples']:
                page=inspect(cat,e['key'],e['sid'],e['ordinal'],limit=1)
                require(page['rows'] and page['asset']['key']==e['key'],'Example mismatch')
            require(inspect(cat,KONPEKI)['stats']['fieldConsumer'] is False,'Local ownership promoted')
        touched=Counter()
        for sha,start,stop,payload in db.execute('SELECT sha,first,stop,body FROM page ORDER BY sha,first'):
            require(start==touched[sha] and stop-start==len(json.loads(zlib.decompress(payload))),'Page continuity')
            touched[sha]=stop
        require(all(touched[k]==n for k,n in db.execute('SELECT sha,n FROM summary')),'Page count mismatch')
    print('Verified both stock catalogs, all decoded pages, import ownership, typed loot offsets and residual bytes.')


if __name__=='__main__':
    with exclusive(DEST,'repair-structures'):
        if '--check' not in sys.argv:
            if '--refresh' in sys.argv or not STAGE.exists():inventory()
            if '--refresh' in sys.argv or not CACHED.exists():capture()
            if '--refresh' in sys.argv or not NEXT.exists():repair_values()
            publish()
            enrich()
        verify()

