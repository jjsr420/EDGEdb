"""Follow same-object calls to a fixed point, trace boundaries and compare event lifetimes."""
from collections import Counter,defaultdict,deque
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
from itertools import product
import argparse,json,sqlite3,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_context import (DB as PRIOR,REPORT as BASELINE,DISPATCH,ROOTS,DEST,graph,pins,check,
    Body,Unknown,Bundle,Resolution,classes,compact,local_source,SHORT,uint,open_readonly,exclusive)
from tools.p4_scripts_reader import code
from edgedb.gameplay import identifier
from tools.p4_records import TARGET as RECORDS

DB=DEST/'p4-execution.sqlite'
REPORT=ROOT/'planning/p4-execution.json'
VERSION='p4-execution-1'
DDL="""
create table metadata(key text primary key,value text);
create table node(cat text,id integer,kind text,callback integer,nativePath text,directPath text,callbackPath text,
                  primary key(cat,id)) without rowid;
create table edge(cat text,src integer,at integer,dst integer,mode text,alternatives integer,
                  primary key(cat,at,dst)) without rowid;
create table chain(cat text,src integer,at integer,depth integer,receiver text,prior integer,previous integer,
                   retained integer,ids text,steps text,classes text,added integer);
create table dynamic(cat text,src integer,at integer,name text,prior text,template text,found integer,
                     primary key(cat,at)) without rowid;
create table expansion(cat text,src integer,at integer,value text,key text,steps text,proof text,kind text,matches text);
create table lifetime(cat text,src integer,at integer,removedBy integer,removal integer,api text,subject text,
                      selector text,listener text,argument text,ids text,rule text);
create table related(cat text,fn integer,kind text,item integer,primary key(cat,fn,kind,item)) without rowid;
"""
INDEXES="""
create index forward on edge(cat,src,at);
create index backward on edge(cat,dst,at);
create index by_origin on dynamic(cat,src,at);
create index by_site on chain(cat,at);
create index by_operation on expansion(cat,at);
"""


def routes(seeds,adj,direct=False):
    """Multi-source breadth-first traversal. One minimum-hop witness per reachable function."""
    path={k:() for k in sorted(seeds)}
    pending=deque(path)
    while pending:
        cur=pending.popleft()
        for other,at,virtual in adj.get(cur,()):
            if other in path or (virtual and direct):
                continue
            path[other]=((at,cur),)+path[cur]
            pending.append(other)
    return path


def substitute(parts,values):
    """Each parameter is resolved against one invocation, never across call sites."""
    out=[]
    for p in parts:
        if isinstance(p,str):
            out.append(p)
        elif p in values:
            out.extend(values[p])
        else:
            return
    return tuple(out)


def simplify(expr,body,i,proof):
    # A reference parameter identifies a caller operand, not an immutable runtime value.
    if expr.source in ('literal','literal concatenation') and expr.value is not None:
        if expr.types in (('String',),('TweakDBID',)):
            proof.append(expr.proof())
            return (expr.value,)
    if expr.source=='concatenation' and len(expr.parts)==2:
        left,right=(simplify(x,body,i,proof) for x in expr.parts)
        if left and right:
            return left+right
    if expr.source=='local':
        old=local_source(body,expr,i)
        if old:
            proof.append(dict(at=old[1],local=expr.proof()))
            return simplify(old[0],body,i,proof)
    if expr.source=='parameter':
        d,ops=body.d,body.ops
        k=uint(d,expr.at+1)
        if body.syms[k].flags&2 or k not in body.f.parameters:
            return
        for op,a,_ in ops:
            if op in (28,29) or (op in (31,32) and SHORT(d,a+1)[0]<0):
                return
            if op==25 and a<expr.at and uint(d,a+1)==k:
                return
        proof.append(expr.proof())
        return (body.f.parameters.index(k),)


PAIRS={'RegisterToCallback':'UnregisterFromCallback',
       'RegisterToGlobalInputCallback':'UnregisterFromGlobalInputCallback',
       'RegisterToEvent':'UnregisterFromEvent','RegisterScriptCallback':'UnregisterScriptCallback',
       'RegisterInputListener':'UnregisterInputListener'}
FAMILY={v:k for k,v in PAIRS.items()}|{k:k for k in PAIRS}


