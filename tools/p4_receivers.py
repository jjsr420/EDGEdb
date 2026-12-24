"""Account for every competing receiver, typed path and boundary in the two script bundles."""
from collections import Counter,defaultdict
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import argparse,json,sqlite3,sys,struct

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_execution import (DB as PRIOR,REPORT as BASELINE,PRIOR as CONTEXT,DISPATCH,
    ROOTS,DEST,graph,pins,check,Body,Unknown,Bundle,Resolution,classes,compact,local_source,
    SHORT,uint,open_readonly,exclusive,code)
from tools.p4_context import argument_slices
from tools.p4_dispatch import typename
from tools.p4_records import TARGET as RECORDS, DB as EQUIPMENT
from edgedb.gameplay import flat_info,identifier

DB=DEST/'p4-receivers.sqlite'
REPORT=ROOT/'planning/p4-receivers.json'
VERSION='p4-receivers-1'
DDL="""
create table metadata(key text primary key,value text);
create table ledger(cat text,src integer,at integer,owner text,method text,name text,basis text,state text,
  prior integer,best integer,reason text,proof text,original text,dispatch text,local text,available text,
  previous integer,receiver text,reviewed integer,primary key(cat,at)) without rowid;
create table route(cat text,src integer,at integer,kind text,caller integer,site integer,retained integer,
  ids text,reason text,proof text);
create table cohort(cat text,id integer,members text,primary key(cat,id)) without rowid;
create table method(cat text,id integer,owner text,name text,native integer,constant integer,body integer,
  primary key(cat,id)) without rowid;
create table boundary(cat text,src integer,at integer,owner text,method text,name text,basis text,state text,
  prior integer,best integer,reason text,proof text,primary key(cat,state,at)) without rowid;
"""
INDEXES="""
create index state_idx on ledger(cat,state,at);
create index enclosing on ledger(cat,src,at);
create index by_call on route(cat,at,retained);
create index by_function on route(cat,src,retained);
create index incoming on route(cat,caller,retained);
create index by_method on boundary(cat,src,state,at);
"""


def constant_bool(body):
    # Require the complete body, including its terminator. A fragment could be conditional.
    if body==bytes((39,19,0)):
        return True
    if body==bytes((39,20,0)):
        return False


def outcomes(ids,constants):
    """Unknown/native methods remain eligible for both Boolean outcomes."""
    return {label:[k for k in ids if constants.get(k) is not (not value)]
            for label,value in [('whenTrue',True),('whenFalse',False)]}


def signature(b,k):
    f=b.symbols[k]
    return b.symbols[f.parent].name,f.name


def unique_implementation(group,owners,anc):
    """Map every concrete type to all declarations at its nearest implementing ancestor."""
    result=defaultdict(set)
    for t in group:
        owner=next((a for a in anc[t] if a in owners),None)
        if owner is None:
            result[None].add(t)
        else:
            for k in owners[owner]:
                result[k].add(t)
    return result


def jumps(body):
    for op,a,pc in body.ops:
        if op in (28,29):
            yield None
        elif op in (31,32,33,41):
            yield (pc,pc+3+SHORT(body.d,a+1)[0])
        elif op==34:
            for n in (3,5):
                yield (pc,pc+n+SHORT(body.d,a+n-2)[0])


def closed_interval(body,first,last):
    """No switch, jump into the interval or backward re-entry into a later instruction."""
    start=body.ops[first][2]
    end=body.ops[last][2]
    for jump in jumps(body):
        if jump is None:
            return False
        pc,target=jump
        if start<target<=end and (pc<start or pc>=target):
            return False
    return True


