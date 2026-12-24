"""Audit unresolved CMesh choices and verify sample source fields and placement counts."""
import argparse
from collections import Counter,defaultdict
from contextlib import closing
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.receipts import save_receipt
from edgedb.storage import HOME,current,open_readonly
from edgedb.structures import Objects
from edgedb.sector_nodes import read_nodes
from edgedb.names import depot_id
sys.path.insert(0,str(Path(__file__).resolve().parent))
from sector_looks import role_name,require,BASE


def audit(cat,db,m,idx,catalog,folder):
    stats=Counter()
    roles=Counter()
    selection=defaultdict(Counter)
    examples={}
    with closing(open_readonly(current(HOME,cat))) as source:
        for status,r in catalog['examples'].items():
            sid,ordinal,chunk=r['sid'],r['ordinal'],r['chunk']
            sha=source.execute('SELECT sha FROM inspections WHERE sid=? AND ordinal=?',(sid,ordinal)).fetchone()
            obj=Objects(folder,idx,sha)
            fields=list(obj.fields(chunk))
            require(role_name(r['field'],fields)==(r['appearance'],r['appearanceAt']),'Appearance readback mismatch')
            slots=[row[-1] for row in fields if row[0]==r['field'] and row[2]==r['at'] and row[4]=='import']
            require(len(slots)==1,'Source field absent')
            hit=source.execute("""SELECT dst,guard FROM edges WHERE src=? AND sid=? AND ordinal=? AND pos=? AND label='h'""",
                               (r['k'],sid,ordinal,slots[0])).fetchone()
            require(hit[0]==r['mesh'],'Import target mismatch')
            if r['embedded'] is not None:
                require('depot:'+depot_id(json.loads(hit[1])[0])==r['depot'] and
                        obj.objects[r['embedded']][0]=='CMesh','Embedded target mismatch')
            page=read_nodes(HOME,cat,catalog['snapshot'],sid,ordinal,chunk=chunk)
            require(page['total']==r['placements'] and page['rows'][0]['chunk']==chunk,'Placement readback mismatch')
            examples[status]=dict(mesh=r['mesh'],owner=chunk,sid=sid,ordinal=ordinal,placements=r['placements'],
                                  firstPlacement=page['rows'][0]['index'])
    for k,name,role,status,n in db.execute("""SELECT mesh,appearance,owner,lookState,count(*) FROM refs
                         WHERE catalog=? AND lookState IN ('unmatched','multipleProviders')
                         GROUP BY mesh,appearance,owner,lookState""",(cat,)):
        providers=[bid for bid, in m.execute("SELECT bid FROM file WHERE catalog=? AND root='CMesh' AND k=?",(cat,k))]
        names=[[row[0] for row in m.execute('SELECT name FROM look WHERE bid=? AND mesh=0',(bid,))] for bid in providers]
        if status=='unmatched':
            require(len(providers)==1 and name not in names[0],'Invalid unmatched name')
            roles[role]+=n
            key=('soleUnnamed' if names[0]==[None] else 'soleOtherName' if len(names[0])==1 else
                 'noLooks' if not names[0] else 'multipleOtherLooks')
        else:
            require(len(providers)>1,'Missing duplicate providers')
            hits=[c.count(name) for c in names]
            key=('allOneNameMatch' if all(x==1 for x in hits) else 'someNameMatch' if any(hits) else 'noneMatch')
        stats[status]+=n
        selection[status][key]+=n
    require(all(catalog['states'][name]==value for name,value in stats.items()),'Unmatched records differ')
    return dict(snapshot=catalog['snapshot'],readback=examples,unmatchedByOwner=roles,classification=selection)


def main(check=False):
    manifest=json.loads((ROOT/'planning/sector-looks.json').read_text('utf8'))
    folder=BASE/manifest['generation']
    out=dict(generation=manifest['generation'],catalogs={},limits='A sole unnamed look is a candidate. '
             'Matching appearance names in different providers do not establish the active copy.')
    with closing(open_readonly(BASE/'sector-looks.sqlite')) as db,closing(open_readonly(BASE/'materials.sqlite')) as m,\
         closing(open_readonly(folder/'index.sqlite')) as idx:
        for cat,record in manifest['catalogs'].items():
            for source in (db,m):
                markers=dict(source.execute('SELECT * FROM metadata'))
                require(markers['generation']==manifest['generation'] and markers[cat]==record['snapshot'],'Stale builds')
            out['catalogs'][cat]=audit(cat,db,m,idx,record,folder)
            print(cat,out['catalogs'][cat]['classification'])
    save_receipt(ROOT/'planning/sector-look-checks.json',json.dumps(out,indent=2)+'\n',check=check)
    if check: print('planning/sector-look-checks.json matches.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='recompute and compare without writing')
    main(check=parser.parse_args().check)