def event_key(row,b):
    """Use declaring class, concrete subject operand, selector and listener, not just a name."""
    name=row['name']
    if name not in FAMILY or b.data[row['at']]!=36:
        return
    api=FAMILY[name]
    entry=b.symbols[uint(b.data,row['at']+5)]
    owner=b.symbols[row['src']].parent
    proof=json.loads(row['proof'])
    args=proof['dispatch']['arguments']
    obj=proof['context']
    if len(args)!=len(entry.parameters):
        return
    params={b.symbols[k].name:v for k,v in zip(entry.parameters,args)}
    if 'self' in params:
        obj=params['self']
    if obj.get('source') in ('implicit self','self'):
        subject='self'
    elif obj.get('source')=='field' and b.data[obj['at']]==26:
        subject='field '+str(uint(b.data,obj['at']+1))+' '+obj['name']
    else:
        return
    listener=next((params[k] for k in ('listener','object','obj') if k in params),{})
    if listener.get('source')!='self' or not owner:
        return
    argument=row['argument']
    if api!='RegisterInputListener' and (not argument or not json.loads(row['ids'])):
        return
    selector=''
    for k,p in params.items():
        if k in ('listener','object','obj','self','func','functionName','funcName'):
            continue
        if selector:
            return
        if p.get('source') in ('literal','enum') and p.get('value'):
            selector=p['types'][0]+'.'+p['value']
        elif api=='RegisterInputListener' and p.get('source')=='scalar' and b.data[p['at']]==0:
            selector='(omitted)'
        else:
            return
    return (api,entry.parent,owner,subject,argument),selector


def event_rule(api,start,stop):
    if api=='RegisterScriptCallback' and start and not stop:
        return 'Removal has no event-type parameter.'
    if api=='RegisterInputListener' and stop=='(omitted)' and start:
        return 'Removal omits the input selector. Its scope is unknown.'
    if start and start==stop:
        return 'Same selector, subject and listener class.'


def enum_template(expr,body,loc,proof):
    """Accept exact enum operands, with or without the explicit Int32-to-Int64 conversion."""
    if expr.source in ('literal','literal concatenation') and expr.types==('String',):
        return [expr.value]
    if expr.source=='concatenation' and len(expr.parts)==2:
        left,right=(enum_template(x,body,loc,proof) for x in expr.parts)
        if left and right:
            return left+right
    if expr.source!='call result' or expr.label!='EnumValueToString':
        return
    i=loc[expr.at]
    end=body.pos[body.end(i)-1]
    ops=body.ops
    if i+3>=end or [x[0] for x in ops[i:i+3]]!=[36,102,16]:
        return
    text=body.b.strings[uint(body.d,ops[i+2][1]+1)]
    j=i+3
    if ops[j][0]==36:
        if body.syms[uint(body.d,ops[j][1]+5)].name!='Cast;Int32;Int64' or ops[end-1][0]!=38:
            return
        j+=1
        end-=1
    if j>=end or ops[j][0]!=88 or body.syms[uint(body.d,ops[j][1]+1)].name!=text:
        return
    value,stop=body.read(j+1)
    if stop!=end or value.types!=(text,):
        return
    proof.append(dict(at=expr.at,enum=text,operand=value.proof()))
    return [dict(enum=text)]


def expansion_evidence(records,editions,known,key,value):
    if key is None:
        return dict(cname=value in known)
    out={}
    for edition,s in editions.items():
        owner=records.execute('select name,kind,at from owner where s=? and k=?',(s,int(key))).fetchone()
        if owner and owner['name']==value:
            out[edition]=dict(match='record',kind=owner['kind'],at=owner['at'])
        else:
            flat=records.execute('select at,field,method from directory where s=? and k=?',(s,int(key))).fetchone()
            if flat:
                out[edition]=dict(match='flat key',at=flat['at'],field=flat['field'],method=flat['method'])
    return out


