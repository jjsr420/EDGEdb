"""Compare the five mq062 lip-sync gaps with both builds' quest-linked scenes."""
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path
import argparse, json, sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.source_gaps import DEST, HOME, ROOTS, PLAN, open_readonly, current, read
from edgedb.names import depot_id
from edgedb.structures import Objects

REPORT = PLAN/'source-scenes.json'
BASE = 'base\\quest\\minor_quests\\mq062\\scenes\\'
ARCHIVE = 'archive/pc/content/basegame_4_gamedata.archive'


def require(value, message):
    if not value:
        raise ValueError(message)


def rows(db, sql, *params):
    return [dict(r) for r in db.execute(sql,params)]


def key(path):
    return 'depot:'+depot_id(path)


def callers(stock, folder, db, src, path):
    result = rows(stock, """SELECT e.src,e.sid,e.ordinal,e.pos,e.label,e.location,e.guard,i.sha
        FROM edges e JOIN inspections i USING(sid,ordinal)
        WHERE e.dst=? ORDER BY e.sid,e.ordinal,e.pos,e.src""", src)
    total, = stock.execute('SELECT count(*) FROM edges WHERE dst=?',(src,)).fetchone()
    require(len(result)==total,'Uninspected inbound scene reference')
    for r in result:
        require(r['label']=='h' and json.loads(r.pop('guard'))[0]==path, 'Unexpected scene caller')
        r['names'] = [n for n, in stock.execute('SELECT DISTINCT name FROM names WHERE k=? ORDER BY name',(r['src'],))]
        r['self'] = r['src']==src
        ob = Objects(folder, db['index'],r)
        fields = []
        for i,obj in enumerate(ob.objects):
            for name,typ,at,_,form,_,pos in ob.fields(i):
                if form=='import' and pos==r['pos']:
                    fields.append(dict(chunk=i,kind=obj[0],field=name,type=typ,byte=at))
        require(fields,'Missing scene field bindings')
        r['bindings'] = fields
    return result


def scene(cat, stock, folder, db, path, archive):
    src = key(path)
    providers = rows(stock, """SELECT p.sid,p.ordinal,s.name,i.sha FROM providers p
        JOIN sources s ON s.id=p.sid LEFT JOIN inspections i USING(sid,ordinal) WHERE p.k=?""",src)
    inbound = callers(stock,folder,db,src,path)
    mapping = rows(db['repair-lipsync'], """SELECT language,scene,preview,entry,voice,tagByte,slot,
        refByte,provider,path,present FROM mapping WHERE cat=? AND (scene=? OR preview=?)
        ORDER BY language,entry,slot""",cat,src,src)
    versions = rows(db['repair-versions'], """SELECT db,sceneIndex,changeIndex,before,main,revision
        FROM version WHERE cat=? AND (before=? OR main=?) ORDER BY db,sceneIndex,changeIndex""",cat,src,src)
    result = dict(id=src,path=path,present=bool(providers),callers=inbound,mapping=mapping,versions=versions)
    if not providers:
        require(not inbound and not mapping and not versions,'Unexpected references to absent scene')
        return result
    p, = providers
    sid,n = p['sid'],p['ordinal']
    require('archive/pc/'+p['name']==archive['path'] and p['sha'],'Source archive changed')
    actors = rows(db['repair-lipsync'], """SELECT k,slot,slotByte,actor,voice,voiceByte,label,role,
        entry,provider,present FROM actor WHERE cat=? AND src=? AND sid=? AND ordinal=?
        ORDER BY slot,actor,k""",cat,src,sid,n)
    for m in mapping:
        require(m['present'] and key(m['path'])==m['provider'] and
                stock.execute('SELECT 1 FROM providers WHERE k=?',(m['provider'],)).fetchone() and
                any((a['voice'],a['entry'],a['provider'],a['present'])==
                    (m['voice'],m['entry'],m['provider'],1) for a in actors),'Missing mapped actor')
    lines = rows(db['close-dialogue'], """SELECT src,path,line,ruid,byte,speaker,voice,slot,locales FROM lines
        WHERE cat=? AND sid=? AND ordinal=? ORDER BY line""",cat,sid,n)
    require(lines and all(r.pop('src')==src and r.pop('path')==path and r['ruid'] not in (None,'0')
                          for r in lines),'Dialogue owner mismatch')
    result.update(physical=p,actors=actors,lines=lines)
    return result


def compare(left,right):
    def by_id(records):
        result = defaultdict(list)
        for r in records:
            result[r['ruid']].append(r)
        return result

    def voice(values):
        v, = {r['voice'] for r in values}
        return v

    a,b = by_id(left['lines']),by_id(right['lines'])
    joined = []
    for uid in sorted(a.keys() & b.keys()):
        x,y = voice(a[uid]),voice(b[uid])
        kind = 'unknown' if not x or not y else 'same' if x==y else 'different'
        joined.append(dict(ruid=uid,left=[t['line'] for t in a[uid]],right=[t['line'] for t in b[uid]],
                           leftVoice=x,rightVoice=y,voiceMatch=kind))
    return dict(left=left['id'],right=right['id'],leftIds=len(a),rightIds=len(b),
                onlyLeft=sorted(a.keys()-b.keys()),onlyRight=sorted(b.keys()-a.keys()),
                shared=len(joined),voiceCounts=dict(sorted(Counter(t['voiceMatch'] for t in joined).items())),
                matches=joined)