class Review:
    def __init__(self,cat,b,out,src,ctx,disp,prior):
        self.cat,self.b,self.out,self.src,self.ctx,self.disp,self.old=cat,b,out,src,ctx,disp,prior
        self.sy=b.symbols
        self.anc=Resolution(b).ancestors
        self.desc=defaultdict(set)
        for t,chain in self.anc.items():
            for k in chain:
                self.desc[k].add(t)
        self.c=Counter(conflicts=0,uncovered=0,addedSites=0,addedSingles=0)
        self.rows={r['at']:r for r in ctx.execute('select * from site where cat=?',(cat,))}
        self.virtual=defaultdict(list)
        for at,dst in disp.execute("select at,dst from target where cat=? and kind='virtual' order by at,dst",(cat,)):
            self.virtual[at].append(dst)
        self.orig=defaultdict(list)
        for at,k in src.execute("select c.at,c.dst from candidate c join site t using(cat,at) where c.cat=? and t.kind='virtual' order by c.at,c.dst",(cat,)):
            if at in self.rows:
                self.orig[at].append(k)
        self.local={at:json.loads(r['ids']) for at,r in self.rows.items()}
        self.frames=defaultdict(list)
        self.chains=defaultdict(list)
        self.incoming=defaultdict(list)
        self.events=defaultdict(list)
        for r in ctx.execute('select * from frame where cat=? order by at,site,mode',(cat,)):
            self.frames[r['at']].append(r)
        for r in prior.execute('select * from chain where cat=? order by rowid',(cat,)):
            self.chains[r['at']].append(r)
        for r in ctx.execute("select * from event where cat=? and kind='dispatch' order by at",(cat,)):
            for handler in json.loads(r['proof']).get('aligned',[]):
                self.events[handler].append(r)
        for a,src,dst in prior.execute('select at,src,dst from edge where cat=? order by at,dst',(cat,)):
            self.incoming[dst].append((src,a))
        self.constants={}
        self.groups={}
        self.nextid=0
        self.body=lru_cache(maxsize=256)(self.body)
        self.partition=lru_cache(maxsize=16384)(self.partition)
        self.group=lru_cache(maxsize=8192)(self.group)
        self.returns=lru_cache(maxsize=8192)(self.returns)
        self.safe_arg=lru_cache(maxsize=2048)(self.safe_arg)

    def body(self,k):
        f=self.sy[k]
        ops=code(self.b.data,f.body,f.end,uint(self.b.data,f.body-4))
        return Body(self.b,f,ops,self.virtual),{a:i for i,(_,a,_) in enumerate(ops)}

    def group(self,types):
        return frozenset().union(*(self.desc[t] for t in types))

    def term_classes(self,t):
        ids=tuple(classes(t,self.b))
        return frozenset(ids) if t.source=='new' else self.group(ids)

    def partition(self,ids):
        owners=defaultdict(set)
        for k in ids:
            owners[self.sy[k].parent].add(k)
        roots=[k for k in owners if not any(j in owners for j in self.anc[k][1:])]
        return unique_implementation(self.group(tuple(roots)),owners,self.anc)

    def choices(self,ids,group):
        if not group:
            return list(ids)
        mapping=self.partition(tuple(ids))
        result=[k for k in ids if not group.isdisjoint(mapping[k])]
        if result and group<=set().union(*(mapping[k] for k in result)):
            return result
        return list(ids)

    def type_group(self,names):
        ids=tuple(self.b.classes.get(typename(t)) for t in names)
        if not ids or not all(ids):
            return frozenset()
        return self.group(ids)

    def save_group(self,members):
        key=frozenset(members)
        if key not in self.groups:
            self.nextid+=1
            self.groups[key]=self.nextid
            self.out.execute('insert into cohort values(?,?,?)',(self.cat,self.nextid,compact(sorted(self.sy[x].name for x in key))))
        return self.groups[key]

    def symbol_info(self):
        def rows():
            for s in self.sy:
                if s.tag!=5:
                    continue
                const=constant_bool(self.b.data[s.body:s.end]) if s.body and s.end-s.body==3 and self.sy[s.type].name=='Bool' else None
                if const is not None:
                    self.constants[s.id]=const
                yield (self.cat,s.id,*signature(self.b,s.id),int(bool(s.flags&16)),const,s.body)
        self.out.executemany('insert into method values(?,?,?,?,?,?,?)',rows())
        self.c['constantMethods']=len(self.constants)

    def safe_arg(self,src):
        body,_=self.body(src)
        reads=set()
        for i,(op,a,_) in enumerate(body.ops):
            if op not in (36,37):
                continue
            ids=[uint(body.d,a+5)] if op==36 else self.virtual.get(a,[])
            if not ids:
                continue
            try:
                for n,(start,stop,t) in enumerate(argument_slices(body,i)):
                    if t.source not in ('parameter','local') or stop!=start+1:
                        continue
                    if all(n<len(self.sy[k].parameters) and not self.sy[self.sy[k].parameters[n]].flags&2 and
                           not self.sy[self.sy[self.sy[k].parameters[n]].type].name.startswith('script_ref:') for k in ids):
                        reads.add(t.at)
            except (Unknown,KeyError):
                pass
        return reads

    def read_only(self,body,i):
        if i==0:
            return False
        j=i-1
        while j>0 and body.ops[j][0] in (99,100):
            j-=1
        prev=body.ops[j][0]
        if prev in (86,87,90,39,42,45):
            return True
        if prev==41 and i+1<len(body.ops) and body.ops[i+1][0] in (36,37):
            return body.end(j)==body.end(i+1)
        return body.ops[i][1] in self.safe_arg(body.f.id)

    def source(self,body,loc,t):
        """Single dominating assignment or a parameter with all earlier uses proven read-only."""
        idx=loc[t.at]
        op=body.ops[idx][0]
        if op not in (24,25) or t.source not in ('local','parameter'):
            return
        k=uint(body.d,t.at+1)
        seen=[]
        for i in range(idx-1,-1,-1):
            opcode,a,_=body.ops[i]
            if opcode!=op or uint(body.d,a+1)!=k:
                continue
            if op==24 and i and body.ops[i-1][0]==22:
                if not closed_interval(body,i-1,idx):
                    return
                try:
                    rhs,stop=body.read(i+1)
                except Unknown:
                    return
                if stop>idx:
                    return
                return rhs,dict(local=t.proof(),assignment=body.ops[i-1][1],assigned=rhs.proof(),priorReads=seen)
            if not self.read_only(body,i):
                return
            seen.append(a)
        if op==25 and not self.sy[k].flags&2 and k in body.f.parameters and closed_interval(body,0,idx):
            return body.f.parameters.index(k),dict(parameter=t.proof(),priorReads=seen)

    def returns(self,k):
        """Union across all explicit return expressions. Unknown bodies keep the declared type."""
        f=self.sy[k]
        declared=self.type_group((self.sy[f.type].name,))
        if not declared or not f.body:
            return declared,[]
        body,_=self.body(k)
        group=set()
        proof=[]
        for i,(op,a,_) in enumerate(body.ops):
            if op!=39:
                continue
            if i+1>=len(body.ops):
                return declared,[]
            if body.ops[i+1][0]==1:
                proof.append(dict(at=a,source='null'))
                continue
            try:
                t,_=body.read(i+1)
            except Unknown:
                return declared,[]
            possible=self.term_classes(t)
            if not possible or not possible<=declared:
                return declared,[]
            group.update(possible)
            proof.append(t.proof())
        return (frozenset(group),proof) if group and group<declared else (declared,[])

    def result_type(self,body,loc,t,scope=None):
        if t.source not in ('call result','scoped call result'):
            return self.term_classes(t),{}
        i=loc[t.at]
        if t.source=='scoped call result':
            if body.ops[i][0]!=41:
                return self.term_classes(t),{}
            try:
                _,j=body.read(i+1)
            except Unknown:
                return self.term_classes(t),{}
            if j>=len(body.ops) or body.ops[j][0] not in (36,37) or body.end(i)!=body.end(j):
                return self.term_classes(t),{}
            i=j
        op,a,_=body.ops[i]
        ids=[uint(body.d,a+5)] if op==36 else self.virtual.get(a,[])
        fact=dict(resultSite=a)
        if op==37:
            try:
                recv=body.receiver(i)
                possible=self.term_classes(recv)
                if recv.source in ('implicit self','self') and scope:
                    possible=scope
                elif recv.source in ('local','parameter'):
                    info=self.source(body,loc,recv)
                    if info and not isinstance(info[0],int):
                        possible=self.term_classes(info[0]) or possible
                        fact['operand']=info[1]
                ids=self.choices(ids,possible)
            except Unknown:
                pass
        result=set()
        proofs=[]
        for k in ids:
            actual,proof=self.returns(k)
            if not actual:
                return self.term_classes(t),{}
            result.update(actual)
            if proof:
                proofs.append(dict(id=k,returns=proof))
        return (frozenset(result),dict(fact,methods=ids,returns=proofs)) if result else (self.term_classes(t),{})

    def parameter(self,src,slot,proof,steps=()):
        if len(steps)>=4:
            return
        for caller,at in self.incoming[src]:
            if any(step['at']==at for step in steps):
                continue
            body,loc=self.body(caller)
            try:
                args=body.arguments(loc[at])
            except Unknown:
                continue
            if slot>=len(args):
                continue
            arg=args[slot]
            step=dict(caller=caller,at=at,dst=src,slot=slot,operand=arg.proof())
            trail=(step,)+steps
            v=self.source(body,loc,arg)
            if v:
                step['binding']=v[1]
                if type(v[0]) is int:
                    yield from self.parameter(caller,v[0],proof,trail)
                else:
                    arg=v[0]
            possible,trace=self.result_type(body,loc,arg)
            if possible:
                yield possible,dict(proof,steps=trail,returnEvidence=trace),caller,at

    def branch(self,body,loc,t,ids,possible):
        """Restrict a receiver inside the fall-through of a jump testing its constant method."""
        if t.source not in ('self','implicit self','parameter','local'):
            return
        pos=loc[t.at]
        for i,(op,a,pc) in enumerate(body.ops[:pos]):
            if op!=32 or i+1>=pos or body.end(i)<=body.ops[pos][2] or not closed_interval(body,i,pos):
                continue
            j=i+1
            negate=False
            if body.ops[j][0]==36 and self.sy[uint(body.d,body.ops[j][1]+5)].name=='OperatorLogicNot;Bool;Bool':
                negate=True
                j+=1
            if body.ops[j][0]==41:
                try:
                    _,j=body.read(j+1)
                except Unknown:
                    continue
            if j>=pos or body.ops[j][0]!=37 or body.end(j)>body.ops[pos][2]:
                continue
            try:
                earlier=body.receiver(j)
                if body.arguments(j):
                    continue
            except Unknown:
                continue
            if t.source in ('self','implicit self'):
                if earlier.source not in ('self','implicit self'):
                    continue
            elif earlier.source!=t.source or uint(body.d,t.at+1)!=uint(body.d,earlier.at+1):
                continue
            elif any(o in (24,25) and uint(body.d,b+1)==uint(body.d,t.at+1) and not self.read_only(body,n)
                     for n,(o,b,_) in enumerate(body.ops[j:pos],j)):
                continue
            guard_at=body.ops[j][1]
            guard_ids=self.virtual[guard_at]
            groups=self.partition(tuple(guard_ids))
            rejected={k for k in guard_ids if self.constants.get(k) is negate}
            if not rejected:
                continue
            # Remove only classes for which every possible declaration contradicts the taken branch.
            blocked=set().union(*(groups[k] for k in rejected))
            for k in set(guard_ids)-rejected:
                blocked.difference_update(groups[k])
            yield possible-blocked,dict(jump=a,condition=guard_at,required=not negate,
                                        contradictory=sorted(rejected),operand=earlier.proof())

    def novel(self,r,t,possible):
        at,src=r['at'],r['src']
        body,loc=self.body(src)
        for group,why in self.branch(body,loc,t,self.local[at],possible):
            yield 'branch',group,why,src,why['condition'],'The enclosing Boolean guard rejects constant implementations that contradict this branch.'
        if t.source in ('implicit self','self'):
            for event in self.events[src]:
                group=self.type_group(event['receiver'].split(', ')) & possible
                if group:
                    yield 'recipient',group,dict(receiver=event['receiver'],payload=event['argument']),event['src'],event['at'],(
                        'Conditional on this payload reaching the queued receiver itself. Other recipients remain possible.')
            return
        if t.source in ('local','parameter'):
            source=self.source(body,loc,t)
            if not source:
                return
            term,proof=source
            if type(term) is int:
                for group,data,caller,site in self.parameter(src,term,proof):
                    if group<=possible:
                        yield 'argument',group,data,caller,site,'Caller arguments reach the receiver through non-output parameters and verified read-only uses.'
                return
            group,data=self.result_type(body,loc,term)
            if group and group<=possible:
                yield 'assignment',group,dict(proof,result=data),src,proof['assignment'],'A dominating stack assignment supplies the receiver. All intervening uses tested as reads.'
            if term.source=='parameter':
                s=self.source(body,loc,term)
                if s and type(s[0]) is int:
                    for group,data,caller,site in self.parameter(src,s[0],dict(proof,parameter=s[1])):
                        if group<=possible:
                            yield 'argument',group,data,caller,site,'A non-output argument reaches a local receiver via a dominating assignment.'
        if t.source in ('call result','scoped call result'):
            group,why=self.result_type(body,loc,t)
            if group and group<=possible:
                yield 'return',group,why,src,t.at,'The union of declared or explicitly returned types bounds the nested receiver.'
            # Re-evaluate the result under previously verified receiver paths in the same method.
            site=why.get('resultSite')
            if site in self.rows and self.rows[site]['src']==src and self.rows[site]['basis'] in ('self','implicit self'):
                for chain in self.chains[site]:
                    path=json.loads(chain['steps'])
                    scope={self.b.classes[name] for name in json.loads(chain['classes'])}
                    group,why=self.result_type(body,loc,t,scope)
                    if group and group<=possible:
                        yield 'return path',group,dict(why,steps=path),path[0][0],path[0][1],(
                            'The same-object path bounds the inner virtual method. Every compatible return type is retained.')

    def audit_frame(self,r,t,possible):
        at=r['at']
        mode=r['mode']
        source=json.loads(r['proof'])
        if t.source=='parameter':
            actual=source.get('assigned',source)
            group=self.type_group(actual['types']) & possible
        else:
            group=self.type_group(r['receiver'].split(', '))
            if mode=='virtual':
                group=group.intersection(self.partition(tuple(self.virtual[r['site']]))[r['src']])
            if t.source=='call result':
                inner=source['returnSite']
                choices=self.choices(self.virtual[inner],group)
                if set(choices)!=set(source['implementations']):
                    return False,group
                group=self.type_group([self.sy[self.sy[k].type].name for k in choices])
            group=group & possible
        result=self.choices(self.local[at],group)
        return bool(group and set(result)==set(json.loads(r['ids']))),group

    def audit_chain(self,r):
        path=json.loads(r['steps'])
        scope=self.type_group(r['receiver'].split(', '))
        for i,(caller,at,dst) in enumerate(path):
            body,loc=self.body(caller)
            recv=body.receiver(loc[at])
            if i and recv.source not in ('self','implicit self'):
                return False,scope
            if i==0 and self.term_classes(recv)!=scope:
                return False,scope
            if body.d[at]==37:
                scope=scope & self.partition(tuple(self.virtual[at]))[dst]
            elif uint(body.d,at+5)==dst:
                scope=scope & self.desc[self.sy[dst].parent]
            else:
                return False,scope
        expected={self.b.classes[name] for name in json.loads(r['classes'])}
        ids=self.choices(self.local[r['at']],scope)
        return bool(scope==expected and set(ids)==set(json.loads(r['ids']))),scope

    def assess(self,r):
        at,src=r['at'],r['src']
        body,loc=self.body(src)
        t=body.receiver(loc[at])
        possible=self.term_classes(t)
        initial=self.orig[at]
        dispatch=self.virtual[at]
        current=self.local[at]
        self.c.update(sites=1,originalTargets=len(initial),priorTargets=len(dispatch),
                      dispatchExcluded=len(initial)-len(dispatch),localExcluded=len(dispatch)-len(current))
        check(set(current)<=set(dispatch)<=set(initial) and len(dispatch)>1,'Missing candidates')
        family=self.b.dispatch[self.sy[dispatch[0]].name]
        check(set(self.choices(initial,possible))==set(self.choices(family,possible))==set(dispatch),'Dispatch family conflict')
        proof=dict(receiver=t.proof(),assignment=json.loads(r['proof']))
        if len(current)<len(dispatch):
            source=local_source(body,t,loc[at])
            check(source and source[1]==proof['assignment']['assignment'],'Local identity')
            assigned=self.type_group(source[0].types) & possible
            check(set(self.choices(dispatch,assigned))==set(current),'Local type mismatch')
            self.c['auditedLocals']+=1
        mapping=self.partition(tuple(dispatch))
        buckets={k:mapping[k]&possible for k in dispatch}
        missing=possible-set().union(*buckets.values())
        unused=[k for k in dispatch if not buckets[k]]
        if missing or unused:
            self.c['uncovered']+=1
        available={k:dict(group=self.save_group(group),classes=len(group)) for k,group in buckets.items()}
        proof.update(classes=len(possible),uncovered=len(missing),unused=unused)
        if any(k in self.constants for k in current):
            proof['outcomes']=outcomes(current,self.constants)
            self.c['constantSites']+=1
            if len(set(self.constants[k] for k in current if k in self.constants))>1:
                self.c['outcomeSites']+=1
        self.c['nativeAlternatives']+=any(self.sy[k].flags&16 for k in current)
        count=0
        best=len(current)
        best_reason=r['evidence']
        seen=set()
        def record(kind,ids,msg,details,caller,site,group):
            nonlocal count,best,best_reason
            key=(kind,tuple(ids),caller,site,compact(details.get('steps',[])))
            if key in seen:
                return
            seen.add(key)
            check(ids and set(ids)<=set(current),'Out-of-family candidate')
            details['classGroup']=self.save_group(group)
            details['classCount']=len(group)
            self.out.execute('insert into route values(?,?,?,?,?,?,?,?,?,?)',
                (self.cat,src,at,kind,caller,site,len(ids),compact(ids),msg,compact(details)))
            count+=1
            if len(ids)<best:
                best=len(ids)
                best_reason=msg
        for previous in self.frames[at]:
            self.c['auditedFrames']+=1
            ok,group=self.audit_frame(previous,t,possible)
            if not ok:
                self.c['conflicts']+=1
                proof.setdefault('contested',[]).append(dict(site=previous['site'],kind=previous['mode']))
                continue
            if previous['retained']<len(current):
                record('context',json.loads(previous['ids']),previous['evidence'],
                    dict(mode=previous['mode'],operand=json.loads(previous['proof'])),previous['caller'],previous['site'],group)
        for chain in self.chains[at]:
            self.c['auditedChains']+=1
            ok,scope=self.audit_chain(chain)
            if not ok:
                self.c['conflicts']+=1
                proof.setdefault('contested',[]).append(dict(steps=json.loads(chain['steps']),kind='chain'))
                continue
            steps=json.loads(chain['steps'])
            record('chain',json.loads(chain['ids']),'A sequence of same-object calls restricts the receiver classes.',
                dict(steps=steps),steps[0][0],steps[0][1],scope)
        earlier=best
        self.c['priorNarrowed']+=earlier<len(dispatch)
        self.c['priorSingle']+=earlier==1
        new_kinds=set()
        if earlier>1:
            for kind,group,details,caller,site,msg in self.novel(r,t,possible):
                if not group or not group<=possible:
                    continue
                ids=self.choices(current,group)
                if len(ids)<earlier:
                    new_kinds.add(kind)
                    record(kind,ids,msg,details,caller,site,group)
        self.c['improvedSites']+=best<earlier
        self.c['addedSites']+=best<earlier==len(dispatch)
        self.c['addedSingles']+=best==1<earlier
        self.c['narrowedSites']+=best<len(dispatch)
        self.c['singleSites']+=best==1
        self.c['cases']+=count
        for kind in new_kinds:
            self.c[kind.replace(' ','')+'Sites']+=1
        if len(current)<len(dispatch):
            state='local'
        elif best<earlier:
            state='new'
        elif best<len(dispatch):
            state='context'
        else:
            state='open'
            self.c['openSites']+=1
            best_reason={
                'local':'The stack value has no narrower verified source at this use. Earlier assignments, branches or opaque returns may affect it.',
                'parameter':'No verified incoming argument narrows this parameter at its use. A caller may supply different subclasses.',
                'call result':'The union of possible return values still permits multiple implementations.',
                'scoped call result':'The nested call can return different receiver classes. Its result is unresolved.',
                'array element':'An element can hold any compatible subclass. Its index and runtime contents remain unknown.',
                'field':'The field type admits multiple implementations. Its runtime value can change.',
                'scoped field':'The selected object and the value stored in its field can both vary.',
                'cast':'The cast bounds a hierarchy. More than one implementation remains inside that hierarchy.'
            }.get(t.source,'No linked caller fixes a narrower receiver. The concrete subclass determines the implementation.')
        self.out.execute('insert into ledger values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (self.cat,src,at,*signature(self.b,src),r['name'],t.source,state,len(dispatch),best,best_reason,
             compact(proof),compact(initial),compact(dispatch),compact(current),compact(available),
             earlier,', '.join(t.types),count))

    def append_inputs(self,row,records,src,editions,cache):
        """A suffix and an ID must belong to the same invocation. Never pair independent literals."""
        k,at=row['src'],row['at']
        body,loc=self.body(k)
        args=body.arguments(loc[at])
        check(len(args)==2,'Append arity')
        origin=self.source(body,loc,args[0])
        info=dict(base=args[0].proof(),suffix=args[1].proof(),matches=[])
        if not origin:
            return info
        self.c['appendBindings']+=1
        info['binding']=origin[1]
        if type(origin[0]) is int or origin[0].source!='parameter':
            return info
        param=self.source(body,loc,origin[0])
        if not param or type(param[0]) is not int:
            return info
        suffixes=defaultdict(list)
        if args[1].source=='call result' and args[1].label=='Create':
            for item in self.old.execute("""select value,steps,proof from expansion where cat=? and at=? and src=?
                                            and kind='operand' order by rowid""",(self.cat,args[1].at,k)):
                steps=json.loads(item['steps'])
                if len(steps)==1 and steps[0][2]==k:
                    suffixes[tuple(steps[0][:2])].append((item['value'],json.loads(item['proof'])))
        for caller,site in self.incoming[k]:
            other,index=self.body(caller)
            try:
                terms=other.arguments(index[site])
            except Unknown:
                continue
            if param[0]>=len(terms):
                continue
            base=terms[param[0]]
            if base.source!='literal' or base.types!=('TweakDBID',) or not base.value:
                continue
            pairs=suffixes[caller,site]
            if args[1].source=='literal' and args[1].types==('TweakDBID',):
                pairs=[(args[1].value,[args[1].proof()])]
            for suffix,evidence in pairs:
                if not suffix or not suffix.startswith('.'):
                    continue
                name=base.value+suffix
                key=identifier(name)
                item=dict(name=name,key=str(key),caller=caller,site=site,base=base.proof(),suffix=suffix,
                          evidence=evidence,editions={})
                for edition,s in editions.items():
                    flat=records.execute('select * from directory where s=? and k=?',(s,key)).fetchone()
                    if flat:
                        details=flat_info(records,src,s,flat)
                        check(struct.unpack_from('<QI',cache[edition],flat['at'])==(key,flat['i']),'Append flat key')
                        value=struct.unpack_from({'Int32':'<i','Float':'<f','Bool':'<?'}[details['type']],
                                                 cache[edition],details['valueAt'])[0]
                        check(value==details['value'],'Append value mismatch')
                        item['editions'][edition]=details
                        self.c[edition+'AppendMatches']+=1
                        self.c[edition+'Unnamed']+=flat['field'] is None
                info['matches'].append(item)
                self.c['appendCandidates']+=1
        return info

    def boundaries(self,records,src,editions,cache):
        usage=defaultdict(Counter)
        native_calls=set()
        for at,dst,mode in self.old.execute('select at,dst,mode from edge where cat=?',(self.cat,)):
            if self.sy[dst].flags&16:
                usage[dst][mode]+=1
                native_calls.add(at)
        self.c['nativeSites']=len(native_calls)
        self.c['nativeCalled']=len(usage)
        for f in self.sy:
            if f.tag!=5 or not f.flags&16:
                continue
            self.c['nativeFunctions']+=1
            n=usage[f.id]
            reason=('The script cache declares this native method and its signature. No implementation body is present.'
                    if n else 'Native declaration without an incoming compiled call. Engine use remains unknown.')
            self.out.execute('insert into boundary values(?,?,?,?,?,?,?,?,?,?,?,?)',
                (self.cat,f.id,f.at,*signature(self.b,f.id),f.name,'called' if n else 'unreferenced','native',
                 sum(n.values()),None,reason,compact(dict(direct=n['direct'],virtual=n['virtual'],signature=f.signature))))
        details={r['at']:json.loads(r['proof']) for r in self.disp.execute("select * from site where cat=? and kind='constructed'",(self.cat,))}
        for row in self.old.execute('select * from dynamic where cat=?',(self.cat,)):
            at,k=row['at'],row['src']
            proof=details[at]
            basis=row['prior']
            if row['name']=='TDBID.Append':
                proof['append']=self.append_inputs(row,records,src,editions,cache)
            if proof.get('append',{}).get('matches'):
                self.c['appendSites']+=1
                basis='paired operands'
                reason='The same caller supplies a base ID and suffix. Matching flat keys support the spelling, without proving a runtime value.'
            elif row['found']:
                basis='additional'
                reason='Earlier follow-up found caller or enum candidates. Actual input, constructed value and use remain conditional.'
            elif basis=='literal':
                reason='The compiled literal identifies the input. The conversion still runs in native code.'
            elif basis=='enum':
                reason='Enum members supply alternative names. The active member remains unknown.'
            else:
                self.c['openNames']+=1
                if row['name']=='TDBID.Append':
                    basis='mutable append'
                    reason='The compiled operation changes a TweakDBID held in a local. A suffix alone does not determine the final ID.'
                else:
                    basis=(proof.get('arguments') or [{}])[0].get('source','opaque')
                    reason='The '+basis+' input does not have a complete verified value. The native conversion result remains open.'
            self.c['names']+=1
            self.out.execute('insert into boundary values(?,?,?,?,?,?,?,?,?,?,?,?)',
                (self.cat,k,at,*signature(self.b,k),row['name'],basis,'constructed',row['found'],None,reason,
                 compact(dict(proof,template=json.loads(row['template']),prior=row['prior']))))

    def run(self):
        self.symbol_info()
        for row in self.rows.values():
            self.assess(row)
        with closing(open_readonly(RECORDS)) as records,closing(open_readonly(EQUIPMENT)) as src:
            editions={}
            cache={}
            for e,s,file,digest in records.execute('select edition,s,file,sha from source where cat=?',(self.cat,)):
                editions[e]=s
                cache[e]=(ROOTS[self.cat]/'r6/cache'/file).read_bytes()
                check(sha256(cache[e]).hexdigest()==digest,'Flat source drift')
            self.boundaries(records,src,editions,cache)
        print(self.cat,dict(self.c),flush=True)
        return dict(self.c)


