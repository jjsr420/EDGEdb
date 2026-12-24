"""Compare the four stock perk caches and the direct script paths that consume them."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.p4_records import DB, ROOTS, TARGET, open_readonly
from tools.p4_scripts_reader import code, SHORT, uint
from edgedb.gameplay import flat_info, identifier, record
from edgedb.p4_scripts import graph

OUT = ROOT/'planning/p4-perk.json'
LEVEL = 'NewPerks.Cool_Central_Milestone_2_inline0'
TECH = 'NewPerks.Tech_Central_Perk_3_3'
RTDB = 'RTDB.NewPerkLevelData'
BUY = 'onBuyDataPackage'
HELPER = 'GetNewPerkOnBuyGLPackageTDBID'


def require(test, reason):
    if not test:
        raise ValueError(reason)


def scripts(sc, cat, raw):
    def symbol(k):
        return sc.execute('select * from symbol where cat=? and id=?', (cat,k)).fetchone()

    def instructions(k):
        r = symbol(k)
        return list(code(raw,r['body'],r['end'],uint(raw,r['body']-4)))

    def direct(k, incoming=False):
        clause = 'c.dst' if incoming else 't.src'
        rows = sc.execute(f"""select t.src,c.dst,t.at,t.line from site t join candidate c using(cat,at)
                           where t.cat=? and {clause}=? and t.kind='direct' order by t.at""", (cat,k))
        result = []
        for src,dst,at,line in rows:
            require(raw[at]==36 and uint(raw,at+5)==dst, 'Direct operand mismatch')
            a,b = symbol(src),symbol(dst)
            link = dict(src=src,caller=a['name'],at=at,line=line,dst=dst,owner=b['owner'],method=b['name'])
            if incoming and cat=='stock251' and b['name'].startswith('ActivateNewPerk;'):
                ops = instructions(src)
                pc = next(pc for _,pos,pc in ops if pos==at)
                end = pc+3+SHORT(raw,at+1)[0]
                i = next(i for i,(op,_,pc) in enumerate(ops) if op==38 and pc==end-1)
                op,pos,_ = ops[i-1]
                require(op in (19,20), 'Nonliteral purchase argument')
                link.update(isJustBought=op==19, argumentAt=pos)
            result.append(link)
        return result

    methods = {}
    for owner in ('PlayerDevelopmentData','SetFactEffector','NewPerkLevelData_Record'):
        names = {'PlayerDevelopmentData':{'ActivateNewPerk','DeactivateNewPerk',HELPER},
                 'NewPerkLevelData_Record':{'OnBuyDataPackage'},
                 'SetFactEffector':{'Initialize','ActionOn'}}
        for k,name in sc.execute("select id,name from symbol where cat=? and owner=? and kind='function'",(cat,owner)):
            key = name.split(';')[0]
            if key not in names[owner]:
                continue
            r = symbol(k)
            m = methods[key] = dict(id=k,owner=owner,signature=r['signature'],at=r['at'],native=bool(r['native']),
                                    calls=direct(k))
            if owner=='SetFactEffector':
                m['fields'] = [dict(x) for x in sc.execute("""select s.name,a.at,a.access from access a
                    join symbol s on s.cat=a.cat and s.id=a.field where a.cat=? and a.src=? order by a.at""",(cat,k))]
                m['keys'] = [dict(x) for x in sc.execute("select name,at from literal where cat=? and src=? and kind='tweak' order by at",(cat,k))]
            else:
                m['callers'] = direct(k,True)
    activate = methods['ActivateNewPerk']
    new = cat=='stock251'
    require(('OnBuyDataPackage' in methods)==(HELPER in methods)==new, 'Unexpected script version')
    for key,action in [('ActivateNewPerk','ApplyPackage'),('DeactivateNewPerk','RemovePackage')]:
        sequence = [x['method'].split(';')[0] for x in methods[key]['calls']]
        expected = ([HELPER,action] if new else [])+['GetNewPerkGLPackageTDBID',action]
        require(sequence[-len(expected):]==expected, 'Package call order changed')
    if new:
        incoming = methods['OnBuyDataPackage']['callers']
        require(len(incoming)==1 and incoming[0]['at']==13348471 and incoming[0]['src']==methods[HELPER]['id'],
                'Getter operand changed')
        flags = {x['caller'].split(';')[0]:x['isJustBought'] for x in activate['callers']}
        require(flags=={'BuyNewPerk':True,'OnRestored':False}, 'Activation argument changed')
        ops = instructions(activate['id'])
        i = next(i for i,(op,_,_) in enumerate(ops) if op==32)
        _,at,pc = ops[i]
        op,pos,_ = ops[i+1]
        param = symbol(uint(raw,pos+1))
        jump = pc+3+SHORT(raw,at+1)[0]
        target = next(a for _,a,p in ops if p==jump)
        a,b,c,_ = activate['calls'][-4:]
        require(op==25 and param['name']=='isJustBought' and pos<a['at']<b['at']<target<c['at'], 'Guard changed')
        activate['guard'] = dict(at=at,parameter=param['name'],parameterAt=pos,falseTarget=target)
        require([x['name'] for x in methods['Initialize']['keys']]==['.fact','.value'] and
                [x['name'] for x in methods['ActionOn']['fields']]==['m_fact','m_value'] and
                methods['ActionOn']['calls'][-1]['method']=='SetFact', 'Effector changed')
    return methods


def trace(db, src, s, raw, new):
    def flat(name, field):
        k = identifier(name+'.'+field)
        row = db.execute('select * from directory where s=? and k=?',(s,k)).fetchone()
        if not row:
            return dict(flat=str(k),absent=True)
        info = flat_info(db,src,s,row)
        require(struct.unpack_from('<QI',raw,row['at'])==(k,row['i']), 'Directory mismatch')
        if info['type']=='TweakDBID':
            require(str(struct.unpack_from('<Q',raw,info['valueAt'])[0])==info['value'],'Value mismatch')
        return info

    def fields(name):
        r = record(db,src,s,identifier(name),0,2)
        return {x['field']:x for x in r['fields']}

    def branch(pkg):
        eff = fields(pkg['targets'][0]['name'])['effectors']
        require(len(eff['targets'])==1, 'Additional effector')
        body = fields(eff['targets'][0]['name'])
        keys = ('effectorClassName','prereqRecord','fact','value','statusEffect','count','removeWithEffector')
        return dict(package=pkg,effectors=eff,fields={k:body[k] for k in keys if k in body})

    owners = list(db.execute("select k,name from owner where s=? and kind='NewPerkLevelData' order by k",(s,)))
    matches = []
    for k,name in owners:
        require(name and identifier(name)==k, 'Missing level name')
        item = flat(name,BUY)
        if not item.get('absent'):
            require(item['owner']==str(k) and item['type']=='TweakDBID' and item['method']=='candidate',
                    'Changed field attribution')
            matches.append(item)
    populated = [x for x in matches if x['value']!='0']
    level = fields(LEVEL)
    require(len(owners)==236 and len(matches)==236*new and populated==([level[BUY]] if new else []),
            'Unexpected level population')
    regular = branch(level['dataPackage'])
    require(regular['fields']['statusEffect']['targets'][0]['name']=='BaseStatusEffect.DoubleTroubleLogic'
            and regular['fields']['prereqRecord']['targets'][0]['name']=='Prereqs.CoolDualWieldGunsHeldPrereq',
            'Changed regular branch')
    purchase = branch(level[BUY]) if new else None
    if purchase:
        f = purchase['fields']
        require((f['effectorClassName']['value'],f['fact']['value'],f['value']['value'])==
                ('SetFactEffector','NeedFirstEquipDualWield',1), 'Changed effector values')
    levels = fields(TECH)['levels']
    require(levels['value']==[str(identifier(RTDB))] and levels['targets'][0]['missing'], 'Tech level changed')
    probes = {key:flat(RTDB,key) for key in sorted(set(level)|{BUY})}
    hits = [v for v in probes.values() if not v.get('absent')]
    require(len(hits)==5+new and all(x['owner'] is None for x in hits) and
            (not new or probes[BUY]['value']=='0'), 'RTDB keys changed')
    counts = dict(levels=len(owners),onBuyFields=len(matches),zero=len(matches)-len(populated),
                  nonzero=len(populated),rtdbMatches=len(hits))
    summary = ('All 236 level records have a candidate onBuyDataPackage. Only Cool_Central_Milestone_2_inline0 has a nonzero ID.'
               if new else 'None of the 236 level records has an onBuyDataPackage key. The script cache also lacks the getter.')
    findings = [dict(title='Regular perk package',
                     detail=('The regular package moved to inline4 → inline5. ' if new else 'The regular package uses inline2 → inline3. ')+
                     'Both builds pair DoubleTroubleLogic with CoolDualWieldGunsHeldPrereq.')]
    if new:
        findings.extend([
            dict(title='Purchase and restore',
                 detail='PlayerDevelopmentData.GetNewPerkOnBuyGLPackageTDBID calls OnBuyDataPackage at byte 13348471. BuyNewPerk passes true to ActivateNewPerk. OnRestored passes false and skips the first ApplyPackage. DeactivateNewPerk has both removal calls.'),
            dict(title='Fact effector',
                 detail='The reused inline2 → inline3 IDs now lead to SetFactEffector with candidate fact NeedFirstEquipDualWield and value 1. ActionOn calls SetFact. Runtime dispatch and any fact change remain unverified.')])
    findings.append(dict(title='Missing Tech level',
        detail=f'{TECH}.levels[0] points to 91068214685, matching {RTDB}. The record is absent. {len(hits)} unassigned keys match this prefix'+
               (', including a zero purchase ID.' if new else '.')+' This suggests a default row. The name and ownership remain provisional.'))
    return dict(sha=sha256(raw).hexdigest(),counts=counts,summary=summary,findings=findings,
                level=LEVEL,levelId=str(identifier(LEVEL)),purchaseKey=flat(LEVEL,BUY),regular=regular,purchase=purchase,
                tech=dict(name=TECH,levels=levels,proposedPrefix=RTDB,keys=probes))


def build():
    with closing(open_readonly(TARGET)) as db, closing(open_readonly(DB)) as src:
        pins = dict(db.execute('select * from metadata'))
        report = dict(version='p4-perk-1',generation=pins['generation'],catalogs={})
        for cat,root in ROOTS.items():
            cache = root/'r6/cache'
            script = (cache/'final.redscripts').read_bytes()
            with graph(cat) as (sc,proof):
                require(proof['snapshot']==pins[cat] and proof['generation']==pins['generation']
                        and proof['sha256']==sha256(script).hexdigest(), 'Script pin mismatch')
                c = report['catalogs'][cat] = dict(snapshot=pins[cat],script=proof['sha256'],
                                                   methods=scripts(sc,cat,script),editions={})
            for row in db.execute('select s,edition,file,sha,script from source where cat=? order by s',(cat,)):
                e = trace(db,src,row['s'],(cache/row['file']).read_bytes(),cat=='stock251')
                require(e['sha']==row['sha'] and c['script']==row['script'],'Cache pin mismatch')
                c['editions'][row['edition']] = e
                print(cat,row['edition'],e['counts'])
            require(set(c['editions'])=={'base','ep1'}, 'Missing cache')
        return report


if __name__=='__main__':
    result = build()
    if '--check' not in sys.argv:
        stage = OUT.with_suffix('.stage.json')
        stage.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        stage.replace(OUT)
    require(json.loads(OUT.read_bytes())==result, 'Report drift')
