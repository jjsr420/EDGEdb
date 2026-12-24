"""Trace stock video indexes, Wwise objects, event groups and ICU items."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from struct import unpack_from
from tempfile import TemporaryDirectory
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.media_structure import VERSION
from tools.index_media import _archives
from tools.index_packages import ROOTS,DEST
from tools.impact_components import require

DB=DEST/'repair-media.sqlite'
REPORT=ROOT/'planning/repair-media.json'
DDL="""
CREATE TABLE host(cat TEXT,sid INT,ordinal INT,key TEXT,root TEXT,archiveOffset INT,size INT,
 PRIMARY KEY(cat,sid,ordinal)) WITHOUT ROWID;
CREATE TABLE unit(cat TEXT,sid INT,ordinal INT,kind TEXT,at INT,size INT,id INT,value INT,aux INT,info TEXT);
"""
FILTER=" AND kind IN ('Audio index','Wwise bank','Bink video','ICU data')"


def video(data,size,counts,emit):
    sig=data[:4]
    length,n,largest,repeat=unpack_from('<4I',data,4)
    tracks=unpack_from('<I',data,40)[0]
    require(sig in {b'BIKi',b'KB2j'} and length+8==size and n==repeat and n>0,'Video header changed')
    start=48 if sig==b'KB2j' else 44
    i=start+tracks*12
    require(i+(n+1)*4==len(data),'Unexpected frame directory size')
    for t in range(tracks):
        word=unpack_from('<I',data,start+4*t)[0]
        rate,flags=unpack_from('<HH',data,start+4*(tracks+t))
        id=unpack_from('<I',data,start+4*(2*tracks+t))[0]
        emit('track',start+4*t,4,id,rate,flags,dict(word=word,rateAt=start+4*(tracks+t),idAt=start+4*(2*tracks+t)))
    raw=unpack_from(f'<{n+1}I',data,i)
    require(raw[0]&-2==len(data) and raw[-1]==size,'Video frame boundary')
    peak=0
    for index,(a,b) in enumerate(zip(raw,raw[1:])):
        at=a&-2
        length=(b&-2)-at
        require(length>0,'Non-increasing frame offsets')
        peak=max(length,peak)
        emit('frame',at,length,index,a&1,i+4*index)
    require(peak==largest,'Maximum frame differs from header')
    counts.update(videos=1,frames=n,keyframeFlags=sum(x&1 for x in raw[:-1]),tracks=tracks,
                  videoDirectoryBytes=len(data)-44,framePayloadBytes=size-len(data))
    return dict(signature=sig.decode(),frames=n,largest=largest,tracks=tracks,firstFrameAt=len(data),
                word44=unpack_from('<I',data,44)[0] if start==48 else None)


def icu(data,counts,emit):
    base=unpack_from('<H',data)[0]
    n=unpack_from('<I',data,base)[0]
    require(data[12:16]==b'CmnD' and 0<n<=100000,'ICU package format')
    items=[unpack_from('<II',data,base+4+8*i)for i in range(n)]
    kinds=Counter()
    for index,(name,off) in enumerate(items):
        at=base+off
        end=base+items[index+1][1] if index+1<n else len(data)
        finish=data.index(b'\x00',base+name,base+items[0][1])
        nameStr=data[base+name:finish].decode('ascii')
        header,magic,info=unpack_from('<HHH',data,at)
        require(magic==0x27da and header>=4+info and info>=20 and at+header<=end<=len(data)
                and data[at+8:at+11]==bytes([0,0,2]),'Invalid ICU item header')
        tag=data[at+12:at+16].decode('ascii')
        kinds[tag]+=1
        emit('icu',at,end-at,index,header,base+name,dict(name=nameStr,format=tag,
             formatVersion=list(data[at+16:at+20]),dataVersion=list(data[at+20:at+24])))
        counts.update(icuItems=1,icuNamesAndHeaders=finish+1-(base+name)+24)
    counts['icuFormats']=len(kinds)
    return dict(formats=kinds)


def opus(data,counts,emit):
    n,words=unpack_from('<II',data,12)
    start=20+20*n
    require(data[:4]==b'SND ' and len(data)==start+4*words,'Audio directory length')
    ids=set(unpack_from(f'<{n}I',data,20))
    require(len(ids)==n,'Audio index duplicate')
    groups=set()
    mentions=Counter()
    at=start
    while at<len(data):
        event,m=unpack_from('<II',data,at)
        require(event not in groups and at+8+4*m<=len(data),'Group boundary or duplicate ID')
        groups.add(event)
        samples=unpack_from(f'<{m}I',data,at+8)
        emit('group',at,8+4*m,event,m,None,list(samples))
        counts['emptyGroups']+=int(m==0)
        mentions.update(samples)
        at+=8+4*m
    require(at==len(data) and ids<=mentions.keys(),'Incomplete event grouping')
    extra=mentions.keys()-ids-{0}
    counts.update(audioIndexIDs=n,groups=len(groups),groupSlots=sum(mentions.values()),
                  indexedSlots=sum(mentions[k]for k in ids),trailerWords=words,zeroSlots=mentions[0],
                  outsideIDs=len(extra),outsideSlots=sum(mentions[k]for k in extra))
    return ids,groups,extra


def bank(stream,pos,fields,counts,emit,kinds,events,actions,sounds,embedded):
    for path,typ,offset,size,mode,value in fields:
        if path.endswith('.entries'):
            stream.seek(pos+offset)
            raw=stream.read(size)
            for i in range(value):
                embedded.add(unpack_from('<I',raw,12*i)[0])
        if not path.endswith('.objectCount'):continue
        prefix=path.rsplit('.',1)[0]
        start=offset+4
        size=next(x[3]for x in fields if x[0]==prefix+'.body' and x[2]==start)
        stream.seek(pos+start)
        raw=stream.read(size)
        require(len(raw)==size,'Short HIRC span')
        at=0
        for index in range(value):
            tag,length,oid=unpack_from('<BII',raw,at)
            stop=at+5+length
            require(length>=4 and stop<=size,'Object outside HIRC')
            kinds[tag]+=1
            target=info=None
            if tag==4:
                n=raw[at+9]
                require(length==5+4*n,'Unrecognized event count encoding')
                info=list(unpack_from(f'<{n}I',raw,at+10))
                require(events.setdefault(oid,info)==info,'Inconsistent duplicate Wwise event')
                counts.update(eventObjects=1,eventLinks=n)
            elif tag==3:
                require(length>=10,'Action header')
                typ,target=unpack_from('<HI',raw,at+9)
                actions[oid]=target
                counts['actions']+=1
                info=dict(actionWord=typ)
            elif tag==2:
                require(length>=13,'Sound header')
                plugin,mode,target=unpack_from('<IBI',raw,at+9)
                info=dict(plugin=plugin,mode=mode)
                sounds.add(target)
                counts['soundObjects']+=1
            emit('hirc',start+at,5+length,oid,tag,target,info)
            at=stop
        require(at==len(raw),'HIRC trailing bytes')
        counts.update(hircSections=1,objects=value,objectHeaderBytes=9*value)
    counts['banks']+=1

def scan(cat,root,media,out):
    source=current(HOME,cat)
    snap,version=media.execute('SELECT snapshot,version FROM catalogs WHERE catalog=?',(cat,)).fetchone()
    require(source.stem==cat+'-'+snap and version==VERSION,'Stale source')
    counts=Counter()
    examples=[]
    kinds=Counter()
    events={}
    actions={}
    sounds=set()
    embedded=set()
    videos=[]
    with closing(open_readonly(source))as db:
        for stream,sid,ordinal,key,kind,pos,size in _archives(db,root,FILTER):
            rec=media.execute('SELECT * FROM media WHERE catalog=? AND sid=? AND ordinal=?',(cat,sid,ordinal)).fetchone()
            require((rec['k'],rec['root'],rec['offset'],rec['size'])==(key,kind,pos,size),'Physical source disagreement')
            out.execute('INSERT INTO host VALUES (?,?,?,?,?,?,?)',(cat,sid,ordinal,key,kind,pos,size))
            counts['files']+=1
            rows=[]
            def emit(tag,at,length,id,value=None,aux=None,info=None, ordinal=ordinal, rows=rows, sid=sid, size=size):
                require(0<=at<at+length<=size,'Field outside physical source')
                rows.append((cat,sid,ordinal,tag,at,length,id,value,aux,
                      json.dumps(info,separators=(',',':')) if info is not None else None))
            if kind=='Wwise bank':
                bank(stream,pos,json.loads(zlib.decompress(rec['fields'])),counts,emit,kinds,events,actions,sounds,embedded)
            elif kind=='Bink video':
                stream.seek(pos)
                data=stream.read(44)
                n=unpack_from('<I',data,8)[0]
                tracks=unpack_from('<I',data,40)[0]
                need=4*int(data[:4]==b'KB2j')+tracks*12+4*(n+1)
                require(need+44<=size and need<64*1024*1024,'Oversize video index')
                header=video(data+stream.read(need),size,counts,emit)
                videos.append(dict(key=key,sid=sid,ordinal=ordinal,**header))
            elif kind=='ICU data':
                stream.seek(pos)
                package=icu(stream.read(size),counts,emit)
                examples.append(dict(title='ICU package',key=key,detail=f"{counts['icuItems']} named items in {counts['icuFormats']} formats, including {package['formats']['ResB']} resource bundles."))
            elif kind=='Audio index':
                stream.seek(pos)
                ids,groups,extra=opus(stream.read(size),counts,emit)
                audio=key
            out.executemany('INSERT INTO unit VALUES (?,?,?,?,?,?,?,?,?,?)',rows)
        wem={int(s)for name, in db.execute("SELECT name FROM names WHERE name LIKE '%.wem'")
             if (s:=name.split('\\')[-1][:-4]).isdecimal()}
    require(len(videos)==counts['videos'] and counts['files']==media.execute('SELECT count(*) FROM media WHERE catalog=?'+FILTER.replace('kind','root'),(cat,)).fetchone()[0],'Missing source')
    require(groups<=events.keys() and ids<=sounds,'Unmatched event or sound')
    require(all(a in actions for seq in events.values()for a in seq),'Unmatched action')
    counts.update(uniqueEvents=len(events),uniqueActions=len(actions),uniqueSourceWords=len(sounds),
                  extraEmbedded=len(extra & embedded),extraNumericWem=len(extra & wem),extraSoundSource=len(extra & sounds))
    counts['units']=out.execute('SELECT count(*) FROM unit WHERE cat=?',(cat,)).fetchone()[0]
    counts['directEvents']=out.execute("""SELECT count(DISTINCT e.id)
       FROM unit e CROSS JOIN json_each(e.info) AS x
       CROSS JOIN unit a ON a.cat=e.cat AND a.kind='hirc' AND a.value=3 AND a.id=x.value
       CROSS JOIN unit s ON s.cat=e.cat AND s.kind='hirc' AND s.value=2 AND s.id=a.aux
       CROSS JOIN unit g ON g.cat=e.cat AND g.kind='group' AND g.id=e.id
       WHERE e.cat=? AND e.kind='hirc' AND e.value=4 AND s.aux<>0 AND s.aux IN (SELECT value FROM json_each(g.info))""",(cat,)).fetchone()[0]
    for rec in (max(videos,key=lambda x:x['frames']),next(v for v in videos if v['tracks'])):
        examples.append(dict(title=rec['signature'],key=rec['key'],detail=f"{rec['frames']:,} frames and {rec['tracks']} audio tracks. First frame starts at byte {rec['firstFrameAt']:,}."))
    examples.append(dict(title='Opus event directory',key=audio,detail=f"{counts['emptyGroups']:,} event groups have no entries. {counts['zeroSlots']:,} slots hold zero. The remaining {counts['outsideSlots']:,} nonzero out-of-index occurrences are retained."))
    findings=[
        dict(title='Frame boundaries',detail=f"All {counts['frames']:,} frames end within their video. Every final boundary equals file size and every largest frame agrees with its header."),
        dict(title='Sound events',detail=f"All {len(groups):,} Opus trailer group IDs occur as Wwise events. All {len(ids):,} media IDs occur in those groups and in Wwise sound source fields."),
        dict(title='Independent link check',detail=f"{counts['directEvents']:,} event IDs have an action pointing directly to a sound whose source also appears in that event's group. This numeric agreement does not establish playback."),
        dict(title='Unindexed values',detail=f"{len(extra)} distinct nonzero values lack Opus entries. Of these, {counts['extraEmbedded']} appear in bank media directories, {counts['extraNumericWem']} in numeric WEM names and {counts['extraSoundSource']} in sound source fields.")]
    summary=f"Mapped {counts['videos']} video directories, {counts['objects']:,} Wwise objects, {len(groups):,} audio groups and {counts['icuItems']} ICU items. Encoded streams and playback behavior remain outside this evidence."
    print(cat,counts,flush=True)
    return dict(snapshot=snap,counts=counts,summary=summary,findings=findings,examples=examples,
                videos=videos,icu=package,objectTypes=kinds,outsideIDs=sorted(extra))


def build(check):
    result=dict(version='repair-media-1',generation=json.loads((DEST/'current.json').read_text('utf8'))['generation'],catalogs={})
    with TemporaryDirectory(dir=DEST) as temp:
        stage=Path(temp)/DB.name
        with closing(open_readonly(DEST/'media.sqlite'))as media,closing(sqlite3.connect(stage))as out:
            out.executescript(DDL+"CREATE INDEX unitID ON unit(cat,kind,id,value);")
            for cat,root in ROOTS.items():
                result['catalogs'][cat]=scan(cat,root,media,out)
            out.execute('CREATE INDEX physical ON unit(cat,sid,ordinal,at)')
            out.commit()
            require(out.execute('PRAGMA quick_check').fetchone()==('ok',),'Corrupt media evidence')
        text=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
        if check:
            require(json.loads(REPORT.read_text('utf8'))==json.loads(text),'Media planning evidence changed')
            with closing(open_readonly(stage))as fresh,closing(open_readonly(DB))as previous:
                for table in ('host','unit'):
                    order='cat,sid,ordinal' if table=='host' else 'rowid'
                    query=f'SELECT * FROM {table} ORDER BY {order}'
                    require(all(tuple(x)==tuple(y) for x,y in zip(fresh.execute(query),previous.execute(query),strict=True)),
                          'Stored media records changed')
            print('Rebuilt and compared every media record.')
        else:
            stage.replace(DB)
            tmp=REPORT.with_suffix('.pending.json')
            tmp.write_text(text,encoding='utf8')
            tmp.replace(REPORT)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--cat',choices=ROOTS,default='stock251')
    parser.add_argument('--id',type=int)
    parser.add_argument('--key')
    parser.add_argument('--kind',choices=('frame','track','icu','hirc','group'))
    parser.add_argument('--offset',type=int,default=0)
    args=parser.parse_args()
    if args.key or args.id is not None or args.kind:
        values={k:v for k,v in vars(args).items() if v is not None and k in ('cat','key','kind','id')}
        query=('SELECT unit.*,host.key,host.root,host.archiveOffset,host.size AS fileSize '
               'FROM unit JOIN host USING(cat,sid,ordinal) WHERE '+' AND '.join(k+'=?'for k in values))
        with closing(open_readonly(DB))as db:
            rows=[dict(r) for r in db.execute(query+' ORDER BY sid,ordinal,at LIMIT 100 OFFSET ?',(*values.values(),args.offset))]
            for row in rows:
                if row['info'] is not None:row['info']=json.loads(row['info'])
            print(json.dumps(rows,indent=2))
    else:build(args.check)


if __name__=='__main__':
    main()