def evidence(stock, db, cat, owner, available):
    src = owner['id']
    claims = rows(db['source-gaps'], """SELECT o.k,a.path,o.slot,o.sha256,o.digestMismatch,
        a.peerProviders FROM owners o JOIN attribution a USING(cat,k) WHERE o.cat=? AND o.src=?
        ORDER BY o.slot""",cat,src)
    require({r['k'] for r in claims}=={a['k'] for a in owner['actors']},'Gap actor drift')
    for g in claims:
        require(g['k'] in available and key(g['path'])==g['k'] and not g['peerProviders'] and
                not stock.execute('SELECT 1 FROM providers WHERE k=?',(g['k'],)).fetchone() and
                g.pop('sha256')==owner['physical']['sha'], 'Import provenance mismatch')
        ref, = rows(db['repair-refs'], """SELECT byte,flag,bindings FROM slot
            WHERE cat=? AND src=? AND k=? AND pos=?""",cat,src,g['k'],g['slot'])
        ref['bindings'] = json.loads(ref['bindings'])
        require(sorted(t[2] for t in ref['bindings'])==
                sorted(t['slotByte'] for t in owner['actors'] if t['k']==g['k']),'Actor bytes changed')
        g.update(ref)
    return claims


def analyze(cat, stock, folder, db, gaps, files, paths, pairs):
    archive, = [r for r in files['files'] if r['path']==ARCHIVE]
    available = {r['key'] for r in gaps['exceptions'] if r['path'].startswith(BASE+'lipsync\\')}
    counters = Counter(extraScenes=0,extraImports=0,actorBindings=0,extraInbound=0,
                       extraMappings=0,versionLinks=0,digestMismatches=0,
                       numberedScenes=0,questSceneNodes=0,phaseCallers=0,numberedMappings=0,
                       sharedDialogue=0,sameVoice=0,differentVoice=0,unknownVoice=0,
                       peerFiles=sum(v['sameBytes'] for v in archive['comparisons'].values()))
    result = []
    examples = []
    phases, direct = set(),set()
    for path in paths:
        extra = scene(cat,stock,folder,db,path,archive)
        peer = scene(cat,stock,folder,db,pairs[path],archive)
        require(peer['present'],'Numbered scene absent')
        row = dict(unnumbered=extra,numbered=peer)
        counters['numberedScenes'] += 1
        counters['numberedMappings'] += len(peer['mapping'])
        for r in peer['callers']:
            if any(n.endswith('.questphase') for n in r['names']):
                phases.add(r['src'])
                if any(f['kind']=='questSceneNodeDefinition' and f['field']=='sceneFile' for f in r['bindings']):
                    direct.add(r['src'])
        nodes = sum(v['kind']=='questSceneNodeDefinition' and v['field']=='sceneFile'
                    for r in peer['callers'] for v in r['bindings'])
        counters['questSceneNodes'] += nodes
        entries = sorted({m['entry'] for m in peer['mapping']})
        title = peer['path'].split('\\')[-1]
        detail = (f"{nodes} quest scene node bindings. English map row {entries[0]} has "
                  f"{len(peer['mapping'])} supplied actor mappings.")
        if extra['present']:
            claims = extra['imports'] = evidence(stock,db,cat,extra,available)
            diff = row['dialogue'] = compare(extra,peer)
            vc = diff['voiceCounts']
            counters.update(extraScenes=1,extraImports=len(claims),actorBindings=len(extra['actors']),
                            extraInbound=len(extra['callers']),extraMappings=len(extra['mapping']),
                            versionLinks=len(extra['versions']),
                            digestMismatches=sum(x['digestMismatch'] for x in claims),
                            sharedDialogue=diff['shared'],sameVoice=vc.get('same',0),
                            differentVoice=vc.get('different',0),unknownVoice=vc.get('unknown',0))
            detail += (f" The unnumbered scene shares {diff['shared']} of its {diff['leftIds']} dialogue IDs. "
                       f"{vc.get('different',0)} have a different voice tag.")
        else:
            detail += " The unnumbered scene is absent in this build."
        examples.append(dict(id=peer['id'],title=title,detail=detail))
        result.append(row)
    require(counters['extraImports']==len(available),'Incomplete mq062 coverage')
    counters.update(phaseReferences=len(phases),phaseCallers=len(direct))
    return dict(snapshot=gaps['snapshot'],archive=archive,counts=dict(counters),examples=examples,pairs=result)


