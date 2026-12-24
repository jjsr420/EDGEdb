"""Exercise the roadmap's four P3 exit tests against the published stock indexes."""
import argparse
import json,sys
from contextlib import closing
from collections import Counter,defaultdict
from pathlib import Path
from hashlib import sha256
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.p3_contexts import BASE,open_readonly,unpack,require
from edgedb.receipts import save_receipt,sha256_file
from edgedb.storage import HOME,published
from edgedb.service import dispatch
from edgedb.texture import changes,GROUPS
from edgedb.impact import attach
from edgedb.query import Reader
from tools.investigations import safe_ids
from tools import check_structure_pilot

TEX='depot:15813593587299879045'
CRATE='depot:15226375281123867518'
APP='depot:56657985273345661'
SOURCES=('structure-checks.json','structure-pilot.json','impact-checks.json','sector-look-checks.json',
         'workspots.json','impact.json','sector-looks.json')


def inputs_manifest():
    return {name:dict(file=name,sha256=sha256_file(ROOT/'planning'/name)) for name in SOURCES}


def independent(db,cat):
    """Go forward from physical choices. Use original mesh, component and render rows without the reverse graph."""
    q=db.execute
    selections=defaultdict(list)
    seen=Counter()
    for s,o,k,name,status,ts,to,ch in q('select sid,ordinal,k,name,status,targetSid,targetOrdinal,definition from selection where catalog=?',(cat,)):
        seen[k,name]+=1
        if status=='exact' and name:
            selections[ts,to,ch].append((s,o,k,name))
    forward=Counter()
    slots={}
    scanned=0
    for rid,s,o,ch,pid,obj,b,j,look,mask,mesh,lname,enabled in q("""select r.rowid,r.sid,r.ordinal,r.chunk,r.pid,r.obj,r.meshBid,
         r.meshObj,r.look,c.mask,c.mesh,c.appearance,c.enabled from route r cross join c.component c on r.pid=c.pid and r.obj=c.obj
         where r.catalog=? and r.origin='compiled' and r.selection='exact'""",(cat,)):
        scanned+=1
        if not selections.get((s,o,ch)) or enabled==0 or not mask or not int(mask):continue
        key=(b,j,look)
        if key not in slots:
            parts=list(q('select seq,entry from m.part where bid=? and look=? order by seq',(b,look)))
            chunk=unpack(q("select data from g.objects where bid=? and obj=?",(b,j)).fetchone()[0])
            accepted=[]
            if list(range(len(chunk['parts'])))==[p[0] for p in parts]:
                for seq,entry in parts:
                    if entry is None or 'MCF_RenderInScene' not in chunk['parts'][seq].get('renderMask','').split(' | '):
                        continue
                    for owner, in q('select owner from m.material where bid=? and mesh=? and entry=?',(b,j,entry)):
                        for f,at in q("select field,at from m.flow where bid=? and owner=? and target=? and embedded is null",(b,owner,TEX)):
                            if f.startswith('values['):
                                accepted.append((seq,owner,at))
            slots[key]=accepted
        for seq,owner,at in slots[key]:
            if seq<64 and (int(mask)>>seq)&1:
                for a,i,k,name in selections[s,o,ch]:
                    if seen[k,name]==1:
                        forward[a,i,k,name,rid,seq,owner,at]+=1
    return forward,scanned