class Scan:
    def __init__(self,cat,b,out,ctx,disp):
        self.cat,self.b,self.out,self.ctx,self.disp=cat,b,out,ctx,disp
        self.sym=b.symbols
        self.anc=Resolution(b).ancestors
        self.desc=defaultdict(set)
        for cls,ancestors in self.anc.items():
            for k in ancestors:
                self.desc[k].add(cls)
        self.virtual=defaultdict(list)
        for at,dst in disp.execute("select at,dst from target where cat=? and kind='virtual' order by at,dst",(cat,)):
            self.virtual[at].append(dst)
        self.sites=dict()
        self.origins=defaultdict(list)
        for row in ctx.execute('select * from site where cat=? order by at',(cat,)):
            self.sites[row['at']]=row
            self.virtual[row['at']]=json.loads(row['ids'])
            if row['basis'] in ('self','implicit self'):
                self.origins[row['src']].append(row['at'])
        self.best={at:min(r['retained'],r['prior']) for at,r in self.sites.items()}
        self.frame={}
        for at,site,retained in ctx.execute('select at,site,retained from frame where cat=?',(cat,)):
            self.best[at]=min(retained,self.best[at])
            self.frame[at,site]=retained
        self.c=Counter(sites=len(self.sites),priorNarrowed=sum(v<self.sites[k]['prior'] for k,v in self.best.items()),
                       priorSingle=sum(v==1 for v in self.best.values()))
        self.forward=defaultdict(list)
        self.back=defaultdict(list)
        self.body=lru_cache(maxsize=192)(self.body)
        self.partition=lru_cache(maxsize=9000)(self.partition)

    def body(self,k):
        f=self.sym[k]
        ops=code(self.b.data,f.body,f.end,uint(self.b.data,f.body-4))
        return Body(self.b,f,ops,self.virtual),{op[1]:i for i,op in enumerate(ops) if op[0] in (36,37)}

    def insert(self,table,values,observers):
        row=self.out.execute('insert into '+table+' values(?'+',?'*len(values)+')',(self.cat,*values))
        self.out.executemany('insert into related values(?,?,?,?)',((self.cat,k,table,row.lastrowid) for k in sorted(set(observers))))

    def graph(self):
        funcs=[s for s in self.sym if s.tag==5]
        natives={s.id for s in funcs if s.flags&16}
        callbacks={s.id for s in funcs if s.flags&64}
        bodies={s.id for s in funcs if s.body}
        native_sites=set()
        def edges():
            for f,ops in self.b.bodies():
                for op,at,_ in ops:
                    if op not in (36,37):
                        continue
                    self.c['calls']+=1
                    ids=self.virtual[at] if op==37 else [uint(self.b.data,at+5)]
                    check(ids,'Missing target')
                    if any(k in natives for k in ids):
                        native_sites.add(at)
                    for dst in ids:
                        self.c['edges']+=1
                        self.forward[f.id].append((dst,at,op==37))
                        self.back[dst].append((f.id,at,op==37))
                        yield (self.cat,f.id,at,dst,'virtual' if op==37 else 'direct',len(ids))
        self.out.executemany('insert into edge values(?,?,?,?,?,?)',edges())
        native=routes(natives,self.back)
        direct=routes(natives,self.back,True)
        incoming=routes(callbacks,self.forward)
        self.c.update(functions=len(funcs),bodies=len(bodies),nativeFunctions=len(natives),nativeSites=len(native_sites),
            nativeCalled=sum(k in self.back for k in natives),callbacks=len(callbacks),nativeReachable=len(bodies&native.keys()),
            directReachable=len(bodies&direct.keys()),callbackReachable=len(bodies&incoming.keys()),
            callbackToNative=len(callbacks&native.keys()),noBody=len(funcs)-len(natives)-len(bodies),
            maxNativeDepth=max(map(len,native.values())),maxCallbackDepth=max(map(len,incoming.values())))
        def rows():
            for f in funcs:
                k=f.id
                yield (self.cat,k,'native' if k in natives else 'compiled' if f.body else 'declaration',
                       int(k in callbacks),*(compact(p[k]) if k in p else None for p in (native,direct,incoming)))
        self.out.executemany('insert into node values(?,?,?,?,?,?,?)',rows())

    def partition(self,at):
        owners=defaultdict(set)
        for k in self.virtual[at]:
            owners[self.sym[k].parent].add(k)
        # Map actual classes to nearest implementation. Preserve all declarations at the same level.
        result=defaultdict(set)
        for owner in owners:
            for cls in self.desc[owner]:
                first=next(k for k in self.anc[cls] if k in owners)
                for dst in owners[first]:
                    result[dst].add(cls)
        return result

    def chains(self):
        # Restrict the worklist to functions that can lead to an implicit receiver site.
        relevant=set(self.origins)
        work=deque(sorted(relevant))
        while work:
            k=work.popleft()
            for caller,at,virtual in self.back[k]:
                f=self.sym[caller]
                if f.parent and not f.flags&1 and caller not in relevant:
                    relevant.add(caller)
                    work.append(caller)
        arcs=defaultdict(list)
        pending=deque()
        seen=set()
        def push(k,group,path,receiver):
            state=(k,frozenset(group))
            if group and group!=self.desc[self.sym[k].parent] and state not in seen:
                seen.add(state)
                pending.append((k,state[1],path,receiver))
        for k in sorted(relevant):
            f=self.sym[k]
            if f.flags&1 or not f.parent:
                continue
            for caller,at,virtual in self.back[k]:
                body,loc=self.body(caller)
                try:
                    recv=body.receiver(loc[at])
                except Unknown:
                    continue
                types=classes(recv,self.b)
                if not types:
                    continue
                permitted=self.partition(at)[k] if virtual else self.desc[f.parent]
                possible=set().union(*(self.desc[t] for t in types)) & permitted
                step=(caller,at,k)
                if recv.source in ('self','implicit self') and caller in relevant:
                    arcs[caller].append((k,permitted,step))
                push(k,possible,(step,),', '.join(self.sym[t].name for t in types))
        best=self.best.copy()
        observed=set()
        while pending:
            k,group,path,receiver=pending.popleft()
            if len(path)>1:
                for at in self.origins.get(k,()):
                    previous=self.frame.get((at,path[-1][1]))
                    if previous is None or previous<=1:
                        continue
                    partition=self.partition(at)
                    ids=sorted(t for t,allowed in partition.items() if not group.isdisjoint(allowed))
                    if not ids or len(ids)>=previous:
                        continue
                    if any(not any(t in partition[j] for j in ids) for t in group):
                        continue
                    prior=self.sites[at]['prior']
                    best[at]=min(best[at],len(ids))
                    self.c['chains']+=1
                    self.c['chainSingles']+=len(ids)==1
                    self.c['maxChainDepth']=max(self.c['maxChainDepth'],len(path))
                    observed.add(at)
                    self.insert('chain',(k,at,len(path),receiver,prior,previous,len(ids),compact(ids),compact(path),
                                compact([self.sym[x].name for x in sorted(group)]),int(self.best[at]==prior)),
                                [k,*[x[0] for x in path]])
            for dst,allowed,step in arcs.get(k,()):
                push(dst,group.intersection(allowed),path+(step,),receiver)
        self.c.update(chainStates=len(seen),chainSites=len(observed),implicitSites=sum(map(len,self.origins.values())),
                      improvedSites=sum(v<self.best[a] for a,v in best.items()),
                      addedSites=sum(v<self.best[a]==self.sites[a]['prior'] for a,v in best.items()),
                      addedSingles=sum(v==1<self.best[a] for a,v in best.items()))
        self.c['narrowedSites']=self.c['priorNarrowed']+self.c['addedSites']
        self.c['singleSites']=self.c['priorSingle']+self.c['addedSingles']

    def names(self,records):
        editions=dict(records.execute('select edition,s from source where cat=?',(self.cat,)))
        known=set(self.b.names)
        enums=defaultdict(list)
        for member in self.sym:
            if member.tag==2:
                enums[self.sym[member.parent].name].append(member)
        for row in self.disp.execute("select * from site where cat=? and kind='constructed' order by at",(self.cat,)):
            k,at,name=row['src'],row['at'],row['name']
            self.c['names']+=1
            template=[]
            count=0
            body,loc=self.body(k)
            proof=[]
            enum=False
            if row['state']=='unknown' and name!='TDBID.Append':
                try:
                    args=body.arguments(loc[at])
                    if len(args)==1:
                        template=simplify(args[0],body,loc[at],proof) or []
                        if not template:
                            proof=[]
                            template=enum_template(args[0],body,loc,proof) or []
                            enum=bool(template and proof)
                except Unknown:
                    pass
            def save(value,path,facts,kind, at=at, k=k, name=name):
                if not value:
                    return 0
                if name=='TDBID.Create' and len(value.encode())>255:
                    return 0
                key=str(identifier(value)) if name=='TDBID.Create' else None
                hits=expansion_evidence(records,editions,known,key,value)
                self.insert('expansion',(k,at,value,key,compact(path),compact(facts),kind,compact(hits)),[k,*[x[0] for x in path]])
                self.c['cnameMatches']+=bool(hits.get('cname'))
                self.c['recordMatches']+=any(hits[e]['match']=='record' for e in editions if e in hits)
                self.c['flatMatches']+=any(hits[e]['match']=='flat key' for e in editions if e in hits)
                return 1
            if enum:
                groups=[enums[p['enum']] if isinstance(p,dict) else (p,) for p in template]
                for terms in product(*groups):
                    value=''.join(x if isinstance(x,str) else x.name for x in terms)
                    facts=proof+[dict(members=[x.id for x in terms if not isinstance(x,str)])]
                    count+=save(value,(),facts,'enum')
                self.c['enumAddedSites']+=bool(count)
                self.c['enumCombinations']+=count
            elif template:
                # Record each concrete caller path. Keep repeated parameters correlated.
                todo=deque([(k,template,(),proof)])
                while todo:
                    src,parts,path,facts=todo.popleft()
                    params={x for x in parts if type(x) is int}
                    if not params:
                        value=''.join(parts)
                        if save(value,path,facts,'operand'):
                            self.c['namePaths']+=1
                            self.c['suffixPaths']+=value.startswith('.')
                            self.c['maxNameDepth']=max(self.c['maxNameDepth'],len(path))
                            count+=1
                        continue
                    if len(path)>=6:
                        self.c['nameDepthStops']+=1
                        continue
                    for caller,site,virtual in self.back.get(src,()):
                        if any(x[1]==site for x in path):
                            continue
                        other,index=self.body(caller)
                        i=index[site]
                        try:
                            arguments=other.arguments(i)
                        except Unknown:
                            continue
                        evidence=[]
                        values={}
                        for j in sorted(params):
                            if j<len(arguments):
                                v=simplify(arguments[j],other,i,evidence)
                                if v:
                                    values[j]=v
                        nxt=substitute(parts,values)
                        if nxt:
                            todo.append((caller,nxt,((caller,site,src),)+path,facts+evidence))
                self.c['operandSites']+=bool(count)
            self.c['recoveredNames']+=bool(count)
            self.c['priorNames']+=row['state']!='unknown'
            self.out.execute('insert into dynamic values(?,?,?,?,?,?,?)',
                (self.cat,k,at,name,row['state'],compact(template),count))

    def lifetime(self):
        additions=[]
        removals=defaultdict(list)
        input_targets=defaultdict(list)
        for f in self.sym:
            if f.tag!=5 or not f.flags&64 or f.name not in ('OnAction','OnActionWithOwner'):
                continue
            types=[self.sym[self.sym[p].type].name for p in f.parameters]
            if types[:2]==['ListenerAction','ListenerActionConsumer']:
                input_targets[f.parent].append(f.id)
        for row in self.ctx.execute("select * from event where cat=? order by at",(self.cat,)):
            kind=row['kind']
            self.c[kind]+=1
            match=event_key(row,self.b)
            if not match:
                continue
            key,selector=match
            if kind=='subscription':
                additions.append((key,selector,row))
            else:
                removals[key].append((selector,row))
        self.c['eligibleRegistrations']=len(additions)
        unique=set()
        for key,selector,r in additions:
            api,decl,owner,subject,argument=key
            ids=set(json.loads(r['ids']))
            if api=='RegisterInputListener':
                ids={k for c in self.anc[owner] for k in input_targets[c]}
                self.c['inputHandlers']+=bool(ids)
                argument='OnAction / OnActionWithOwner signature candidates'
            for stop,u in removals.get(key,()):
                rule=event_rule(api,selector,stop)
                if not rule:
                    continue
                overlap=sorted(ids if api=='RegisterInputListener' else ids.intersection(json.loads(u['ids'])))
                if not overlap:
                    continue
                if api=='RegisterInputListener':
                    rule+=' Handler signatures are leads only.'
                unique.add(r['at'])
                self.c['lifetimePairs']+=1
                self.c['exactPairs']+=selector==stop and stop!='(omitted)'
                self.c['inputPairs']+=api=='RegisterInputListener'
                self.insert('lifetime',(r['src'],r['at'],u['src'],u['at'],api,subject,selector,self.sym[owner].name,
                                        argument,compact(overlap),rule),[r['src'],u['src'],*overlap])
        self.c.update(pairedRegistrations=len(unique),
                      priorPairs=self.ctx.execute('select count(*) from removal where cat=?',(self.cat,)).fetchone()[0])

    def run(self):
        self.graph()
        self.chains()
        with closing(open_readonly(RECORDS)) as records:
            self.names(records)
        self.lifetime()
        print(self.cat,dict(self.c),flush=True)
        self.body.cache_clear()
        self.partition.cache_clear()
        return self.c


