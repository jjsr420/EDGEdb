"""Compare every 2.51 CR2W import with RDAR dependencies and typed uses, offline."""
from collections import Counter,defaultdict
from contextlib import ExitStack,closing
from pathlib import Path
from functools import lru_cache
import json,os,re,sys,subprocess,zlib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.types_index import RED4
from edgedb.paths import development_bridge
CAT='stock251'
PLAN=ROOT/'planning'
PUB=HOME/'structures'
REPORT=PLAN/'re-import-flags.json'


def need(condition,why):
    if not condition:
        raise ValueError(why)


def metadata():
    # No constructors. Only the pinned EDGEkit library's declaration metadata.
    source=r"""
$ErrorActionPreference='Stop'
$file=(Resolve-Path -LiteralPath $env:EDGEDB_RED4_DLL).Path
if((Get-FileHash -LiteralPath $file).Hash -ne '__RED4__'){throw 'Unrecognized library'}
$stream=[System.IO.File]::OpenRead($file)
$reader=[System.Reflection.PortableExecutable.PEReader]::new($stream)
try {
 $meta=[System.Reflection.Metadata.PEReaderExtensions]::GetMetadataReader($reader)
 foreach($handle in $meta.TypeDefinitions) {
   $t=$meta.GetTypeDefinition($handle)
   if($meta.GetString($t.Name) -ne 'EImportFlags'){continue}
   $parent=$meta.GetTypeDefinition($t.GetDeclaringType())
   $name=$meta.GetString($parent.Namespace)+'.'+$meta.GetString($parent.Name)+'.EImportFlags'
   $fields=[ordered]@{}
   foreach($fh in $t.GetFields()){
     $f=$meta.GetFieldDefinition($fh)
     if(!$f.GetDefaultValue().IsNil){
       $v=$meta.GetConstant($f.GetDefaultValue())
       $fields[$meta.GetString($f.Name)]=[BitConverter]::ToInt32($meta.GetBlobBytes($v.Value),0)
     }
   }
   @{name=$name;fields=$fields}|ConvertTo-Json -Compress
 }
}finally{$reader.Dispose();$stream.Dispose()}
"""
    result=subprocess.run(['pwsh.exe','-NoProfile','-NonInteractive','-Command',source.replace('__RED4__',RED4)],
                          env=dict(os.environ,EDGEDB_RED4_DLL=str(development_bridge()/'WolvenKit.RED4.dll')),
                          cwd=ROOT,check=True,capture_output=True,text=True)
    data=json.loads(result.stdout)
    need(data['fields']==dict(Default=0,Obligatory=1,Template=2,Soft=4,Embedded=8,Inplace=16),'Flag schema changed')
    return dict(data,sha256=RED4,library='WolvenKit.RED4.dll')


def classify(db,refs):
    # Order is optional. Identify the physical requester by archive and ordinal.
    gaps={k:(path,json.loads(flags)) for k,path,flags in refs.execute('SELECT k,path,flags FROM gap WHERE cat=?',(CAT,))}
    supplied={k for k, in db.execute('SELECT DISTINCT k FROM providers')}
    need(not set(gaps)&supplied,'Target now has a provider')
    dependencies=defaultdict(Counter)
    for sid,n,k in db.execute('SELECT sid,ordinal,dst FROM edges NOT INDEXED WHERE verb IS NULL'):
        dependencies[(sid,n)][k]+=1
    depRows=sum(map(Counter.total,dependencies.values()))
    known={(sid,n,pos):(k,flag,dep,int(at)) for sid,n,pos,k,flag,dep,at in refs.execute(
           'SELECT sid,ordinal,pos,k,flag,dep,byte FROM slot WHERE cat=?',(CAT,))}
    flags=Counter()
    masks=defaultdict(int)
    missing={}
    lanes={(sid,n):bytearray([255])*count for sid,n,count in db.execute(
        'SELECT sid,ordinal,imports FROM inspections WHERE imports>0')}
    left=Counter()
    for sid,n,pos,k,flag,verb,byte in db.execute(
        """SELECT sid,ordinal,pos,dst,json_extract(guard,'$[1]'),verb,location FROM edges NOT INDEXED WHERE label='h'"""):
        physical=(sid,n)
        need(flag in (0,4,8) and (flag==8)==(verb=='embeds'),'Unexpected flag or local import')
        isGap=flag!=8 and k not in supplied
        code=flag+(16 if isGap else 0)
        buf=lanes[physical]
        need(buf[pos]==255,'Duplicate position')
        buf[pos]=code
        flags[code]+=1
        if flag==8:continue
        masks[k]|=1 if flag==0 else 2
        if isGap:
            need(known.pop((sid,n,pos))==(k,flag,int(flag==0),int(byte)),'Gap slot disagreement')
            missing.setdefault(physical,{})[pos]=k
        if flag==0:
            entries=dependencies.get(physical)
            need(entries and entries[k]>0,'Default lacks a distinct matching dependency')
            entries[k]-=1
        elif k in dependencies.get(physical,()):
            left[(sid,n,k)]+=1
    need(not known and not any(x.total() for x in dependencies.values()),'Join is not a bijection')
    need(not left,'Soft import shares a Default dependency in its own file')
    need(len(gaps)==26185 and flags[16]+flags[20]==41701,'New import population')
    need(sum(flags.values())==sum(map(len,lanes.values())),'Missing header slots')
    counts=Counter((k in gaps,v) for k,v in masks.items())
    print('Slots',flags,'IDs',counts,'dependencies',depRows,flush=True)
    return lanes,flags,gaps,missing,counts,depRows