def build():
    meta = json.loads((DEST/'current.json').read_bytes())
    folder = DEST/meta['generation']
    gaps,files = (read(name,meta) for name in ('source-gaps','source-files'))
    report = dict(version='source-scenes-1',generation=meta['generation'],catalogs={},comparison=[])
    with ExitStack() as stack:
        def database(p):
            return stack.enter_context(open_readonly(p))
        db = {name:database(DEST/(name+'.sqlite')) for name in
              ('source-gaps','repair-refs','close-dialogue','repair-lipsync','repair-versions')}
        db['index'] = database(folder/'index.sqlite')
        pairs = {
            BASE+'mq062_hook_briefing_audiocall.scene': BASE+'mq062_01_hook_briefing_audiocall.scene',
            BASE+'mq062_stealth_cells_audiocall.scene': BASE+'mq062_04_stealth_cells_audiocall.scene',
        }
        paths = sorted({BASE+r['path'].split('\\')[-2]+'.scene' for g in gaps.values()
                        for r in g['exceptions'] if r['path'].startswith(BASE+'lipsync\\')})
        require(set(paths)==set(pairs),'Unexpected mq062 scene set')
        for cat in ROOTS:
            snapshot, = db['close-dialogue'].execute('SELECT snapshot FROM metadata WHERE cat=?',(cat,)).fetchone()
            require(snapshot==gaps[cat]['snapshot'],'Dialogue snapshot mismatch')
            page = analyze(cat,database(current(HOME,cat)),folder,db,gaps[cat],files[cat],paths,pairs)
            report['catalogs'][cat] = page
            print(cat,page['counts'],flush=True)
    old,new = (report['catalogs'][cat] for cat in ('stock25','stock251'))
    for a,b in zip(old['pairs'],new['pairs'],strict=True):
        x,y = a['numbered'],b['numbered']
        def supplied(t):
            return sorted((m['language'],m['voice'],m['provider']) for m in t['mapping'])
        def callers_for(t):
            return sorted(r['src'] for r in t['callers'])
        require(x['id']==y['id'] and supplied(x)==supplied(y) and callers_for(x)==callers_for(y),
                'Numbered peer changed')
        def field_counts(peer):
            return Counter((r['src'],t['kind'],t['field']) for r in peer['callers'] for t in r['bindings'])
        delta = field_counts(y)
        delta.subtract(field_counts(x))
        changes = [dict(src=caller,kind=kind,field=field,change=n,self=caller==x['id'])
                   for (caller,kind,field),n in sorted(delta.items()) if n]
        common = compare(x,y)
        require(not common['onlyLeft'] and not common['onlyRight'] and
                not common['voiceCounts'].get('different'),'Peer dialogue changed')
        report['comparison'].append(dict(scene=x['id'],sharedDialogue=common['shared'],
            bindingChanges=changes,
            sameCallerIds=True,sameVoiceProviders=True,sameHeader=x['physical']['sha']==y['physical']['sha'],
            map25=sorted({r['entry'] for r in x['mapping']}),map251=sorted({r['entry'] for r in y['mapping']})))
    c = new['counts']
    require(old['counts']['extraScenes']==0 and c['extraScenes']==2 and c['extraImports']==5
            and not any(c[k] for k in ('extraInbound','extraMappings','versionLinks','digestMismatches')),
            'Revisit unnumbered scene attribution')
    old['summary'] = ("Both numbered mq062 calls have quest references and English lip-sync mappings. "
                      "The two unnumbered owners of the five 2.51 imports are absent here.")
    new['summary'] = ("Five missing lip-sync imports belong to two additional unnumbered mq062 scenes. "
                      "Neither scene has an indexed caller. The numbered scenes retain their supplied voice mappings.")
    for cat,page in report['catalogs'].items():
        n = page['counts']
        page['findings'] = [
            dict(title='Numbered calls',detail=(
                 f"{n['questSceneNodes']} scene node fields across {n['phaseCallers']} quest phases "
                 "reference the two numbered scenes. "
                 "The English mapping rows move between builds. The scene IDs, caller IDs, voice tags and "
                 "provider IDs agree. Conditions and self-references are retained separately in the evidence.")),
            dict(title='Additional files',detail=(
                 "Both unnumbered scenes are absent here. There is no evidence that an animation provider "
                 "for those five imports was lost between versions." if cat=='stock25' else
                 f"Six actor fields bind five imports. The two scenes have no direct or preview mapping and no "
                 f"scene version link. Their source archive matches {n['peerFiles']} comparison files. "
                 "All corresponding game entries pass the archive digest check.")),
            dict(title='Dialogue comparison',detail=(
                 f"In 2.51 the unnumbered and numbered scenes share {c['sharedDialogue']} dialogue IDs. "
                 f"{c['sameVoice']} share a voice tag, {c['differentVoice']} differ and {c['unknownVoice']} "
                 "lack a comparable tag. Matching dialogue does not establish a substitute or runtime activation."))]
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args = parser.parse_args()
    evidence_report = build()
    if args.check:
        require(json.loads(REPORT.read_bytes())==evidence_report,'mq062 scene comparison drift')
    else:
        REPORT.write_text(json.dumps(evidence_report,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
