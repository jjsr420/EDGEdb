"""Replay the two native TweakDB lookup paths in the 2.51 Windows image as static evidence."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.paths import fresh_root
from edgedb.gameplay import gameplay,identifier
from edgedb.stock import game_root,version
from edgedb.storage import HOME,current
from tools.compare_game_source import _inspect

PLAN=ROOT/'planning'
DEST=PLAN/'re-record-lookup.json'
EXE_SHA='d9e567071cf23b4d7ba2cc6c2e9c2333da43292aba3a5a5405c4752b90d299b2'
BUILD='3.0.5832351'
CAT='stock251'
# Positions from local static inspection with MSVC dumpbin. All locations are relative to this image.
GETTERS={
    'SquadFenceBase':0x15ec02d, 'SquadBackyardBase':0x15f105d, 'NewPerkLevelData':0x16365cd,
    'CrowdSlotMovementSettingsBase':0x1609e3d, 'VehicleFlatTireSimParams':0x15f672d,
    'Item':0x165849d, 'ItemBlueprint':0x163ca8d, 'InventoryItem':0x165ce7d, 'InventoryItemGroup':0x15f04ad}
FENCES=[
    ('DefensiveLeftFence',0x14f4972,0x14f49af,0x14e6588,0x14e6626,0x14e66af,0x14e6741),
    ('DefensiveRightFence',0x14f4aa8,0x14f4ae6,0x14e6c4a,0x14e6ce2,0x14e6d6a,0x14e6e02),
    ('OffensiveRightFence',0x14f4b0f,0x14f4b51,0x14e6e8a,0x14e6f22,0x14e6faa,0x14e7042),
    ('OffensiveLeftFence',0x14f4b7a,0x14f4bc4,0x14e70ca,0x14e7162,0x14e71ea,0x14e7282)]


def need(ok,what):
    if not ok: raise ValueError(what)


class Image:
    """Check references and branches in the exact reviewed executable. Never load or execute it."""
    def __init__(self,exe):
        before=_inspect(exe)
        need(not isinstance(before,str) and version(exe)==BUILD,'Different game executable')
        self.data=exe.read_bytes()
        need(before==_inspect(exe) and sha256(self.data).hexdigest()==EXE_SHA,'Unreviewed executable')
        pe=unpack_from('<I',self.data,60)[0]
        need(self.data[pe:pe+4]==b'PE\0\0' and unpack_from('<H',self.data,pe+4)[0]==0x8664,'Expected x64 PE')
        begin=pe+24+unpack_from('<H',self.data,pe+20)[0]
        self.sections=[unpack_from('<IIII',self.data,begin+40*i+8)
                       for i in range(unpack_from('<H',self.data,pe+6)[0])]
        self.checks=0

    def read(self,addr,n):
        for _,start,length,raw in self.sections:
            if start<=addr and addr+n<=start+length:
                i=addr-start+raw
                return self.data[i:i+n]
        raise ValueError('Location outside PE data')

    def check(self,addr,op):
        code=bytes.fromhex(op)
        need(self.read(addr,len(code))==code,'Instruction mismatch at '+hex(addr))
        self.checks+=1

    def relative(self,addr,n):
        return addr+n+unpack_from('<i',self.read(addr,n),n-4)[0]

    def lea(self,addr):
        op=self.read(addr,3)
        need(op[0] in (0x48,0x4c) and op[1]==0x8d and op[2]&0xc7==5,'Expected RIP relative address')
        self.checks+=1
        return self.relative(addr,7)

    def text(self,addr,label=None):
        pos=self.lea(addr)
        s=self.read(pos,128).split(b'\0',1)[0].decode('ascii')
        need(s and label in (None,s),'Literal changed at '+hex(addr))
        return s

    def call(self,addr,dest=None):
        self.check(addr,'e8')
        result=self.relative(addr,5)
        need(dest in (None,result),'Unexpected target at '+hex(addr))
        return result

    def member(self,addr,store=False):
        op=self.read(addr,7)
        need(op[:2]==(b'\x49\x89' if store else b'\x48\x8d'),'Wrong member access')
        need(op[2]&63==(6 if store else 25),'Unexpected member register')
        self.checks+=1
        return unpack_from({1:'<b',2:'<i'}[op[2]>>6],op,3)[0]


def typed_lookup(pe,kind,label):
    name=pe.text(label,'Get'+kind+'Record')
    wrapper=pe.lea(label+0x8b)
    handler=pe.call(wrapper+0x62)
    pe.call(handler+0x3a,0x157f2f0)
    pe.call(handler+0x64,0x3055d0)
    # Both the absent-object branch and failed class check converge on an empty two-word result.
    for delta in (0x4a,0x6b):
        pe.check(handler+delta,'74')
        need(handler+delta+2+pe.read(handler+delta+1,1)[0]==handler+0x9c,'Different failure branch')
    pe.check(handler+0x9c,'0f57c0 f30f7f442420')
    return dict(name=name,registration=hex(label),entry=hex(wrapper),typedLookup=hex(handler),
                emptyResult=hex(handler+0x9c))


def field_path(pe):
    prefix=pe.text(0x166b56b,'RTDB.')
    pe.call(0x166b59e,0x166b3e0)
    left,right=pe.text(0x166b42e,'gamedata'),pe.text(0x166b4a9,'_Record')
    pe.call(0x166b475,0x3adc2e0)
    pe.call(0x166b4e7,0x3adc2e0)
    pe.call(0x166b49d,0x298ee0)
    pe.call(0x166b51c,0x298ee0)
    dot=pe.text(0x166b5e5,'.')
    for pos in (0x166b5de,0x166b63a,0x166b65d):pe.call(pos,0x2975c0)
    pe.call(0x166b6ac,0x22b3040)
    pe.call(0x166b6b8,0x157fa10)
    pe.check(0x157fa86,'463914cb')
    pe.check(0x157fb28,'33c0')
    pe.call(0x166c736,0x166b530)
    pe.check(0x166c73e,'48894168')
    pe.check(0x16726db,'488b6e68 4885ed 757e')
    pe.call(0x16726d6,0x22b3040)
    pe.call(0x1672770,0x16724a0)
    pe.call(0x16724cb,0x157fa10)
    pe.call(0x16727a8,0x1686110)
    pe.call(0x1677d9d,0x157f2f0)
    pe.call(0x1677dcd,0x16725b0)
    return dict(prefix=prefix,trim=[left,right],separator=dot,buildKey='0x166b530',normalizeClass='0x166b3e0',
                combine='0x22b3040',flatLookup='0x157fa10',saveResult='0x166c73e',consumeResult='0x16726db',
                createPath='0x16725b0',step='Class-based field keys are looked up and their results cached. '
                'A separate construction path tests this cached value before preparing a field on a target ID.')


def squad(pe,typed):
    result=[]
    for name,prop,store,weak,weakReg,handle,handleReg in FENCES:
        suffix=pe.text(prop,'.'+name[0].lower()+name[1:])
        offset=pe.member(store,True)
        entries=[]
        for isHandle,(label,site) in enumerate(((weak,weakReg),(handle,handleReg))):
            method=pe.text(label,name+('Handle' if isHandle else ''))
            start=pe.lea(site)
            need(pe.member(start+(15 if isHandle else 21))==offset,'Getter and stored field differ')
            pos=start+(124 if isHandle else 198)+(3 if offset>127 else 0)
            pe.call(pos,int(typed['typedLookup'],16))
            entries.append(dict(name=method,entry=hex(start),lookupCall=hex(pos)))
        result.append(dict(field=suffix,memberOffset=offset,methods=entries))
    for a,b,c,d in [(0x14d11d1,'.paddingInnerFence',0x14d1221,0x14d1252),
                    (0x14d1257,'.paddingOuterFence',0x14d1283,0x14d12bd)]:
        pe.text(a,b)
        pe.call(c,0x22b3040)
        pe.call(d,0xfdc0d0)
    return result


def direct_reads(pe,root,records):
    positions=[(0x323c07b,0x323c0d2,0x323c105),(0x323c29e,0x323c2e6,0x323c319),(0x323c39d,0x323c3e6,0x323c419)]
    rows=[]
    for start,combine,get in positions:
        name=pe.text(start)
        need(name.startswith('RTDB.MappinUIPreventionSettings.'),'Expected an explicit class field')
        pe.call(combine,0x22b3040)
        pe.call(get,0xfdc0d0)
        rows.append(dict(name=name,id=str(identifier(name)),literalAt=hex(start),accessAt=hex(get),values={}))
    for ed,r in records['editions'].items():
        path=root/'r6/cache'/r['file']
        state=_inspect(path)
        raw=path.read_bytes()
        need(not isinstance(state,str) and _inspect(path)==state and sha256(raw).hexdigest()==r['sha256'],'Cache changed')
        for item in rows:
            value=gameplay(current(HOME,CAT),CAT,'flat',ed,key=item['id'])['fields'][0]
            at=value['valueAt']
            need(value['type']=='Float' and unpack_from('<f',raw,at)[0]==value['value'] and
                (unpack_from('<Q',raw,value['at'])[0] & 0xffffffffff)==int(item['id']),'Float verification failed')
            item['values'][ed]=dict(value=value['value'],at=at,flatAt=value['at'])
    return rows


def analyze(root):
    root=game_root(root)
    pe=Image(root/'bin/x64/Cyberpunk2077.exe')
    records=json.loads((PLAN/'fresh-records.json').read_bytes())
    trace=json.loads((PLAN/'trace-records.json').read_bytes())['catalogs'][CAT]
    need(records['snapshot']==trace['snapshot'] and records['build']==BUILD,'Cache evidence changed')
    types={k:typed_lookup(pe,k,at) for k,at in GETTERS.items()}
    pe.check(0x157f376,'33c0 498906 49894608')
    fields=field_path(pe)
    fences=squad(pe,types['SquadFenceBase'])
    direct=direct_reads(pe,root,records)
    rows=[]
    byID={r['id']:r for r in records['editions']['ep1']['rows']}
    for x in trace['editions']['ep1']['rows']:
        y=byID[x['key']]
        need(x['name']==y['name'] and x['kind'] in types and x['uses']==y['uses'],'Typed class mismatch')
        rows.append(dict(id=y['id'],name=y['name'],candidate=x['kind'],getter=types[x['kind']]['name'],
                         classPrefix=x['classPrefix'],uses=y['uses'],fields=y['fields']))
    n=Counter(r['name'].split('.')[0] for r in rows)
    need(len(rows)==24 and sum(x['uses'] for x in rows)==57,'Record population changed')
    return dict(catalog=CAT,build=BUILD,snapshot=records['snapshot'],exeSha256=EXE_SHA,
                evidence='Static inspection of selected 2.51 x64 code and field data. Addresses are image-relative. '
                'No game execution, no dynamic record inventory and no proof a particular branch runs.',
                counts=dict(instructionChecks=pe.checks,classes=len(types),sharedIds=len(rows),byPrefix=n,
                            explicitFields=len(direct),squadAccessors=sum(len(x['methods']) for x in fences)),
                classFieldPath=fields,directFields=direct,recordPath=dict(lookup='0x157f2f0',miss='0x157f376',
                    result='The typed lookup returns an empty handle on a missing entry or incompatible class. '
                           'This differs from looking up a field by its own key.',types=types),
                squadFields=fences,targets=rows)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path,nargs='?',default=fresh_root())
    p.add_argument('--check',action='store_true')
    args=p.parse_args()
    result=analyze(args.root)
    if args.check:
        need(result==json.loads(DEST.read_bytes()),'Native lookup evidence changed')
    else:
        DEST.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8',newline='\n')
    print(result['counts'])
