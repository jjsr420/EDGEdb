"""Inspect scene dialogue IDs, all installed subtitles and actual lip-sync clip names."""
from collections import Counter,defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys
import zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import ROOTS,DEST
from edgedb.storage import HOME,current,open_readonly
from edgedb.structures import Objects
DB=DEST/'close-dialogue.sqlite'
INPUT=DEST/'close-lines.sqlite'
REPORT=ROOT/'planning/close-dialogue.json'
LINE=re.compile(r'screenplayStore\.lines\[(\d+)\]\.(locstringId\.ruid|speaker\.id|maleLipsyncAnimationName|femaleLipsyncAnimationName|itemId\.id)')
ROLE=re.compile(r'(actors|playerActors)\[(\d+)\]\.(actorId\.id|voicetagId\.id|lipsyncAnimSet\.id|actorName)')
TEXT=re.compile(r'entries\[(\d+)\]\.(stringId|femaleVariant|maleVariant)')


def scene(obj):
    lines=defaultdict(dict)
    roles=defaultdict(dict)
    for f,t,at,n,m,v,ix in obj.fields(0):
        if f.startswith('screenplayStore.lines[') and (hit:=LINE.fullmatch(f)):
            lines[int(hit[1])][hit[2]]=(v,at)
        elif (f.startswith('actors[') or f.startswith('playerActors[')) and (hit:=ROLE.fullmatch(f)):
            roles[hit[1],int(hit[2])][hit[3]]=(v,at)
    speakers=defaultdict(list)
    for (kind,slot),fields in roles.items():
        def val(k,fields=fields):
            return fields.get(k,(None,))[0]
        speakers[val('actorId.id')].append((kind,slot,val('actorName'),val('voicetagId.id'),val('lipsyncAnimSet.id')))
    for order,fields in lines.items():
        def val(k,fields=fields):
            return fields.get(k,(None,None))[0]
        speaker=val('speaker.id')
        key,at=fields.get('locstringId.ruid',(None,None))
        # Only trust explicit actor and speaker IDs for the line-level join.
        candidates=speakers.get(speaker,[]) if speaker is not None else []
        yield (order,key,at,speaker,val('maleLipsyncAnimationName'),val('femaleLipsyncAnimationName'),
               val('itemId.id'),candidates)


def subtitles(obj):
    for i,chunk in enumerate(obj.objects):
        if chunk[0]!='localizationPersistenceSubtitleEntries':
            continue
        entries=defaultdict(dict)
        for f,t,at,n,m,v,ix in obj.fields(i):
            if hit:=TEXT.fullmatch(f):
                entries[int(hit[1])][hit[2]]=(v,at)
        for order,fields in entries.items():
            ident,at=fields.get('stringId',(None,None))
            mask=(1 if fields.get('femaleVariant',(None,))[0] else 0)|(2 if fields.get('maleVariant',(None,))[0] else 0)
            yield i,order,ident,at,mask


