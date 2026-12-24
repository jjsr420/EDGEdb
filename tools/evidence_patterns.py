"""What path patterns survive a fresh 2.51 archive check? No automatic substitution."""
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from hashlib import sha256
import argparse
import re
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.storage import HOME, current, open_readonly
from edgedb.names import depot_id

CAT = 'stock251'
PLAN = ROOT/'planning'
OUT = PLAN/'evidence-patterns.json'
STRUCT = HOME/'structures'
LIP = '\\lipsync\\en\\'
PREFIX = 'base\\localization\\en-us\\lipsync\\'
VERSION = re.compile(r'\\versions\\[^\\]+(?=\\)')
LOCALE = re.compile(r'^(base|ep1)\\localization\\([^\\]+)\\(.+\.json)$')
PROXY = re.compile(r'(\\_external\\proxy\\)\d+\\')
NUMBER = re.compile(r'(^|_)(v?\d{1,4})(?=_|$)')
VARIANT = re.compile(r'(^|_)(left|right|[lr]|male|female|ma|wa)(?=_|$)')
LABEL = re.compile(r'^[a-z0-9_][a-z0-9_ -]{2,100}$')


def check(test, explanation):
    if not test:
        raise ValueError(explanation)


def key(path):
    return 'depot:'+depot_id(path)


def normalized(path):
    return VERSION.sub('', path)


def project(path):
    stem, tail = path.split(LIP, 1)
    return PREFIX+stem+'\\'+tail


def inputs():
    sources = {}

    def read(name, directory=PLAN):
        p = directory/(name+'.json')
        raw = p.read_bytes()
        sources[p.relative_to(ROOT).as_posix()] = sha256(raw).hexdigest()
        doc = json.loads(raw)
        value = doc.get('catalogs', {}).get(CAT, doc)
        if name != 'fresh-imports':
            check(value['snapshot']==snap and doc.get('generation', generation)==generation, 'Stale '+name)
        return value

    fresh = read('fresh-imports')
    snap, generation = fresh['snapshot'], fresh['generation']
    pin = json.loads((STRUCT/'current.json').read_bytes())
    check(fresh['catalog']==CAT and pin['catalogs'][CAT]['snapshot']==snap and
          pin['generation']==generation and current(HOME,CAT).stem==CAT+'-'+snap, 'Stale game index')
    paths = {x['key']:None for x in fresh['physical']}
    paths.update({x['key']:None for x in fresh['missing']})
    check(len(paths)==27530, 'Unexpected fresh union')
    origin = {}

    def include(k, name, source):
        if not name:
            return
        check(key(name)==k and paths[k] in (name,None), 'Conflicting path for '+k)
        paths[k] = name
        origin.setdefault(k,source)

    for x in fresh['missing']:
        include(x['key'],x['path'],'import')
    for x in fresh['physical']:
        for name in x['names']:
            include(x['key'],name,'physical')
        include(x['key'],x.get('gameplayName'),'gameplay')
    close = read('close-world')
    world = read('resolve-world')
    for x in close['placements']+close['meshes']+world['rows']:
        include(x['key'],x.get('path'),'world')
    mats = read('trace-materials')['uses']
    for x in mats:
        include(x['parent'],x.get('parentName'),'material')
    gameplay = read('p4-providers')['editions']['ep1']['rows']
    for x in gameplay:
        include(x['key'],x.get('name'),'gameplay')
    extra = metadata(read('quest-identities',ROOT/'artifacts'),world['rows'],mats,gameplay)
    check(all(path or k in extra for k,path in paths.items()),'Unlabelled hash')
    return paths, origin, extra, sources, snap, generation


def metadata(quests, world, mats, gameplay):
    """Use only independent source labels for hash-only probes and known-answer controls."""
    extra = {}

    def row(k,kind,src):
        return extra.setdefault(k,dict(group=kind,source=src,labels=set(),directories=set()))

    def add(e, text):
        if text and LABEL.fullmatch(text.lower()):
            e['labels'].add(text.lower())

    for r in quests['rows']:
        e = row(r['key'],'placement',None)
        e['uses'] = r['uses']
        for t in r['placements']:
            owner = quests['hosts'][t['host']]['owners'][str(t['chunk'])]
            if not e['source']:
                e['source'] = [t['host'],t['chunk'],t['offset'],owner['type']]
            add(e,owner.get('debug'))
            for part in (t.get('nodeRef') or '').split('/')[-2:]:
                add(e,re.sub('_prefab[A-Z0-9]{6,8}$','',part.lstrip('#')))
    for x in world:
        if x['kind']=='mesh':
            p = x['example']
            row(x['key'],'mesh',[p['host'],p['chunk'],p['offset'],p['role']])['uses']=x['uses']
    for x in mats:
        e = row(x['parent'],'material',[x['source'],x['owner'],x['at']])
        e.setdefault('bindings',[]).append((x['bid'],x['owner'],x['at'],(x.get('entry') or {}).get('name'),x.get('name')))
        e['uses'] = e.get('uses',0)+1
        add(e,(x.get('entry') or {}).get('name'))
        if x.get('name'):
            directory,_,file = x['name'].rpartition('\\')
            add(e,file.rpartition('.')[0])
            for suffix in ('','\\textures','\\materials'):
                e['directories'].add(directory+suffix)
    for x in gameplay:
        e = row(x['key'],'gameplay',x['label'])
        e['uses']=x['uses']
        for part in x['label'].split('.')[1:-1]:
            add(e,part)
            add(e,re.sub(r'_inline\d+$','',part))
    return extra


