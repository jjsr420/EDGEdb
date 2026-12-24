"""Independent read-back of unresolved script sites against entity packages and stock key evidence."""
from collections import Counter,defaultdict
from contextlib import closing,ExitStack
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import argparse,json,sqlite3,sys,struct

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_receivers import (DB as RECEIVERS,REPORT as BASELINE,PRIOR,CONTEXT,DISPATCH,ROOTS,DEST,
    graph,pins,check,Bundle,Review,Unknown,compact,uint,identifier,RECORDS,EQUIPMENT,
    flat_info,open_readonly,exclusive,signature)
from edgedb.packages import _unpack
from edgedb.storage import HOME,current

DB=DEST/'repair-scripts.sqlite'
REPORT=ROOT/'planning/repair-scripts.json'
VERSION='repair-scripts-1'
PACKAGES=DEST/'packages.sqlite'
FIELDS=DEST/'p4-fields.sqlite'
GAPS=ROOT/'planning/p4-gaps.json'
DDL="""
create table metadata(key text primary key,value text);
create table physical(cat text,pid integer,sid integer,ordinal integer,key text,name text,chunk integer,sha text,
  primary key(cat,pid,sid,ordinal)) without rowid;
create table instance(pid integer,obj integer,kind text,role text,at integer,ident text,host text,
  source integer,handle integer,primary key(pid,obj)) without rowid;
create table entry(cat text,at integer,src integer,owner text,method text,name text,kind text,
   basis text,prior integer,matches integer,reason text,proof text,primary key(cat,kind,at)) without rowid;
create table path(cat text,at integer,mode text,subject text,host text,receiver text,dst integer,proof text);
create table candidate(cat text,at integer,name text,key text,mode text,proof text,editions text);
create table field(cat text,edition text,at integer,key text,kind text,name text,alternate text,
  type text,reason text,proof text,primary key(cat,edition,key)) without rowid;
"""
INDEXES="""
create index by_kind on instance(kind,host,pid,obj);
create index by_source on entry(cat,src,at);
create index by_call on path(cat,at);
create index by_name on candidate(cat,at);
create index by_field on field(cat,edition,kind,at);
"""


def evidence_objects(data):
    """Preserve entity roots, agreeing component IDs and direct persistent-state handles only."""
    index=data.get('entity')
    objects=data['objects']
    if type(index) is not int or not 0<=index<len(objects):
        return
    host=objects[index]
    if host['status']!='entity' or not host['root']:
        return
    yield (index,host['type'],'entity',host['offset'],host.get('rootId'),host['type'],None,None)
    eligible={index}
    for o in objects:
        if o['root'] and o['status']=='id-agrees' and o['id'] and o['id']==o.get('rootId'):
            eligible.add(o['index'])
            yield (o['index'],o['type'],'component',o['offset'],o['id'],host['type'],index,None)
    seen=set()
    for h in data['handles']:
        if (h['field']=='persistentState' and h['type']=='handle:gamePersistentState'
            and h['index'] in eligible and h['object'] not in seen):
            obj=objects[h['object']]
            if obj['status']=='nested':
                seen.add(h['object'])
                yield (h['object'],obj['type'],'persistentState',obj['offset'],obj.get('id'),host['type'],
                       h['index'],h['offset'])


def physical(out,meta):
    with closing(open_readonly(PACKAGES)) as pkg:
        origin=dict(pkg.execute('select distinct catalog,snapshot from owners'))
        for cat in ROOTS:
            check(origin[cat]==meta[cat],'Package snapshot changed')
            with closing(open_readonly(current(HOME,cat))) as archive:
                def templates(cat=cat):
                    for r in pkg.execute("""select p.id,o.sid,o.ordinal,o.k,p.chunk,p.sha from owners o
                         join packages p on p.result=o.result where o.catalog=? and o.snapshot=?
                         and p.owner='entEntityTemplate' and p.issue is null order by p.id,o.sid,o.ordinal""",
                         (cat,meta[cat])):
                        names=[v[0] for v in archive.execute('select distinct name from names where k=? order by name',(r['k'],))]
                        yield (cat,r['id'],r['sid'],r['ordinal'],r['k'],names[0] if len(names)==1 else None,r['chunk'],r['sha'])
                out.executemany('insert into physical values(?,?,?,?,?,?,?,?)',templates())
        def instances():
            for pid,blob in pkg.execute("""select id,payload from packages where owner='entEntityTemplate'
                                           and issue is null order by id"""):
                for row in evidence_objects(_unpack(blob)):
                    yield (pid,*row)
        out.executemany('insert into instance values(?,?,?,?,?,?,?,?,?)',instances())
    out.commit()


