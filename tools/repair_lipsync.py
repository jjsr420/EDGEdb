"""Join physical scene, SRRef, actor voice tag and the installed locale's lipmap."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from struct import unpack_from
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import ROOTS,DEST,verify_source,first_block
from edgedb.storage import HOME,current,open_readonly
from edgedb.names import depot_id
from edgedb.structures import Objects
from tools.repair_refs import DB as REFS

DB=DEST/'repair-lipsync.sqlite'
DDL="""
CREATE TABLE mapping(cat TEXT,language TEXT,scene TEXT,preview TEXT,entry INTEGER,voice TEXT,
    tagByte INTEGER,slot INTEGER,refByte INTEGER,provider TEXT,path TEXT,present INT);
CREATE INDEX regular ON mapping(cat,scene,voice);
CREATE INDEX preview ON mapping(cat,preview,voice);
CREATE TABLE actor(cat TEXT,src TEXT,sid INT,ordinal INT,owner TEXT,k TEXT,slot INT,slotByte INT,
    actor INT,voice TEXT,voiceByte INT,label TEXT,role TEXT,entry INT,provider TEXT,path TEXT,present INT);
CREATE INDEX origin ON actor(cat,k);
CREATE INDEX scene ON actor(cat,src);
CREATE TABLE recovered(cat TEXT,k TEXT,spelling TEXT,source TEXT,PRIMARY KEY(cat,k)) WITHOUT ROWID;
"""


def mappings(cat,stock,idx,folder,db):
    maps=defaultdict(list)
    sql="""SELECT DISTINCT p.*,i.sha,s.name archive,s.stamp,s.header,s.idx,s.total
           FROM providers p JOIN names n USING(k) JOIN inspections i USING(sid,ordinal)
           JOIN sources s ON s.id=p.sid WHERE n.name LIKE '%.lipmap'"""
    rows=stock.execute(sql).fetchall()
    if len(rows)!=1:
        raise ValueError('expected one installed voice mapping')
    for row in rows:
        path=ROOTS[cat]/'archive/pc'/row['archive']
        arc=verify_source(path,json.loads(row['stamp']),row)
        with path.open('rb') as f:
            data=first_block(f,arc,row)
        if sha256(data).hexdigest()!=row['sha']:
            raise ValueError('map mismatch')
        refs={n:(k,json.loads(guard)[0],exists) for n,k,guard,exists in stock.execute(
              """SELECT pos,dst,guard,EXISTS(SELECT 1 FROM providers WHERE k=dst)
              FROM edges WHERE src=? AND label='h' AND sid=? AND ordinal=?""",
              (row['k'],row['sid'],row['ordinal']))}
        paths={}
        tags={}
        slots={}
        for f,t,at,size,kind,val,slot in Objects(folder,idx,row).fields(0):
            if f=='languageCodeName':
                lang=val
            if f in ('scenePaths','scenePreviewPaths'):
                count,=unpack_from('<I',data,at)
                if size!=4+8*count:
                    raise ValueError('invalid lipmap array')
                paths[f]=unpack_from(f'<{count}Q',data,at+4)
            m=re.fullmatch(r'sceneEntries\[(\d+)\]\.(actorVoiceTags|animSets)\[(\d+)\]',f)
            if m:
                pair=(int(m[1]),int(m[3]))
                if m[2]=='actorVoiceTags':
                    tags[pair]=(val,at)
                else:
                    slots[pair]=(slot,at)
        if slots.keys()!=tags.keys() or len(paths['scenePaths'])!=len(paths['scenePreviewPaths']):
            raise ValueError('unpaired voice slots')
        for (i,j),(voice,at) in tags.items():
            slot,ref_at=slots[i,j]
            scene='depot:'+str(paths['scenePaths'][i])
            preview='depot:'+str(paths['scenePreviewPaths'][i])
            target,name,found=refs[slot]
            db.execute('INSERT INTO mapping VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                    (cat,lang,scene,preview,i,voice,at,slot,ref_at,target,name,found))
            for k,role in ((scene,'scene'),(preview,'preview')):
                if k!='depot:0' and (role!='preview' or k!=scene):
                    maps[k,voice].append((role,i,target,name,found))
    # Repeated tags can point to the same provider in a single entry. Keep
    # all physical tag offsets in mapping, count each actor binding once.
    return {key:list(dict.fromkeys(rows)) for key,rows in maps.items()}


def scene_name(path):
    head,sep,tail=path.partition('\\lipsync\\en\\')
    if sep and '\\' in tail:
        return head+'\\'+tail.rsplit('\\',1)[0]+'.scene'


def roles(objects):
    actors=defaultdict(dict)
    for field,typ,at,size,mode,value,slot in objects.fields(0):
        m=re.fullmatch(r'(actors|playerActors)\[(\d+)\]\.(voicetagId\.id|actorName|lipsyncAnimSet\.id|actorId\.id)',field)
        if m:
            actors[m[1],int(m[2])][m[3]]=(value,at)
    found=defaultdict(list)
    for (kind,ordinal),fields in actors.items():
        actor=int(fields.get('actorId.id',(ordinal,))[0])
        if 'lipsyncAnimSet.id' in fields:
            ix=int(fields['lipsyncAnimSet.id'][0])
            found[ix].append((actor,*fields.get('voicetagId.id',(None,None)),fields.get('actorName',('Player' if kind=='playerActors' else None,None))[0]))
    return found


def build_one(cat,pub,stock,refs,out,idx,folder,cache):
    maps=mappings(cat,stock,idx,folder,out)
    print(cat,len(maps),'voice keys',flush=True)
    sql="""SELECT src,sid,ordinal,owner,k,slot.bindings,path FROM slot JOIN gap USING(cat,k)
           WHERE cat=? AND slot.bindings LIKE '%lipsyncAnimSets%' ORDER BY sid,ordinal,pos"""
    prev=None
    for src,sid,n,owner,k,bindings,path in refs.execute(sql,(cat,)):
        if (sid,n)!=prev:
            sha=stock.execute('SELECT sha FROM inspections WHERE sid=? AND ordinal=?',(sid,n)).fetchone()[0]
            if sha not in cache:
                cache[sha]=roles(Objects(folder,idx,dict(sha=sha)))
            actors=cache[sha]
            prev=sid,n
        if not owner:
            guess=scene_name(path)
            if guess and 'depot:'+depot_id(guess)==src:
                owner=guess
                out.execute("INSERT OR IGNORE INTO recovered VALUES(?,?,?,?)",(cat,src,guess,path))
        for chunk,field,at,typ in json.loads(bindings):
            m=re.fullmatch(r'resouresReferences.lipsyncAnimSets\[(\d+)\]\.asyncRefLipsyncAnimSet',field)
            if not m:
                continue
            ix=int(m[1])
            for actor,voice,v_at,label in actors.get(ix,[(None,None,None,None)]):
                options=maps.get((src,voice)) if voice and voice!='0' else None
                for match in options or [('unmatched',None,None,None,0)]:
                    out.execute('INSERT INTO actor VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (cat,src,sid,n,owner,k,ix,at,actor,voice,v_at,label,*match))
    print(cat,list(out.execute('SELECT role,present,count(*),count(distinct k) FROM actor WHERE cat=? GROUP BY 1,2',(cat,))),flush=True)


def build():
    pub=json.loads((DEST/'current.json').read_bytes())
    folder=DEST/pub['generation']
    tmp=DB.with_suffix('.building')
    with closing(open_readonly(folder/'index.sqlite')) as idx,closing(open_readonly(REFS)) as refs,closing(sqlite3.connect(tmp)) as out:
        out.executescript('DROP TABLE IF EXISTS actor; DROP TABLE IF EXISTS mapping; DROP TABLE IF EXISTS recovered;'+DDL)
        cache={}
        for cat in ROOTS:
            with closing(open_readonly(current(HOME,cat))) as stock,out:
                build_one(cat,pub,stock,refs,out,idx,folder,cache)
    tmp.replace(DB)


if __name__=='__main__':
    if '--check' in sys.argv:
        from tools.repair_refs import report
        report(True)
    else:
        build()
