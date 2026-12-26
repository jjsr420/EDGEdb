"""Static 2.51 game-specific dodge-event dispatch and effect resource outcomes."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from struct import unpack
import json,sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.paths import fresh_root
from tools.re_record_lookup import CAT,BUILD,EXE_SHA,Image,game_root,need
from edgedb.storage import HOME,current,open_readonly
from edgedb.structures import Objects
from edgedb.names import depot_id

GAME=fresh_root()
PLAN=ROOT/'planning'
STORE=HOME/'structures'
DEST=PLAN/'re-dodges.json'


def native():
    # Relative addresses in the hash-pinned 2.51 image. These assertions replay
    # static observations from dumpbin /disasm:nobytes. No game code executes.
    pe=Image(game_root(GAME)/'bin/x64/Cyberpunk2077.exe')
    rows=[]
    def gate(name,checks=(),calls=(),pointers=(),literals=(),members=()):
        sites=[]
        for at,code in checks:
            pe.check(at,code)
            sites.append(hex(at))
        for at,to in calls:
            pe.call(at,to)
        for at,target in pointers:
            need(unpack('<Q',pe.read(at,8))[0]==0x140000000+target,'Wrong virtual callback')
        for at,label in literals:
            pe.text(at,label)
        fields={}
        for at,label,code,offset in members:
            pe.text(at,label)
            pe.check(code,'41b8'+offset.to_bytes(4,'little').hex())
            fields[label]=dict(nameAt=hex(at),offsetAt=hex(code),offset=hex(offset))
        rows.append(dict(step=name,positions=sites,calls={hex(a):hex(t) for a,t in calls},
            callbacks={hex(a):hex(t) for a,t in pointers},fields=fields))
    gate('Animation event type and event visitor',
        checks=[(0x183dcb0,'488b0b488d542420440fbe4314488b01ff90e8000000'),
                (0x994d00,'488b024c8bc2488bd1498bc848ff6050')],
        literals=[(0x990bf6,'animAnimEvent_Effect')],
        members=[(0x990e30,'effectName',0x990e79,0x40)],
        pointers=[(0x44e7b60+0xd8,0x9954e0),(0x44e8cb0+0xe8,0x994d00),(0x46a8ca8+0x50,0x1836cb0)])
    for at,dest in [(0x990c43,0x44e7b60),(0x99551b,0x44e8cb0),(0x183dc29,0x46a8ca8),
                    (0x16e0ed2,0x467e598),(0x172b8c4,0x1728f30)]:
        need(pe.lea(at)==dest,'Different dispatch table')
    gate('Nonzero effectName copied to spawn event with zero randomized descriptor ID',
        checks=[(0x1836cc2,'488b4240488bd94885c00f8402010000'),(0x1836ce7,'48894507'),
                (0x1836cfa,'33f6'),(0x1836d01,'4889750f'),(0x1836d26,'488d5507'),
                (0x16e0f1f,'488b0248894168488b420848894170'),
                (0x1836d6b,'4885ff74300fb687560100002c063c017623'),(0x1836d8d,'488d8fd8000000'),
                (0x16dde9b,'4889355ea98e03'),(0x16ddd90,'488b0569aa8e03'),(0x172b8ac,'4c8b054dcf8903')],
        calls=[(0x1836d2d,0x16e0ea0),(0x1836d94,0x541ff0),(0x172b8d6,0x305960)],
        pointers=[(0x467e598,0x16ddd90)],literals=[(0x16dde26,'entSpawnEffectEvent')],
        members=[(0x16de277,'effectName',0x16de2c0,0x68),(0x16de3ce,'idForRandomizedEffect',0x16de41a,0x70)])
    gate('Spawner exact-name scan, conditional ID restriction, single choice and weighted alternatives',
        checks=[(0x1729226,'4d8b4570498bce498b5568'),(0x1728d62,'8b994c010000'),(0x1728d7f,'4c8b9940010000'),
                (0x1728d97,'4b8b0c194885c97406483951307408ffc0'),(0x1728da4,'7408ffc03bc372e4eb5f'),
                (0x1728dd0,'4939533075374183fa0874314d85c074064d3b4338751c'),(0x1728de7,'410fb68bb9000000'),
                (0x1728df9,'4e895cd428'),(0x1728e0d,'4183fa017555488b442430'),(0x1728e46,'0f84cb000000'),
                (0x1728e60,'488bc3e99a0000'),(0x1728f17,'488b842490000000ebe1'),
                (0x1728e68,'0f8692000000'),(0x1728ef4,'412bd14883c108493bc875e0'),(0x1728f00,'33c0')],
        calls=[(0x1729231,0x1728d50),(0x1728e5b,0x1728320),(0x1728e6e,0x37d1d40)],
        literals=[(0x172b186,'entEffectSpawnerComponent'),(0x172a33e,'entEffectDesc')],
        members=[(0x172b680,'effectDescs',0x172b6cc,0x140),(0x172a7c0,'effectName',0x172a809,0x30),
                 (0x172a670,'id',0x172a6b9,0x38),(0x172a8f0,'effect',0x172a939,0x40),
                 (0x172aabf,'compiledEffectInfo',0x172ab09,0x48),(0x172aeb0,'randomWeight',0x172aef9,0xb9)])
    gate('Missing descriptor or zero effect key exits. Effect key and compiled placement travel separately',
        checks=[(0x1729236,'4c8be04885c00f844608000048837840000f843b080000'),
                (0x17293f9,'498d542448'),(0x1729439,'498b442440'),
                (0x1729442,'48895424284c8d85f0000000488985f0000000488d542430488d45100f57c0488bce4889442420f30f7f85f8000000'),
                (0x1775d0f,'4c89442418'),(0x1775e56,'4c8b4540')],
        calls=[(0x1729471,0x1775d00),(0x1775df3,0x18d8740),(0x1775e81,0x1775660)])
    gate('Effect cache miss requests the full key. General resource lookup can consult a translation table',
        checks=[(0x1775678,'498b400833db'),(0x1775690,'4885c07470'),(0x1775705,'4d8b004d85c00f840c030000'),
                (0x18e8b36,'498bd8'),(0x18e8baf,'483959080f8416010000'),(0x18e8bff,'48895df7'),
                (0x356514,'498bf8488bda'),(0x35652d,'488b17'),(0x356399,'488bda'),
                (0x356413,'498bb6900000004533ed4885f67459'),(0x356466,'443b7e0c740b488b4610418bcf488b1cc8'),
                (0x35648b,'488d5424204c8bc3488b01ff5030'),(0x3564e9,'4885db48891e0f94c0')],
        calls=[(0x1775719,0x18e8b20),(0x18e8c03,0x356500),(0x356530,0x356380),(0x35643f,0x381da0)])
    gate('Empty lookup produces a nonzero status. Null or nonzero-status tokens produce an empty result',
        checks=[(0x35653a,'84c0740e440fb6c0'),(0x354d69,'410fb6f0'),(0x354dce,'400fb6d6488bcb'),
                (0x354347,'0fb6ea488bf9'),(0x354428,'40886f5c'),(0x18e8c08,'488b4da74038715c7569'),
                (0x18e8c8f,'49894608488975af49890e'),(0x177575f,'488bc64885c00f84b2020000385e5c0f85a9020000'),
                (0x1775a1d,'49891c2449895c2408'),(0x177583e,'8b465885c00f8469010000385e5c0f8560010000'),
                (0x177586e,'488b15a3368503'),(0x17eac97,'48893d7ae27d03')],
        calls=[(0x356545,0x354d50),(0x354dd5,0x354330),(0x17757fd,0x1776800),(0x1775878,0x3055d0)],
        literals=[(0x17eac1e,'worldEffect')])
    for branch,exitAt in [(0x1836ccc,0x1836dd4),(0x172923c,0x1729a88),(0x1729247,0x1729a88),
                          (0x177570b,0x1775a1d),(0x1775765,0x1775a1d),(0x177576e,0x1775a1d)]:
        need(pe.relative(branch,6)==exitAt,'Changed failure destination')
    return dict(steps=rows,checkedInstructions=pe.checks,translationTable='0x356413',emptyResult='0x1775a1d')


def fields(o,n):
    return {row[0]:row[5] for row in o.fields(n)}


def build():
    pe=native()
    trace=json.loads((PLAN/'trace-donor.json').read_bytes())['catalogs'][CAT]
    pilot=json.loads((PLAN/'p4-pilot.json').read_bytes())['catalogs'][CAT]
    path=current(HOME,CAT)
    need(path.stem==CAT+'-'+trace['snapshot'] and pilot['snapshot']==trace['snapshot'],'Snapshot mismatch')
    folder=STORE/json.loads((STORE/'current.json').read_bytes())['generation']
    smg=pilot['smg']
    targets={a['key']:a for a in trace['rows'] if a['path'].endswith('.effect')}
    other=trace['event']
    need(len(targets)==len(smg['events'])==9,'Expected nine dodge events')
    with closing(open_readonly(path)) as db, closing(open_readonly(folder/'index.sqlite')) as ix, \
            closing(open_readonly(STORE/'p4-chain.sqlite')) as v, closing(open_readonly(STORE/'packages.sqlite')) as pkg:
        def count(k):
            return db.execute('SELECT count(*) FROM providers WHERE k=?',(k,)).fetchone()[0]
        def resource(k,path):
            need(k=='depot:'+str(depot_id(path)),'Path and key disagree')
            return count(k)
        def inbound(k):
            edges=db.execute('SELECT count(*) FROM edges WHERE dst=?',(k,)).fetchone()[0]
            imports=pkg.execute('''SELECT count(*) FROM uses u JOIN packages p ON p.id=u.package
                JOIN owners o ON o.result=p.result WHERE u.target=? AND o.catalog=?''',
                (int(k[6:])-2**63,CAT)).fetchone()[0]
            return dict(incomingEdges=edges,packageImports=imports)
        grouped=defaultdict(dict)
        identities=defaultdict(set)
        templateIds=set()
        controls=[]
        for x in v.execute('''SELECT x.*,h.sid,h.ordinal,h.chunk,h.depot FROM visual x
                JOIN visualHost h ON h.pid=x.pid AND h.cat=? WHERE x.spawner='fx_kerenzikov'
                OR x.label LIKE 'kerenzikov_dodge%' OR x.label='kerenzikov' OR x.effect=?
                ORDER BY h.sid,h.ordinal,h.chunk,x.component,x.field''',(CAT,other['key'])):
            if x['label']=='kerenzikov':
                need(x['spawner']=='fx_npc_base','Unexpected general label')
                controls.append(dict(x))
                continue
            need(x['spawner']=='fx_kerenzikov' and x['effect'] in targets,'Unexpected dodge descriptor')
            key=x['sid'],x['ordinal'],x['chunk'],x['component']
            need(x['label'] not in grouped[key],'Ambiguous descriptor')
            grouped[key][x['label']]=x['effect']
            templateIds.add(x['depot'])
            identities[x['effect']].add((x['id'],x['field'],x['label']))
        need(len(controls)==2,'Unexpected generic controls')
        genericPath=r'base\fx\characters\npc\abilities\npc_ability_kerenzikov.effect'
        need(all(resource(x['effect'],genericPath) for x in controls),'Unresolved generic control')
        o=Objects(folder,ix,dict(sha=smg['events'][0]['sha']))
        rows=[]
        expected={}
        for e in smg['events']:
            entry=fields(o,e['entry'])
            animation=fields(o,int(entry['animation']))
            event=fields(o,e['object'])
            label=event['effectName']
            k=e['target']
            a=targets[k]
            example=a['example']
            need(e['sha']==smg['events'][0]['sha'] and e['key']==smg['key'] and
                 int(fields(o,int(entry['events']))[e['event']])==e['object'] and
                 o.objects[e['object']][0]=='animAnimEvent_Effect' and e['clip']==animation['name'] and
                 event['eventName']=='kerenzikov' and label==e['label']==example['label'],'Unexpected event')
            need(len(identities[k])==1 and resource(k,a['path'])==0,'Different mapping or provider')
            desc,field,mapped=next(iter(identities[k]))
            need(mapped==label and example['handle']==field and example['ruid']==other['ruid'] and
                 desc!=other['ruid'] and int(k[6:])!=0,'Descriptor or RUID mismatch')
            expected[label]=k
            rows.append(dict(key=k,path=a['path'],providers=0,clip=e['clip'],duration=float(animation['duration']),
                slot=e['slot'],event=e['event'],chunk=e['object'],eventName=event['eventName'],label=label,
                labelAt=e['labelAt'],descriptorId=desc,field=field,uses=len(grouped),example=example))
        need(len(expected)==len(set(expected.values()))==len(targets) and
             all(g==expected for g in grouped.values()),'Different spawner mapping')
        need((len(grouped),len(templateIds))==(1949,1938),'Unexpected host counts')
        need(resource(other['key'],other['name'])==1,'Unexpected particle control')
        reach=inbound(other['key'])
        need(not any(reach.values()),'Unnumbered effect now referenced')
        guards=[json.loads(x[0]) for x in db.execute("SELECT guard FROM edges WHERE src=? AND verb='embeds'",(other['key'],))]
        need(len(guards)==1 and json.loads(guards[0][3])[0]['chunk']==other['particleChunk'],'Embedded particle')
        fx=Objects(folder,ix,dict(sha=other['sha']))
        track=fields(fx,other['chunk'])
        particle=fields(fx,other['particleChunk'])
        emitter=fields(fx,int(particle['emitters[0]']))
        need(track['particleSystem']=='0' and track['ruid']==other['ruid'] and
             particle['cookingPlatform']=='PLATFORM_PC' and particle['emitters']=='1','Particle track mismatch')
        for imp in other['imports']:
            need(resource(imp['key'],imp['name'])==imp['providers']>0,'Different particle dependencies')
        particleInfo=dict(**other,**reach,embedded=guards[0][0],system=particle,
            maxParticles=int(emitter['maxParticles']),loops=int(emitter['emitterLoops']),
            drawer=fx.objects[int(emitter['particleDrawer'])][0],
            modules=[dict(type=fx.objects[int(emitter[f'modules[{i}]'])][0],
                     fields=fields(fx,int(emitter[f'modules[{i}]']))) for i in range(int(emitter['modules']))],
            material=fields(fx,int(emitter['localMaterialInstance'])))
        return dict(schema='edgedb.re-dodges.v1',catalog=CAT,snapshot=trace['snapshot'],build=BUILD,
            exeSha256=EXE_SHA,native=pe,source={k:smg['events'][0][k] for k in ('sid','ordinal','sha','key')}|
            dict(name=smg['name']),counts=dict(targets=len(targets),events=len(rows),spawners=len(grouped),
                templates=len(templateIds),uses=sum(r['uses'] for r in rows),providers=0,generic=len(controls),
                checkedInstructions=pe['checkedInstructions']),rows=rows,genericPath=genericPath,
            generic=controls,particle=particleInfo,limitations=[
                'Dispatch requires an eligible recipient and event delivery. Actual playback is unknown.',
                'The general loader can translate keys. No runtime translation table or cache was observed.',
                'An empty handle follows the checked failure branch only. Pending requests are separate.'])


if __name__=='__main__':
    report=build()
    if '--check' in sys.argv:
        need(json.loads(DEST.read_bytes())==report,'Dodge report mismatch')
    else:
        DEST.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8',newline='\n')
    print(report['counts'])