def stage_inputs():
    stage=DB.with_name('repair-scripts-'+uuid4().hex+'.sqlite')
    meta=pins()
    meta.update(version=VERSION,receiverReport=sha256(BASELINE.read_bytes()).hexdigest(),
                gaps=sha256(GAPS.read_bytes()).hexdigest())
    with closing(sqlite3.connect(stage)) as out:
        out.executescript('pragma journal_mode=off;pragma synchronous=off;pragma temp_store=memory;'+DDL)
        physical(out,meta)
        out.executemany('insert into metadata values(?,?)',meta.items())
        out.commit()
    return stage


def compatible_entry(review,f,cls):
    if f.flags&1 or not f.parent or cls not in review.desc[f.parent]:
        return False
    # A subclass overriding the entry method must not inherit an ordinary entry here.
    family=review.b.dispatch[f.name]
    eligible=[k for k in family if not review.sy[k].flags&1]
    return bool(eligible and cls in review.partition(tuple(eligible))[f.id])


def receiver_sites(out,scan,rx,c):
    cat=scan.cat
    b=scan.b
    known=defaultdict(set)
    c['templates'],c['packages']=out.execute('select count(*),count(distinct pid) from physical where cat=?',(cat,)).fetchone()
    for role,name,host,n in out.execute("""select role,kind,host,count(*) from instance
            where pid in (select pid from physical where cat=?) group by role,kind,host""",(cat,)):
        c[role+'Objects']+=n
        if name in b.classes:
            known[b.classes[name]].add((role,host))
    c['exactClasses']=len(known)
    for r in rx.execute("select * from ledger where cat=? and state='open' order by at",(cat,)):
        c['calls']+=1
        at=r['at']
        src=r['src']
        f=b.symbols[src]
        ids=scan.local[at]
        body,loc=scan.body(src)
        receiver=body.receiver(loc[at])
        found=set()
        targets=set()
        host_only=True
        entry_count=0
        if receiver.source in ('implicit self','self','call result') and f.parent:
            for t in sorted(scan.desc[f.parent].intersection(known)):
                if not compatible_entry(scan,f,t):
                    continue
                candidate=b.symbols[t].name
                entry_count+=1
                paths=[]
                if receiver.source in ('implicit self','self'):
                    paths.append(('self',candidate,'',t,{}))
                else:
                    inner=loc[receiver.at]
                    try:
                        recv=body.receiver(inner)
                    except Unknown:
                        continue
                    if recv.source not in ('self','implicit self'):
                        continue
                    if receiver.label.split(';',1)[0]=='GetOwner':
                        for role,host in sorted(known[t]):
                            hostid=b.classes.get(host)
                            if role=='component' and hostid and hostid in scan.term_classes(receiver):
                                paths.append(('host',host,host,hostid,dict(getter=receiver.proof())))
                    actual,proof=scan.result_type(body,loc,receiver,{t})
                    if actual and actual<scan.term_classes(receiver):
                        paths.append(('return',', '.join(sorted(b.symbols[x].name for x in actual)),'',actual,proof))
                for mode,target,host,types,proof in paths:
                    choices=scan.choices(ids,types if mode=='return' else {types})
                    if not choices or len(choices)>=len(ids):
                        continue
                    host_only=host_only and mode=='host'
                    for dst in choices:
                        key=(mode,candidate,host,target,dst)
                        if key in found:
                            continue
                        found.add(key)
                        targets.add(dst)
                        out.execute('insert into path values(?,?,?,?,?,?,?,?)',(cat,at,*key,compact(proof)))
        reason='No narrower supported template example. '+r['reason']
        if found:
            c['withTemplates']+=1
            c['templatePaths']+=len(found)
            c['hostOnly']+=host_only
            c['differentTemplates']+=len(targets)>1
            c['oneAcrossTemplates']+=len(targets)==1
            reason=('If the component owner is this package host, its class narrows the call. Native ownership can differ.'
                    if host_only else 'Stored object classes support conditional paths. Other receivers and callers remain possible.')
            for k in {v[0] for v in found}:
                c[k+'Sites']+=1
        else:
            c['withoutTemplates']+=1
        proof=dict(ids=ids,targets=sorted(targets),receiver=receiver.proof(),matchingEntryClasses=entry_count)
        out.execute('insert into entry values(?,?,?,?,?,?,?,?,?,?,?,?)',
                    (cat,at,src,*signature(b,src),r['name'],'calls',r['basis'],len(ids),len(found),reason,compact(proof)))