def verify_actors(paths, supplied):
    """Project independently from scene names and raw English table rows."""
    direct, twins, revised = {}, {}, {}
    n = Counter()
    with closing(open_readonly(STRUCT/'repair-lipsync.sqlite')) as db:
        pairs = {}
        for s,v,t,path in db.execute('''SELECT scene,voice,provider,path FROM mapping
                        WHERE cat=? ORDER BY entry,tagByte''',(CAT,)):
            check(key(path)==t and pairs.setdefault((s,v),t)==t,'Inconsistent English mapping')
        for k,src,path,voice in db.execute('SELECT k,src,owner,voice FROM actor WHERE cat=?',(CAT,)):
            check(key(path)==src and LIP in paths[k],'Unexpected scene binding')
            n['actorRows']+=1
            target=pairs.get((src,voice))
            if target:
                check(direct.setdefault(k,target)==target,'Conflicting direct targets')
                n['directRows']+=1
            if normalized(path)!=path:
                main=key(normalized(path))
                target=pairs.get((main,voice))
                if target in supplied and main in supplied:
                    check(twins.setdefault(k,target)==target,'Conflicting twin targets')
                    n['twinRows']+=1
    with closing(open_readonly(STRUCT/'repair-versions.sqlite')) as db:
        for k,main,v,t in db.execute('''SELECT k,main,voice,provider FROM comparison
                                     WHERE cat=? AND confirmed=1''',(CAT,)):
            check(pairs.get((main,v))==t==twins.get(k)==revised.setdefault(k,t),'Revision mismatch')
            n['revisionRows']+=1
    n.update(direct=len(direct),directSupplied=sum(t in supplied for t in direct.values()),
             twin=len(twins),revision=len(revised),directAndTwin=len(direct.keys()&twins.keys()),
             directAndRevision=len(direct.keys()&revised.keys()))
    return direct,twins,revised,n

PATTERNS = {
    'proxyBucket':'Same proxy filename and directory tree under a different numeric bucket',
    'punctuation':'Same folder and filename after folding spaces, underscores and hyphens',
    'editorTag':'Same folder after dropping a pasted or old filename marker',
    'number':'Same folder and filename except one numeric or version token',
    'side':'Same folder and filename except a side token',
    'body':'Same folder and filename except a body token',
    'root':'Same relative path under a different content root',
    'locale':'Same localization path in a different locale',
    'jsonLeaf':'Same language and JSON filename under another parent',
    'tail':'Same final directory and filename under a different parent',
    'leaf':'Same filename in a different folder',
    'extension':'Same directory and stem with another extension',
}
EDITOR = re.compile(r'^pasted_+|_(?:old|copy|backup)$')
PUNCT = re.compile(r'[-_ ]+')


def patterns(path):
    directory, _, leaf = path.rpartition('\\')
    stem, dot, ext = leaf.rpartition('.')
    if not dot:
        return
    yield 'leaf',leaf
    if ext=='anims':
        yield 'actorFolder',directory
    if ext=='json':
        m=LOCALE.fullmatch(path)
        if m:
            yield 'locale',(m[1],m[3])
            # Different root or locale is never a same-language relocation.
            yield 'tail',(m[1],m[2],directory.rpartition('\\')[2],leaf)
            yield 'jsonLeaf',(m[1],m[2],leaf)
        return
    yield 'tail',(directory.rpartition('\\')[2],leaf)
    yield 'extension',(directory,stem)
    if '\\_external\\proxy\\' in path:
        yield 'proxyBucket',PROXY.sub(r'\1',path)
    if path.startswith(('ep1\\','base\\')):
        yield 'root',path.partition('\\')[2]
    yield 'editorTag',(directory,EDITOR.sub('',stem),ext)
    yield 'punctuation',(directory,PUNCT.sub('',stem),ext)
    for expression in (NUMBER,VARIANT):
        for m in expression.finditer(stem):
            value=m[2]
            kind='number' if expression is NUMBER else 'side' if value in ('left','right','l','r') else 'body'
            # Replace exactly one token. Keep zero padding and version prefixes.
            family=(value[:1]=='v', len(value)) if kind=='number' else len(value)==1
            yield kind,(directory,stem[:m.start(2)],stem[m.end(2):],ext,family)


