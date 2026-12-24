"""Reconcile physical coverage with the generic reader and compare named material overrides."""
from collections import Counter,defaultdict
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.impact_join import BASE,require,read_info_for,HOME,current,open_readonly

def measure(cat,m):
    print('scanning',cat,flush=True)
    snapshot=read_info_for(cat)
    require(dict(m.execute('SELECT * FROM metadata'))[cat]==snapshot,'Snapshot mismatch')
    n=Counter()
    mult=Counter()
    providers=defaultdict(list)
    for k,bid,cls in m.execute('SELECT k,bid,root FROM file WHERE catalog=?',(cat,)):
        mult[bid]+=1
        providers[k].append(bid)
        n[cls]+=1
    baseline=json.loads((ROOT/'planning/structures.json').read_text('utf8'))['catalogs'][cat]
    for r in baseline['classes']:
        if r['root'] in ('CMesh','CMaterialInstance','animRig','appearanceAppearanceResource','entEntityTemplate',
                       'Multilayer_Setup','Multilayer_LayerTemplate','Multilayer_Mask','CMaterialTemplate','worldStreamingSectorInplaceContent'):
            if r['root']=='Multilayer_Mask':
                n['maskProviders']=r['decoded']
            else:
                require(r['decoded']==n[r['root']],'Physical count mismatch '+r['root'])
    for bid,v in m.execute('SELECT bid,counts FROM audit'):
        if bid in mult:
            for k,count in json.loads(v).items():
                n[k]+=count*mult[bid]
    require(n['problem']==0,'Nested material read error')
    with closing(open_readonly(BASE/dict(m.execute('SELECT * FROM metadata'))['generation']/'index.sqlite')) as idx:
        classes={sha:kind for sha,kind in idx.execute('SELECT sha,root FROM records WHERE root IN ("CBitmapTexture","Multilayer_Mask","CTextureArray","CCubeTexture","CMaterialInstance")')}
    with closing(open_readonly(current(HOME,cat))) as db:
        types={k:classes[sha] for k,sha in db.execute("SELECT k,sha FROM inspections WHERE status='decoded'") if sha in classes}
    embedded={(bid,obj):kind for bid,obj,kind in m.execute("SELECT bid,obj,kind FROM resource WHERE localKey IS NOT NULL AND kind IN ('CMaterialInstance','CBitmapTexture','Multilayer_Mask','CTextureArray','CCubeTexture')") if bid in mult}
    print(cat,'material fields',flush=True)
    @lru_cache(32000)
    def names(bid,obj):
        return {k for k, in m.execute('SELECT name FROM atom WHERE bid=? AND owner=?',(bid,obj)) if '.' not in k}
    sample=None
    for bid,owner,field,target,at,local in m.execute('SELECT * FROM flow'):
        copies=mult.get(bid,0)
        if not copies:
            continue
        kind=embedded.get((bid,local)) if local is not None else types.get(target)
        if kind=='Multilayer_Mask':
            n['maskFields']+=copies
        if kind in ('CBitmapTexture','CCubeTexture','CTextureArray'):
            n['textureFields']+=copies
        if field=='baseMaterial':
            n['baseMaterialFields']+=copies
            if kind!='CMaterialInstance':
                continue
            n['instanceBaseFields']+=copies
            if local is not None:
                parent=(bid,local)
            elif len(set(providers.get(target,[])))==1:
                if len(providers[target])>1:
                    n['identicalBaseCopies']+=copies
                parent=(providers[target][0],0)
            else:
                n['multipleBases']+=copies
                continue
            inherited=names(*parent)
            child=names(bid,owner)
            match=inherited & child
            if match:
                n['sameNameOverrides']+=copies
                n['repeatedParameters']+=copies*len(match)
                if not sample and owner<0:
                    f=m.execute('SELECT k,sid,ordinal FROM file INDEXED BY physical WHERE bid=? AND catalog=?',(bid,cat)).fetchone()
                    sample=dict(key=f[0],sid=f[1],ordinal=f[2],owner=owner,target=target,parameters=sorted(match),offset=at)
            if inherited-child:
                n['baseOnlyNames']+=copies
            n['comparedBases']+=copies
    for bid,mode,num in m.execute('SELECT bid,kind,count(*) FROM material GROUP BY bid,kind'):
        n[mode]+=mult[bid]*num
    for bid, in m.execute("SELECT bid FROM part WHERE state!='exact'"):
        n['unmatched']+=mult[bid]
    n.update(meshFiles=n['CMesh'],meshLooks=n['look'],materialEntries=n['material'],materialSlots=n['part'],
             matchedSlots=n['part']-n['unmatched'],appearanceChoices=n['choice'],materialFields=n['flow'])
    require(n['material']==n['buffer']+n['preload']+n['external'],'Unknown material location')
    print(cat,dict(n),flush=True)
    return dict(snapshot=snapshot,counts=dict(n),overrideExample=sample)

