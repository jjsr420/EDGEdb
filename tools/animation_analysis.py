"""Compare physical smart databases to their own body tables and stock animation sources."""
from collections import Counter,defaultdict
from contextlib import closing,ExitStack
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from edgedb.smart import VERSION,require,pack,unpack,POSE
from edgedb.storage import HOME,current,open_readonly
from edgedb.query import Reader
from edgedb.structures import Objects,_imports

BASE=HOME/'structures'
CATS=('stock25','stock251')
VERSION_ID='animation-1'


def compact(value):
    return json.dumps(value,ensure_ascii=True,separators=(',',':'),allow_nan=False)


def anim_shape(objects):
    """Follow only handles owned by this animation set to named animation objects."""
    entries=[(dest,at) for dest,owner,path,at in objects.handles if owner==0 and path.startswith('animations[')]
    names={owner:(dest,at) for dest,owner,path,at in objects.handles if path=='animation'}
    listing=[]
    for dest,at in entries:
        require(objects.objects[dest][0]=='animAnimSetEntry' and dest in names,'Unlinked set entry')
        animation,field=names[dest]
        obj=objects.objects[animation]
        require(obj[0]=='animAnimation','Unexpected animation object')
        listing.append([obj[1],animation,obj[4],dest,field,at])
    fields=[f for f in objects.fields(0) if f[0]=='rig' and f[4]=='import']
    require(len(fields)<=1,'Multiple direct rig links')
    return listing,([fields[0][6],fields[0][2]] if fields else None)


def anim_index(folder,readers,snapshots):
    """Read each distinct layout once. Preserve owner rows even when bytes are shared."""
    with closing(open_readonly(folder/'index.sqlite')) as db:
        shape={}; asset={}
        for row in db.execute("""SELECT sha,root FROM records WHERE root in ('animAnimSet','animRig')
                                ORDER BY shard,meta"""):
            asset[row['sha']]=row['root']
            if row['root']=='animAnimSet':
                shape[row['sha']]=anim_shape(Objects(folder,db,row))
    print('Read',len(shape),'distinct animation set layouts.',flush=True)
    catalogs={}
    for catalog,reader in readers.items():
        sets=defaultdict(list)
        rigs=defaultdict(list)
        for row in reader.db.execute("SELECT sha,k,sid,ordinal FROM inspections WHERE status='decoded'"):
            sha,key,sid,ordinal=row
            if sha not in asset:
                continue
            entry=dict(sid=sid,ordinal=ordinal,sha=sha)
            if asset[sha]=='animRig':
                rigs[key].append(entry)
                continue
            slot=shape[sha][1]
            if slot:
                target=_imports(reader,key,entry)[slot[0]]['target']
                entry.update(rig=target,rigOffset=slot[1])
            sets[key].append(entry)
        c=snapshots[catalog]
        expected={v['root']:v['decoded'] for v in c['classes']}
        require(sum(map(len,sets.values()))==expected['animAnimSet'] and
                sum(map(len,rigs.values()))==expected['animRig'],'Incomplete animation coverage')
        catalogs[catalog]=dict(sets=sets,rigs=rigs,snapshot=c['snapshot'])
        print(catalog,len(sets),'set IDs,',len(rigs),'rig IDs.',flush=True)
    return dict(catalogs=catalogs,shapes=shape,generation=folder.name,version=VERSION_ID)


def assumptions(readers):
    base=json.loads((BASE/'current.json').read_text('utf8'))
    structures=json.loads((ROOT/'planning/structures.json').read_text('utf8'))
    require(base['generation']==structures['generation'],'Changed structure publication')
    for cat,r in readers.items():
        require(base['catalogs'][cat]['snapshot']==r.info['snapshot']==structures['catalogs'][cat]['snapshot'],
                'Snapshot mismatch')
    return BASE/base['generation'],structures['catalogs']


def save(path,raw):
    stage=path.with_suffix(path.suffix+'.tmp')
    stage.write_bytes(raw)
    stage.replace(path)



def exact_pair(prop):
    return prop['animationName'],'depot:'+prop['sourceAnimset']


