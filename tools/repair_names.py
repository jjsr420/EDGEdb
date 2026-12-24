"""Recover unnamed scene and generated corpse paths from actual stock naming pairs."""
import json
from pathlib import Path
from collections import Counter
from contextlib import closing
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.index_packages import ROOTS,DEST
from edgedb.storage import HOME,current,open_readonly
from edgedb.names import depot_id
REPORT=ROOT/'planning/repair-names.json'
CORPSE='base\\characters\\appearances\\corpse\\generated\\'


def run(check):
    bridge=json.loads((ROOT/'planning/repair-bridge.json').read_bytes())
    result=dict(generation=bridge['generation'],catalogs={})
    for cat in ROOTS:
        raw=bridge['catalogs'][cat]
        unknown={x['id']:x['root'] for x in raw['unnamed']}
        recovered={}
        samples=[]
        stats=Counter()
        with closing(open_readonly(DEST/'impact.sqlite')) as impact,closing(open_readonly(current(HOME,cat))) as stock,closing(open_readonly(DEST/'repair-lipsync.sqlite')) as li:
            for k,spelling,src in li.execute('SELECT * FROM (SELECT k,spelling,source FROM recovered WHERE cat=?)',(cat,)):
                if 'depot:'+depot_id(spelling)!=k or unknown[k]!='scnSceneResource':
                    raise ValueError('unexpected scene path')
                recovered[k]=dict(path=spelling,source=src,method='scene lip-sync import')
            named={k:n for k,n in stock.execute("SELECT k,name FROM names WHERE name LIKE '%.app' AND k LIKE 'depot:%'")}
            known={n for n in named.values() if n.startswith(CORPSE)}
            tested=set()
            for key,base,name in impact.execute("""SELECT k,target,name FROM selection WHERE catalog=?
                    UNION SELECT k,k,appearance FROM package WHERE catalog=? AND appearance IS NOT NULL""",(cat,cat)):
                if not name or not (path:=named.get(base)):
                    continue
                stem=path.rsplit('\\',1)[-1][:-4]
                for term in (name,stem+'_'+name,stem,stem+'__'+name):
                    spelling=CORPSE+term.lower()+'.app'
                    if spelling in tested:
                        continue
                    tested.add(spelling)
                    if spelling in known:
                        stats['knownPattern']+=1
                    elif (k:='depot:'+depot_id(spelling)) in unknown:
                        if unknown[k]!='appearanceAppearanceResource':
                            raise ValueError('unexpected root for generated appearance')
                        recovered[k]=dict(path=spelling,source=key,appearance=name,base=path,method='stock template and appearance pair')
            stats.update(tested=len(tested),original=len(unknown),recovered=len(recovered),remaining=len(unknown)-len(recovered))
            for k,route in recovered.items():
                samples.append(dict(title=unknown[k],id=k,detail=route['path']))
        result['catalogs'][cat]=dict(snapshot=raw['snapshot'],counts=stats,recovered=recovered,
                remaining={k:v for k,v in unknown.items() if k not in recovered},examples=samples,
                summary=f"{len(recovered)} of {len(unknown)} unnamed resources recovered from exact stock naming evidence.",
                findings=[dict(title='Path verification',detail=f"{len(tested):,} distinct generated appearance spellings checked with {stats['knownPattern']:,} known controls. Every accepted candidate reproduces the stored depot ID and agrees with its root type.")])
        print(cat,stats,list(recovered))
    if check:
        if result!=json.loads(REPORT.read_bytes()):
            raise ValueError('stale spellings')
    else:
        REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    run('--check' in sys.argv)