def build():
    stage=DB.with_name('p4-execution-'+uuid4().hex+'.sqlite')
    meta=pins()
    meta.update(version=VERSION,priorReceipt=sha256(BASELINE.read_bytes()).hexdigest())
    with closing(open_readonly(RECORDS)) as records:
        record_meta=dict(records.execute('select * from metadata'))
        check(all(record_meta[k]==meta[k] for k in ('generation',*ROOTS)),'Record index drift')
        for key,edition,digest in records.execute('select cat,edition,sha from source'):
            meta[key+edition]=digest
    with closing(sqlite3.connect(stage)) as out,closing(open_readonly(PRIOR)) as ctx,closing(open_readonly(DISPATCH)) as disp:
        old=dict(ctx.execute('select * from metadata'))
        prev=dict(disp.execute('select * from metadata'))
        meta['previousVersion']=old['version']
        out.executescript('pragma synchronous=OFF;pragma journal_mode=OFF;pragma temp_store=MEMORY;'+DDL)
        for cat,root in ROOTS.items():
            check(all(old[k]==prev[k]==meta[k] for k in ('generation',cat,cat+'Sha256')),'Input drift')
            check(old[cat+'Prior']==prev[cat+'Counts'],'Changed dispatch index')
            meta[cat+'Prior']=old[cat+'Counts']
            raw=(root/'r6/cache/final.redscripts').read_bytes()
            check(sha256(raw).hexdigest()==meta[cat+'Sha256'],'Changed script')
            scan=Scan(cat,Bundle(raw),out,ctx,disp)
            meta[cat+'Counts']=compact(scan.run())
            del scan
        out.executemany('insert into metadata values(?,?)',meta.items())
        out.executescript(INDEXES)
        out.commit()
        check(out.execute('pragma quick_check').fetchone()[0]=='ok','Index integrity')
    return stage


