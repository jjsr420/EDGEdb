"""Identify the stock table behind the 2.51 resource loader's optional key swap."""
from collections import Counter
from contextlib import closing
from pathlib import Path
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
DEST=PLAN/'re-redirects.json'
SWAPS=r'base\censorship_swap_list.csv'


def native():
    pe=Image(game_root(GAME)/'bin/x64/Cyberpunk2077.exe')
    # Instruction sites reviewed offline using dumpbin /disasm:nobytes.
    checks={
        # The same global loader, internal object +48 and optional table +90.
        0x387f27a:'488905a72b6c01',0x35615a:'4533ff',0x3561cd:'4c89b8900000004489b898000000',
        0x3561eb:'4c894e48',0x356522:'488b494833ed48896c2440488b17',
        0x356413:'498bb6900000004533ed4885f67459',0x356466:'443b7e0c740b488b4610418bcf488b1cc8',
        0x356484:'498b8e88000000488d5424204c8bc3488b01ff5030',
        # Compare masks, build, acquire lock and swap the pointer.
        0x3832186:'8b1d64aa7c013b1d6623ea010f84d9000000',0x38321a7:'8bd3',
        0x38321b3:'488b056efc7001891d3823ea01488b7048488d8e9b000000',
        0x38321d0:'488b9e90000000488b44243048898690000000',
        0x3831e14:'4533e4448bf24c89214c8bf985d20f843a030000',
        0x38318bb:'488b0d660571014c8d45d0',0x38318ef:'4c894dd0',
        # Read column 2 as a reason, require intersection, convert columns 0 and 1 to keys.
        0x3831eda:'488b43508bcf4803c9488b14c88b42544883c240',0x3831f20:'4185c60f84fc000000',
        0x3831f3f:'488b14c88b4214',0x3831f90:'488b0cf08b41344883c120',
        0x3831fd1:'488d5567488d4d87',0x3831fde:'488d5577488d4d97',
        0x3832036:'4585c90f84e8000000',0x38320a2:'3b7d93740d488b45978bcf488b0cc848890e',
        0x3831a3e:'85c0740e48ffc3ffc73bfd72e5',0x3831a50:'83ffff',0x3831a5a:'8bde488bc60f95c3',
        # Path separators and 64-bit FNV-1a over the normalized ASCII characters.
        0x355bf1:'c6075c',0x355c1b:'48bb25232284e49cf2cb',0x355c38:'49b8b301000000010000',
        0x355c50:'480fbe01488d49014833d8490fafd84883ea0175eb',0x355c8a:'49891e'}
    for addr,op in checks.items():
        pe.check(addr,op)
    calls={0x387f238:0x356130,0x356530:0x356380,0x35643f:0x381da0,
           0x38321ae:0x3831e00,0x38321cb:0x379b980,0x3831e34:0x3831820,0x38318f3:0x356500,
           0x3831f1b:0x38319c0,0x3831f79:0x355b40,0x3831fcc:0x355b40,
           0x3831fd9:0x306270,0x3831fe6:0x306270,0x383207f:0x381da0}
    for at,dest in calls.items():
        pe.call(at,dest)
    for at in (0x387f27a,0x38321b3,0x38318bb):
        need(pe.relative(at,7)==0x4f41e28,'Loader global changed')
    pe.text(0x383183d,SWAPS)
    pe.text(0x38319de,'nudity')
    return dict(checkedInstructions=pe.checks,sites=[hex(a) for a in checks],
        calls={hex(a):hex(b) for a,b in calls.items()},loaderGlobal='0x4f41e28',
        swapFileLiteral='0x383183d',reasonBitOne='0x38319de',write='0x38321dc',read='0x356413')


def key(path):
    # Exact reviewed inputs only. No attempt to generalize to arbitrary path syntax.
    path=path.replace('/','\\')
    need(path and path.isascii() and path.lower()==path and not path.startswith('\\')
         and '\\\\' not in path and '"' not in path and "'" not in path,'Unreviewed path format')
    return 'depot:'+depot_id(path)


