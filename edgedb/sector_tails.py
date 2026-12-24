"""First-segment streaming-sector appendix and curve metadata.

Layouts are transcribed from WolvenKit eb01bb3, WolvenKit.RED4/Types:
ClassesExt/Appendix/WorldCooked, worldTrafficCompiledNode, worldInstancedOccluderNode,
IO/Red4Reader.ReadCLegacySingleChannelCurve, and Core.ReadVLQInt32. Custom data
with only an observed shape uses a separate 'inferred' category. No nodeData or
external compiled collision buffer is interpreted here.
"""
from contextlib import closing
from hashlib import sha256
import json
import math
from struct import Struct, unpack_from
import zlib

from .names import depot_id
from .storage import current, open_readonly

VERSION = 'sector-tails-2'
USES_VERSION = 'sector-targets-1'
USE_PAGE = 256
USE = Struct('<IIIIIB')  # owner, object, absolute record index, ID offset, element, role
# Stable role numbers are part of the sidecar contract. Only the three
# CResourceAsyncReference fields carry depot IDs. Other hashes stay separate.
REFERENCE_ROLES = (
    ('staticMesh','worldCookedStaticMeshNode','meshId',0),
    ('proxyMesh','worldCookedGenericProxyMeshNode','meshId',0),
    ('bendedMesh','worldCookedBendedMeshNode','meshId',0),
    ('cableMesh','worldCookedCableMeshNode','meshId',0),
    ('meshGroup','worldInstancedMeshNode','meshId',32),
    ('decal','worldCookedStaticDecalNode','materialId',0),
    ('acoustic','worldCookedAcousticSectorNode','dataId',0),
)
ROOT = 'worldStreamingSector'
PAGE = 256
SCOPE = ('Offsets are relative to the decoded CR2W first segment. Observed shapes are '
         'inferences. Uninterpreted spans retain a digest and location. Separate buffers are excluded.')

_MESH = ('QQfI9B', 'meshId appearanceHash forcedAutoHideDistance lodLevelScales occluderType '
         'occluderAutohideDistanceScale renderSceneLayerMask castShadows castLocalShadows '
         'castRayTracedGlobalShadows castRayTracedLocalShadows windImpulseEnabled removeFromRainMap')
_DEFORM = ('QQIIH4B', 'meshId appearanceHash deformationStart deformationCount index '
           'castShadows castLocalShadows removeFromRainMap isBendedRoad')
_COLLISION = ('4fQI9HBB', 'extentX extentY extentZ extentW sectorHash dataOffset actorCount shapeInfoCount '
              'shapePositionCount shapeRotationCount scaleCount materialCount presetCount shapeIndexCount '
              'materialIndexCount lod padding')
_BOX = 'minX minY minZ minW maxX maxY maxZ maxW'
_MATRIX = ' '.join('row' + str(i) + axis for i in range(4) for axis in 'XYZW')
_SCHEMAS = {
    'staticMesh':_MESH,
    'proxyMesh':(_MESH[0]+'If', _MESH[1]+' nodesUnderProxy nearAutoHideDistance'),
    'decal':('Q5fHH4B', 'materialId autoHideDistance forcedAutoHideDistance alpha normalThreshold '
             'roughnessScale orderNo diffuseColorScaleIndex surfaceType decalRenderMode normalsBlendingMode flags'),
    'bendedMesh':_DEFORM,
    'cableMesh':(_DEFORM[0]+'QQ', _DEFORM[1]+' destructionHash0 destructionHash1'),
    'acoustic':('Q3IB', 'dataId inSectorX inSectorY inSectorZ edgeMask'),
    'collision':_COLLISION,
    'foliage':(_COLLISION[0]+'QII', _COLLISION[1]+' foliageResourceHash populationIndex populationCount'),
    'meshGroup':('8fQQfI8B', _BOX+' meshId appearanceHash forcedAutoHideDistance lodLevelScales '
                 'castShadows castLocalShadows renderSceneLayerMask occluderType '
                 'occluderAutohideDistanceScale removeFromRainMap unused1 unused2'),
    'transformRange':('HH','transformIndex transformCount'),
    'matrix':('16f',_MATRIX), 'bounds':('8f',_BOX), 'occluderVectors':('16f',_MATRIX),
    'diffuseColorScale':('4f','red green blue alpha'), 'populationIndex':('I','value'),
    'traffic':('I8fQ5Bff', 'word0 maxX maxY maxZ maxW minX minY minZ minW word36 '
               'byte44 byte45 byte46 byte47 byte48 float49 float53'),
    'trafficItem':('ffBI','float0 float4 byte8 word9'), 'trafficPair':('If','word0 float4'),
    'workspotHandle':('I','storedHandle'),
    'point':('4f','x y z w'), 'height':('f','value'),
    'workspotVectors':('6f','aX aY aZ bX bY bZ'),
    'workspotPose':('8f','x y z w r i j k'),
    'floatKey':('ff','time value'), 'colorKey':('5f','time red green blue alpha'),
    'vectorKey':('4f','time x y z'), 'vector4Key':('5f','time x y z w'),
    'vector2Key':('3f','time x y'),
    'curveSettings':('BB','interpolationType linkType'),
    'persistentSpot':('27xi19xi19xi21xQ4x','xBits yBits zBits globalNodeId'),
    'persistentSpotYaw':('27xi19xi19xi21xQ10xf2x','xBits yBits zBits globalNodeId yaw'),
}
LAYOUTS = {name:(Struct('<'+fmt), labels.split()) for name,(fmt,labels) in _SCHEMAS.items()}
_COOKED = {
    'worldCookedStaticMeshNode':'staticMesh', 'worldCookedGenericProxyMeshNode':'proxyMesh',
    'worldCookedStaticDecalNode':'decal', 'worldCookedBendedMeshNode':'bendedMesh',
    'worldCookedCableMeshNode':'cableMesh', 'worldCookedAcousticSectorNode':'acoustic',
    'worldCookedCollisionNode':'collision', 'worldCookedFoliageDestructionNode':'foliage',
}


