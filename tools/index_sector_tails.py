"""Build a compact, stock-only supplement to the published CR2W structure index."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from struct import unpack_from
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edgedb.deep import verify_source, read_part
from edgedb.headers import MAX_BLOCK
from edgedb.names import decode_kark
from edgedb.sector_tails import ROOT as CLASS, VERSION, SCOPE, PAGE, layout, encode_page, read_tails, spot_names
from edgedb.stock import check_space, stamp
from edgedb.storage import HOME, ROOT, current, open_readonly, exclusive
from edgedb.structures import Objects

DDL = """
PRAGMA cache_size=-64000;
CREATE TABLE catalogs(catalog TEXT PRIMARY KEY,snapshot TEXT,version TEXT,summary TEXT);
CREATE TABLE owners(catalog TEXT,sid INTEGER,ordinal INTEGER,k TEXT,block INTEGER,
                    PRIMARY KEY(catalog,sid,ordinal)) WITHOUT ROWID;
CREATE TABLE blocks(id INTEGER PRIMARY KEY,sha TEXT UNIQUE,summary TEXT);
CREATE TABLE pages(block INTEGER,start INTEGER,stop INTEGER,chunk INTEGER,owner TEXT,
                   at INTEGER,width INTEGER,role TEXT,path TEXT,proof TEXT,element INTEGER,payload BLOB,
                   PRIMARY KEY(block,start)) WITHOUT ROWID;
