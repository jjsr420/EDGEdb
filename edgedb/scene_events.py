"""Read the scene event study and replay stored entry paths for individual uses."""
from contextlib import closing
from functools import lru_cache
import json
import zlib

from .repairs import FOLDER, PLAN
from .storage import open_readonly


# The first predicate selects target IDs. The second selects individual uses.
# In particular an ID with a primary connection can also have unbound rows.
FILTERS = {
    '': ('1', '1'),
    'linked': ('primaryRows>0 OR additional>0', 'event IS NOT NULL'),
    'unlinked': ('primaryRows=0 AND additional=0', 'event IS NULL'),
    'primary': ('primaryRows>0', "role='primary'"),
    'additional': ('additional>0', "role='additional'"),
    'only': ('onlyLipsync>0', "role='additional'"),
    'unbound': ("mode='unbound'", "role='unbound'"),
    'noLine': ("mode='no assigned line'", "role='no assigned line'"),
}
ALIASES = {'all':'', 'withEvent':'linked', 'noEvent':'unlinked',
           'extraSpeaker':'additional', 'extra':'additional', 'onlyLip':'only',
           'no assigned line':'noLine', 'none':'noLine'}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _route(scene, event_chunk, hosts):
    """A single entry witness, followed by the handles from host to event."""
    host = next((h for h in hosts if h[2]), None)
    _require(host is not None, 'Missing reachable scene event host')
    chunk, node_id, _, path = host
    route = []
    visited = set()
    while chunk is not None:
        key = str(chunk)
        _require(chunk not in visited and key in scene['routes'] and key in scene['nodes'],
                 'Broken scene route')
        visited.add(chunk)
        src, entry, at = scene['routes'][key]
        _require((src is None) == (entry is not None) and at is not None, 'Broken entry point')
        route.append(dict(chunk=chunk, id=scene['nodes'][key], fromChunk=src, at=at))
        chunk = src
    route.reverse()
    _require(route and route[-1]['id'] == node_id, 'Wrong scene graph destination')
    start = dict(index=entry, field=f'entryPoints[{entry}].nodeId.id', at=route[0]['at'],
                 chunk=route[0]['chunk'], id=route[0]['id'])
    handles = []
    dst = event_chunk
    for src, field, at in path:
        handles.append(dict(chunk=src, field=field, at=at, target=dst))
        dst = src
    _require(dst == host[0], 'Wrong scene host handle')
    return start, route, list(reversed(handles))


def _proof(row, data, lines):
    actor = str(row['actor'])
    result = dict(actors=[dict(array=a, at=b) for a,b in data['actors'].get(actor, [])],
                  line=None, event=None, role=None, roleByte=None, entry=None, node=None,
                  route=None, handles=None)
    if row['line'] is None:
        _require(row['role']=='no assigned line' and row['event'] is None, 'Missing assigned line')
        return result
    line = lines.get(row['line'])
    _require(line is not None and line[3] == row['ruid'], 'Wrong scene line')
    _, index, item, ruid, speaker, mask, at, _ = line
    result['line'] = dict(index=index, item=item, ruid=ruid, speaker=speaker, mask=mask,
                          field=f'screenplayStore.lines[{index}].itemId.id', at=at)
    if row['role'] != 'additional':
        _require(speaker == actor, 'Wrong primary speaker')
    if row['event'] is None:
        _require(row['role']=='unbound', 'Missing event index')
        return result
    j = row['event']
    _require(0 <= j < len(data['events']), 'Event outside scene')
    chunk, cls, field, item_id, event_at, hosts = data['events'][j]
    _require(item_id == item and (cls,field) in (('scnDialogLineEvent','screenplayLineId'),
                                                 ('scnChoiceNode','customPersistentLine')),
             'Event does not reference this line')
    props = data['properties'].get(str(chunk), {})
    if row['role'] == 'additional':
        ref = f"additionalSpeakers.speakers[{row['extraIndex']}].actorId.id"
        _require(props.get(ref) == [actor, row['actorByte']], 'Different additional actor')
        result['role'], result['roleByte'] = props.get('additionalSpeakers.role', ['unspecified', None])
    else:
        _require(row['role']=='primary', 'Unexpected event role')
        result['role'] = 'primary'
    entry, route, handles = _route(data, chunk, hosts)
    result.update(entry=entry, route=route, node=route[-1], handles=handles,
                  event=dict(index=j, chunk=chunk, type=cls, field=field+'.id', item=item_id,
                             at=event_at, hosts=len(hosts), properties=props))
    return result


