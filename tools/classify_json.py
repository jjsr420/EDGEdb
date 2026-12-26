"""Classify every missing stock251 localization JSON against native selectors and shipped keys."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.paths import fresh_root
from edgedb.names import depot_id
from edgedb.stock import game_root
from edgedb.storage import HOME, current, open_readonly
from edgedb.structures import Objects
from tools.re_record_lookup import CAT, EXE_SHA, Image, need

PLAN = ROOT / 'planning'
OUT = PLAN / 'classify-json.json'


def key(path):
    return 'depot:' + depot_id(path)


def native(im):
    """Revalidate static observations only on the pinned executable."""
    fields = {}
    for name, label, op, offset in [
        ('langCode',0x38b9ccf,0x38b9d19,0), ('onscreensPath',0x38b9e11,0x38b9e59,8),
        ('subtitlePath',0x38b9f54,0x38b9f9c,16), ('subtitleGroup',0x38b749f,0x38b74e9,0),
        ('subtitleFile',0x38b75e1,0x38b7629,8), ('stringId',0x38b808f,0x38b80d9,0),
        ('femaleVariant',0x38b81e9,0x38b8231,8), ('maleVariant',0x38b8344,0x38b838c,40),
        ('languageCode',0x9d1cb8,0x9d1d00,0), ('voiceverMapReport',0x9d1df8,0x9d1e40,8),
        ('lengthMapReport',0x9d1f3b,0x9d1f89,16), ('voMapChunks',0x9d2231,0x9d227c,24)]:
        im.text(label, name)
        im.check(op, '4533c0' if not offset else '41b8' + offset.to_bytes(4,'little').hex())
        fields[name] = dict(offset=offset, registration=hex(label))
    for label, name, store, read in [
        (0x38ba1c6,'localizationPersistenceLocDataMap',0x38ba239,0x38bc233),
        (0x38b7856,'localizationPersistenceSubtitleMap',0x38b78c9,0x38bdb92),
        (0x38b85b6,'localizationPersistenceSubtitleEntries',0x38b8629,0x38be780),
        (0x38b9496,'localizationPersistenceOnScreenEntries',0x38b9509,0x38bbae5),
        (0x9d24b6,'locVoLanguageDataMap',0x9d2529,0x9d6b91),
        (0x9d1486,'locVoiceoverMap',0x9d14f9,0x9d3d7a),
        (0x9d3216,'locVoiceoverLengthMap',0x9d3289,0x9d3f34)]:
        im.text(label,name)
        need(im.relative(store,7)==im.relative(read,7),'Changed class token for '+name)
    for a, value in [(0x9de49c,'LocalizationManager/ReloadOnScreensAndSubtitles'),
                     (0x38bd5de,'RepositoryBase/LoadSubtitles'),(0x38be399,'repositoryBase/onLoaded'),
                     (0x9d46d1,'VoDatabase/VoStorage/LoadData'),(0x9d6873,'VoDatabase/LoadLanguageDataMaps')]:
        im.text(a,value)
    maps = {}
    for j,(load,call) in enumerate([(0x9d6384,0x9d6390),(0x9d64e7,0x9d6535),
        (0x9d63e2,0x9d63f6),(0x9d6551,0x9d659c),(0x9d6448,0x9d645c),(0x9d65b8,0x9d6603),
        (0x9d64ae,0x9d64c2),(0x9d661f,0x9d666a),(0x9db7af,0x9db7c8),(0x9db7db,0x9db7f4)]):
        init = (0x4b964+j*64) if j<8 else (0x4bde4+(j-8)*64)
        path = im.text(init)
        im.call(init+7,0x5642a0)
        need(im.relative(init+19,7)==im.relative(load,7),'Map reference changed')
        im.call(call,0x356500 if j<8 else 0x38baef0)
        maps[key(path)] = dict(path=path, initializer=hex(init), consumer=hex(call))
    for a,b in [(0x38bd669,0x38beb80),(0x38be431,0x38bea60)]:
        need(im.lea(a)==b,'Changed completion dispatch')
    for a,b in [(0x38baf5f,0x356500),(0x38bafba,0x38bc210),(0x38bb04a,0x3808d0),
                (0x38bb11f,0x3808d0),(0x9de875,0x38bd0e0),(0x38bd1a2,0x356500),
                (0x38bebb3,0x38bdaf0),(0x38bdd41,0x38be070),(0x38be197,0x3583e0),
                (0x38bea92,0x38be6b0),(0x38be73b,0x3055d0),(0x38be78a,0x3055d0),
                (0x38be7fe,0x38be8a0),(0x38be82e,0x38be8a0),(0x38bf30d,0x38bba10),
                (0x38bba94,0x356500),(0x9d6d06,0x306380),(0x9d57ae,0x9d5550),
                (0x9d57d6,0x9d5550),(0x9d57e9,0x9d5550),(0x9d57fc,0x9d5550),
                (0x9d5a3c,0x9d4090),(0x9d41ec,0x356500),(0x9d449d,0x356500),
                (0x9d4b39,0x9d3cd0),(0x9d4ba9,0x9d3cd0),(0x9d4b50,0x9d3e70)]:
        im.call(a,b)
    for addr,code in [(0x38bb0bb,'4c8b6308'),(0x38bb194,'4c8b6310'),
         (0x9de700,'48394a08740a'),(0x9de850,'48394a08740a'),(0x9de860,'4885d27415'),
         (0x38bd150,'488b034885c0750d'),(0x38bd1ca,'4d85ed7470'),(0x38bdb53,'8b415885c0'),
         (0x38bdb5e,'80795c00'),(0x38bdc17,'4c8d6308'),(0x38bdcac,'498b04244883c310'),
         (0x38bdcb9,'4983c410483bdf'),(0x38be707,'488b4828'),(0x38be722,'4885c9'),
         (0x38be740,'84c0'),(0x38be7e0,'488b034c8d4b08'),(0x38be7ee,'48c1e920488d55f733c8'),
         (0x38be803,'f7433cffffff3f7627'),(0x38be861,'4883c610493bf6'),
         (0x38bf317,'4885c0744b'),(0x9d6ca0,'4533e4'),(0x9d6cf8,'44396324750d488d5308488d4b18'),
         (0x9d5630,'483933740e4883c328'),(0x9d57b6,'44397d8c'),(0x9d598f,'488b7f10'),
         (0x9d4180,'488b5918'),(0x9d41f5,'4180795c03'),(0x9d4362,'4883c308'),
         (0x9d444a,'488b58308b403c'),(0x9d3d0e,'4885c9'),(0x9d3ed2,'4885c9')]:
        im.check(addr, code)
    for a,b,branch in [(0x38bdb58,0x38bdce0,'84'),(0x38bdb62,0x38bdce0,'85'),
                       (0x38bdcc0,0x38bdc20,'85'),(0x38be725,0x38be847,'84'),
                       (0x38be742,0x38be847,'84'),(0x38be868,0x38be700,'85'),
                       (0x9d57ba,0x9d5b1a,'84'),(0x9d41fa,0x9d42e4,'84'),
                       (0x9d3d11,0x9d3e41,'84'),(0x9d3ed5,0x9d403b,'84')]:
        im.check(a,'0f'+branch)
        need(im.relative(a,6)==b,'Different branch '+hex(a))
    return dict(sha256=EXE_SHA,checks=im.checks,fields=fields,maps=maps,
        sites=dict(subtitleLanguage='0x9de850',subtitleMap='0x38bd1a2',copyFile='0x38bdc17',
                   requestFile='0x38be197',skipResult='0x38be847',onScreen='0x38bf30d',
                   voiceNormalize='0x9d6cf8',voiceLanguage='0x9d5630',voiceChunk='0x9d41ec',
                   voiceState3='0x9d42e4',lengthReport='0x9d449d'))


def selectors(owners, stock, folder, idx):
    """Rejoin typed selectors to import positions, including supplied siblings."""
    result = {}
    for owner in sorted(owners):
        (sid,ordinal,sha), = stock.execute('SELECT sid,ordinal,sha FROM inspections WHERE k=?',(owner,)).fetchall()
        obj = Objects(folder,idx,dict(sha=sha))
        imports = {i:dst for i,dst in stock.execute(
            "SELECT pos,dst FROM edges INDEXED BY by_source WHERE src=? AND sid=? AND ordinal=? AND label='h'",
            (owner,sid,ordinal))}
        records = defaultdict(dict)
        for path,_,at,_,mode,value,i in obj.fields(1):
            if mode=='import' or path.endswith(('.langCode','.languageCode','.subtitleGroup')):
                entry,prop = path.split('.',1)
                records[entry][prop] = (imports[i] if mode=='import' else value, at, i)
        result[owner] = (sid,ordinal,records)
    return result



def classify(info, fresh, trace, stock, maps):
    gaps = {r['key']:r for r in fresh['missing'] if r['kind']=='json'}
    supplied = {k for k, in stock.execute('SELECT DISTINCT k FROM providers')}
    need(len(gaps)==5460 and not set(gaps)&supplied, 'Different JSON population')
    routes = {}
    for owner,m in info['maps'].items():
        for entry,values in maps[owner][2].items():
            if 'subtitlePath' in values:
                locale = values['langCode'][0]
                routes[values['subtitlePath'][0]] = dict(index=owner,locale=locale,entry=entry,
                                                        fieldAt=values['subtitlePath'][1])
    files = defaultdict(dict)
    for owner,route in routes.items():
        if owner not in supplied:
            need(route['locale']=='db-db','Missing language map')
            continue
        for entry,values in maps[owner][2].items():
            target,at,_ = values['subtitleFile']
            files[owner].setdefault(target,dict(entry=entry,at=at))
    out = {}
    counts = Counter()
    def verify(k, links):
        slots = set()
        for x in links:
            sid,n,entries = maps[x['owner']]
            entry,prop = x['field'].split('.')
            values = entries[entry]
            need(values[prop]==(k,x['at'],x['slot']), 'Typed selector changed')
            slots.add((x['owner'],sid,n,x['slot'],x['importAt'],4))
            if 'language' in x:
                lang = values.get('languageCode') or values.get('langCode')
                need(lang[:2]==(x['language'],x['languageAt']), 'Language mismatch')
            else:
                need(values['subtitleGroup'][1]==x['groupAt'],'Group mismatch')
        need(slots==set(map(tuple,gaps[k]['slots'])),'Selector differs from fresh import')
        need(key(gaps[k]['path'])==k,'Incorrect target ID')
        counts['fields']+=len(links)
    for g in trace['groups']:
        items = [it for it in g['items'] if it['events']]
        for row in g['byLocale']:
            k = row['k']
            verify(k,row['links'])
            owner, = {x['owner'] for x in row['links']}
            need(k in files[owner] and routes[owner]['locale']==row['locale'],'Unselected subtitle owner')
            groups = [maps[owner][2][link['field'].split('.')[0]]['subtitleGroup'][0] for link in row['links']]
            matched = []
            bound = Counter()
            for it in items:
                uid = it['ruid']
                hits = [r for r in trace['matches'].get(uid,[]) if r['locale']==row['locale']
                        and r['mask'] and r['k'] in files[owner] and r['k'] in supplied]
                bound[it['status']]+=1
                if hits:
                    first = hits[0]
                    matched.append(dict(stringId=uid,entries=len(hits),file=first['k'],selector=files[owner][first['k']],
                                        entry=first['entry'],offset=first['at'],mask=first['mask']))
                    counts['sameMapEntries']+=len(hits)
            flags = ['handled']
            if not items:
                kind='noEvent'
                detail='The same-stem scene has no decoded dialogue or choice binding.'
            elif len(matched)==len(items):
                kind='sameMap'
                detail=('If the same-stem scene requests these IDs, other files on this language map contain all of them. '
                        'Selection and variant availability remain unverified.')
                flags.append('conditional')
            elif bound['no content']:
                kind='uncovered'
                detail='The same-stem scene binds IDs with no supplied or embedded text.'
                flags.append('risk')
            else:
                kind='embedded'
                detail='The same-stem scene has embedded choices only. Their use is unverified.'
                need(bound['embedded only']==len(items),'Different coverage')
            counts[kind]+=1
            counts['subtitleFiles']+=1
            out[k] = dict(reason='If selected, the subtitle map queues this key and skips a null resource. '+detail,
                flags=flags, route=kind, locale=row['locale'], map=owner, groups=groups,
                selectorOffsets=[x['at'] for x in row['links']], candidate=g['candidate']['k'],
                partial=g['partial'], eventItems=len(items), coverage=dict(bound), sameMapMatches=matched)
    for row in trace['selectors']:
        k = row['k']
        verify(k,row['links'])
        language, = {x['language'] for x in row['links']}
        en = row['englishControl']
        need(en['k'] in supplied,'Missing English comparison')
        active = [x for x in row['links'] if x['owner'] in info['maps']]
        flags = []
        if not active:
            kind='untracedMap'
            reason=('This language selector occurs only in an autogenerated VO map outside the traced map list.'
                    if language!='db-db' else 'The db-db selector occurs only in the final map outside the traced map list.')
        elif language=='db-db':
            flags=['handled']
            kind='databaseMap'
            reason=('The db-db row names this '+('subtitle' if row['file']=='subtitles.json' else 'on-screen')+
                    ' map. Its loader skips an unsuccessful result. Selection of db-db is unverified.')
        else:
            need(row['kind']=='language','Unknown active selector')
            flags=['handled','risk']
            length = row['file']=='stringidvariantlengthsreport.json'
            for x in active:
                entries = maps[x['owner']][2]
                pos,prop = x['field'].split('.')
                chunks = [v[0] for f,v in entries[pos].items() if f.startswith('voMapChunks[')]
                if prop=='voiceverMapReport':
                    need(not chunks,'Report shadowed by chunks')
                    counts['promotedReportFields']+=1
                elif prop.startswith('voMapChunks['):
                    counts['explicitChunkFields']+=1
                else:
                    need(prop=='lengthMapReport' and length,'Unexpected VO selector')
                    counts['lengthFields']+=1
                need(any(v[0]==en['k'] for entry in entries.values()
                         if entry['languageCode'][0]=='en-us' for v in entry.values()),
                     'English control missing from the same VO map')
            kind='length' if length else 'voice'
            reason=(f'If {language} is selected, the VO loader requests this '+
                    ('length report' if length else 'chunk')+
                    ' and skips an empty resource at completion. The selected archives contain English voice packs only.')
        counts[kind]+=1
        out[k] = dict(reason=reason,flags=flags,route=kind,locale=row['locale'],language=language,
                      activeMapLinks=len(active),selectors=row['links'],englishComparison=en)
    need(set(gaps)==set(out) and counts['fields']==5586,'Incomplete coverage')
    counts.update(f for r in out.values() for f in r['flags'])
    counts.update(ids=len(out),subtitleMaps=len(files),nativeMaps=len(info['maps']))
    return dict(counts=dict(counts), subtitleRoutes=routes, byID=dict(sorted(out.items())))


def build(root):
    fresh = json.loads((PLAN/'fresh-imports.json').read_bytes())
    history = json.loads((PLAN/'trace-text.json').read_bytes())
    meta = json.loads((HOME/'structures'/'current.json').read_bytes())
    trace = history['catalogs'][CAT]
    path = current(HOME,CAT)
    need(fresh['catalog']==CAT and fresh['snapshot']==trace['snapshot']==meta['catalogs'][CAT]['snapshot']
         and path.stem==CAT+'-'+fresh['snapshot'] and fresh['generation']==history['generation']==meta['generation'],
         'Catalog or structures changed')
    info = native(Image(game_root(root)/'bin/x64/Cyberpunk2077.exe'))
    voices = sorted(r['name'] for r in fresh['sources'] if '_voice.archive' in r['name'])
    need(voices==['content/lang_en_voice.archive','ep1/lang_en_voice.archive'],'Different VO archive set')
    owners = {s[0] for r in fresh['missing'] if r['kind']=='json' for s in r['slots']}
    folder = HOME/'structures'/fresh['generation']
    with closing(open_readonly(path)) as stock, closing(open_readonly(folder/'index.sqlite')) as idx:
        results = classify(info,fresh,trace,stock,selectors(owners,stock,folder,idx))
    return dict(catalog=CAT,snapshot=fresh['snapshot'],generation=fresh['generation'],
                native=info,voiceArchives=voices,**results)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path,nargs='?',default=fresh_root())
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    doc=build(args.root)
    if args.check:
        need(doc==json.loads(OUT.read_bytes()),'JSON classification changed')
    else:
        OUT.write_text(json.dumps(doc,indent=2)+'\n',encoding='utf8',newline='\n')
    print(doc['counts'])