def build():
    pe=native()
    trace=json.loads((PLAN/'trace-donor.json').read_bytes())['catalogs'][CAT]
    dbpath=current(HOME,CAT)
    pub=json.loads((STORE/'current.json').read_bytes())
    need(dbpath.stem==CAT+'-'+trace['snapshot'] and pub['catalogs'][CAT]['snapshot']==trace['snapshot'],
         'Wrong stock publication')
    folder=STORE/pub['generation']
    with closing(open_readonly(dbpath)) as db, closing(open_readonly(folder/'index.sqlite')) as ix, \
            closing(open_readonly(STORE/'repair-refs.sqlite')) as gaps, closing(open_readonly(STORE/'packages.sqlite')) as pkg:
        table,=db.execute('''SELECT i.sid,i.ordinal,i.k,i.sha,s.name FROM providers p
            JOIN inspections i ON i.sid=p.sid AND i.ordinal=p.ordinal AND p.k=i.k
            JOIN sources s ON s.id=p.sid WHERE p.k=?''',(key(SWAPS),))
        need(table['sha']=='58dae591d3d2dd7e0e1c0267c686c3f14bb1a68c623264eca40cf5043bf2dea3',
             'Different table')
        obj=Objects(folder,ix,table)
        f={x[0]:x for x in obj.fields(0)}
        columns=[f[f'headers[{n}]'][5] for n in range(3)]
        need(obj.objects[0][0]=='C2dArray' and f['cookingPlatform'][5]=='PLATFORM_PC' and
            columns==['From Path','To Path','Reasons'] and f['data'][5]=='220','Unexpected schema')
        rows=[]
        for n in range(int(f['data'][5])):
            field=f'data[{n}]'
            need(f[field][5]=='3','Wrong column count')
            src,dst,reason=(f[f'{field}[{j}]'][5] for j in range(3))
            rows.append(dict(row=n,byte=f[field][2],source=key(src),destination=key(dst),reason=reason))
        sources={x['source'] for x in rows}
        targets={x['destination'] for x in rows}
        missing={k for k in sources|targets if not db.execute('SELECT 1 FROM providers WHERE k=?',(k,)).fetchone()}
        gapsByKey={k:uses for k,uses in gaps.execute('SELECT k,uses FROM gap WHERE cat=?',(CAT,))}
        donor=[dict(path=x['path'],key=x['key'],sourceRows=sum(a['source']==x['key'] for a in rows),
                    destinationRows=sum(a['destination']==x['key'] for a in rows)) for x in trace['rows']]
        need(len(donor)==12 and all(key(x['path'])==x['key'] and x['sourceRows']==x['destinationRows']==0
                                   for x in donor),'Donor overlap or changed donor')
        edges={k:db.execute('SELECT count(*) FROM edges WHERE dst=?',(k,)).fetchone()[0] for k in missing}
        packageImports=sum(pkg.execute('''SELECT count(*) FROM uses u JOIN packages p ON p.id=u.package
            JOIN owners o ON o.result=p.result WHERE u.target=? AND o.catalog=?''',
            (int(k[6:])-2**63,CAT)).fetchone()[0] for k in missing)
        overlaps=[]
        for row in rows:
            src,dst,n=row['source'],row['destination'],row['row']
            if src not in gapsByKey:
                continue
            slot,=gaps.execute('SELECT sid,ordinal,pos,byte FROM slot WHERE cat=? AND k=?',(CAT,src))
            owner=db.execute('''SELECT n.name FROM providers p JOIN names n ON p.k=n.k
                WHERE p.sid=? AND p.ordinal=? ORDER BY n.name LIMIT 1''',(slot['sid'],slot['ordinal'])).fetchone()[0]
            overlaps.append(dict(**row,fromPath=f[f'data[{n}][0]'][5],toPath=f[f'data[{n}][1]'][5],
                slot=dict(slot),owner=owner,sourceEdges=edges[src],destinationPresent=dst not in missing,
                destinationAlsoSource=dst in sources))
        need(len(gapsByKey)==26185 and len(overlaps)==2 and not targets.intersection(gapsByKey)
             and {x['source'] for x in overlaps}=={k for k,count in edges.items() if count}
             and all(not x['destinationPresent'] and not x['destinationAlsoSource'] for x in overlaps)
             and packageImports==0,'Different gap intersection')
        counts=dict(rows=len(rows),sources=len(sources),destinations=len(targets),donor=len(donor),
            donorHits=sum(x['sourceRows']+x['destinationRows'] for x in donor),gaps=len(gapsByKey),
            gapSources=len(sources.intersection(gapsByKey)),gapDestinations=len(targets.intersection(gapsByKey)),
            missingEndpoints=len(missing),packageUsesOfMissingEndpoints=packageImports,
            bothPresent=sum(x['source'] not in missing and x['destination'] not in missing for x in rows),
            bothAbsent=sum(x['source'] in missing and x['destination'] in missing for x in rows),
            onlySourcePresent=sum(x['source'] not in missing and x['destination'] in missing for x in rows),
            onlyDestinationPresent=sum(x['source'] in missing and x['destination'] not in missing for x in rows))
        return dict(schema='edgedb.re-redirects.v1',catalog=CAT,snapshot=trace['snapshot'],build=BUILD,
            exeSha256=EXE_SHA,native=pe,table=dict(**dict(table),path=SWAPS,columns=columns),
            counts=counts,donor=donor,overlaps=overlaps,reasons=Counter(x['reason'] for x in rows),
            rows=rows,limitations=['Every row included before filtering. No active settings inferred.',
                'The result covers the identified stock table only. Separate loaders and runtime changes remain untested.'])


if __name__=='__main__':
    data=build()
    if '--check' in sys.argv:
        need(json.loads(DEST.read_bytes())==data,'Redirect report mismatch')
    else:
        DEST.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    print(data['counts'])