def signatures(paths):
    """Index only requested signatures. Compare each distinct supplied spelling once."""
    wanted=defaultdict(dict)
    for name in paths.values():
        if not name:
            continue
        if LIP in name:
            local=normalized(project(name))
            wanted['actorFolder'][local.rpartition('\\')[0]]=[]
            wanted['leaf'][local.rpartition('\\')[2]]=[]
        else:
            for kind,sig in patterns(name):
                wanted[kind][sig]=[]
    return wanted


EXT = dict(placement=('prefab',),mesh=('mesh',),material=('mi','mt','remt','w2mi'),
           gameplay=('ent','effect','inkatlas','inkwidget','rig'))


def catalog(paths, extra):
    wanted=signatures(paths)
    extensions={v for values in EXT.values() for v in values}
    directories=defaultdict(Counter)
    labels={x for row in extra.values() for x in row['labels']}
    families=defaultdict(set)
    named={}
    with closing(open_readonly(current(HOME,CAT))) as stock:
        supplied={r[0] for r in stock.execute('SELECT DISTINCT k FROM providers')}
        check(not paths.keys() & supplied,'The missing set now includes a supplied file')
        for k,name in stock.execute('SELECT DISTINCT k,name FROM names JOIN providers USING(k) ORDER BY k,name'):
            check(key(name)==k,'Corrupt catalog spelling')
            directory,_,leaf=name.rpartition('\\')
            stem,_,ext=leaf.rpartition('.')
            if ext in extensions:
                directories[ext][directory]+=1
                if stem in labels:
                    families[stem].add(directory)
            for kind,sig in patterns(name):
                hit=wanted[kind].get(sig)
                if hit is not None:
                    hit.append(k)
            check(named.setdefault(k,name)==name,'Catalog name collision')
    return supplied,named,wanted,directories,families


def guess(extra,paths,directories,families):
    """Test a bounded cross-product of observed directories and independent labels."""
    known=defaultdict(Counter)
    for k,info in extra.items():
        if paths[k]:
            known[info['group']][paths[k].rpartition('\\')[0]]+=1

    def top(freq):
        return [d for d,_ in sorted(freq.items(),key=lambda r:(-r[1],r[0]))[:24]]

    common={ext:top(counts) for ext,counts in directories.items()}
    proofs={}
    results=defaultdict(Counter)
    for k,info in extra.items():
        group=info['group']
        labels=sorted(info['labels'])[:12]
        frequency=known[group].copy()
        control=bool(paths[k])
        if control:
            directory=paths[k].rpartition('\\')[0]
            frequency[directory]-=1
            if not frequency[directory]:
                del frequency[directory]
        frequent=set(top(frequency))
        candidates=set()
        for label in labels:
            dirs=frequent|info['directories']|set(sorted(families[label])[:24])
            for ext in EXT[group]:
                for directory in dirs.union(common.get(ext,())):
                    if directory:
                        candidates.add(directory+'\\'+label+'.'+ext)
        matches=sorted(x for x in candidates if key(x)==k)
        b=results[group]
        prefix='control' if control else 'unknown'
        b[prefix+'Ids']+=1
        b[prefix+'Probed']+=bool(candidates)
        b[prefix+'Paths']+=len(candidates)
        b[prefix+'Matches']+=bool(matches)
        if control:
            check(not matches or matches==[paths[k]],'Unexpected control collision')
            continue
        proofs[k]=dict(group=group,source=info['source'],uses=info['uses'],labels=len(info['labels']),
                       examples=labels[:2],tested=len(candidates))
        if matches:
            proofs[k]['hashMatches']=matches
            provenance=[]
            for candidate in matches:
                folder, _, leaf=candidate.rpartition('\\')
                stem=leaf.rpartition('.')[0]
                e=dict(stem=stem, ownerDirectory=folder in info['directories'],
                       sameStemFolder=folder in families[stem],frequentFolder=folder in frequent)
                if 'bindings' in info:
                    b=next((x for x in info['bindings'] if x[3] and x[3].lower()==stem),None)
                    if b:
                        e.update(bid=b[0],owner=b[1],at=b[2],label=b[3],mesh=b[4])
                provenance.append(e)
            proofs[k]['basis']=provenance
    return proofs,dict(results)



