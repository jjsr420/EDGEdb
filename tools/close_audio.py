"""Correlate line IDs with actual stock voiceover resources and exact English clip names."""
from collections import Counter,defaultdict
from contextlib import closing
from pathlib import Path
from itertools import zip_longest
import json,re,sqlite3,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import current,HOME,open_readonly
from edgedb.structures import Objects
from tools.close_dialogue import ROOTS,DEST,filled

DB=DEST/'close-audio.sqlite'
PLAN=ROOT/'planning/close-audio.json'
FIELD=re.compile(r'entries\[(\d+)\]\.(stringId|maleResPath|femaleResPath)')
SCHEMA="""
DROP TABLE IF EXISTS audio;
DROP TABLE IF EXISTS variants;
CREATE TABLE audio(cat TEXT,ruid TEXT,src TEXT,sid INT,ordinal INT,entry INT,byte INT,mode TEXT,
                f TEXT,fb INT,fp TEXT,m TEXT,mb INT,mp TEXT,
                PRIMARY KEY(cat,sid,ordinal,entry)) WITHOUT ROWID;
CREATE INDEX snd ON audio(cat,ruid);
CREATE TABLE variants(cat TEXT,k TEXT,src TEXT,sid INT,ordinal INT,line INT,ruid TEXT,
                actor INT,slot INT,label TEXT,english INT,direct INT,revised INT,other INT,sound TEXT,
                PRIMARY KEY(cat,sid,ordinal,line)) WITHOUT ROWID;
CREATE INDEX dep ON variants(cat,k);
CREATE INDEX pickup ON variants(cat,ruid);
"""


def audio_shape(pairs):
    if not pairs:
        return 'no primary map'
    if len(pairs)>1:
        return 'multiple pairs'
    a,b=next(iter(pairs))
    if not a or not b:
        return 'partial'
    return 'shared' if a==b else 'separate'


