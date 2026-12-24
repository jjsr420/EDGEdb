"""Pinned read API for sector placements, compact node payloads and smart objects."""
from contextlib import closing
import json
from struct import pack as pack_word, unpack as unpack_word

from .query import typed
from .smart import VERSION, ROOT_TYPE, GROUPS, KINDS, require, unpack
from .sector_nodes import node_summary, read_nodes, node_users
from .sector_tails import tail_summary, read_tails
from .storage import open_readonly

SECTOR='worldStreamingSector'
LIMIT=40
LABELS={'smart':'Compiled smart objects','points':'Point properties and transforms',
        'properties':'Property dictionary','clips':'Extracted animation transforms',
        'rigs':'Rig and animation-set overrides','paths':'Verified depot paths',
        'nodes':'Sector placements','tails':'Sector object data','links':'Sector and smart-object links'}
SCOPE=('The point sequence is inferred from the serialized IDs and matching lengths. '
       'A stored reachability flag or animation is not evidence of live AI behavior.')


def smart_summary(home,catalog,snapshot,generation):
    path=home/'structures/smart.sqlite'
    if path.is_file():
        with closing(open_readonly(path)) as db:
            r=db.execute('SELECT summary FROM catalogs WHERE catalog=? AND snapshot=? AND generation=? AND version=?',
                         (catalog,snapshot,generation,VERSION)).fetchone()
            return json.loads(r[0]) if r else {}
    return {}


def summary(home,catalog,snapshot,generation):
    values={'smart':smart_summary(home,catalog,snapshot,generation),
            'nodes':node_summary(home,catalog,snapshot),'tails':tail_summary(home,catalog,snapshot)}
    return {k:v for k,v in values.items() if v and v.get('generation',generation)==generation}


def prop_entry(key, item, index, owner):
    out=dict(item,index=index,chunk=owner,type='gameSmartObjectPropertyDictionaryPropertyEntry',
             propertyId=int(key),title=item.get('animationName','Unnamed point'))
    if 'type' in item:
        out['pointType']=item['type']
    if 'sourceAnimset' in item:
        out['target']='depot:'+item['sourceAnimset']
    return out


def point_rows(data, chunk, offset):
    nodes=[n for n in data['smart'] if chunk is None or chunk==n['chunk']]
    total=sum(n['pointCount'] for n in nodes)
    rows=[]
    skipped=0
    for node in nodes:
        count=node['pointCount']
        if offset>=skipped+count:
            skipped+=count
            continue
        ids=data['patterns'][node['pattern']]
        seq=data['sequences'].get(str(node['sequenceId']))
        for i in range(max(0,offset-skipped),count):
            pid=ids[i]
            prop=data['properties'].get(str(pid))
            item=dict(index=node['pointStart']+i,chunk=node['chunk'],type='gameSmartObjectPoint',
                      nodeIndex=node['index'],pointIndex=i,offset=node['propertyOffset']+2*i,size=2,
                      propertyId=pid,property=prop,sequenceId=node['sequenceId'],
                      sequenceLengthMatches=node['sequenceLengthMatches'],propertyOwner=data['owners']['propertyDictionary'],
                      transformOwner=data['owners']['transformDictionary'],
                      sequenceOwner=data['owners']['transformSequenceDictionary'])
            if prop:
                item['title']=prop.get('animationName','Unnamed point')
                if 'sourceAnimset' in prop:
                    item['target']='depot:'+prop['sourceAnimset']
            if seq and node['sequenceLengthMatches']:
                tid=seq['sequence'][i]
                item.update(transformId=tid,transformOffset=seq['sequenceOffset']+2*i,
                            transform=data['positions'].get(str(tid)))
            rows.append(item)
            if len(rows)>=LIMIT:
                return total,rows
        skipped+=count
    return total,rows


