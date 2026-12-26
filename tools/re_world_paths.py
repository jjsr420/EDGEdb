"""Verify packaged world paths against the local 2.51 image and matching game fields."""
from collections import Counter
from contextlib import closing
from functools import lru_cache
import json,sys,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.paths import fresh_root
from edgedb.names import depot_id
from edgedb.storage import open_readonly
from edgedb.structures import frame
from tools.re_record_lookup import BUILD,CAT,EXE_SHA,HOME,Image,current,game_root,need

DEST=ROOT/'planning/re-world-paths.json'
GAME=fresh_root()
STORE=HOME/'structures'


def code_path():
    pe=Image(game_root(GAME)/'bin/x64/Cyberpunk2077.exe')
    strings={hex(addr):pe.text(addr,label) for addr,label in [
        (0xe415b9,'world'),(0xe41a7c,'default\\'),(0xe41a85,'console\\'),(0xe41a8e,'.streamingworld'),
        (0xe41acc,'_compiled\\'),(0xe417cc,'_compiled\\'),(0xe41816,'.world')]}
    calls={hex(addr):hex(pe.call(addr,to)) for addr,to in [(0xe415f7,0xe41920),(0xe41b18,0x37a5e30)]}
    return dict(literals=strings,calls=calls,checks=pe.checks,
                note='Image-relative positions in the pinned executable. A console literal also exists. The observed PC imports select the default directory.')


def key(path):
    return 'depot:'+depot_id(path)