def scan():
    pub=json.loads((DEST/'current.json').read_bytes())
    folder=DEST/pub['generation']
    with closing(sqlite3.connect(INPUT)) as out,closing(open_readonly(folder/'index.sqlite')) as idx:
        out.executescript("""
        CREATE TABLE IF NOT EXISTS content(sha TEXT PRIMARY KEY,mode TEXT,root TEXT,items INTEGER,data BLOB) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS owner(cat TEXT,k TEXT,path TEXT,sid INT,ordinal INT,sha TEXT,mode TEXT,
                        PRIMARY KEY(cat,sid,ordinal)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS pin(cat TEXT PRIMARY KEY,snapshot TEXT);
        """)
        cache={sha for sha, in out.execute('SELECT sha FROM content')}
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat))) as stock,out:
                out.execute('DELETE FROM owner WHERE cat=?',(cat,))
                out.execute('DELETE FROM pin WHERE cat=?',(cat,))
                out.commit()
                owners=[]
                names=json.loads((ROOT/'planning/repair-names.json').read_bytes())['catalogs'][cat]['recovered']
                targets={k:n for k,n in stock.execute(r"""SELECT k,name FROM names WHERE k LIKE 'depot:%' AND
                  (name LIKE '%.scene' OR name LIKE '%\subtitles\%.json')""")}
                targets.update({k:v['path'] for k,v in names.items() if v['path'].endswith('.scene')})
                for k,path in sorted(targets.items()):
                    mode='scene' if path.endswith('.scene') else 'subtitle'
                    for sid,n,sha in stock.execute('SELECT sid,ordinal,sha FROM inspections WHERE k=? AND sha IS NOT NULL',(k,)):
                        owners.append((cat,k,path,sid,n,sha,mode))
                        if sha in cache:
                            continue
                        obj=Objects(folder,idx,dict(sha=sha))
                        rows=list(scene(obj) if mode=='scene' else subtitles(obj))
                        root=','.join(x[0] for x in obj.objects[:2])
                        blob=zlib.compress(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode(),1)
                        out.execute('INSERT INTO content VALUES(?,?,?,?,?)',(sha,mode,root,len(rows),blob))
                        cache.add(sha)
                        if len(cache)%4000==0:
                            out.commit()
                            print(cat,len(cache),root,len(rows),flush=True)
                out.executemany('INSERT INTO owner VALUES(?,?,?,?,?,?,?)',owners)
                out.execute('INSERT INTO pin VALUES(?,?)',(cat,pub['catalogs'][cat]['snapshot']))
                print(cat,len(owners),flush=True)
        print(out.execute('SELECT mode,count(*),sum(items) FROM content GROUP BY 1').fetchall())


if __name__=='__main__' and '--collect' in sys.argv:
    scan()


DDL="""
CREATE TABLE lines(cat TEXT,src TEXT,path TEXT,sid INT,ordinal INT,line INT,ruid TEXT,byte INT,
 speaker TEXT,voice TEXT,slot INT,item TEXT,male TEXT,female TEXT,locales INT,PRIMARY KEY(cat,sid,ordinal,line)) WITHOUT ROWID;
CREATE TABLE subtitle(cat TEXT,k TEXT,path TEXT,locale TEXT,stems INT,scene TEXT,dialogue INT,located INT,elsewhere INT,
 PRIMARY KEY(cat,k)) WITHOUT ROWID;
CREATE TABLE companion(cat TEXT,k TEXT,src TEXT,sid INT,ordinal INT,line INT,ruid TEXT,target TEXT,
 archive INT,rowNum INT,chunk INT,entry INT,byte INT,variants INT);
CREATE TABLE voice(cat TEXT,k TEXT,src TEXT,sid INT,ordinal INT,slot INT,actor INT,voice TEXT,label TEXT,
 lines INT,requested INT,direct INT,revised INT,other INT,examples TEXT);
CREATE TABLE clip(cat TEXT,k TEXT,src TEXT,sid INT,ordinal INT,slot INT,actor INT,voice TEXT,line INT,
 ruid TEXT,name TEXT,gender TEXT,match TEXT,target TEXT,archive INT,rowNum INT,chunk INT,byte INT);
CREATE TABLE metadata(cat TEXT PRIMARY KEY,snapshot TEXT,counts TEXT);
"""


def filled(blob):
    return json.loads(zlib.decompress(blob))