def smart_page(reader,home,selected,group,offset,chunk):
    with closing(open_readonly(home/'structures/smart.sqlite')) as db:
        r=db.execute("""SELECT m.sha,m.data,m.stats FROM owners o JOIN maps m ON m.sha=o.sha
            WHERE catalog=? AND sid=? AND ordinal=?""",
            (reader.info['id'],selected['sid'],selected['ordinal'])).fetchone()
        require(r and r['sha']==selected['sha'],'Smart record mismatch')
        data=unpack(r['data'])
        stats=json.loads(r['stats'])
    if group=='points':
        total,rows=point_rows(data,chunk,offset)
    else:
        source=data[group]
        if group=='properties':
            source=[prop_entry(k,val,i,data['owners']['propertyDictionary'])
                    for i,(k,val) in enumerate(source.items())]
        if chunk is not None:
            source=[r for r in source if r['chunk']==chunk]
        total=len(source)
        rows=source[offset:offset+LIMIT]
        if group=='smart':
            for row in rows:
                role={'cover':'Cover','shooting':'Shooting spot','other':'Smart object'}[KINDS[row['type']]]
                row['title']=f"{role} #{row['index']} · {row['pointCount']} points"
                row.pop('pattern')
    return dict(status='decoded',reason=SCOPE,summary=stats,offset=offset,total=total,rows=rows,
                nextOffset=offset+LIMIT if offset+LIMIT<total else None,version=VERSION)


def link_page(reader,home,selected,key,offset,chunk):
    inbound=selected['root']==ROOT_TYPE
    params=(reader.info['id'],key) if inbound else (reader.info['id'],selected['sid'],selected['ordinal'])
    sql='catalog=? AND target=?' if inbound else 'catalog=? AND sid=? AND ordinal=?'
    if chunk is not None:
        sql+=' AND chunk=?'
        params+= (chunk,)
    rows=[]
    with closing(open_readonly(home/'structures/smart.sqlite')) as db:
        total=db.execute('SELECT count(*) FROM links WHERE '+sql,params).fetchone()[0]
        records=db.execute('SELECT * FROM links WHERE '+sql+' ORDER BY sid,ordinal,chunk,offset LIMIT ? OFFSET ?',
                           (*params,LIMIT,offset))
        for i,ref in enumerate(records,offset):
            target=ref['k'] if inbound else ref['target']
            label=reader.name(target)
            rows.append(dict(index=i,chunk=ref['chunk'],type='worldCompiledSmartObjectsNode',offset=ref['offset'],
                             size=2,importIndex=ref['slot'],title=label.split('\\')[-1] if label else target,
                             field=ref['field'],target=target,targetName=label,sid=ref['sid'],ordinal=ref['ordinal'],
                             direction='inbound' if inbound else 'outbound'))
    return dict(status='decoded',total=total,rows=rows,offset=offset,version=VERSION,
                reason='The chunk, byte, source archive and row identify the sector field. The target ID may have multiple copies.',
                summary=dict(sectorFields=total),nextOffset=offset+LIMIT if offset+LIMIT<total else None)


