"""Filter unresolved virtual calls under the compiled hierarchy with auditable receiver proofs."""
from collections import Counter, defaultdict
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import argparse, json, re, sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.paths import fresh_root
from tools.resolve_writes import PLAN as PRIOR, require, Bundle, Body, classes, Unknown, uint, Resolution
from tools.p4_receivers import ROOTS, DEST, DISPATCH, code, constant_bool, jumps, open_readonly
from tools.p4_context import argument_slices

PLAN = ROOT/'planning/trace-dispatch.json'
SDK_ROOTS = {'stock25':ROOTS['stock25'],'stock251':fresh_root()}
GAME, SDK = '1423049311', '1597316373'
AND = 'OperatorLogicAnd;BoolSkipBool;Bool'
OR = 'OperatorLogicOr;BoolSkipBool;Bool'
NOT = 'OperatorLogicNot;Bool;Bool'
DECL = re.compile(rb'(?m)^[ \t]*((?:[a-zA-Z]+[ \t]+)*)class[ \t]+([\w]+)(?=[\s:{])')


def product_build(root, product):
    return str(json.loads((root/f'goggame-{product}.info').read_text(encoding='utf-8-sig'))['buildId'])


def sdk_files(root):
    product = None
    result = {}
    for line in (root/'goggame-galaxyFileList.ini').read_text(encoding='utf-8-sig').splitlines():
        if line.startswith('['):
            product = line.strip('[]')
        elif product==SDK and re.match(r'^F\d+=',line):
            slot,path = line.split('=',1)
            result[path] = slot
    return sorted(result.items())


def declarations(cat, b):
    """An abstract class needs independent SDK syntax, the compiled flag, and no direct allocation."""
    sdk = SDK_ROOTS[cat]
    build = product_build(sdk,SDK)
    require(build==product_build(ROOTS[cat],GAME)==product_build(sdk,GAME),'SDK build drift')
    seen = defaultdict(list)
    prefix = 'tools\\redmod\\scripts\\'
    tree = sha256()
    source_names = {s.name for s in b.symbols if s.tag==9}
    examined = 0
    for full,n in sdk_files(sdk):
        if not full.startswith(prefix) or not full.lower().endswith('.script'):
            continue
        name = full[len(prefix):]
        if name.split('\\')[0] not in ('core','cyberpunk','exec','samples','tests'):
            continue
        require(name in source_names,'Unlisted script source')
        p = (sdk/full).resolve()
        require(p.is_relative_to((sdk/'tools/redmod/scripts').resolve()), 'Bad SDK file')
        raw = p.read_bytes()
        examined += 1
        tree.update(name.encode()+b'\0'+sha256(raw).digest())
        for m in DECL.finditer(raw):
            cls = b.classes.get(m[2].decode())
            if cls:
                abstract = b'abstract' in m[1].split()
                require(abstract==bool(b.symbols[cls].flags&2),'Conflicting SDK abstract marker')
                seen[cls].append(dict(file=name,entry=n,byte=m.start(),abstract=abstract))
    require(examined and seen,'SDK comparison missing')
    allocated = {uint(b.data,at+1) for f,ops in b.bodies() for op,at,_ in ops if op==48}
    require(not any(b.symbols[k].flags&2 for k in allocated),'Abstract allocation found')
    verified = {k for k,observed in seen.items() if len(observed)==1 and observed[0]['abstract']}
    counts = dict(product=SDK,build=build,files=examined,
                  declarationLines=sum(map(len,seen.values())),verifiedAbstract=len(verified),
                  allocationClasses=len(allocated),sdkDigest=tree.hexdigest())
    return verified, seen, counts


def nearest(chain,owners):
    """Multiple declarations at one owner remain a set. Skip no abstract ancestor here."""
    for owner in chain:
        if owner in owners:
            return tuple(owners[owner])
    return ()


def contradictory(destinations,constants,required):
    """An opaque target keeps its receiver class viable."""
    return bool(destinations) and all(constants.get(k) is (not required) for k in destinations)


def dominates(branches,start,stop):
    """No switch and no transfer into the interval that could bypass or re-enter past its test."""
    return all(edge is not None and not (start<edge[1]<=stop and
               (edge[0]<start or edge[0]>=edge[1])) for edge in branches)


