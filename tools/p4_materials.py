"""Revisit every disputed or absent Phase 3 material parent, with explicit archive sets."""
from collections import Counter,defaultdict
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.storage import HOME,current,open_readonly
from edgedb.query import lookup_name
from tools.p4_records import check

BASE=HOME/'structures'
REPORT=ROOT/'planning/p4-materials.json'

def scenario(rows,policy):
    if policy=='content':eligible=[r for r in rows if r['archive'].startswith('content/')]
    elif policy=='all':eligible=rows
    elif policy=='expansion-first':eligible=[r for r in rows if r['archive'].startswith('ep1/')] or rows
    else:raise ValueError('Unknown archive model')
    return dict(copies=len(eligible),selected=[eligible[0]['sid'],eligible[0]['ordinal']] if len(eligible)==1 else None,
                retained=[[r['sid'],r['ordinal']] for r in eligible],
                excluded=[dict(sid=r['sid'],ordinal=r['ordinal'],archive=r['archive'],reason='Outside the selected content archives' if policy=='content' else 'Assumed expansion preference with an EP1 copy present') for r in rows if r not in eligible])

def scan(cat,r,stock,m,h,scr,game):
    counts=Counter()
    cases=[]
    for item in r['review']:
        rows=item['providers']
        check(set((p['sid'],p['ordinal']) for p in rows)==set(map(tuple,stock.execute('select sid,ordinal from providers where k=?',(item['key'],)))),'Physical provider mismatch')
        models={p:scenario(rows,p) for p in ('content','all','expansion-first')}
        for p,model in models.items():
            counts[p+'Single']+=int(model['copies']==1)
            counts[p+'Ambiguous']+=int(model['copies']>1)
        cases.append(dict(key=item['key'],name=item['name'],differences=item['differences'],models=models,
                          providers=[{k:p[k] for k in ('sid','ordinal','archive','sha','offsets')} for p in rows]))
    counts['conflicts']=len(cases)
    arcs=dict(stock.execute('select id,name from sources'))
    bybid=defaultdict(list)
    for b,s,o,key in m.execute("select bid,sid,ordinal,k from file where catalog=?",(cat,)):
        bybid[b].append((s,o,key))
    known={k for k, in h.execute("select k from source where cat=?",(cat,))}
    contested={c['key'] for c in cases}
    nested=set(k for k, in h.execute('select k from contained where cat=?',(cat,)))
    literals={k for k, in scr.execute("select key from literal where cat=? and kind='resource'",(cat,))}
    caches={k for k, in game.execute('select dst from provider join source using(s) where cat=?',(cat,))}
    groups=defaultdict(list)
    for bid,j,key,at in m.execute("select bid,owner,target,at from flow where field='baseMaterial' and embedded is null"):
        if bid not in bybid:continue
        if key in contested:
            counts['contentUses']+=sum(arcs[s].startswith('content/') for s,_,_ in bybid[bid])
            counts['allUses']+=len(bybid[bid])
        if key in known:continue
        entries=[]
        for mesh,entry,slot in m.execute('select mesh,entry,name from material where bid=? and owner=?',(bid,j)):
            looks=[dict(v) for v in m.execute("""select l.name,p.look,p.seq,p.at from part p join look l
                       on l.bid=p.bid and l.obj=p.look where p.bid=? and l.mesh=? and p.entry=? and p.state='exact' order by p.at""",(bid,mesh,entry))]
            entries.append(dict(mesh=mesh,entry=entry,slot=slot,exact=looks))
        params=[k for k, in m.execute('select name from atom where bid=? and owner=? order by at',(bid,j))]
        for s,o,source in bybid[bid]:
            groups[key].append(dict(sid=s,ordinal=o,owner=j,at=at,source=source,name=lookup_name(stock,source),parameters=params,entries=entries))
            counts['missingUses']+=1
            counts['contentMissingUses']+=int(arcs[s].startswith('content/'))
            counts['exactLookUses' if any(e['exact'] for e in entries) else 'noExactLook']+=1
    missing=[]
    for key,uses in sorted(groups.items(),key=lambda x:(-len(x[1]),x[0])):
        name=lookup_name(stock,key)
        providers=list(map(tuple,stock.execute('select sid,ordinal from providers where k=?',(key,))))
        counts['physicalMatches']+=len(providers)
        counts['embeddedElsewhere']+=int(key in nested)
        counts['tweakMatches']+=int(key in caches)
        counts['scriptMatches']+=int(key.split(':')[-1] in literals)
        counts['named']+=int(bool(name))
        if name and name.startswith('test\\level_design\\ld_kit\\'):counts['ldKitUses']+=len(uses)
        missing.append(dict(key=key,name=name,providers=providers,otherEmbeddedName=key in nested,
                            script=key.split(':')[-1] in literals,tweak=key in caches,count=len(uses),uses=uses))
    counts['missing']=len(missing)
    check(counts['missingUses']==r['counts']['baseNoProvider'] and counts['allUses']==r['counts']['baseConflicts'],'Parent accounting')
    c=counts
    return dict(snapshot=r['snapshot'],counts=c,conflicts=cases,missing=missing,
        summary=f"All {c['contentSingle']} disputed parent IDs have one physical copy in the base archives. The full install retains {c['allAmbiguous']} conflicts.",
        findings=[dict(title='Archive choice changes the answer',detail=f"{c['contentUses']:,} base archive uses have a single parent under the content-only filter. Giving expansion archives priority would still leave {c['expansion-firstAmbiguous']} IDs ambiguous. That priority is hypothetical."),
          dict(title='Absent material parents',detail=f"{c['missingUses']} uses refer to {c['missing']} IDs. {c['ldKitUses']} uses name level design kit materials. {c['exactLookUses']} have exact links to mesh appearances. No runtime visibility is implied."),
          dict(title='Provider checks',detail=f"{c['physicalMatches']} physical providers, {c['embeddedElsewhere']} matching embedded names, {c['tweakMatches']} typed gameplay references and {c['scriptMatches']} script resource literals match the absent IDs.")])

def main():
    raw=(ROOT/'planning/selection-materials.json').read_bytes()
    prior=json.loads(raw)
    report=dict(generation=prior['generation'],version='material-revisit-1',sourceHash=sha256(raw).hexdigest(),catalogs={})
    with closing(open_readonly(BASE/'materials.sqlite')) as m, closing(open_readonly(BASE/'precedence.sqlite')) as h, \
         closing(open_readonly(BASE/'p4-scripts.sqlite')) as scr, closing(open_readonly(BASE/'p4-records.sqlite')) as game:
        for cat,r in prior['catalogs'].items():
            for d in (m,h,scr,game):
                pins=dict(d.execute('select * from metadata'))
                check(pins['generation']==prior['generation'] and pins[cat]==r['snapshot'],'Outdated input')
            check(current(HOME,cat).stem==cat+'-'+r['snapshot'],'Stale catalog')
            with closing(open_readonly(current(HOME,cat))) as stock:
                item=scan(cat,r,stock,m,h,scr,game)
                report['catalogs'][cat]=item
                print(cat,item['counts'],flush=True)
    tmp=REPORT.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8',newline='\n')
    tmp.replace(REPORT)

if __name__=='__main__':main()
