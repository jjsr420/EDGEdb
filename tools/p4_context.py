"""Check remaining virtual calls with incoming receiver evidence and typed event sources."""
from collections import Counter,defaultdict
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import argparse,json,sqlite3,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_dispatch import (Body,Term,Unknown,Bundle,Resolution,classes,compact,restrict,typename,
                                DB as DISPATCH,REPORT as BASELINE,ROOTS,DEST,graph,pins,check,uint,SHORT)
from edgedb.storage import exclusive,open_readonly

DB=DEST/'p4-context.sqlite'
REPORT=ROOT/'planning/p4-context.json'
VERSION='p4-context-1'
DDL="""
create table metadata(key text primary key,value text);
create table site(cat text,src integer,at integer,name text,basis text,prior integer,retained integer,
                  ids text,contexts integer,narrowed integer,evidence text,proof text,
                  primary key(cat,at)) without rowid;
create table frame(cat text,src integer,at integer,caller integer,site integer,mode text,receiver text,
                   argument text,prior integer,retained integer,evidence text,proof text,ids text,
                   primary key(cat,at,site,mode)) without rowid;
create table event(cat text,src integer,at integer,kind text,name text,receiver text,argument text,evidence text,
                   channel integer,handle integer,payload text,proof text,ids text,primary key(cat,at)) without rowid;
create table observer(cat text,fn integer,at integer,primary key(cat,fn,at)) without rowid;
create table channel(cat text,id integer,owner text,name text,type text,at integer,primary key(cat,id)) without rowid;
create table sender(cat text,at integer,registration integer,primary key(cat,at,registration)) without rowid;
create table removal(cat text,at integer,registration integer,primary key(cat,at,registration)) without rowid;
"""
INDEXES="""
create index by_source on site(cat,src,at);
create index by_fn on frame(cat,src,retained,at);
create index by_caller on frame(cat,caller,retained,at);
create index by_registration on sender(cat,registration,at);
create index by_listener on removal(cat,registration,at);
create index by_channel on event(cat,channel,at);
"""


def argument_slices(body,i):
    end=body.pos[body.end(i)-1]
    args=[]
    j=i+1
    while j<end:
        start=j
        term,j=body.read(j)
        args.append((start,j,term))
    if j!=end:
        raise Unknown()
    return args


def field_operand(body,part):
    start,stop,term=part
    if term.source not in ('field','scoped field') or len(term.types)!=1:
        return
    ids=set()
    for op,at,_ in body.ops[start:stop]:
        if op in (26,40):
            s=body.syms[uint(body.d,at+1)]
            if s.tag==8 and s.name==term.label and body.syms[s.type].name==term.types[0]:
                ids.add(s.id)
    if len(ids)==1:
        return next(iter(ids))


def local_source(body,term,i):
    """Only first use of an assigned stack local in an unbroken prefix segment.

    Do not cross another local use (including possible out arguments), an
    assignment nested in the RHS or a jump into the interval.
    """
    if term.source!='local':
        return
    ops=body.ops
    pos=next((n for n in range(i-1,-1,-1) if ops[n][1]==term.at),None)
    if pos is None or ops[pos][0]!=24:
        return
    d=body.d
    key=uint(d,term.at+1)
    old=next((n for n in range(pos-1,-1,-1)
              if ops[n][0]==24 and uint(d,ops[n][1]+1)==key),None)
    if old is None or old==0 or ops[old-1][0]!=22:
        return
    try:
        rhs,after=body.read(old+1)
    except Unknown:
        return
    if after>pos or not rhs.types:
        return
    begin,stop=ops[old-1][2],ops[pos][2]
    for op,a,pc in ops:
        if op in (28,29):
            return
        if op in (31,32,33,41):
            if begin<pc+3+SHORT(d,a+1)[0]<=stop:
                return
        if op==34 and any(begin<pc+j+SHORT(d,a+j-2)[0]<=stop for j in (3,5)):
            return
    return rhs,ops[old-1][1]


def bounded_types(actual,declared,chains):
    """Intersect the subtrees of a declared type and all known expression alternatives."""
    if not actual or not declared:
        return ()
    result=set()
    for a in actual:
        if declared in chains[a]:
            result.add(a)
        elif a in chains[declared]:
            result.add(declared)
        else:
            return ()
    return tuple(sorted(result))