def receiver_symbol(body,t):
    if t.source in ('self','implicit self'):
        return 'self'
    if t.source in ('local','parameter'):
        key = uint(body.d,t.at+1)
        if body.syms[key].parent==body.f.id and not body.syms[key].flags&2:
            return key


def read_use(body,i):
    """Only explicit object receivers, handle tests and by-value argument positions."""
    j = i-1
    while j>=0 and body.ops[j][0] in (99,100):
        j -= 1
    if j<0:
        return False
    if body.ops[j][0] in (86,87,90,92,39,42,45):
        return True
    if body.ops[j][0]==41 and i+1<len(body.ops) and body.ops[i+1][0]==26:
        return i+2<len(body.ops) and body.end(j)==body.ops[i+2][2]
    return (body.ops[j][0]==41 and i+1<len(body.ops) and body.ops[i+1][0] in (36,37)
            and body.end(j)==body.end(i+1))


class Analysis:
    def __init__(self,b,virtual,abstract):
        self.b,self.sy,self.virtual,self.abstract = b,b.symbols,virtual,abstract
        self.anc = Resolution(b).ancestors
        self.desc = defaultdict(set)
        for k,chain in self.anc.items():
            for parent in chain:
                self.desc[parent].add(k)
        self.constants = {}
        for f in self.sy:
            if f.tag==5 and f.body and f.end-f.body==3 and self.sy[f.type].name=='Bool':
                v = constant_bool(b.data[f.body:f.end])
                if v is not None:
                    self.constants[f.id] = v
        self.owners = lru_cache(maxsize=256)(self.owners)
        self.body = lru_cache(maxsize=32)(self.body)
        self.arguments = lru_cache(maxsize=32)(self.arguments)

    def owners(self,method):
        owners = defaultdict(list)
        for k in self.b.dispatch[method]:
            if not self.sy[k].flags&1:
                owners[self.sy[k].parent].append(k)
        return dict(owners)

    def choices(self,cls,method):
        return nearest(self.anc[cls],self.owners(method))

    def body(self,src):
        f = self.sy[src]
        ops = code(self.b.data,f.body,f.end,uint(self.b.data,f.body-4))
        return Body(self.b,f,ops,self.virtual),{a:i for i,(_,a,_) in enumerate(ops)}

    def arguments(self,src):
        body,_ = self.body(src)
        safe = set()
        for i,(op,a,_) in enumerate(body.ops):
            if op not in (36,37):
                continue
            methods = [uint(body.d,a+5)] if op==36 else self.virtual.get(a)
            if not methods:
                continue
            try:
                for slot,(start,end,t) in enumerate(argument_slices(body,i)):
                    if end!=start+1 or t.source not in ('local','parameter'):
                        continue
                    for k in methods:
                        params = self.sy[k].parameters
                        if slot>=len(params):
                            break
                        p = self.sy[params[slot]]
                        if p.flags&2 or self.sy[p.type].name.startswith('script_ref:'):
                            break
                    else:
                        safe.add(t.at)
            except (Unknown,KeyError):
                continue
        return safe

    def local_values(self,body,key):
        """Union every assignment in the routine, including assignments after a loop back edge."""
        values = set()
        writes = []
        for i,(op,a,_) in enumerate(body.ops):
            if op!=24 or uint(body.d,a+1)!=key:
                continue
            if i and body.ops[i-1][0]==22:
                try:
                    term,_ = body.read(i+1)
                except Unknown:
                    return
                origins = set(classes(term,self.b))
                if not origins:
                    return
                possible = origins if term.source=='new' else set().union(*(self.desc[k] for k in origins))
                values.update(possible)
                writes.append(dict(at=body.ops[i-1][1],value=term.proof()))
            elif not read_use(body,i) and a not in self.arguments(body.f.id):
                return
        if writes:
            return values,dict(rule='local',symbol=key,writes=writes)

    def guard_operands(self,body,i,stop,truth):
        """Decompose only required outcomes. An OR taken true or an AND taken false proves neither operand."""
        op,at,_ = body.ops[i]
        if op==36 and body.end(i)==body.ops[stop-1][2]+1:
            method = self.sy[uint(body.d,at+5)].name
            if method==NOT and i+2<stop and body.ops[stop-1][0]==38:
                yield from self.guard_operands(body,i+1,stop-1,not truth)
                return
            if method in (AND,OR) and (method==AND)==truth:
                try:
                    left,separator = body.read(i+1)
                except Unknown:
                    return
                if (separator+2<stop and body.ops[separator][0]==33
                        and body.end(separator)==body.ops[stop-1][2] and body.ops[stop-1][0]==38):
                    yield from self.guard_operands(body,i+1,separator,truth)
                    yield from self.guard_operands(body,separator+1,stop-1,truth)
                return
        if op in (86,87) and i+2<stop and body.ops[i+1][0]==90:
            try:
                obj,end = body.read(i+2)
            except Unknown:
                return
            cast = uint(body.d,body.ops[i+1][1]+1)
            if end==stop and cast in self.anc:
                yield obj,dict(test='cast',at=at,required=truth,cls=cast)
            return
        if op==41:
            try:
                _,i = body.read(i+1)
            except Unknown:
                return
        if i>=stop or body.ops[i][0]!=37 or body.end(i)!=body.ops[stop-1][2]+1:
            return
        try:
            if body.arguments(i):
                return
            obj = body.receiver(i)
        except Unknown:
            return
        site = body.ops[i][1]
        ids = self.virtual.get(site,())
        if ids and len({self.sy[k].name for k in ids})==1 and all(self.sy[self.sy[k].type].name=='Bool' for k in ids):
            yield obj,dict(test='constant',at=site,required=truth,methods=ids,name=self.sy[ids[0]].name)

    def tests(self,body,limit,call):
        branches = list(jumps(body))
        for i,(op,at,start) in enumerate(body.ops[:limit]):
            if op==32:
                destination = body.pos.get(body.end(i))
                if destination is None:
                    continue
                try:
                    _,stop = body.read(i+1)
                except Unknown:
                    continue
                if stop>limit or stop>=destination:
                    continue
                if destination>call and body.end(i)>=body.end(call):
                    outcome = True
                    role = 'fallthrough'
                elif destination<=limit and body.ops[stop][0]==39:
                    try:
                        _,after = body.read(stop+1)
                    except Unknown:
                        continue
                    if after!=destination:
                        continue
                    outcome = False
                    role = 'early return'
                else:
                    continue
            elif op==36:
                func = self.sy[uint(body.d,at+5)].name
                if func not in (AND,OR) or body.end(i)-1<body.end(call):
                    continue
                try:
                    _,stop = body.read(i+1)
                except Unknown:
                    continue
                if (stop>=limit or body.ops[stop][0]!=33 or body.end(stop)!=body.end(i)-1):
                    continue
                outcome = func==AND
                role = 'short circuit'
            else:
                continue
            if not dominates(branches,start,body.ops[call][2]):
                continue
            for term,data in self.guard_operands(body,i+1,stop,outcome):
                yield term,dict(data,rule='guard',branch=role,branchAt=at,pc=start,exit=body.end(i))

    def guards(self,body,loc,term,call,group):
        key = receiver_symbol(body,term)
        if key is None:
            return
        limit = loc[term.at]
        for obj,data in self.tests(body,limit,call):
            if receiver_symbol(body,obj)!=key:
                continue
            if key!='self':
                start = loc[obj.at]
                if any(op in (24,25) and uint(body.d,a+1)==key and
                       not read_use(body,i) and a not in self.arguments(body.f.id)
                       for i,(op,a,_) in enumerate(body.ops[start+1:limit],start+1)):
                    continue
            data.update(symbol=key,receiverAt=obj.at)
            if data['test']=='cast':
                blocked = {k for k in group if (data['cls'] in self.anc[k])!=data['required']}
            else:
                blocked = set()
                rejected = set()
                for k in group:
                    ids = self.choices(k,data['name'])
                    if set(ids)<=set(data['methods']) and contradictory(ids,self.constants,data['required']):
                        blocked.add(k)
                        rejected.update(ids)
                data['constants'] = [dict(id=k,at=self.sy[k].body,value=self.constants[k]) for k in sorted(rejected)]
            if blocked and blocked<group:
                yield group-blocked,data

    def trace(self,row):
        body,loc = self.body(row['src'])
        site = loc[row['at']]
        f = body.f
        require(self.sy[f.parent].name==row['owner'] and f.name==row['method'] and
                body.ops[site][0]==37,'Call owner mismatch')
        term = body.receiver(site)
        require(term.source==row['basis'],'Receiver basis changed')
        roots = classes(term,self.b)
        group = set().union(*(self.desc[k] for k in roots))
        partitions = defaultdict(set)
        for k in sorted(group):
            ids = self.choices(k,row['call'])
            require(ids,'Uncovered receiver')
            for dst in ids:
                partitions[dst].add(k)
        previous = row['prior']
        require(set(partitions)==set(previous) and len(previous)>1 and
                set(previous)<=set(self.virtual[row['at']]),'Original dispatch drift')
        rules = [(group-self.abstract,dict(rule='abstract'))]
        if term.source=='local':
            symbol = receiver_symbol(body,term)
            if symbol is not None:
                require(symbol==row['symbol'],'Local receiver drift')
                local = self.local_values(body,symbol)
                if local:
                    rules.append(local)
        rules.extend(self.guards(body,loc,term,site,group))
        survivors = group.copy()
        evidence = []
        for values,proof in rules:
            discarded = survivors-values
            if not discarded:
                continue
            survivors &= values
            require(survivors,'Conflicting receiver constraints')
            affected = sorted(k for k,v in partitions.items() if v & discarded and not v & survivors)
            evidence.append(dict(proof,removed=sorted(discarded),affects=affected))
        selected = sorted(k for k,v in partitions.items() if survivors & v)
        entry = {k:row[k] for k in ('at','src','owner','method','basis','call','prior')}
        entry.update(writeLead=bool(row['options']),targets=selected,classes=len(group),keptClasses=len(survivors))
        if len(selected)==len(previous):
            entry['reason'] = row['reason']
            return entry
        require(sorted(d for proof in evidence for d in proof['affects'])==
                sorted(set(previous)-set(selected)),'Missing reduction proof')
        # Serialize all originally possible receivers for each eliminated method. A single
        # concrete descendant still using an abstract parent's implementation retains it.
        entry.update(receiver=term.proof(),roots=roots,rules=evidence,
            excluded=[dict(id=k,classes=sorted(partitions[k])) for k in sorted(partitions) if k not in selected],
            retained=[dict(id=k,example=min(partitions[k] & survivors)) for k in selected])
        return entry


