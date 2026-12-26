"""Audit actual selected script and TweakDB inputs against local controls. Nothing is launched."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.paths import fresh_root
from tools.repair_scripts import ROOTS, RECORDS, Bundle, check, open_readonly, pins

REPORT = ROOT/'planning/source-caches.json'
INSTALL = fresh_root()
GAME, EP1, SDK = '1423049311', '1256837418', '1597316373'
FILES = {'script':'final.redscripts', 'base':'tweakdb.bin', 'ep1':'tweakdb_ep1.bin'}
def fingerprint(data):
    return dict(bytes=len(data), sha256=sha256(data).hexdigest())


def read(path):
    stamp = path.stat()
    data = path.read_bytes()
    end = path.stat()
    check((stamp.st_size, stamp.st_mtime_ns) == (end.st_size, end.st_mtime_ns)
          and len(data) == stamp.st_size, 'Source changed during inspection')
    return data


def build_id(root, product):
    return str(json.loads(read(root/f'goggame-{product}.info').decode('utf-8-sig'))['buildId'])


def manifest(root):
    text = read(root/'goggame-galaxyFileList.ini').decode('utf-8-sig')
    rows = defaultdict(dict)
    current = None
    for line in text.splitlines():
        if line.startswith('['):
            current = line.strip('[]')
        elif current in (GAME, EP1, SDK) and re.match(r'^F\d+=',line):
            key, name = line.split('=',1)
            rows[current][name] = key
    return rows


def source_index(sdk, files):
    """Only installed, manifest-listed SDK declarations are used as comparison material."""
    prefix = 'tools\\redmod\\scripts\\'
    tokens = {}
    manifest_keys = {}
    digest = sha256()
    for full, n in sorted(files[SDK].items()):
        if not full.startswith(prefix) or not full.lower().endswith('.script'):
            continue
        name = full[len(prefix):]
        path = (sdk/full).resolve()
        check(path.is_relative_to((sdk/'tools/redmod/scripts').resolve()), 'Unexpected SDK file location')
        raw = read(path)
        digest.update(name.encode()+b'\0'+sha256(raw).digest())
        tokens[name] = set(re.findall(rb'[a-zA-Z_][a-zA-Z_0-9]*',raw))
        manifest_keys[name] = n
    check(tokens, 'No local REDmod source inventory')
    return tokens, manifest_keys, digest.hexdigest()


def symbols(bundle, sdk, files):
    tokens, _, tree = source_index(sdk, files)
    sources = {s.id:s.name for s in bundle.symbols if s.tag==9}
    funcs = [s for s in bundle.symbols if s.tag==5]
    native = [s for s in funcs if s.flags & 16]
    scripted = [s for s in funcs if not s.flags & 16]
    check(all(not s.body and not s.source for s in native), 'Native function shape changed')
    counts = Counter()
    for s in scripted:
        name = sources.get(s.source)
        if name not in tokens:
            counts['unlisted'] += 1
        else:
            word = s.name.split(';')[0]
            if word.encode() in tokens[name]:
                counts['token'] += 1
            elif word == 'Cast' or word.startswith('Operator'):
                counts['operatorOrCast'] += 1
            else:
                counts['other'] += 1
    missing = sorted(set(sources.values())-tokens.keys())
    report = dict(definitions=len(bundle.symbols)-1, functions=len(funcs), classes=len(bundle.classes),
                  native=len(native), scripted=len(scripted), body=sum(bool(s.body) for s in funcs),
                  sdkDigest=tree, sdkFiles=len(tokens), sdkMatched=len(set(sources.values()) & tokens.keys()),
                  sourceFiles=len(sources), reds=sum(f.lower().endswith('.reds') for f in sources.values()),
                  sourceWithoutSdk=len(missing), unlistedGroups=dict(sorted(Counter(
                      s.split('\\')[0] for s in missing if '\\' in s and ':' not in s).items())),
                  unlistedFunctions=counts['unlisted'], functionTokens=counts['token'],
                  operatorsOrCasts=counts['operatorOrCast'], otherTokenMisses=counts['other'])
    return report, {s.name:bundle.data[s.at+4:s.at+12].hex() for s in bundle.symbols if s.tag==9}


def scan(cat, root, meta, db, issues):
    sdk = root if cat=='stock25' else INSTALL
    cache = root/'r6/cache'
    script = read(cache/FILES['script'])
    check(sha256(script).hexdigest()==meta[cat+'Sha256'], 'Selected script digest changed')
    files = manifest(sdk)
    build = build_id(root,GAME)
    check(build==build_id(root,EP1) and all(build_id(sdk,k)==build for k in (GAME,EP1,SDK)),
          'Comparison build mismatch')
    file_info = {}
    for role,name in FILES.items():
        product = EP1 if role=='ep1' else GAME
        key = files[product]['r6\\cache\\'+name]
        file_info[role] = dict(name=name,product=product,manifest=key)
    bundle = Bundle(script)
    file_info['script'].update(fingerprint(script),layoutStart=116)
    info, sources = symbols(bundle,sdk,files)
    check(info['reds']==0 and info['unlistedFunctions']==0,'Selected script source differs from SDK inventory')
    check(issues['snapshot']==meta[cat] and issues['sha256']==meta[cat+'Sha256'], 'Issue source mismatch')
    editions = {}
    status = {}
    for s,ed,name,digest,script_sha,summary in db.execute(
            'select s,edition,file,sha,script,summary from source where cat=? order by s',(cat,)):
        raw = read(cache/name)
        file_info[ed].update(fingerprint(raw))
        check(name==FILES[ed] and file_info[ed]['sha256']==digest==issues['editions'][ed]['sha']
              and script_sha==meta[cat+'Sha256'], 'Gameplay source mismatch')
        stats = json.loads(summary)['counts']
        keys = {k for k, in db.execute('select k from owner where s=?',(s,))}
        check(len(keys)==stats['records'], 'Directory count mismatch')
        status[ed] = keys
        editions[ed]=dict(records=len(keys),source=s)
    check(set(editions)=={'base','ep1'}, 'Missing official game edition')
    counts=dict(pinnedFiles=len(file_info),sdkFiles=info['sdkFiles'],scripted=info['scripted'],
                native=info['native'],unlistedFunctions=info['unlistedFunctions'],tokenMisses=info['otherTokenMisses'])
    findings=[dict(title='Game scripts',detail=f"{info['scripted']:,} source-attributed functions reference declarations in the GOG SDK inventory. The cache also carries {info['native']:,} native declarations."),
              dict(title='Gameplay records',detail=f"{editions['base']['records']:,} base records and {editions['ep1']['records']:,} expansion records. These two sets overlap.")]
    examples=[dict(id=r['sha256'],title=r['name'],detail=f"{r['bytes']:,} bytes · GOG product {r['product']} · {r['manifest']}") for r in file_info.values()]
    return dict(snapshot=meta[cat],sha256=meta[cat+'Sha256'],build=build,counts=counts,files=file_info,
                summary='The three game caches agree with their indexed fingerprints and official product filenames.',
                script=info,editions=editions,findings=findings,examples=examples),sources,status


def build():
    meta = pins()
    previous = json.loads((ROOT/'planning/repair-records.json').read_bytes())
    check(previous['generation']==meta['generation'],'Issue generation changed')
    results, sources, status = {}, {}, {}
    with closing(open_readonly(RECORDS)) as db:
        for cat,root in ROOTS.items():
            results[cat], sources[cat], status[cat] = scan(cat,root,meta,db,previous['catalogs'][cat])
            print(cat,results[cat]['counts'],flush=True)
    a,b = sources['stock25'],sources['stock251']
    diff = dict(sharedFiles=len(a.keys() & b.keys()),
                equalDescriptors=sum(b.get(k)==v for k,v in a.items()),
                directories={})
    for ed in ('base','ep1'):
        old,new = (status[k][ed] for k in ('stock25','stock251'))
        diff['directories'][ed] = dict(shared=len(old & new),only25=len(old-new),only251=len(new-old))
    return dict(version='source-caches-2',generation=meta['generation'],catalogs=results,
                comparison=diff)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    options = parser.parse_args()
    report = build()
    if options.check:
        check(json.loads(REPORT.read_bytes())==report, 'Source evidence drift')
    else:
        stage = REPORT.with_suffix('.stage.json')
        stage.write_text(json.dumps(report,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
        stage.replace(REPORT)