def body_probes(extra, proofs, named):
    """Change one observed body token and require the full missing ID to agree."""
    hits=defaultdict(list)
    trials=Counter()
    for supplied,name in named.items():
        if not name.endswith(('.mi','.mt','.w2mi','.mesh','.prefab','.ent','.inkatlas','.inkwidget','.effect','.rig')):
            continue
        for m in re.finditer(r'(?<=_)(?:p?ma|p?wa)(?=_)',name):
            text=m[0]
            swap=text[:-2]+('ma' if text.endswith('wa') else 'wa')
            rebuilt=name[:m.start()]+swap+name[m.end():]
            k=key(rebuilt)
            trials['probes']+=1
            if k in proofs:
                hits[k].append(dict(path=rebuilt,via=supplied,token=text+'-'+swap))
    grids={}
    with closing(open_readonly(STRUCT/'materials.sqlite')) as materials:
        for k,choices in sorted(hits.items()):
            p=proofs[k]
            p['bodyProbes']=choices
            paths={x['path'] for x in choices}
            p['hashMatches']=sorted(set(p.get('hashMatches',()))|paths)
            for change in choices:
                m=re.search(r'\\([^\\]+)\\eyebrows_ma_(\d\d)_\1\.mi$',change['path'])
                if not m:
                    continue
                expected=m[1]+'_'+m[2]
                matches=[r for r in extra[k]['bindings'] if r[3]==expected]
                check(matches,'Body token result has no corresponding slot label')
                bid,owner,at,label,mesh=matches[0]
                if bid not in grids:
                    slots=[tuple(x) for x in materials.execute('''SELECT m.name,m.owner,f.target,f.at
                        FROM material m JOIN flow f USING(bid,owner) WHERE m.bid=? AND f.field='baseMaterial'
                        ORDER BY m.entry''',(bid,))]
                    grids[bid]=slots
                check((label,owner,k,at) in grids[bid],'Parent slot changed')
                change.update(label=expected,bid=bid,at=at)
                trials['eyebrowSlotMatches']+=1
    controls=[]
    for bid,slots in grids.items():
        rest=[dict(label=s,target=t,path=named[t]) for s,_,t,_ in slots if t not in hits]
        controls.append(dict(bid=bid,slots=len(slots),otherSlots=rest))
    trials['matchedIds']=len(hits)
    return dict(counts=trials,controls=controls)


def lip_row(k,path,direct,twins,revised,stats,supplied,wanted):
    raw=project(path)
    candidate=normalized(raw)
    target=key(candidate)
    check(all(rows[k]==target for rows in (direct,twins,revised) if k in rows),'Projected path disagrees with map')
    actual=target in supplied
    actorDir,_,leaf=candidate.rpartition('\\')
    sameLeaf=len(wanted['leaf'][leaf])
    companions=len(wanted['actorFolder'][actorDir])-int(actual)
    stats['projections']+=1
    stats['supplied']+=actual
    stats['suppliedWithoutDroppingRevision']+=key(raw) in supplied
    stats['droppingRevision']+=raw!=candidate
    stats['wrongRootControl']+=key(PREFIX+path) in supplied
    stats['suppliedUniqueLeaf']+=actual and sameLeaf==1
    stats['suppliedRepeatedLeaf']+=actual and sameLeaf>1
    stats['missingWithLeafElsewhere']+=not actual and sameLeaf>0
    evidence=dict(target=target,supplied=actual,direct=k in direct,normalizedScene=k in twins,
                  revision=k in revised,stripVersion=raw!=candidate,sameFileNames=sameLeaf,otherActorFiles=companions)
    if k in direct:
        if actual:
            state='english_map'
            summary='The English path rewrite reproduces a supplied target selected by the scene and voice map.'
        else:
            state='english_map_missing'
            summary='The English path rewrite reproduces the mapped key. Its file is also absent.'
    elif k in revised:
        state='revision'
        summary='The rewritten path matches a supplied voice set on a recorded scene revision.'
    elif k in twins:
        state='scene_twin'
        summary='The normalized scene and voice point to this supplied path without a confirmed revision link.'
    elif actual:
        state='path_only'
        summary='The English path exists, with no matching scene and voice confirmation in this test.'
    elif companions:
        state='other_actor'
        summary='The projected English path is absent. Its folder contains files for other actor names.'
    else:
        state='no_projection'
        summary='No named English set was found in the projected folder.'
    return dict(state=state,summary=summary,path=path,candidate=candidate,**evidence)