def examples(cat,db,src):
    from edgedb.p4_execution import Reader
    reader=Reader(cat,db,src)
    result=[]
    def add(k,kind,title,detail,at,**payload):
        fn=reader.symbol(k)
        result.append(dict(id=k,kind=kind,owner=fn['owner'],name=fn['name'],at=at,title=title,detail=detail,**payload))
    r=db.execute("""select * from chain where cat=? and receiver='BunkerDoor' and added=1 and retained=1
                    order by prior desc,depth desc,at limit 1""",(cat,)).fetchone()
    chain=reader.chain(r)
    check(r['depth']==8 and r['previous']==124 and chain['targets'][0]['owner']=='BunkerDoor','Door receiver')
    add(r['src'],'chain','Bunker door and network grid',
        'Eight calls carry the door receiver into Device.RevealNetworkGrid_Event. Of 124 possible GetDevicePS implementations, only BunkerDoor fits this path.',
        r['at'],chain=chain)
    r=db.execute("select * from expansion where cat=? and value='AttachmentSlots.Torso' order by at limit 1",(cat,)).fetchone()
    item=reader.expansion(r)
    check(len(item['steps'])==1 and all(item['matches'][e]['kind']=='AttachmentSlot' for e in ('base','ep1')),'Attachment slot')
    add(r['src'],'name','Equipment slot',
        'The caller supplies AttachmentSlots.Torso to CreateSlotInfo. The spelling and ID match a slot record in both caches.',
        r['at'],operand=item)
    rows=list(db.execute("select * from expansion where cat=? and value like 'Vendors.%' and kind='enum' order by value",(cat,)))
    matches=[r for r in rows if all(json.loads(r['matches']).get(e,{}).get('match')=='record' for e in ('base','ep1'))]
    check(len(rows)==484 and len(matches)==3,'Vendor candidates')
    add(rows[0]['src'],'name','Gunsmith stock',
        'Two enum inputs give 484 possible vendor names. Only AssaultGunsmith, BrawlingGunsmith and KenjutsuGunsmith under Vendors match records in both editions.',
        rows[0]['at'],matches=[reader.expansion(r) for r in matches])
    r=db.execute("select * from lifetime where cat=? and listener='inkPreviewGameController' and argument='OnAxisInput' order by at limit 1",(cat,)).fetchone()
    life=reader.lifetime(r)
    check(life['fromSymbol']['name'].startswith('OnInitialize') and life['removalSymbol']['name'].startswith('OnUninitialize'),'Input pair')
    add(r['src'],'lifetime','Axis input',
        'OnInitialize and OnUninitialize use the same OnPostOnAxis selector and OnAxisInput callback on the preview controller. Registration timing and instance identity are unknown.',
        r['at'],lifetime=life)
    k=src.execute("select id from symbol where cat=? and owner='BaseGrenade' and name='OnGrenadeAnimFeatureChange'",(cat,)).fetchone()[0]
    path=reader.paths(k)['direct']
    check(len(path)==3 and path[-1]['target']['native'] and path[-1]['target']['name']=='QueueEvent','Grenade boundary')
    add(k,'native','Grenade animation',
        'Three direct calls connect OnGrenadeAnimFeatureChange to Entity.QueueEvent through the grenade feature setter and ApplyFeature. Native queue delivery is outside the script body.',
        path[0]['at'],steps=path)
    return result


