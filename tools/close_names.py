"""Validate generated file names against unsigned depot IDs and stock root classes."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import re

from tools.close_resources import (directories,inventory,pins,path_pairs,ROOTS,DEST,open_readonly,
    current,HOME,closing,require,depot_id)
from edgedb.structures import Objects

REPORT=ROOT/'planning/close-names.json'
EXT={'CMesh':'mesh','CBitmapTexture':'xbm','worldCookedPrefabData':'cookedprefab',
     'entEntityTemplate':'ent','appearanceAppearanceResource':'app'}

def vehicles(names,targets):
 dirs=directories({d for d in names['dirs'] if 'vehicle' in d})
 cores={d.rpartition('\\')[2] for d in dirs if '\\proxy\\' in d or '\\vehicles\\' in d}
 stems={n for n in names['stems'] if n.startswith(('v_sport','v_standard','v_utility','v_mbike','v_bike','mproxy_'))}
 cores|={s.split('__')[0] for s in stems}
 for c in list(cores):
  for term in (c,c.replace('__','_'),c.removeprefix('v_'),re.sub('^v_[^_]+_','',c)):
   for p in ('mproxy_','proxy_',''):
    for suffix in ('','_proxy','_basic_default','_basic_default_01','_basic_01','_default','_01','_02'):
     stems.add(p+term+suffix)
 return path_pairs(dirs,stems,'mesh',targets)

def bike(names,keys):
 stems={'arch','apollo','kusanagi','brennan','nemesis','arch_nemesis','arch_nazaré','arch_nazare','yaiba','yaiba_kusanagi','brennan_apollo','nazare','nazaré','malina','akuma','yaiba_kusanagi_ct3x'}
 suffix={''}
 for n in names['stems']:
  if n.startswith('mproxy_') or n.startswith(('arch_','brennan_','yaiba_','apollo_','kusanagi_')):
   tokens=n.removeprefix('mproxy_').split('_')
   for i in range(1,len(tokens)):suffix.add('_'+'_'.join(tokens[i:]))
 extras={p+c+s for c in stems for p in ('mproxy_','proxy_','') for s in suffix}
 folders={d for d in names['dirs'] if 'vehicle' in d and ('bike' in d or 'manual_proxy' in d)}
 folders.update(d+'\\manual_proxy' for d in list(folders) if d.endswith('meshes'))
 return path_pairs(folders,extras,'mesh',keys)


def run():
    meta=pins()
    old=json.loads((ROOT/'planning/repair-names.json').read_bytes())
    bridge=json.loads((ROOT/'planning/repair-bridge.json').read_bytes())
    names=inventory(meta)
    dirs=directories(names['dirs'])
    keys={k:v for branch in old['catalogs'].values() for k,v in branch['remaining'].items()}
    answers={}
    def accept(result,method):
        for k,paths in result.items():
            name,=paths
            require('depot:'+depot_id(name)==k and name.endswith('.'+EXT[keys[k]]),'Invalid path')
            require(answers.setdefault(k,(name,method))[0]==name,'Competing paths')
    for kind,ext in EXT.items():
        subset={k for k,v in keys.items() if v==kind}
        accept(path_pairs(dirs,names['stems'],ext,subset),'stock path and stem')
        if kind=='CMesh':
            accept(vehicles(names,subset),'vehicle proxy naming')
            accept(bike(names,subset),'vehicle proxy naming')
    result=dict(version='close-names-1',generation=meta['generation'],catalogs={})
    folder=DEST/meta['generation']
    for cat in ROOTS:
        prior=old['catalogs'][cat]
        require(meta[cat]==prior['snapshot']==bridge['catalogs'][cat]['snapshot'],'Snapshot drift')
        recovered={}
        unknown={}
        examples=[]
        evidence={}
        with closing(open_readonly(current(HOME,cat))) as db,closing(open_readonly(folder/'index.sqlite')) as idx:
            for t in bridge['catalogs'][cat]['unnamed']:
                k=t['id']
                if k not in prior['remaining']:
                    continue
                row=db.execute('select sha from inspections where k=? and sid=? and ordinal=?',
                               (k,t['sid'],t['ordinal'])).fetchone()
                require(row[0]==t['sha'],'Physical provider drift')
                obj=Objects(folder,idx,t)
                require(obj.objects[0][0]==keys[k],'Wrong resource class')
                evidence[k]=dict(t,fields={f[0]:f[5] for f in obj.fields(0)
                   if f[0].startswith(('boundingBox.','setup.')) or f[0] in ('width','height')},
                   buffers=[dict(stored=b[3],raw=b[4],crc=b[5]) for b in obj.buffers])
                if k not in answers:
                    unknown[k]=keys[k]
                    continue
                spelling,method=answers[k]
                recovered[k]=dict(path=spelling,method=method,source=k,sid=t['sid'],ordinal=t['ordinal'],root=keys[k])
                examples.append(dict(title=keys[k],id=k,detail=spelling))
        require(set(evidence)==set(prior['remaining']),'Unexpected dropped provider')
        c=dict(original=len(evidence),recovered=len(recovered),remaining=len(unknown),
               directories=len(dirs)-1,stems=len(names['stems']))
        result['catalogs'][cat]=dict(snapshot=meta[cat],counts=c,recovered=recovered,remaining=unknown,
            examples=examples,evidence=evidence,summary=f"{len(recovered)} further full path candidates reproduce existing unnamed provider IDs. "
            f"{len(unknown)} remain unnamed.",findings=[
             dict(title='Porsche meshes',detail='The interaction collider and the manual Cabrio proxy have different IDs. Their stored widths both measure about 2.097 metres. Only the complete matching paths are proposed.'),
             dict(title='Grayscale textures',detail='Both are 1024 by 1024 with TCM_QualityR. One records a PC mip bias of one. Their raw buffers differ in size and neither path is known.')])
        print(cat,c,flush=True)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    result=run()
    if args.check:
        require(json.loads(REPORT.read_bytes())==result,'Stale name report')
    else:
        stage=REPORT.with_suffix('.stage.json')
        stage.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        stage.replace(REPORT)