def pool_for_type(t):
    if t.startswith('array:'):
        return 'array:'+pool_for_type(t[6:])
    if t.startswith(('wref:','ref:')) and t.endswith('_Record'):
        return 'TweakDBID'
    return t


class Keys:
    """Read the actual declared class chain. Keep unmatched aliases distinct from type conflicts."""
    def __init__(self,scan):
        self.s=scan
        self.getters=defaultdict(list)
        for f in scan.sy:
            if f.tag!=5 or not f.parent or not scan.sy[f.parent].name.endswith('_Record'):
                continue
            if not f.parameters and f.type:
                typ=scan.sy[f.type].name
            elif len(f.parameters)==1 and scan.sy[f.parameters[0]].flags&2:
                typ=scan.sy[scan.sy[f.parameters[0]].type].name
                if not typ.startswith('array:'):
                    continue
            else:
                continue
            self.getters[f.parent,f.name].append((f.id,typ))
        self.lookup=lru_cache(maxsize=32768)(self.lookup)

    def lookup(self,kind,field):
        if not kind or not field:
            return []
        receiver=self.s.b.classes.get(kind+'_Record')
        if not receiver:
            return []
        name=field[:1].upper()+field[1:]
        for cls in self.s.anc[receiver]:
            declarations=self.getters.get((cls,name))
            if declarations:
                return [dict(id=k,owner=self.s.sy[cls].name,name=name,type=t,pool=pool_for_type(t))
                        for k,t in declarations]
        return []


def classify_type(pool,source,other,suffixes):
    exact=bool(source) and all(d['pool']==pool for d in source)
    competing=bool(other) and any(d['pool']==pool for d in other)
    if exact and competing:
        return 'both getters','Both classes have compatible getter shapes. Keep both spellings open.'
    if exact and suffixes and pool not in suffixes:
        return 'different pool','Source getter fits. The alternate suffix occurs only with other pool types in assigned fields.'
    if exact:
        return 'source getter','A compiled getter on this owner hierarchy fits the stored pool. The spelling remains a candidate.'
    return 'open','No decisive pair of class and getter evidence. Preserve both spellings.'


def fields_review(out,scan,records,equip,audit,cache,edition,s,gap,c):
    cat=scan.cat
    inventory=defaultdict(set)
    kinds=dict(equip.execute('select g,kind from pool where s=?',(s,)))
    for field,g in records.execute('select distinct field,g from directory where s=? and src is not null',(s,)):
        inventory[field].add(kinds[g])
    keys=Keys(scan)
    for r in audit.execute("""select * from audit where s=? and state in ('candidate conflict','schema conflict')
                           order by k""",(s,)):
        key=r['k']
        primary=records.execute('select name,kind from owner where s=? and k=?',(s,r['src'])).fetchone()
        alternate=records.execute('select name,kind from owner where s=? and k=?',(s,r['owner'])).fetchone()
        name=primary['name']+'.'+r['field']
        check(identifier(name)==identifier(r['label'])==key,'Conflicting spelling drift')
        check(struct.unpack_from('<QI',cache,r['at'])==(key,r['i']),'Conflicting flat position')
        src=keys.lookup(primary['kind'],r['field'])
        other=keys.lookup(alternate['kind'],r['suffix']) if alternate and alternate['name']==r['prefix'] else []
        pool=kinds[r['g']]
        suffixes=sorted(inventory[r['suffix']])
        state,reason=classify_type(pool,src,other,suffixes)
        proof=dict(className=primary['kind'],alternateClass=alternate['kind'] if alternate else None,
                   sourceGetters=src,alternateGetters=other,alternatePools=suffixes,
                   state=state,entry=r['i'],dictionaryAt=r['dictionaryAt'],previous=r['state'])
        c['conflicts']+=1
        c['getterSupport']+=state in ('different pool','source getter')
        c['otherPool']+=state=='different pool'
        c['bothGetters']+=state=='both getters'
        out.execute('insert into field values(?,?,?,?,?,?,?,?,?,?)',
            (cat,edition,r['at'],str(key),'conflicts',name,r['label'],pool,reason,compact(proof)))
    for item in gap['tail']:
        k=int(item['flat'])
        r=records.execute('select * from directory where s=? and k=?',(s,k)).fetchone()
        check(struct.unpack_from('<QI',cache,r['at'])==(k,r['i']),'Tail flat offset')
        field=flat_info(records,equip,s,r)
        pool=field['type']
        options=[]
        for option in item['candidates']:
            suffix=option['suffix']
            prefix=option['name'].rpartition('.')[0]
            check(identifier(option['name'])==k,'Candidate input drift')
            if prefix.startswith('RTDB.'):
                inferred=prefix[5:]
            else:
                inferred=prefix.partition('.')[0]
            methods=keys.lookup(inferred,suffix)
            possibilities=sorted(inventory[suffix])
            compatible=bool(methods and all(u['pool']==pool for u in methods) and pool in possibilities)
            options.append(dict(option,possibleClass=inferred,getters=methods,observedPools=possibilities,
                                compatible=compatible))
        best=[u['name'] for u in options if u['compatible']]
        c['tail']+=1
        c['typedTail']+=len(best)==1
        c['competingTail']+=len(options)>1
        out.execute('insert into field values(?,?,?,?,?,?,?,?,?,?)',(cat,edition,r['at'],str(k),'fields',
                    best[0] if len(best)==1 else options[0]['name'],' / '.join(u['name'] for u in options if u['name'] not in best),
                    pool,'The prefix suggests a class. Compare its declared getter and observed field pool. Missing owners remain absent.',
                    compact(dict(candidates=options,value=field,supported=best))))
    keys.lookup.cache_clear()


