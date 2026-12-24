"""Cross-check unlisted TweakDB record IDs, their stored flats and typed references."""
from contextlib import closing
from collections import Counter
import json,re,sys,struct
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.gameplay import gameplay,identifier
from edgedb.storage import current,HOME,open_readonly
from tools.index_packages import DEST,ROOTS
PLAN=ROOT/'planning'
TARGET=PLAN/'trace-records.json'
FENCE='RTDB.SquadFenceBase'


def need(ok,reason):
    if not ok:raise ValueError(reason)


def compare_fields(left,right):
    fields=sorted(left.keys() & right.keys())
    both=[f for f in fields if left[f]['type']==right[f]['type']]
    same=[f for f in both if left[f]['value']==right[f]['value']]
    pooled=[f for f in same if (left[f]['pool'],left[f]['entry'])==(right[f]['pool'],right[f]['entry'])]
    return dict(shared=len(fields),typed=len(both),equal=len(same),samePool=len(pooled),
                differences=sorted((set(left)|set(right))-set(same)))


def inspect(cat,ed,s,cache,db,sc,labels,targets):
    def get(group,name):
        return gameplay(current(HOME,cat),cat,group,ed,key=name,limit=100)
    def fields(name):
        rows=get('prefix' if name.startswith('RTDB.') else 'record',name)
        need(len(rows['fields'])==rows['total'] or not name.startswith('RTDB.'),'Truncated prefix')
        return {r['field'] or r['nameEvidence']['suffix']:r for r in rows['fields']}
    def trim(row):
        return {k:row[k] for k in ('flat','at','type','value','valueAt','entry','pool')}
    compiled={x['name'][:-7]:x['id'] for x in sc.execute(
        "SELECT id,name FROM symbol WHERE cat=? AND kind='class' AND name LIKE '%_Record'",(cat,))}
    known={k for k in labels if k[5:] in compiled}
    registered={k for k, in db.execute("SELECT name FROM owner WHERE s=? AND name GLOB 'RTDB.*'",(s,))}
    indexed={name for name in known if db.execute('SELECT 1 FROM owner WHERE s=? AND k=?',(s,identifier(name))).fetchone()}
    need(indexed==registered,'Numeric RTDB inventory differs from listed labels')
    n=Counter(dictionaryClasses=len(labels),matches=len(known),listedClasses=len(known&registered),
              inlineRows=sum(bool(re.fullmatch(r'RTDB\..+_inline\d+',x)) for x in registered))
    need(len(registered)==n['inlineRows'] and known==labels.keys(),'RTDB class inventory changed')
    rows=[]
    for case in targets:
        name=case['name']; key=case['id']
        need(str(identifier(name))==key and not db.execute('SELECT 1 FROM owner WHERE s=? AND k=?',(s,int(key))).fetchone(),'Record ID changed')
        resolved=get('resolution',name)['rows'][0]
        proof=resolved['proof']
        callers=Counter(x['label'].rsplit('.',1)[0] for x in proof['uses'])
        out=dict(key=key,name=name,kind=case['candidate'],recordPresent=False,uses=len(proof['uses']),callers=dict(callers),
                 fields=len(proof['fields']),proposed=sum(x['proposed'] for x in proof['fields']),
                 classPrefix=name in known,peers=proof['nearest'])
        n['ids']+=1
        n['withFlats']+=bool(proof['fields'])
        n['classPrefixes']+=out['classPrefix']
        n['uses']+=out['uses']
        if out['classPrefix']:
            need(name[5:]==case['candidate'],'Candidate class changed')
            out.update(symbol=compiled[name[5:]],dictionaryAt=labels[name],values={})
            for f in proof['fields']:
                raw=get('flat',f['key'])['fields'][0]
                need(str(identifier(name+'.'+f['field']))==f['key']==raw['flat'] and raw['valueAt']==f['valueAt'],'Flat mismatch')
                out['values'][f['field']]=dict(trim(raw),proposed=f['proposed'])
        rows.append(out)
    fence=next(r for r in rows if r['name']==FENCE)
    profile=fields('RTDB.SquadBase')
    members=[]
    totals=Counter()
    for name,key in db.execute("SELECT name,k FROM owner WHERE s=? AND kind='SquadBase' ORDER BY k",(s,)):
        squad=fields(str(key))
        matches=compare_fields(profile,squad)
        values={k:r['value'] for k,r in squad.items() if k.endswith('Fence')}
        totals.update(values.values())
        members.append(dict(name=name,key=str(key),fields=len(squad),comparison=matches,fences=values))
    padding={FENCE:fence['values']}
    for name, in db.execute("SELECT name FROM owner WHERE s=? AND kind='SquadFenceBase' ORDER BY name",(s,)):
        padding[name]={k:trim(v) for k,v in fields(name).items()}
    # Verify raw Float values from the cache itself. Preserve locations for independent replay.
    with cache.open('rb') as stream:
        for cols in padding.values():
            for row in cols.values():
                stream.seek(row['valueAt'])
                need(row['type']=='Float' and struct.unpack('<f',stream.read(4))[0]==row['value'],'Stored padding changed')
        for f,v in profile.items():
            if f.endswith('Fence'):
                stream.seek(v['valueAt'])
                need(str(struct.unpack('<Q',stream.read(8))[0] & ((1<<40)-1))==v['value']==fence['key'],'Fence ID changed')
    declarations=[dict(x) for x in sc.execute("""SELECT id,owner,name,signature,native,at FROM symbol
        WHERE cat=? AND kind='function' AND (owner='SquadFenceBase_Record'
        OR (owner='SquadBase_Record' AND name LIKE '%Fence%') OR name='GetSquadFenceBaseRecord') ORDER BY id""",(cat,))]
    n.update(squads=len(members),squadUses=totals[fence['key']],classUses=fence['callers']['RTDB.SquadBase'],
             otherUses=sum(totals.values())-totals[fence['key']],declarations=len(declarations))
    need(n['squadUses']+n['classUses']==fence['uses']==12 and fence['callers']=={
        'Squads.DefaultSquad':4,'Squads.Squad_Player':4,'RTDB.SquadBase':4},'Wrong reference count')
    need(len(members)==(15 if ed=='base' else 25) and sum(totals.values())==4*len(members),'Squad list changed')
    matched={m['name']:m['comparison'] for m in members if fence['key'] in m['fences'].values()}
    need(set(matched)=={'Squads.DefaultSquad','Squads.Squad_Player'} and
         matched['Squads.DefaultSquad']['samePool']==len(profile)==9 and
         matched['Squads.Squad_Player']['differences']==['scriptHandler'],'Squad profile changed')
    expected={FENCE:0.,'Squads.DefensiveFence':1.,'Squads.OffensiveFence':3.}
    need(set(expected)==set(padding) and all(set(padding[k])=={'paddingInnerFence','paddingOuterFence'}
         and all(f['value']==v for f in padding[k].values()) for k,v in expected.items()),'Fence padding changed')
    need({p['name'] for p in fence['peers']}==set(expected)-{FENCE},'Fence comparison changed')
    need(n['matches']==960 and n['listedClasses']==20 and n['classPrefixes']==5 and n['inlineRows']==20,'Class counts changed')
    print(cat,ed,n,flush=True)
    return dict(counts=n,rows=rows,fence=dict(id=fence['key'],padding=padding,totals=totals,classes=declarations,
                requesters=fence['callers'],profile={k:trim(v) for k,v in profile.items()},members=members))


