"""Whole-bundle review of virtual alternatives, listener registrations and dynamic names."""
from collections import Counter,defaultdict
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import argparse
import json
import re
import sqlite3
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.p4_scripts import graph
from edgedb.storage import exclusive,open_readonly
from edgedb.gameplay import identifier
from tools.p4_scripts import Resolution,ROOTS,DEST,pins
from tools.p4_scripts_reader import Bundle,SHORT,check,uint

DB=DEST/'p4-dispatch.sqlite'
REPORT=ROOT/'planning/p4-dispatch.json'
VERSION='p4-dispatch-1'
DDL="""
CREATE TABLE metadata(key text primary key,value text);
CREATE TABLE site(cat text,src integer,at integer,kind text,name text,receiver text,argument text,
 evidence text,previous integer,retained integer,state text,proof text,
 primary key(cat,at,kind)) without rowid;
CREATE TABLE target(cat text,at integer,kind text,dst integer,primary key(cat,at,kind,dst)) without rowid;
CREATE TABLE pattern(cat text,src integer,at integer,prefix text,enum text,primary key(cat,src,at)) without rowid;
CREATE TABLE expansion(cat text,prefix text,enum text,member integer,value text,name text,key text,
 baseKind text,baseAt integer,ep1Kind text,ep1At integer,primary key(cat,prefix,enum,member)) without rowid;
CREATE TABLE callback(cat text,id integer,bindings integer,messages integer,primary key(cat,id)) without rowid;
"""
INDEXES="""
CREATE INDEX calls ON site(cat,src,at);
CREATE INDEX called ON target(cat,dst,at);
"""


