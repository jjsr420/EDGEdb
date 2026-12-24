"""Read-only object and binding pages pinned to an EDGEdb catalog.

Offsets are in the decoded first segment unless explicitly scoped to a package.
A CR2W import is resolved only against its original physical provider and ordinal.
"""
from contextlib import closing
from functools import lru_cache
import json
import re
import zlib

from .media_structure import media_summary, read_media
from .packages import package_users, read_compiled
from .query import typed
from .storage import fingerprint, open_readonly
from .types_index import describe_type, type_summary


def publication(home, catalog, snapshot):
    base = home/'structures'
    try:
        saved = json.loads((base/'current.json').read_text('utf8'))
    except FileNotFoundError:
        return None, {}
    info = saved['catalogs'].get(catalog, {})
    if (saved.get('schema') != 2 or info.get('snapshot') != snapshot
            or not re.fullmatch('[a-f0-9]{64}',saved['generation'])):
        return None, {}
    folder = base/saved['generation']
    if not (folder/'index.sqlite').is_file():
        return None, {}
    from .world import summary
    return folder, dict(info,media=media_summary(home,catalog,snapshot),types=type_summary(home),
                        generation=saved['generation'],world=summary(home,catalog,snapshot,saved['generation']))


def frame(path, start, length):
    if not 0 < length <= 256*1024**2 or start < 0:
        raise ValueError('Invalid structural page')
    with path.open('rb') as f:
        f.seek(start)
        payload = f.read(length)
    try:
        decoder = zlib.decompressobj()
        data = decoder.decompress(payload,512*1024**2)
        if not decoder.eof or decoder.unused_data or len(payload)!=length:
            raise ValueError('Truncated structural page')
        return json.loads(data)
    except zlib.error as exc:
        raise ValueError('Invalid structural compression') from exc


def _record(index, sha):
    row = index.execute('SELECT * FROM records WHERE sha=?',(sha,)).fetchone()
    if not row:
        raise ValueError('Block missing from the structural index')
    return row


def _copies(reader, key, index):
    for p in reader.db.execute('SELECT sid,ordinal FROM providers WHERE k=? ORDER BY sid,ordinal',(key,)):
        sid, ordinal = p
        i = reader.db.execute('SELECT * FROM inspections WHERE sid=? AND ordinal=?',p).fetchone()
        if not i or i['k']!=key:
            raise ValueError('Stock provider mismatch')
        base = dict(sid=sid,ordinal=ordinal,source=reader.sources[sid],version=i['version'],
                    imports=i['imports'],sha=i['sha'])
        if i['status']=='other':
            yield dict(base,root=i['kind'],status='container',chunks=1,fields=None,buffers=0)
            continue
        if i['status']=='failed':
            # Media rows recorded as unreadable carry no structural record.
            yield dict(base,root=i['kind'],status='failed',chunks=0,fields=None,buffers=0)
            continue
        record = _record(index,i['sha'])
        yield dict(base,status='partial' if record['unknownBytes'] or record['opaque'] else 'mapped',
                   **{k:record[k] for k in ('root','chunks','fields','buffers','bindings','bound',
                                             'handles','arrays','opaque','unknownBytes')})


