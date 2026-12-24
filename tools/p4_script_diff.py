"""Compare exact owner/signature pairs across both compiled bundles, independently of pool order."""
from collections import Counter,defaultdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import json,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p4_scripts import ROOTS,pins
from tools.p4_scripts_reader import Bundle,CALL,SHORT,code,uint,check,WIDTHS
from edgedb.p4_scripts import graph

OUT=ROOT/'planning/p4-script-diff.json'
PERK=ROOT/'planning/p4-perk.json'


def group(bundle):
    keys=defaultdict(list)
    for f in bundle.symbols:
        if f.tag==5:
            keys[bundle.symbols[f.parent].name,f.signature].append(f)
    return keys


def describe(b,f):
    return dict(id=f.id,at=f.at,owner=b.symbols[f.parent].name,name=f.name,signature=f.signature,
                flags=f.flags,native=bool(f.flags&16),callback=bool(f.flags&64),body=f.body,end=f.end)


class Normal:
    def __init__(self,b):
        self.b=b
        self.d=b.data
        self.ref=lru_cache(maxsize=None)(self.ref)
        self.flat={14:b.names,16:b.strings,17:b.tweaks,18:b.resources}
        self.totals=Counter()

    def ref(self,k):
        s=self.b.symbols[k]
        owner=self.b.symbols[s.parent]
        # A parameter or local is scoped by the function pair already being compared.
        if s.tag in (6,7):
            return (s.tag,s.signature,s.flags)
        if s.tag==2:
            return (s.tag,owner.name,s.name,self.d[s.at:s.end])
        return (s.tag,owner.name,s.name,s.signature)

    def operand(self,op,a):
        d=self.d
        if op in self.flat:
            return self.flat[op][uint(d,a+1)]
        if op==15:
            return (self.ref(uint(d,a+1)),self.ref(uint(d,a+5)))
        if op in (36,37):
            delta,line,key,flags=CALL(d,a+1)
            # Keep relative call exits and argument flags. Omit only the source line.
            return (delta,self.ref(key) if op==36 else self.b.names[key],flags)
        if op==35:
            return (d[a+1],self.ref(uint(d,a+2)))
        if op in (24,25,26,28,40,*range(42,49),*range(52,86),88,89,90,91,92,93,102,103):
            return (self.ref(uint(d,a+1)),d[a+5:a+WIDTHS[op][0]])
        size=WIDTHS[op][0]
        if op==51:
            size+=uint(d,a+1)
        return d[a+1:a+size]

    def body(self,f):
        if not f.body:
            return [],[]
        ops=code(self.d,f.body,f.end,uint(self.d,f.body-4))
        self.totals.update(bodies=1,instructions=len(ops))
        return ops,[(op,self.operand(op,a)) for op,a,_ in ops]

    def summary(self,f,ops,items):
        row=describe(self.b,f)
        row.update(instructions=len(ops),normalized=sha256(repr(items).encode()).hexdigest())
        return row

    def calls(self,ops):
        out=Counter()
        for op,a,_ in ops:
            if op==36:
                s=self.b.symbols[uint(self.d,a+5)]
                out['.'.join(x for x in (self.b.symbols[s.parent].name,s.name) if x)]+=1
            if op==37:
                out['virtual '+self.b.names[uint(self.d,a+5)]]+=1
        return out


