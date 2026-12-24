"""Test other available clip providers against physical sound names and exact scene folders."""
from collections import Counter,defaultdict
from contextlib import closing
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import open_readonly
from tools.close_audio import DEST,ROOTS,HOME,current,DB
REPORT=ROOT/'planning/close-voice.json'


def paired(clip,sound):
    """Require a whole voice prefix separated from the following filename tokens."""
    stem=clip.split('\\')[-1].removesuffix('.anims')
    return bool(stem) and sound.split('\\')[-1].startswith(stem+'_')


def inspect(cat,stock,audio,dialogue,mapping,pin):
    stats=Counter()
    missing=set()
    paths={}
    for k,src,sid,n,slot,actor,voice,label,owner,path,role,present in mapping.execute(
            """SELECT k,src,sid,ordinal,slot,actor,voice,label,owner,path,role,present
               FROM actor WHERE cat=? ORDER BY sid,ordinal,slot,actor""",(cat,)):
        key=sid,n,slot,actor
        if key in paths:
            raise ValueError('ambiguous binding')
        paths[key]=dict(key=k,src=src,sid=sid,ordinal=n,slot=slot,actor=actor,voice=voice,label=label,
                        owner=owner,declared=path,present=present)
        if role=='scene' and not present:
            missing.add(key)
    byKey=Counter()
    for k,sid,n,slot,actor,lines,direct,rev,other in dialogue.execute(
            'SELECT k,sid,ordinal,slot,actor,lines,direct,revised,other FROM voice WHERE cat=?',(cat,)):
        key=sid,n,slot,actor
        paths[key].update(lines=lines,direct=direct,revised=rev,other=other)
        byKey[k]+=lines
        if paths[key]['present'] and not lines:
            stats['mappedSilent']+=1
    stats['noExplicitLines']=sum(not x for x in byKey.values())
    labels={}
    proofs=defaultdict(list)
    audio_by_id=defaultdict(list)
    for uid,f,m,fp,mp,sid,n,i,fb,mb in audio.execute(
            "SELECT ruid,f,m,fp,mp,sid,ordinal,entry,fb,mb FROM audio WHERE cat=? AND mode='primary' ORDER BY sid,ordinal,entry",(cat,)):
        if uid:
            audio_by_id[uid].append(((f,fp,fb),(m,mp,mb),sid,n,i))
    confirmed=set(tuple(x) for x in dialogue.execute(
        "SELECT sid,ordinal,line,gender FROM clip WHERE cat=? AND match IN ('direct','revised')",(cat,)))
    others=set()
    matching=set()
    same=set()
    supported=set()
    heads=defaultdict(set)
    for sid,n,slot,actor,i,uid,g,name,peer,aid,num,chunk,at in dialogue.execute(
            """SELECT sid,ordinal,slot,actor,line,ruid,gender,name,target,archive,rowNum,chunk,byte
               FROM clip WHERE cat=? AND match='other' ORDER BY rowid""",(cat,)):
        request=sid,n,i,g
        if request in confirmed:
            continue
        others.add(request)
        key=sid,n,slot,actor
        row=paths[key]
        if peer not in labels:
            labels[peer]=[r[0] for r in stock.execute("SELECT DISTINCT name FROM names WHERE k=? ORDER BY name",(peer,))]
        for path in labels[peer]:
            directory=path.rsplit('\\',1)[0]
            if not row['owner'] or directory!='base\\localization\\en-us\\lipsync\\'+row['owner'].removesuffix('.scene'):
                continue
            same.add(request)
            for f,m,source,ordinal,entry in audio_by_id[uid]:
                sound,wem,offset=f if g=='f' else m
                if not wem or not sound or not paired(path,wem):
                    continue
                if not stock.execute("SELECT 1 FROM providers WHERE k=? LIMIT 1",(sound,)).fetchone():
                    continue
                matching.add(request)
                supported.add(row['key'])
                heads[key,peer].add(i)
                proofs[key].append(dict(line=i,ruid=uid,gender=g,clip=name,target=peer,animation=path,
                     sid=aid,ordinal=num,chunk=chunk,at=at,audio=sound,filename=wem,
                     mapArchive=source,mapOrdinal=ordinal,entry=entry,referenceAt=offset))
    checks=json.loads((ROOT/'planning/close-dialogue.json').read_bytes())['catalogs'][cat]
    if len(others)!=checks['counts']['other'] or checks['snapshot']!=pin:
        raise ValueError('dialogue count mismatch')
    cases=[]
    for key in sorted(missing|set(proofs)):
        row=paths[key]
        common=sorted({proof['target'] for proof in proofs[key] if row['lines'] and len(heads[key,proof['target']])==row['lines']})
        if common:
            stats['allLines']+=1
        if key in missing and proofs[key]:
            stats['missingMapWithMatch']+=1
        cases.append(dict(**row,missingMap=key in missing,allLines=common,proofs=proofs[key]))
    stats.update(other=len(others),sameFolder=len(same),audioAndFolder=len(matching),supportedIds=len(supported),
                 missingMapActors=len(missing),missingMapIds=len({paths[key]['key'] for key in missing}))
    exceptions=[case for case in cases if case['missingMap']]
    empty=sum(not case['lines'] for case in exceptions)
    unpaired=sum(case['lines'] for case in exceptions if not case['proofs'])
    examples=[]
    for case in cases:
        if case['missingMap'] or case['allLines']:
            reason='No explicit dialogue line.' if not case['lines'] else f"{case['lines']} lines, no corroborated alternate clip."
            if case['proofs']:
                reason=f"{case['lines']} stored lines. Example sound {case['proofs'][0]['filename']} and animation {case['proofs'][0]['animation']}."
            examples.append(dict(id=case['key'],title=case['label'] or case['owner'],detail=reason))
    return dict(snapshot=pin,counts=stats,examples=examples[:15],cases=cases,
       summary=f"{len(matching):,} clip requests outside the direct and revised actor maps have a same-scene animation and a matching voice prefix in a supplied audio file.",
       findings=[dict(title='Other providers',detail=f"{len(others):,} requests have at least one matching clip only outside the direct and revised actor maps. {len(same):,} have a match under the exact English scene directory."),
                 dict(title='Missing voice-map targets',detail=f"{stats['missingMapIds']} unavailable English map targets affect {len(missing)} actors. The search found alternate clips for {stats['missingMapWithMatch']} of them. The scene lists no lines for {empty} of them. The remaining actors account for {unpaired} lines."),
                 dict(title='No assigned line',detail=f"{stats['noExplicitLines']:,} missing lip-sync IDs have no line bound through an explicit unique speaker. They may still be used in other contexts.")])


def run(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    result=dict(generation=pub['generation'],catalogs={})
    with closing(open_readonly(DB)) as au,closing(open_readonly(DEST/'close-dialogue.sqlite')) as d,\
         closing(open_readonly(DEST/'repair-lipsync.sqlite')) as li:
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat))) as stock:
                row=inspect(cat,stock,au,d,li,pub['catalogs'][cat]['snapshot'])
                result['catalogs'][cat]=row
                print(cat,row['counts'])
    if check:
        if result!=json.loads(REPORT.read_bytes()):
            raise ValueError('voice report drift')
    else:
        REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    run('--check' in sys.argv)