class Review:
    def __init__(self,cat,out,src,base,b):
        self.cat=cat
        self.out=out
        self.src=src
        self.base=base
        self.b=b
        self.sym=b.symbols
        self.r=Resolution(b)
        self.anc=self.r.ancestors
        self.desc=defaultdict(set)
        for cls,chain in self.anc.items():
            for k in chain:
                self.desc[k].add(cls)
        self.c=Counter()
        self.ids=defaultdict(list)
        self.raw={}
        self.origins=defaultdict(list)
        self.events={}
        for row in base.execute('select * from site where cat=? order by at,kind',(cat,)):
            if row['kind']=='virtual':
                if row['retained']>1:
                    self.raw[row['at']]=row
                    self.origins[row['src']].append(row['at'])
            elif row['kind']!='constructed':
                self.events[row['at']]=row
        self.handlers=defaultdict(list)
        for at,kind,dst in base.execute('select at,kind,dst from target where cat=? order by at,kind,dst',(cat,)):
            (self.ids if kind=='virtual' else self.handlers)[at].append(dst)
        self.pending=defaultdict(list)
        self.details={}
        self.incoming=defaultdict(list)
        self.observers=set()
        self.registrations=defaultdict(list)
        self.writes=defaultdict(list)
        self.removals=defaultdict(list)
        self.classify()

    def classify(self):
        for at,row in self.raw.items():
            proof=json.loads(row['proof'])['receiverProof']
            self.details[at]=proof
            basis=proof['source']
            if basis in ('implicit self','self','parameter','call result'):
                self.pending[row['src']].append(at)
        self.special=set(self.events)|set(self.raw)
        for at,dsts in self.ids.items():
            if any(k in self.pending for k in dsts):
                self.special.add(at)

    def label(self,k):
        return self.sym[k].name

    def labels(self,ids):
        return ', '.join(map(self.label,ids))

    def typed(self,body,t,i):
        fact=classes(t,self.b)
        bound=local_source(body,t,i)
        if bound and len(fact)==1:
            current=bounded_types(classes(bound[0],self.b),fact[0],self.anc)
            if current:
                return list(current),dict(local=t.proof(),assignment=bound[1],assigned=bound[0].proof())
        return fact,t.proof()

    def scan(self):
        self.sub={};self.local={}
        for f,ops in self.b.bodies():
            self.c['bodies']+=1
            body=None
            for i,(op,at,pc) in enumerate(ops):
                if op not in (36,37):
                    continue
                self.c['calls']+=1
                special=at in self.special
                k=uint(self.b.data,at+5)
                s=self.sym[k] if op==36 else None
                board=s and self.label(s.parent)=='IBlackboard' and s.name.startswith(('Set','Signal','RegisterListener','RegisterDelayedListener','UnregisterListener','UnregisterDelayedListener'))
                if not special and not board and not (s and k in self.pending):
                    continue
                if body is None:
                    body=Body(self.b,f,ops,self.ids)
                try:
                    recv=body.receiver(i)
                    types,rproof=self.typed(body,recv,i)
                except Unknown:
                    recv,types,rproof=None,[],{}
                if at in self.raw:
                    if 'assignment' in rproof:
                        prior=self.ids[at]
                        ids=restrict(prior,types,self.r)
                        if len(ids)<len(prior):
                            self.local[at]=(ids,rproof)
                    if recv and recv.source=='call result' and recv.at in self.ids:
                        # Nested receiver may itself be a virtual call on this same object.
                        inner=next(j for j in range(i-1,-1,-1) if ops[j][1]==recv.at)
                        try:
                            if body.receiver(inner).source in ('implicit self','self'):
                                self.sub[at]=recv.at
                        except Unknown:
                            pass
                if board or at in self.events:
                    self.event(f,body,i,board,types,rproof)
                for target in ([k] if op==36 else self.ids[at]):
                    if target not in self.pending:
                        continue
                    target_f=self.sym[target]
                    target_types=bounded_types(types,target_f.parent,self.anc) if not target_f.flags&1 else ()
                    params={}
                    if target_f.parameters and any(self.details[a]['source']=='parameter' for a in self.pending[target]):
                        try:
                            args=body.arguments(i)
                        except Unknown:
                            args=[]
                        for arg,pid in zip(args,target_f.parameters):
                            p=self.sym[pid]
                            if p.flags&2:
                                continue
                            ids,proof=self.typed(body,arg,i)
                            declared=self.b.classes.get(typename(self.label(p.type)))
                            possible=bounded_types(ids,declared,self.anc)
                            if possible:
                                params[p.name]=(possible,proof)
                    self.incoming[target].append((f.id,at,'direct' if op==36 else 'virtual',target_types,rproof,params))
            if body and f.id in self.pending:
                for at in self.pending[f.id]:
                    proof=self.details[at]
                    if proof['source']!='parameter':
                        continue
                    seen=[n for op,n,_ in ops if op==25 and self.label(uint(body.d,n+1))==proof['name']]
                    if not seen or seen[0]!=proof['at'] or any(op in (28,29) or (op in (31,32) and SHORT(body.d,a+1)[0]<0) for op,a,_ in ops):
                        proof['unsafe']=True
        for k in self.origins:
            self.frames(k)
        self.link_events()
        return dict(self.c)

    @lru_cache(maxsize=8192)
    def implicit_choices(self,src,mode,types,at):
        # In a virtual entry, a child overriding the entry method cannot select
        # its inherited body by that same dispatch. Direct/super calls need no such filter.
        f=self.sym[src]
        choices=set()
        for typ in types:
            choices.update(self.desc[typ])
        if mode=='virtual':
            family=self.b.dispatch[f.name]
            overriding={self.sym[k].parent for k in family if self.sym[k].parent!=f.parent}
            choices={k for k in choices if not any(x in overriding for x in self.anc[k][:self.anc[k].index(f.parent)])}
        ids=self.ids[at]
        owners=defaultdict(list)
        for k in ids:
            owners[self.sym[k].parent].append(k)
        targets=set()
        for typ in choices:
            first=next((x for x in self.anc[typ] if x in owners),None)
            if first is None:
                return tuple(ids)
            targets.update(owners[first])
        return tuple(sorted(targets)) if targets else tuple(ids)

    def frames(self,src):
        for at in self.origins[src]:
            row=self.raw[at]
            original=self.ids[at]
            current,detail=self.local.get(at,(original,{}))
            self.c['sites']+=1
            self.c['priorTargets']+=len(original)
            self.c['localNarrowed']+=len(current)<len(original)
            self.c['localSingle']+=len(current)==1
            reason='No unconditional change to the stored alternatives.'
            if detail:
                reason='The first use of the assigned local keeps only implementations compatible with its source type.'
            scopes=reduced=singles=0
            p=self.details[at]
            if at in self.pending[src]:
                for caller,site,mode,types,proof,args in self.incoming[src]:
                    ids=tuple(current)
                    basis=p['source']
                    arg=''
                    value=proof
                    info=''
                    if basis in ('self','implicit self') and types:
                        ids=self.implicit_choices(src,mode,types,at)
                        info='Same receiver as the enclosing method.'
                        if mode=='virtual':
                            info+=' Classes overriding the entry method dispatch to a different body.'
                    elif basis=='call result' and types and at in self.sub:
                        inner=self.sub[at]
                        candidates=self.implicit_choices(src,mode,types,inner)
                        names=tuple(sorted({self.label(self.sym[t].type) for t in candidates}))
                        out=classes(Term(inner,'return types',names),self.b)
                        if not out:
                            continue
                        ids=restrict(current,out,self.r)
                        arg=self.labels(out)
                        value=dict(receiver=proof,returnSite=inner,implementations=candidates)
                        info='The nested virtual call uses this receiver. Its possible return types constrain the next call.'
                    elif basis=='parameter' and not p.get('unsafe') and p['name'] in args:
                        bound,value=args[p['name']]
                        ids=restrict(current,bound,self.r)
                        arg=p['name']+' · '+self.labels(bound)
                        info='The supplied argument constrains the first use of this non-output parameter.'
                    if not info:
                        continue
                    check(ids and set(ids)<=set(original),'Unexpected context target')
                    scopes+=1
                    singles+=len(ids)==1
                    reduced+=len(ids)<len(original)
                    if mode in ('listener','request'):
                        info+=' Conditional on native '+mode+' delivery.'
                        self.c['deliveryContexts']+=1
                    self.out.execute('insert into frame values(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (self.cat,src,at,caller,site,mode,self.labels(types),arg,len(original),len(ids),info,compact(value),compact(ids)))
            self.c.update(contexts=scopes,narrowedContexts=reduced,singleContexts=singles,contextSites=bool(scopes),
                          narrowedSites=bool(reduced or detail),singleSites=bool(singles or len(current)==1),
                          incomingNarrowedSites=bool(reduced))
            self.out.execute('insert into site values(?,?,?,?,?,?,?,?,?,?,?,?)',
                (self.cat,src,at,row['name'],p['source'],len(original),len(current),compact(current),scopes,reduced,reason,compact(detail)))

    def event(self,f,body,i,board,types,rproof):
        op,at,pc=body.ops[i]
        row=self.events.get(at)
        name=row['name'] if row else self.label(uint(body.d,at+5))
        if row:
            kind=row['kind']
        elif name.startswith('Set'):
            kind='write'
        elif name.startswith('Signal'):
            kind='signal'
        else:
            self.c['unclassifiedBoardSites']+=1
            return
        self.c[kind]+=1
        try:
            parts=argument_slices(body,i)
        except Unknown:
            parts=[]
        arg=row['argument'] if row else ''
        payload=''
        handlers=list(self.handlers[at])
        receiver=row['receiver'] if row else self.labels(types)
        evidence=row['evidence'] if row else 'Stored blackboard call.'
        proof=dict(context=rproof)
        channel=handle=None
        if board:
            self.c['boardCalls']+=1
            # Derive the field from the exact first operand, not any nearby key.
            if parts:
                channel=field_operand(body,parts[0])
                if channel:
                    ch=self.sym[channel]
                    typ=self.label(ch.type)
                    if not typ.startswith('BlackboardID'):
                        channel=None
                    else:
                        self.c['typedBoardCalls']+=1
                        self.out.execute('insert or ignore into channel values(?,?,?,?,?,?)',
                            (self.cat,channel,self.label(ch.parent),ch.name,typ,ch.at))
                        proof['field']=parts[0][2].proof()
                        evidence+=' Exact blackboard field '+self.label(ch.parent)+'.'+ch.name+'.'
                if kind=='subscription':
                    start=body.context.get(body.end(i),i)
                    if start>=2 and body.ops[start-2][0]==22 and body.ops[start-1][0]==26:
                        handle=uint(body.d,body.ops[start-1][1]+1)
                        proof['handleAt']=body.ops[start-1][1]
                    if channel:
                        self.registrations[channel].append((at,handle))
                elif kind=='unsubscription' and len(parts)>1:
                    handle=field_operand(body,parts[1])
                    if handle:
                        proof['handleAt']=parts[1][2].at
                    if channel:
                        self.removals[channel].append((at,handle))
                if kind in ('write','signal'):
                    selector=self.sym[uint(body.d,at+5)]
                    if kind=='write' and len(parts)>1 and len(selector.parameters)>1:
                        payload=self.label(self.sym[selector.parameters[1]].type)
                        part=parts[1][2]
                        proof['value']=part.proof()
                        if body.ops[parts[1][0]][0] in (19,20):
                            proof['value']['literal']=body.ops[parts[1][0]][0]==19
                    if kind=='write' and len(parts)>2 and body.ops[parts[2][0]][0] in (19,20):
                        proof['forceFire']=body.ops[parts[2][0]][0]==19
                    if channel:
                        self.writes[channel].append(at)
        if kind=='dispatch':
            payload=arg
            receiver=self.labels(types)
            if name=='DelayEvent' and parts:
                receiver=self.labels(classes(parts[0][2],self.b))
                proof['eventRecipient']=parts[0][2].proof()
            if name=='QueueEventForEntityID':
                receiver=''
            if types and name in ('QueueEvent','QueueRequest'):
                aligned=[k for k in handlers if any(self.sym[k].parent in self.anc[t] or t in self.anc[self.sym[k].parent] for t in types)]
                proof['aligned']=aligned
                self.c['receiverAndPayload']+=bool(aligned)
                self.c['receiverDistinguished']+=bool(aligned and len(aligned)<len(handlers))
                if aligned:
                    evidence+=' Matching receiver classes are marked. Other handlers remain available.'
        if row:
            proof['dispatch']=json.loads(row['proof'])
        if kind=='subscription' and handlers and op==36:
            fn=self.sym[uint(body.d,at+5)]
            obj=next((n for n,p in enumerate(fn.parameters) if self.label(p) in ('obj','listener','object')
                      and typename(self.label(self.sym[p].type))=='IScriptable'),None)
            if obj is not None and obj<len(parts):
                listener=parts[obj][2]
                for target in handlers:
                    if target not in self.pending:
                        continue
                    bound=bounded_types(classes(listener,self.b),self.sym[target].parent,self.anc)
                    if bound:
                        self.incoming[target].append((f.id,at,'listener',bound,listener.proof(),{}))
        if kind=='dispatch' and name=='QueueRequest' and receiver:
            for target in handlers:
                if target not in self.pending or target not in proof.get('aligned',()):
                    continue
                bound=bounded_types(types,self.sym[target].parent,self.anc)
                if bound:
                    self.incoming[target].append((f.id,at,'request',bound,rproof,{}))
        self.out.execute('insert into event values(?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (self.cat,f.id,at,kind,name,receiver,arg,evidence,channel,handle,payload,compact(proof),compact(handlers)))
        self.observers.add((f.id,at))
        self.observers.update((fn,at) for fn in handlers)

    def link_events(self):
        self.out.executemany('insert into observer values(?,?,?)',((self.cat,k,at) for k,at in sorted(self.observers)))
        for field,regs in self.registrations.items():
            writers=self.writes[field]
            self.c['observedFields']+=1
            self.c['fieldsWithSender']+=bool(writers)
            self.c['registrationsWithSender']+=len(regs) if writers else 0
            self.c['writerSites']+=len(writers)
            self.c['fieldLinks']+=len(regs)*len(writers)
            for listener,handle in regs:
                self.out.executemany('insert into sender values(?,?,?)',((self.cat,site,listener) for site in writers))
                if handle:
                    ends=[site for site,h in self.removals[field] if h==handle]
                    self.out.executemany('insert into removal values(?,?,?)',((self.cat,end,listener) for end in ends))
                    self.c['registrationPairs']+=len(ends)
                    self.c['registrationsWithRemoval']+=bool(ends)


def build():
    meta=pins()
    meta['version']=VERSION
    meta['priorReceipt']=sha256(BASELINE.read_bytes()).hexdigest()
    stage=DB.with_suffix('.'+uuid4().hex+'.sqlite')
    with closing(sqlite3.connect(stage)) as db,closing(open_readonly(DISPATCH)) as base:
        db.executescript('pragma journal_mode=off;pragma synchronous=off;'+DDL)
        old=dict(base.execute('select * from metadata'))
        meta['previousVersion']=old['version']
        for cat,root in ROOTS.items():
            meta[cat+'Prior']=old[cat+'Counts']
            with graph(cat) as (src,receipt):
                data=(root/'r6/cache/final.redscripts').read_bytes()
                check(receipt['sha256']==meta[cat+'Sha256']==sha256(data).hexdigest(),'Script fingerprint')
                check(all(meta[k]==old[k] for k in ('generation',cat,cat+'Sha256')),'Dispatch inputs')
                scan=Review(cat,db,src,base,Bundle(data))
                counts=scan.scan()
                meta[cat+'Counts']=compact(counts)
                print(cat,counts,flush=True)
                scan.implicit_choices.cache_clear()
                del scan
        db.executemany('insert into metadata values(?,?)',meta.items())
        db.executescript(INDEXES)
        db.commit()
        check(db.execute('pragma quick_check').fetchone()[0]=='ok','Stage integrity')
    return stage


def examples(cat,db,src):
    from edgedb.p4_context import Reader
    read=Reader(cat,db,src)
    out=[]
    def fn(owner,name):
        return src.execute("select id from symbol where cat=? and kind='function' and owner=? and name=?",
                           (cat,owner,name)).fetchone()[0]
    def add(title,detail,kind,k,row):
        f=read.symbol(k)
        out.append(dict(id=k,owner=f['owner'],name=f['name'],at=row['at'],kind=kind,title=title,detail=detail))
        return out[-1]
    k=fn('Device','PushPersistentData;')
    parts=[]
    for receiver in ('SecurityTurret','SurveillanceCamera'):
        row=db.execute("""select * from frame where cat=? and src=? and receiver=? and retained=1 and prior>100
            order by at,site limit 1""",(cat,k,receiver)).fetchone()
        frame=read.frame(row)
        check(frame['targets'][0]['owner']==receiver,'Wrong controller')
        parts.append(frame)
    check(len({p['at'] for p in parts})==1,'Different virtual sites')
    ex=add('One call, two receivers',f"The same GetDevicePS call has {parts[0]['prior']} prior candidates. The turret caller and surveillance camera caller each retain their own implementation.",
           'context',k,parts[0])
    ex['contexts']=parts
    k=fn('VehicleComponentPS','GetQuickHackActions;array<DeviceAction>script_ref<GetActionsContext>')
    row=db.execute("""select * from site where cat=? and src=? and retained=1 and
        json_extract(proof,'$.assigned.name')='ActionVehicleOverrideForceBrakes;'""",(cat,k)).fetchone()
    check(row and row['prior']==2,'Vehicle local control')
    ex=add('Vehicle brake action','The currentAction local receives a VehicleOverrideForceBrakes result. At its first use only one SetObjectActionID implementation fits that class.',
           'local',k,row)
    ex['site']=read.site(row)
    k=fn('TogglePower','IsAvailable;ScriptableDeviceComponentPS')
    row=db.execute("""select * from frame where cat=? and src=? and argument like '%GenericDeviceControllerPS'
        and prior>1 and retained=1 order by at,site limit 1""",(cat,k)).fetchone()
    ex=add('Power switch argument',f"The device parameter narrows GetDeviceStatusAction from {row['prior']} candidates to one when the caller supplies GenericDeviceControllerPS.",
           'context',k,row)
    ex['contexts']=[read.frame(row)]
    k=fn('HUDManager','RegisterUICallbacks;')
    row=db.execute("""select * from event where cat=? and src=? and argument='OnScannerUIVisibleChanged'""",
                   (cat,k)).fetchone()
    event=read.event(row)
    check(event['field']['name']=='UIVisible' and {v['relation'] for v in event['links']}=={'sender','removal'}
          and any(v['source']['owner']=='scannerGameController' and v['payload']=='Bool' for v in event['links']),
          'Scanner callback')
    ex=add('Scanner visibility','ShowScanner writes a Boolean to the same UIVisible field used by the HUD callback. The unregister call shares its key and handle. The active board instance and timing are unknown.',
           'event',k,row)
    ex['event']=event
    k=fn('gameLootContainerBase','EvaluateLootQualityEvent;')
    row=db.execute("select * from event where cat=? and src=? and argument='gameEvaluateLootQualityEvent'",(cat,k)).fetchone()
    event=read.event(row)
    check(len(event['proof']['aligned'])==1 and len(event['targets'])>1,'Loot recipient')
    ex=add('Loot quality event',f"The event payload matches {len(event['targets'])} handler declarations. One also fits the stored loot container receiver. Other handlers remain visible because native routing can involve another object.",'event',k,row)
    ex['event']=event
    return out


def report(path):
    meta=pins()
    result=dict(version=VERSION,generation=meta['generation'],catalogs={},
        scope='Caller-specific alternatives and shared field declarations. Static evidence only. Unknown routes and the original virtual graph remain available.')
    with closing(open_readonly(path)) as db,closing(open_readonly(DISPATCH)) as base:
        p=dict(db.execute('select * from metadata'))
        prior=dict(base.execute('select * from metadata'))
        check(p['version']==VERSION and p['priorReceipt']==sha256(BASELINE.read_bytes()).hexdigest(),'Stale context')
        check(all(p[k]==meta[k]==prior[k] for k in meta if k!='version'),'Evidence drift')
        for cat in ROOTS:
            c=json.loads(p[cat+'Counts'])
            old=json.loads(prior[cat+'Counts'])
            check(p[cat+'Prior']==prior[cat+'Counts'] and all(c[k]==old[k] for k in
                 ('calls','bodies','subscription','unsubscription','dispatch')),'Population mismatch')
            mapping=defaultdict(set)
            for at,dst in base.execute("""select t.at,t.dst from target t join site s using(cat,at,kind)
                    where s.cat=? and s.kind='virtual' and s.retained>1""",(cat,)):
                mapping[at].add(dst)
            check(len(mapping)==c['sites']==old['afterAmbiguous'],'Missing virtual sites')
            retained={}
            raw=(ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
            for r in db.execute('select * from site where cat=?',(cat,)):
                check(raw[r['at']]==37,'Expected virtual opcode')
                if r['retained']<r['prior']:
                    proof=json.loads(r['proof'])
                    pos=proof['assignment']
                    check(raw[pos]==22 and raw[pos+1]==24 and raw[proof['local']['at']]==24 and
                          uint(raw,pos+2)==uint(raw,proof['local']['at']+1),'Different stack local')
                ids=set(json.loads(r['ids']))
                check(0<len(ids)==r['retained'] and ids<=mapping[r['at']] and
                      len(mapping[r['at']])==r['prior'],'Invalid site set')
                retained[r['at']]=ids
            check(len(retained)==len(mapping),'Missing review')
            incoming={(at,dst) for at,dst in base.execute("select at,dst from target where cat=? and kind in ('virtual','subscription','dispatch')",(cat,))}
            frames=0
            for r in db.execute('select * from frame where cat=?',(cat,)):
                ids=set(json.loads(r['ids']))
                check(0<len(ids)==r['retained'] and ids<=retained[r['at']],'Invented target')
                if r['mode']=='direct':
                    check(raw[r['site']]==36 and uint(raw,r['site']+5)==r['src'],'Wrong enclosing direct call')
                else:
                    check((r['site'],r['src']) in incoming,'Unsupported incoming alternative')
                frames+=1
            check(frames==c['contexts'],'Unaccounted frames')
            for r in db.execute('select * from event where cat=?',(cat,)):
                check(raw[r['at']] in (36,37),'Event opcode mismatch')
                if r['handle']:
                    proof=json.loads(r['proof'])
                    check(raw[proof['handleAt']] in (26,40,41),'Handle operand missing')
                    if raw[proof['handleAt']]!=41:
                        check(uint(raw,proof['handleAt']+1)==r['handle'],'Handle symbol mismatch')
            for kind in ('sender','removal'):
                pairs=db.execute(f"""select count(*),sum(a.channel=b.channel),sum(a.handle=b.handle)
                    from {kind} s join event a on a.cat=s.cat and a.at=s.at
                    join event b on b.cat=s.cat and b.at=s.registration where s.cat=?""",(cat,)).fetchone()
                check(pairs[0]==pairs[1]==c['fieldLinks' if kind=='sender' else 'registrationPairs']
                      and (kind=='sender' or pairs[0]==pairs[2]),'Blackboard link mismatch')
            with graph(cat) as (src,receipt):
                controls=examples(cat,db,src)
            findings=[
                dict(title='Local assignments',detail=f"{c['localSingle']} sites retain a single compatible method after following the local's assigned type to its first use."),
                dict(title='Caller context',detail=f"{c['incomingNarrowedSites']:,} more sites narrow for at least one caller. {c['singleContexts']:,} contexts have one candidate. Other callers can select different implementations."),
                dict(title='Blackboard signals',detail=f"{c['fieldsWithSender']} of {c['observedFields']} listener fields have a script writer or signal. {c['registrationsWithRemoval']} registrations also have a removal with the same field and handle."),
                dict(title='Event routing',detail=f"{c['receiverAndPayload']} queue sites have a handler compatible with both payload and receiver. At {c['receiverDistinguished']} sites this distinguishes a subset of the payload matches.")]
            result['catalogs'][cat]=dict(receipt,sha=receipt['sha256'],counts=c,findings=findings,examples=controls,
                summary=f"Of {c['sites']:,} multi-target calls, {c['narrowedSites']:,} narrow in at least one context. {c['singleSites']:,} have a single compatible target in at least one case.")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    with exclusive(DEST,'p4-context'):
        if args.check:
            check(report(DB)==json.loads(REPORT.read_bytes()),'Stale report')
        else:
            tmp=build()
            r=report(tmp)
            file=REPORT.with_suffix('.stage.json')
            file.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
            tmp.replace(DB)
            file.replace(REPORT)
        print('Both execution-context passes verified.')


if __name__=='__main__':
    main()

