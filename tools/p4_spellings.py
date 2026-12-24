"""Reconstruct plausible record spellings from stock sibling names and compiled keys."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.selection_equipment import twid,extend,ROOTS,DB,DEST
from tools.p4_records import TARGET,check
from edgedb.storage import open_readonly

REPORT=ROOT/'planning/p4-spellings.json'

def infer(owners,missing,literals=(),dictionary=()):
    """Test whole names. Never rank an arbitrary string that merely has the right length."""
    result=defaultdict(dict)
    def add(name,rule,source):
        key=twid(name)
        if key in missing:result[key].setdefault(name,dict(rule=rule,source=source))
    for n,src,at in literals:
        if twid(n) in missing:add(n,'compiled literal',dict(symbol=src,at=at))
    for n,space,at in dictionary:
        add(n,'alternate dictionary section',dict(space=space,at=at))
    lengths={k>>32 for k in missing}
    for n in sorted(owners):
        if '_inline' not in n and any(len(n)+suffix in lengths for suffix in (8,9,10)):
            for j in range(256 if n.startswith(('ProgressionBuilds.','Vehicle.')) else 64):
                add(n+'_inline'+str(j),'inline ordinal',n)
        if n.startswith(('Character.','Vehicle.')) and '_inline' not in n:
            add(n.replace('.','.mq062_'),'quest prefix',n)
        for old,new in [('Kurtz_Knife','BoarCarver'),('KnifeKurt','BoarCarver'),('KurtKnife','BoarCarver'),
                        ('Saburo_','BoarCarver_'),('Chefs_Knife','Boar_Carver'),('Butchers_Knife','Boar_Carver'),
                        ('Chef_Knife','Boar_Carver'),('Knife_Default','Boar_Carver'),('Punk_Knife','Boar_Carver')]:
            if old in n:add(n.replace(old,new),'weapon sibling',n)
    # Preset stem appears through the RPGDataPackage reference even when the owner
    # itself has no definition in this cache.
    add('Items.Preset_Sword_Witcher_inline5','equipment family','Items.Preset_Sword_Witcher')
    for variant in ('WeaponMod','WeaponModAbility'):
        add('Items.BoarCarver'+variant,'equipment family','Items.Preset_Knife_Boar_Carver')
    # Hypotheses from observed class fields and nearby gameplay names. Test descendants separately.
    for name,why in [('BaseStats.TripleTequilaStacks','enumName on the stat'),
            ('BaseStatusEffect.ValentinosFrenzyCooldown','ValentinosFrenzy gameplay tag'),
            ('BaseStatusEffect.BoarCarver_Healing','Boar Carver player buff'),
            ('BaseStatusEffect.BoarCarver_Hemorrhage','Boar Carver bleeding package'),
            ('NewPerks.DualWieldingHitPrereq','weapon type and ranged checks on DoubleTroubleLogic'),
            ('NewPerks.DualWieldingRangedKillPrereq','target death, weapon type and ranged checks')]:
        add(name,'field pattern',why)
    for matches in list(result.values()):
        for name in sorted(matches):
            if '_inline' not in name:
                for j in range(64):add(name+'_inline'+str(j),'proposed parent and ordinal',name)
    return result

def main():
    with closing(open_readonly(TARGET)) as rec,closing(open_readonly(DB)) as db,closing(open_readonly(DEST/'p4-scripts.sqlite')) as scripts,closing(open_readonly(DEST/'p4-dictionary.sqlite')) as labels:
        meta=dict(rec.execute('select * from metadata'))
        check(meta['generation']==dict(db.execute('select * from metadata'))['generation'],'Cross-generation records')
        result=dict(version='p4-spellings-1',dictionarySha=dict(labels.execute('select * from metadata'))['raw'],generation=meta['generation'],catalogs={})
        for cat,root in ROOTS.items():
            sha=sha256((root/'r6/cache/final.redscripts').read_bytes()).hexdigest()
            check(dict(scripts.execute('select * from metadata'))[cat+'Sha256']==sha,'Changed script bundle')
            literals=list(scripts.execute("select name,src,at from literal where cat=? and kind='tweak' order by at",(cat,)))
            editions={}
            for source in rec.execute('select * from source where cat=? order by s',(cat,)):
                s=source['s']
                raw=(root/'r6/cache'/source['file']).read_bytes()
                check(sha256(raw).hexdigest()==source['sha'],'Changed cache')
                owners={n for n, in rec.execute('select name from owner where s=? and name is not null',(s,))}
                missing={k:(kind,at,h,blob) for k,kind,at,h,blob in db.execute('select k,kind,at,classHash,fields from definition where s=? and name is null order by k',(s,))}
                dictionary=[row for k in missing for row in labels.execute('select name,space,at from label indexed by byid where space in (1,2) and k=? order by space,at',(k,))]
                matches=infer(owners,missing,literals,dictionary)
                rows=[]
                for k,(kind,at,h,blob) in missing.items():
                    check(struct.unpack_from('<QI',raw,at)==(k,h),'Wrong record bytes')
                    options=[dict(name=name,**proof) for name,proof in sorted(matches.get(k,{}).items())]
                    fields=json.loads(blob)
                    fields.extend([f,key,pos,g,i] for f,key,pos,g,i in rec.execute('select field,k,at,g,i from directory indexed by byowner where s=? and src=? and method=1',(s,k)))
                    for opt in options:
                        for f,key,pos,g,i in fields:
                            check(twid(opt['name']+'.'+f)==key and struct.unpack_from('<QI',raw,pos)==(key,i),'Wrong member position')
                    children=[dict(id=str(extend(k,('_inline'+str(j)).encode())),index=j) for j in range(256)
                              if extend(k,('_inline'+str(j)).encode()) in missing]
                    inbound=[dict(id=str(v),field=f,index=i) for v,f,i in db.execute('select src,field,idx from reference indexed by inbound where s=? and dst=? order by src,field,idx',(s,k))]
                    rows.append(dict(id=str(k),kind=kind,at=at,fields=len(fields),schema=len(json.loads(blob)),options=options,children=children,incoming=inbound))
                c=dict(unnamed=len(rows),dictionary=sum(any(v['rule']=='alternate dictionary section' for v in x['options']) for x in rows),
                       literals=sum(any(v['rule']=='compiled literal' for v in x['options']) for x in rows),unique=sum(len(x['options'])==1 for x in rows),competing=sum(len(x['options'])>1 for x in rows),
                       open=sum(not x['options'] for x in rows),members=sum(x['fields'] for x in rows if x['options']))
                print(cat,source['edition'],c,'open',[(x['kind'],x['id']) for x in rows if not x['options']],flush=True)
                editions[source['edition']]=dict(sha=source['sha'],counts=c,rows=rows,
                    summary=f"{c['unique']} of {c['unnamed']} unnamed records have one proposed spelling. {c['open']} remain without a suggestion.")
            result['catalogs'][cat]=dict(snapshot=meta[cat],scriptSha=sha,editions=editions)
        body=json.dumps(result,indent=2)+'\n'
        if '--check' in sys.argv:check(REPORT.read_text('utf8')==body,'Changed spelling candidates')
        else:
            p=REPORT.with_suffix('.stage.json')
            p.write_text(body,encoding='utf8',newline='\n')
            p.replace(REPORT)
if __name__=='__main__':main()