def perk_example(meta,b):
    report=json.loads(PERK.read_bytes())
    stock=report['catalogs']['stock251']
    check(report['generation']==meta['generation'] and stock['script']==meta['stock251Sha256'],'Perk receipt')
    cases=[]
    for e,entry in stock['editions'].items():
        f=entry['purchase']['fields']
        check(f['fact']['value']=='NeedFirstEquipDualWield' and f['value']['value']==1,'Perk value')
        cases.append(dict(edition=e,sha=entry['sha'],level=entry['level'],package=entry['purchaseKey']['value'],
                          className=f['effectorClassName']['value'],fact=f['fact'],value=f['value']))
    fn=next(s for s in b.symbols if s.tag==5 and s.name.startswith('TryConsumeNeedFirstEquipDualWield;'))
    raw=b.data
    ops=code(raw,fn.body,fn.end,uint(raw,fn.body-4))
    check([op for op,a,pc in ops]==[22,24,36,41,25,36,38,38,32,36,41,24,36,14,38,3,38,41,24,36,14,3,38,39,19,39,20,0],
          'Consumer body layout')
    calls={b.symbols[uint(raw,a+5)].name:a for op,a,_ in ops if op==36}
    check('OperatorGreater;Int32Int32;Bool' in calls and 'GetFact' in calls and 'SetFact' in calls,'Consumer selectors')
    check([b.names[uint(raw,a+1)] for op,a,_ in ops if op==14]==['NeedFirstEquipDualWield']*2,'Fact operands')
    check(len({uint(raw,a+1) for op,a,_ in ops if op==24})==1,'Quest system receiver')
    _,branch,pc=ops[8]
    check(pc+3+SHORT(raw,branch+1)[0]==ops[25][2],'Consumer false return')
    with graph('stock251') as (db,p):
        callers=[dict(r) for r in db.execute("""select t.src,t.at,t.kind,s.owner,s.name from site t
            join candidate c using(cat,at) join symbol s on s.cat=t.cat and s.id=t.src
            where t.cat='stock251' and c.dst=? order by t.at""",(fn.id,))]
    check(len(callers)==1 and callers[0]['kind']=='direct' and uint(raw,callers[0]['at']+5)==fn.id,'Equipment caller')
    # Preserve the outer gate and short-circuit operands of the equipment caller separately.
    caller=b.symbols[callers[0]['src']]
    block=code(raw,caller.body,caller.end,uint(raw,caller.body-4))
    gate=[]
    expected={18779371:'isInCombat',18779391:'preventFirstEquip',18779423:'isLeftWeapon',
              18779450:'DualEquip',18779473:'firstEquip',18779529:'FirstEquip',18779552:'forceFirstEquip',
              18779592:'DualEquip',18779604:fn.name,18779645:'HasPlayedFirstEquip;TweakDBID'}
    for op,a,pc in block:
        if not 18779335<=a<=18779691:
            continue
        if op in (15,24,25,26,36):
            name=b.symbols[uint(raw,a+(5 if op in (15,36) else 1))].name
        elif op==16:
            name=b.strings[uint(raw,a+1)]
        elif op in (32,33):
            gate.append(dict(at=a,pc=pc,opcode=op,target=pc+3+SHORT(raw,a+1)[0]))
            continue
        else:
            continue
        if a in expected:
            check(expected.pop(a)==name,'Changed gate operand')
        gate.append(dict(at=a,pc=pc,opcode=op,name=name))
    check(not expected and all(raw[a]==42 for a in (18779432,18779511,18779574)),'First equip condition')
    return dict(title='A purchase fact reaches equipment code',id=fn.id,owner=b.symbols[fn.parent].name,
        detail='In 2.51 the purchase-only branch names a SetFactEffector with candidate NeedFirstEquipDualWield = 1. HandleWeaponEquip calls the new helper. Its script reads that fact, tests for a positive value and writes zero before returning true. Otherwise it returns false. Native delivery and other fact writers remain open.',
        purchase=cases,guard=stock['methods']['ActivateNewPerk']['guard'],callers=callers,equipmentGate=gate,
        operands=dict(calls=calls,branch=branch,readAt=ops[13][1],writeAt=ops[20][1],integerOpcode=3,
                      zeroAt=[ops[15][1],ops[21][1]],trueReturn=ops[23][1],falseReturn=ops[25][1]))