"""


def encode(data):
    return json.dumps(data, separators=(',',':'))


def _ranges(objects):
    for chunk, obj in enumerate(objects.objects):
        if not (obj[11] or obj[15]):
            continue
        unknown = opaque = 0
        pos = obj[4]
        if obj[15]:
            for path, typ, at, width, kind, value, _ in objects.fields(chunk):
                if kind != 'opaque':
                    continue
                if not pos <= at <= at+width <= obj[12]:
                    raise ValueError('Overlapping opaque fields')
                pos = at+width
                opaque += 1
                unknown += width
                yield chunk, obj[0], path, typ, at, width, value.removeprefix('sha256 '), 0
        if obj[11]:
            width = obj[4] + obj[5] - obj[12]
            unknown += width
            yield chunk, obj[0], None, None, obj[12], width, obj[11], obj[12]-obj[4]
        if unknown != obj[6] or opaque != obj[15]:
            raise ValueError('Object and range totals differ')


def inspect(data, ranges):
    pages = []
    counts = Counter(records=0, ranges=0, opaqueFields=0, priorUnknownBytes=0,
                     sourceBytes=0, inferredBytes=0, unknownBytes=0, unresolved=0)
    groups = defaultdict(Counter)
    issues = Counter()
    for chunk, owner, path, field, at, width, digest, prefix in ranges:
        view = data[at:at+width]
        if at < 0 or width <= 0 or len(view) != width or sha256(view).hexdigest() != digest:
            raise ValueError('Range differs from the structure publication')
        counts['priorUnknownBytes'] += width
        counts['ranges'] += 1
        counts['opaqueFields'] += int(field is not None)
        group = groups[field or owner]
        group['ranges'] += 1
        try:
            names = spot_names(data) if field == 'array:AISpotPersistentData' else None
            spans = layout(owner, view, field, prefix, names)
        except ValueError as exc:
            spans = [(0, width, 'unresolved', 1, 'opaque', dict(sha256=digest,reason=str(exc)))]
        spot_index = 0
        for start, size, role, n, proof, detail in spans:
            key = 'unknownBytes' if proof == 'opaque' else proof+'Bytes'
            counts[key] += size
            group[key] += size
            group['records'] += n
            if proof == 'opaque':
                counts['unresolved'] += 1
                issues[detail['reason']] += 1
            stride = size // n
            for offset in range(0,n,PAGE):
                amount = min(n-offset,PAGE)
                pos = start + offset*stride
                payload = encode(detail).encode() if detail is not None else encode_page(
                    role, view[pos:pos+amount*stride])
                index = counts['records']
                pages.append((index,index+amount,chunk,owner,at+pos,stride,role,path,proof,spot_index+offset,payload))
                counts['records'] += amount
            if role in ('persistentSpot','persistentSpotYaw'):
                spot_index += n
    if counts['sourceBytes'] + counts['inferredBytes'] + counts['unknownBytes'] != counts['priorUnknownBytes']:
        raise ValueError('Inconsistent range dimensions')
    return dict(counts), pages, groups, issues


@lru_cache(1)
def _index(folder):
    return open_readonly(folder/'index.sqlite')


@lru_cache(8)
def _archive(path):
    return path.open('rb')


def _worker(job):
    folder, path, pos, size, raw, sha, previous, opaque, reuse = job
    f = _archive(path)
    f.seek(pos)
    block = read_part(f,size)
    if block[:4] == b'KARK':
        block = decode_kark(block,MAX_BLOCK)
    if len(block)!=raw or sha256(block).hexdigest()!=sha:
        raise ValueError('First-segment identity mismatch')
    if reuse:
        return None
    ranges = _ranges(Objects(folder,_index(folder),dict(sha=sha))) if previous or opaque else ()
    result = inspect(memoryview(block),ranges)
    if result[0]['priorUnknownBytes']!=previous or result[0]['opaqueFields']!=opaque:
        raise ValueError('First-segment range totals disagree')
    return result


def _jobs(folder, catalog, root, records):
    base = (root / 'archive/pc').resolve()
    with closing(open_readonly(current(HOME,catalog))) as db:
        groups = defaultdict(list)
        for sid, ordinal, key, sha in db.execute("SELECT sid,ordinal,k,sha FROM inspections WHERE status='decoded'"):
            if sha in records:
                groups[sid].append((ordinal,key,sha))
        for sid, owners in groups.items():
            src = db.execute('SELECT * FROM sources WHERE id=?',(sid,)).fetchone()
            path = (base / src['name']).resolve()
            if not path.is_relative_to(base) or path.parent.name not in ('content','ep1'):
                raise ValueError('Expected stock archive')
            state = json.loads(src['stamp'])
            archive = verify_source(path,state,src)
            with path.open('rb') as stream:
                stream.seek(archive.index_offset + 28 + 56*len(archive.rows))
                segments = read_part(stream,16*archive.segment_count)
            batch = []
            for ordinal,key,sha in owners:
                _, number, _, first, *_ = archive.rows[ordinal]
                pos, size, raw = unpack_from('<QII',segments,16*first)
                if (key!='depot:'+number or not 0<size<=MAX_BLOCK or not 0<raw<=MAX_BLOCK
                        or pos+size>archive.size):
                    raise ValueError('Invalid resource identity or bounds')
                batch.append((pos,size,raw,sha,ordinal,key))
            for pos,size,raw,sha,ordinal,key in sorted(batch):
                yield (sid,ordinal,key,sha), (folder,path,pos,size,raw,sha,*records[sha])
            if stamp(path)!=state:
                raise ValueError('Stock archive changed during scan')


def collect(output, workers, catalog, root, folder, records, ids, expected):
    stats, issues = Counter(), Counter()
    groups = defaultdict(Counter)
    jobs = list(_jobs(folder,catalog,root,records))
    sample = None
    todo = []
    for (_,_,_,sha), job in jobs:
        reuse = sha in ids
        if not reuse:
            ids[sha] = len(ids)+1
        todo.append((*job,reuse))
    for i, (((sid,ordinal,key,sha),_), result) in enumerate(zip(
            jobs, workers.map(_worker,todo,chunksize=8,buffersize=10), strict=True), 1):
        block = ids[sha]
        if result is None:
            cached = output.execute('SELECT summary FROM blocks WHERE id=?',(block,)).fetchone()
            item = json.loads(cached[0])
            parts, failed = item.pop('groups'), item.pop('issues')
        else:
            item, pages, parts, failed = result
            output.execute('INSERT INTO blocks VALUES (?,?,?)',
                           (block,sha,encode(dict(item,groups=parts,issues=failed))))
            output.executemany('INSERT INTO pages VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                               ((block,*row) for row in pages))
        output.execute('INSERT INTO owners VALUES (?,?,?,?,?)',(catalog,sid,ordinal,key,block))
        if not sample and 'worldCookedStaticMeshNode' in parts and item['records']>40:
            sample = dict(sid=sid,ordinal=ordinal,key=key)
        stats.update(item)
        stats['checked'] += 1
        stats['withRanges'] += int(item['ranges']>0)
        stats['partial'] += int(item['unknownBytes']>0)
        stats['inferred'] += int(item['inferredBytes']>0)
        for name, counts in parts.items():
            groups[name].update(counts)
        issues.update(failed)
        if i % 4000 == 0:
            print(catalog,i,'sectors',stats['records'],'records',issues.most_common(6),flush=True)
            output.commit()
            check_space(folder.parent)
    if any(stats[k]!=expected[v] for k,v in (
            ('checked','decoded'),('priorUnknownBytes','unknownBytes'),
            ('opaqueFields','opaque'),('withRanges','partial'))):
        raise ValueError('Sector coverage differs from the pinned report')
    return dict(stats, example=sample, groups=groups, issues=issues)


def build(roots, jobs):
    destination = HOME / 'structures'
    base = json.loads((destination/'current.json').read_text('utf8'))
    report = json.loads((ROOT/'planning/structures.json').read_text('utf8'))
    if base['generation'] != report['generation']:
        raise ValueError('Mismatched structural generation')
    folder = destination / base['generation']
    receipt = dict(version=VERSION,generation=folder.name,source='WolvenKit eb01bb3',scope=SCOPE,catalogs={})
    with exclusive(destination,'sector-tails'), tempfile.TemporaryDirectory(dir=destination) as work:
        temp = Path(work)
        stage = temp/'structures'/'tails.sqlite'
        stage.parent.mkdir()
        check_space(destination)
        with closing(open_readonly(folder/'index.sqlite')) as index:
            records = {sha:(n,count) for sha,n,count in index.execute(
                'SELECT sha,unknownBytes,opaque FROM records WHERE root=?',(CLASS,))}
        ids = {}
        with closing(sqlite3.connect(stage)) as db, ProcessPoolExecutor(max_workers=jobs) as workers:
            db.executescript(DDL)
            for name, root in roots.items():
                entry = report['catalogs'][name]
                if current(HOME,name).stem != name+'-'+entry['snapshot']:
                    raise ValueError('Stale catalog publication')
                expected = next(r for r in entry['classes'] if r['root']==CLASS)
                summary = collect(db,workers,name,root,folder,records,ids,expected)
                summary.update(catalog=name,snapshot=entry['snapshot'],version=VERSION,generation=folder.name)
                receipt['catalogs'][name] = summary
                db.execute('INSERT INTO catalogs VALUES (?,?,?,?)',(name,entry['snapshot'],VERSION,encode(summary)))
                db.commit()
                print(name, summary['checked'], summary['records'], summary['unknownBytes'],flush=True)
            db.execute('CREATE INDEX chunk_lookup ON pages(block,chunk,start,stop)')
            if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
                raise ValueError('Sector appendix SQLite check failed')
        for name, item in receipt['catalogs'].items():
            example = item['example']
            page = read_tails(temp,name,item['snapshot'],example['sid'],example['ordinal'])
            if (not page or len(page['rows'])!=40 or page['key']!=example['key'] or
                    current(HOME,name).stem!=name+'-'+item['snapshot']):
                raise ValueError('Sector appendix read-back failed')
        if json.loads((destination/'current.json').read_text('utf8'))['generation']!=folder.name:
            raise ValueError('Structural generation changed during scan')
        receipt.update(distinctBlocks=len(ids),databaseBytes=stage.stat().st_size)
        stage.replace(destination/'tails.sqlite')
        saved = ROOT/'planning/sector-tails.json'
        staged = temp/'receipt.json'
        staged.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n',encoding='utf8')
        staged.replace(saved)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stock25', type=Path, required=True)
    parser.add_argument('--stock251', type=Path, required=True)
    parser.add_argument('--jobs',type=int,choices=(1,2,3,4),default=2)
    args = parser.parse_args()
    build({'stock251':args.stock251,'stock25':args.stock25},args.jobs)
