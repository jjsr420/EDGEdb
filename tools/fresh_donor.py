"""Re-read the compiled fields for all twelve unresolved vendor paths from fresh archives."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from hashlib import sha256
import json, os, sys
from pathlib import Path
from struct import unpack_from

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from edgedb.paths import fresh_root
from edgedb.storage import HOME, current, open_readonly
from edgedb.names import depot_id
from edgedb.stock import approved, game_root
from edgedb.rdar import read_archive
from edgedb.packages import package_slots, read_package
from tools.index_packages import first_block, payload
from tools.compare_game_source import _identity, _inspect

PLAN = ROOT / 'planning'
OUT = PLAN / 'fresh-donor.json'
CAT = 'stock251'
BUILD = '3.0.5832351'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def plan(prior, db):
    jobs = defaultdict(dict)
    ids = [int(x['key'][6:])-2**63 for x in prior['rows']]
    sql = """SELECT o.sid,o.ordinal,o.k,p.chunk,p.sha,u.target,u.occurrences FROM uses u
        JOIN packages p ON p.id=u.package JOIN owners o INDEXED BY owner_result ON o.result=p.result
        WHERE o.catalog=? AND u.target IN (%s) ORDER BY o.sid,o.ordinal,p.chunk""" % ','.join('?' for _ in ids)
    with closing(open_readonly(HOME/'structures/packages.sqlite')) as packages:
        for sid, ordinal, key, chunk, digest, target, n in packages.execute(sql, [CAT]+ids):
            spec = jobs[sid].setdefault((ordinal,chunk), (key,digest,'indexedFields',Counter()))
            need(spec[:2] == (key,digest), 'Conflicting package identities')
            spec[3]['depot:'+str(target+2**63)] += n
    for binding in prior['extraBindings']:
        host = binding['host']
        if host.get('world'):
            spec = jobs[host['sid']].setdefault((host['ordinal'],host['chunk']),
                       (host['key'],host['sha'],'worldFields',Counter()))
            need(spec[:3] == (host['key'],host['sha'],'worldFields'), 'Conflicting world package')
            spec[3][binding['target']] += 1
    sources = {x['id']:dict(x) for x in db.execute('SELECT * FROM sources')}
    return [(sources[sid], sorted(specs.items())) for sid,specs in sorted(jobs.items())]


def replay(job):
    root, source, tasks, samples = job
    sid = source['id']
    archive = 'archive/pc/'+source['name']
    registered = approved(BUILD)['files']
    need(archive in registered and archive.endswith('.archive'), 'Unexpected input')
    path = root / archive
    state = _inspect(path)
    need(isinstance(state,tuple) and state[2] == registered[archive][0], 'Unexpected archive size or location')
    arc = read_archive(path)
    need(arc.header_sha256 == source['header'] and arc.index_sha256 == source['idx'], 'Archive directory differs')
    previous = None
    counts = defaultdict(Counter)
    examples = {}
    hosts = 0
    with path.open('rb') as f:
        need(_identity(os.fstat(f.fileno())) == state, 'Source changed before replay')
        for (ordinal,chunk),(owner,digest,kind,expected) in tasks:
            if ordinal != previous:
                _, key, _, lo, hi, *_ = arc.rows[ordinal]
                need('depot:'+key == owner, 'Host ID changed')
                provider = dict(ordinal=ordinal, segLo=lo, segHi=hi)
                slots = {r['chunk']:r for r in package_slots(first_block(f,arc,provider))}
                hosts += 1
                previous = ordinal
            slot = slots[chunk]
            data = payload(f, arc, provider, slot)
            need(sha256(data).hexdigest() == digest, 'Compiled package changed')
            package = read_package(data,slot['owner'])
            seen = Counter()
            for field in package['references']:
                imp = package['imports'][field['import']]
                target = imp['target']
                if target not in samples:
                    continue
                seen[target] += 1
                counts[target][kind] += 1
                need(unpack_from('<h', data, field['offset'])[0] == field['import'], 'Field pointer changed')
                proof = samples[target]
                h = proof['host']
                if (h['sid'],h['ordinal'],h['chunk'],proof['at']) == (sid,ordinal,chunk,field['offset']):
                    need((field['field'],field['index'],field['import'],imp['offset'],digest) ==
                         (proof['field'],proof['component'],proof['importIndex'],proof['importAt'],h['sha']),
                         'Example changed')
                    examples[target] = dict(archive=archive,ordinal=ordinal,source=owner,sourceName=h.get('name'),
                        chunk=chunk,component=field['index'],field=field['field'],fieldAt=field['offset'],
                        importAt=imp['offset'],importIndex=field['import'],packageSha256=digest)
            need(seen == expected, 'Typed field count changed')
        need(_identity(os.fstat(f.fileno())) == state == _inspect(path), 'Source changed during replay')
    info = dict(archive=archive, hosts=hosts, packages=len(tasks), indexSha256=arc.index_sha256,
                fields=sum(sum(x.values()) for x in counts.values()))
    print(archive,info['fields'],flush=True)
    return info,counts,examples


def build(root):
    root = game_root(root)
    raw = (PLAN/'trace-donor.json').read_bytes()
    prior = json.loads(raw)['catalogs'][CAT]
    samples = {x['key']:x['example'] for x in prior['rows']}
    path = current(HOME,CAT)
    need(path.stem == CAT+'-'+prior['snapshot'] and len(samples) == 12, 'Prior evidence changed')
    with closing(open_readonly(path)) as db:
        jobs = [(root,s,t,samples) for s,t in plan(prior,db)]
    counts = defaultdict(Counter)
    examples = {}
    archives = []
    with ProcessPoolExecutor(max_workers=4) as pool:
        for info,found,proofs in pool.map(replay,jobs):
            archives.append(info)
            for key,values in found.items():
                counts[key].update(values)
            examples.update(proofs)
    rows = []
    for x in prior['rows']:
        key = x['key']
        need('depot:'+depot_id(x['path']) == key, 'Path does not reproduce ID')
        c = counts[key]
        c['compiledFields'] = c['indexedFields'] + c['worldFields']
        need(all(c[n] == x['counts'][n] for n in ('indexedFields','worldFields','compiledFields')),
             'Donor comparison totals changed')
        rows.append(dict(key=key,path=x['path'],compiledFields=c['compiledFields'],indexedFields=c['indexedFields'],
                         worldFields=c['worldFields'],example=examples[key]))
    total = dict(paths=len(rows),archives=len(archives),examples=len(examples),
                 packages=sum(a['packages'] for a in archives),hosts=sum(a['hosts'] for a in archives))
    total.update({n:sum(r[n] for r in rows) for n in ('compiledFields','indexedFields','worldFields')})
    return dict(catalog=CAT,snapshot=prior['snapshot'],priorSha256=sha256(raw).hexdigest(),
        scope='Prior host and chunk locations. Fresh RDAR entries, headers, package hashes, typed fields and import IDs. '
              'A targeted replay, with no conclusion on runtime selection or replacement.',
        counts=total,archives=archives,rows=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',nargs='?',type=Path,default=fresh_root())
    parser.add_argument('--check',action='store_true')
    args = parser.parse_args()
    report = build(args.root)
    if args.check:
        need(report == json.loads(OUT.read_bytes()), 'Fresh donor evidence changed')
    else:
        OUT.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8',newline='\n')
    print(report['counts'])
