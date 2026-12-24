"""Resolve additional placement and kit names without changing the original world audit."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.smart import unpack
from edgedb.names import depot_id
from tools.index_packages import DEST,ROOTS
from tools.close_world import CACHE,REPORT as PRIOR,match,prefab_tokens
from tools.impact_components import require

REPORT=ROOT/'planning/resolve-world.json'


def candidates(vocab,left,quest,prev,source):
    words=set()
    dirs=set(vocab['dirs'])
    names=set(vocab['names'])
    known={v.rsplit('\\',1)[-1][:-7]for v in prev.values()if v.endswith('.prefab')}
    debug=set()
    for group in source['rows'].values():
        for value,chunk,at,kind,name in group:
            if not name or 'depot:'+value not in left:continue
            debug.add(name.lower())
            debug.add(re.sub(r'_[0-9]{2,4}$','',name.lower()))
    print('debug',len(debug),flush=True)
    role=set()
    aliases=set()
    for row in left.values():
        for p in row['placements']:
            aliases.update(prefab_tokens(p.get('nodeRef','')))
            h=quest['hosts'][p['host']]
            node=h['owners'][str(p['chunk'])]
            if node.get('debug'):
                debug.add(node['debug'].lower())
        for k in set(row['assets'])|set(row['fields']):
            path=quest['assets'][k]['name']
            if path:role.add(path.rpartition('\\')[2].rpartition('.')[0])
    secondary=known|aliases|debug|role|{x for x in names if x.startswith(('decoset_','decorationset_','megabuilding_','vs_apartment')) and not re.search(r'_\d{3}$|_(?:d|r|e|mproxy)$',x)}
    print('second',len(secondary),flush=True)
    words.update(secondary)
    for n in secondary:
        words.add(n.strip('{}'))
        words.add(n.removesuffix('_proxymesh'))
        if n.startswith('decoset_'):
            words.add(n[8:])
            words.add('decorationset_'+n[8:])
        if n in role:
            words.add('decoset_'+n)
            words.add(n+'_phx')
            words.add('decoset_'+n+'_v1')
        m=re.match(r'(.+?)(_v?)(\d{1,2})([a-z]?)$',n)
        if m:
            for i in range(1,13):
                words.add(m[1]+m[2]+str(i).zfill(len(m[3]))+m[4])
        if n in known or n.startswith('decoset_'):
            base=re.sub(r'_v\d+$','',n)
            for i in range(1,9):words.add(base+'_v'+str(i))
            if re.search(r'_[a-z]$',base):
                for c in 'abcdefghijklmnopqrs':words.add(base[:-1]+c)
            if re.search(r'_\d{1,2}m(_|$)',n):
                for l in (1,2,3,4,5,6,8,10,12,16):
                    words.add(re.sub(r'_\d{1,2}m(?=_|$)','_'+str(l)+'m',n))
    for d in list(dirs):
        if '\\prefabs\\' in d or '\\environment\\'in d or '\\gameplay\\' in d:
            for p in ('base\\prefabs\\','base\\','base\\prefabs\\environment\\'):
                if d.startswith(p):
                    dirs.add(p+'prefabs\\'+d[len(p):])
            for fr,to in [('\\gameplay\\devices\\','\\prefabs\\devices\\'),('\\gameplay\\devices\\','\\prefabs\\gameplay\\devices\\'),('\\prefabs\\environment\\','\\prefabs\\'),('\\prefabs\\environment\\','\\environment\\')]:
                dirs.add(d.replace(fr,to))
            if not d.endswith(('textures','_proxyhelper','materials')):
                for s in ('prefabs','_prefabs','deco','_deco','_decosets','devices','_devices'):
                    dirs.add(d+'\\'+s)
    cats={d.rpartition('\\')[-1]for d in dirs if re.fullmatch(r'[a-z][a-z_]{1,30}',d.rpartition('\\')[-1])}
    for folder in ['base\\prefabs\\environment\\decoration\\_decoration_set','base\\prefabs\\devices','base\\gameplay\\devices','base\\prefabs\\environment\\architecture\\common']:
        for k in cats:
            dirs.add(folder+'\\'+k)
    print('dirs, words',len(dirs),len(words),len(words-names),flush=True)
    return dirs,words,secondary,aliases,debug


def kit():
    root='test\\level_design\\ld_kit\\meshes'
    dirs={root+'\\'+shape for shape in ('stairs','steps','ramps','ramp','catwalk','wall','floor','pillar','platform')}
    styles=('','regular_','low_','steep_','short_','long_','wide_','half_','shallow_','narrow_')
    stems={f'ld_kit_{kind}_{style}{h}m_w{w}m_{letter}' for kind in
           ('stairs','ramp','stair','steps','catwalk','platform','landing','stairway','floor','wall','pillar')
           for style in styles for h in range(1,17) for w in range(1,9) for letter in 'abc'}
    return dirs,stems


def summarize(cat,stock,quest,prior,prefabs,meshes,base,aliases,debug):
    rows=[]
    counts=Counter()
    typed=Counter()
    for entry in prior['placements']:
        if entry['path']:continue
        key=entry['key']
        candidate=prefabs.get(key)
        counts['placementScope']+=1
        counts['placementUses']+=entry['uses']
        src=quest[key]
        require(src['uses']==entry['uses'],'Changed placement count')
        name=None
        nodeRefs=[]
        if candidate:
            name=candidate.rpartition('\\')[2][:-7]
            nodeRefs=[dict(node=p['nodeRef'],offset=p['nodeRefOffset'],host=p['host'],index=p['index'])
                      for p in src['placements'] if name in prefab_tokens(p.get('nodeRef',''))]
            typed[entry['kind']]+=1
            counts.update(newPrefabs=1,newPrefabUses=entry['uses'],typedMatches=int(bool(src['sourceCount'])),
                         compiledMatches=int(not src['sourceCount']),noCompanionMatches=int(not src['assets']and not src['fields']),
                         namedNodeMatches=int(bool(nodeRefs)))
        rows.append(dict(key=key,kind='placement',priorClass=entry['kind'],path=candidate,uses=entry['uses'],
               typedFields=src['sourceCount'],nodeNameUses=len(nodeRefs),nodeExample=nodeRefs[0]if nodeRefs else None,
               debugToken=name in debug,aliasToken=name in aliases,observedStem=name in base,
               example=entry['example']))
    for entry in prior['meshes']:
        if entry['path']:continue
        key=entry['key']
        candidate=meshes.get(key)
        uses=entry['counts']['slots']
        counts.update(meshScope=1,meshUses=uses)
        if candidate:
            counts.update(newMeshes=1,newMeshUses=uses,hiddenMeshUses=entry['counts']['visibilityFalse'])
        rows.append(dict(key=key,kind='mesh',path=candidate,uses=uses,counts=entry['counts'],example=entry['slots'][0]))
    for r in rows:
        key=r['key']
        if r['path']:
            require('depot:'+depot_id(r['path'])==key,'Recovered path does not reproduce key')
        require(not stock.execute('SELECT 1 FROM providers WHERE k=?',(key,)).fetchone(),'Physical provider changed')
    counts.update(stillUnspelled=counts['placementScope']-counts['newPrefabs'],
                  unnamedMeshes=counts['meshScope']-counts['newMeshes'],
                  prefabMatches=prior['counts']['prefabMatches']+counts['newPrefabs'],
                  prefabUses=prior['counts']['prefabUses']+counts['newPrefabUses'],
                  compiledOnlyMatches=prior['counts']['compiledOnlyMatches']+counts['compiledMatches'])
    examples=[]
    for kind in ('placement','mesh'):
        for r in sorted((r for r in rows if r['path'] and r['kind']==kind),key=lambda p:(-p['uses'],p['key']))[:3]:
            examples.append(dict(key=r['key'],id=r['key'],title=r['path'].split('\\')[-1],
                         detail=f"{r['uses']:,} stored uses. {r['path']}"))
    findings=[
      dict(title='Prefab provenance',detail=f"{counts['typedMatches']} new names have a typed source-prefab witness. {counts['compiledMatches']} previously had only cooked evidence. {counts['noCompanionMatches']} had neither a companion slot nor a linked import."),
      dict(title='Level design kit',detail=f"{counts['newMeshes']} stair and ramp names account for {counts['newMeshUses']} previously anonymous mesh slots. {counts['hiddenMeshUses']} have an explicit hidden owner."),
      dict(title='Remaining scope',detail=f"{counts['stillUnspelled']} placement numbers and {counts['unnamedMeshes']} mesh IDs still lack spellings. The archive contains no direct provider for any newly inferred name.")]
    return dict(snapshot=prior['snapshot'],counts=counts,classes=typed,rows=rows,examples=examples,findings=findings,
         summary=f"{counts['newPrefabs']} more prefab names and {counts['newMeshes']} kit mesh names reproduce stored IDs. The cumulative prefab count is {counts['prefabMatches']} of {prior['counts']['unspelledBaseline']}.")


def build():
    prior=json.loads(PRIOR.read_bytes())
    pub=json.loads((DEST/'current.json').read_bytes())
    vocab=unpack(CACHE.read_bytes())
    quest=json.loads((ROOT/'artifacts/quest-identities.json').read_bytes())
    source=json.loads((DEST/'quest-identities.sources.json').read_bytes())
    require(all(x['generation']==pub['generation']for x in (prior,vocab,quest,source)),'Stale world scans')
    left={x['key'] for x in prior['catalogs']['stock251']['placements'] if not x['path']}
    unknown={x['key'] for x in prior['catalogs']['stock251']['meshes'] if not x['path']}
    names={x['key']:x['path'] for x in prior['catalogs']['stock251']['placements'] if x['path']}
    q=quest['catalogs']['stock251']
    remaining={x['key']:x for x in q['rows'] if x['key'] in left}
    require(set(remaining)==left,'Placement missing from identity audit')
    dirs,words,base,aliases,debug=candidates(vocab,remaining,q,names,source)
    prefabs=match(dirs,words,'prefab',left)
    md,ms=kit()
    meshes=match(md,ms,'mesh',unknown)
    report=dict(version='world-names-1',generation=pub['generation'],catalogs={},
        vocabulary=dict(directories=len(dirs),prefabStems=len(words),debugTokens=len(debug),kitDirs=len(md),kitStems=len(ms)))
    for cat in ROOTS:
        data=prior['catalogs'][cat]
        require(left=={x['key']for x in data['placements']if not x['path']} and
                unknown=={x['key']for x in data['meshes']if not x['path']},'Different target sets')
        snap=data['snapshot']
        path=current(HOME,cat)
        require(snap==pub['catalogs'][cat]['snapshot']==quest['catalogs'][cat]['snapshot']
                and path.stem==cat+'-'+snap,'Snapshot drift')
        with closing(open_readonly(path))as stock:
            report['catalogs'][cat]=summarize(cat,stock,{x['key']:x for x in quest['catalogs'][cat]['rows']},
                data,prefabs,meshes,base,aliases,debug)
            print(cat,report['catalogs'][cat]['counts'])
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    report=build()
    if args.check:
        require(report==json.loads(REPORT.read_bytes()),'World naming evidence changed')
        print('Recomputed candidate matches and confirmed report.')
    else:
        tmp=REPORT.with_suffix('.pending')
        tmp.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf8')
        tmp.replace(REPORT)