def verify(cat,pins,paths):
    def read(action,key,**params):
        return dispatch(paths,action,dict(catalog=cat,key=key,**params))
    choices=read('impact',CRATE,group='choices')['rows']
    require(len(choices)==3,'Crate control changed')
    samples=[]
    for i,choice in enumerate(choices):
        name=choice['name']
        match=read('variant',CRATE,name=name)
        require(match['status']=='exact' and match['target']==APP and match['chunk']==i+2 and choice['idx']==i,'Wrong variant')
        row,=[v for v in read('impact',APP,group='components',chunk=match['chunk'])['rows'] if v['component']=='box']
        samples.append(dict(name=name,template=CRATE,templateSid=choice['sid'],templateOrdinal=choice['ordinal'],at=choice['at'],
             index=i,appearance=APP,definition=match['chunk'],variant=row['variant'],component=row['component'],
             id=row['compiled']['ident'],object=row['obj'],pid=row['pid'],mesh=row['mesh'],meshName=row['meshName'],meshAt=row['compiled']['meshAt']))
    require(samples[0]['mesh']!=samples[1]['mesh'] and len({x['id'] for x in samples})==3,'Same-name components merged')
    require(read('variant',CRATE,name='valuable_crate_small_missing')['status']=='missing','Unknown choice selected')
    counts=Counter()
    examples={}
    reasons={}
    with closing(open_readonly(BASE/'impact.sqlite')) as db,Reader(paths[cat]) as reader:
        require(reader.info['snapshot']==pins[cat],'Stale catalog')
        for file,alias in [('materials','m'),('components','c'),('geometry','g'),('precedence','z'),('visibility','u')]:
            attach(db,BASE,file,alias,cat,pins[cat],pins['generation'])
        reverse=Counter()
        records={}
        for group in GROUPS:
            page=dict(key=TEX,catalog=cat,filter=None,group=group,offset=0,sid=None,ordinal=None,chunk=None)
            rows=changes(db,page,100000,reader.name)
            require(0<len(rows)<=100000,'Unbounded or absent example '+group)
            data=read('impact',TEX,group=group)
            for offset in (0,30*(len(rows)//30)):
                if offset:
                    data=read('impact',TEX,group=group,offset=offset)
                require([{k:v for k,v in a.items() if k!='sourceName'} for a in data['rows']]==rows[offset:offset+30],'Page mismatch')
                require(data['nextOffset']==(offset+30 if len(rows)>offset+30 else None),'Cursor mismatch')
            counts[group]=len(rows)
            examples[group]=rows[0]
            reasons[group]=Counter(r['reason'] for r in rows)
            records[group]=rows
            if group=='applicable':
                for r in rows:
                    require(len(r['layersToTexture'])==1,'Direct texture control changed')
                    end=r['layersToTexture'][-1]
                    a=r['caller']
                    for sl in r['slots']:
                        reverse[a['sid'],a['ordinal'],a['key'],a['name'],r['routeId'],sl['seq'],end['owner'],end['offset']]+=1
        forward,scanned=independent(db,cat)
        require(bool(forward) and forward==reverse,'Forward and reverse paths disagree')
        counts['forwardSlots']=sum(forward.values())
        counts['forwardRoutesScanned']=scanned
        counts['exposedNames']=len({k[3] for k in forward})
        require(not read('impact',TEX,group='applicable',name='valuable_crate_small_default')['rows'],'Unrelated variant leaked')
        counts['differentIDs']=len(samples)
        counts['variantChecks']=len(choices)
        counts['rejectedMissingChoice']=1
        print(cat,counts,flush=True)
        return dict(snapshot=pins[cat],counts=counts,texture=TEX,textureName=reader.name(TEX),components=samples,
                    examples=examples,reasons=reasons,forwardComparison='exact multiset',status='passed'),records


def main(check=False):
    sources=inputs_manifest()
    paths=published(HOME)
    current=json.loads((BASE/'current.json').read_bytes())
    pins=dict(generation=current['generation'],**{cat:current['catalogs'][cat]['snapshot'] for cat in ('stock25','stock251')})
    baseline=check_structure_pilot.main(check_only=True)
    require(baseline['status']=='verified' and baseline['generation']==pins['generation']
            and set(baseline['catalogs'])=={'stock25','stock251'},'Vendor inventory changed')
    fingerprint='855c23d58e8e71a93a273f1223d88d2e649b203d12bb51b6ced01f4ad95e8680'
    counts=dict(appearanceRows=86,definitions=87,packages=2,objects=398,compiledRefs=437,
                outerRefs=206,bindings=643,externalPaths=289,unresolvedUses=14,unresolvedIds=12)
    for cat,control in baseline['catalogs'].items():
        require(control['snapshot']==pins[cat] and control['locationFingerprint']==fingerprint
                and control['counts']==counts and control['selection']['definition']=='vendor_ma_05',
                'Game vendor reference locations changed')
    checked=json.loads((ROOT/'planning/structure-checks.json').read_bytes())
    require(len(checked)==2 and {a['catalog'] for a in checked}=={'stock25','stock251'} and all(a['snapshot']==pins[a['catalog']] and a['generation']==pins['generation'] and a['rootsRead']==122 for a in checked),'Wrong structural checks')
    out=dict(version='phase3-exit-1',generation=pins['generation'],status='passed',catalogs={},
        pilot=dict(counts,version=baseline['version'],locationFingerprint=fingerprint,
                   selection=baseline['catalogs']['stock251']['selection']),structures=checked,
        limits='Stock structural criteria. Explicit positive scene-bit evidence is required for applicable texture paths. Unknowns remain separate. No runtime draw, equipment, archive mount or playback claim.')
    evidence=dict(version='texture-control-1',generation=pins['generation'],texture=TEX,catalogs={})
    for cat in ('stock25','stock251'):
        r,records=verify(cat,pins,paths)
        out['catalogs'][cat]=r
        evidence['catalogs'][cat]=dict(snapshot=pins[cat],**records)
    require(sources==inputs_manifest(),'Phase 3 input evidence changed during verification')
    raw=json.dumps(safe_ids(evidence),allow_nan=False,separators=(',',':')).encode()
    out['detailsSha256']=sha256(raw).hexdigest()
    out['sources']=sources
    body=json.dumps(safe_ids(out),allow_nan=False,indent=2)+'\n'
    save_receipt(ROOT/'artifacts/changed-texture.json',raw,check=check)
    save_receipt(ROOT/'planning/phase3-exit.json',body,check=check)
    print('Phase 3 exit evidence matches.' if check else 'Wrote Phase 3 exit evidence.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='recompute and compare without writing')
    main(check=parser.parse_args().check)
