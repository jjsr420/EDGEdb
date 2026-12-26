"""Offline 2.51 lip-sync lookup evidence. Reads a pinned image as data, never runs it."""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json, os, sys
from pathlib import Path
from struct import unpack_from

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.paths import fresh_root
from edgedb.names import depot_id
from edgedb.stock import game_root
from edgedb.storage import HOME, current, open_readonly
from tools.compare_game_source import _identity, _inspect

PLAN = ROOT/'planning'
OUT = PLAN/'re-lipmap.json'
CAT = 'stock251'
IMAGE = 'd9e567071cf23b4d7ba2cc6c2e9c2333da43292aba3a5a5405c4752b90d299b2'


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def native(root):
    path = game_root(root)/'bin/x64/Cyberpunk2077.exe'
    state = _inspect(path)
    need(isinstance(state, tuple) and state[2] == 87607760, 'Unexpected executable')
    with path.open('rb') as f:
        data = f.read()
        need(_identity(os.fstat(f.fileno())) == state == _inspect(path), 'Image changed')
    need(sha256(data).hexdigest() == IMAGE, 'Static evidence requires the exact reviewed 2.51 executable')
    pe, = unpack_from('<I',data,60)
    count, = unpack_from('<H',data,pe+6)
    opt, = unpack_from('<H',data,pe+20)
    sections = [unpack_from('<III', data, pe+24+opt+i*40+12) for i in range(count)]
    def at(rva):
        return next(start+rva-base for base,size,start in sections if base <= rva < base+size)
    def destination(rva, width):
        return rva+width+unpack_from('<i',data,at(rva)+width-4)[0]
    def literal(rva):
        pos = at(destination(rva,7))
        return data[pos:data.index(0,pos,pos+100)].decode('ascii')
    def calls(sites, target):
        for site in sites:
            need(data[at(site)] == 0xe8 and destination(site,5) == target, 'Unexpected call destination')
    def property_row(name, registration, argument, offset):
        need(literal(registration) == name, 'Unexpected registered property')
        pos = at(argument)
        if offset:
            need(data[pos:pos+2] == b'\x41\xb8' and unpack_from('<I',data,pos+2)[0] == offset,
                 'Different property offset')
        else:
            need(data[pos:pos+3] == b'\x45\x33\xc0', 'Nonzero property offset')
        return dict(field=name,offset=offset,registrationRva=hex(registration))
    props = [
        ('languageCodeName',0x7db3d9,0x7db421,0x40), ('scenePaths',0x7db524,0x7db56c,0x48),
        ('sceneEntries',0x7db82c,0x7db87c,0x58), ('actorVoiceTags',0x7daddd,0x7dae29,0),
        ('animSets',0x7daf29,0x7daf71,0x10), ('actors',0x2dfa43f,0x2dfa489,0x80),
        ('playerActors',0x2dfa728,0x2dfa770,0x90), ('voicetagId',0x2e2caa2,0x2e2caeb,8),
        ('voicetagId',0x2e2ee22,0x2e2ee6b,0x20), ('lipsyncAnimSet',0x2e2d662,0x2e2d6ab,0x1a8),
        ('lipsyncAnimSet',0x2e2f0b2,0x2e2f0fb,0xd8), ('resouresReferences',0x2dfb9a9,0x2dfb9f4,0x150),
        ('lipsyncAnimSets',0x2e0e2c5,0x2e0e310,0x50), ('lipsyncAnimSet',0x2e0afb7,0x2e0afff,0),
        ('asyncRefLipsyncAnimSet',0x2e0b0ef,0x2e0b139,0x18)]
    properties = [property_row(*r) for r in props]
    need(literal(0x7db1a6) == 'animLipsyncMapping' and
         destination(0x7db219,7) == destination(0x2f135bd,7), 'Different map type')
    prefix, dot, ext = map(literal,(0x2f12e73,0x2f12ed0,0x2f12ee3))
    calls([0x2f12eb9,0x2f12ec8,0x2f12edb,0x2f12eee],0x2975c0)
    calls([0x2f3ebc9],0x2f12e00)
    calls([0x2f3ef1e,0x2f3ef8e],0x2f13570)
    calls([0x2f12f9b,0x2f13709,0x2f137ac],0x3583e0)
    need(destination(0x2f3eef0,6) == destination(0x2f3ef60,6) and
         unpack_from('<I',data,at(destination(0x2f3eef0,6)))[0] == 0xffffffff, 'Unexpected skip value')
    # Site labels describe the manual static reading of this exact image.
    return dict(sha256=IMAGE, file='bin/x64/Cyberpunk2077.exe', properties=properties,
        pathPattern=prefix+'{language}'+dot+ext,
        sites={k:hex(v) for k,v in dict(pathBuilder=0x2f12e00,mapRequest=0x2f12f9b,
          actors=0x2f3ef1e,playerActors=0x2f3ef8e,selector=0x2f13570,sceneLowerBound=0x2f13640,
          exactScene=0x2f13678,firstVoice=0x2f136b2,mappedRequest=0x2f13709,
          localIndexBounds=0x2f13758,localRequest=0x2f137ac,emptySlot=0x2f137f0).items()},
        rules=['Both actor loops skip a zero voice or the 0xffffffff lipsyncAnimSet sentinel.',
               'Look up the exact unsigned scene ID in sorted scenePaths, then the first matching actorVoiceTags position.',
               'Request the nonzero animSets key at that position. A nonzero key is not proof of file availability.',
               'If the map is unusable or lookup misses or yields zero, test the actor loop index against lipsyncAnimSets.',
               'In range use asyncRefLipsyncAnimSet first, then lipsyncAnimSet for a zero key. Out of range append an empty slot.'])


