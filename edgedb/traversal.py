"""Shortest-first enumeration with small, snapshot-bound continuation records.

Each pass emits only routes of one exact length. This permits a depth-first
stack of row positions instead of a queue as wide as the whole graph.
Prefixes revisited on the next pass count against the new work budget.
"""
from base64 import urlsafe_b64encode, b64decode
from dataclasses import asdict, dataclass, field
from functools import lru_cache
import json
from time import monotonic

from .storage import fingerprint

MAX_DEPTH = 64
MAX_ROW = (1 << 63) - 1


@dataclass
class Position:
    level: int = 1
    offsets: list = field(default_factory=lambda: [0])
    examined: int = 0
    found: int = 0
    cycles: int = 0
    cycle: list = field(default_factory=list)
    branches: int = 0
    sample: list = field(default_factory=list)

    def advance(self):
        self.level += 1
        self.offsets = [0]
        self.branches = 0
        self.sample = []

    def encode(self, scope):
        # No game names, filesystem paths, server sessions or writable catalogs.
        data = asdict(self)
        raw = json.dumps(data, separators=(',', ':')).encode()
        return urlsafe_b64encode(raw).decode() + '.' + fingerprint([scope,data])

    @classmethod
    def resume(cls, token, scope, depth):
        if token is None:
            return cls()
        try:
            if not isinstance(token,str) or not 1 <= len(token) <= 6144:
                raise ValueError()
            blob, _ = token.split('.')
            raw = b64decode(blob, altchars=b'-_', validate=True)
            pos = cls(**json.loads(raw))
            if pos.encode(scope) != token:
                raise ValueError()
            def integer(value):
                return type(value) is int and 0 <= value <= MAX_ROW
            if (not all(integer(n) for n in (pos.level, pos.examined, pos.found, pos.cycles, pos.branches))
                    or not 1 <= pos.level <= MAX_DEPTH
                    or any(type(rows) is not list or len(rows) > pos.level or not all(map(integer,rows))
                           for rows in (pos.offsets,pos.sample,pos.cycle))
                    or not all(pos.offsets[:-1]) or bool(pos.sample) != bool(pos.branches)
                    or bool(pos.cycle) != bool(pos.cycles)
                    or not (pos.offsets or pos.branches)):
                raise ValueError()
        except (ValueError,TypeError,RecursionError,OverflowError):
            raise ValueError('Invalid continuation or a different catalog, snapshot, route or scenario') from None
        if depth < pos.level or (not pos.offsets and depth <= pos.level):
            raise ValueError('Increase the depth to continue this path search')
        if not pos.offsets:
            pos.advance()
        return pos


