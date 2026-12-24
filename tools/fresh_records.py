"""Replay missing TweakDB references directly from a separate, verified pair of game caches."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.compare_game_source import _check_path, _identity, _inventory
from tools.selection_equipment import pools, twid
from edgedb.storage import HOME, open_readonly

PLAN = ROOT / 'planning'
REPORT = PLAN / 'fresh-records.json'
BUILD = '3.0.5832351'
CAT = 'stock251'
FENCE = 'RTDB.SquadFenceBase'
FILES = {'base':'tweakdb.bin','ep1':'tweakdb_ep1.bin'}
PAIR = struct.Struct('<QI')


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read_cache(path, expected):
    stamp = _identity(_check_path(path))
    require(stamp[2] == expected[0], 'Different cache size')
    with path.open('rb') as src:
        require(_identity(os.fstat(src.fileno())) == stamp, 'Cache changed before read')
        raw = src.read()
        require(_identity(os.fstat(src.fileno())) == stamp, 'Cache changed while reading')
    require(_identity(_check_path(path)) == stamp, 'Cache replaced during read')
    require(sha256(raw).hexdigest() == expected[1], 'Different cache contents. Review this build separately.')
    return raw


def records(raw):
    magic, version, fmt, _, start, at, stop, tags = struct.unpack_from('<8I',raw)
    require((magic,version,fmt,start)==(0xbb1db47,8,4,32) and start<at<stop<tags<=len(raw),
            'Unexpected TweakDB format')
    count = struct.unpack_from('<I',raw,at)[0]
    require(stop-at == count*PAIR.size+4, 'Inconsistent record directory length')
    ids = {key for key,_ in PAIR.iter_unpack(memoryview(raw)[at+4:stop])}
    require(len(ids)==count and all(0 < key < 1<<40 for key in ids), 'Invalid record directory')
    return ids, dict(at=at, stop=stop, count=count)


def inspect(raw, listed, other, prior, controls):
    """Use the cache's own scalar and array references. Prior labels never create target IDs."""
    wanted = {int(field['key']) for x in prior.values() for field in x['proof']['fields']}
    for owner, values in controls['padding'].items():
        for name in values:
            wanted.add(twid(owner+'.'+name))

    fields = {}
    uses = defaultdict(dict)
    links = flat_count = 0
    for pool, (kind, _, items, begin, end) in enumerate(pools(raw)):
        direct = kind=='TweakDBID'
        vector = kind=='array:TweakDBID'
        flat_count += (end-begin)//PAIR.size
        for index, (key, slot) in enumerate(PAIR.iter_unpack(memoryview(raw)[begin:end])):
            if slot>=len(items) or key>=1<<40:
                raise ValueError('Invalid field directory entry')
            if key in wanted:
                require(key not in fields, 'Repeated field')
                fields[key] = (kind, begin+index*12, slot, items[slot][0], items[slot][2])
            if not (direct or vector):
                continue
            offset, length, value = items[slot]
            values = (value,) if direct else value
            for n, target in enumerate(values):
                k = int(target)
                if k==0:
                    continue
                links += 1
                if k not in listed:
                    at = offset+length-8*(len(values)-n)
                    require(struct.unpack_from('<Q',raw,at)[0]==k, 'Target value offset differs')
                    ref = (str(key),None if direct else n)
                    require(ref not in uses[k], 'Duplicate reference')
                    uses[k][ref] = (begin+index*12, pool, slot, at)
    require(wanted==fields.keys(), 'At least one prior field disappeared')
    require(uses.keys()==prior.keys(), 'The unresolved ID set changed')
    rows = []
    for key in sorted(uses):
        old = prior[key]
        state = 'edition' if key in other else 'absent'
        require(old['state']==state and twid(old['name'])==key, 'Edition or spelling changed')
        proof = old['proof']
        for f in proof['fields']:
            fid = int(f['key'])
            require(twid(old['name']+'.'+f['field'])==fid, 'Field name differs')
            require(fields[fid][:4]==(f['type'], f['at'], f['entry'], f['valueAt']), 'Flat binding changed')
        inbound = []
        for u in proof['uses']:
            flat = u['flat']
            if u['label']:
                require(twid(u['label'])==int(flat), 'Requesting field name differs')
            at,pool,entry,value_at = uses[key][flat,u['index']]
            require((at,pool,entry)==(u['at'],u['pool'],u['entry']), 'Requesting flat changed')
            inbound.append(dict(label=u['label'], flat=flat, index=u['index'], at=at, valueAt=value_at))
        require(len(uses[key])==len(inbound)==old['uses'] and len(set((u['flat'],u['index']) for u in inbound))==len(inbound),
                'Reference count differs')
        rows.append(dict(id=str(key), name=old['name'], state=state, fields=len(proof['fields']),
                         proposedFields=sum(f['proposed'] for f in proof['fields']), uses=len(inbound), references=inbound))

    padding, offsets = {}, {}
    for owner, values in controls['padding'].items():
        require((twid(owner) in listed)==(owner!=FENCE),'Fence row changed')
        padding[owner], offsets[owner] = {}, {}
        for suffix, expected in values.items():
            fid = twid(owner+'.'+suffix)
            kind,at,slot,value_at,value = fields[fid]
            require((kind,at,slot,value_at,value)==('Float',expected['at'],expected['entry'],expected['valueAt'],expected['value']),
                    'Fence field changed')
            require(struct.unpack_from('<f',raw,value_at)[0]==value,'Float offset differs')
            padding[owner][suffix] = value
            offsets[owner][suffix] = dict(flat=str(fid),at=at,valueAt=value_at)
    fence = next(x for x in rows if x['name']==FENCE)
    callers = Counter(u['label'].rsplit('.',1)[0] for u in fence['references'])
    require(callers==controls['requesters'] and fence['id']==controls['id'], 'Fence requesters changed')
    common = [x for x in rows if x['state']=='absent']
    other_only = [x for x in rows if x['state']=='edition']
    counts = dict(records=len(listed), flats=flat_count, links=links, missingIds=len(rows),
                  missingUses=sum(len(u) for u in uses.values()), otherEditionIds=len(other_only),
                  otherEditionUses=sum(x['uses'] for x in other_only),sharedIds=len(common),
                  sharedUses=sum(x['uses'] for x in common), sharedFields=sum(x['fields'] for x in common),
                  sharedWithFields=sum(bool(x['fields']) for x in common),
                  checkedFields=sum(x['fields'] for x in rows))
    return dict(counts=counts,rows=rows,
                fence=dict(id=fence['id'],requesters=callers,padding=padding,offsets=offsets))