def extract(cat,source,li,versions,refs,anim,out):
    counts=Counter()
    sets=anim['catalogs'][cat]['sets']
    candidates=defaultdict(list)
    for key,rows in sets.items():
        for owner in rows:
            for name,obj,at,*_ in anim['shapes'][owner['sha']][0]:
                if name and re.fullmatch('[mf]_[0-9a-fA-F]{8,16}',name):
                    candidates[name].append((key,owner['sid'],owner['ordinal'],obj,at))
    counts['clipNames']=len(candidates)
    locale_bits={}
    text=defaultdict(int)
    sources=defaultdict(list)
    missing=defaultdict(list)
    for k,path in refs.execute("""SELECT k,path FROM gap WHERE cat=? AND ext='json'
        AND k IN (SELECT k FROM slot WHERE cat=? AND bindings LIKE '%subtitleFile%')""",(cat,cat)):
        root,_,lang,*rest=path.split('\\')
        stem=rest[-1][:-5]
        missing[stem].append((k,path,lang))
    sql="""SELECT k,path,sid,ordinal,data FROM owner JOIN content USING(sha)
           WHERE owner.cat=? AND owner.mode=? ORDER BY sid,ordinal"""
    scenes=[]
    stems=defaultdict(list)
    wanted=set()
    for k,path,sid,n,blob in source.execute(sql,(cat,'scene')):
        scenes.append((k,path,sid,n,blob))
        counts['sceneFiles']+=1
        stem=path.split('\\')[-1][:-6]
        if stem in missing and '\\versions\\' not in path:
            lines=filled(blob)
            stems[stem].append((k,sid,n,lines))
            wanted.update(x[1] for x in lines if x[1])
    print(cat,'targets',len(wanted),len(stems),flush=True)
    for k,path,sid,n,blob in source.execute(sql,(cat,'subtitle')):
        lang=path.split('\\')[2]
        bit=locale_bits.setdefault(lang,1<<len(locale_bits))
        counts['subtitleFiles']+=1
        for chunk,order,ident,at,mask in filled(blob):
            counts['textEntries']+=1
            if ident and ident!='0' and mask:
                text[ident]|=bit
                if ident in wanted:
                    sources[ident,lang].append((k,sid,n,chunk,order,at,mask))
    counts.update(locales=len(locale_bits),subtitleKeys=len(text))
    for stem,gaps in missing.items():
        for k,path,lang in gaps:
            choices=stems[stem]
            counts['subtitleIds']+=1
            counts['uniqueScene']+=len(choices)==1
            counts['severalScenes']+=len(choices)>1
            if len(choices)!=1:
                out.execute('INSERT INTO subtitle VALUES(?,?,?,?,?,?,?,?,?)',(cat,k,path,lang,len(choices),None,0,0,0))
                continue
            src,sid,n,lines=choices[0]
            active=[row for row in lines if row[1] and row[1]!='0']
            covered=set()
            other=set()
            for i,uid,*_ in active:
                for target,arc,num,chunk,index,at,mask in sources.get((uid,lang),[]):
                    covered.add(i)
                    other.add(target)
                    out.execute("INSERT INTO companion VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (cat,k,src,sid,n,i,uid,target,arc,num,chunk,index,at,mask))
            out.execute('INSERT INTO subtitle VALUES(?,?,?,?,?,?,?,?,?)',
                         (cat,k,path,lang,1,src,len(active),len(covered),len(other)))
            if not active:
                counts['noStoredLine']+=1
            elif len(covered)==len(active):
                counts['allLines']+=1
            elif covered:
                counts['someLines']+=1
            else:
                counts['noLinesFound']+=1
            counts['subtitleRows']+=len(active)
            counts['subtitleRowHits']+=len(covered)
    voice=defaultdict(list)
    for row in li.execute("SELECT k,src,sid,ordinal,slot,actor,voice,label,provider,present FROM actor WHERE cat=? ORDER BY rowid",(cat,)):
        voice[row[2],row[3]].append(tuple(row))
    revised=defaultdict(set)
    for k,sid,n,slot,actor,v,target in versions.execute("SELECT k,sid,ordinal,slot,actor,voice,provider FROM comparison WHERE cat=? AND confirmed=1",(cat,)):
        revised[k,sid,n,slot,actor,v].add(target)
    hits=defaultdict(set)
    for k,path,sid,n,blob in scenes:
        lines=filled(blob)
        actors=defaultdict(list)
        for i,uid,at,speaker,male,female,item,branches in lines:
            counts['dialogueLines']+=1
            bits=text.get(uid,0)
            counts['withText']+=bool(bits)
            counts['allLanguages']+=bits.bit_count()==len(locale_bits)
            v=slot=None
            if len(branches)==1:
                _,_,_,v,slot=branches[0]
                if v and slot is not None and speaker is not None:
                    actors[int(slot),int(speaker),v].append((i,uid,male,female))
                    counts['assignedLines']+=1
            out.execute('INSERT INTO lines VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(cat,k,path,sid,n,i,uid,at,speaker,v,slot,item,male,female,bits))
        for key,src,vsid,vn,slot,actor,v,label,target,present in voice.get((sid,n),[]):
            if src!=k:
                raise ValueError('different scene on the selected physical row')
            own=actors.get((slot,actor,v),[])
            counts['actorRows']+=1
            counts['playerRows']+=label=='Player'
            counts['activeRows']+=bool(own)
            alternatives=revised.get((key,vsid,vn,slot,actor,v),set())
            totals=Counter()
            samples=[]
            for i,uid,male,female in own:
                for name,sex in ((male,'m'),(female,'f')):
                    if not name or name=='None':
                        continue
                    totals['requested']+=1
                    modes=set()
                    for peer,archive,num,obj,byte in candidates.get(name,[]):
                        status='direct' if present and peer==target else 'revised' if peer in alternatives else 'other'
                        out.execute('INSERT INTO clip VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                    (cat,key,k,vsid,vn,slot,actor,v,i,uid,name,sex,status,peer,archive,num,obj,byte))
                        if len(samples)<3:
                            samples.append([i,uid,name,status,peer,obj,byte])
                        modes.add(status)
                    status=next((x for x in ('direct','revised','other') if x in modes),'missing')
                    totals[status]+=1
                    hits[status].add(key)
            counts.update(totals)
            out.execute("INSERT INTO voice VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (cat,key,k,vsid,vn,slot,actor,v,label,len(own),totals['requested'],totals['direct'],totals['revised'],totals['other'],json.dumps(samples)))
    counts['directIds']=len(hits['direct'])
    counts['comparisonIds']=len(hits['revised'])
    counts['elsewhereIds']=len(hits['other']-hits['direct']-hits['revised'])
    if sum(counts[s] for s in ('direct','revised','other','missing'))!=counts['requested']:
        raise ValueError('voice coverage mismatch')
    return dict(counts=counts,locales=locale_bits)


def build():
    pub=json.loads((DEST/'current.json').read_bytes())
    anim=json.loads(zlib.decompress((DEST/'animation-sets.zlib').read_bytes()))
    tmp=DB.with_suffix('.building')
    with closing(sqlite3.connect(tmp)) as out,closing(open_readonly(INPUT)) as source,closing(open_readonly(DEST/'repair-lipsync.sqlite')) as li,closing(open_readonly(DEST/'repair-versions.sqlite')) as vs,closing(open_readonly(DEST/'repair-refs.sqlite')) as refs:
        out.executescript(''.join('DROP TABLE IF EXISTS '+t+';' for t in ['lines','subtitle','companion','voice','clip','metadata'])+DDL)
        for cat in ROOTS:
            pin=source.execute('SELECT snapshot FROM pin WHERE cat=?',(cat,)).fetchone()
            if not pin or pin[0]!=pub['catalogs'][cat]['snapshot'] or anim['generation']!=pub['generation']:
                raise ValueError('Incomplete dialogue extraction')
            with out:
                row=extract(cat,source,li,vs,refs,anim,out)
                print(cat,row['counts'],flush=True)
                out.execute('INSERT INTO metadata VALUES(?,?,?)',(cat,pin[0],json.dumps(row)))
        out.executescript("""CREATE INDEX line_id ON lines(cat,ruid);
           CREATE INDEX actors ON voice(cat,k);
           CREATE INDEX samples ON clip(cat,k);
           CREATE INDEX clips ON clip(cat,name);
           CREATE INDEX alternate ON companion(cat,k);""")
    tmp.replace(DB)


if __name__=='__main__' and '--build' in sys.argv:
    build()


def summarize(cat,db,li,check):
    pin,raw=db.execute('SELECT snapshot,counts FROM metadata WHERE cat=?',(cat,)).fetchone()
    result=json.loads(raw)
    n=result['counts']
    if check:
        counters=db.execute("""SELECT count(*),sum(requested),sum(direct),sum(revised),sum(other) FROM voice WHERE cat=?""",(cat,)).fetchone()
        if tuple(counters)!=tuple(n[k] for k in ('actorRows','requested','direct','revised','other')):
            raise ValueError('clip count drift')
        if db.execute("SELECT count(*) FROM lines WHERE cat=?",(cat,)).fetchone()[0]!=n['dialogueLines']:
            raise ValueError('dialogue drift')
        if db.execute("SELECT count(*) FROM subtitle WHERE cat=?",(cat,)).fetchone()[0]!=n['subtitleIds']:
            raise ValueError('subtitle drift')
        if li.execute("SELECT count(*) FROM actor WHERE cat=?",(cat,)).fetchone()[0]!=n['actorRows']:
            raise ValueError('lip-sync references changed')
        if li.execute("""SELECT 1 FROM actor WHERE cat=? GROUP BY sid,ordinal,k,slot,actor,voice,provider
                       HAVING count(*)>1 LIMIT 1""",(cat,)).fetchone():
            raise ValueError('duplicate actor binding')
        if db.execute("SELECT count(*) FROM clip WHERE cat=? AND match='direct' AND target IS NULL",(cat,)).fetchone()[0]:
            raise ValueError('missing provider')
    samples=[]
    for k,path,src,total in db.execute("""SELECT k,path,scene,dialogue FROM subtitle WHERE cat=? AND dialogue=located AND located>0
                 AND locale='en-us' ORDER BY k LIMIT 3""",(cat,)):
        samples.append(dict(title=path.split('\\')[-1],id=k,detail=f"Scene {src} has {total} line IDs. All {total} have nonempty localized entries under other filenames."))
    for k,src,actor,name,target,chunk,byte in db.execute("""SELECT k,src,actor,name,target,chunk,byte FROM clip
                     WHERE cat=? AND match='direct' ORDER BY rowid LIMIT 2""",(cat,)):
        samples.append(dict(title=name,id=k,detail=f"Actor {actor} in {src}. The English map target {target} stores this clip in chunk {chunk}, byte {byte}."))
    return dict(snapshot=pin,counts=n,locales=result['locales'],examples=samples,
         summary=f"{n['sceneFiles']:,} scene files checked against {n['subtitleFiles']:,} subtitle files. {n['directIds']:,} missing lip-sync IDs have a mapped actor with a matching named clip.",
         findings=[dict(title='Exact clip names',detail=f"{n['direct']:,} actor and line uses match an actual English clip. {n['revised']:,} more match a clip in a revised scene. Both requested genders count. Identical voice map bindings count once per physical actor."),
                   dict(title='Subtitle strings',detail=f"{n['allLines']:,} missing locale files have all line IDs from the scene with the same filename stem supplied elsewhere. {n['noStoredLine']:,} matching scenes contain no stored line ID. {n['noLinesFound']:,} have no corresponding strings in that locale."),
                   dict(title='Speaker check',detail=f"{n['assignedLines']:,} of {n['dialogueLines']:,} lines have an explicit unique actor with a voice tag and lip-sync slot. Both player actors and ordinary actors are checked.")])
    

def publish(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    result=dict(generation=pub['generation'],catalogs={})
    with closing(open_readonly(DB)) as db,closing(open_readonly(DEST/'repair-lipsync.sqlite')) as li:
        for cat in ROOTS:
            item=summarize(cat,db,li,check)
            if item['snapshot']!=pub['catalogs'][cat]['snapshot']:
                raise ValueError('stale snapshot')
            result['catalogs'][cat]=item
    if check:
        if result!=json.loads(REPORT.read_bytes()):
            raise ValueError('stale dialogue report')
    else:
        REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__' and '--collect' not in sys.argv:
    if not any(flag in sys.argv for flag in ('--report','--check','--build')):
        scan()
        build()
    publish('--check' in sys.argv)