def substitute(parts,replacements):
    result=[]
    for atom in parts:
        if type(atom) is int:
            if atom not in replacements:
                return
            result.extend(replacements[atom])
        else:
            result.append(atom)
    return result


def anchors(parts):
    slots=[i for i,p in enumerate(parts) if not isinstance(p,str)]
    if len(slots)!=1:
        return
    i=slots[0]
    left,right=''.join(parts[:i]),''.join(parts[i+1:])
    if len(left)>=2 and len(right)>=2:
        return left,right


class Names:
    """Only substitute values from a single invocation. Do not pair literals from unrelated paths."""
    def __init__(self,scan,records,audit,editions):
        self.s=scan
        self.rec=records
        self.audit=audit
        self.editions=editions
        self.cn=set(scan.b.names)
        self.writes=defaultdict(list)
        self.labels=None
        self.lookup=lru_cache(maxsize=32768)(self.lookup)
        self.field=lru_cache(maxsize=8192)(self.field)

    def field(self,k):
        writes=[]
        for src,at in self.s.src.execute("select src,at from access where cat=? and field=? and access='write' order by at",(self.s.cat,k)):
            body,loc=self.s.body(src)
            i=loc[at]
            if not i or body.ops[i-1][0]!=22:
                return
            try:
                v,_=body.read(i+1)
            except Unknown:
                return
            if v.source!='literal' or v.value is None:
                return
            writes.append(dict(src=src,at=at,value=v.value,operandAt=v.at))
        if len({w['value'] for w in writes})==1:
            return writes

    def atoms(self,body,loc,t,why,depth=0):
        if depth>16:
            return [None]
        def child(arg):
            return self.atoms(body,loc,arg,why,depth+1)
        if t.source in ('literal','literal concatenation') and t.value is not None:
            why.append(dict(at=t.at,value=t.value))
            return [t.value]
        if t.source=='concatenation' and len(t.parts)==2:
            return child(t.parts[0])+child(t.parts[1])
        if t.source=='local':
            prior=self.s.source(body,loc,t)
            if prior and type(prior[0]) is not int:
                why.append(dict(local=t.label,assignment=prior[1]['assignment']))
                return child(prior[0])
        if t.source=='field' and body.d[t.at]==26:
            field=uint(body.d,t.at+1)
            writes=self.field(field)
            if writes:
                why.append(dict(field=field,label=t.label,writes=writes))
                return [writes[0]['value']]
        if t.source=='parameter':
            p=uint(body.d,t.at+1)
            if p in body.f.parameters and not self.s.sy[p].flags&2:
                why.append(dict(slot=body.f.parameters.index(p),parameter=t.at,label=t.label,
                                earlierUsesUnknown=not bool(self.s.source(body,loc,t))))
                return [body.f.parameters.index(p)]
        if t.source=='call result' and t.label in ('Create','NameToString','StringToName'):
            if body.d[t.at]!=36:
                return [None]
            dst=self.s.sy[uint(body.d,t.at+5)]
            if t.label=='Create' and self.s.sy[dst.parent].name!='TDBID':
                return [None]
            args=body.arguments(loc[t.at])
            if len(args)==1:
                why.append(dict(native=t.label,at=t.at))
                return child(args[0])
        return [None]

    def paths(self,src,parts,trail,proof):
        if None in parts:
            return
        slots={v for v in parts if type(v) is int}
        if not slots:
            value=''.join(parts)
            if value:
                yield value,dict(steps=trail,inputs=proof)
            return
        if len(trail)>=5:
            return
        for caller,site in self.s.incoming[src]:
            if any(step['site']==site for step in trail):
                continue
            body,loc=self.s.body(caller)
            more=[]
            try:
                args=body.arguments(loc[site])
                replace={n:self.atoms(body,loc,args[n],more) for n in sorted(slots) if n<len(args)}
            except (Unknown,KeyError):
                continue
            next_parts=substitute(parts,replace)
            if next_parts:
                yield from self.paths(caller,next_parts,[dict(caller=caller,site=site,dst=src),*trail],proof+more)

    def lookup(self,text):
        if len(text.encode())>255:
            return {}
        k=identifier(text)
        result={}
        for ed,s in self.editions.items():
            record=self.rec.execute('select name,kind,at from owner where s=? and k=?',(s,k)).fetchone()
            if record and record['name']==text:
                result[ed]=dict(match='record',kind=record['kind'],at=record['at'])
            else:
                flat=self.rec.execute('select src,field,at,g,i from directory where s=? and k=?',(s,k)).fetchone()
                if flat:
                    result[ed]=dict(match='flat key',at=flat['at'],pool=flat['g'],entry=flat['i'],field=flat['field'])
        return result

    def stored(self,prefix,suffix,isname):
        if isname:
            pool=self.cn
        else:
            if self.labels is None:
                labels=set()
                for s in self.editions.values():
                    for db,sql in ((self.rec,'select name from owner where s=? and name is not null'),
                                   (self.audit,"select label from audit where s=? and state in ('no record','record prefix')")):
                        labels.update(row[0] for row in db.execute(sql,(s,)))
                self.labels=labels
            pool=self.labels
        return sorted(k for k in pool if len(k)>len(prefix)+len(suffix) and k.startswith(prefix) and k.endswith(suffix))

    def run(self,out,rx,c):
        cat=self.s.cat
        query="""select * from boundary where cat=? and state='constructed'
                 and basis not in ('literal','enum','additional','paired operands') order by at"""
        for r in rx.execute(query,(cat,)):
            c['builders']+=1
            src,at,name=r['src'],r['at'],r['name']
            body,loc=self.s.body(src)
            why=[]
            parts=[]
            isname=name=='StringToName'
            try:
                args=body.arguments(loc[at])
                for arg in args:
                    parts.extend(self.atoms(body,loc,arg,why))
            except (Unknown,KeyError):
                parts=[None]
            found=keys=0
            proof=json.loads(r['proof'])
            proof['atoms']=parts
            reason='The unresolved input remains visible. Neither its final value nor use is assumed.'
            for text,evidence in self.paths(src,parts,[],why):
                if not isname and len(text.encode())>255:
                    continue
                hits=dict(cname=True) if isname and text in self.cn else {} if isname else self.lookup(text)
                key=None if isname else str(identifier(text))
                mode='field assignment' if any('writes' in x for x in evidence['inputs']) else 'caller'
                if any(x.get('earlierUsesUnknown') for x in evidence['inputs']):
                    mode='earlier argument'
                out.execute('insert into candidate values(?,?,?,?,?,?,?)',
                            (cat,at,text,key,mode,compact(evidence),compact(hits)))
                keys+=bool(hits)
                found+=1
            if found:
                reason='An input path supplies these literal pieces. Mutable parameters, alternate field values and native conversions remain possible.'
                c['builderInputs']+=1
                c['inputPaths']+=found
                c['inputMatches']+=keys
                c['matchedBuilders']+=bool(keys)
            else:
                pair=anchors(parts)
                if pair:
                    c['anchored']+=1
                    possible=self.stored(*pair,isname)
                    proof['anchors']=pair
                    for text in possible:
                        key=None if isname else str(identifier(text))
                        hits=dict(cname=True) if isname else self.lookup(text)
                        if not hits:
                            continue
                        out.execute('insert into candidate values(?,?,?,?,?,?,?)',
                                    (cat,at,text,key,'spelling only',compact(dict(anchors=pair)),compact(hits)))
                        found+=1
                    if found:
                        c['shapeSites']+=1
                        c['shapeNames']+=found
                        reason='A stored name fits the fixed prefix and suffix. No supporting caller value was recovered.'
            if not found:
                c['withoutMatch']+=1
            if r['owner']=='MonoDisc':
                c['monoDisc']+=1
                c['monoDiscFits']+=found>0
            out.execute('insert into entry values(?,?,?,?,?,?,?,?,?,?,?,?)',
                        (cat,at,src,*signature(self.s.b,src),name,'names',r['basis'],0,found,reason,compact(proof)))
        self.lookup.cache_clear()
        self.field.cache_clear()