def _length(data, start):
    """Nonnegative RED signed VLQ. The first octet has six magnitude bits."""
    if start >= len(data) or data[start] & 128:
        raise ValueError('Missing or negative RED length')
    value = data[start] & 63
    more = data[start] & 64
    at = start + 1
    shift = 6
    while more:
        if at >= len(data) or shift > 27:
            raise ValueError('Invalid RED length')
        value |= (data[at] & 127) << shift
        more = data[at] & 128
        shift += 7
        at += 1
    if value > 0x7fffffff:
        raise ValueError('RED length overflow')
    return value, at


def _spot_runs(data, count, names):
    """Validate each nested named property before grouping adjacent equal-width rows.

    Source: Types/Classes/AISpotPersistentData, WorldPosition, FixedPoint and
    worldGlobalNodeID. A missing yaw is distinct from an explicit zero.
    """
    if names is None:
        raise ValueError('Missing persistent spot name table')
    forms = [(1, 'worldPosition','WorldPosition',72), (10,'x','FixedPoint',15),
             (33,'y','FixedPoint',15), (56,'z','FixedPoint',15),
             (81,'globalNodeId','worldGlobalNodeID',19), (90,'hash','Uint64',8),
             *((off,'Bits','Int32',4) for off in (19,42,65))]
    at = 4
    run = 0
    last = None
    for _ in range(count):
        if at + 110 > len(data) or any(data[at+i] for i in (
                0,9,18,31,32,41,54,55,64,77,78,79,80,89,106,107)):
            raise ValueError('Unrecognized persistent spot delimiters')
        yaw = bool(data[at+108] or data[at+109])
        width = 122 if yaw else 110
        if at + width > len(data) or any(data[at+width-2:at+width]):
            raise ValueError('Truncated persistent spot')
        for off, key, typ, size in (forms+[(108,'yaw','Float',4)] if yaw else forms):
            k, t, length = unpack_from('<HHI',data,at+off)
            if names.get(k)!=key or names.get(t)!=typ or length!=size+4:
                raise ValueError('Unsupported persistent spot property')
        role = 'persistentSpotYaw' if yaw else 'persistentSpot'
        if run and last != role:
            yield last, run
            run = 0
        last, run = role, run+1
        at += width
    if run:
        yield last, run


def spot_names(block):
    """Resolve only the required property and type strings from this file."""
    strings, length = unpack_from('<II',block,40)
    names, n = unpack_from('<II',block,52)
    if strings+length > len(block) or names+n*8 > len(block):
        raise ValueError('Invalid names for persistent spots')
    result = {}
    wanted = {k.encode():k for k in ('worldPosition','WorldPosition','x','y','z','FixedPoint',
              'globalNodeId','worldGlobalNodeID','Bits','Int32','hash','Uint64','yaw','Float')}
    for i in range(n):
        at = strings + unpack_from('<I',block,names+8*i)[0]
        if at >= strings+length:
            continue
        text = bytes(block[at:min(strings+length,at+20)]).partition(b'\0')[0]
        if text in wanted:
            result[i] = wanted[text]
    return result