def replay(info, db, catalog):
    language, = [r[0] for r in db.execute('SELECT DISTINCT language FROM mapping WHERE cat=?',(CAT,))]
    path = info['pathPattern'].format(language=language)
    key = 'depot:'+depot_id(path)
    need(catalog.execute('SELECT 1 FROM providers WHERE k=?',(key,)).fetchone(), 'Missing language map')
    scenes,entries = [],[]
    rows = db.execute('SELECT * FROM mapping WHERE cat=? ORDER BY entry,tagByte',(CAT,))
    for r in rows:
        if r['entry'] == len(scenes):
            scenes.append(int(r['scene'][6:]))
            entries.append([])
        need(r['entry'] == len(scenes)-1 and scenes[-1] == int(r['scene'][6:]), 'Unexpected scene row')
        entries[-1].append(r)
    need(scenes == sorted(set(scenes)), 'Scene table is not strictly increasing')
    repeats = 0
    for entry in entries:
        per_voice = defaultdict(list)
        for x in entry:
            per_voice[x['voice']].append(x['provider'])
        for values in per_voice.values():
            need(len(set(values)) == 1, 'Repeated voice has distinct targets')
            repeats += int(len(values)>1)
    totals = Counter()
    by_id = defaultdict(Counter)
    examples = {}
    missing = []
    for a in db.execute('SELECT * FROM actor WHERE cat=? ORDER BY sid,ordinal,slot,actor',(CAT,)):
        need(a['voice'] and int(a['voice']) and 0 <= a['slot'] < 0xffffffff, 'Unusable actor binding')
        scene = int(a['src'][6:])
        pos = bisect_left(scenes,scene)
        choice = None
        if pos == len(scenes) or scenes[pos] != scene:
            state = 'sceneMiss'
        else:
            choice = next((x for x in entries[pos] if x['voice'] == a['voice']),None)
            if not choice:
                state = 'voiceMiss'
            else:
                need(choice['provider'] != 'depot:0', 'Zero mapping key needs a separate branch')
                state = 'presentUses' if choice['present'] else 'absentUses'
        need((choice['provider'] if choice else None) == a['provider']
             and (state == 'presentUses') == bool(a['present']), 'Earlier map comparison differs')
        by_id[a['k']][state] += 1
        totals[state] += 1
        if state not in examples or state == 'absentUses':
            proof = dict(scene=a['src'],path=a['owner'],sid=a['sid'],ordinal=a['ordinal'],actor=a['actor'],
                         original=a['k'],voice=a['voice'],entry=a['entry'],provider=a['provider'],mappedPath=a['path'])
            if choice:
                proof.update(tagByte=choice['tagByte'],refByte=choice['refByte'])
            examples.setdefault(state,proof)
            if state == 'absentUses':
                missing.append(proof)
    counts = dict(totals,actorRows=sum(totals.values()),ids=len(by_id),mapEntries=len(scenes),
                  mapTags=sum(map(len,entries)),repeatedPairs=repeats,
                  presentIDs=sum(c['presentUses']>0 for c in by_id.values()),
                  fullyCoveredIDs=sum(c['presentUses']==sum(c.values()) for c in by_id.values()),
                  mixedIDs=sum(0<c['presentUses']<sum(c.values()) for c in by_id.values()),
                  noSuppliedIDs=sum(c['presentUses']==0 for c in by_id.values()))
    return dict(map=dict(language=language,path=path,key=key), counts=counts,
                examples=examples,missingMappedUses=missing,
                byID={k:by_id[k] for k in sorted(by_id)})


def build(root):
    info = native(root)
    path = current(HOME,CAT)
    prior = json.loads((PLAN/'repair-refs.json').read_bytes())['catalogs'][CAT]
    need(path.stem == CAT+'-'+prior['snapshot'],'Stale evidence')
    with closing(open_readonly(HOME/'structures/repair-lipsync.sqlite')) as db, closing(open_readonly(path)) as stock:
        result = replay(info,db,stock)
    need(result['counts']['actorRows']==prior['counts']['actors'] and
         result['counts']['presentUses']==prior['counts']['localeUses'],'Actor totals changed')
    return dict(catalog=CAT,snapshot=prior['snapshot'],native=info,
        scope='Static lookup replay using previously indexed English scene IDs and voice tags. '
              'No runtime invocation, branch eligibility, fallback array index or playback was observed.',**result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',nargs='?',type=Path,default=fresh_root())
    parser.add_argument('--check',action='store_true')
    args = parser.parse_args()
    result = build(args.root)
    if args.check:
        need(result==json.loads(OUT.read_bytes()),'Lipsync dispatch evidence changed')
    else:
        OUT.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8',newline='\n')
    print(result['counts'])
