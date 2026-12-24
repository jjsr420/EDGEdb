"""Read the custom CR2W classes in gameSmartObjectsCompiledResource.

The checked RED4 declarations give types for the animation database. The byte
before the property list and three floats after the optional hash retain raw
labels. The sequence and property joins are structural inferences, with explicit
per-file validation. A match does not imply runtime use.
"""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import math
from struct import Struct, unpack_from
import json
import zlib

from .names import depot_id

ROOT_TYPE='gameSmartObjectsCompiledResource'
ANIMATION='gameSmartObjectAnimationDatabase'
KINDS={'gameCompiledCoverData':'cover', 'gameCompiledShootingSpotData':'shooting',
       'gameCompiledSmartObjectData':'other'}
GROUPS=('smart','points','clips','rigs','paths','properties')
POINT_TYPES=('Entry','Exit','Action')
VERSION='smart-1'
POSE=Struct('<8f')
HASH=Struct('<Q')
FNV=lru_cache(4096)(depot_id)


def require(cond, message):
    if not cond:
        raise ValueError(message)


def pack(data):
    return zlib.compress(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),1)


def unpack(data):
    return json.loads(zlib.decompress(data))


class Cursor:
    def __init__(self, block, start, size):
        require(0<=start<=len(block)-size and size>=0,'Invalid custom object bounds')
        self.data,self.pos,self.end=block,start,start+size

    def take(self,n):
        p=self.pos
        require(0<=n<=self.end-p,'Truncated smart object')
        self.pos+=n
        return p

    def byte(self):
        return self.data[self.take(1)]

    def u16(self):
        return unpack_from('<H',self.data,self.take(2))[0]

    def u32(self):
        return unpack_from('<I',self.data,self.take(4))[0]

    def hash(self):
        return str(HASH.unpack_from(self.data,self.take(8))[0])

    def count(self, string=False):
        first=self.byte()
        require(string or first<128,'Unexpected negative encoded array length')
        n,more,shift=first&63,first&64,6
        while more:
            require(shift<=27,'Invalid packed length')
            x=self.byte()
            more=x&128
            n|=(x&127)<<shift
            shift+=7
        require(n<=self.end-self.pos,'Impossible element count')
        return n

    def string(self):
        require(self.pos<self.end,'Missing string')
        utf8=self.data[self.pos]&128
        n=self.count(True)*(1 if utf8 else 2)
        start=self.take(n)
        return self.data[start:start+n].decode('utf8' if utf8 else 'utf-16le')

    def pose(self):
        # Preserve component ordering as recorded. The first vector contains
        # translation. No interpolation or invented playback time is attached.
        v=POSE.unpack_from(self.data,self.take(32))
        require(all(map(math.isfinite,v)),'Nonfinite extracted motion')
        return v


def names_for(block):
    start,span=unpack_from('<II',block,40)
    names,count=unpack_from('<II',block,52)
    @lru_cache(None)
    def lookup(i):
        require(i<count,'CName outside table')
        p=start+unpack_from('<I',block,names+i*8)[0]
        require(start<=p<start+span,'CName outside string table')
        return block[p:block.index(0,p,start+span)].decode('utf8')
    return lookup