def lookup(normal):
    return {0:'default',4:'soft',8:'embedded'}[normal]


@lru_cache(maxsize=30000)
def normalized(path):
    return re.sub(r'\[\d+\]','[]',path)


def fields(db,index,folder,lanes,missing):
    bysha=defaultdict(list)
    for sid,n,sha in db.execute('SELECT sid,ordinal,sha FROM inspections WHERE imports>0'):
        bysha[sha].append((sid,n))
    roles=defaultdict(lambda:[0,0,0])
    modes=Counter()
    allFields=Counter()
    sameSlot=defaultdict(Counter)
    groups=defaultdict(Counter)
    ids=defaultdict(set)
    examples={}
    with ExitStack() as stack:
        files={}
        for sha,shard,root,start,size in index.execute('SELECT sha,shard,root,refs,meta-refs FROM records ORDER BY shard,refs'):
            hosts=bysha.pop(sha,None)
            if not hosts:continue
            if shard not in files:
                files[shard]=stack.enter_context((folder/(str(shard)+'.bin')).open('rb'))
            f=files[shard]
            f.seek(start)
            links=json.loads(zlib.decompress(f.read(size)))
            for physical in hosts:
                lane=lanes.pop(physical)
                pending=missing.pop(physical,{})
                found=bytearray(len(lane))
                control=set()
                unusual=[]
                for pos,chunk,path,at,typ in links:
                    code=lane[pos]
                    bit=1 if typ.startswith('rRef:') else 2 if typ.startswith('raRef:') else 4
                    found[pos]|=bit
                    allFields[code,bit]+=1
                    if code==8:continue
                    role=(root,typ,normalized(path),code&7)
                    if code&16:
                        roles[role][1]+=1
                        unusual.append((role,pending[pos]))
                    else:
                        roles[role][0]+=1
                        if pending:control.add(role)
                        if role not in examples:examples[role]=(*physical,pos,at,path)
                modes.update(zip(lane,found))
                for role,k in unusual:
                    ids[role].add(k)
                    if role in control:
                        roles[role][2]+=1
                        sameSlot[k][role[3]]+=1
                for pos,k in pending.items():
                    groups[k][lane[pos]&7,found[pos]]+=1
    need(not bysha and not lanes and not missing,'Unexamined physical file')
    print('Reference combinations',modes,'field uses',allFields,flush=True)
    witnesses={}
    for role in sorted(ids):
        if role not in examples:continue
        sid,n,pos,at,path=examples[role]
        src=db.execute('SELECT k FROM inspections WHERE sid=? AND ordinal=?',(sid,n)).fetchone()[0]
        row=db.execute("SELECT dst,guard FROM edges WHERE src=? AND sid=? AND ordinal=? AND pos=? AND verb='imports'",(src,sid,n,pos)).fetchone()
        need(row is not None and json.loads(row[1])[1]==role[3],'Control mismatch')
        witnesses[role]=dict(sid=sid,ordinal=n,pos=pos,source=src,field=path,at=at,target=row[0],path=json.loads(row[1])[0])
    return modes,allFields,roles,ids,sameSlot,groups,witnesses


def run():
    meta=json.loads((PUB/'current.json').read_bytes())
    folder=PUB/meta['generation']
    enum=metadata()
    with closing(open_readonly(current(HOME,CAT))) as db,closing(open_readonly(PUB/'repair-refs.sqlite')) as refs,closing(open_readonly(folder/'index.sqlite')) as idx:
        info=json.loads(db.execute("select v from meta where k='info'").fetchone()[0])
        need(info['snapshot']==meta['catalogs'][CAT]['snapshot'],'Wrong stock snapshot')
        lanes,flags,gaps,missing,counts,depRows=classify(db,refs)
        mode,fieldsByType,roles,keys,same,perID,witnesses=fields(db,idx,folder,lanes,missing)
        need(set(gaps)==set(perID),'Missing IDs')
        return summarize(info,meta,enum,flags,gaps,counts,depRows,mode,fieldsByType,roles,keys,same,perID,witnesses)


