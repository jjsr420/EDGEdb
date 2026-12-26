"""Prepare, resume and publish a cross-build structural index. Inputs are read-only."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edgedb.deep import verify_source, read_part
from edgedb.paths import bridge_paths
from edgedb.query import read_info
from edgedb.stock import manifest, check_space, verify_game, game_root
from edgedb.storage import HOME, ROOT, current, exclusive, fingerprint, open_readonly


def sources(roots, snapshots):
    for catalog, root in roots.items():
        path = current(HOME, catalog)
        with closing(open_readonly(path)) as db:
            info = read_info(db)
            if info['snapshot'] != snapshots[catalog] or info['id'] != catalog:
                raise ValueError('Snapshot changed. Run prepare again.')
            rows = db.execute('SELECT * FROM sources ORDER BY id').fetchall()
            inputs=manifest(root)
            verify_game(root,inputs)
            if inputs['archives'] != {r['name']: json.loads(r['stamp']) for r in rows}:
                raise ValueError(f'{catalog} stock archive inventory changed')
            for row in rows:
                yield catalog, db, row, root / 'archive/pc' / row['name']


def prepare(folder, roots, snapshots):
    folder.mkdir(exist_ok=True, parents=True)
    with closing(open_readonly(HOME/'types/types.sqlite')) as types:
        enums = types.execute("SELECT name FROM type_defs WHERE kind='enum' AND flags=0 ORDER BY name")
        (folder/'enums.txt').write_text(''.join(r[0]+'\n' for r in enums),encoding='utf8')
        flags = types.execute("SELECT name FROM type_defs WHERE kind='enum' AND flags=1 ORDER BY name")
        (folder/'flags.txt').write_text(''.join(r[0]+'\n' for r in flags),encoding='utf8')
    seen = set()
    batches = 0
    with (folder/'jobs.tmp').open('w', encoding='utf8',newline='\n') as jobs:
        for catalog, db, row, path in sources(roots, snapshots):
            archive = verify_source(path, json.loads(row['stamp']), row)
            with path.open('rb') as f:
                f.seek(archive.index_offset+28+56*len(archive.rows))
                segments = read_part(f, 16*archive.segment_count)
            work = []
            for ordinal, sha, key in db.execute(
                    "SELECT ordinal,sha,k FROM inspections WHERE sid=? AND status='decoded' ORDER BY ordinal",
                    (row['id'],)):
                if sha in seen:
                    continue
                seen.add(sha)
                _, number, _, first, *_ = archive.rows[ordinal]
                pos, stored, raw = struct.unpack_from('<QII',segments,16*first)
                if key != 'depot:'+number or pos+stored>archive.size or not (0<stored<=2**26 and 0<raw<=2**26):
                    raise ValueError('Invalid catalog identity or block bounds')
                work.append((pos,stored,raw,sha))
            work.sort()
            for start in range(0,len(work),768):
                batch = work[start:start+768]
                jobs.write(f'{batches}\t{path}\t{len(batch)}\n')
                for item in batch:
                    jobs.write('\t'.join(map(str,item))+'\n')
                batches += 1
            if work:
                print(catalog,row['name'],len(work),len(seen),flush=True)
    (folder/'jobs.tmp').replace(folder/'jobs.tsv')
    print(folder, batches, 'batches')


def publish(folder, roots, snapshots):
    import sqlite3
    from edgedb.types_index import type_summary
    for _ in sources(roots,snapshots):
        pass  # inventory and snapshots must still agree
    staging=folder/'index.stage.sqlite'
    report=dict(schema=2, generation=folder.name, types=type_summary(), catalogs={})
    with closing(sqlite3.connect(staging,uri=True)) as db:
        db.row_factory=sqlite3.Row
        db.executescript("""
            PRAGMA cache_size=-150000;
            DROP TABLE IF EXISTS records;
            CREATE TABLE records(
              sha TEXT PRIMARY KEY, root TEXT, chunks INTEGER, fields INTEGER, buffers INTEGER,
              bindings INTEGER, handles INTEGER, arrays INTEGER, opaque INTEGER, unknownBytes INTEGER,
              refs INTEGER, meta INTEGER, length INTEGER, bound INTEGER, shard INTEGER) WITHOUT ROWID;
        """)
        with (folder/'jobs.tsv').open(encoding='utf8') as plan, db:
            total = 0
            for line in plan:
                shard, _, count = line.strip().split('\t')
                hashes = [next(plan).strip().split('\t')[-1] for _ in range(int(count))]
                rows=[row.split('\t') for row in (folder/(shard+'.idx')).read_text('utf8').splitlines()]
                if [r[0] for r in rows]!=hashes:
                    raise ValueError('Incomplete or reordered shard '+shard)
                end=0
                for row in rows:
                    refs, meta, size=map(int,row[10:13])
                    if not (end<refs<meta and size>0):
                        raise ValueError('Invalid structural frame')
                    end=meta+size
                if (folder/(shard+'.bin')).stat().st_size!=end:
                    raise ValueError('Truncated shard '+shard)
                db.executemany('INSERT INTO records VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                               (r+[shard] for r in rows))
                total+=len(rows)
        report.update(distinctBlocks=total,source='CR2W first segment · versions 191–195')
        for name in roots:
            db.execute('ATTACH DATABASE ? AS original',(current(HOME,name).as_uri()+'?mode=ro&immutable=1',))
            info=json.loads(db.execute("SELECT v FROM original.meta WHERE k='info'").fetchone()[0])
            counts = info['deep']
            query="""SELECT r.root, count(*) AS decoded, sum(r.chunks) AS chunks,
                sum(r.fields) AS fields, sum(r.buffers) AS buffers, sum(r.bindings) AS bindings,
                sum(r.handles) AS handles, sum(r.arrays) AS arrays, sum(r.opaque) AS opaque,
                sum(r.unknownBytes) AS unknownBytes, sum(r.unknownBytes>0 OR r.opaque>0) AS partial,
                sum(i.imports) AS imports, sum(r.bound) AS bound, sum(i.embedded) AS embedded,
                sum(r.bound>i.imports) AS overflow
                FROM original.inspections i JOIN records r ON r.sha=i.sha WHERE i.status='decoded'
                GROUP BY r.root ORDER BY decoded DESC,r.root"""
            classes = [dict(row) for row in db.execute(query)]
            stats = {k:sum(row[k] for row in classes) for k in classes[0] if k!='root'}
            if (stats['decoded']!=counts['decoded'] or stats['imports']!=counts['imports']
                    or stats['overflow'] or counts['failed'] or counts['checked']!=info['rows']):
                raise ValueError('Structural coverage does not reconcile with headers')
            stats.update(checked=counts['checked'],other=counts['other'],snapshot=snapshots[name],
                         roots=len(classes),unbound=stats['imports']-stats['bound'])
            report['catalogs'][name]=dict(stats,classes=classes)
            print(name,stats,flush=True)
            db.execute('DETACH DATABASE original')
        if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
            raise ValueError('Invalid structural database')
    destination=folder/'index.sqlite'
    staging.replace(destination)
    def write(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        tmp.replace(path)
    write(ROOT/'planning/structures.json',report)
    for value in report['catalogs'].values():
        value.pop('classes')
    write(folder.parent/'current.json',report)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare','scan','publish'])
    parser.add_argument('--input',action='append',required=True,metavar='CATALOG=GAME_ROOT')
    parser.add_argument('--jobs',type=int,default=5)
    args=parser.parse_args()
    roots = {name:game_root(path) for name,path in
             (s.split('=',1) for s in args.input)}
    snapshots={name:current(HOME,name).stem[len(name)+1:] for name in roots}
    base=HOME/'structures'
    import hashlib
    decoder = hashlib.sha256((ROOT/'tools/structure/Program.cs').read_bytes()).hexdigest()
    folder=base/fingerprint(['structure-v2', decoder, list(snapshots.items())])
    with exclusive(base,'structures'):
        check_space(base)
        if args.action=='prepare':
            prepare(folder, roots, snapshots)
        elif args.action=='scan':
            import os
            import subprocess
            runtime, _ = bridge_paths()
            # Build from the source that selected this generation, even on resume.
            subprocess.run(['dotnet','build',str(ROOT/'tools/structure'),'-c','Release',
                            '--artifacts-path',str(base/'build')],check=True,
                           env=dict(os.environ,DOTNET_CLI_HOME=str(base/'.dotnet'),
                                    DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_NOLOGO='1'))
            subprocess.run(['dotnet',str(base/'build/bin/Structure/release/Structure.dll'),
                            str(folder),str(args.jobs),str(runtime/'kraken.dll')],check=True)
        else:
            publish(folder,roots,snapshots)


if __name__=='__main__':
    main()