class Objects:
    def __init__(self, folder, index, selected):
        row = _record(index,selected['sha'])
        self.path = folder/(str(row['shard'])+'.bin')
        self.objects,self.buffers,self.embedded,self.handles = frame(self.path,row['meta'],row['length'])
        self.page = lru_cache(2)(lambda start,n: frame(self.path,start,n))

    def fields(self, chunk):
        row = self.objects[chunk]
        if len(row)>16 and row[16]:
            for _,_,start,n in row[16]:
                yield from self.page(start,n)
        else:
            start,n,which = row[8:11]
            yield from self.page(start,n)[which]

    def field_page(self, chunk, offset, at):
        row = self.objects[chunk]
        if len(row)<=16 or not row[16]:
            return _page(list(self.fields(chunk)),offset,80,at)
        pages=row[16]
        if at is not None:
            first,_,pos,n=next((r for r in reversed(pages) if r[1]<=at),pages[0])
            match=next((first+i for i,f in enumerate(self.page(pos,n)) if f[2]==at),None)
            if match is not None:
                offset=match//80*80
        if offset>=row[7]:
            raise ValueError('Page outside the selected results')
        values=[]
        for first,_,pos,n in pages:
            if first+4000<=offset:
                continue
            values.extend(self.page(pos,n)[max(0,offset-first):][:80-len(values)])
            if len(values)==80:
                break
        return values,offset,offset+80 if offset+80<row[7] else None

    def variants(self, imports):
        if self.objects[0][0]=='entEntityTemplate':
            groups = {}
            for path,_,at,_,kind,value,i in self.fields(0):
                match = re.fullmatch(r'(appearances\[\d+\])\.(name|appearanceName|appearanceResource)',path)
                if not match:
                    continue
                slot,part=match.groups()
                entry=groups.setdefault(slot,dict(chunk=0,path=slot,offset=at,name=None,value=None))
                if part=='appearanceResource' and kind=='import':
                    entry.update(imports[i],path=path,offset=at)
                elif part in ('name','appearanceName') and kind=='scalar':
                    entry['name' if part=='name' else 'value']=value
            return list(groups.values())
        if self.objects[0][0] in ('appearanceAppearanceResource','CMesh'):
            return [dict(chunk=target,path=path,offset=self.objects[target][4],name=self.objects[target][1],
                         value=self.objects[target][0],owner=0,handleOffset=at)
                    for target,owner,path,at in self.handles if owner==0 and re.fullmatch(r'appearances\[\d+\]',path)]
        return []


def _imports(reader,key,selected):
    entries = reader.db.execute("""SELECT pos,dst FROM edges INDEXED BY by_source
        WHERE src=? AND sid=? AND ordinal=? AND label='h'""",
        (key,selected['sid'],selected['ordinal']))
    return {i:dict(importIndex=i,target=dst) for i,dst in entries}


def _field(reader, row, imports):
    path,typ,at,size,kind,value,idx=row
    result=dict(path=path,type=typ,offset=at,size=size,kind=kind,value=value)
    if kind=='import':
        if idx not in imports:
            raise ValueError('No matching header import')
        result.update(imports[idx],targetName=reader.name(imports[idx]['target']))
    elif kind in ('handle','buffer'):
        result['chunk' if kind=='handle' else 'buffer']=idx
    return result