def populate(stage):
    with ExitStack() as st:
        out=st.enter_context(closing(sqlite3.connect(stage)))
        out.executescript('pragma journal_mode=off;pragma synchronous=off;pragma temp_store=memory;')
        out.row_factory=sqlite3.Row
        meta=dict(out.execute('select * from metadata'))
        out.executescript(INDEXES)
        gaps=json.loads(GAPS.read_bytes())
        rx,prior,ctx,disp,rec,eq,audit=[st.enter_context(closing(open_readonly(p)))
                for p in (RECEIVERS,PRIOR,CONTEXT,DISPATCH,RECORDS,EQUIPMENT,FIELDS)]
        for db in (rx,prior,ctx,disp,rec,eq,audit):
            other=dict(db.execute('select * from metadata'))
            check(all(meta[k]==other[k] for k in ('generation',*ROOTS)),'Mixed stock indexes')
        old=dict(rx.execute('select * from metadata'))
        meta['previousVersion']=old['version']
        for cat,root in ROOTS.items():
            meta[cat+'Prior']=old[cat+'Counts']
            raw=(root/'r6/cache/final.redscripts').read_bytes()
            check(sha256(raw).hexdigest()==meta[cat+'Sha256']==old[cat+'Sha256'],'Script source drift')
            c=Counter()
            with graph(cat) as (src,receipt):
                scan=Review(cat,Bundle(raw),out,src,ctx,disp,prior)
                receiver_sites(out,scan,rx,c)
                editions={}
                for edition,s,file,digest in rec.execute('select edition,s,file,sha from source where cat=? order by s',(cat,)):
                    cache=(root/'r6/cache'/file).read_bytes()
                    gap=gaps['catalogs'][cat]['editions'][edition]
                    check(sha256(cache).hexdigest()==gap['sha']==old[cat+edition]==digest,'Tweak cache drift')
                    meta[cat+edition]=digest
                    editions[edition]=s
                    groups=Counter()
                    fields_review(out,scan,rec,eq,audit,cache,edition,s,gap,groups)
                    meta[cat+edition+'Counts']=compact(groups)
                    print(cat,edition,dict(groups),flush=True)
                Names(scan,rec,audit,editions).run(out,rx,c)
            meta[cat+'Counts']=compact(c)
            print(cat,dict(c),flush=True)
            del scan
        out.executemany('insert or replace into metadata values(?,?)',meta.items())
        out.commit()
        check(out.execute('pragma quick_check').fetchone()[0]=='ok','Index integrity')


