"""Build a read-only EDGEdb call graph for two v14 final.redscripts stock caches."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import argparse
import json
import sqlite3
import sys
from uuid import uuid4
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.names import depot_id
from edgedb.storage import HOME, current
from edgedb.storage import open_readonly as open_readonly
from edgedb.storage import exclusive
from tools.index_packages import ROOTS, DEST
from tools.p4_scripts_reader import Bundle, check, uint, SHORT, CALL

VERSION = 'p4-scripts-1'
DB = DEST/'p4-scripts.sqlite'
REPORT = ROOT/'planning/p4-scripts.json'
DDL = """
CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE symbol(cat TEXT,id INTEGER,kind TEXT,name TEXT,owner TEXT,signature TEXT,
    native INTEGER,at INTEGER,parent INTEGER,base INTEGER,callback INTEGER,flags INTEGER,
    source TEXT,line INTEGER,body INTEGER,end INTEGER,typeId INTEGER,
    PRIMARY KEY(cat,id)) WITHOUT ROWID;
CREATE TABLE site(cat TEXT,src INTEGER,at INTEGER,kind TEXT,name TEXT,line INTEGER,evidence TEXT,
    receiver INTEGER,matches INTEGER,retained INTEGER,role TEXT,outerSite INTEGER,pc INTEGER,
    PRIMARY KEY(cat,at)) WITHOUT ROWID;
CREATE TABLE candidate(cat TEXT,at INTEGER,dst INTEGER,PRIMARY KEY(cat,at,dst)) WITHOUT ROWID;
CREATE TABLE access(cat TEXT,src INTEGER,at INTEGER,field INTEGER,access TEXT,outerSite INTEGER,
    PRIMARY KEY(cat,at)) WITHOUT ROWID;
CREATE TABLE literal(cat TEXT,src INTEGER,at INTEGER,kind TEXT,name TEXT,key TEXT,outerSite INTEGER,
    PRIMARY KEY(cat,at)) WITHOUT ROWID;
