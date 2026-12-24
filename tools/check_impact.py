"""Exercise real material routes and recount mask bits and inherited references at all named looks."""
import argparse
from collections import Counter
from contextlib import closing
from functools import lru_cache
import sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.impact_join import BASE, require
from edgedb.receipts import save_receipt
from edgedb.storage import HOME,open_readonly,current
from edgedb.impact import impact,mask_state
from edgedb.query import Reader


def count_routes(d,m,reader,cat):
    q=m.execute
    pins=dict(q('SELECT * FROM metadata'))
    require(pins[cat]==reader.info['snapshot']==dict(d.execute('SELECT * FROM metadata'))[cat],'Stale catalog')
    with closing(open_readonly(BASE/pins['generation']/'index.sqlite')) as idx:
        classes={sha:cls for sha,cls in idx.execute("SELECT sha,root FROM records WHERE root IN ('CBitmapTexture','CCubeTexture','CTextureArray','Multilayer_Mask')")}
    leaves={k:classes[sha] for k,sha in reader.db.execute('SELECT k,sha FROM inspections') if sha in classes}
    parents={}
    for k,bid in q("SELECT k,bid FROM file WHERE catalog=? AND root IN ('CMaterialInstance','Multilayer_Setup','Multilayer_LayerTemplate')",(cat,)):
        parents[k]=bid if parents.get(k,bid)==bid else None
    follow={'CMaterialInstance','Multilayer_Setup','Multilayer_LayerTemplate'}
    @lru_cache(65536)
    def fields(bid,obj):
        return q('SELECT field,target,embedded FROM flow WHERE bid=? AND owner=?',(bid,obj)).fetchall()
    @lru_cache(65536)
    def keys(bid,obj):
        return frozenset(k for k, in q("SELECT name FROM atom WHERE bid=? AND owner=?",(bid,obj)) if '.' not in k)
    @lru_cache(65536)
    def embedded(bid,obj):
        row=q('SELECT kind FROM resource WHERE bid=? AND obj=?',(bid,obj)).fetchone()
        return row[0] if row else None
    @lru_cache(100000)
    def reach(bid,obj,claimed=frozenset(),depth=0):
        mask=0
        if depth>=12:
            return 8
        for field,t,local in fields(bid,obj):
            if field.startswith('values[') and field.partition('].')[2] in claimed:
                continue
            kind=embedded(bid,local) if local is not None else leaves.get(t)
            if kind in ('CBitmapTexture','CCubeTexture','CTextureArray'):
                mask|=1
            elif kind=='Multilayer_Mask':
                mask|=2
            elif (local is not None and kind in follow) or (local is None and t in parents):
                if local is None and parents[t] is None:
                    mask|=4
                    continue
                inherited=claimed|keys(bid,obj) if field=='baseMaterial' else frozenset()
                mask|=reach(bid if local is not None else parents[t],local if local is not None else 0,inherited,depth+1)
        return mask
    @lru_cache(65000)
    def slots(bid,obj,look):
        return q("""SELECT p.seq,t.owner FROM part p INDEXED BY by_part
        LEFT JOIN material t INDEXED BY by_material ON p.bid=t.bid AND t.mesh=? AND p.entry=t.entry
        WHERE p.bid=? AND p.look=?""",(obj,bid,look)).fetchall()
    results=Counter()
    for bid,obj,look,mask in d.execute("SELECT meshBid,meshObj,look,mask FROM route WHERE catalog=? AND selection='exact'",(cat,)):
        results['routes']+=1
        potential=0
        clear=0
        entries=slots(bid,obj,look)
        results['slots']+=len(entries)
        if not entries:
            results['noSlots']+=1
        for pos,owner in entries:
            state=mask_state(mask,pos)
            results[state]+=1
            if owner is None:
                results['noMaterial']+=1
                continue
            flags=reach(bid,owner)
            if state=='clear':
                clear|=flags
            else:
                potential|=flags
        results['textureCandidates']+=bool(potential&1)
        results['layerMaskCandidates']+=bool(potential&2)
        results['textureOnlyOnClearBits']+=bool(clear&1 and not potential&1)
        results['layerMaskOnlyOnClearBits']+=bool(clear&2 and not potential&2)
        results['differentParentCopies']+=bool((potential|clear)&4)
        results['depthLimited']+=bool((potential|clear)&8)
    require(results['slots']==sum(results[k] for k in ('set','clear','unknown')),'Slot mismatch')
    return dict(results)


def verify(cat,stats,d,m):
    with Reader(current(HOME,cat)) as reader:
        def read(k,g,**kwargs):
            return impact(reader,HOME,k,group=g,**kwargs)['rows']
        choice,=read('16981794023684367237','choices',name='vendors_ma_vendor_ma_05')
        require(choice['status']=='exact' and choice['definition']==97,'Incorrect template selection')
        parts=read(choice['target'],'components',chunk=97,sid=choice['targetSid'],ordinal=choice['targetOrdinal'])
        head,=[r for r in parts if r['obj']==8]
        require(head['lookName']=='01_ca_pale' and head['selection']=='exact','Head look mismatch')
        full,=[r for r in parts if r['obj']==16]
        require(full['mask']=='18446726541682423815','Lost mask precision')
        item=read(head['mesh'],'materials',name=head['lookName'])[0]
        field,=[r for r in item['layers'][0]['fields'] if r['field'].endswith('.Albedo')]
        sources=read(field['target'],'sources')
        require(any(r['k']==head['mesh'] and r['at']==field['offset'] and any(
                v['look']==item['chunk'] and v['seq']==item['seq'] for v in r['materials']) for r in sources),'Lost reverse material')
        require(any(r['k']==choice['target'] and r['chunk']==97 and r['obj']==8 for r in
                    read(head['mesh'],'users',name=head['lookName'])),'Lost component')
        require(any('Albedo' in v['repeatedNames'] for v in item['layers']),'Missing parent override')
        sector=read('1961087418045105513','sectors')[0]
        require(sector['placements']>0,'No sector placement')
        require(read('3811412219843576991','cooked'),'Missing cooked references')
        require(read(choice['target'],'attachments',chunk=97),'Missing attachment')
        require(read('10012770942481960097','overrides'),'Missing overrides')
        route=count_routes(d,m,reader,cat)
        require(stats['matchedLooks']==route['routes'],'Incomplete mesh routes')
        return dict(snapshot=reader.info['snapshot'],counts=route,example=dict(choice=choice,head=head,slot=item,
                    albedo=field,bodyMask=full['mask'],sector=sector))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='recompute and compare without writing')
    args=parser.parse_args()
    report=json.loads((ROOT/'planning/impact.json').read_text('utf8'))
    output=dict(generation=report['generation'],version='impact-checks-1',catalogs={},
        limits='The mask is compared by ordinal against the mesh material slots. Clear bits are separated, omitted masks retained. Resource reach is structural, with closer material parameters taking precedence by exact name. Rendering remains unverified.')
    with closing(open_readonly(BASE/'impact.sqlite')) as d,closing(open_readonly(BASE/'materials.sqlite')) as m:
        for cat,v in report['catalogs'].items():
            output['catalogs'][cat]=verify(cat,v['counts'],d,m)
            print(cat,output['catalogs'][cat]['counts'],flush=True)
    dest=ROOT/'planning/impact-checks.json'
    save_receipt(dest,json.dumps(output,indent=2)+'\n',check=args.check)
    if args.check: print('planning/impact-checks.json matches.')