def build():
    stage=DB.with_name('p4-receivers-'+uuid4().hex+'.sqlite')
    meta=pins()
    meta.update(version=VERSION,priorReceipt=sha256(BASELINE.read_bytes()).hexdigest())
    with closing(sqlite3.connect(stage)) as out,closing(open_readonly(CONTEXT)) as ctx, \
         closing(open_readonly(DISPATCH)) as disp,closing(open_readonly(PRIOR)) as prior:
        old=dict(prior.execute('select * from metadata'))
        meta['previousVersion']=old['version']
        out.executescript('pragma journal_mode=OFF;pragma synchronous=OFF;pragma temp_store=MEMORY;'+DDL)
        for cat,root in ROOTS.items():
            meta[cat+'Prior']=old[cat+'Counts']
            for e in ('base','ep1'):
                meta[cat+e]=old[cat+e]
            raw=(root/'r6/cache/final.redscripts').read_bytes()
            check(sha256(raw).hexdigest()==meta[cat+'Sha256'],'Changed script')
            with graph(cat) as (src,p):
                for db in (ctx,disp,prior):
                    other=dict(db.execute('select * from metadata'))
                    check(all(other[k]==meta[k] for k in ('generation',cat,cat+'Sha256')),'Input fingerprint')
                scan=Review(cat,Bundle(raw),out,src,ctx,disp,prior)
                meta[cat+'Counts']=compact(scan.run())
                del scan
        out.executemany('insert into metadata values(?,?)',meta.items())
        out.executescript(INDEXES)
        out.commit()
        check(out.execute('pragma quick_check').fetchone()[0]=='ok','Index integrity')
    return stage