def analyze(data,index,refs,folder,code):
    text=code['literals']
    marker=text['0xe41acc']+text['0xe41a7c']
    suffix=text['0xe41a8e']
    need(marker==text['0xe417cc']+text['0xe41a7c'] and '.'+text['0xe415b9']==text['0xe41816'],'Reverse literals')
    def names(path):
        directory,sep,leaf=path.rpartition('\\')
        original=leaf.removesuffix(text['0xe41816'])
        compiled=directory+sep+marker+original+suffix
        need(compiled.replace(marker,'').removesuffix(suffix)+text['0xe41816']==path,'Reverse world path')
        return compiled

    @lru_cache(maxsize=1024)
    def fields(sid,n):
        src,sha=data.execute('SELECT k,sha FROM inspections WHERE sid=? AND ordinal=?',(sid,n)).fetchone()
        root,shard,at,end=index.execute('SELECT root,shard,refs,meta FROM records WHERE sha=?',(sha,)).fetchone()
        return src,root,frame(folder/(str(shard)+'.bin'),at,end-at)

    def headers(k,path):
        out={}
        for sid,n,src,pos,at,guard in data.execute(
            "SELECT sid,ordinal,src,pos,location,guard FROM edges WHERE dst=? AND verb='imports'",(k,)):
            label,flag,_,_=json.loads(guard)
            need(label==path and flag==4 and (sid,n) not in out,'Unexpected import record')
            out[sid,n]=(src,pos,int(at))
        return out

    def providers(k):
        result=[]
        for sid,n in data.execute('SELECT sid,ordinal FROM providers WHERE k=? ORDER BY sid,ordinal',(k,)):
            src,root,links=fields(sid,n)
            need(src==k and root=='worldStreamingWorld','Compiled provider type')
            blocks=[]
            for slot,chunk,field,at,typ in links:
                if not field.startswith('blockRefs['):continue
                need(typ=='rRef:worldStreamingBlock','Block type')
                to,guard=data.execute("""SELECT dst,guard FROM edges WHERE src=? AND sid=? AND ordinal=? AND pos=? AND verb='imports'""",
                                      (k,sid,n,slot)).fetchone()
                path=json.loads(guard)[0]
                need(key(path)==to,'Block path')
                owners=[]
                for a,b in data.execute('SELECT sid,ordinal FROM providers WHERE k=? ORDER BY sid,ordinal',(to,)):
                    sha=data.execute('SELECT sha FROM inspections WHERE sid=? AND ordinal=?',(a,b)).fetchone()[0]
                    cls=index.execute('SELECT root FROM records WHERE sha=?',(sha,)).fetchone()[0]
                    need(cls=='worldStreamingBlock','Unexpected block content')
                    owners.append(dict(sid=a,ordinal=b,root=cls))
                blocks.append(dict(field=field,slot=slot,at=at,k=to,path=path,providers=owners))
            result.append(dict(sid=sid,ordinal=n,root=root,blocks=blocks))
        return result

    rows=[]
    positions=Counter()
    offsets=Counter()
    sources=set()
    for k,path,uses in refs.execute("SELECT k,path,uses FROM gap WHERE cat=? AND ext='world' ORDER BY uses DESC,k",(CAT,)):
        need(key(path)==k and not data.execute('SELECT 1 FROM providers WHERE k=?',(k,)).fetchone(),'World identity changed')
        compiled=names(path)
        ck=key(compiled)
        targets=providers(ck)
        a,b=headers(k,path),headers(ck,compiled)
        need(len(a)==uses and a.keys()==b.keys(),'Companion coverage')
        pairs=[]
        for sid,n in sorted(a):
            src,pos,header=a[sid,n]
            src2,other,header2=b[sid,n]
            owner,root,links=fields(sid,n)
            need(src==src2==owner and other==pos+1 and header2==header+8,'Slot ordering changed')
            left=[x for x in links if x[0]==pos]
            right=[x for x in links if x[0]==other]
            need(len(left)==len(right)==1 and left[0][1]==right[0][1]==0,'Field multiplicity')
            _,_,field,at,typ=left[0]
            _,_,partner,at2,typ2=right[0]
            if root=='worldWorldListResource':
                need(re.fullmatch(r'worlds\[\d+\]\.world',field) and typ=='raRef:CResource','List property')
            else:
                need(root=='gsmGameDefinition' and field=='world' and typ=='raRef:worldWorld','Definition property')
            need(field[:-5]+'streamingWorld'==partner and typ2=='raRef:CResource','Companion property')
            positions[f'{pos}/{other}']+=1
            offsets[str(at2-at)]+=1
            sources.add((sid,n))
            pairs.append(dict(src=src,sid=sid,ordinal=n,root=root,worldSlot=pos,compiledSlot=other,
                     header=header,compiledHeader=header2,field=field,type=typ,at=at,
                     compiledField=partner,compiledType=typ2,compiledAt=at2))
        rows.append(dict(k=k,path=path,compiledKey=ck,compiledPath=compiled,uses=uses,supplied=bool(targets),providers=targets,pairs=pairs))
    emptyPath=marker+suffix
    emptyKey=key(emptyPath)
    empty=[]
    for (sid,n),(src,pos,header) in sorted(headers(emptyKey,emptyPath).items()):
        owner,root,links=fields(sid,n)
        need(owner==src and root=='gsmGameDefinition' and (sid,n) not in sources,'Empty stem conflict')
        match=[x for x in links if x[0]==pos]
        need(len(match)==1 and match[0][2]=='streamingWorld' and match[0][4]=='raRef:CResource'
             and not any(x[2]=='world' for x in links),'Expected no paired world reference')
        empty.append(dict(sid=sid,ordinal=n,src=src,slot=pos,header=header,field='streamingWorld',at=match[0][3]))
    unmatched={k:uses for k,uses in refs.execute("SELECT k,uses FROM gap WHERE cat=? AND ext='streamingworld'",(CAT,))}
    need(unmatched=={emptyKey:len(empty),**{r['compiledKey']:r['uses'] for r in rows if not r['supplied']}},'Other compiled gaps')
    need(not data.execute('SELECT 1 FROM providers WHERE k=?',(emptyKey,)).fetchone(),'Empty-stem provider')
    blocks=[b for r in rows for v in r['providers'] for b in v['blocks']]
    totals=dict(ids=len(rows),slots=sum(x['uses'] for x in rows),paired=sum(len(x['pairs']) for x in rows),
         suppliedIds=sum(x['supplied'] for x in rows),suppliedUses=sum(x['uses'] for x in rows if x['supplied']),
         missingIds=sum(not x['supplied'] for x in rows),missingUses=sum(x['uses'] for x in rows if not x['supplied']),
         emptyStem=len(empty),owners=len(sources),streamingBlocks=len(blocks),suppliedBlocks=sum(bool(b['providers']) for b in blocks))
    need(list(totals.values())[:9]==[50,807,807,2,698,48,109,25,806],'World population changed')
    return dict(counts=totals,rows=rows,positions=positions,fieldDistances=offsets,empty=empty,emptyPath=emptyPath,emptyKey=emptyKey)


def build():
    meta=json.loads((STORE/'current.json').read_bytes())
    folder=STORE/meta['generation']
    code=code_path()
    with closing(open_readonly(current(HOME,CAT))) as data,closing(open_readonly(folder/'index.sqlite')) as index,\
         closing(open_readonly(STORE/'repair-refs.sqlite')) as refs:
        info=json.loads(data.execute("SELECT v FROM meta WHERE k='info'").fetchone()[0])
        need(info['snapshot']==meta['catalogs'][CAT]['snapshot'],'Mismatched catalog')
        proof=analyze(data,index,refs,folder,code)
    return dict(catalog=CAT,build=BUILD,exeSha256=EXE_SHA,snapshot=info['snapshot'],generation=meta['generation'],code=code,
        summary='All 807 missing world imports have a compiled companion in the same object. Night City and the main menu account for 698 pairs with a supplied streaming world.',
        limit='All original world paths remain absent. Stored companion paths and code references cannot establish activation or a runtime fallback.',
        **proof)


if __name__=='__main__':
    data=build()
    if '--check' in sys.argv:
        need(data==json.loads(DEST.read_bytes()),'World receipt changed')
    else:
        DEST.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    print(data['counts'],data['positions'],data['fieldDistances'])