def build():
    meta=pins()
    bs={cat:Bundle((root/'r6/cache/final.redscripts').read_bytes()) for cat,root in ROOTS.items()}
    for cat,b in bs.items():
        check(sha256(b.data).hexdigest()==meta[cat+'Sha256'],'Source fingerprint')
        with graph(cat) as (db,p):
            check(p['sha256']==meta[cat+'Sha256'],'Script index drift')
            check(not db.execute("""select 1 from symbol where cat=? and kind in ('local','parameter')
                group by parent,kind,name having count(*)>1 limit 1""",(cat,)).fetchone(),'Ambiguous local name')
    old,new=bs['stock25'],bs['stock251']
    x,y=Normal(old),Normal(new)
    left,right=group(old),group(new)
    counts=Counter(stock25=sum(map(len,left.values())),stock251=sum(map(len,right.values())),
                   sameBodies=0,rawChanged=0,shiftOnly=0,bodyPairs=0,paired=0)
    result=dict(version='p4-script-diff-1',generation=meta['generation'],snapshots={k:meta[k] for k in bs},
                sha256={k:meta[k+'Sha256'] for k in bs},counts=counts,changes=[],only25=[],only251=[],
                collisions=[],metadataChanges=[])
    for key in sorted(set(left)|set(right)):
        a,b=left[key],right[key]
        if len(a)>1 or len(b)>1:
            result['collisions'].append(dict(owner=key[0],signature=key[1],stock25=[describe(old,f) for f in a],
                                              stock251=[describe(new,f) for f in b]))
            continue
        if not a or not b:
            f=(a or b)[0]
            norm=x if a else y
            ops,items=norm.body(f)
            result['only25' if a else 'only251'].append(norm.summary(f,ops,items))
            continue
        f,g=a[0],b[0]
        counts['paired']+=1
        if f.flags!=g.flags or f.name!=g.name or x.ref(f.base)!=y.ref(g.base):
            result['metadataChanges'].append(dict(stock25=describe(old,f),stock251=describe(new,g)))
        if not f.body and not g.body:
            continue
        counts['bodyPairs']+=1
        ops,u=x.body(f)
        other,v=y.body(g)
        raw=(old.data[f.body:f.end] if f.body else None)!=(new.data[g.body:g.end] if g.body else None)
        counts['rawChanged']+=raw
        if u==v and bool(f.body)==bool(g.body):
            counts['sameBodies']+=1
            counts['shiftOnly']+=raw
            continue
        enum_changes=[]
        same_shapes=len(u)==len(v)
        for idx,((op,p),(op2,q)) in enumerate(zip(u,v)):
            if op==op2==15 and p!=q and p[0]==q[0] and p[1][:-1]==q[1][:-1]:
                member=p[1]
                check(len(member[-1])==len(q[1][-1])==8,'Enum value width')
                enum_changes.append(dict(index=idx,enum=member[1],member=member[2],
                    old=str(int.from_bytes(member[-1],'little',signed=True)),
                    new=str(int.from_bytes(q[1][-1],'little',signed=True))))
            elif op!=op2 or p!=q:
                same_shapes=False
        enum_only=bool(enum_changes and same_shapes)
        counts['enumOnly']+=int(enum_only)
        before,after=x.calls(ops),y.calls(other)
        pos=next((i for i,(p,q) in enumerate(zip(u,v)) if p!=q),min(len(u),len(v)))
        def mismatch(ops, pos=pos):
            if pos<len(ops):
                op,at,pc=ops[pos]
                return dict(index=pos,at=at,op=op,pc=pc)
        result['changes'].append(dict(owner=key[0],signature=key[1],stock25=x.summary(f,ops,u),
            stock251=y.summary(g,other,v),first25=mismatch(ops),first251=mismatch(other),
            removedCalls=dict(before-after),addedCalls=dict(after-before),enumOnly=enum_only,enumOperands=enum_changes))
    for key in ('only25','only251','collisions','metadataChanges'):
        counts[key]=len(result[key])
    counts['changedBodies']=len(result['changes'])
    check(counts['bodyPairs']==counts['changedBodies']+counts['sameBodies'],'Body reconciliation')
    result['totals']=dict(stock25=dict(x.totals),stock251=dict(y.totals))
    result['summary']=(f"{counts['paired']:,} functions pair by exact owner and signature. "
        f"{counts['changedBodies']:,} paired bodies differ after resolving pool indices and removing source line numbers. "
        f"{counts['only25']} keys occur only in 2.5 and {counts['only251']} only in 2.51.")
    counts['otherChanges']=counts['changedBodies']-counts['enumOnly']
    result['summary']+=f" {counts['enumOnly']} differences involve only numeric values of identically named enum members."
    example=next(r for r in result['changes'] if r['enumOnly'])
    e=example['enumOperands'][0]
    deactivate=next(r for r in result['changes'] if r['owner']=='PlayerDevelopmentData' and r['stock251']['name'].startswith('DeactivateNewPerk;'))
    check(deactivate['addedCalls']['GameplayLogicPackageSystem.RemovePackage']==1,'Removal difference')
    result['examples']=[perk_example(meta,new),
        dict(title='An enum value moves',owner=example['owner'],id=example['stock251']['id'],
             detail=f"{example['owner']}.{example['stock251']['name'].split(';')[0]} still refers to {e['enum']}.{e['member']}. Its stored value shifts from {e['old']} to {e['new']}. The normalized instruction sequence otherwise matches by member name."),
        dict(title='Removing a perk level',owner=deactivate['owner'],id=deactivate['stock251']['id'],
             detail='The 2.51 DeactivateNewPerk body adds a purchase package lookup and another RemovePackage call. That call alone cannot establish whether the fact is reset.')]
    result['examples'].insert(1,dict(title='When equipment can consume the fact',owner='EquipmentBaseTransition',
        id=result['examples'][0]['callers'][0]['src'],
        detail='The firstEquip assignment checks combat and prevention flags. A left weapon requires DualEquip. The helper is in a short-circuit DualEquip branch after FirstEquip and forceFirstEquip checks. A prior true result can bypass consumption.'))
    x.ref.cache_clear()
    y.ref.cache_clear()
    print(counts,result['totals'])
    return result


if __name__=='__main__':
    result=build()
    if '--check' not in sys.argv:
        tmp=OUT.with_suffix('.stage.json')
        tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        tmp.replace(OUT)
    check(json.loads(OUT.read_bytes())==result,'Script comparison drift')