def maps(cat,stock,folder,idx,out,n):
    primary=defaultdict(set)
    secondary=set()
    labels={}
    groups={}
    sql="""SELECT DISTINCT p.k,n.name,i.sid,i.ordinal,i.sha FROM names n JOIN providers p USING(k)
           JOIN inspections i USING(sid,ordinal) WHERE n.name LIKE '%\\voiceovermap%.json' ORDER BY i.sid,i.ordinal"""
    for src,path,sid,j,sha in stock.execute(sql):
        obj=Objects(folder,idx,dict(sha=sha))
        if len(obj.objects)!=2 or obj.objects[1][0]!='locVoiceoverMap':
            raise ValueError(path)
        targets={pos:(k,json.loads(guard)[0],present) for pos,k,guard,present in stock.execute(
             """SELECT pos,dst,guard,EXISTS(SELECT 1 FROM providers WHERE k=dst)
                FROM edges WHERE src=? AND sid=? AND ordinal=? AND label='h'""",(src,sid,j))}
        rows=defaultdict(dict)
        count=0
        for f,t,at,size,kind,v,slot in obj.fields(1):
            if f=='entries':
                count=int(v)
            match=FIELD.fullmatch(f)
            if match:
                rows[int(match[1])][match[2]]=(v,at,slot)
        if set(rows)!=set(range(count)):
            raise ValueError(path)
        mode=path.split('\\')[-1][:-5].removeprefix('voiceovermap').strip('_')
        mode='primary' if mode in ('','1') else mode
        groups[src]=dict(path=path,mode=mode,entries=count,sid=sid,ordinal=j)
        for i,values in rows.items():
            uid,at,_=values.get('stringId',(None,None,None))
            n['noStringId']+=uid is None
            args=[]
            keys=[]
            for tag in ('femaleResPath','maleResPath'):
                _,offset,slot=values.get(tag,(None,None,None))
                k,name,present=targets.get(slot,(None,None,False))
                n['fields']+=offset is not None
                n['supplied']+=bool(present)
                if present:
                    labels[k]=name
                args.extend([k,offset,name])
                keys.append(k if present else None)
            out.execute('INSERT INTO audio VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (cat,uid,src,sid,j,i,at,mode,*args))
            if not uid or uid=='0':
                continue
            if mode=='primary' and any(keys):
                primary[uid].add(tuple(keys))
            elif any(keys):
                secondary.add(uid)
        n['maps']+=1
        n['entries']+=count
    n.update(primaryIds=len(primary),otherMapIds=len(secondary),audioIds=len(labels))
    return primary,secondary,groups,labels


def analyze(cat,stock,folder,idx,out,source,dialogue,pin):
    n=Counter()
    if source.execute('SELECT snapshot FROM pin WHERE cat=?',(cat,)).fetchone()[0]!=pin or dialogue.execute(
        'SELECT snapshot FROM metadata WHERE cat=?',(cat,)).fetchone()[0]!=pin:
        raise ValueError('source pins differ')
    primary,secondary,groups,labels=maps(cat,stock,folder,idx,out,n)
    text=defaultdict(set)
    for path,blob in source.execute("""SELECT path,data FROM owner JOIN content USING(sha)
            WHERE owner.cat=? AND owner.mode='subtitle' AND path LIKE '%\\en-us\\%'""",(cat,)):
        for chunk,entry,uid,at,mask in filled(blob):
            text[uid].add(mask)
    if any(len(v)!=1 for v in text.values()):
        raise ValueError('conflicting English variant flags')
    hits=defaultdict(lambda:defaultdict(int))
    for sid,j,i,uid,gender,mode,name in dialogue.execute(
         'SELECT sid,ordinal,line,ruid,gender,match,name FROM clip WHERE cat=?',(cat,)):
        if name.lower()!=gender+'_'+format(int(uid),'016x'):
            raise ValueError('clip ID drift '+name)
        hits[sid,j,i][mode]|=1 if gender=='f' else 2
    voices={}
    for sid,j,actor,slot,v,k,label in dialogue.execute(
             'SELECT sid,ordinal,actor,slot,voice,k,label FROM voice WHERE cat=? AND lines>0',(cat,)):
        if (sid,j,actor,slot,v) in voices:
            raise ValueError('repeated actor binding')
        voices[sid,j,actor,slot,v]=(k,label)
    examples={}
    distribution=Counter()
    requests=0
    rows=dialogue.execute("""SELECT src,sid,ordinal,line,ruid,speaker,slot,voice,male,female
                        FROM lines WHERE cat=? AND speaker IS NOT NULL AND slot IS NOT NULL AND voice IS NOT NULL
                        ORDER BY sid,ordinal,line""",(cat,))
    for src,sid,j,i,uid,actor,slot,v,male,female in rows:
        binding=voices.get((sid,j,int(actor),int(slot),v))
        if not binding:
            n['outsideMissing']+=1
            continue
        k,label=binding
        if male.lower()!='m_'+format(int(uid),'016x') or female.lower()!='f_'+format(int(uid),'016x'):
            raise ValueError('unexpected line name')
        requests+=2
        status=hits.get((sid,j,i),{})
        direct,rev,other=(status.get(s,0) for s in ('direct','revised','other'))
        known=direct|rev|other
        pairs=primary.get(uid,set())
        state=audio_shape(pairs)
        mask=next(iter(text.get(uid,())),0)
        n['lines']+=1
        n['primary']+=bool(pairs)
        n['secondaryOnly']+=not pairs and uid in secondary
        n['noMappedAudio']+=not pairs and uid not in secondary
        n['shared']+=state=='shared'
        n['separate']+=state=='separate'
        n['english']+=mask>0
        n['both']+=known==3
        n['one']+=known in (1,2)
        n['neither']+=known==0
        n['paired']+=bool(known and not known==3 and state=='shared')
        n['noClipsWithAudio']+=bool(not known and pairs)
        n['playerNoClipsWithAudio']+=bool(not known and pairs and label=='Player')
        n['audioWithoutText']+=bool(pairs and not mask)
        n['direct']+=bool(direct)
        n['revisedOnly']+=bool(rev and not direct)
        n['elsewhereOnly']+=bool(other and not (direct|rev))
        distribution[state,mask,direct,rev,other]+=1
        if state in ('shared','separate') and (state,known) not in examples:
            a,b=next(iter(pairs))
            examples[state,known]=dict(id=k,title=f'{state.capitalize()} audio · {known.bit_count()} clip names',
                detail=f"String {uid} in {src} maps to {labels[a]}"+(f" and {labels[b]}." if a!=b else ' for both fields.'))
        out.execute('INSERT INTO variants VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (cat,k,src,sid,j,i,uid,actor,slot,label,mask,direct,rev,other,state))
    stats=json.loads(dialogue.execute('SELECT counts FROM metadata WHERE cat=?',(cat,)).fetchone()[0])['counts']
    if requests!=stats['requested'] or n['neither']*2+n['one']!=stats['missing']:
        raise ValueError('variant partition')
    print(cat,n,flush=True)
    return dict(snapshot=pin,counts=n,maps=groups,examples=list(examples.values()),
        distribution=[dict(audio=key[0],text=key[1],direct=key[2],revised=key[3],other=key[4],lines=count)
                      for key,count in sorted(distribution.items())],
        summary=f"{n['primary']:,} of {n['lines']:,} spoken line uses in the missing lip-sync set have supplied audio in the primary voice maps. Both fields point to one file in {n['shared']:,} uses.",
        findings=[dict(title='Two names per line',detail=f"{n['both']:,} lines have both clip names somewhere in stock, {n['one']:,} have one and {n['neither']:,} have neither. {n['paired']:,} single-name cases also share one audio file between the two fields."),
          dict(title='Speech without a named clip',detail=f"{n['noClipsWithAudio']:,} lines without either animation name still have primary audio. {n['playerNoClipsWithAudio']:,} involve a player actor."),
          dict(title='Physical evidence',detail=f"{n['supplied']:,} of {n['fields']:,} resource fields resolve across {n['maps']} maps. Helmet, holocall and rewound maps are checked separately.")])


def run(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    folder=DEST/pub['generation']
    tmp=DB.with_suffix('.building')
    report=dict(generation=pub['generation'],catalogs={})
    with closing(sqlite3.connect(':memory:' if check else tmp)) as db,closing(open_readonly(folder/'index.sqlite')) as idx,\
         closing(open_readonly(DEST/'close-lines.sqlite')) as source,closing(open_readonly(DEST/'close-dialogue.sqlite')) as dialogue:
        db.executescript(SCHEMA)
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat))) as stock,db:
                report['catalogs'][cat]=analyze(cat,stock,folder,idx,db,source,dialogue,pub['catalogs'][cat]['snapshot'])
        if check:
            with closing(open_readonly(DB)) as old:
                for table in ('variants','audio'):
                    sql='SELECT * FROM '+table+' ORDER BY cat,sid,ordinal,'+('line' if table=='variants' else 'entry')
                    if any(b is None or a!=tuple(b) for a,b in zip_longest(db.execute(sql),old.execute(sql))):
                        raise ValueError('audio row drift')
            if report!=json.loads(PLAN.read_bytes()):
                raise ValueError('audio report drift')
    if not check:
        tmp.replace(DB)
        PLAN.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    run('--check' in sys.argv)