def animation(block, chunk, obj, stats, refs):
    c=Cursor(block,obj[4],obj[5])
    require(c.u32()==0xffffffff,'Missing animation database marker')
    name=names_for(block)
    clips,rigs,paths=[],[],[]
    count=c.count()
    stats['animationNames']+=count
    for i in range(count):
        group_start=c.pos
        title=name(c.u16())
        variants=c.count()
        first=len(clips)
        for j in range(variants):
            begin=c.pos
            n=c.count()
            at=c.pos
            samples=[c.pose() for _ in range(n)]
            gate,bone=c.pose(),c.pose()
            ref=c.pos
            h=c.hash()
            refs.append((h,'clips',len(clips),chunk,ref,f'animationData[{i}].animsetsExtractedTransforms[{j}].animsetHash'))
            clips.append(dict(index=len(clips),chunk=chunk,type='gameAnimationTransforms',title=title,
                              animationIndex=i,variant=j,offset=begin,size=c.pos-begin,animationOffset=group_start,
                              sampleOffset=at,sampleCount=n,motion=samples,gatePosition=gate,boneOffset=bone,
                              target='depot:'+h,targetOffset=ref))
            stats['samples']+=n
        typ=c.u32()
        for clip in clips[first:]:
            clip.update(pointType=POINT_TYPES[typ] if typ<len(POINT_TYPES) else str(typ),
                        pointTypeOffset=c.pos-4)
        if not variants:
            clips.append(dict(index=len(clips),chunk=chunk,type='gameAnimationExtractedData',title=title,
                              animationIndex=i,offset=group_start,size=c.pos-group_start,sampleCount=0,
                              pointType=POINT_TYPES[typ] if typ<len(POINT_TYPES) else str(typ)))
    for i in range(c.count()):
        begin=c.pos
        rig=c.hash()
        refs.append((rig,'rigs',i,chunk,begin,f'bodyTypesData[{i}].rigHash'))
        sets,overrides=[],[]
        for j in range(c.count()):
            at=c.pos
            h=c.hash()
            sets.append(dict(offset=at,target='depot:'+h))
            refs.append((h,'rigs',i,chunk,at,f'bodyTypesData[{i}].animsetHashes[{j}]'))
        for j in range(c.count()):
            at=c.pos
            h=c.hash()
            values=[name(c.u16()) for _ in range(c.count())]
            overrides.append(dict(offset=at,target='depot:'+h,variables=values))
            refs.append((h,'rigs',i,chunk,at,f'bodyTypesData[{i}].overrides[{j}].animsetHash'))
        rigs.append(dict(index=i,chunk=chunk,type='gameBodyTypeData',title=f'Body type {i+1}',
                         offset=begin,size=c.pos-begin,target='depot:'+rig,animationSets=sets,overrides=overrides))
        stats['overrides']+=len(overrides)
    for i in range(c.count()):
        at=c.pos
        h=c.hash()
        path=c.string()
        require(h==FNV(path),'Animation path ID mismatch')
        paths.append(dict(index=i,chunk=chunk,type='ResourcePath',title=path.split('\\')[-1],
                          offset=at,size=c.pos-at,target='depot:'+h,targetName=path,verified=True))
    require(c.pos==c.end,'Unconsumed animation data')
    stats.update(clips=len(clips),rigs=len(rigs),paths=len(paths))
    return clips,rigs,paths


def payload(block, obj):
    c=Cursor(block,obj[4],obj[5])
    require(c.u32()==0xffffffff,'Missing data marker')
    tag,n=c.byte(),c.count()
    ids=c.take(n*2)
    seq=c.byte()
    extra=None
    if c.pos<c.end:
        at=c.pos
        h=c.hash()
        floats=unpack_from('<3f',block,c.take(12))
        require(all(map(math.isfinite,floats)),'Nonfinite auxiliary values')
        extra=dict(offset=at,pathHash=h,values=floats)
    require(c.pos==c.end,'Unconsumed compiled data')
    return tag,bytes(block[ids:ids+n*2]),ids,seq,extra


def table(data, chunk, block, table_name):
    """Unflatten only the first-level entries. Preserve original byte locations."""
    rows=[]
    declared=0
    for path,typ,at,size,kind,value,index in data.fields(chunk):
        if path==table_name:
            declared=int(value)
            continue
        if not path.startswith(table_name+'['):
            continue
        slot,_,field=path.partition('].')
        if not field:
            require(slot==f'{table_name}[{len(rows)}]' and kind=='object','Invalid dictionary row')
            rows.append(dict(offset=at,size=size))
            continue
        if field=='sequence':
            count=unpack_from('<I',block,at)[0]
            require(4+2*count==size,'Bad transform sequence span')
            rows[-1].update(sequence=unpack_from(f'<{count}H',block,at+4),sequenceOffset=at+4)
        elif kind in ('scalar','enum','handle'):
            if typ=='Float':
                value=float(value)
                require(math.isfinite(value),'Nonfinite transform value')
            elif typ=='Bool':
                value=value=='true'
            elif typ in ('Uint16','Uint32','Uint8','Int32') or kind=='handle':
                value=int(value)
            if field in ('sourceAnimset','compiledData'):
                rows[-1][field+'Offset']=at
            rows[-1][field]=value
    require(declared==len(rows),'Incomplete dictionary array')
    return rows


def keyed(rows):
    entries={r.get('id',0):r for r in rows}
    require(len(rows)==len(entries),'Duplicate dictionary ID')
    return entries


