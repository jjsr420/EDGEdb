"""Cross-check stock Bink indexes, frame spans, raw RDAR data and the three large exceptions."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha1,sha256
import json
from pathlib import Path
from struct import iter_unpack,unpack_from
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,exclusive,open_readonly
from tools.index_packages import ROOTS,DEST,verify_source,stamp
from tools.repair_media import video

PLAN=ROOT/'planning'
REPORT=PLAN/'trace-videos.json'
LARGE=512*1024**2
BLOCK=4*1024**2
ALIGNMENT=4096


def require(test,message):
    if not test:raise ValueError(message)


def exact(stream,n):
    buf=stream.read(n)
    require(len(buf)==n,'Truncated archive region')
    return buf


def frame_directory(stream,size):
    """Read only the header, track descriptors and complete Bink offset directory."""
    prefix=exact(stream,44)
    length,n=unpack_from('<II',prefix,4)
    tracks=unpack_from('<I',prefix,40)[0]
    extra=4*int(prefix[:4]==b'KB2j')+tracks*12+4*(n+1)
    require(length+8==size and extra+44<=size and extra<64*1024**2,'Invalid Bink extent')
    header=prefix+exact(stream,extra)
    counts=Counter()
    frames=[]
    def emit(kind,at,span,index,value,aux,*_):
        if kind=='frame':frames.append((index,at,span,value,aux))
    info=video(header,size,counts,emit)
    width,height,num,den=unpack_from('<4I',prefix,20)
    require(min(width,height,num,den)>0 and sum(r[2] for r in frames)==size-len(header),'Invalid frame coverage')
    info.update(width=width,height=height,rate=[num,den],declaredBytes=length+8,finalBoundary=frames[-1][1]+frames[-1][2],
                keyframeFlags=counts['keyframeFlags'],directorySha256=sha256(header).hexdigest())
    return header,info,frames


def padding(data):
    """Classify the physical bytes after the declared video and before the next segment."""
    zeros=data.lstrip(b'\xd9')
    require(not zeros.strip(b'\x00'),'Unexpected alignment data')
    return dict(bytes=len(data),leadingD9=len(data)-len(zeros),zeroBytes=len(zeros))


def checksums(stream,start,size,next_offset,header,diagnose):
    """Re-read the file as stored. Padding and frame-only checks are diagnostics only."""
    require(start%ALIGNMENT==0 and next_offset-(start+size)==(-(start+size))%ALIGNMENT,
            'Adjacent archive region no longer matches page alignment')
    require(stream.tell()==start+len(header) and len(header)<size,'Unexpected video position')
    file_hash=sha1(header)
    payload_hash=sha256(header)
    region_hash=sha1()
    done=len(header)
    blocks=[]
    while done<size:
        n=min(BLOCK,size-done,LARGE-done%LARGE)
        buf=exact(stream,n)
        file_hash.update(buf)
        payload_hash.update(buf)
        if diagnose:region_hash.update(buf)
        done+=n
        if diagnose and done%LARGE==0 and done<size:
            blocks.append(dict(bytes=done,sha1=file_hash.hexdigest()))
    require(stream.tell()==start+size,'Video extent changed')
    pad=exact(stream,next_offset-start-size)
    info=padding(pad)
    checks={}
    if diagnose:
        to_end=file_hash.copy()
        to_end.update(pad[:info['leadingD9']])
        to_page=file_hash.copy()
        to_page.update(pad)
        checks=dict(directoryOnly=sha1(header).hexdigest(),framesOnly=region_hash.hexdigest(),
                    throughD9=to_end.hexdigest(),throughPage=to_page.hexdigest(),transferBoundaries=blocks)
    return file_hash.hexdigest(),payload_hash.hexdigest(),info,checks


def summarize_register(rows,control,oversized,total):
    errors=[v for v in rows if v['recorded']!=v['actual']]
    require({r['key'] for r in oversized}=={r['key'] for r in errors},'Size pattern changed')
    require(all(x['size']>LARGE for x in errors) and control['size']<LARGE,'Size range changed')
    for item in errors:
        checks=item['diagnostics']
        tested=[v for k,v in checks.items() if k!='transferBoundaries']+[r['sha1'] for r in checks['transferBoundaries']]
        require(item['recorded'] not in tested,'A diagnostic boundary now matches. Review the input.')
    signature=Counter(x['header']['signature'] for x in rows)
    counts=dict(videos=len(rows),matched=len(rows)-len(errors),exceptions=len(errors),explained=0,unexplained=len(errors),
                validFrames=sum(x['header']['frames'] for x in rows),exceptionFrames=sum(x['header']['frames'] for x in errors),
                videoBytes=sum(x['size'] for x in rows),exceptionBytes=sum(x['size'] for x in errors),rawSegments=len(rows),
                totalEntries=total,above512MiB=len(oversized),largestMatching=control['size'],
                smallestException=min(x['size'] for x in errors),KB2j=signature['KB2j'],BIKi=signature['BIKi'])
    return counts,errors


def inspect(cat,snapshot,integrity,containers,media):
    path=current(HOME,cat)
    require(path.stem==cat+'-'+snapshot,'Stale video catalog')
    recorded_faults={r['k']:r for r in integrity['exceptions']}
    archive_map={r['path']:r for r in containers['files']}
    rows=[]
    metadata=[]
    with closing(open_readonly(path)) as stock,closing(open_readonly(DEST/'repair-media.sqlite')) as ix,\
         closing(open_readonly(DEST/'repair-payloads.sqlite')) as payloads:
        sources=list(ix.execute("""SELECT sid,count(*),sum(size) FROM host WHERE cat=? AND root='Bink video'
                                   GROUP BY sid ORDER BY sid""",(cat,)))
        all_video={(r['sid'],r['ordinal'],r['k']) for r in stock.execute("SELECT sid,ordinal,k FROM inspections WHERE kind='Bink video'")}
        oversized=[dict(r) for r in stock.execute('SELECT k AS key,rawSize AS size,sid,ordinal FROM providers WHERE rawSize>? ORDER BY rawSize DESC',(LARGE,))]
        total=stock.execute('SELECT count(*) FROM providers').fetchone()[0]
        require(total==integrity['counts']['entries'],'Physical population changed')
        max_control=ix.execute("""SELECT max(size) FROM host WHERE cat=? AND root='Bink video' AND size<=?""",(cat,LARGE)).fetchone()[0]
        for sid,n,totalbytes in sources:
            src=stock.execute('SELECT * FROM sources WHERE id=?',(sid,)).fetchone()
            pin=json.loads(src['stamp'])
            file=ROOTS[cat]/'archive/pc'/src['name']
            require(file.resolve().is_relative_to(ROOTS[cat].resolve()),'Archive redirected')
            arc=verify_source(file,pin,src)
            known=archive_map['archive/pc/'+src['name']]
            require(pin[0]==known['size']==arc.size,'Container size changed')
            metadata.append(dict(known,sid=sid,indexSha256=src['idx'],videos=n,videoBytes=totalbytes))
            with file.open('rb',buffering=256*1024) as stream:
                table=arc.index_offset+28+56*len(arc.rows)
                stream.seek(table)
                segments=list(iter_unpack('<QII',exact(stream,16*arc.segment_count)))
                order=sorted({t[0] for t in segments})
                following=dict(zip(order,order[1:]+[arc.index_offset]))
                for ordinal,key,start,size in ix.execute("""SELECT ordinal,key,archiveOffset,size FROM host
                    WHERE cat=? AND sid=? AND root='Bink video' ORDER BY archiveOffset""",(cat,sid)):
                    num,ident,expected,lo,hi,stored,raw,*_=arc.rows[ordinal]
                    require(num==ordinal and key=='depot:'+ident and (sid,ordinal,key) in all_video,'Changed video identity')
                    require(hi==lo+1 and stored==raw==size and segments[lo]==(start,size,size),'A video needs a different representation')
                    digest_at=arc.index_offset+28+56*ordinal+36
                    stream.seek(digest_at)
                    require(exact(stream,20).hex()==expected,'RDAR recorded digest drift')
                    stream.seek(start)
                    header,info,frames=frame_directory(stream,size)
                    old=ix.execute("""SELECT id,at,size,value,aux FROM unit INDEXED BY physical
                        WHERE cat=? AND sid=? AND ordinal=? AND kind='frame' ORDER BY at""",(cat,sid,ordinal))
                    require(frames==list(map(tuple,old)),'Earlier and current frame indexes disagree')
                    diagnose=key in recorded_faults or size==max_control
                    got,digest,pad,checks=checksums(stream,start,size,following[start],header,diagnose)
                    prev=payloads.execute('SELECT recorded,sha,raw,segments,packed FROM files WHERE cat=? AND sid=? AND ordinal=? AND k=?',
                                          (cat,sid,ordinal,key)).fetchone()
                    require(prev and tuple(prev)==(expected,digest,size,1,0),'Changed stored payload')
                    require((got!=expected)==(key in recorded_faults),'New or missing exception')
                    if key in recorded_faults:
                        rec=recorded_faults[key]
                        require((expected,got,size,digest,sid,ordinal)==tuple(rec[k] for k in ('recorded','actual','size','sha256','sid','ordinal')),
                                'Archive exception drift')
                    name=stock.execute('SELECT name FROM names WHERE k=? ORDER BY name LIMIT 1',(key,)).fetchone()
                    rows.append(dict(key=key,name=name[0] if name else None,sid=sid,ordinal=ordinal,segment=lo,
                        digestAt=digest_at,segmentAt=table+16*lo,offset=start,size=size,nextSegmentOrIndex=following[start],
                        recorded=expected,actual=got,sha256=digest,header=info,alignment=pad,diagnostics=checks))
            require(stamp(file)==pin,'Video container changed during read')
            print(cat,src['name'],n,'videos',flush=True)
    rows.sort(key=lambda r:(-r['size'],r['key']))
    require(len(rows)==len(all_video)==len({x['key'] for x in rows}),'Missed or repeated videos')
    control=next(x for x in rows if x['recorded']==x['actual'])
    counts,errors=summarize_register(rows,control,oversized,total)
    require(counts['validFrames']==media['counts']['frames'] and counts['videos']==media['counts']['videos'],'Media coverage drift')
    return dict(snapshot=snapshot,counts=counts,exceptions=errors,control=control,containers=metadata,above512MiB=oversized,
                videos=rows)


def assemble(cat,out,peer):
    other={x['key']:x for x in peer['videos']}
    rows=out['videos']
    require(len(rows)==len(other),'Changed peer inventory')
    agreed=0
    for r in rows:
        p=other[r['key']]
        require(all(r[k]==p[k] for k in ('header','recorded','actual','size','sha256')),'Different peer video')
        agreed+=1
        if r['recorded']!=r['actual']:
            r['peer']=dict(sid=p['sid'],ordinal=p['ordinal'],offset=p['offset'],sha256=p['sha256'],recorded=p['recorded'])
    counts=out['counts']
    counts['peerAgreement']=agreed
    counts['matchingWithD9']=sum(bool(x['alignment']['leadingD9']) and x['actual']==x['recorded'] for x in rows)
    counts['matchingZeroPad']=sum(x['alignment']['bytes']>0 and x['alignment']['leadingD9']==0 and x['actual']==x['recorded'] for x in rows)
    counts['affectedArchives']=len({r['sid'] for r in out['exceptions']})
    comparisons={r['sid']:r for r in peer['containers']}
    for r in out['containers']:
        r['identicalContainerInOtherBuild']=comparisons[r['sid']]['sha256']==r['sha256']
    out['summary']=f"{counts['matched']} of {counts['videos']} videos match their RDAR digests. All {counts['exceptions']} exceptions have identical content in the other build and valid frame boundaries. Their recorded digest differences remain unexplained."
    out['findings']=[
        dict(title='The same three files are the largest',detail=f"Among {counts['totalEntries']:,} physical entries the only three over 512 MiB are these videos. The largest matching video has {counts['largestMatching']:,} bytes. The smallest mismatch has {counts['smallestException']:,}. This size gap cannot establish a cause."),
        dict(title='Compression and padding were checked',detail=f"Every video is one uncompressed segment. The Bink header, last frame and RDAR boundary agree. {counts['matchingWithD9']} matching files also have D9 alignment bytes and {counts['matchingZeroPad']} have only zero padding. Including the physical fill does not reproduce the three recorded digests."),
        dict(title='The complete video inventories agree',detail=f"Both catalogs contain the same {agreed} video IDs with matching full SHA-256 values and frame directories. All {counts['exceptionFrames']:,} frames in the three exceptions have valid spans. Playback and a vendor file checksum remain unverified.")]
    out['examples']=[dict(id=r['key'],title=r['name'].split('\\')[-1],
           detail=f"{r['size']:,} bytes, {r['header']['frames']:,} frame spans, {r['alignment']['bytes']:,} bytes until the next page. "+(
               "The full stored bytes reproduce the recorded digest." if r['actual']==r['recorded'] else
               "The same recorded mismatch occurs in both builds.")) for r in out['exceptions']+[out['control']]]
    # Keep detailed ranges for exceptions and the control, a compact audit line for every video.
    out['videos']=[dict(key=r['key'],sid=r['sid'],ordinal=r['ordinal'],offset=r['offset'],bytes=r['size'],
                         sha256=r['sha256'],recorded=r['recorded'],actual=r['actual'],frames=r['header']['frames'],
                         directorySha256=r['header']['directorySha256'],alignment=r['alignment']) for r in rows]
    return out


def build():
    meta=json.loads((DEST/'current.json').read_bytes())
    studies={}
    for name in ('source-integrity','source-files','repair-media'):
        data=json.loads((PLAN/(name+'.json')).read_bytes())
        require(meta['generation']==data['generation'] and all(data['catalogs'][cat]['snapshot']==entry['snapshot']
            for cat,entry in meta['catalogs'].items()),'Stale study '+name)
        studies[name]=data['catalogs']
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks={cat:pool.submit(inspect,cat,meta['catalogs'][cat]['snapshot'],*(s[cat] for s in studies.values())) for cat in ROOTS}
        raw={cat:t.result() for cat,t in tasks.items()}
    result=dict(generation=meta['generation'],version='trace-videos-1',catalogs={},
         scope='Fresh local video reads. Full archive comparisons come from the existing source-files inventory. No playback or publisher authentication.')
    for cat,peer in [('stock25','stock251'),('stock251','stock25')]:
        # Leave the original rows available for comparison in both directions.
        result['catalogs'][cat]=assemble(cat,dict(raw[cat]),raw[peer])
        print(cat,result['catalogs'][cat]['counts'],flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--check',action='store_true')
    with exclusive(DEST,'trace-videos'):
        check=parser.parse_args().check
        report=build()
        if check:require(report==json.loads(REPORT.read_bytes()),'Video evidence changed')
        else:
            pending=REPORT.with_suffix('.'+uuid4().hex+'.tmp')
            pending.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
            pending.replace(REPORT)