def summarize(info,meta,enum,flags,gaps,counts,depRows,mode,fieldsByType,roles,keys,same,perID,witnesses):
    formulas={0:'Default',4:'Soft',8:'Embedded'}
    byFlag=[]
    for code in [0,16,4,20,8]:
        kind=code&15
        total=flags[code]
        byFlag.append(dict(value=kind,name=formulas[kind],state='embedded' if code==8 else 'missing' if code&16 else 'supplied',
            slots=total,dependencies=total if kind==0 else 0,
            noTypedUse=mode[code,0],onlyRref=mode[code,1],onlyRaRef=mode[code,2],both=mode[code,3],
            rRefFields=fieldsByType[code,1],raRefFields=fieldsByType[code,2]))
        need(sum(mode[code,i] for i in range(4))==total,'Other reference family')
        if kind==0:need(total==mode[code,1]+mode[code,3],'Default slot without rRef')
        elif kind==4:need(total==mode[code,2],'Soft slot without exclusive raRef')
    rows=[]
    targetRoles=defaultdict(list)
    for r in sorted(keys,key=lambda k:(-roles[k][1],k)):
        root,typ,field,flag=r
        control,gap,local=roles[r]
        need(bool(control)==bool(witnesses.get(r)),'Control record missing')
        i=len(rows)
        for k in keys[r]:targetRoles[k].append(i)
        rows.append(dict(index=i,root=root,type=typ,field=field,flag=flag,missingIds=len(keys[r]),
                         missingFields=gap,suppliedFields=control,sameFileFields=local,example=witnesses.get(r)))
    targets=[]
    mixed=[]
    controls=Counter()
    for k in sorted(gaps):
        path,raw=gaps[k]
        direct=raw.get('0',0)
        soft=raw.get('4',0)
        need(direct==perID[k][0,1]+perID[k][0,3] and soft==perID[k][4,2],'Wrong target total')
        peers=sum(rows[i]['suppliedFields']>0 for i in targetRoles[k])
        controls['roles']+=bool(peers)
        controls['same']+=bool(same[k])
        targets.append(dict(k=k,path=path,defaultSlots=direct,softSlots=soft,bothTypes=perID[k][0,3],
                            sameFileFields=same[k].total(),roles=targetRoles[k]))
        if direct and soft:mixed.append(k)
    n=dict(ids=len(gaps),slots=flags[16]+flags[20],defaultOnly=counts[True,1],softOnly=counts[True,2],mixed=counts[True,3],
           defaultSlots=flags[16],softSlots=flags[20],dependencies=depRows,externalSlots=flags[0]+flags[4]+flags[16]+flags[20],
           embeddedSlots=flags[8],suppliedDefaultOnly=counts[False,1],suppliedSoftOnly=counts[False,2],suppliedMixed=counts[False,3],
           roles=len(rows),fields=sum(x['missingFields'] for x in rows),matchedRoles=len(witnesses),
           fieldsWithControl=sum(x['missingFields'] for x in rows if x['suppliedFields']),
           idsWithControl=controls['roles'],fieldsWithSameOwner=sum(x['sameFileFields'] for x in rows),idsWithSameOwner=controls['same'])
    need(n['fields']==66884 and n['mixed']==len(mixed) and n['ids']==sum([n['mixed'],n['defaultOnly'],n['softOnly']]),'ID or field totals changed')
    need(fieldsByType.total()==meta['catalogs'][CAT]['bindings'],'Field population changed')
    print(n,flush=True)
    return dict(catalog=CAT,snapshot=info['snapshot'],generation=meta['generation'],counts=n,
        summary='Every external import with a synchronous field has a matching archive dependency. All Soft imports have only asynchronous fields. Both patterns include supplied and missing targets.',
        scope='2.51 published physical rows. Count each header position and typed field separately. Matching uses the same archive, ordinal and target. Controls share root class, field path after replacing numeric indexes, field type and flag.',
        limit='Static packaging evidence only. Soft does not prove optionality. A supplied sibling is a comparison, never an automatic substitute.',
        declarations=enum,flags=byFlag,roles=rows,mixed=mixed,targets=targets)


if __name__=='__main__':
    report=run()
    if '--check' in sys.argv:
        need(json.loads(REPORT.read_bytes())==report,'Stale import flags report')
    else:
        REPORT.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8',newline='\n')