def decode(data,block):
    objs=data.objects
    stats=Counter(checked=1,unknownBytes=0)
    refs=[]
    require(objs[0][0]==ROOT_TYPE,'Wrong smart root')
    owners={path:dest for dest,owner,path,at in data.handles if owner==0}
    stats['inputBytes']=sum(o[6] for o in objs)
    for i,r in enumerate(objs):
        if r[6]:
            require(r[0] in (*KINDS,ANIMATION) and r[6]==r[5] and
                    sha256(block[r[4]:r[4]+r[5]]).hexdigest()==r[11],'Unexpected custom object or digest')
    anim=owners['animationDatabase']
    require(objs[anim][0]==ANIMATION,'Wrong database owner')
    clips,rigs,paths=animation(block,anim,objs[anim],stats,refs)
    def entries(slot,field):
        return table(data,owners[slot],block,field) if slot in owners else []
    objects=entries('compiledNodesData','compiledSmartObjects')
    members=entries('soMembership','members')
    positions=keyed(entries('transformDictionary','transforms'))
    properties=keyed(entries('propertyDictionary','properties'))
    sequences=keyed(entries('transformSequenceDictionary','sequences'))
    stats.update(transforms=len(positions),properties=len(properties),sequences=len(sequences),members=len(members))
    by_index={}
    for number,m in enumerate(members):
        i=m.get('index',0)
        require(i not in by_index and 0<=i<len(objects),'Unexpected membership index')
        by_index[i]=dict(hash=m.get('hash'),offset=m['offset'],row=number,
                         indexStored='index' in m)
    property_refs={}
    clip_lookup={}
    for clip in clips:
        if 'target' in clip:
            clip_lookup.setdefault((clip['title'],clip['target'][6:]),[]).append(clip['index'])
    for i,(pid,row) in enumerate(properties.items()):
        if 'sourceAnimset' in row:
            h=row['sourceAnimset']
            property_refs[pid]=(h,i,row['sourceAnimsetOffset'])
            row['clipCandidates']=clip_lookup.get((row.get('animationName'),h),[])
            stats['matchedProperties']+=bool(row['clipCandidates'])
    sequence_missing={}
    for sid,seq in sequences.items():
        # RED omits empty arrays. A missing sequence can match only a zero-point node.
        sequence_missing[sid]=sum(t not in positions for t in seq.setdefault('sequence',()))
    stats['transformGaps']=sum(sequence_missing.values())
    nodes,patterns,seen,used=[],[],{},set()
    cursor=0
    for i,node in enumerate(objects):
        chunk=node['compiledData']
        obj=objs[chunk]
        cls,at,size=obj[0],obj[4],obj[5]
        require(cls in KINDS and chunk not in used,'Unexpected node binding')
        used.add(chunk)
        tag,raw,ids,seq,extra=payload(block,obj)
        n=len(raw)//2
        if raw not in seen:
            vector=unpack_from(f'<{n}H',raw)
            seen[raw]=len(patterns)
            patterns.append((vector,sum(pid not in properties for pid in vector)))
        pattern=seen[raw]
        count_miss=patterns[pattern][1]
        valid=seq in sequences and len(sequences[seq]['sequence'])==n
        stats['propertyGaps']+=count_miss
        stats['sequenceGaps']+=int(not valid)
        stats['points']+=n
        stats['pairedPoints']+=n-count_miss-sequence_missing.get(seq,0) if valid else 0
        stats[KINDS[cls]]+=1
        item=dict(index=i,chunk=chunk,type=cls,offset=at,size=size,tag=tag,sequenceId=seq,
                  sequenceLengthMatches=valid,propertyOffset=ids,pointCount=n,pointStart=cursor,
                  pattern=pattern,member=by_index.get(i),handleOffset=node['compiledDataOffset'],
                  nodeOwner=owners['compiledNodesData'])
        bits=[node.get(f'worldTransform.Position.{axis}.Bits') for axis in 'xyz']
        item.update(positionBits=bits,position=[k/131072 if k is not None else None for k in bits],
                    orientation=[node.get(f'worldTransform.Orientation.{axis}') for axis in 'ijkr'])
        if extra:
            stats['extensions']+=1
            item['extra']=extra
            if extra['pathHash']!='0':
                h=extra['pathHash']
                item['target']='depot:'+h
                refs.append((h,'smart',i,chunk,extra['offset'],'compiledData.extra.pathHash'))
        nodes.append(item)
        cursor+=n
    require(len(used)==sum(r[0] in KINDS for r in objs),'Unowned smart data object')
    for pid,(h,i,at) in property_refs.items():
        refs.append((h,'properties',i,owners['propertyDictionary'],at,f'properties[{i}].sourceAnimset'))
    stats.update(records=len(nodes),vectors=len(patterns),references=len(refs),decodedBytes=stats['inputBytes'])
    return (dict(stats),refs,dict(smart=nodes,patterns=[p[0] for p in patterns],clips=clips,rigs=rigs,paths=paths,
                                  properties=properties,positions=positions,sequences=sequences,owners=owners))