def examples(cat,db,src):
    from edgedb.p4_receivers import Reader
    read=Reader(cat,db,src)
    result=[]
    def add(row,title,text,**data):
        result.append(dict(id=row['src'],owner=row['owner'],method=row['method'],name=row['name'],
                           at=row['at'],title=title,detail=text,**data))
    def find(where):
        row=db.execute("select * from ledger where cat=? and "+where+" order by at limit 1",(cat,)).fetchone()
        check(row is not None,'Missing control')
        return row
    r=find("owner='Device' and method='GetDevicePS;' and name='GetPS'")
    page=read.site(r['at'],100,0,'StaticPlatformController')
    route=next(x for x in page['cases'] if x['targets'][0]['owner']=='StaticPlatformController')
    check(r['prior']==135 and r['best']==1 and page['selection']['ids']==[route['targets'][0]['id']],'Controller result')
    add(r,'Static platform controller',
        'A shared Device method calls GetPS with 135 alternatives. A path through StaticPlatform.GetController supplies the narrower return type and retains only StaticPlatformController.GetPS.',case=route)
    r=find("owner='GenericDeviceControllerPS' and state='new' and name='GetCurrentDisplayString'")
    route=read.site(r['at'],1,0)['cases'][0]
    check(route['proof']['priorReads'] and route['targets'][0]['owner']=='ActionBool','Skill action')
    add(r,'Skill check label',
        'A ToggleON result reaches a later display-string call through a local variable. The intervening read leaves the binding intact. ActionBool remains from 14 alternatives.',case=route)
    row=db.execute("""select r.* from route r join ledger l using(cat,at) where l.cat=? and l.owner='GameObject'
        and l.method='GetAttitudeTowards;GameObjectGameObject' and r.kind='argument'
        and json_array_length(json_extract(r.proof,'$.steps'))=3 order by r.at,r.site limit 1""",(cat,)).fetchone()
    route=read.route(row)
    check(route['targets'][0]['owner']=='ScriptedPuppet','Three caller argument')
    add(find('at='+str(row['at'])),'Attitude after three calls',
        'The first caller supplies a PlayerPuppet cast. Two forwarding methods carry it to the second GetAttitudeTowards parameter. ScriptedPuppet.GetAttitudeAgent fits this path.',case=route)
    r=find("owner='ScriptedPuppet' and method='OnResurrect' and name='OnResurrected;'")
    route=read.site(r['at'],1,0)['cases'][0]
    check(route['targets'][0]['owner']=='PlayerPuppet','Queue receiver')
    add(r,'Resurrection event',
        'If the queued ResurrectEvent reaches this PlayerPuppet receiver, one OnResurrected implementation fits. Engine delivery and other recipients remain open.',case=route)
    r=find("owner='WeaponObject' and method='OnGameAttached' and name='IsPlayer;'")
    page=read.site(r['at'],1,0)
    pairs={t['owner']:t['constant'] for t in page['targets'] if t['state']=='retained'}
    check(pairs=={'GameObject':False,'Muppet':True,'PlayerPuppet':True} and r['state']=='open','Constant alternatives')
    add(r,'Three possible player checks',
        'GameObject returns false. Muppet and PlayerPuppet return true. All three implementations remain available because the receiver and result are unknown.',
        outcomes=page['proof']['outcomes'],targets=page['targets'])
    r=db.execute("select * from boundary where cat=? and basis='paired operands' and method like 'GetFloatFromTweak;%' order by at limit 1",(cat,)).fetchone()
    hits=[v for v in json.loads(r['proof'])['append']['matches'] if v['name'].startswith('Attacks.MineMissileChimera.')]
    check(len(hits)==3 and all(len(v['editions'])==2 for v in hits),'Append key control')
    add(r,'A complete key from two operands',
        'The same invocations supply the Attacks.MineMissileChimera ID and suffixes for explosionRadius, detonationTimer and explosionRange. All three candidate keys match stored values in both editions. The directory still has no labels for them.',matches=hits)
    r=db.execute("select * from boundary where cat=? and state='native' and owner='Entity' and name='QueueEvent'",(cat,)).fetchone()
    check(json.loads(r['proof'])['direct']>0,'Queue boundary')
    add(r,'Where event delivery stops',
        'The scripts call Entity.QueueEvent by function index. The declaration preserves its parameters. The native body and event ordering are outside the cache.',boundary=json.loads(r['proof']))
    return result