def layout(owner, data, field=None, prefix=0, names=None):
    """Return contiguous spans (start, size, role, count, evidence, scalar details).

    Invalid layouts are never partly accepted. The caller retains a fingerprint
    of the entire failed range instead of advancing on a guessed boundary.
    """
    spans = []
    at = 0
    proof = 'source'

    def span(role, size, count=1, detail=None):
        nonlocal at
        if count < 0 or size < 0 or at + size > len(data):
            raise ValueError('Out-of-range ' + role)
        if size:
            spans.append((at, size, role, count, proof, detail))
        at += size

    def count(role, width=0):
        if width:
            end = at + width
            if end > len(data):
                raise ValueError('Truncated ' + role)
            value = int.from_bytes(data[at:end], 'little')
        else:
            value, end = _length(data, at)
        span(role, end-at, detail={'value':value})
        return value

    def group(role, n=1):
        span(role, LAYOUTS[role][0].size * n, n)

    def array(role):
        group(role, count(role+'Count'))

    def opaque(size, reason):
        nonlocal proof
        before, proof = proof, 'opaque'
        span('unresolved', size, detail=dict(reason=reason, sha256=sha256(data[at:at+size]).hexdigest()))
        proof = before

    if field == 'array:AISpotPersistentData':
        for role, n in _spot_runs(data,count('persistentSpotCount',4),names):
            group(role,n)
    elif field == '[16]curveData:HDRColor':
        if count('curveCount',4)!=16:
            raise ValueError('Invalid fixed HDR curve count')
        for _ in range(16):
            group('colorKey',count('keyCount',4))
            group('curveSettings')
    elif field:
        role = {'curveData:Float':'floatKey', 'curveData:HDRColor':'colorKey',
                'curveData:Vector2':'vector2Key',
                'curveData:Vector3':'vectorKey', 'curveData:Vector4':'vector4Key'}.get(field)
        if role is None:
            raise ValueError('Unsupported field ' + field)
        group(role, count('keyCount', 4))
        group('curveSettings')
    elif owner in _COOKED:
        role = _COOKED[owner]
        n, remainder = divmod(count('entryBytes'), LAYOUTS[role][0].size)
        if remainder:
            raise ValueError('Fractional ' + role + ' row')
        group(role, n)
        if role == 'acoustic':
            count('generatorId', 4)
        elif role == 'decal':
            array('diffuseColorScale')
        elif role in ('cableMesh', 'bendedMesh'):
            array('matrix')
            array('bounds')
        elif role == 'foliage':
            array('populationIndex')
            count('dataVersion', 4)
    elif owner == 'worldInstancedMeshNode':
        count('unknownByte', 1)
        array('meshGroup')
        array('transformRange')
    elif owner == 'worldInstancedOccluderNode':
        # The reference reader uses a single byte and notes the possibility
        # of VLQ. Only use that extension if one byte cannot fit the stride.
        if data and 1 + data[0]*64 == len(data):
            group('occluderVectors', count('occluderCount', 1))
        else:
            proof = 'inferred'
            group('occluderVectors', count('occluderCount'))
    elif owner == 'worldTrafficCompiledNode':
        if count('trafficVersion', 2) != 1:
            raise ValueError('Unknown traffic version')
        for _ in range(count('trafficCount')):
            group('traffic')
            for _ in range(count('trafficItemCount')):
                group('trafficItem')
                array('trafficPair')
            array('workspotHandle')
    elif owner == 'AreaShapeOutline':
        # The custom-data reader suggests count + Vector4[] + height. RTTI
        # declares Vector3 points, so keep this layout explicitly provisional.
        proof = 'inferred'
        n = count('pointCount', 4)
        group('point', n)
        group('height')
    elif owner == 'AITrafficWorkspotCompiled':
        # This whole class is custom data. A leading zero triple can have
        # been consumed as an empty object in the original generic scan.
        if prefix not in (0,3) or len(data) + prefix != 76:
            raise ValueError('Unrecognized custom workspot dimensions')
        q = unpack_from('<8f', data, 44-prefix)
        vectors = unpack_from('<6f', data, 8-prefix)
        if (not all(map(math.isfinite, q + vectors)) or q[3] != 0 or
                abs(sum(x*x for x in q[4:]) - 1) > 0.001):
            raise ValueError('Unverified workspot vector shape')
        proof = 'inferred'
        opaque(8-prefix, 'Uninterpreted workspot prefix')
        group('workspotVectors')
        opaque(12, 'Uninterpreted workspot words')
        group('workspotPose')
    else:
        raise ValueError('Unsupported appendix ' + owner)
    if at != len(data):
        raise ValueError('Trailing ' + owner + ' bytes')
    return spans