def peer_row(path,wanted,named,totals):
    hits=defaultdict(set)
    for label,sig in patterns(path):
        if label=='actorFolder' or (label=='leaf' and path.endswith('.json')):
            continue
        matches=wanted[label].get(sig,())
        if matches:
            hits[label].update(matches)
    by_pattern={kind:len(hits[kind]) for kind in PATTERNS if hits.get(kind)}
    totals.update(by_pattern.keys())
    if not by_pattern:
        return dict(state='no_peer',summary='No supplied name matches the tested location or filename patterns.',path=path)
    lead=next(iter(by_pattern))
    candidates=sorted(hits[lead])
    all_hits=set().union(*hits.values())
    size=len(candidates)
    state='ambiguous' if size>1 else 'single_peer'
    summary=PATTERNS[lead]+'. '
    summary+=f'{size} supplied names fit this test.' if size>1 else 'One supplied name fits this test.'
    if lead=='locale':
        state='other_locale'
        summary='This localization path has '+str(size)+' supplied '+('language peer.' if size==1 else 'language peers.')
    if lead=='extension':
        state='other_format'
    if lead=='leaf' and path.endswith('.anims') and path.startswith(PREFIX):
        summary='The English target is absent. The same filename occurs in another folder.'
    examples=[dict(key=v,path=named[v]) for v in candidates[:2]]
    return dict(state=state,summary=summary,path=path,pattern=lead,hits=by_pattern,
                distinctPeers=len(all_hits),examples=examples)


def hash_row(k,proof,named):
    if proof.get('hashMatches'):
        if proof.get('families'):
            summary=proof['families'][0]['summary']
        elif proof.get('bodyProbes'):
            for r in proof['bodyProbes']:
                r['suppliedPath']=named[r['via']]
            summary='Changing a body token on a supplied filename reproduces the missing ID. The file is absent.'
            if proof['bodyProbes'][0].get('label'):
                summary='Changing wa to ma matches the missing parent ID and the eyebrow slot color and number.'
        else:
            summary='A source label combined with an observed directory reproduces the missing ID.'
        return dict(state='hash_candidate',summary=summary,**proof)
    if proof['tested']:
        summary=f"No exact path among {proof['tested']:,} combinations of source labels and directories."
        state='hash_unmatched'
    else:
        summary='The indexed source provides no usable filename label for this test.'
        state='hash_no_label'
    return dict(state=state,summary=summary,**proof)


def build():
    paths,origin,extra,sources,snapshot,generation=inputs()
    supplied,named,wanted,dirs,families=catalog(paths,extra)
    direct,twins,revised,controls=verify_actors(paths,supplied)
    proofs,hash_stats=guess(extra,paths,dirs,families)
    body=body_probes(extra,proofs,named)
    from tools.evidence_families import run
    family=run(paths,extra,proofs,named,generation)
    counts=Counter()
    labels=Counter()
    rows={}
    for k,path in sorted(paths.items()):
        if not path:
            record=hash_row(k,proofs[k],named)
        elif LIP in path:
            record=lip_row(k,path,direct,twins,revised,controls,supplied,wanted)
        else:
            record=peer_row(path,wanted,named,labels)
        if k in origin and origin[k]!='import':
            record['pathSource']=origin[k]
        counts[record['state']]+=1
        rows[k]=record
    check(sum(counts.values())==len(paths) and len(paths)==len(origin)+len(proofs),'Coverage changed')
    check(set(direct)|set(twins) <= {k for k,v in paths.items() if v and LIP in v},'Actor outside projection')
    return dict(schema='edgedb.evidence-patterns.1',catalog=CAT,snapshot=snapshot,generation=generation,
        sources=sources,scope='Static 2.51 catalog. Paths and spelling matches confer no runtime identity, substitution or load success.',
        counts=dict(ids=len(rows),knownPaths=len(origin),hashOnly=len(proofs),states=dict(counts),
                    suppliedIds=len(supplied),namedSuppliedIds=len(named),patternIds=dict(labels),
                    multiplePeerIds=sum(r.get('distinctPeers',0)>1 for r in rows.values())),
        patterns=PATTERNS,english=controls,metadataTests=hash_stats,bodyTests=body,familyTests=family,byID=rows)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    check_only=parser.parse_args().check
    result=build()
    payload=(json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode('utf8')
    if check_only:
        check(OUT.read_bytes()==payload,'Path pattern evidence changed')
    else:
        OUT.write_bytes(payload)
    print(len(payload),result['counts'],result['english'],result['bodyTests']['counts'])