def verify(cat,db,src,previous,c):
    old=json.loads(previous[cat+'Counts'])
    check(all(c[k]==old[j] for k,j in [('sites','sites'),('auditedChains','chains'),('priorNarrowed','narrowedSites'),
          ('priorSingle','singleSites'),('nativeSites','nativeSites'),('nativeFunctions','nativeFunctions'),
          ('nativeCalled','nativeCalled'),('names','names')]),'Previous study drift')
    raw=(ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
    check(sha256(raw).hexdigest()==previous[cat+'Sha256'],'Script changed')
    cohorts={k:set(json.loads(m)) for k,m in db.execute('select id,members from cohort where cat=?',(cat,))}
    current={}
    groups={}
    total=Counter()
    routes={}
    original=defaultdict(set)
    for at,k in src.execute("select c.at,c.dst from candidate c join site s using(cat,at) where c.cat=? and s.kind='virtual'",(cat,)):
        original[at].add(k)
    for r in db.execute('select * from ledger where cat=?',(cat,)):
        at=r['at']
        first,dispatch,local=(set(json.loads(r[k])) for k in ('original','dispatch','local'))
        current[at]=local
        proof=json.loads(r['proof'])
        check(raw[at]==37 and first==original[at] and local<=dispatch<=first and r['reason'],'Call identity')
        check(len(dispatch)==r['prior'] and len(dispatch)>1 and r['best']<=r['previous']<=len(local),'Site sizes')
        groups[at]={int(k):cohorts[v['group']] for k,v in json.loads(r['available']).items()}
        check(set(groups[at])==dispatch and all(groups[at].values()) and
              len(set().union(*groups[at].values()))==proof['classes'],'Receiver accounting')
        routes[at]=[len(local),0]
        total.update(sites=1,originalTargets=len(first),priorTargets=len(dispatch),
                     dispatchExcluded=len(first-dispatch),localExcluded=len(dispatch-local),
                     openSites=r['state']=='open',singleSites=r['best']==1,narrowedSites=r['best']<len(dispatch),
                     addedSites=r['best']<r['previous']==len(dispatch),addedSingles=r['best']==1<r['previous'])
    for r in db.execute('select * from route where cat=?',(cat,)):
        at=r['at']
        proof=json.loads(r['proof'])
        members=cohorts[proof['classGroup']]
        kept=set(json.loads(r['ids']))
        check(len(kept)==r['retained'] and kept<current[at] and members and len(members)==proof['classCount'],
              'Candidate containment')
        check(kept=={k for k in current[at] if groups[at][k]&members},'Unsupported exclusion')
        if r['kind']=='argument':
            expected=r['src']
            for step in reversed(proof['steps']):
                check(step['dst']==expected and raw[step['at']] in (36,37),'Broken caller path')
                if raw[step['at']]==36:
                    check(uint(raw,step['at']+5)==expected,'Argument direct target')
                else:
                    check(expected in original[step['at']],'Argument virtual target')
                expected=step['caller']
        routes[at][0]=min(routes[at][0],len(kept))
        routes[at][1]+=1
        total['cases']+=1
    check(all(c[k]==v for k,v in total.items()),'Totals mismatch')
    check(all(routes[a]==[best,n] for a,best,n in db.execute('select at,best,reviewed from ledger where cat=?',(cat,))),'Path totals')
    check(c['uncovered']==c['conflicts']==0,'Conflicting path or class proof')
    for kind,key in (('native','nativeFunctions'),('constructed','names')):
        count=db.execute('select count(*) from boundary where cat=? and state=? and length(reason)>0',(cat,kind)).fetchone()[0]
        check(count==c[key],'Boundary inventory')
    with closing(open_readonly(CONTEXT)) as ctx:
        check(c['auditedFrames']==ctx.execute("select count(*) from frame where cat=?",(cat,)).fetchone()[0],
              'Frame coverage')
    names=[]
    for p, in db.execute("select proof from boundary where cat=? and basis='paired operands'",(cat,)):
        names.extend(json.loads(p)['append']['matches'])
    check(len(names)==len({v['key'] for v in names})==c['appendCandidates'],'Duplicate candidate')
    with closing(open_readonly(RECORDS)) as records,closing(open_readonly(EQUIPMENT)) as equipment:
        for e,s,file,digest in records.execute('select edition,s,file,sha from source where cat=?',(cat,)):
            buf=(ROOTS[cat]/'r6/cache'/file).read_bytes()
            check(sha256(buf).hexdigest()==digest==previous[cat+e],'Tweak cache changed')
            for n in names:
                key=identifier(n['name'])
                field=records.execute('select * from directory where s=? and k=?',(s,key)).fetchone()
                check(str(key)==n['key'] and n['editions'][e]==flat_info(records,equipment,s,field) and
                      struct.unpack_from('<QI',buf,field['at'])==(key,field['i']),'Append mismatch')
    return names


def report(path):
    meta=pins()
    result=dict(version=VERSION,generation=meta['generation'],catalogs={})
    with closing(open_readonly(path)) as db,closing(open_readonly(PRIOR)) as prev:
        p=dict(db.execute('select * from metadata'))
        old=dict(prev.execute('select * from metadata'))
        check(p['version']==VERSION and p['priorReceipt']==sha256(BASELINE.read_bytes()).hexdigest(),'Stale study')
        check(all(p[k]==meta[k]==old[k] for k in meta if k!='version'),'Input drift')
        for cat in ROOTS:
            c=json.loads(p[cat+'Counts'])
            check(p[cat+'Prior']==old[cat+'Counts'],'Stale graph')
            with graph(cat) as (src,pins_):
                candidates=verify(cat,db,src,old,c)
                samples=examples(cat,db,src)
            findings=[
                dict(title='Receiver audit',detail=f"All {c['originalTargets']:,} original alternatives are accounted for. Replaying {c['auditedFrames']:,} caller contexts and {c['auditedChains']:,} longer paths found {c['conflicts']} conflicting cases."),
                dict(title='Additional evidence',detail=f"{c['argumentSites']} sites narrow through arguments, {c['assignmentSites']} through stack assignments, {c['returnpathSites']} through nested returns and one through a conditional event recipient."),
                dict(title='Boolean outcomes',detail=f"{c['outcomeSites']} calls have both constant true and constant false alternatives. Neither result is presumed. A concrete receiver would distinguish the branches."),
                dict(title='Constructed IDs',detail=f"Matching both inputs from the same caller gives {c['appendCandidates']} complete candidate keys. All match both caches. {c['baseUnnamed']} lack directory labels. {c['openNames']} of {c['names']} name operations remain open."),
                dict(title='Native boundaries',detail=f"{c['nativeCalled']:,} of {c['nativeFunctions']:,} native declarations have script calls. The cache gives signatures and callers. Implementation, timing and event delivery remain unverified.")]
            result['catalogs'][cat]=dict(pins_,counts=c,findings=findings,examples=samples,appended=candidates,
                summary=f"Reviewed {c['sites']:,} competing calls. {c['addedSites']} more narrow in at least one case, bringing the total to {c['narrowedSites']:,}. {c['openSites']:,} have no supported reduction.")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    with exclusive(DEST,'p4-receivers'):
        if args.check:
            check(report(DB)==json.loads(REPORT.read_bytes()),'Report drift')
        else:
            stage=build()
            result=report(stage)
            file=REPORT.with_suffix('.stage.json')
            file.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
            stage.replace(DB)
            file.replace(REPORT)
        print('Verified complete receiver ledgers, cases, boundaries and paired names.')


if __name__=='__main__':
    main()