def encode_page(role, data):
    """Persist typed values only. Expose 64-bit identifiers as text at read time."""
    rows = list(LAYOUTS[role][0].iter_unpack(data))
    try:
        raw = json.dumps(rows, separators=(',',':'), allow_nan=False).encode()
    except ValueError:
        raw = json.dumps([[str(x) if isinstance(x,float) and not math.isfinite(x) else x
                           for x in row] for row in rows], separators=(',',':'), allow_nan=False).encode()
    return zlib.compress(raw, 1) if len(raw) > 256 else raw


def _meta(db, catalog, snapshot):
    return db.execute('SELECT summary FROM catalogs WHERE catalog=? AND snapshot=? AND version=?',
                      (catalog,snapshot,VERSION)).fetchone()


def tail_summary(home, catalog, snapshot):
    path = home / 'structures' / 'tails.sqlite'
    if not path.is_file():
        return {}
    with closing(open_readonly(path)) as db:
        item = _meta(db, catalog, snapshot)
        return json.loads(item[0]) if item else {}


def _expand(row, first, last):
    payload = row['payload']
    values = json.loads(zlib.decompress(payload) if payload.startswith(b'x') else payload)
    role = row['role']
    size = row['width']
    for index in range(max(first,row['start']), min(last,row['stop'])):
        i = index - row['start']
        entry = dict(index=index, chunk=row['chunk'], type=row['owner'], role=role,
                     offset=row['at'] + size*i, size=size, evidence=row['proof'])
        if row['path']:
            entry['path'] = row['path']
        if role in LAYOUTS:
            info = dict(zip(LAYOUTS[role][1], values[i], strict=True))
            for key in info:
                if key.endswith(('Hash','Id','Hash0','Hash1')) or key=='word36':
                    info[key] = str(info[key])
            if role == 'workspotHandle':
                info['targetChunk'] = info['storedHandle'] - 1 if info['storedHandle'] else None
            entry.update(element=row['element']+i, values=info)
        else:
            entry.update(values=values)
        yield entry


def _targets(home, catalog, snapshot, rows):
    """Resolve only declared CResourceAsyncReference fields against this same build."""
    keys = set()
    for row in rows:
        for field in ('meshId', 'materialId', 'dataId'):
            if field in row['values']:
                key = 'depot:' + row['values'][field]
                row.update(target=key, targetOffset=row['offset'] + (32 if row['role']=='meshGroup' else 0),
                           targetStatus='catalog-unavailable', targetProviders=None, targetName=None)
                # ResourcePath.Empty is 0 and CResourceAsyncReference.IsSet
                # excludes it. Retain the field value without creating a link.
                if key == 'depot:0':
                    row.update(target=None,targetStatus='empty',targetProviders=0)
                    continue
                keys.add(key)
    if not keys:
        return
    try:
        path = current(home, catalog)
    except FileNotFoundError:
        return
    if path.stem != catalog+'-'+snapshot or not path.is_file():
        return
    args = sorted(keys)
    slots = ','.join('?' for _ in args)
    with closing(open_readonly(path)) as db:
        info = json.loads(db.execute("SELECT v FROM meta WHERE k='info'").fetchone()[0])
        if info['id'] != catalog or info['snapshot'] != snapshot:
            return
        providers = dict(db.execute('SELECT k,count(*) FROM providers WHERE k IN ('+slots+') GROUP BY k',args))
        verified = {}
        for key,name in db.execute('SELECT DISTINCT k,name FROM names WHERE k IN ('+slots+')',args):
            if key in providers and 'depot:'+depot_id(name)==key:
                verified.setdefault(key,[]).append(name)
    for row in rows:
        key = row.get('target')
        if key is None:
            continue
        count = providers.get(key,0)
        names = verified.get(key,[])
        status = ('absent' if not count else 'unnamed' if not names else
                  'ambiguous' if len(names)>1 else 'named')
        row.update(targetStatus=status,targetProviders=count,targetName=names[0] if len(names)==1 else None)


