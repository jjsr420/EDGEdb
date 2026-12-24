"""Cross-check structural access against the two immutable header snapshots."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from edgedb.query import Reader
from edgedb.receipts import save_receipt
from edgedb.storage import current, HOME, ROOT, open_readonly
from edgedb.structures import structure, bindings, variant, publication, Objects

VENDOR='depot:16981794023684367237'
APPEARANCE='depot:6983223067121973451'
GLASS='depot:9803108648990846434'
BLOCK='depot:539214763179621144'


def check(condition, message):
    if not condition:
        raise ValueError(message)


def audit(name):
    path=current(HOME,name)
    with Reader(path) as reader:
        folder,stats=publication(HOME,name,reader.info['snapshot'])
        check(folder and stats['media']['checked']==stats['other'],'Missing container results')
        check(stats['decoded']+stats['other']==stats['checked']==reader.info['rows'],'Coverage mismatch')
        # Each sidecar lookup is by the digest of the exact first segment.
        with closing(sqlite3.connect((folder/'index.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
            db.execute('ATTACH DATABASE ? AS stock',(path.as_uri()+'?mode=ro&immutable=1',))
            unmatched=db.execute("""SELECT i.k, i.sid, i.ordinal, i.imports-r.bound FROM stock.inspections i
                LEFT JOIN records r ON r.sha=i.sha WHERE i.status='decoded'
                AND (r.sha IS NULL OR r.bound<>i.imports)""").fetchall()
        check(len(unmatched)==1 and unmatched[0][0]==GLASS and unmatched[0][-1]==1,'Recheck field coverage')
        glass=structure(reader,HOME,GLASS)
        check(glass['embedded']==[dict(importIndex=7,chunk=1,pathHash='0')],'Unexpected embedded index')
        check(glass['chunks'][1]['type']=='CBitmapTexture','Expected embedded texture')
        check(not bindings(reader,HOME,f'embedded:{unmatched[0][1]}:{unmatched[0][2]}:7')['matches'],
              'Invented a material property')
        block=structure(reader,HOME,BLOCK)
        check(not block['available'] and len(block['copies'])==2,'Silently chose a duplicate')
        copies=[]
        for copy in block['copies']:
            args=dict(sid=copy['sid'],ordinal=copy['ordinal'])
            check(copy['bound']==copy['imports'] and copy['fields']>480000,'Truncated sector array')
            last=structure(reader,HOME,BLOCK,fieldOffset=copy['fields']-10,**args)
            tail=last['fields'][-1]
            hit=structure(reader,HOME,BLOCK,byteOffset=tail['offset'],**args)
            check(hit['fields'][-1]==tail and hit['nextFieldOffset'] is None,'Failed last field jump')
            copies.append(dict(**args,fields=copy['fields'],bound=copy['bound'],last=tail['path']))
        choice=variant(reader,HOME,VENDOR,'vendors_ma_vendor_ma_05')
        check(choice['status']=='exact' and choice['target']==APPEARANCE and choice['chunk']==97,
              'Variant did not follow the exact name')
        check(variant(reader,HOME,VENDOR,'unknown test appearance')['status']=='missing','Variant fallback')
        vendor=structure(reader,HOME,VENDOR)
        targets=[r for r in vendor['variants'] if r.get('target')==APPEARANCE]
        actual=[]
        cursor=None
        while True:
            result=bindings(reader,HOME,APPEARANCE,cursor)
            actual.extend((f['path'],f['offset']) for f in result['matches'] if f['source']==VENDOR and not f['package'])
            cursor=result['nextCursor']
            if not cursor:
                break
        check(len(targets)==85 and all((v['path'],v['offset']) in actual for v in targets),'Reverse binding loss')
        # Read an object and a field from every root family, including unknown path IDs.
        classes={}
        with closing(open_readonly(folder/'index.sqlite')) as index:
            for rec in index.execute('SELECT root, min(sha) AS sha FROM records GROUP BY root'):
                objects=Objects(folder,index,rec)
                root=objects.objects[0]
                first=objects.field_page(0,0,None)[0]
                check(root[0]==rec['root'] and bool(first)==bool(root[7]),'Root field read failed')
                classes[root[0]]=root[7]
        check(len(classes)==stats['roots'],'Unaccounted root type')
        return dict(catalog=name,snapshot=reader.info['snapshot'],generation=stats['generation'],
                    rootsRead=len(classes),physicalEntries=stats['checked'],objects=stats['chunks'],
                    fields=stats['fields'],matchedSlots=stats['bound'],slotTotal=stats['imports'],
                    unbound=dict(resource=GLASS,slot=7,object=1,type='CBitmapTexture',
                                 evidence='Embedded table only. No matching resource field.'),
                    streamingBlocks=copies,exactVariant=choice['chunk'],verifiedVendorRoutes=len(targets))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='recompute and compare without writing')
    args=parser.parse_args()
    evidence=[audit(name) for name in ('stock25','stock251')]
    text=json.dumps(evidence,indent=2)+'\n'
    save_receipt(ROOT/'planning/structure-checks.json',text,check=args.check)
    print('planning/structure-checks.json matches.' if args.check else text)