def examples(out,src,cat):
    from edgedb.repair_scripts import Reader
    reader=Reader(out,src,cat)
    examples=[]
    def add(k,at,title,detail,**evidence):
        symbol=reader.symbol(k)
        examples.append(dict(id=k,at=at,title=title,detail=detail,owner=symbol['owner'],method=symbol['name'],**evidence))
    r=out.execute("""select * from entry where cat=? and kind='calls' and method='OnSpiderbotOrderCompletedEvent'
                     and name='GetDevicePS;' order by at limit 1""",(cat,)).fetchone()
    cases=[reader.decode(row) for row in out.execute("""select * from path where cat=? and at=?
              and subject in ('BunkerDoor','Door','SecurityTurret','SurveillanceCamera') order by subject""",(cat,r['at']))]
    check(len(cases)==4 and all(v['target']['owner']==v['subject'] for v in cases),'Spiderbot receiver')
    add(r['src'],r['at'],'Spiderbot order completion',
        'The same GetDevicePS instruction admits 124 declarations. A bunker door, ordinary door, security turret and surveillance camera each select a different implementation under their own stored class.',paths=cases)
    row=reader.query('BunkerDoorControllerPS','paths',1,0,'ep1')['items'][0]
    check(row['example']['role']=='persistentState' and row['example']['handle'] is not None,'State handle')
    add(row['src'],row['at'],'Persistent state',
        'A direct persistentState handle in the Cerberus door template identifies the stored BunkerDoorControllerPS object. Its class constrains a call inside GetActionsToNative.',path=row)
    row=reader.query('ReactionManagerComponent','paths',1,0,'ep1')['items'][0]
    check(row['mode']=='host' and row['example']['role']=='component','Component recipient')
    add(row['src'],row['at'],'Component owner hypothesis',
        'The reaction manager shares a template with the host. If GetOwner returns that host, its class bounds the attitude lookup. Native owner selection is still unknown.',path=row)
    row=reader.query('BaseStatusEffect.Bleeding','matches',1,0,'ep1')['items'][0]
    check(row['mode']=='caller' and all(row['editions'][e]['kind']=='StatusEffect' for e in ('base','ep1')),'Bleeding input')
    add(row['src'],row['at'],'Ventilation effect',
        'The caller supplies BaseStatusEffect.Bleeding to the ventilation area helper. The name and ID match a StatusEffect record in both editions. Execution remains conditional.',input=row)
    row=reader.query('231873663451','fields',1,0,'ep1')['items'][0]
    best=next(t for t in row['proof']['candidates'] if t['compatible'])
    check(best['suffix']=='excludedFromSurroundingNPCs' and row['type']=='Bool','CPO suffix')
    add(best['getters'][0]['id'],row['at'],'Two names for a Boolean',
        'The Character getter returns Bool and the stored field is true. The competing GyroData spelling lacks matching getter evidence. Neither proposed parent is created.',flat=row)
    row=reader.query('121585044309','conflicts',1,0,'ep1')['items'][0]
    getter=row['proof']['sourceGetters'][0]
    check(getter['owner']=='Item_Record' and getter['name']=='ItemType','Item type getter')
    add(getter['id'],row['at'],'Item type or a field called B',
        'The Clothing class inherits ItemType from Item_Record. Its record-reference return is compatible with this TweakDBID. The alternate spelling remains available.',flat=row)
    return examples