def tail_users(home,catalog,snapshot,target,*,offset=0,limit=40):
    """Seek to an absolute use number, retaining each physical sector copy."""
    from .query import typed
    if not 0 <= offset <= 2**32 or not 1 <= limit <= 200:
        raise ValueError('Invalid sector target page')
    key = typed(target)
    path = home / 'structures' / 'tail-uses.sqlite'
    if not path.is_file():
        return None
    with closing(open_readonly(path)) as db:
        stamp = db.execute('''SELECT generation FROM catalogs WHERE catalog=? AND snapshot=?
                               AND version=? AND sourceVersion=?''',
                           (catalog,snapshot,USES_VERSION,VERSION)).fetchone()
        if not stamp:
            return None
        row = db.execute('SELECT * FROM targets WHERE catalog=? AND k=?',(catalog,key)).fetchone()
        total = row['total'] if row else 0
        if key=='depot:0':
            return dict(status='empty',targetStatus='empty',matches=[],total=0,emptySlots=total,
                        offset=offset,nextOffset=None,catalog=catalog,snapshot=snapshot,
                        version=USES_VERSION,generation=stamp[0],target=None,targetName=None,targetProviders=0)
        stop = min(offset+limit,total)
        uses = []
        for page in range(offset//USE_PAGE,(stop+USE_PAGE-1)//USE_PAGE):
            raw = db.execute('SELECT payload FROM postings WHERE target=? AND page=?',
                             (row['id'],page)).fetchone()
            if not raw:
                raise ValueError('Missing sector target page')
            data = zlib.decompress(raw[0])
            start = page*USE_PAGE
            if len(data)!=min(USE_PAGE,total-start)*USE.size:
                raise ValueError('Invalid sector target page length')
            lo, hi = max(0,offset-start), min(USE_PAGE,stop-start)
            uses.extend(USE.iter_unpack(data[lo*USE.size:hi*USE.size]))
        owners = {}
        if uses:
            ids = sorted({u[0] for u in uses})
            slots = ','.join('?' for _ in ids)
            owners = {r['id']:r for r in db.execute(
                'SELECT * FROM owners WHERE catalog=? AND id IN ('+slots+')',(catalog,*ids))}
        matches = []
        for owner, chunk, index, at, element, code in uses:
            if code>=len(REFERENCE_ROLES) or owner not in owners:
                raise ValueError('Inconsistent sector target owner')
            role, typ, field, _ = REFERENCE_ROLES[code]
            src = owners[owner]
            matches.append(dict(index=index,chunk=chunk,sid=src['sid'],ordinal=src['ordinal'],
                                k=src['k'],offset=at,type=typ,field=field,role=role,element=element,
                                target=key,sha256=src['sha']))
        return dict(status='indexed',matches=matches,total=total,offset=offset,
                    nextOffset=stop if stop<total else None,catalog=catalog,snapshot=snapshot,
                    targetStatus=('not-referenced' if row is None else 'absent' if not row['providers']
                                  else 'named' if row['name'] else 'unnamed'),
                    version=USES_VERSION,generation=stamp[0],target=key,
                    targetName=row['name'] if row else None,targetProviders=row['providers'] if row else None)


def read_tails(home, catalog, snapshot, sid, ordinal, *, offset=0, limit=40, chunk=None):
    """Read a bounded page. A chunk filter scopes the offset to that object's rows."""
    if not (0 <= offset <= 2**32 and 1 <= limit <= 200 and (chunk is None or 0 <= chunk <= 2**32)):
        raise ValueError('Invalid sector appendix page')
    path = home / 'structures' / 'tails.sqlite'
    if not path.is_file():
        return None
    with closing(open_readonly(path)) as db:
        if not _meta(db,catalog,snapshot):
            return None
        block = db.execute('''SELECT b.*,o.k FROM owners o JOIN blocks b ON o.block=b.id
                              WHERE catalog=? AND sid=? AND ordinal=?''',(catalog,sid,ordinal)).fetchone()
        if not block:
            return None
        summary = json.loads(block['summary'])
        begin, end = 0, summary['records']
        if chunk is not None:
            begin, end = db.execute('SELECT min(start),max(stop) FROM pages WHERE block=? AND chunk=?',
                                    (block['id'],chunk)).fetchone()
            begin, end = begin or 0, end or 0
        first, last = begin + offset, min(end, begin + offset + limit)
        rows = []
        if first < last:
            for row in db.execute('''SELECT * FROM pages WHERE block=? AND start>=? AND start<?
                                       AND stop>? ORDER BY start''',
                                  (block['id'], first-PAGE+1, last, first)):
                rows.extend(_expand(row,first,last))
            if len(rows) != last-first:
                raise ValueError('Incomplete appendix page')
        _targets(home,catalog,snapshot,rows)
        status = ('partial' if summary['unknownBytes'] else 'inferred' if summary['inferredBytes']
                  else 'mapped' if summary['records'] else 'none')
        return dict(status=status, reason=SCOPE, total=end-begin, offset=offset, summary=summary,
                    key=block['k'], sid=sid, ordinal=ordinal, sha256=block['sha'], catalog=catalog,
                    snapshot=snapshot, version=VERSION, rows=rows, nextOffset=last-begin if last<end else None)