def motion_signature(clip):
    h=sha256()
    for sample in clip['motion']:
        h.update(POSE.pack(*sample))
    movement=h.hexdigest()
    for field in ('gatePosition','boneOffset'):
        h.update(POSE.pack(*clip[field]))
    return movement,h.hexdigest()


def project_points(values):
    # Reuse identical lists with their exact physical multiplicity.
    vectors=Counter(node['pattern'] for node in values['smart'])
    points=Counter()
    for i,n in vectors.items():
        for key,times in Counter(values['patterns'][i]).items():
            points[key]+=times*n
    require(sum(points.values())==sum(n['pointCount'] for n in values['smart']),'Point count mismatch')
    return points


def vector_evidence(v):
    rows=[]
    seen=defaultdict(Counter)
    for n in v['smart']:
        seen[n['pattern']][n['tag']]+=1
    def normalize(prop):
        return {k:v for k,v in prop.items() if k not in ('offset','size','sourceAnimsetOffset','id','clipCandidates')}
    patterns=[[v['properties'][str(i)] for i in ids] for ids in v['patterns']]
    anchor=patterns[0]
    for i,pattern in enumerate(patterns):
        pairs=[exact_pair(p) for p in pattern]
        diff=Counter()
        for a,b in zip(anchor,pattern):
            a,b=normalize(a),normalize(b)
            diff.update(k for k in a.keys()|b.keys() if a.get(k)!=b.get(k))
        rows.append(dict(pattern=i,tagCounts=seen[i],length=len(pattern),uniquePairs=len(set(pairs)),
                         orderSha256=sha256(compact(pairs).encode()).hexdigest(),
                         storedOverObstacle=sum(p.get('overObstacle') is True for p in pattern),
                         differencesFromFirst=diff))
    return rows


def reduce_smart(v):
    points=project_points(v)
    table=defaultdict(lambda:defaultdict(list))
    for body in v['rigs']:
        rig=body['target']
        for item in body['animationSets']:
            table[item['target']][rig].append(None)
        for item in body['overrides']:
            table[item['target']][rig].append(item['variables'])
    used=defaultdict(Counter)
    examples={}
    exceptions=[]
    props=v['properties']
    references={}
    for i,prop in enumerate(props.values()):
        pair=exact_pair(prop)
        pid=prop.get('id',0)
        n=points[pid]
        candidates=prop['clipCandidates']
        require(len(candidates)<=1,'Ambiguous local clip')
        if not candidates:
            exceptions.append(dict(index=i,propertyId=pid,chunk=v['owners']['propertyDictionary'],
                                   offset=prop['sourceAnimsetOffset'],animation=pair[0],set=pair[1],
                                   pointType=prop.get('type'),points=n,flags={
                                       k:prop[k] for k in ('movementOrientation','movementType','isOnNavmesh',
                                       'isReachable','overObstacle') if k in prop}))
            references[pid]=len(exceptions)-1
            continue
        clip=v['clips'][candidates[0]]
        require((clip['title'],clip['target'])==pair,'Wrong property pairing')
        count=used[candidates[0]]
        count.update(properties=1,points=n)
        if 'type' in prop:
            count['samePointType' if clip['pointType']==prop['type'] else 'differentPointType']+=1
        else:
            count['omittedTypeWithEntry' if clip['pointType']=='Entry' else 'omittedTypeOther']+=1
        if not n:
            count['unusedProperties']+=1
        examples.setdefault(candidates[0],[i,pid,prop['sourceAnimsetOffset']])
    if exceptions:
        for node in v['smart']:
            for p,pid in enumerate(v['patterns'][node['pattern']]):
                if pid in references and 'pointExample' not in exceptions[references[pid]]:
                    exceptions[references[pid]]['pointExample']=dict(
                        node=node['index'],chunk=node['chunk'],index=node['pointStart']+p,
                        offset=node['propertyOffset']+2*p,point=p)
            if all('pointExample' in e for e in exceptions):
                break
    clips=[]
    for i,c in enumerate(v['clips']):
        require(c['index']==i,'Noncontiguous clip table')
        sig=motion_signature(c) if c.get('target') else (None,None)
        clips.append([c['title'],c.get('target'),c['pointType'],c['offset'],c['sampleCount'],*sig,
                      dict(used[i]),examples.get(i)])
    result=dict(table=table,clips=clips,exceptions=exceptions)
    if exceptions:
        result['patterns']=vector_evidence(v)
    return result