def _details(db, header, result, kind, q, limit, offset):
    cat, key = header['catalog'], result['k']
    rows = []
    total = 0
    with (closing(open_readonly(FOLDER/'close-lines.sqlite')) as owners,
          closing(open_readonly(FOLDER/'trace-scene-events.sqlite')) as events):
        pin = owners.execute('SELECT snapshot FROM pin WHERE cat=?', (cat,)).fetchone()
        _require(pin and pin[0]==header['snapshot'], 'Stale scene owners')

        @lru_cache(8)
        def owner(sid, ordinal):
            info = owners.execute("SELECT k,path,sha FROM owner WHERE cat=? AND sid=? AND ordinal=? AND mode='scene'",
                                  (cat,sid,ordinal)).fetchone()
            _require(info is not None, 'Missing scene owner')
            return dict(info, sid=sid, ordinal=ordinal)

        @lru_cache(2)
        def scene(sha):
            blob = events.execute('SELECT blob FROM scenes WHERE sha=? AND version=?',
                                  (sha,header['version'])).fetchone()
            _require(blob is not None, 'Missing or outdated scene evidence')
            data = json.loads(zlib.decompress(blob[0]))
            return data, {x[1]:x for x in data['items'] if x[0]=='lines'}

        # IDs can have both unspecified and OnlyLipsync uses. Check the stored
        # property before counting or paging. No new index or write is needed.
        sql = 'SELECT * FROM uses WHERE cat=? AND k=? AND '+FILTERS[kind][1]+' ORDER BY rowid'
        query = q.casefold()
        for r in db.execute(sql, (cat,key)):
            source = owner(r['sid'],r['ordinal'])
            _require(source['k']==r['src'], 'Wrong scene owner')
            if query and not any(query in (v or '').casefold() for v in
                                 (result['k'],result['path'],r['src'],source['path'],r['ruid'])):
                continue
            proof = None
            if kind=='only':
                proof = _proof(r, *scene(source['sha']))
                if proof['role']!='OnlyLipsync':
                    continue
            if offset <= total < offset+limit:
                rows.append(dict(r, scene=source, proof=proof or _proof(r, *scene(source['sha']))))
            total += 1
        if kind=='only' and not query:
            _require(total == result['onlyLipsync'], 'Different count of lip-sync-only speakers')
    return dict(header, classification=result, rows=rows, total=total)


def search_events(header, q, key, kind, limit, offset):
    """Page missing animation IDs, or page uses for one ID in its physical scenes."""
    kind = ALIASES.get(kind,kind)
    if kind not in FILTERS:
        raise ValueError('Choose linked, unlinked, primary, additional, only, unbound or noLine')
    cat = header['catalog']
    report = json.loads((PLAN/'trace-scenes.json').read_bytes())
    info = report['catalogs'][cat]
    _require(report['generation']==header['generation'] and info['snapshot']==header['snapshot'],
             'Stale scene event report')
    header = dict(header, version=report['version'], kind=kind, limit=limit, offset=offset)
    with closing(open_readonly(FOLDER/'trace-scenes.sqlite')) as db:
        counts = info['counts']
        for table, name in [('classification','ids'), ('uses','useRows')]:
            n = db.execute('SELECT count(*) FROM '+table+' WHERE cat=?',(cat,)).fetchone()[0]
            _require(n == counts[name], 'Stale scene '+table)
        if key:
            row = db.execute('SELECT * FROM classification WHERE cat=? AND k=?',(cat,key)).fetchone()
            if not row:
                raise ValueError('Unknown missing scene animation ID')
            return _details(db, header, dict(row), kind, q, limit, offset)
        sql = ' FROM classification WHERE cat=? AND ('+FILTERS[kind][0]+')'
        params = [cat]
        if q:
            sql += ' AND (instr(k,?) OR instr(lower(path),lower(?)))'
            params.extend((q,q))
        total = db.execute('SELECT count(*)'+sql,params).fetchone()[0]
        rows = db.execute('SELECT *'+sql+' ORDER BY k LIMIT ? OFFSET ?',(*params,limit,offset))
        return dict(header, total=total, rows=[dict(r) for r in rows])
