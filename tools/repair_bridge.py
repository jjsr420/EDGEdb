"""Verify the offline private reader and ask its dictionary about every missing ID."""
from contextlib import closing
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.bridge import private
from edgedb.names import depot_id
from edgedb.storage import current,open_readonly,HOME
from edgedb.structures import Objects,_record
from tools.index_packages import ROOTS,DEST

REPORT=ROOT/'planning/repair-bridge.json'


def collect(cat,pub,previous):
    folder=DEST/pub['generation']
    with closing(open_readonly(current(HOME,cat))) as stock, closing(open_readonly(folder/'index.sqlite')) as idx, closing(open_readonly(DEST/'p4-providers.sqlite')) as pr:
        unnamed={}
        for k,sid,n,sha in stock.execute('SELECT p.k,p.sid,p.ordinal,i.sha FROM providers p JOIN inspections i USING(sid,ordinal) WHERE NOT EXISTS(SELECT 1 FROM names n WHERE n.k=p.k) ORDER BY p.k'):
            obj=Objects(folder,idx,dict(sha=sha))
            labels=[]
            for i in range(min(10,len(obj.objects))):
                for field,typ,off,size,mode,val,_ in obj.fields(i):
                    if typ in ('String','CName','NodeRef','TweakDBID') and val and val not in labels and len(str(val))<=120:
                        labels.append(val)
            unnamed[k]=dict(id=k,sid=sid,ordinal=n,sha=sha,root=_record(idx,sha)['root'],labels=labels[:15],
                            inbound=stock.execute('SELECT count(*) FROM edges WHERE dst=?',(k,)).fetchone()[0])
        ids={k for k, in pr.execute('SELECT key FROM physical WHERE cat=?',(cat,))}|unnamed.keys()
        control=stock.execute("SELECT dst,guard FROM edges WHERE verb='imports' LIMIT 1").fetchone()
        expected=json.loads(control['guard'])[0]
        if previous:
            status=previous['reader']
            hits=previous['verifiedNames']
            if status['control']!=expected or status['lookups']!=len(ids) or set(hits)-ids:
                raise ValueError('bridge receipt input mismatch')
        else:
            hits={}
            inventory={r['name']:r for r in stock.execute('SELECT * FROM sources')}
            with private(ROOTS[cat],inventory) as (info,call):
                test=call('hash.resolve',hash=control[0][6:])
                if not test['known'] or test['path']!=expected:
                    raise ValueError('REDbridge control failed')
                for key in sorted(ids):
                    answer=call('hash.resolve',hash=key[6:])
                    if answer['hash']!=key[6:]:
                        raise ValueError('REDbridge response ID mismatch')
                    if answer['known']:
                        hits[key]=answer['path']
                status={k:info[k] for k in ('version','wolvenKit','archives','files')}
                status.update(control=expected,lookups=len(ids))
        if status['archives']!=stock.execute('SELECT count(*) FROM sources').fetchone()[0]:
            raise ValueError('Unexpected loaded archive count')
        for k,path in hits.items():
            if 'depot:'+depot_id(path)!=k:
                raise ValueError('unverified dictionary response')
        known=len(unnamed.keys()&hits.keys())
        counts=dict(archives=status['archives'],lookups=len(ids),known=len(hits),unnamed=len(unnamed),
                    newNames=known,remaining=len(unnamed)-known)
        return dict(snapshot=pub['catalogs'][cat]['snapshot'],reader=status,verifiedNames=hits,counts=counts,
            summary=f"Private REDbridge read {status['archives']} staged game archive indexes. It knew {len(hits):,} of {len(ids):,} exception and unnamed IDs.",
            findings=[dict(title='Physical identity',detail=f"{known} additional spellings for {len(unnamed)} unnamed files. Archive, row, root type and content fingerprint remain available."),
                dict(title='Reader boundary',detail='The private process receives only verified archive headers and index tables in an isolated directory. No payloads or game code are staged. The shared editor session remains unverified.')],
            examples=[dict(title=x['root'],id=x['id'],detail=f"Archive {x['sid']}, row {x['ordinal']}. "+(', '.join(map(str,x['labels'][:3])) or 'No early label.')) for x in unnamed.values()],
            unnamed=list(unnamed.values()))


def run(check):
    pub=json.loads((DEST/'current.json').read_bytes())
    old=json.loads(REPORT.read_bytes()) if check else None
    report=dict(generation=pub['generation'],scope='Verified game archive headers and indexes only',catalogs={})
    for cat in ROOTS:
        result=collect(cat,pub,old and old['catalogs'][cat])
        report['catalogs'][cat]=result
        print(cat,result['counts'],flush=True)
    if check:
        if old!=report:
            raise ValueError('stale bridge audit')
    else:
        REPORT.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n','utf8')


if __name__=='__main__':
    run('--check' in sys.argv)