def search(reader, start, end, depth, direction, applicable, budget, limit,
           continuation, cancelled, timeout_ms):
    if (not all(type(n) is int for n in (depth,budget,limit,timeout_ms))
            or not (1 <= depth <= MAX_DEPTH and 1 <= budget <= 5000 and 1 <= limit <= 100
                    and 1 <= timeout_ms <= 30000)):
        raise ValueError('Expected depth 1–64, budget 1–5000, limit 1–100 and timeout 1–30000 ms')
    if direction not in ('uses','usedBy') or type(applicable) is not bool:
        raise ValueError('Expected uses or usedBy and a Boolean applicability filter')
    deadline = monotonic() + timeout_ms / 1000
    db = reader.db

    def over_page(key, col):
        return db.execute('SELECT 1 FROM edges WHERE '+col+'=? LIMIT 1 OFFSET 200',
                          (key,)).fetchone() is not None
    src, dst = ('src','dst') if direction == 'uses' else ('dst','src')
    flipped = over_page(start,src) and not over_page(end,dst)
    if flipped:
        src, dst = dst, src
    origin, goal = (end,start) if flipped else (start,end)
    traversal = 'uses' if src == 'src' else 'usedBy'
    scope = ['routes-v1',reader.info['id'],reader.info['snapshot'],reader.scenario,reader.profile,
             start,end,direction,applicable,traversal]
    pos = Position.resume(continuation,scope,depth)
    initial = (pos.examined,pos.cycles)
    results = []
    # Hydrate full names and evidence only for actual paths and witnesses.
    @lru_cache(256)
    def edge(rowid):
        row = db.execute('SELECT rowid,* FROM edges WHERE rowid=?',(rowid,)).fetchone()
        if row is None:
            raise ValueError('Unknown continuation position')
        return reader._edge(row)

    @lru_cache(512)
    def can_expand(key):
        return db.execute(f'SELECT 1 FROM edges WHERE {src}=? LIMIT 1',(key,)).fetchone() is not None

    def walk_keys(rowids):
        keys = [origin]
        for rowid in rowids:
            arc = edge(rowid)
            a, b = arc['source'], arc['target']
            if src == 'dst':
                a,b = b,a
            if a != keys[-1]:
                raise ValueError('Continuation no longer matches the graph')
            keys.append(b)
        return keys

    def neighbors(key, after):
        # Indexed, lazy SQLite cursors keep high-degree nodes pageable with
        # at most one active statement per level, independent of fan-out.
        return db.execute(f'SELECT rowid,{dst} FROM edges WHERE {src}=? AND rowid>? ORDER BY rowid',
                          (key,after))

    keys = walk_keys(pos.offsets[:-1])
    if len(set(keys)) != len(keys) or goal in keys[1:]:
        raise ValueError('Invalid continuation branch')
    stack = [neighbors(k,offset) for k,offset in zip(keys,pos.offsets,strict=True)]
    reason = None
    while True:
        if not stack:
            if not pos.branches:
                break
            if pos.level == depth:
                reason = 'depth'
                break
            pos.advance()
            keys = [origin]
            stack.append(neighbors(origin,0))
        if cancelled and cancelled():
            reason = 'cancelled'
            break
        if monotonic() >= deadline and pos.examined > initial[0]:
            reason = 'time'
            break
        candidate = next(stack[-1],None)
        if candidate is None:
            stack.pop().close()
            keys.pop()
            pos.offsets.pop()
            continue
        # Look ahead without advancing the saved row position. A stop on
        # the last occurrence of a node should not add a phantom result page.
        if len(results) >= limit:
            reason = 'results'
            break
        if pos.examined - initial[0] >= budget:
            reason = 'budget'
            break
        rowid, other = candidate
        pos.examined += 1
        pos.offsets[-1] = rowid
        if applicable and reader.info['kind']=='fixture' and edge(rowid)['condition']=='false':
            continue
        if other in keys:
            if len(keys) == pos.level:
                pos.cycles += 1
                if not pos.cycle:
                    pos.cycle = pos.offsets.copy()
            continue
        if other == goal:
            if len(keys) == pos.level:
                route = [edge(i) for i in pos.offsets]
                if flipped:
                    route.reverse()
                states = {arc['condition'] for arc in route}
                condition = 'false' if 'false' in states else 'unknown' if 'unknown' in states else 'true'
                results.append(dict(edges=route, condition=condition))
                pos.found += 1
            continue
        if len(keys) == pos.level:
            if can_expand(other):
                pos.branches += 1
                if not pos.sample:
                    pos.sample = pos.offsets.copy()
        else:
            keys.append(other)
            pos.offsets.append(0)
            stack.append(neighbors(other,0))

    for cursor in stack:
        cursor.close()
    token = pos.encode(scope) if reason and not (reason == 'depth' and depth == MAX_DEPTH) else None
    pending = dict(depth=pos.level,branches=pos.branches,active=keys,
                   example=walk_keys(pos.sample) if pos.sample else [])
    return dict(reader.context(),start=start,end=end,direction=direction,applicable=applicable,
                depth=depth,paths=results,examined=pos.examined-initial[0],cycles=pos.cycles-initial[1],
                totalPaths=pos.found,totalExamined=pos.examined,totalCycles=pos.cycles,
                traversal=traversal,searchedFrom=origin,cycleWitness=[edge(i) for i in pos.cycle],
                pending=pending,truncated=bool(reason),limits=[reason] if reason else [],nextCursor=token)


def shortest(reader,start,end,direction='uses',applicable=False):
    """One shortest simple path, without a hop ceiling. CLI only, linear memory."""
    from collections import deque
    if direction not in ('uses','usedBy') or type(applicable) is not bool:
        raise ValueError('Invalid search mode')
    src,dst=('src','dst') if direction=='uses' else ('dst','src')
    db=reader.db
    queue=deque([start])
    parents={start:None}
    checks=0
    def edge(rowid):
        return reader._edge(db.execute('SELECT rowid,* FROM edges WHERE rowid=?',(rowid,)).fetchone())
    if not reader.known(start) or not reader.known(end):
        raise ValueError('Unknown path endpoint')
    while queue and end not in parents:
        head=queue.popleft()
        for i,node in db.execute(f'SELECT rowid,{dst} FROM edges WHERE {src}=? ORDER BY rowid',(head,)):
            checks+=1
            if node in parents:
                continue
            if applicable and reader.info['kind']=='fixture' and edge(i)['condition']=='false':
                continue
            parents[node]=(head,i)
            if node==end:
                break
            queue.append(node)
    route=[]
    if end in parents:
        node=end
        while node!=start:
            node,i=parents[node]
            route.append(edge(i))
        route.reverse()
    flags={r['condition'] for r in route}
    condition='false' if 'false' in flags else 'unknown' if 'unknown' in flags else 'true'
    return dict(reader.context(),start=start,end=end,direction=direction,applicable=applicable,
                examined=checks,visited=len(parents),found=end in parents,edges=route,
                condition=condition if end in parents else None)