def verify(out,rx,cat,c,meta):
    data=(ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
    original={r['at']:set(json.loads(r['local'])) for r in rx.execute("select * from ledger where cat=? and state='open'",(cat,))}
    entries={r['at']:r for r in out.execute("select * from entry where cat=? and kind='calls'",(cat,))}
    check(entries.keys()==original.keys() and len(entries)==c['calls'],'Call census')
    classes=set()
    hosts=set()
    for o in out.execute("""select distinct kind,role,host from instance where pid in
                           (select pid from physical where cat=?)""",(cat,)):
        classes.add(o['kind'])
        if o['role']=='component':
            hosts.add((o['kind'],o['host']))
    count=Counter()
    with closing(open_readonly(PACKAGES)) as packages:
        audit=dict(packages.execute("""select p.id,p.sha from packages p join owners o on o.result=p.result
                 where o.catalog=? and o.snapshot=? and p.owner='entEntityTemplate' and p.issue is null""",(cat,meta[cat])))
        check(len(audit)==c['packages'],'Package coverage')
        for pid,sha in out.execute("select pid,sha from physical where cat=?",(cat,)):
            check(audit.get(pid)==sha,'Package fingerprint')
        for r in out.execute('select * from path where cat=?',(cat,)):
            at=r['at']
            check(data[at]==37 and r['dst'] in original[at] and r['subject'] in classes,'Unbacked template path')
            if r['mode']=='host':
                check((r['subject'],r['host']) in hosts and r['host']==r['receiver'],'Invalid attachment')
            count[at]+=1
    check(len(count)==c['withTemplates'] and sum(count.values())==c['templatePaths'],'Path totals')
    check(all(count[at]==r['matches'] for at,r in entries.items()),'Path ledger')
    names={r['at'] for r in rx.execute("""select at from boundary where cat=? and state='constructed'
                        and basis not in ('literal','enum','additional','paired operands')""",(cat,))}
    builders={r['at']:r for r in out.execute("select * from entry where cat=? and kind='names'",(cat,))}
    check(builders.keys()==names and len(names)==c['builders'],'Name inputs')
    count.clear()
    with closing(open_readonly(RECORDS)) as rec:
        editions=dict(rec.execute('select edition,s from source where cat=?',(cat,)))
        for r in out.execute('select * from candidate where cat=?',(cat,)):
            at=r['at']
            count[at]+=1
            check(at in names and data[at] in (36,37),'Unbacked name input')
            fact=json.loads(r['proof'])
            if r['mode']=='spelling only':
                left,right=fact['anchors']
                check(r['name'].startswith(left) and r['name'].endswith(right),'Wrong anchored spelling')
            else:
                expected=builders[at]['src']
                for step in reversed(fact['steps']):
                    pos=step['site']
                    check(step['dst']==expected and data[pos] in (36,37),'Name path')
                    if data[pos]==36:
                        check(uint(data,pos+5)==expected,'Direct name caller')
                    expected=step['caller']
            if r['key']:
                check(str(identifier(r['name']))==r['key'],'Constructed key mismatch')
                for ed,item in json.loads(r['editions']).items():
                    table='owner' if item['match']=='record' else 'directory'
                    row=rec.execute('select * from '+table+' where s=? and k=?',(editions[ed],int(r['key']))).fetchone()
                    check(row['at']==item['at'] and (table!='owner' or r['name']==row['name']),'Incorrect name match')
        check(sum(count.values())==c['inputPaths']+c['shapeNames'] and all(count[a]==r['matches'] for a,r in builders.items()),'Builder coverage')
        for ed,s,file,digest in rec.execute('select edition,s,file,sha from source where cat=?',(cat,)):
            buf=(ROOTS[cat]/'r6/cache'/file).read_bytes()
            check(sha256(buf).hexdigest()==meta[cat+ed]==digest,'Edition pin')
            stats=Counter()
            for r in out.execute('select * from field where cat=? and edition=?',(cat,ed)):
                proof=json.loads(r['proof'])
                entry=proof['entry'] if r['kind']=='conflicts' else proof['value']['entry']
                check(struct.unpack_from('<QI',buf,r['at'])==(int(r['key']),entry),'Field bytes')
                check(str(identifier(r['name']))==r['key'],'Proposed spelling')
                stats[r['kind']]+=1
                if r['kind']=='fields':
                    check(len(proof['supported'])==1,'Unsupported hidden name')
                    for v in proof['candidates']:
                        check(str(identifier(v['name']))==r['key'],'Alternative tail key')
                else:
                    check(str(identifier(r['alternate']))==r['key'],'Alternative spelling')
            expected=json.loads(meta[cat+ed+'Counts'])
            check(stats['fields']==expected['tail'] and stats['conflicts']==expected['conflicts'],'Field totals')


def report(path):
    meta=pins()
    data=dict(version=VERSION,generation=meta['generation'],catalogs={})
    with closing(open_readonly(path)) as out,closing(open_readonly(RECEIVERS)) as rx:
        p=dict(out.execute('select * from metadata'))
        prior=dict(rx.execute('select * from metadata'))
        check(p['version']==VERSION and p['receiverReport']==sha256(BASELINE.read_bytes()).hexdigest()
              and p['gaps']==sha256(GAPS.read_bytes()).hexdigest(),'Earlier report changed')
        check(all(p[k]==meta[k]==prior[k] for k in meta if k!='version'),'Script pins')
        for cat in ROOTS:
            check(p[cat+'Prior']==prior[cat+'Counts'],'Receiver study changed')
            c=json.loads(p[cat+'Counts'])
            verify(out,rx,cat,c,p)
            editions={e:dict(sha=p[cat+e],counts=json.loads(p[cat+e+'Counts'])) for e in ('base','ep1')}
            with graph(cat) as (src,receipt):
                samples=examples(out,src,cat)
            e=editions['ep1']['counts']
            findings=[
                dict(title='Physical receivers',detail=f"{c['selfSites']} sites use the stored object class and {c['returnSites']} use its return hierarchy. Another {c['hostOnly']} depend on an assumed component owner. {c['differentTemplates']} sites allow different targets across templates."),
                dict(title='Name inputs',detail=f"{c['builderInputs']} builders yield {c['inputPaths']} input paths. {c['inputMatches']} paths match a stored key or name. Another {c['shapeSites']} sites have spelling leads only. {c['withoutMatch']} have neither."),
                dict(title='Unlabelled keys',detail=f"All {e['tail']} EP1 fields have one proposal compatible with both a compiled getter and an observed value pool. Four had competing names. Missing definitions remain absent."),
                dict(title='Conflicting names',detail=f"{e['getterSupport']:,} of {e['conflicts']:,} EP1 conflicts have a matching getter on the proposed owner hierarchy. In {e['otherPool']:,} cases the alternate suffix occurs only in other value pools. Both names remain available.")]
            data['catalogs'][cat]=dict(receipt,counts=c,editions=editions,examples=samples,findings=findings,
               summary=f"Stored templates support conditional paths at {c['withTemplates']:,} of {c['calls']:,} previously open calls. {c['withoutTemplates']:,} still have no such example. No runtime target was chosen.")
    return data


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    with exclusive(DEST,'repair-scripts'):
        if args.check:
            check(report(DB)==json.loads(REPORT.read_bytes()),'Report drift')
        else:
            stage=stage_inputs()
            populate(stage)
            result=report(stage)
            file=REPORT.with_suffix('.stage.json')
            file.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
            stage.replace(DB)
            file.replace(REPORT)
        print('Both stock script ledgers verified.')


if __name__=='__main__':
    main()