def _page(values, offset, length, at=None):
    if at is not None:
        found = next((i for i,f in enumerate(values) if (f['offset'] if isinstance(f,dict) else f[2])==at),None)
        if found is not None:
            offset=(found//length)*length
    if offset and offset>=len(values):
        raise ValueError('Page outside the selected results')
    return values[offset:offset+length],offset,offset+length if offset+length<len(values) else None


def _report(page):
    lines=[page.get('name') or page['key'],page['catalog']+' · '+page['snapshot']]
    if page['reason']:
        lines.append(page['reason'])
    for copy in page['copies']:
        lines.append(f"Archive {copy['sid']} · {copy['source']} · row {copy['ordinal']} · {copy['root']} · {copy['status']}")
    if page['available']:
        obj=page['object']
        lines.extend(['',f"Object #{obj['index']} · {obj['type']} · {obj['name'] or 'unnamed'}",
                      f"{obj['fields']:,} fields · {obj['unknownBytes']:,} opaque bytes · offsets in decoded bytes"])
        for field in page['fields']:
            value=field.get('targetName') or field.get('target') or field['value']
            lines.append(f"{field['offset']:>10}  {field['path']}  [{field['type']}]  {value if value is not None else field['kind']}")
        if page['nextFieldOffset'] is not None:
            lines.append(f"More fields with --field-offset {page['nextFieldOffset']}")
        if page['variants']:
            lines.append(f"\n{len(page['variants']):,} appearance entries")
            for v in page['variants']:
                lines.append(f"  {v['name']} → {v['value']} · {v['path']} · object #{v['chunk']}")
        if page['compiled']:
            lines.append('\nCompiled objects · IDs are decimal')
            for c in page['compiled']:
                lines.append(f"  #{c['index']} · {c['type']} · {c.get('name') or 'unnamed'} · {c.get('id')} · {c['status']}")
    return '\n'.join(lines)+'\n'


def structure(reader,home,key,*,sid=None,ordinal=None,chunk=0,q='',offset=0,fieldOffset=0,
              byteOffset=None,compiledOffset=0):
    key=typed(key)
    catalog,snapshot=reader.info['id'],reader.info['snapshot']
    if (sid is None)!=(ordinal is None) or len(q)>256 or any(
            i is not None and not 0<=i<=2**32-1 for i in (sid,ordinal,chunk,offset,fieldOffset,byteOffset,compiledOffset)):
        raise ValueError('Supply sid and ordinal together, with nonnegative positions and a short filter')
    folder,coverage=publication(home,catalog,snapshot)
    page=dict(catalog=catalog,snapshot=snapshot,key=key,name=reader.name(key),coverage=coverage,
              copies=[],available=False,selected=None,chunks=[],fields=[],compiled=[],incoming=[],
              variants=[],buffers=[],embedded=[],reason=None,media=False,offset=offset,
              nextOffset=None,fieldOffset=fieldOffset,nextFieldOffset=None,matches=0,object=None,
              compiledOffset=compiledOffset,nextCompiledOffset=None,compiledReferences=[],typeInfo=None)
    def finish(reason=None):
        page.update(reason=reason)
        return dict(page,report=_report(page))
    if not folder:
        return finish('No structure index for this snapshot.')
    with closing(open_readonly(folder/'index.sqlite')) as index:
        copies=page['copies']=list(_copies(reader,key,index))
        if not copies:
            return finish('No physical copy in this build. Check referring fields for evidence.')
        if sid is None and len(copies)>1:
            return finish('Choose an archive copy. Multiple providers share this resource ID.')
        selected=next((r for r in copies if sid is None or (r['sid'],r['ordinal'])==(sid,ordinal)),None)
        if selected is None:
            raise ValueError('Unknown provider or object')
        if selected['status']=='failed':
            page['selected']=selected
            return finish('The stored copy could not be read during the inspection. Its references remain unknown.')
        if chunk>=selected['chunks']:
            raise ValueError('Unknown provider or object')
        page['selected']=selected
        sid,ordinal=selected['sid'],selected['ordinal']
        if selected['status']=='container':
            media=read_media(home,catalog,snapshot,sid,ordinal)
            if not media or media['key']!=key:
                return finish('No matching container index for this archive entry.')
            selected.update(root=media['root'],fields=len(media['fields']),status=media['status'])
            item=dict(index=0,type=media['root'],name=None,fields=selected['fields'])
            choices=[item] if q.casefold() in item['type'].casefold() else []
            fields,start,more=_page(media['fields'],fieldOffset,80,byteOffset)
            page.update(available=True,media=True,chunks=choices,matches=len(choices),fields=fields,
                        fieldOffset=start,nextFieldOffset=more,object=dict(item,offset=0,size=media['size'],
                        parent=None,flags=None,status=media['status'],unknownBytes=media['unknownBytes']))
            return finish(media['reason'])
        data=Objects(folder,index,selected)
    imports=_imports(reader,key,selected)
    if len(imports)!=selected['imports']:
        raise ValueError('Header and object import counts disagree')
    choices=[dict(index=i,type=c[0],name=c[1],fields=c[7]) for i,c in enumerate(data.objects)
             if not q or q.casefold() in (c[0]+' '+(c[1] or '')).casefold()]
    chunks,start,more=_page(choices,offset,60)
    row=data.objects[chunk]
    obj=dict(index=chunk,type=row[0],name=row[1],flags=row[2],parent=row[3],offset=row[4],size=row[5],
             unknownBytes=row[6],fields=row[7],status='partial' if row[6] or row[15] else 'mapped',
             tailSha256=row[11],tailOffset=row[12],template=row[13],crc32=f'{row[14]:08x}',opaque=row[15])
    fields,fieldStart,moreFields=data.field_page(chunk,fieldOffset,byteOffset)
    variants=data.variants(imports)
    for v in variants:
        if 'target' in v:
            v['targetName']=reader.name(v['target'])
    page.update(available=True,object=obj,chunks=chunks,offset=start,nextOffset=more,matches=len(choices),
                fields=[_field(reader,f,imports) for f in fields],fieldOffset=fieldStart,nextFieldOffset=moreFields,
                incoming=[dict(chunk=owner,path=path,offset=at) for dest,owner,path,at in data.handles if dest==chunk],
                buffers=[dict(index=i,storedIndex=b[1],offset=b[2],size=b[3],rawSize=b[4],flags=b[0],
                              digest=f'CRC32 {b[5]:08x}') for i,b in enumerate(data.buffers)],
                embedded=[dict(importIndex=i,chunk=owner,pathHash=h) for i,owner,h in data.embedded],
                typeInfo=describe_type(row[0],home),variants=variants)
    if selected['root'] in ('entEntityTemplate','appearanceAppearanceResource'):
        pack=read_compiled(home,catalog,snapshot,sid,ordinal,chunk,limit=200,offset=compiledOffset)
        page.update(compiled=pack['compiled'],compiledReferences=pack['references'],
                    compiledDetails=pack,nextCompiledOffset=pack.get('nextOffset'))
    return finish()


def exact(choices, name):
    """Keep collisions visible. Omitted/default selections require separate evidence."""
    matched=[entry for entry in choices if entry.get('name')==name and name]
    if len(matched)!=1:
        return dict(status='ambiguous' if matched else 'missing',matches=matched)
    return dict(status='exact',matches=matched)


def variant(reader, home, key, name, sid=None, ordinal=None):
    if not isinstance(name,str) or not 0<len(name)<=1024:
        raise ValueError('Supply an exact, non-empty appearance name')
    page=structure(reader,home,key,sid=sid,ordinal=ordinal)
    out=dict(catalog=page['catalog'],snapshot=page['snapshot'],key=page['key'],name=name,
             steps=[],scope='Exact serialized names only. Inheritance and runtime selection remain unknown.')
    while True:
        step=dict(key=page['key'],provider=page['selected'],requested=name)
        out['steps'].append(step)
        if not page['available']:
            step.update(copies=page['copies'],reason=page['reason'])
            return dict(out,status='ambiguous' if len(page['copies'])>1 else 'unavailable')
        root=page['selected']['root']
        if root not in ('entEntityTemplate','appearanceAppearanceResource','CMesh'):
            return dict(out,status='unsupported')
        step.update(exact(page['variants'],name))
        if step['status']!='exact':
            return dict(out,status=step['status'])
        selected=step['matches'][0]
        if root!='entEntityTemplate':
            return dict(out,status='exact',target=page['key'],chunk=selected['chunk'])
        if not selected.get('target') or not selected.get('value'):
            return dict(out,status='incomplete')
        name=selected['value']
        page=structure(reader,home,selected['target'])
        if page['available'] and page['selected']['root']!='appearanceAppearanceResource':
            return dict(out,status='unexpected-type')


def bindings(reader,home,key,cursor=None):
    key=typed(key)
    catalog,snapshot=reader.info['id'],reader.info['snapshot']
    folder,coverage=publication(home,catalog,snapshot)
    found=[]
    page=dict(key=key,catalog=catalog,snapshot=snapshot,matches=found,nextCursor=None)
    if not folder:
        return dict(page,reason='No structure index for this snapshot.')
    scope=fingerprint([snapshot,key,coverage['generation']])[:16]
    mode,first,skip='h',0,0
    if cursor:
        parts=re.fullmatch(scope+r'-(h|p|w|n|t)-([0-9]{1,12})-([0-9]{1,9})',str(cursor))
        if not parts:
            raise ValueError('Invalid or stale binding cursor')
        mode,first,skip=parts[1],int(parts[2]),int(parts[3])
    if mode=='h':
        rows=reader.db.execute("""SELECT e.rowid,e.src,e.sid,e.ordinal,e.pos,i.sha
            FROM edges e INDEXED BY by_target JOIN inspections i ON i.sid=e.sid AND i.ordinal=e.ordinal
            WHERE e.dst=? AND e.label='h' AND e.rowid>=? ORDER BY e.rowid""",(key,first))
        with closing(open_readonly(folder/'index.sqlite')) as index:
            for rowid,src,sid,ordinal,pos,sha in rows:
                rec=_record(index,sha)
                if rec['bindings']:
                    path=folder/(str(rec['shard'])+'.bin')
                    refs=frame(path,rec['refs'],rec['meta']-rec['refs'])
                    for i,(slot,chunk,name,at,typ) in enumerate(refs):
                        if slot!=pos or (rowid==first and i<skip):
                            continue
                        if len(found)==50:
                            return dict(page,nextCursor=f'{scope}-h-{rowid}-{i}')
                        found.append(dict(source=src,sourceName=reader.name(src),sid=sid,ordinal=ordinal,
                                          chunk=chunk,path=name,offset=at,type=typ,importIndex=slot,package=False))
        first=0
        if len(found)>=50:
            # The header phase filled the page and ran to completion. Depot keys
            # continue with the package phase on the next page; other namespaces
            # have no later phase, so this page is already complete.
            if key.startswith('depot:'):
                return dict(page,nextCursor=f'{scope}-p-0-0')
            return page
    if key.startswith('depot:') and mode in ('h','p'):
        packages=package_users(home,catalog,snapshot,key,limit=max(1,50-len(found)),offset=first)
        page['packageStatus']=packages['status']
        for ref in packages['references']:
            found.append(dict(source=ref['k'],sourceName=reader.name(ref['k']),sid=ref['sid'],
                              ordinal=ref['ordinal'],chunk=ref['chunk'],path=ref['field'],offset=ref['offset'],
                              type=ref['type'],importIndex=ref['import'],package=True,buffer=ref['buffer'],
                              objectIndex=ref['index'],objectType=ref['objectType'],id=ref['id'],
                              compiledOffset=ref.get('referenceIndex',0)//200*200))
        if packages.get('nextOffset') is not None:
            return dict(page,nextCursor=f"{scope}-p-{packages['nextOffset']}-0")
    if key.startswith('depot:') and mode in ('h','p','w') and coverage['world'].get('smart'):
        from .world import smart_users
        extra,more=smart_users(reader,home,key,first if mode=='w' else 0,skip if mode=='w' else 0,50-len(found))
        found.extend(extra)
        if more:
            return dict(page,nextCursor=f'{scope}-w-{more[0]}-{more[1]}')
    if key.startswith('depot:') and key!='depot:0':
        from .world import sector_users
        for stream in ('n','t'):
            if stream=='n' and (mode=='t' or not coverage['world'].get('nodes')):
                continue
            if stream=='t' and not (home/'structures/tail-uses.sqlite').is_file():
                continue
            extra,more=sector_users(reader,home,key,stream,first if mode==stream else 0,50-len(found))
            found.extend(extra)
            if more is not None:
                return dict(page,nextCursor=f'{scope}-{stream}-{more}-0')
    return page