def read_smart(folder,readers,refresh):
    with closing(open_readonly(BASE/'smart.sqlite')) as smart:
        for c in CATS:
            published=smart.execute('SELECT * FROM catalogs WHERE catalog=?',(c,)).fetchone()
            require(published['version']==VERSION and published['generation']==folder.name and
                    published['snapshot']==readers[c].info['snapshot'],'Stale smart publication')
        owners=defaultdict(list)
        for cat,key,sid,ordinal,sha in smart.execute('SELECT catalog,k,sid,ordinal,sha FROM owners ORDER BY catalog,sid,ordinal'):
            owners[sha].append((cat,dict(key=key,sid=sid,ordinal=ordinal)))
        cache=BASE/('animation-'+VERSION_ID+'-'+folder.name)
        cache.mkdir(exist_ok=True)
        for number,(sha,) in enumerate(smart.execute('SELECT sha FROM maps ORDER BY id'),1):
            path=cache/(sha+'.zlib')
            if refresh or not path.exists():
                raw=smart.execute('SELECT data FROM maps WHERE sha=?',(sha,)).fetchone()[0]
                reduced=reduce_smart(unpack(raw))
                save(path,pack(reduced))
            else:
                reduced=unpack(path.read_bytes())
            yield owners.pop(sha),reduced
            if number%256==0:
                print('Checked',number,'smart payloads.',flush=True)
        require(not owners,'Unprocessed smart providers')



def source_catalog(index,catalog,reader):
    counts=Counter()
    c=index['catalogs'][catalog]
    mismatches=[]
    absent=set()
    for key,owners in c['sets'].items():
        for owner in owners:
            rows=index['shapes'][owner['sha']][0]
            counts['animationSets']+=1
            counts['animationEntries']+=len(rows)
            counts['emptyAnimationSets']+=not rows
            counts['repeatedNameSets']+=len({p[0] for p in rows})<len(rows)
            rig=owner.get('rig')
            if rig in c['rigs']:
                counts['setsWithKnownRig']+=1
                continue
            counts['setsMissingRigProvider' if rig else 'setsWithoutRigImport']+=1
            if rig:
                absent.add(rig)
            mismatches.append(dict(key=key,name=reader.name(key),rigName=reader.name(rig) if rig else None,**owner))
    counts.update(rigFiles=sum(map(len,c['rigs'].values())),rigCount=len(c['rigs']),
                  missingRigIds=len(absent),animationSetIds=len(c['sets']))
    return counts,mismatches


def source_entries(index,catalog,key,title):
    matches=[]
    for owner in index['catalogs'][catalog]['sets'].get(key,[]):
        rows=index['shapes'][owner['sha']][0]
        for name,chunk,offset,entry,field,root in rows:
            if name!=title:
                continue
            matches.append(dict(sid=owner['sid'],ordinal=owner['ordinal'],chunk=chunk,offset=offset,
                                entryChunk=entry,handleOffset=field,rootOffset=root,
                                rig=owner.get('rig'),rigOffset=owner.get('rigOffset')))
    return matches


def rig_role(entries):
    if not entries:
        return 'unlisted'
    if None not in entries:
        return 'overrideOnly'
    if any(x is not None for x in entries):
        return 'both'
    return 'setOnly'