def build():
    meta=json.loads((DEST/'current.json').read_bytes())
    prior=json.loads((PLAN/'repair-records.json').read_bytes())
    need(prior['generation']==meta['generation'],'Previous record study changed')
    out=dict(generation=meta['generation'],catalogs={})
    with closing(open_readonly(DEST/'p4-records.sqlite')) as db,closing(open_readonly(DEST/'p4-scripts.sqlite')) as sc,\
         closing(open_readonly(DEST/'p4-dictionary.sqlite')) as names:
        labels={k:at for k,at in names.execute("SELECT name,at FROM label WHERE space=0 AND name GLOB 'RTDB.*'")}
        for cat,root in ROOTS.items():
            editions={}
            snapshot=meta['catalogs'][cat]['snapshot']
            old=prior['catalogs'][cat]
            need(old['snapshot']==snapshot,'Record snapshot changed')
            for s,ed,file,sha in db.execute('SELECT s,edition,file,sha FROM source WHERE cat=? ORDER BY s',(cat,)):
                data=old['editions'][ed]
                need(data['sha']==sha and file in ('tweakdb.bin','tweakdb_ep1.bin'),'Cache changed')
                editions[ed]=inspect(cat,ed,s,root/'r6/cache'/file,db,sc,labels,data['absent'])
                editions[ed]['sha']=sha
            base,ep=editions['base'],editions['ep1']
            stats=ep['counts']
            need({r['key'] for r in base['rows']}=={r['key'] for r in ep['rows']},'Record set changed')
            need(all(v['counts']['withFlats']==v['counts']['ids']==24 for v in editions.values()),'Unexpected absent group')
            out['catalogs'][cat]=dict(snapshot=snapshot,editions=editions,counts=stats,
                summary='All 24 IDs without a record row in either edition have stored fields. Five use a class name under RTDB. The remaining 19 use other prefixes.',
                findings=[dict(title='Class names',detail=f"All {stats['matches']:,} RTDB names in the pinned WolvenKit record dictionary correspond to compiled record classes. Of these, {stats['inlineRows']} are listed inline records per edition. The other 940 IDs have no record row."),
                  dict(title='Squad fence',detail='Each cache has eight requests from two listed squads and four from RTDB.SquadBase. Both padding fields are 0.0. The defensive and offensive records differ equally.'),
                  dict(title='Default squad',detail='All nine fields of Squads.DefaultSquad use the same value entries as RTDB.SquadBase. Squads.Squad_Player changes the script handler. No authored parent or native fallback is assumed.')],
                examples=[dict(id=ep['fence']['id'],title=FENCE,detail='The two Float fields have their own byte positions. Their values are stored even though the record table has no matching row.')])
    return out


if __name__=='__main__':
    result=build()
    if '--check' in sys.argv:
        need(json.loads(TARGET.read_bytes())==result,'Record comparison changed')
    else:
        TARGET.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')
