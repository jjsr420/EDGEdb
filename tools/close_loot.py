"""Additional loot-table spelling tests and direct lookup of absent target IDs."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import argparse,json,re,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.repair_scripts import (RECORDS,EQUIPMENT,DEST,ROOTS,identifier,Bundle,open_readonly,pins,check)
from tools.selection_equipment import extend

REPORT=ROOT/'planning/close-loot.json'
FAMILIES='Aldecaldos Animals Arasaka KangTao Kurtz Maelstrom Militech Moxies Scavengers TygerClaws Valentinos VoodooBoys Wraiths SixthStreet'.split()
PROPERTIES=('lootItems','lootGenerationType','lootTableInclusions','queries','maxItemsToLoot','minItemsToLoot')


def expand(db,s,targets):
    """Use stock stems and split roles before category and tier."""
    stock=[n for n, in db.execute("""select name from owner where s=? and kind='LootTable'
                     and name like 'Loot.%' and name not like '%inline%' order by name""",(s,))]
    districts={n[:-7] for n in stock if n.endswith('Gadgets')}
    terms={}
    families={}
    roles={'':None}
    for name in stock:
        district=max((p for p in districts if name.startswith(p)),key=len,default='')
        if district and name!=district:
            terms.setdefault(name[len(district):],name)
        for word in re.findall('[A-Z][a-z]+',name):
            terms.setdefault(word,name)
        for f in FAMILIES:
            base='Loot.'+f
            if name.startswith(base):
                families.setdefault(f,name)
                fragment=name[len(base):]
                for m in re.finditer('[A-Z]',fragment):
                    roles.setdefault(fragment[:m.start()],name)
    found=defaultdict(dict)
    expected={int(k)>>32 for k in targets}
    checks=0
    for f,first in sorted(families.items()):
        for role,second in sorted(roles.items()):
            for term,third in sorted(terms.items()):
                for tier in ('','T1','T2','T3'):
                    name='Loot.'+f+role+term+tier
                    if len(name.encode()) not in expected:
                        continue
                    checks+=1
                    key=str(identifier(name))
                    if key in targets:
                        found[key].setdefault(name,dict(faction=f,role=role,term=term,tier=tier,
                                                  siblings=[first,second,third]))
    return found,dict(families=len(families),roles=len(roles),terms=len(terms),checks=checks)


def edition(cat,ed,s,src,rec,eq,labels,script):
    unknown={t['id'] for t in src['archive'] if not t['names'] and not t['expansion']}
    entities={v['id'] for v in script['compiled'] if not v['spelling']}
    found,stats=expand(rec,s,unknown|entities)
    def verify(k):
        n=int(k)
        check(not rec.execute('select 1 from owner where s=? and k=?',(s,n)).fetchone(),'Owner present')
        check(not eq.execute('select 1 from query where s=? and k=?',(s,n)).fetchone(),'Query present')
        return dict(dictionary=[dict(r) for r in labels.execute(
              'select space,name,at from label where space in (0,1,2) and k=? order by space,at',(n,))],
                    compiled=sorted(script['names'].get(n,set())))
    absent=[]
    for r in src['absent']:
        check(str(identifier(r['name']))==r['id'],'Changed absent name')
        evidence=verify(r['id'])
        absent.append(dict(id=r['id'],name=r['name'],proposedClass=r['candidate'],**evidence))
    unresolved=[dict(id=k,**verify(k),proposals=found.get(k,{})) for k in sorted(entities)]
    archive=[]
    for item in src['archive']:
        k=item['id']
        if k not in unknown:
            continue
        matches=found.get(k,{})
        check(all(str(identifier(n))==k for n in matches),'Wrong proposed spelling')
        check(all(not rec.execute('select 1 from directory where s=? and k=?',
             (s,extend(int(k),('.'+p).encode()))).fetchone() for p in PROPERTIES),'Unexpected table fields')
        archive.append(dict(id=k,uses=item['uses'],proposals=matches,**verify(k),
                  location=script['locations'][k][0],coOccurrences=item['coOccurrences']))
    named=[t for t in archive if t['proposals']]
    prior=sum(bool(t['names']) for t in src['archive'])
    priorUses=sum(t['uses'] for t in src['archive'] if t['names'])
    c=dict(tested=len(archive),original=prior+len(archive),prior=prior,priorUses=priorUses,
           newIds=len(named),newUses=sum(t['uses'] for t in named),
           clothing=sum(any('Clothing' in v for v in t['proposals']) for t in named),
           combined=prior+len(named),combinedUses=priorUses+sum(t['uses'] for t in named),
           remaining=len(archive)-len(named),remainingUses=sum(t['uses'] for t in archive if not t['proposals']),
           unnamedEntities=len(unresolved),absent=len(absent),
           dictionaryAbsent=sum(any(v['name']==t['name'] for v in t['dictionary']) for t in absent),
           compiledAbsent=sum(t['name'] in t['compiled'] for t in absent))
    return dict(sha=src['sha'],counts=c,archive=archive,entities=unresolved,absent=absent,vocabulary=stats)


def build():
    meta=pins()
    old=json.loads((ROOT/'planning/repair-records.json').read_bytes())
    result=dict(version='close-loot-1',generation=meta['generation'],catalogs={})
    check(old['generation']==meta['generation'],'Stale earlier records')
    with closing(open_readonly(RECORDS)) as rec,closing(open_readonly(EQUIPMENT)) as eq,closing(open_readonly(DEST/'p4-dictionary.sqlite')) as labels:
        result['dictionarySha']=dict(labels.execute('select * from metadata'))['raw']
        for db in (rec,eq):
            check(dict(db.execute('select * from metadata'))['generation']==meta['generation'],'Stale record metadata')
        for cat,root in ROOTS.items():
            prior=old['catalogs'][cat]
            raw=(root/'r6/cache/final.redscripts').read_bytes()
            check(sha256(raw).hexdigest()==prior['sha256']==meta[cat+'Sha256'],'Changed stock script')
            check(prior['snapshot']==meta[cat],'Changed catalog')
            bundle=Bundle(raw)
            names=defaultdict(set)
            for label in (*bundle.tweaks,*bundle.strings,*bundle.names):
                if '.' in label and 0<len(label.encode())<=255:
                    names[identifier(label)].add(label)
            context=dict(compiled=prior['compiled'],locations=prior['archiveUses'],names=names)
            editions={}
            for s,ed,file,digest in rec.execute('select s,edition,file,sha from source where cat=? order by s',(cat,)):
                src=prior['editions'][ed]
                check(sha256((root/'r6/cache'/file).read_bytes()).hexdigest()==src['sha']==digest,'Changed cache')
                editions[ed]=edition(cat,ed,s,src,rec,eq,labels,context)
            c=editions['ep1']['counts']
            summary=(f"{c['newIds']} additional candidate names cover {c['newUses']} archive references. "
                     f"The combined spelling passes cover {c['combined']} IDs and {c['combinedUses']:,} uses. "
                     f"{c['remaining']} IDs across {c['remainingUses']} uses remain unnamed.")
            findings=[
                dict(title='Clothing tables',detail=f"{c['clothing']} new names follow a faction, NPC role, Clothing and tier pattern. "
                     "The stock directories still lack matching table definitions."),
                dict(title='Prior missing definitions',detail=f"{c['dictionaryAbsent']} of {c['absent']} absent targets have exact dictionary labels. "
                     "A label cannot supply a missing record."),
                dict(title='Separate entity keys',detail='The six entity IDs remain unnamed. These results cover the world loot appendix only.')]
            examples=[dict(title=n,id=t['id'],detail=f"{t['uses']} archive uses. One witness is at byte {t['location']['at']} in archive "
                     f"{t['location']['sid']}, ordinal {t['location']['ordinal']}.") for t in sorted(editions['ep1']['archive'],
                     key=lambda t:-t['uses']) for n in t['proposals']]
            result['catalogs'][cat]=dict(snapshot=meta[cat],sha256=prior['sha256'],counts=c,summary=summary,
                                    findings=findings,examples=examples,editions=editions)
            print(cat,c,flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    result=build()
    if args.check:
        check(result==json.loads(REPORT.read_bytes()),'Loot report changed')
    else:
        stage=REPORT.with_suffix('.stage.json')
        stage.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
        stage.replace(REPORT)