class Audit:
    def __init__(self,index,catalog,reader):
        self.catalog=catalog
        self.index=index
        self.reader=reader
        self.counts,self.rig_gaps=source_catalog(index,catalog,reader)
        self.roles=defaultdict(Counter)
        self.rigs=defaultdict(Counter)
        self.variables=Counter()
        self.pairs={}
        self.titles=defaultdict(set)
        self.patterns=[]
        self.exceptions=[]
        self.listing=defaultdict(Counter)
        self.differences=[]
        self.motion=defaultdict(set)

    def pair(self,title,key):
        pair=(title,key)
        if pair not in self.pairs:
            self.titles[title].add(key)
            self.pairs[pair]=dict(entries=source_entries(self.index,self.catalog,key,title),
                counts=Counter(),kinds=Counter(),motion=set(),payload=set(),overrideVariables=set(),
                globalExamples=[],perRig=Counter(),samples=set())
        return self.pairs[pair]

    def record(self,owner,v):
        counts=self.counts
        counts['files']+=1
        key=owner['key']
        name=self.reader.name(key)
        table=v['table']
        for target,body in table.items():
            sources=self.index['catalogs'][self.catalog]['sets'].get(target,[])
            for rig,entries in body.items():
                same=any(o.get('rig')==rig for o in sources)
                for fields in entries:
                    field='overrides' if fields is not None else 'setLinks'
                    counts[field]+=1
                    self.rigs[rig][field]+=1
                    counts['bodyRigAgrees' if same else 'bodyRigDisagrees' if sources else 'bodySourceMissing']+=1
                    if fields is not None:
                        self.variables[tuple(fields)]+=1
        world=name and name.endswith('\\03_night_city\\sectors\\_generated\\all.smartobjects')
        for i,(title,target,kind,at,n,m,full,used,example) in enumerate(v['clips']):
            counts['clips']+=1
            counts['samples']+=n
            if target is None:
                require(not used,'Property bound to clip without target')
                counts['emptyClips']+=1
                continue
            p=self.pair(title,target)
            entries=p['entries']
            unique=len(entries)==1
            counts['clipsWithOneSourceEntry' if unique else 'clipsWithMultipleSourceEntries' if entries
                   else 'clipsWithoutSourceEntry']+=1
            rig=entries[0]['rig'] if unique else None
            body=table.get(target,{})
            links=body.get(rig,[])
            role=rig_role(links) if unique else 'ambiguousSource'
            record=dict(clips=1,**used)
            self.roles[role].update(record)
            self.rigs[rig].update(record)
            self.listing[target].update(record)
            if not links:
                self.listing[target]['unlistedClips']+=1
            p['counts'].update(record)
            p['kinds'][kind]+=1
            p['motion'].add(m)
            p['payload'].add(full)
            p['samples'].add(n)
            p['perRig'][role]+=1
            if not p.get('example'):
                p['example']=dict(**owner,clip=i,offset=at)
            if world:
                p['globalExamples'].append(dict(**owner,clip=i,offset=at))
            p['overrideVariables'].update(tuple(x) for x in links if x is not None)
            counts.update(used)
            counts['localPoints']+=used.get('points',0)
            counts['localProperties']+=used.get('properties',0)
            if unique:
                counts['localPointsWithSourceEntry']+=used.get('points',0)
            if used.get('differentPointType') or used.get('omittedTypeOther'):
                self.differences.append(dict(**owner,clip=i,offset=at,animation=title,set=target,type=kind,
                                             counts=used,firstProperty=example))
        if v['exceptions']:
            self.patterns.append(dict(**owner,name=name,vectors=v['patterns']))
        for e in v['exceptions']:
            counts['externalProperties']+=1
            counts['externalPoints']+=e['points']
            counts['properties']+=1
            counts['points']+=e['points']
            p=self.pair(e['animation'],e['set'])
            p['counts']['externalProperties']+=1
            p['counts']['externalPoints']+=e['points']
            self.exceptions.append(dict(**owner,name=name,**e))

    def finalize(self,baseline,prior):
        counts=self.counts
        require(all(counts[k]==baseline[k] for k in ('properties','points','clips','samples','overrides'))
                and counts['files']==baseline['checked']==prior['checked']
                and counts['externalProperties']==prior['missingLocalClip'],'Smart coverage mismatch')
        require(counts['localPoints']+counts['externalPoints']==counts['points'] and
                counts['localProperties']+counts['externalProperties']==counts['properties'] and
                sum(c['clips'] for c in self.roles.values())+counts['emptyClips']==counts['clips'],
                'Unreconciled role totals')
        pairs=[]
        title_conflicts={t for t,s in self.titles.items() if len(s)>1}
        counts.update(distinctPairs=len(self.pairs),distinctTitles=len(self.titles),
                      titlesWithMultipleSets=len(title_conflicts),smartAnimationSets=len(self.listing))
        external_rigs=defaultdict(Counter)
        for (title,target),p in sorted(self.pairs.items()):
            entries=p['entries']
            rigs={x['rig'] for x in entries if x['rig']}
            rigNames=sorted(self.reader.name(rig) or rig for rig in rigs)
            alternatives=len(self.titles[title])
            if alternatives>1:
                counts['pointsWithMultipleSetsForTitle']+=p['counts']['points']+p['counts']['externalPoints']
            counts['pairsWithOneSourceEntry']+=len(entries)==1
            counts['stablePairs']+=len(p['payload'])==1
            counts['stableMotionPairs']+=len(p['motion'])==1
            details=dict(animation=title,set=target,setName=self.reader.name(target),rigs=rigNames,
                         matchingClips=p['counts']['clips'],motionVariants=len(p['motion']),
                         payloadVariants=len(p['payload']),nameSetCount=alternatives,
                         sourceEntries=entries,clipTypes=p['kinds'],examplesInCityDatabase=p['globalExamples'],
                         rigAssociations=p['perRig'],overrideVariables=sorted(p['overrideVariables']),
                         sampleCounts=sorted(p['samples']),example=(p['globalExamples'] or [p.get('example')])[0])
            pairs.append(dict(**details,counts=p['counts'],motionDigests=sorted(p['motion']),
                              payloadDigests=sorted(p['payload'])))
            p['details']=details
            if p['counts']['externalProperties']:
                counts['distinctExternalPairs']+=1
                counts['stableExternalPairs']+=len(p['payload'])==1
                counts['stableExternalMotionPairs']+=len(p['motion'])==1
                counts['externalPairsWithOneSourceEntry']+=len(entries)==1
                counts['externalPairsBothCityCopies']+=len(p['globalExamples'])==2
                counts['externalPairsWithSingleType']+=len(p['kinds'])==1
                counts['externalPairsWithOverride']+=bool(p['overrideVariables'])
                counts['externalPairsWithMultipleSetsForTitle']+=alternatives>1
                for rig in rigs:
                    external_rigs[rig].update(pairs=1,points=p['counts']['externalPoints'],
                                               properties=p['counts']['externalProperties'])
        for e in self.exceptions:
            p=self.pairs[e['animation'],e['set']]
            e.update(p['details'])
            counts['externalRowsWithMatch']+=bool(e['matchingClips'])
            counts['externalPointTypeAgrees']+=bool(e['pointType'] and set(e['clipTypes'])=={e['pointType']})
            counts['externalOmittedTypeWithEntry']+=bool(e['pointType'] is None and set(e['clipTypes'])=={'Entry'})
            if len(e['sourceEntries'])==1:
                counts['externalPointsWithSourceEntry']+=e['points']
        counts['externalSets']=len({x['set'] for x in self.exceptions})
        counts['externalTitles']=len({x['animation'] for x in self.exceptions})
        counts['externalRigIds']=len(external_rigs)
        counts['externalFiles']=len(self.patterns)
        counts['externalNodes']=sum(sum(v['tagCounts'].values()) for p in self.patterns for v in p['vectors'])
        counts['differentPointType']+=0
        counts['omittedTypeOther']+=0
        counts['clipsWithoutSourceEntry']+=0
        counts['clipsWithMultipleSourceEntries']+=0
        require(counts['externalRowsWithMatch']==prior['propertiesWithExternalCandidate'],'External pair mismatch')
        def rigs(rows):
            return [dict(key=k,name=self.reader.name(k) if k else None,**v) for k,v in sorted(rows.items(),key=lambda x:str(x[0]))]
        summary=dict(snapshot=self.reader.info['snapshot'],**counts,byBodyTable=self.roles,
                     smartRigs=rigs(self.rigs),vehicleRigs=rigs(external_rigs),vehiclePatterns=self.patterns,
                     overrideGroups=[dict(variables=group,count=n) for group,n in self.variables.most_common()],
                     unlistedSets=rigs({k:v for k,v in self.listing.items() if v['unlistedClips']}),
                     example=self.exceptions[0] if self.exceptions else None)
        details=dict(snapshot=self.reader.info['snapshot'],rows=self.exceptions,pairs=pairs,
                     pointTypeChecks=self.differences,rigGaps=self.rig_gaps)
        return summary,details