def verify(cat,db,ctx,disp,records,c):
    raw=(ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
    prior={r['at']:set(json.loads(r['ids'])) for r in ctx.execute('select * from site where cat=?',(cat,))}
    frames={(a,s):set(json.loads(ids)) for a,s,ids in ctx.execute('select at,site,ids from frame where cat=?',(cat,))}
    virtual=defaultdict(set)
    for at,dst in disp.execute("select at,dst from target where cat=? and kind='virtual'",(cat,)):
        virtual[at].add(dst)
    virtual.update(prior)
    edges={}
    outgoing=defaultdict(list)
    incoming=defaultdict(list)
    for src,at,dst,mode,n in db.execute('select src,at,dst,mode,alternatives from edge where cat=? order by at,dst',(cat,)):
        is_virtual=mode=='virtual'
        if is_virtual:
            check(raw[at]==37 and dst in virtual[at] and len(virtual[at])==n,'Virtual operand')
        else:
            check(raw[at]==36 and uint(raw,at+5)==dst and n==1,'Direct operand')
        edges[at,dst]=src
        outgoing[src].append((dst,at,is_virtual))
        incoming[dst].append((src,at,is_virtual))
    check(len(edges)==c['edges'] and len({a for a,_ in edges})==c['calls'],'Graph coverage')
    nodes=list(db.execute('select * from node where cat=?',(cat,)))
    native={r['id'] for r in nodes if r['kind']=='native'}
    flagged={r['id'] for r in nodes if r['callback']}
    check(len(nodes)==c['functions'] and len(native)==c['nativeFunctions'] and len(flagged)==c['callbacks'],'Declarations')
    for mode,expected in [('native',routes(native,incoming)),('direct',routes(native,incoming,True)),
                          ('callback',routes(flagged,outgoing))]:
        for r in nodes:
            k=r['id']
            check(r[mode+'Path']==(compact(expected[k]) if k in expected else None),'Graph distance')
    def trace(row):
        steps=json.loads(row['steps'])
        end=row['src']
        for src,at,dst in reversed(steps):
            check(dst==end and edges.get((at,dst))==src,'Disconnected trace')
            end=src
        return steps
    reduced=set()
    singles=set()
    for at,p in prior.items():
        if len(p)==1:
            reduced.add(at)
            singles.add(at)
    for (at,_),p in frames.items():
        if len(p)<len(prior[at]):
            reduced.add(at)
        if len(p)==1:
            singles.add(at)
    check(len(reduced)==c['priorNarrowed'] and len(singles)==c['priorSingle'],'Context baseline')
    count=0
    for r in db.execute("select * from chain where cat=?",(cat,)):
        steps=trace(r)
        at=r['at']
        ids=set(json.loads(r['ids']))
        before=frames[at,steps[-1][1]]
        check(len(steps)==r['depth']>=2 and ids and ids<before<=prior[at] and len(ids)==r['retained'] and
              len(before)==r['previous'] and len(json.loads(r['classes']))>0,'Invalid path reduction')
        count+=1
        reduced.add(at)
        if len(ids)==1:
            singles.add(at)
    check(count==c['chains'] and len(reduced)==c['narrowedSites'] and len(singles)==c['singleSites'],'Incremental counts')
    editions=dict(records.execute('select edition,s from source where cat=?',(cat,)))
    hits=Counter()
    for r in db.execute("select * from expansion where cat=?",(cat,)):
        trace(r)
        if r['key']:
            check(str(identifier(r['value']))==r['key'] and json.loads(r['matches'])==
                  expansion_evidence(records,editions,(),r['key'],r['value']),'Name match')
        hits[r['at']]+=1
    check(len(hits)==c['recoveredNames'] and sum(hits.values())==c['namePaths']+c['enumCombinations'],'Names')
    for at,n in db.execute('select at,found from dynamic where cat=?',(cat,)):
        check(hits[at]==n,'Operation coverage')
    events={r['at']:r for r in ctx.execute('select * from event where cat=?',(cat,))}
    paired=set()
    count=0
    for r in db.execute('select * from lifetime where cat=?',(cat,)):
        a,u=events[r['at']],events[r['removal']]
        ids=set(json.loads(r['ids']))
        check(a['src']==r['src'] and u['src']==r['removedBy'] and PAIRS[a['name']]==u['name'] and ids,'Event pair')
        if r['api']!='RegisterInputListener':
            check(ids==set(json.loads(a['ids']))&set(json.loads(u['ids'])),'Callback overlap')
        paired.add(a['at'])
        count+=1
    check(count==c['lifetimePairs'] and len(paired)==c['pairedRegistrations'],'Event coverage')


def report(path):
    meta=pins()
    result=dict(version=VERSION,generation=meta['generation'],catalogs={})
    with closing(open_readonly(path)) as db,closing(open_readonly(PRIOR)) as ctx, \
         closing(open_readonly(DISPATCH)) as disp,closing(open_readonly(RECORDS)) as records:
        data=dict(db.execute('select * from metadata'))
        old=dict(ctx.execute('select * from metadata'))
        check(data['version']==VERSION and data['priorReceipt']==sha256(BASELINE.read_bytes()).hexdigest(),'Stale input')
        check(all(meta[k]==data[k]==old[k] for k in meta if k!='version'),'Script fingerprint')
        for cat in ROOTS:
            c=json.loads(data[cat+'Counts'])
            baseline=json.loads(old[cat+'Counts'])
            check(data[cat+'Prior']==old[cat+'Counts'] and all(c[key]==baseline[key] for key in
                 ('calls','bodies','sites','subscription','unsubscription','dispatch')),'Context population')
            cache=dict(records.execute('select edition,sha from source where cat=?',(cat,)))
            check(all(data[cat+e]==cache[e] for e in ('base','ep1')),'Tweak catalog drift')
            verify(cat,db,ctx,disp,records,c)
            with graph(cat) as (src,p):
                samples=examples(cat,db,src)
            findings=[
                dict(title='Receiver paths',detail=f"{c['chains']:,} paths carry a receiver through two or more calls. {c['addedSingles']:,} additional sites have a single compatible implementation in at least one case."),
                dict(title='Constructed names',detail=f"{c['operandSites']} additional sites have caller or local operands and {c['enumAddedSites']} have enum candidates. Across those combinations, {c['recordMatches']} match named records and {c['flatMatches']} match flat keys in at least one cache."),
                dict(title='Event lifetime',detail=f"{c['pairedRegistrations']} registrations outside blackboards have possible removal sites. {c['exactPairs']} of {c['lifetimePairs']} pairs share a selector. Actual delivery and lifetime remain unknown."),
                dict(title='Native boundaries',detail=f"{c['nativeReachable']:,} of {c['bodies']:,} compiled bodies have a call path to native code. {c['directReachable']:,} have a direct-only path. A path describes static connectivity, without proving execution.")]
            result['catalogs'][cat]=dict(p,counts=c,editions=cache,examples=samples,findings=findings,
                summary=f"Longer caller paths narrow {c['addedSites']} more virtual sites. The total rises from {c['priorNarrowed']} to {c['narrowedSites']:,} of {c['sites']:,}. Results depend on the receiver.")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    with exclusive(DEST,'p4-execution'):
        if args.check:
            check(report(DB)==json.loads(REPORT.read_bytes()),'Report drift')
        else:
            stage=build()
            result=report(stage)
            file=REPORT.with_suffix('.stage.json')
            file.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
            stage.replace(DB)
            file.replace(REPORT)
        print('Verified both execution graphs and all examples.')


if __name__=='__main__':
    main()