def analyze(cat,prior,dispatch,meta,info):
    raw = (ROOTS[cat]/'r6/cache/final.redscripts').read_bytes()
    sha = sha256(raw).hexdigest()
    require(sha==info[cat+'Sha256'] and info[cat]==prior['snapshot']==meta['catalogs'][cat]['snapshot'],
            'Mixed source inputs')
    bundle = Bundle(raw)
    virtual = defaultdict(list)
    for at,dst in dispatch.execute("select at,dst from target where cat=? and kind='virtual' order by at,dst",(cat,)):
        virtual[at].append(dst)
    abstract,declared,sdk = declarations(cat,bundle)
    tracer = Analysis(bundle,virtual,abstract)
    sites = sorted(prior['calls']+prior['residual'],key=lambda row:row['at'])
    require(len(sites)==len({row['at'] for row in sites})==prior['counts']['remaining'],'Invalid review set')
    c = Counter(reviewed=len(sites),writeLeads=len(prior['calls']),abstract=0,guard=0,local=0,
                narrowed=0,single=0,eliminated=0,withWriteLead=0,singleWithWriteLead=0)
    calls,residual = [],[]
    class_ids,method_ids = set(),set()
    by_basis = Counter()
    for row in sites:
        result = tracer.trace(row)
        if 'excluded' not in result:
            residual.append(result)
            continue
        calls.append(result)
        by_basis[result['basis']] += 1
        c.update(narrowed=1,single=int(len(result['targets'])==1),
                 eliminated=len(result['excluded']),withWriteLead=int(result['writeLead']),
                 singleWithWriteLead=int(result['writeLead'] and len(result['targets'])==1))
        c.update({r['rule'] for r in result['rules'] if r['affects']})
        class_ids.update(result['roots'])
        method_ids.update(result['prior'])
        class_ids.update(r['example'] for r in result['retained'])
        for proof in result['rules']:
            method_ids.update(proof.get('methods',[]))
            class_ids.update(proof['removed'])
            if proof.get('cls'):
                class_ids.add(proof['cls'])
    sy = bundle.symbols
    methods = {}
    for k in sorted(method_ids):
        f = sy[k]
        methods[str(k)] = dict(owner=sy[f.parent].name,cls=f.parent,method=f.name,
                               native=bool(f.flags&16),at=f.at,body=f.body,base=f.base)
        class_ids.add(f.parent)
    # Make every ancestry link needed to replay the narrowed cases locally readable.
    for cls in list(class_ids):
        class_ids.update(tracer.anc[cls])
    names = {str(k):dict(name=sy[k].name,base=sy[k].base,flags=sy[k].flags,at=sy[k].at,
                        verifiedAbstract=k in abstract,source=declared[k]) for k in sorted(class_ids)}
    c.update(remaining=len(sites)-c['single'],multiple=c['narrowed']-c['single'],unchanged=len(residual),
             newBeyondWrites=c['narrowed']-c['withWriteLead'],newSingleBeyondWrites=c['single']-c['singleWithWriteLead'],
             noLeadOrReduction=len(residual)-c['writeLeads']+c['withWriteLead'])
    examples = []
    for mode in ('local','cast','constant','abstract'):
        options = [v for v in calls if any(r['affects'] and r.get('test',r['rule'])==mode for r in v['rules'])
                   and (mode!='abstract' or all(r['rule']=='abstract' for r in v['rules']))]
        if not options:
            continue
        x = min(options,key=lambda r:(len(r['targets']),-len(r['prior']),r['at']))
        rule = next(z for z in x['rules'] if z.get('test',z['rule'])==mode)
        if mode=='local':
            why = 'All writes to this local are accounted for.'
            if len(rule['writes'])==1 and rule['writes'][0]['value']['source']=='new':
                w = rule['writes'][0]['value']
                why = f"A single allocation at byte {w['at']} creates {w['types'][0]}."
        elif mode=='cast':
            why = f"A checked cast to {sy[rule['cls']].name} gates the call."
        elif mode=='constant':
            why = f"Reaching the call requires {rule['name'].split(';')[0]} to return {str(rule['required']).lower()}."
        else:
            why = 'Only abstract receivers select the excluded declarations.'
        outcome = (f"The only compiled target is {sy[sy[x['targets'][0]].parent].name}."
                   if len(x['targets'])==1 else f"{len(x['targets'])} targets remain.")
        examples.append(dict(id=str(x['at']),title=x['owner']+' · '+x['call'].split(';')[0],
                      detail=f"Byte {x['at']} had {len(x['prior'])} alternatives. {why} {outcome}"))
    summary = (f"{c['narrowed']} of {c['reviewed']:,} competing calls admit fewer declarations, "
               f"including {c['single']} with one compiled target. {c['remaining']:,} remain ambiguous.")
    findings = [
        dict(title='Abstract classes',detail=(
            f"{c['abstract']} sites lose targets selected only by verified abstract classes. "
            "An inherited method stays if any concrete subclass selects it.")),
        dict(title='Local handles and guards',detail=(
            f"{c['local']} sites narrow from complete local assignment sets and {c['guard']} from required "
            "branches. Only a bound handle or a mandatory test of that same receiver qualifies.")),
        dict(title='Prior write examples',detail=(
            f"{c['withWriteLead']} reductions overlap earlier write examples. {c['newBeyondWrites']} narrow "
            "at sites without those leads. Neither stage rewrites the original candidates.")),
        dict(title='Scope',detail=(
            "The receiver must be a class represented in this compiled bundle and the call must execute. "
            "Native-only subclasses and the actual runtime path remain outside the proof."))]
    print(cat,c,flush=True)
    return dict(snapshot=info[cat],sha256=sha,counts=dict(c),summary=summary,findings=findings,examples=examples,
                sdk=sdk,byBasis=dict(sorted(by_basis.items())),calls=calls,residual=residual,methods=methods,classes=names)


def build():
    meta = json.loads((DEST/'current.json').read_bytes())
    prior = json.loads(PRIOR.read_bytes())
    report = dict(version='trace-dispatch-1',generation=meta['generation'],catalogs={})
    with closing(open_readonly(DISPATCH)) as dispatch:
        info = dict(dispatch.execute('SELECT key,value FROM metadata'))
        require(info['generation']==report['generation']==prior['generation'],'Stale generation')
        for cat in ROOTS:
            report['catalogs'][cat] = analyze(cat,prior['catalogs'][cat],dispatch,meta,info)
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args = parser.parse_args()
    result = build()
    raw = json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n'
    if args.check:
        require(json.loads(PLAN.read_bytes())==json.loads(raw),'Receiver proof drift')
    else:
        PLAN.write_text(raw,encoding='utf-8')