def compare(details):
    def pairs(data):
        return {(p['animation'],p['set']):p for p in data['pairs']}
    a,b=(pairs(details[c]) for c in CATS)
    shared=a.keys()&b.keys()
    vehicle={pair for pair in shared if a[pair]['counts'].get('externalProperties') and
                                         b[pair]['counts'].get('externalProperties')}
    return dict(onlyStock25=len(a.keys()-b.keys()),onlyStock251=len(b.keys()-a.keys()),
                commonPairs=len(shared),commonVehiclePairs=len(vehicle),
                commonPairsWithSameMotion=sum(a[p]['motionDigests']==b[p]['motionDigests'] for p in shared),
                commonVehiclePairsWithSameMotion=sum(a[p]['motionDigests']==b[p]['motionDigests'] for p in vehicle),
                commonVehiclePairsWithSamePayload=sum(a[p]['payloadDigests']==b[p]['payloadDigests'] for p in vehicle))


def main():
    with ExitStack() as stack:
        readers={cat:stack.enter_context(Reader(current(HOME,cat))) for cat in CATS}
        folder,structures=assumptions(readers)
        layout=BASE/'animation-sets.zlib'
        if sys.argv[1:] not in ([],['--refresh']):
            raise SystemExit('Usage: python tools/animation_analysis.py [--refresh]')
        refresh='--refresh' in sys.argv
        if refresh or not layout.exists():
            index=anim_index(folder,readers,structures)
            save(layout,pack(index))
        else:
            index=unpack(layout.read_bytes())
        require(index['version']==VERSION_ID and index['generation']==folder.name and
                all(index['catalogs'][c]['snapshot']==readers[c].info['snapshot'] for c in CATS),
                'Stale source layout, rerun with --refresh')
        baseline,prior=[json.loads((ROOT/'planning'/file).read_text('utf8')) for file in
                        ('smart-objects.json','smart-checks.json')]
        checks={c:Audit(index,c,readers[c]) for c in CATS}
        for owners,values in read_smart(folder,readers,refresh):
            for c,owner in owners:
                checks[c].record(owner,values)
        payload=dict(version=VERSION_ID,generation=folder.name,catalogs={})
        output=dict(version=VERSION_ID,generation=folder.name,catalogs={},
                    scope='Physical copies in both pinned stock catalogs. Source animation handles and rig imports are direct. Motion matches do not prove database selection, override order or playback.')
        for c,audit in checks.items():
            require(all(x.get('generation',x['catalogs'][c].get('generation'))==folder.name and
                        x['catalogs'][c]['snapshot']==audit.reader.info['snapshot']
                        for x in (baseline,prior)),'Mismatched verification inputs')
            summary,details=audit.finalize(baseline['catalogs'][c],prior['catalogs'][c])
            output['catalogs'][c],payload['catalogs'][c]=summary,details
            print(c,'checked',summary['points'],'points and',summary['animationEntries'],'source entries.')
        output['comparison']=compare(payload['catalogs'])
        raw=compact(payload).encode()
        output['detailsSha256']=sha256(raw).hexdigest()
        require(assumptions(readers)[0]==folder and all(current(HOME,c).stem==c+'-'+readers[c].info['snapshot']
                for c in CATS),'Changed publication')
        save(ROOT/'artifacts'/'animation-analysis.json',raw)
        save(ROOT/'planning'/'animation-analysis.json',(json.dumps(output,indent=2,allow_nan=False)+'\n').encode())


if __name__=='__main__':
    main()