def smart_users(reader,home,target,first,skip,space):
    """Return hash-field locations. The cursor points into a physical source, then into its field list."""
    matches=[]
    with closing(open_readonly(home/'structures/smart.sqlite')) as db:
        rows=db.execute("""SELECT o.rowid_alias AS ownerId,o.k,o.sid,o.ordinal,u.payload
             FROM uses u JOIN maps m ON u.id=m.id
             JOIN (SELECT *, (sid*1000000+ordinal) AS rowid_alias FROM owners INDEXED BY files) o ON o.sha=m.sha
             WHERE u.target=? AND o.catalog=? AND o.rowid_alias>=? ORDER BY ownerId""",
             (target,reader.info['id'],first))
        for owner,src,sid,ordinal,blob in rows:
            for i,(group,entry,chunk,at,path) in enumerate(unpack(blob)):
                if owner==first and i<skip:
                    continue
                if len(matches)==space:
                    return matches,(owner,i)
                matches.append(dict(source=src,sourceName=reader.name(src),sid=sid,ordinal=ordinal,chunk=chunk,
                                    offset=at,path=path,type='ResourcePath' if group=='smart' else 'Uint64',
                                    package=False,worldGroup=group,worldOffset=entry//LIMIT*LIMIT,worldEntry=entry))
    return matches,None


def sector_users(reader,home,key,mode,first,space):
    if mode=='n':
        query=node_users
        group='nodes'
    else:
        from .sector_tails import tail_users as query
        group='tails'
    page=query(home,reader.info['id'],reader.info['snapshot'],key,offset=first,limit=max(1,space))
    if not page or not page.get('matches'):
        return [],None
    if not space:
        return [],first
    matches=[dict(source=r['k'],sourceName=reader.name(r['k']),sid=r['sid'],ordinal=r['ordinal'],
                  chunk=r['chunk'],offset=r['offset'],path=r['field'],type=r['type'],package=False,
                  worldGroup=group,worldOffset=r['index']//LIMIT*LIMIT,worldEntry=r['index'])
             for r in page['matches']]
    return matches,page['nextOffset']


def _workspots(page,home,catalog,snapshot,generation,sid,ordinal):
    path=home/'structures/workspots.sqlite'
    entries=[x for x in page['rows'] if x['type']=='AITrafficWorkspotCompiled' and x['role']=='unresolved']
    if not entries or not path.is_file():
        return
    with closing(open_readonly(path)) as db:
        if not db.execute('SELECT 1 FROM metadata WHERE catalog=? AND snapshot=? AND generation=?',
                          (catalog,snapshot,generation)).fetchone():
            return
        for item in entries:
            w=db.execute('SELECT * FROM words WHERE catalog=? AND sid=? AND ordinal=? AND chunk=?',
                         (catalog,sid,ordinal,item['chunk'])).fetchone()
            require(w is not None,'Missing workspot metadata')
            values=item['values']
            values['objectStart']=w['start']
            if item['offset']==w['start']+32:
                values.update(wordAt32=w['word32'],wordAt36=w['word36'])
            else:
                require(item['offset'] in (w['start'],w['start']+3),'Unexpected raw data interval')
                value=unpack_word('<f',pack_word('<I',w['word0']))[0]
                values.update(wordAt0=w['word0'],asFloat=value,wordAt4=w['word4'])
            values['trafficParents']=[dict(targetChunk=parent,record=idx,offset=at,
                                           handleRecord=handle,handleOffset=pos)
                                      for parent,idx,at,handle,pos in json.loads(w['parents'])]
            values['interpretation']='Full record words shown for comparison. Their meaning is unknown.'


def _clip_examples(home,generation,catalog):
    path=home/'structures/clip-examples.json'
    if not path.is_file():
        return {}
    lookup=json.loads(path.read_text('utf8'))
    if lookup['generation']!=generation or lookup['version']!=VERSION:
        return {}
    return lookup['catalogs'].get(catalog,{})


def text_page(page):
    def readable(value):
        return json.dumps(value,ensure_ascii=False,separators=(', ', ' = ')) if isinstance(value,(dict,list)) else str(value)
    lines=[LABELS[page['group']],page.get('name') or page['key'],page['catalog']+' · '+page['snapshot'],
           f"Archive {page['sid']} · row {page['ordinal']} · {page['total']:,} records",
           page.get('reason') or '', 'Locations use '+page['coordinateSpace']+'.']
    for row in page['rows']:
        label=row.get('title') or row['type']
        lines.extend(['',f"#{row['index']} · {label} · object {row['chunk']} · byte {row['offset']}"])
        for k,v in row.items():
            if k not in ('title','index','offset','chunk'):
                lines.append(f'  {k} = {readable(v)}')
    if page.get('nextOffset') is not None:
        lines.append(f"\nMore records with --offset {page['nextOffset']}")
    return '\n'.join(lines)+'\n'


def world(reader,home,key,*,group=None,sid=None,ordinal=None,chunk=None,offset=0):
    from .structures import publication,_copies
    key=typed(key)
    require((sid is None)==(ordinal is None) and
            all(i is None or 0<=i<2**32 for i in (sid,ordinal,chunk,offset)),'Invalid copy or page')
    catalog,snapshot=reader.info['id'],reader.info['snapshot']
    folder,coverage=publication(home,catalog,snapshot)
    require(folder is not None,'No matching structural index')
    with closing(open_readonly(folder/'index.sqlite')) as db:
        copies=list(_copies(reader,key,db))
    require(copies and (sid is not None or len(copies)==1),'Choose one physical copy using structure first')
    selected=next((p for p in copies if sid is None or (p['sid'],p['ordinal'])==(sid,ordinal)),None)
    require(selected and selected['root'] in (ROOT_TYPE,SECTOR),'Expected a compiled smart resource or sector copy')
    sid,ordinal=selected['sid'],selected['ordinal']
    smart=selected['root']==ROOT_TYPE
    group=group or ('smart' if smart else 'nodes')
    require(group=='links' or group in (GROUPS if smart else ('nodes','tails')),'Wrong record group for this file')
    slot=group if group in ('nodes','tails') else 'smart'
    require(coverage.get('world',{}).get(slot),'No matching world index for this snapshot')
    if group=='links':
        page=link_page(reader,home,selected,key,offset,chunk)
    elif smart:
        page=smart_page(reader,home,selected,group,offset,chunk)
    else:
        action=read_nodes if group=='nodes' else read_tails
        page=action(home,catalog,snapshot,sid,ordinal,offset=offset,limit=LIMIT,chunk=chunk)
        require(page is not None and page.get('key',key)==key and page.get('sha256',selected['sha'])==selected['sha']
                and page['summary'].get('headerSha',selected['sha'])==selected['sha'],'Sector record mismatch')
        if group=='tails':
            _workspots(page,home,catalog,snapshot,coverage['generation'],sid,ordinal)
    require(not offset or offset<page['total'],'Page outside the selected group')
    candidates=None
    for row in page['rows']:
        if group in ('properties','points'):
            prop=row if group=='properties' else row.get('property') or {}
            if prop.get('clipCandidates')==[]:
                if candidates is None:
                    candidates=_clip_examples(home,coverage['generation'],catalog)
                pair=prop['sourceAnimset']+'/'+prop.get('animationName',row.get('title',''))
                if pair in candidates:
                    row['externalCandidate']=dict(candidates[pair],
                        evidence='Same animation name and source set in another file. Runtime selection unknown.')
        if group=='nodes' and row.get('externalTarget'):
            row['target']=row['externalTarget']
        if row.get('target') and group!='tails':
            count=reader.db.execute('SELECT count(*) FROM providers WHERE k=?',(row['target'],)).fetchone()[0]
            row['targetProviders']=count
            row['targetStatus']='absent' if not count else 'multiple' if count>1 else 'present'
            if not row.get('targetName'):
                row['targetName']=reader.name(row['target'])
            if group=='smart':
                row['evidence']='Optional identifier. An unmatched value alone does not prove a missing file.'
        if group=='rigs':
            for ref in row['animationSets']+row['overrides']:
                ref['targetName']=reader.name(ref['target'])
    space={'nodes':'decoded nodeData buffer bytes','links':'decoded sector first segment bytes'}.get(
        group,'decoded first segment bytes')
    page.update(catalog=catalog,snapshot=snapshot,key=key,group=group,name=reader.name(key),
                generation=coverage['generation'],sid=sid,ordinal=ordinal,chunk=chunk,coordinateSpace=space)
    from .traffic import enrich_traffic
    enrich_traffic(home,catalog,snapshot,coverage['generation'],sid,ordinal,group,page['rows'])
    for row in page['rows']:
        if row.get('traffic') and row.get('type')=='AITrafficWorkspotCompiled' and 'interpretation' in row['values']:
            row['values']['interpretation']='See traffic for the global node ID and inferred distance. Zero words remain uninterpreted.'
    return dict(page,report=text_page(page))