def summarize(cat,entry,d):
    require(dict(d.execute('SELECT * FROM metadata'))[cat]==entry['snapshot'],'Stale impact data')
    n=entry['counts']
    def groups(table,col,where='1'):
        return dict(d.execute(f'SELECT {col},count(*) FROM {table} WHERE catalog=? AND {where} GROUP BY {col}',(cat,)))
    variants=groups('selection','status')
    require(sum(variants.values())==n['appearanceChoices'],'Variant total')
    overrides=groups('partOverride','status')
    looks=groups('route','selection')
    skeleton=groups('route','boneStatus')
    sockets=groups('socket','status')
    masks,zero,omitted=d.execute('SELECT count(mask),sum(mask="0"),sum(lookName IS NULL OR lookName="") FROM route WHERE catalog=?',(cat,)).fetchone()
    raw=groups('route','origin')
    n.update(exactChoices=variants.get('exact',0),partOverrides=sum(overrides.values()),matchedOverrides=overrides.get('exact',0),
             componentMeshes=sum(looks.values()),namedLooks=sum(looks.values())-omitted,matchedLooks=looks.get('exact',0),
             explicitMasks=masks,zeroMasks=zero,checkedSkeletons=skeleton.get('subset',0)+skeleton.get('missing names',0),
             subsetSkeletons=skeleton.get('subset',0),slotReferences=sum(sockets.values()),matchedSlotsByName=sockets.get('exact',0))
    require(sum(skeleton.values())==sum(looks.values()),'Unreconciled routes')
    print(cat,variants,overrides,looks,skeleton,sockets,raw,flush=True)
    entry.update(variantStatus=variants,partStatus=overrides,meshSelections=looks,skeletons=skeleton,attachments=sockets,origins=raw)

def main():
    with closing(open_readonly(BASE/'materials.sqlite')) as m:
        out=dict(version='impact-1',generation=dict(m.execute('SELECT * FROM metadata'))['generation'],catalogs={})
        temp=BASE/'material-totals.json'
        if '--reuse' in sys.argv:
            out=json.loads(temp.read_text('utf8'))
        else:
            for cat in ('stock25','stock251'):
                out['catalogs'][cat]=measure(cat,m)
            temp.write_text(json.dumps(out,indent=2),'utf8')
    with closing(open_readonly(BASE/'impact.sqlite')) as d:
        require(dict(d.execute('SELECT * FROM metadata'))['generation']==out['generation'],'Generation mismatch')
        for cat,entry in out['catalogs'].items():
            summarize(cat,entry,d)
    out['scope']='Physical copies and recorded references. Component routes include named part overrides. Bone-name containment and matching parameter names do not verify deformation, shader evaluation or visibility.'
    dest=ROOT/'planning/impact.json'
    stage=dest.with_suffix('.tmp')
    stage.write_text(json.dumps(out,indent=2)+'\n','utf8')
    stage.replace(dest)
if __name__=='__main__':
    main()
