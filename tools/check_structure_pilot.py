"""Re-read the selected in-game vendor definition and its entity from both stock archives."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edgedb.headers import first_block, parse_header
from edgedb.names import depot_id
from edgedb.packages import _unpack, package_slots, read_package
from edgedb.query import Reader
from edgedb.structures import Objects
from edgedb.storage import HOME, current, open_readonly
from tools.index_packages import DEST, ROOTS, payload, verified, stamp

OUTPUT = ROOT/'planning'/'structure-pilot.json'
ENTITY = 'depot:16981794023684367237'
APP = 'depot:6983223067121973451'
EXPECTED = {ENTITY:'4b9af30d6bb296de211c5cbe69831956cb7f7801c68665abf7cfd563b1aa46cd',
            APP:'d3db792bb6683c732d2ed4d19a8890b38f9c2ecb6df9f7712de36080c647914a'}
EXPOSED = 'vendors_ma_vendor_ma_05'
SELECTED = 'vendor_ma_05'


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(raw):
    return sha256(raw).hexdigest()


def outer_fields(block, chunk):
    """Read selected v195 field envelopes and both mapping arrays."""
    table = [unpack_from('<II', block, 40+i*12) for i in range(7)]
    check(0 <= chunk < table[4][1], 'Invalid pilot chunk')
    size, start = unpack_from('<II', block, table[4][0]+24*chunk+8)
    check(160 <= start < start+size <= len(block), 'Invalid pilot chunk size')

    def name(i):
        check(i < table[1][1], 'Pilot name index out of range')
        at = table[0][0]+unpack_from('<I', block, table[1][0]+8*i)[0]
        return block[at:block.index(b'\0', at, sum(table[0]))].decode()

    def fields(pos, end):
        check(block[pos] == 0, 'Expected a class marker')
        pos += 1
        data = {}
        while pos+2 <= end:
            n = unpack_from('<H', block, pos)[0]
            if not n:
                return data, pos+2
            check(pos+8 <= end, 'Short pilot field')
            t, length = unpack_from('<HI', block, pos+2)
            check(4 <= length <= end-pos-4, 'Pilot field outside chunk')
            key, typ = name(n), name(t)
            check(key not in data, 'Ambiguous pilot property')
            at, stop = pos+8, pos+length+4
            if typ == 'CName':
                check(stop-at == 2, 'Invalid pilot CName')
                data[key] = name(unpack_from('<H', block, at)[0])
            elif typ.startswith(('rRef:', 'raRef:')):
                check(stop-at == 2, 'Invalid pilot reference')
                data[key] = (at, unpack_from('<H', block, at)[0])
            elif key in ('resolvedDependencies', 'appearances'):
                count = unpack_from('<I', block, at)[0]
                check(count < 65536, 'Too many pilot entries')
                at += 4
                values = []
                for _ in range(count):
                    if typ == 'array:entTemplateAppearance':
                        value, at = fields(at, stop)
                    elif typ == 'array:handle:appearanceAppearanceDefinition':
                        value = unpack_from('<I', block, at)[0]-1
                        at += 4
                    else:
                        check(typ == 'array:raRef:CResource', 'Unexpected pilot array')
                        value = (at, unpack_from('<H', block, at)[0])
                        at += 2
                    values.append(value)
                check(at == stop, 'Pilot array size mismatch')
                data[key] = values
            pos = stop
        raise ValueError('Unterminated pilot class')

    return fields(start, start+size)[0]


def encoded(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()


def inspect(cat,key,r,folder,index,packages,locations):
    row, = r.db.execute("""SELECT p.*,s.name,s.header,s.idx,s.total,s.stamp,i.sha
        FROM providers p JOIN sources s ON s.id=p.sid JOIN inspections i USING(sid,ordinal)
        WHERE p.k=?""",(key,))
    path = ROOTS[cat]/'archive/pc'/row['name']
    check(row['name']=='content/basegame_4_appearance.archive','Unexpected vendor source')
    state = json.loads(row['stamp'])
    check(stamp(path)==state,'Vendor archive changed')
    archive = verified(path,row['header'],row['idx'],row['total'],tuple(state))
    name = r.name(key)
    check('depot:'+depot_id(name)==key,'Unexpected vendor resource name')
    with path.open('rb') as stream:
        block = first_block(stream,archive,row)
        check(digest(block)==row['sha']==EXPECTED[key],'Unexpected vendor header')
        header = parse_header(block)
        check(header['version']==195,'Vendor CR2W version changed')
        root = outer_fields(block,0)
        choices = root['appearances']
        if key==ENTITY:
            chunk = 0
            index_in_file, = [i for i,entry in enumerate(choices) if entry['name']==EXPOSED]
            chosen = choices[index_in_file]
            check(chosen['appearanceName']==SELECTED,'Appearance name changed')
            position,pointer = chosen['appearanceResource']
            check(1<=pointer<=len(header['imports']) and
                  'depot:'+depot_id(header['imports'][pointer-1]['path'])==APP,'Wrong appearance target')
            check(index_in_file==0,'Unexpected template selection')
        else:
            index_in_file, = [i for i,chunk in enumerate(choices) if outer_fields(block,chunk)['name']==SELECTED]
            chunk = choices[index_in_file]
            check(index_in_file==4 and chunk==97,'Wrong definition order')
        fields = outer_fields(block,chunk)
        references = {}
        if key==ENTITY:
            for n,entry in enumerate(choices):
                references[f'appearances[{n}].appearanceResource'] = entry['appearanceResource']
        else:
            references['proxyMesh'] = fields['proxyMesh']
        for n,pair in enumerate(fields['resolvedDependencies']):
            references[f'resolvedDependencies[{n}]'] = pair
        # Cross-check independently parsed fields with the structural index, including exact offsets.
        ob = Objects(folder,index,row)
        indexed = {f:(at,pos+1) for f,_,at,_,mode,_,pos in ob.fields(chunk) if mode=='import'}
        check(indexed==references,'Vendor field location mismatch')
        edges = dict(r.db.execute("""SELECT pos,dst FROM edges
            WHERE src=? AND sid=? AND ordinal=? AND label='h'""",(key,row['sid'],row['ordinal'])))
        for field,(at,pointer) in references.items():
            check(1<=pointer<=len(header['imports']),'Vendor pointer outside table')
            imp = header['imports'][pointer-1]
            target = 'depot:'+depot_id(imp['path'])
            check(edges[pointer-1]==target,'Header target mismatch')
            locations.append(dict(source='outer',key=key,chunk=chunk,offset=at,field=field,
                                  target=target,flags=imp['flags'],slot=pointer-1))
        package_slots_at = package_slots(block)
        slot, = [v for v in package_slots_at if v['chunk']==chunk]
        check(len(package_slots_at)==(1 if key==ENTITY else len(choices)),'Package inventory drift')
        raw = payload(stream,archive,row,slot)
        item = read_package(raw,slot['owner'],authored=slot.get('authored'))
        saved, = packages.execute("""SELECT p.sha,p.payload,p.issue,o.snapshot,o.sha header FROM owners o
            JOIN packages p USING(result) WHERE o.catalog=? AND o.sid=? AND o.ordinal=? AND o.k=? AND p.chunk=?""",
            (cat,row['sid'],row['ordinal'],key,chunk))
        check(saved['snapshot']==r.info['snapshot'] and saved['header']==row['sha']
              and digest(raw)==saved['sha'] and not saved['issue'],'Package source mismatch')
        check(not item['issues'] and not item['unboundImports'] and
              encoded(item)==encoded(_unpack(saved['payload'])),'Decoded package differs from index')
        for ref in item['references']:
            imp = item['imports'][ref['import']]
            check(imp['path'] is None or 'depot:'+depot_id(imp['path'])==imp['target'],'Bad package name')
            locations.append(dict(source='compiled',key=key,chunk=chunk,buffer=slot['buffer'],
                                  obj=ref['index'],offset=ref['offset'],field=ref['field'],
                                  target=imp['target'],sync=imp['sync'],slot=ref['import']))
    check(stamp(path)==state,'Vendor archive changed during inspection')
    return dict(key=key,path=name,sid=row['sid'],ordinal=row['ordinal'],sha=row['sha'],archive=row['name'],
                rows=len(choices),selected=index_in_file,chunk=chunk,buffer=slot['buffer'],
                packageSha=digest(raw),objects=len(item['objects']),outerRefs=len(references),
                compiledRefs=len(item['references']))


def review(cat,r,folder,index,packages):
    locations = []
    entity,appearance = [inspect(cat,k,r,folder,index,packages,locations) for k in (ENTITY,APP)]
    distinct = {(v['key'],v['source'],v['chunk'],v['offset']) for v in locations}
    check(len(distinct)==len(locations),'Physical reference counted twice')
    targets = {v['target'] for v in locations}-{ENTITY,APP}
    missing = {k for k in targets if not r.db.execute('SELECT 1 FROM providers WHERE k=?',(k,)).fetchone()}
    gaps = [v for v in locations if v['target'] in missing]
    counts = dict(appearanceRows=entity['rows'],definitions=appearance['rows'],packages=2,
                  objects=entity['objects']+appearance['objects'],
                  compiledRefs=entity['compiledRefs']+appearance['compiledRefs'],
                  outerRefs=entity['outerRefs']+appearance['outerRefs'],bindings=len(locations),
                  externalPaths=len(targets),unresolvedUses=len(gaps),unresolvedIds=len(missing))
    check(counts['compiledRefs']+counts['outerRefs']==counts['bindings'],'Unbalanced reference count')
    return dict(snapshot=r.info['snapshot'],counts=counts,entity=entity,appearance=appearance,
                selection=dict(name=EXPOSED,definition=SELECTED,chunk=appearance['chunk']),
                locationFingerprint=digest(encoded(locations)),gaps=gaps)


def main(check_only=False):
    pub = json.loads((DEST/'current.json').read_bytes())
    folder = DEST/pub['generation']
    report = dict(version='stock-vendor-1',generation=pub['generation'],status='verified',catalogs={})
    with closing(open_readonly(folder/'index.sqlite')) as index, closing(open_readonly(DEST/'packages.sqlite')) as packages:
        for cat in ROOTS:
            with Reader(current(HOME,cat)) as r:
                check(r.info['id']==cat and r.info['kind']=='stock' and
                      pub['catalogs'][cat]['snapshot']==r.info['snapshot'],'Unpinned game inventory')
                page = report['catalogs'][cat] = review(cat,r,folder,index,packages)
                print(cat,page['counts'],flush=True)
    left,right = report['catalogs'].values()
    for key in ('counts','locationFingerprint','selection'):
        check(left[key]==right[key],'Vendor control differs across versions')
    for key in ('entity','appearance'):
        check(left[key]['packageSha']==right[key]['packageSha'],'Package changed between stock versions')
    if check_only:
        check(json.loads(OUTPUT.read_bytes())==report,'Saved stock calibration differs')
    else:
        OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    main(parser.parse_args().check)