def compact(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'))


def typename(s):
    return s.removeprefix('wref:').removeprefix('ref:')


def element(s):
    """Extract just one dimension of a static or dynamic array type."""
    if s.startswith('array:'):
        return s[6:]
    return re.sub(r'\[\d+\]$','',s) if re.search(r'\[\d+\]$',s) else ''


class Unknown(ValueError):
    """Operand shape not suitable for positive inference."""


@dataclass(frozen=True,slots=True)
class Term:
    at:int
    source:str
    types:tuple=()
    value:str|None=None
    label:str=''
    branches:tuple=()
    parts:tuple=()

    def has_conditional(self):
        return bool(self.branches) or any(t.has_conditional() for t in self.parts)

    def proof(self):
        r=dict(at=self.at,source=self.source,types=self.types)
        if self.parts:
            r['parts']=[part.proof() for part in self.parts]
        if self.branches:
            predicate,yes,no=self.branches
            r['condition']=predicate.proof()
            r['whenTrue']=yes.proof()
            r['whenFalse']=no.proof()
        if self.label:
            r['name']=self.label
        if self.value is not None:
            r['value']=self.value
        return r


class Body:
    """Read complete prefix expressions bounded by actual instruction and call exits."""
    def __init__(self,b,f,ops,resolved):
        self.b=b
        self.d=b.data
        self.syms=b.symbols
        self.f=f
        self.ops=ops
        self.resolved=resolved
        self.pos={pc:i for i,(_,_,pc) in enumerate(ops)}
        self.context={}
        for i,(op,at,pc) in enumerate(ops):
            if op==41:
                self.context[pc+3+SHORT(self.d,at+1)[0]]=i

    def end(self,i):
        _,at,pc=self.ops[i]
        return pc+3+SHORT(self.d,at+1)[0]

    def receiver(self,i):
        j=self.context.get(self.end(i))
        if j is None:
            if self.f.flags&1 or not self.f.parent:
                raise Unknown()
            return Term(self.ops[i][1],'implicit self',(self.syms[self.f.parent].name,))
        r,stop=self.read(j+1)
        if stop!=i:
            raise Unknown()
        return r

    def arguments(self,i):
        last=self.pos.get(self.end(i)-1)
        if last is None or self.ops[last][0]!=38:
            raise Unknown()
        out=[]
        i+=1
        while i<last:
            term,i=self.read(i)
            out.append(term)
        if i!=last:
            raise Unknown()
        return out

    def read(self,i):
        if i>=len(self.ops):
            raise Unknown()
        op,at,pc=self.ops[i]
        j=i+1
        d=self.d
        if op in (36,37):
            stop=self.pos.get(self.end(i)-1)
            if stop is None or self.ops[stop][0]!=38:
                raise Unknown()
            ids=[uint(d,at+5)] if op==36 else self.resolved.get(at,())
            types=tuple(sorted({self.syms[self.syms[k].type].name for k in ids}))
            name=self.syms[ids[0]].name if ids else ''
            if name=='OperatorAdd;Script_RefStringScript_RefString;String':
                args=self.arguments(i)
                if len(args)==2 and all(a.types==('String',) and a.value is not None for a in args):
                    return Term(at,'literal concatenation',('String',),args[0].value+args[1].value),stop+1
                return Term(at,'concatenation',types,label=name,parts=tuple(args)),stop+1
            return Term(at,'call result',types,label=name),stop+1
        if op==41:
            _,j=self.read(j)
            result,j=self.read(j)
            if self.ops[j-1][0]==38:
                final=self.ops[j-1][2]+1
            elif j<len(self.ops):
                final=self.ops[j][2]
            else:
                raise Unknown()
            if self.end(i)!=final:
                raise Unknown()
            return Term(at,'scoped '+result.source,result.types,result.value,result.label,result.branches,result.parts),j
        if op==34:
            # Both jump targets are measured from the end of their own signed offset.
            predicate,j=self.read(j)
            yes,j=self.read(j)
            if j>=len(self.ops) or self.ops[j][2]!=pc+3+SHORT(d,at+1)[0]:
                raise Unknown()
            no,j=self.read(j)
            if j>=len(self.ops) or self.ops[j][2]!=pc+5+SHORT(d,at+3)[0]:
                raise Unknown()
            types=tuple(sorted(set(yes.types+no.types))) if yes.types and no.types else ()
            return Term(at,'conditional',types,branches=(predicate,yes,no)),j
        if op in (42,43,44,45,46,47):
            _,j=self.read(j)
            _,j=self.read(j)
            return Term(at,'comparison',('Bool',)),j
        if op in (99,100,102,103,33):
            return self.read(j)
        if op in (24,25,26,40):
            s=self.syms[uint(d,at+1)]
            if op==40:
                _,j=self.read(j)
            return Term(at,s.owner_kind,(self.syms[s.type].name,),label=s.name),j
        if op in (72,85):
            arr=self.syms[uint(d,at+1)].name
            _,j=self.read(j)
            _,j=self.read(j)
            return Term(at,'array element',(element(arr),),label=arr),j
        if op==50:
            return Term(at,'self',(self.syms[self.f.parent].name,)),j
        if op in (48,90,93):
            if op!=48:
                _,j=self.read(j)
            return Term(at,'new' if op==48 else 'cast',(self.syms[uint(d,at+1)].name,)),j
        if op in (14,16,17):
            t,vals={14:('CName',self.b.names),16:('String',self.b.strings),17:('TweakDBID',self.b.tweaks)}[op]
            return Term(at,'literal',(t,),vals[uint(d,at+1)]),j
        if op==15:
            en=self.syms[uint(d,at+1)]
            value=self.syms[uint(d,at+5)]
            return Term(at,'enum',(en.name,),value.name),j
        if op==35:
            for _ in range(d[at+1]):
                _,j=self.read(j)
            return Term(at,'struct',(self.syms[uint(d,at+2)].name,)),j
        if op in (86,87,88,89,91,92,94,95,96,97,98):
            _,j=self.read(j)
            return Term(at,'conversion'),j
        if op in (*range(14),19,20,101):
            return Term(at,'scalar'),j
        raise Unknown()


def classes(term,b):
    result=sorted({b.classes.get(typename(t),0) for t in term.types})
    return result if 0 not in result else []


def restrict(ids,receivers,res):
    """Union receiver-compatible alternatives. A failed type branch keeps all."""
    if not receivers or not ids:
        return list(ids)
    result=set()
    for k in receivers:
        line=res.ancestors[k]
        parent=next((a for a in line if any(res.syms[v].parent==a for v in ids)),None)
        kept=[v for v in ids if res.syms[v].parent==parent or k in res.ancestors[res.syms[v].parent]]
        if not kept:
            return list(ids)
        result.update(kept)
    return sorted(result)


def class_names(b,ids):
    return ', '.join(b.symbols[k].name for k in ids)



def enum_pattern(body,i):
    """A bounded pattern for prefix + native enum-to-string on an expression of that enum."""
    start=i+1
    end=body.pos.get(body.end(i)-1)
    if end is None or end-start<13:
        return
    ops=body.ops
    if [op for op,_,_ in ops[start:start+9]] != [36,102,16,102,36,102,16,36,88]:
        return
    if [op for op,_,_ in ops[end-3:end]] != [38]*3:
        return
    data=body.d
    for j,target in [(0,'OperatorAdd;Script_RefStringScript_RefString;String'),(4,'EnumValueToString'),(7,'Cast;Int32;Int64')]:
        if body.syms[uint(data,ops[start+j][1]+5)].name!=target:
            return
    prefix_at=ops[start+2][1]
    type_at=ops[start+6][1]
    prefix=body.b.strings[uint(data,prefix_at+1)]
    enum=body.b.strings[uint(data,type_at+1)]
    if not prefix or body.syms[uint(data,ops[start+8][1]+1)].name!=enum:
        return
    try:
        val,stop=body.read(start+9)
    except Unknown:
        return
    if stop!=end-3 or val.types!=(enum,):
        return
    return dict(prefix=prefix,enum=enum,operand=val.proof(),prefixAt=prefix_at,enumAt=type_at)


def names_for_pattern(cat,index,db,b,records,prefix,enum):
    seen=0
    hits=0
    for s in b.symbols:
        if s.tag!=2 or b.symbols[s.parent].name!=enum:
            continue
        full=prefix+s.name
        k=identifier(full)
        witnesses=[]
        for edition in ('base','ep1'):
            row=records.execute('select kind,name,at from definition where s=? and k=?',(index[edition],k)).fetchone()
            if row and row['name']==full:
                witnesses.extend([row['kind'],row['at']])
            else:
                witnesses.extend([None,None])
        db.execute('insert into expansion values(?,?,?,?,?,?,?,?,?,?,?)',
                   (cat,prefix,enum,s.id,s.name,full,str(k),*witnesses))
        seen+=1
        hits+=int(witnesses[0] is not None or witnesses[2] is not None)
    check(seen>0,'Enum declaration missing')
    return dict(seen=seen,matches=hits)


class Pass:
    def __init__(self,cat,db,src,b,records):
        self.records=records
        self.editions=dict(records.execute('select edition,s from source where cat=?',(cat,)))
        self.patterns={}
        self.cat=cat
        self.db=db
        self.src=src
        self.b=b
        self.syms=b.symbols
        self.res=Resolution(b)
        self.counts=Counter()
        self.callbacks=defaultdict(list)
        self.handlers=defaultdict(list)
        self.bound=Counter()
        self.messages=Counter()
        self.events={b.classes[k] for k in ('Event','ScriptableSystemRequest')}
        for s in self.syms:
            if s.tag!=5 or not s.parent:
                continue
            if s.flags&64:
                self.callbacks[s.name].append(s.id)
                self.counts['callbacks']+=1
            if len(s.parameters)==1 and (s.flags&64 or s.name.startswith('On')):
                arg=self.symtype(s.parameters[0])
                k=b.classes.get(typename(arg))
                if k and self.events.intersection(self.res.ancestors[k]):
                    self.handlers[k].append(s.id)
        self.known=defaultdict(list)
        for at,v in src.execute("""select c.at,c.dst from candidate c join site s using(cat,at)
                          where c.cat=? and s.kind='virtual' order by c.at,c.dst""",(cat,)):
            self.known[at].append(v)
        self.roles=dict(src.execute("select at,role from site where cat=? and role<>''",(cat,)))

    def symtype(self,k):
        return self.syms[self.syms[k].type].name

    def save(self,f,at,kind,name,receiver,arg,reason,previous,ids,state,**proof):
        self.counts[kind]+=1
        self.db.execute('insert into site values(?,?,?,?,?,?,?,?,?,?,?,?)',
            (self.cat,f.id,at,kind,name,receiver,arg,reason,previous,len(ids),state,compact(proof)))
        self.db.executemany('insert into target values(?,?,?,?)',((self.cat,at,kind,k) for k in ids))

    def virtual(self,f,at,name,i,body):
        prior=self.known[at]
        try:
            expr=body.receiver(i)
        except Unknown:
            expr=Term(at,'unknown')
        receiver=classes(expr,self.b)
        ids=restrict(prior,receiver,self.res)
        self.resolved[at]=ids
        self.counts['beforeCandidates']+=len(prior)
        self.counts['afterCandidates']+=len(ids)
        self.counts['beforeAmbiguous']+=len(prior)>1
        self.counts['afterAmbiguous']+=len(ids)>1
        self.counts['typedVirtual']+=bool(receiver)
        if len(ids)<len(prior):
            self.counts['narrowed']+=1
            self.counts['newSingle']+=len(ids)==1
            self.counts['narrowedStillAmbiguous']+=len(ids)>1
            reason='Receiver from '+expr.source+'. Retained nearest declaration and matching descendants for each possible type.'
            state='narrowed'
        else:
            reason='Kept all previous alternatives. '+('Receiver from '+expr.source+'.' if receiver else 'Receiver type unresolved.')
            state='retained'
        self.save(f,at,'virtual',name,class_names(self.b,receiver),expr.label,reason,len(prior),ids,state,
                  receiverProof=expr.proof(),excluded=sorted(set(prior)-set(ids)))

    def callbacks_for(self,label,receiver):
        if not receiver:
            return [],[]
        methods=self.callbacks.get(label,[])
        aligned=[k for k in methods if any(self.syms[k].parent in self.res.ancestors[r] or
                  r in self.res.ancestors[self.syms[k].parent] for r in receiver)]
        return methods,restrict(aligned,receiver,self.res)

    def registration(self,f,at,role,name,formal,args):
        fn=next((i for i,s in enumerate(formal) if s.name in ('func','functionName','funcName') and self.symtype(s.id)=='CName'),None)
        obj=next((i for i,s in enumerate(formal) if s.name in ('obj','object','listener') and
                  typename(self.symtype(s.id))=='IScriptable'),None)
        methods=[]
        candidates=[]
        by_branch={}
        label=''
        receiver=[]
        if fn is None or obj is None:
            reason='Listener, token or wrapper call without a typed callback-name and object pair.'
        elif len(args)>max(fn,obj) and args[fn].types==('CName',) and args[fn].branches and all(
                    arg.value and arg.source=='literal' for arg in args[fn].branches[1:]):
            receiver=classes(args[obj],self.b)
            for key,choice in zip(('whenTrue','whenFalse'),args[fn].branches[1:]):
                prior,kept=self.callbacks_for(choice.value,receiver)
                methods.extend(prior)
                candidates.extend(kept)
                by_branch[key]=dict(name=choice.value,targets=kept)
            candidates=sorted(set(candidates))
            methods=sorted(set(methods))
            label=' / '.join(x['name'] for x in by_branch.values())
            reason='Conditional callback names. Both branches were checked separately against the typed listener.'
        elif len(args)<=max(fn,obj) or args[fn].types!=('CName',) or not args[fn].value:
            reason='Callback name unavailable or computed.'
        else:
            label=args[fn].value
            receiver=classes(args[obj],self.b)
            if receiver:
                methods,candidates=self.callbacks_for(label,receiver)
                reason='Typed listener plus literal callback argument and callback flag. Invocation remains conditional.'
                if not candidates:
                    reason='No matching callback declaration in this listener hierarchy.'
            else:
                reason='Callback literal only. No typed listener to support a link.'
        if candidates:
            self.counts[role+'Linked']+=1
            self.counts[role+'Single']+=len(candidates)==1
            if role=='subscription':
                self.bound.update(candidates)
        self.save(f,at,role,name,class_names(self.b,receiver),label,reason,len(methods),candidates,
                  'listener' if candidates else 'unknown',arguments=[x.proof() for x in args],byBranch=by_branch)

    def dispatch(self,f,at,name,formal,args,body,i):
        ix=next((i for i,s in enumerate(formal) if self.events.intersection(
            self.res.ancestors.get(self.b.classes.get(typename(self.symtype(s.id))),()))),None)
        payload=classes(args[ix],self.b) if ix is not None and ix<len(args) else []
        ids=[]
        if payload and all(p not in self.events and self.events.intersection(self.res.ancestors[p]) for p in payload):
            self.counts['typedDispatch']+=1
            ids=sorted({k for p in payload for k in self.handlers[p]})
        receiver=[]
        if name=='QueueRequest':
            try:
                receiver=classes(body.receiver(i),self.b)
            except Unknown:
                pass
        previous=len(ids)
        if ids and receiver:
            compatible=[k for k in ids if any(self.syms[k].parent in self.res.ancestors[r] or
                        r in self.res.ancestors[self.syms[k].parent] for r in receiver)]
            if compatible:
                ids=compatible
                self.counts['typedRequestHandler']+=1
        if ids:
            self.counts['dispatchLinked']+=1
            self.messages.update(ids)
        reason=('Exact payload parameter on a callback or On-method. Destination and event delivery are unverified.'
                if ids else 'No specific matching payload handler recovered. Native or generic routing remains open.')
        self.save(f,at,'dispatch',name,class_names(self.b,receiver),class_names(self.b,payload),reason,previous,ids,
                  'payload' if ids else 'unknown',arguments=[a.proof() for a in args])

    def constructed(self,f,at,owner,name,args,body,i):
        code=owner+'.'+name if owner else name
        known=bool(len(args)==1 and args[0].value and args[0].types==('String',))
        text=args[0].value if known else ''
        key=None
        if known:
            self.counts['literalNames']+=1
            if code=='TDBID.Create' and len(text.encode())<=255:
                key=str(identifier(text))
                self.counts['literalTweakIDs']+=1
        else:
            self.counts['dynamicNames']+=1
        end=body.pos[body.end(i)-1]
        fragments=[dict(at=a,value=self.b.strings[uint(self.b.data,a+1)]) for op,a,pc in body.ops[i+1:end] if op==16]
        pattern=enum_pattern(body,i) if code=='TDBID.Create' else None
        reason=('Exact string operand. Name construction still crosses a native boundary.' if known
                else 'Computed name or mutable ID. No final value assumed.')
        state='literal' if known else 'unknown'
        if pattern:
            pair=pattern['prefix'],pattern['enum']
            if pair not in self.patterns:
                self.patterns[pair]=names_for_pattern(self.cat,self.editions,self.db,self.b,self.records,*pair)
            self.db.execute('insert into pattern values(?,?,?,?,?)',(self.cat,f.id,at,*pair))
            pattern.update(self.patterns[pair])
            text=pair[0]+'{'+pair[1]+'}'
            state='enum'
            reason='Typed enum conversion after a literal prefix. Candidate names checked against both TweakDB editions.'
            self.counts['enumSites']+=1
        self.save(f,at,'constructed',code,'',text,reason,0,[],state,fragments=fragments,
                  pattern=pattern,arguments=[a.proof() for a in args],key=key)

    def run(self):
        c=self.counts
        c['opaqueArgumentLists']=0
        d=self.b.data
        for f,ops in self.b.bodies():
            c['bodies']+=1
            self.resolved={}
            body=None
            for i,(op,at,pc) in enumerate(ops):
                if op not in (36,37):
                    continue
                c['calls']+=1
                role=self.roles.get(at)
                k=uint(d,at+5)
                if op==36:
                    s=self.syms[k]
                    owner=self.syms[s.parent].name
                    name=s.name
                    if (owner=='TDBID' and name in ('Create','Append','Prepend')) or (owner=='ResRef' and name=='FromString'):
                        role='constructed'
                    if not role:
                        continue
                if body is None:
                    body=Body(self.b,f,ops,self.resolved)
                if op==37:
                    name=self.b.names[k]
                    self.virtual(f,at,name,i,body)
                    if not role:
                        continue
                    s=self.syms[self.resolved[at][0]] if len(self.resolved[at])==1 else None
                    owner=''
                try:
                    args=body.arguments(i)
                except Unknown:
                    c['opaqueArgumentLists']+=1
                    args=[]
                c['conditionalArguments']+=sum(x.has_conditional() for x in args)
                formal=[self.syms[k] for k in s.parameters] if s else []
                if role in ('subscription','unsubscription'):
                    self.registration(f,at,role,name,formal,args)
                elif role=='dispatch':
                    self.dispatch(f,at,name,formal,args,body,i)
                elif role=='constructed':
                    self.constructed(f,at,owner,name,args,body,i)
        for ids in self.callbacks.values():
            for k in ids:
                self.db.execute('insert into callback values(?,?,?,?)',(self.cat,k,self.bound[k],self.messages[k]))
                c['linkedCallbacks']+=bool(self.bound[k] or self.messages[k])
                c['registeredCallbacks']+=bool(self.bound[k])
        c['enumPatterns']=len(self.patterns)
        c['enumNames']=sum(p['seen'] for p in self.patterns.values())
        c['enumMatches']=sum(p['matches'] for p in self.patterns.values())
        return dict(c)


def cache_pins(records,cat,meta):
    pins_=dict(records.execute('select * from metadata'))
    check(meta['generation']==pins_['generation'] and pins_[cat]==meta[cat],'Stale record source')
    caches={}
    for ed,file,digest in records.execute('select edition,file,sha from source where cat=?',(cat,)):
        check(sha256((ROOTS[cat]/'r6/cache'/file).read_bytes()).hexdigest()==digest,'Cache fingerprint')
        caches[ed]=digest
    check(set(caches)=={'base','ep1'},'Missing TweakDB edition')
    return caches


def build():
    meta=pins()
    meta['version']=VERSION
    stage=DB.with_suffix('.'+uuid4().hex+'.sqlite')
    with closing(open_readonly(DEST/'selection-equipment.sqlite')) as records,closing(sqlite3.connect(stage)) as db:
        db.executescript('pragma journal_mode=off;pragma synchronous=off;'+DDL)
        for cat,root in ROOTS.items():
            raw=(root/'r6/cache/final.redscripts').read_bytes()
            with graph(cat) as (src,receipt):
                check(receipt['sha256']==meta[cat+'Sha256']==sha256(raw).hexdigest(),'Script source drift')
                meta[cat+'Caches']=compact(cache_pins(records,cat,meta))
                counts=Pass(cat,db,src,Bundle(raw),records).run()
                counts['uniqueEnumRecords']=db.execute("""select count(distinct key) from expansion where cat=?
                        and (baseAt is not null or ep1At is not null)""",(cat,)).fetchone()[0]
                meta[cat+'Counts']=compact(counts)
                print(cat,counts,flush=True)
        db.executemany('insert into metadata values(?,?)',meta.items())
        db.executescript(INDEXES)
        db.commit()
        check(db.execute('pragma quick_check').fetchone()[0]=='ok','Invalid stage')
    return stage


def examples(db,src,cat):
    from edgedb.p4_dispatch import targets
    out=[]
    def get(owner,method,kind,call):
        fn=src.execute('select * from symbol where cat=? and owner=? and name=? and kind=?',
                       (cat,owner,method,'function')).fetchone()
        check(fn is not None,'Missing control '+method)
        row=db.execute('select * from site where cat=? and src=? and kind=? and name=? order by at limit 1',
                       (cat,fn['id'],kind,call)).fetchone()
        check(row is not None,'Missing site '+call)
        a=dict(row,proof=json.loads(row['proof']),targets=targets(db,src,cat,row),id=fn['id'],owner=fn['owner'],method=fn['name'])
        out.append(a)
        return a
    a=get('ScriptableDeviceComponentPS','CanPassEngineeringSkillCheck;GameObject','virtual','Evaluate;GameObject')
    check(a['retained']==1 and a['previous']>1 and a['receiver']=='EngineeringSkillCheck','Engineering receiver')
    a.update(title='Engineering skill check',
             detail=f"GetEngineeringSlot returns EngineeringSkillCheck. Its hierarchy narrows {a['previous']} Evaluate declarations to one.")
    a=get('ApplyStatusEffectEffector','ApplyStatusEffect;GameInstance','virtual','GetCount;GameInstanceEntityID')
    check(a['previous']==a['retained']==2,'Lost ambiguous control')
    a.update(title='Status effect count',detail='The base implementation and its stat-based variant are both compatible with the stored receiver.')
    a=get('HUDManager','RegisterPlayerTargetCallback;','subscription','RegisterListenerEntityID')
    check(a['argument']=='OnPlayerTargetChanged' and a['targets'][0]['owner']=='HUDManager' and a['retained']==1,'Callback control')
    a.update(title='HUD target listener',detail='The current visible target registration passes the HUD manager itself. Its callback is distinct from the identically named NetworkSystem method.')
    a=get('GameObject','ToggleForcedVisibilityInAnimSystem;CNameBoolFloatEntityIDBool','dispatch','QueueRequest')
    check(a['argument']=='ToggleVisibilityInAnimSystemRequest' and a['receiver']=='AnimationSystemForcedVisibilityManager'
          and a['retained']==1,'Visibility request')
    path=[]
    fn=a['targets'][0]['id']
    for method in ('ToggleForcedVisibilityInAnimSystem;EntityIDCNameBoolFloatBool',
                   'ResovleVisibilityInAnimSystem;AnimationSystemForcedVisibilityEntityData','SetForcedVisible'):
        rows=[dict(t) for t in src.execute("""select t.src,t.at,c.dst,s.owner,s.name,s.native from site t
                  join candidate c using(cat,at) join symbol s on s.cat=c.cat and s.id=c.dst
                  where t.cat=? and t.src=? and t.kind='direct' and t.name=? order by t.at""",(cat,fn,method))]
        check(rows,'No link in visibility trace')
        path.extend(rows)
        fn=rows[0]['dst']
    check(path[-1]['native'],'Expected native visibility boundary')
    a.update(title='Forced animation visibility',detail='The request and manager types point to one compatible handler. Direct calls from that handler reach the native visibility switch. Delivery and drawing remain unverified.',handlerPath=path)
    a=get('buildsWidgetGameController','SetTooltip;gamedataBuildType','constructed','TDBID.Create')
    members=[dict(x) for x in db.execute("""select * from expansion where cat=? and prefix='ProgressionBuilds.'
                                         and enum='gamedataBuildType' order by member""",(cat,))]
    check(a['state']=='enum' and len(members)==a['proof']['pattern']['seen'],'Build pattern')
    a.update(title='Constructed build names',detail=f"Of {len(members)} enum members, {sum(t['baseAt'] is not None for t in members)} produce matching base record names and {sum(t['ep1At'] is not None for t in members)} match with Phantom Liberty.",
             differences=[t for t in members if bool(t['baseAt'])!=bool(t['ep1At'])])
    a=get('gameuiInventoryGameController','OpenQuantityPicker;script_ref<InventoryItemData>QuantityPickerActionTypeBool',
          'subscription','RegisterListener')
    branches=a['proof']['byBranch']
    check(a['retained']==2 and len(branches['whenTrue']['targets'])==len(branches['whenFalse']['targets'])==1
          and a['proof']['arguments'][1]['condition']['name']=='local','Conditional popup callbacks')
    a.update(title='Inventory quantity picker',detail='The local flag selects OnLocalQuantityPickerPopupClosed when true and OnQuantityPickerPopupClosed when false. Each belongs to the inventory controller.')
    return out


def report(dbpath):
    result=dict(version=VERSION,catalogs={},scope='Static dispatch alternatives and literal arguments. Native callback delivery and execution are unknown.')
    live=pins()
    with closing(open_readonly(dbpath)) as db,closing(open_readonly(DEST/'selection-equipment.sqlite')) as records:
        meta=dict(db.execute('select * from metadata'))
        check(meta['version']==VERSION and all(meta[k]==v for k,v in live.items() if k!='version'),'Stale dispatch stage')
        result['generation']=meta['generation']
        for cat in ROOTS:
            with graph(cat) as (src,proof):
                c=json.loads(meta[cat+'Counts'])
                prior=json.loads(src.execute('select value from metadata where key=?',(cat+'Counts',)).fetchone()[0])
                check(c['calls']==prior['direct']+prior['virtual'] and c['virtual']==prior['virtual'] and
                      c['beforeAmbiguous']==prior['ambiguous'] and c['callbacks']==prior['callbacks'] and
                      c['newSingle']+c['afterAmbiguous']==c['beforeAmbiguous'],'Script coverage')
                check(c['subscription']==prior['subscriptions'] and c['unsubscription']==prior['unsubscriptions']
                      and c['dispatch']==prior['dispatches'],'Role reconciliation')
                caches=cache_pins(records,cat,meta)
                check(caches==json.loads(meta[cat+'Caches']) and proof['sha256']==meta[cat+'Sha256'],'Source changed')
                base=defaultdict(set)
                for at,dst in src.execute("""select t.at,c.dst from site t join candidate c using(cat,at)
                                         where c.cat=? and t.kind='virtual'""",(cat,)):
                    base[at].add(dst)
                now=defaultdict(set)
                for at,dst in db.execute("select at,dst from target where cat=? and kind='virtual'",(cat,)):
                    now[at].add(dst)
                check(set(now)==set(base),'Lost virtual calls')
                for at,blob in db.execute("select at,proof from site where cat=? and kind='virtual'",(cat,)):
                    dropped=set(json.loads(blob)['excluded'])
                    check(now[at].issubset(base[at]) and base[at]-now[at]==dropped,'Lost alternative')
                check(not db.execute("""select 1 from site s where cat=? and retained<>(select count(*) from target t
                      where t.cat=s.cat and t.kind=s.kind and t.at=s.at) limit 1""",(cat,)).fetchone(),'Candidate count')
                check(db.execute('select count(*) from callback where cat=?',(cat,)).fetchone()[0]==prior['callbacks'],'Untracked callbacks')
                ex=examples(db,src,cat)
                findings=[
                    dict(title='Receiver types',detail=f"{c['newSingle']:,} calls now have one compatible declaration. Another {c['narrowedStillAmbiguous']:,} lost incompatible targets and remain ambiguous."),
                    dict(title='Listener registrations',detail=f"{c['subscriptionLinked']:,} of {c['subscription']:,} registration sites supply typed objects and literal names matching callback declarations."),
                    dict(title='Event and request handlers',detail=f"{c['dispatchLinked']:,} of {c['dispatch']:,} sites have exact payload-type matches. This is a handler search, with native delivery unresolved."),
                    dict(title='Computed TweakDB names',detail=f"{c['enumSites']} enum conversion sites yield {c['enumPatterns']} patterns. Their expansions match {c['uniqueEnumRecords']:,} distinct record IDs across the two caches.")]
                result['catalogs'][cat]=dict(proof,caches=caches,counts=c,findings=findings,examples=ex,
                    summary=f"{c['narrowed']} virtual sites narrow. {c['afterAmbiguous']:,} still have multiple candidates. The original alternatives remain available.")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    opts=parser.parse_args()
    with exclusive(DEST,'p4-dispatch'):
        if opts.check:
            check(report(DB)==json.loads(REPORT.read_bytes()),'Outdated report')
        else:
            stage=build()
            r=report(stage)
            tmp=REPORT.with_suffix('.stage.json')
            tmp.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
            stage.replace(DB)
            tmp.replace(REPORT)
        print('Both stock dispatch graphs verified.')


if __name__=='__main__':
    main()