"""
INDEXES = """
CREATE INDEX owner_member ON symbol(cat,parent,id);
CREATE INDEX inherited ON symbol(cat,base,id);
CREATE INDEX symbol_kind ON symbol(cat,kind,id);
CREATE INDEX symbol_name ON symbol(cat,name,id);
CREATE INDEX calls_by_src ON site(cat,src,at);
CREATE INDEX calls_by_dst ON candidate(cat,dst,at);
CREATE INDEX access_by_src ON access(cat,src,at);
CREATE INDEX access_by_id ON access(cat,field,at);
CREATE INDEX literals_by_src ON literal(cat,src,at);
CREATE INDEX literals_by_key ON literal(cat,kind,key,src);
"""


def classify(name, owner):
    """Label dispatch and registration patterns. A name match never creates a callback edge."""
    short = name.partition(';')[0]
    if short.startswith(('Unregister','RemoveListener','Unsubscribe')):
        return 'unsubscription'
    if short.startswith(('Register','AddListener','Subscribe','ListenFor')) and (
            any(t in short for t in ('Callback','Listener','Event','Input','Observer')) or short.startswith(('Subscribe','ListenFor'))):
        return 'subscription'
    if short.startswith(('QueueEvent','QueueRequest','SendEvent','DispatchEvent','DelayEvent','BroadcastEvent','FireEvent','CallEvent','SendToEntity')):
        return 'dispatch'
    if owner in ('TweakDBID','CName','ResRef') and short.startswith(('Create','Append','FromString')):
        return 'constructed'
    if short.startswith(('StringToName','StringToTDBID','StringToTweakDBID','TDBIDAppend','OperatorAdd;TweakDBID')):
        return 'constructed'
    return ''


class Resolution:
    def __init__(self, bundle):
        self.b = bundle
        self.syms = bundle.symbols
        self.ancestors = {}
        self.cache = {}
        for key in bundle.classes.values():
            chain = []
            k = key
            while k:
                check(k not in chain, 'Cycle in class hierarchy')
                chain.append(k)
                k = self.syms[k].base
            self.ancestors[key] = tuple(chain)

    def resolve(self, name, receiver):
        key = name, receiver
        if key not in self.cache:
            all_ids = self.b.dispatch.get(name, [])
            kept = all_ids
            evidence = 'Compiled dispatch key only. Receiver unresolved.'
            if receiver:
                # A child may inherit its nearest ancestor's implementation or replace it.
                chain = self.ancestors[receiver]
                nearest = next((x for x in chain if any(self.syms[i].parent == x for i in all_ids)), None)
                narrowed = [i for i in all_ids if self.syms[i].parent == nearest or
                            receiver in self.ancestors[self.syms[i].parent]]
                if narrowed:
                    kept = narrowed
                    evidence = f'{self.syms[receiver].name} · nearest declaration and overrides in the receiver subtree.'
                else:
                    evidence = 'No hierarchy match. Kept all declarations with this compiled dispatch key.'
            self.cache[key] = (kept, evidence, len(all_ids))
        return self.cache[key]

    def receiver(self, f, ops, start, current, resolved):
        if start is None:
            return f.parent if not f.flags & 1 else 0, 'Implicit self'
        j = start+1
        while j < current and ops[j][0] in (99,100,102,103):
            j += 1
        op, at, pc = ops[j]
        d = self.b.data
        if op == 50:
            return f.parent, 'Explicit self'
        if op == 90:
            return uint(d,at+1), 'Cast'
        if op in (24,25,26,40,93):
            typ = uint(d, at+1)
            if op != 93:
                typ = self.syms[typ].type
            kind = {24:'Local',25:'Parameter',26:'Field',40:'Struct field',93:'Variant'}[op]
        elif op in (36,37):
            types = {self.syms[k].type for k in resolved[at]}
            typ = next(iter(types)) if len(types) == 1 else 0
            kind = 'Call return'
        else:
            return 0, 'Complex receiver'
        typ = self.syms[typ].name.removeprefix('wref:').removeprefix('ref:')
        return self.b.classes.get(typ,0), kind


def symbol_rows(cat, b, c):
    for s in b.symbols[1:]:
        c['definitions'] += 1
        native = bool(s.flags & 16) if s.tag == 5 else s.tag in (1,8) and bool(s.flags & 1)
        cb = s.tag == 5 and bool(s.flags & 64)
        if s.tag == 1:
            c['classes'] += 1
        elif s.tag == 5:
            c['functions'] += 1
            c['nativeFunctions'] += int(native)
            c['overrides'] += int(bool(s.base))
            c['callbacks'] += int(cb)
        elif s.tag == 8:
            c['fields'] += 1
        elif s.tag == 9:
            c['sourceFiles'] += 1
        yield (cat,s.id,s.owner_kind,s.name,b.symbols[s.parent].name,s.signature,native,s.at,s.parent,s.base,cb,
               s.flags,b.symbols[s.source].name,s.line,s.body,s.end,s.type)


def populate(db, cat, data):
    b = Bundle(data)
    d = b.data
    syms = b.symbols
    res = Resolution(b)
    c = Counter()
    db.executemany('INSERT INTO symbol VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',symbol_rows(cat,b,c))
    print(cat, 'symbols', c, flush=True)
    c.update(tweakNames=len(b.tweaks), resourceNames=len(b.resources))
    for f, ops in b.bodies():
        c['bodies'] += 1
        c['instructions'] += len(ops)
        stack = []
        contexts = {}
        resolved = {}
        for i,(op,at,pc) in enumerate(ops):
            outer = stack[-1][0] if stack else None
            if op == 41:
                contexts[pc+SHORT(d,at+1)[0]+3] = i
            elif op in (36,37):
                delta, line, key, _ = CALL(d,at+1)
                end = pc+delta+3
                receiver = 0
                if op == 36:
                    mode = 'direct'
                    check(0 < key < len(syms) and syms[key].tag == 5, 'Bad direct target')
                    ids = [key]
                    evidence = 'Direct function index in bytecode.'
                    matches = 1
                    name = syms[key].name
                    c['nativeDirect'] += int(bool(syms[key].flags & 16))
                else:
                    mode = 'virtual'
                    name = b.names[key]
                    receiver, basis = res.receiver(f,ops,contexts.get(end),i,resolved)
                    ids, evidence, matches = res.resolve(name,receiver)
                    evidence = basis + ' · ' + evidence
                    c['ambiguous'] += int(len(ids)>1)
                    c['withoutCandidates'] += int(not ids)
                    c['typedReceiver'] += int(bool(receiver))
                    c['narrowed'] += int(matches>len(ids))
                resolved[at] = ids
                c[mode] += 1
                c['candidateLinks'] += len(ids)
                owner = syms[syms[ids[0]].parent].name if len(ids)==1 else ''
                role = classify(name,owner)
                if role:
                    c[dict(dispatch='dispatches',subscription='subscriptions',unsubscription='unsubscriptions',
                           constructed='constructedNames')[role]] += 1
                stack.append((at,end))
                db.execute('INSERT INTO site VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           (cat,f.id,at,mode,name,line,evidence,receiver,matches,len(ids),role,outer,pc))
                db.executemany('INSERT INTO candidate VALUES(?,?,?)',((cat,at,i) for i in ids))
            elif op == 38:
                check(stack and stack.pop()[1] == pc+1, f'Call argument boundary at {at}')
            elif op in (26,40):
                field = uint(d,at+1)
                check(syms[field].tag == 8,'Field operand')
                # In prefix form an assignment's first operand is its destination. Also
                # detect an explicitly scoped destination when Context ends on this field.
                context = contexts.get(pc+9)
                write = (i and ops[i-1][0] == 22) or (context and ops[context-1][0] == 22)
                mode = 'write' if write else 'read candidate'
                c['fieldUses'] += 1
                c['writes' if write else 'readCandidates'] += 1
                db.execute('INSERT INTO access VALUES(?,?,?,?,?,?)',(cat,f.id,at,field,mode,outer))
            elif op in (14,17,18):
                n = uint(d,at+1)
                if op == 17:
                    name = b.tweaks[n]
                    buf = name.encode()
                    key = str(zlib.crc32(buf) + (len(buf)<<32))
                    kind = 'tweak'
                elif op == 18:
                    name = b.resources[n]
                    key = depot_id(name)
                    kind = 'resource'
                else:
                    name = b.names[n]
                    key = None
                    kind = 'cname'
                c[kind+'Uses'] += 1
                db.execute('INSERT INTO literal VALUES(?,?,?,?,?,?,?)',(cat,f.id,at,kind,name,key,outer))
        check(not stack,'Open invocation')
    print(cat, 'pass', c, flush=True)
    return dict(c)


def pins():
    active = json.loads((DEST/'current.json').read_bytes())
    meta = dict(version=VERSION, generation=active['generation'])
    for cat,root in ROOTS.items():
        meta[cat] = active['catalogs'][cat]['snapshot']
        check(current(HOME, cat).stem == cat+'-'+meta[cat], 'Different active snapshot')
        meta[cat+'Sha256'] = sha256((root/'r6/cache/final.redscripts').read_bytes()).hexdigest()
    return meta


def build():
    stage = DB.with_name('p4-scripts-'+uuid4().hex+'.sqlite')
    meta = pins()
    counts = {}
    with closing(sqlite3.connect(stage)) as db:
        db.executescript('PRAGMA synchronous=OFF; PRAGMA journal_mode=OFF; PRAGMA temp_store=MEMORY;' + DDL)
        for cat,root in ROOTS.items():
            data = (root/'r6/cache/final.redscripts').read_bytes()
            check(sha256(data).hexdigest() == meta[cat+'Sha256'], 'Source changed during scan')
            counts[cat] = json.dumps(populate(db,cat,data),sort_keys=True)
        db.executescript(INDEXES)
        db.executemany('INSERT INTO metadata VALUES(?,?)', [*meta.items(), *((k+'Counts',v) for k,v in counts.items())])
        db.commit()
        check(db.execute('PRAGMA quick_check').fetchone()[0] == 'ok','Corrupt graph')
    check(pins() == meta,'Stock changed before publication')
    stage.replace(DB)



def verify():
    from edgedb.p4_scripts import graph, site
    meta = pins()
    result = dict(version=VERSION,generation=meta['generation'],catalogs={},
        scope='Stock final.redscripts only. Static calls, receiver-compatible alternatives and typed literals.',
        limits=['Native behavior is outside the bundle.',
                'A callback, listener or event name does not prove delivery.',
                'Receiver inference is conservative. Unresolved expressions retain every dispatch-key declaration.',
                'Fields outside provable assignment destinations may be read or used as mutable arguments.'])
    for cat,root in ROOTS.items():
        with graph(cat) as (db,receipt):
            stored = dict(db.execute('SELECT key,value FROM metadata'))
            check(all(stored[k] == v for k,v in meta.items()),'Outdated script source')
            counts = json.loads(stored[cat+'Counts'])
            totals = db.execute("""SELECT count(*),sum(retained),sum(retained>1),sum(kind='direct' AND retained<>1),
                sum(retained=0) FROM site WHERE cat=?""",(cat,)).fetchone()
            check(tuple(totals)==(counts['direct']+counts['virtual'],counts['candidateLinks'],counts['ambiguous'],0,
                                  counts['withoutCandidates']),'Dispatch totals disagree')
            check(counts['fieldUses'] == counts['writes']+counts['readCandidates'],'Field partition')
            check(db.execute('SELECT count(*) FROM candidate WHERE cat=?',(cat,)).fetchone()[0] == counts['candidateLinks'],
                  'Candidate count')
            check(not db.execute("""SELECT 1 FROM site t WHERE t.cat=? AND t.retained<>(SELECT count(*)
                    FROM candidate c WHERE c.cat=t.cat AND c.at=t.at) LIMIT 1""",(cat,)).fetchone(),'Candidate list')
            src = (root/'r6/cache/final.redscripts').read_bytes()
            examples = {}
            for mode,method,call in [('direct','ActionOn;GameObject','ProcessAction;GameObject'),
                                     ('virtual','ApplyStatusEffect;GameInstance','GetCount;GameInstanceEntityID')]:
                row = db.execute("""SELECT t.* FROM symbol s JOIN site t ON t.src=s.id AND t.cat=s.cat
                    WHERE s.cat=? AND s.owner='ApplyStatusEffectEffector' AND s.name=? AND t.name=?
                    AND t.kind=? ORDER BY t.at LIMIT 1""",(cat,method,call,mode)).fetchone()
                check(row is not None,'Missing script control')
                example = site(db,cat,row)
                from edgedb.p4_scripts import _row
                example['caller'] = _row(db.execute('SELECT * FROM symbol WHERE cat=? AND id=?',(cat,row['src'])).fetchone())
                targets = example['candidates']
                at = row['at']
                if mode == 'direct':
                    check(len(targets)==1 and src[at]==36 and uint(src,at+5)==targets[0]['id'],'Direct operand mismatch')
                else:
                    check(src[at]==37 and len(targets)==2 and {s['owner'] for s in targets} ==
                          {'ApplyStatusEffectEffector','ApplyStatusEffectBasedOnStatEffector'},'Override set')
                    # Re-read the bytecode operand against the CName table, independently of the resolver.
                    idx = uint(src,at+5)
                    begin = uint(src,32)+uint(src,uint(src,44)+idx*4)
                    check(src[begin:src.index(0,begin)].decode()==call,'Dispatch-key operand mismatch')
                examples[mode]=example
            result['catalogs'][cat] = dict(receipt,counts=counts,examples=examples,file='r6/cache/final.redscripts')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--build', action='store_true', help='Replace graph after validation')
    actions.add_argument('--check', action='store_true', help='Require the current JSON and both cache fingerprints')
    actions.add_argument('--search')
    actions.add_argument('--detail',type=int)
    parser.add_argument('--catalog',choices=ROOTS,default='stock251')
    parser.add_argument('--offset',type=int,default=0)
    parser.add_argument('--limit',type=int,default=50)
    opts = parser.parse_args()
    if opts.search is not None or opts.detail is not None:
        from edgedb.p4_scripts import search,detail
        print(json.dumps(detail(opts.catalog,opts.detail,opts.limit,opts.offset) if opts.detail is not None
                         else search(opts.catalog,opts.search,opts.limit,opts.offset),indent=2))
        return
    with exclusive(DEST,'p4-scripts'):
        if opts.build:
            build()
        result = verify()
        if opts.check:
            check(result == json.loads(REPORT.read_bytes()),'Stale script receipt')
        else:
            stage = REPORT.with_suffix('.stage.json')
            stage.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
            stage.replace(REPORT)
        print('Both script caches and direct / virtual control signatures verified.')


if __name__ == '__main__':
    main()