def compare(root):
    root = Path(root)
    require(root.is_absolute() and '..' not in root.parts and not str(root).startswith(('//','\\\\')), 'Local absolute game root required')
    from edgedb.stock import game_root
    root = game_root(root)
    profile = _inventory(BUILD)
    names = json.loads((PLAN/'trace-records.json').read_bytes())
    catalog = names['catalogs'][CAT]
    old = json.loads((PLAN/'p4-records.json').read_bytes())
    require(old['generation']==names['generation'] and old['catalogs'][CAT]['snapshot']==catalog['snapshot'],'Snapshot changed')
    inputs = {ed:read_cache(root/'r6/cache'/file,profile['files']['r6/cache/'+file]) for ed,file in FILES.items()}
    tables = {ed:records(raw) for ed,raw in inputs.items()}
    editions = {}
    with closing(open_readonly(HOME/'structures/p4-resolution.sqlite')) as db:
        for ed,raw in inputs.items():
            digest = sha256(raw).hexdigest()
            previous = old['catalogs'][CAT]['editions'][ed]
            control = catalog['editions'][ed]
            require(control['sha']==previous['sha']==digest, 'Cache does not match indexed catalog')
            sid, = db.execute('SELECT s FROM source WHERE cat=? AND edition=? AND sha=?',(CAT,ed,digest)).fetchone()
            targets = {int(k):json.loads(data) for k,data in db.execute(
                "SELECT k,detail FROM ledger WHERE s=? AND category='target'",(sid,))}
            listed,locations = tables[ed]
            other = tables['ep1' if ed=='base' else 'base'][0]
            result = inspect(raw,listed,other,targets,control['fence'])
            counts, baseline = result['counts'], previous['counts']
            for key, field in [('records','records'), ('flats','flats'), ('links','allRecordLinks'), ('missingUses','missingRecordLinks')]:
                require(counts[key]==baseline[field], key+' total changed')
            editions[ed] = dict(file=FILES[ed], sha256=digest, directory=locations, **result)
    common = [{r['id'] for r in ed['rows'] if r['state']=='absent'} for ed in editions.values()]
    require(common[0]==common[1] and len(common[0])==24,'Changed common IDs')
    return dict(version=1, catalog=CAT, build=BUILD, snapshot=catalog['snapshot'], generation=names['generation'],
                scope='Fresh TweakDB directories and scalar and array links. Indexed names are prior labels checked against numeric keys. No runtime behavior inferred.',
                states=dict(absent='Missing from both record directories',edition='Listed only in the other edition'),
                editions=editions)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--check',action='store_true')
    args = parser.parse_args()
    result = compare(args.root)
    for ed,entry in result['editions'].items():
        print(ed,entry['counts'],entry['fence']['padding'])
    if args.check:
        require(json.loads(REPORT.read_bytes())==result,'Comparison differs from the published receipt')
    else:
        with REPORT.open('x',encoding='utf8',newline='\n') as stream:
            json.dump(result,stream,indent=2)
            stream.write('\n')
