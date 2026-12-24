"""Audit all compressed smart rows and reverse fields against stock providers."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.receipts import save_receipt
from edgedb.smart import unpack, require, VERSION
from edgedb.storage import current, open_readonly, HOME
from edgedb.query import Reader

BASE=HOME/'structures'


def pair_key(title,source):
    return source+'/'+title


def audit(db):
    base=json.loads((BASE/'current.json').read_text())
    owners=defaultdict(list)
    user_keys=defaultdict(set)
    catalogs={}
    for row in db.execute('SELECT catalog,snapshot,version,generation,summary FROM catalogs'):
        catalog=row['catalog']
        require(row['version']==VERSION and row['generation']==base['generation'] and
                row['snapshot']==base['catalogs'][catalog]['snapshot'],'Mismatched generations')
        catalogs[catalog]=json.loads(row['summary'])
    for row in db.execute('SELECT m.id,o.* FROM owners o JOIN maps m ON o.sha=m.sha ORDER BY o.catalog,o.sid,o.ordinal'):
        owners[row['id']].append((row['catalog'],row['k'],row['sid'],row['ordinal']))
        require(row['ordinal']<1000000,'Cursor capacity exceeded')
    for row in db.execute("SELECT data FROM maps WHERE json_extract(stats,'$.properties')>json_extract(stats,'$.matchedProperties')"):
        for prop in unpack(row[0])['properties'].values():
            if not prop['clipCandidates']:
                user_keys[pair_key(prop['animationName'],prop['sourceAnimset'])].add(prop['id'])
    counts=defaultdict(Counter)
    candidates=defaultdict(dict)
    exceptions=defaultdict(dict)
    for number,row in enumerate(db.execute('SELECT id,stats,data FROM maps'),1):
        stats,values=json.loads(row['stats']),unpack(row['data'])
        nodes=values['smart']
        require(len(nodes)==stats['members']==stats['records'],'Membership count changed')
        require(all(n['member'] for n in nodes),'Missing member')
        point_count=sum(n['pointCount'] for n in nodes)
        require(point_count==stats['pairedPoints']==stats['points'] if nodes else not point_count,'Point gap')
        clips=values['clips']
        require(sum(c['sampleCount'] for c in clips)==stats.get('samples',0),'Sample total changed')
        hits=Counter()
        misses=[]
        for p in values['properties'].values():
            for i in p['clipCandidates']:
                row_clip=clips[i]
                require(row_clip['target']=='depot:'+p['sourceAnimset'] and row_clip['title']==p['animationName'],
                        'Invalid clip join')
            if not p['clipCandidates']:
                misses.append(pair_key(p['animationName'],p['sourceAnimset']))
            hits['multipleClipCandidates']+=len(p['clipCandidates'])>1
        require(len(misses)+stats.get('matchedProperties',0)==len(values['properties']),'Clip coverage mismatch')
        hits['checked']+=1
        hits['missingLocalClip']+=len(misses)
        hits['empty']+=not nodes
        hits['noExtraHash']+=sum(1 for n in nodes if n.get('extra',{}).get('pathHash')=='0')
        hits['noPoints']+=sum(not n['pointCount'] for n in nodes)
        for cat,k,sid,ordinal in owners[row['id']]:
            counts[cat].update(hits)
            if misses:
                exceptions[cat][k]=misses
            for clip in clips:
                if 'target' not in clip:
                    continue
                pair=pair_key(clip['title'],clip['target'][6:])
                if pair not in user_keys:
                    continue
                found=candidates[cat].setdefault(pair,dict(occurrences=0,
                    example=dict(key=k,sid=sid,ordinal=ordinal,clip=clip['index'],offset=clip['offset'])))
                found['occurrences']+=1
        if number%256==0:
            print('Read back',number,'smart blocks',flush=True)
    targets=defaultdict(lambda:defaultdict(Counter))
    for r in db.execute('SELECT target,id,payload FROM uses'):
        kinds=Counter(x[0] for x in unpack(r['payload']))
        for cat,*_ in owners[r['id']]:
            targets[cat][r['target']].update(kinds)
    for cat,stats in catalogs.items():
        res=counts[cat]
        require(res['checked']==stats['checked'],'Physical count changed')
        with Reader(current(HOME,cat)) as reader:
            for key,groups in targets[cat].items():
                found=reader.db.execute('SELECT 1 FROM providers WHERE k=?',(key,)).fetchone()
                for group,n in groups.items():
                    role='auxiliary' if group=='smart' else 'animation'
                    res[role+'Refs']+=n
                    res[role+('Present' if found else 'Absent')]+=n
                for role in sorted({'auxiliary' if group=='smart' else 'animation' for group in groups}):
                    res[role+('PresentIDs' if found else 'AbsentIDs')]+=1
            res['propertiesWithExternalCandidate']=sum(1 for names in exceptions[cat].values()
                                                      for pair in names if pair in candidates[cat])
            res['exceptionFiles']={key:len(entries) for key,entries in exceptions[cat].items()}
            res['outsideSectorLinks']=[]
            for key, in db.execute('SELECT k FROM owners WHERE catalog=? EXCEPT SELECT target FROM links WHERE catalog=?',
                                   (cat,cat)):
                refs=[dict(source=e['source'],sourceName=e['sourceName']) for e in reader.inspect(key)['usedBy']]
                res['outsideSectorLinks'].append(dict(key=key,name=reader.name(key),headerUsers=refs))
        require(res['auxiliaryRefs']+res['animationRefs']==stats['references'],'Unmatched hash index')
        res['snapshot']=stats['snapshot']
        print(cat,dict(res),flush=True)
    return dict(version=VERSION,generation=base['generation'],catalogs=counts),candidates


def main(check=False):
    with closing(open_readonly(BASE/'smart.sqlite')) as db:
        report,candidates=audit(db)
    for destination,value in ((ROOT/'planning/smart-checks.json',report),
                              (BASE/'clip-examples.json',dict(generation=report['generation'],
                                                             version=VERSION,catalogs=candidates))):
        save_receipt(destination,json.dumps(value,indent=2)+'\n',check=check)
    if check: print('Smart checks and clip examples match.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true',help='recompute and compare without writing')
    main(parser.parse_args().check)
