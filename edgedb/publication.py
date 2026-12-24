"""Validate, combine and atomically publish the whole-game inspection receipts."""
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
from pathlib import Path
from struct import unpack_from

from .correspondence import link_edges, report as correspondence_report
from .deep import DECODER, collect, ledger_path, verify_source, read_part
from .media import inspect_media, opus_candidate
from .names import depot_id
from .query import read_info
from .stock import check_space, manifest
from .storage import Build, current, exclusive, open_readonly

EDITION = 'deep-1'
COLUMNS = ('checked','decoded','other','failed','zero','withImports','imports','embedded')


def _depot(path):
    return 'depot:'+depot_id(path)


def _media_source(db, path, archive, row):
    """Keep explicit paths, numeric identities and inferred filenames separate."""
    kind, sid, ordinal, key = row
    segment = archive.rows[ordinal][3]
    with path.open('rb') as stream:
        stream.seek(archive.index_offset+28+56*len(archive.rows)+16*segment)
        pos,size,raw = unpack_from('<QII',read_part(stream,16))
        if size != raw:
            raise ValueError('Compressed media table requires a separate reader')
        media = inspect_media(stream,pos,size,kind)
    db.execute('UPDATE inspections SET reason=? WHERE sid=? AND ordinal=?',
               (media['summary'],sid,ordinal))
    candidates, ends = 0, {}
    def provider(k):
        return db.execute('SELECT rawSize FROM providers WHERE k=? LIMIT 2',(k,)).fetchall()
    def edges():
        nonlocal candidates
        for index, row in enumerate(media['links']):
            name = row['path']
            dst = _depot(name)
            if not provider(dst) and name != name.lower() and provider(_depot(name.lower())):
                row['candidate'] = _depot(name.lower())
                row['candidateReason'] = 'A lowercase spelling exists. Its use by the game is unverified.'
                candidates += 1
            db.execute("INSERT OR IGNORE INTO names VALUES (?,?,'Media table')",(dst,name))
            yield (key,dst,sid,ordinal,index,'m','media',row['location'],json.dumps(row))
        for index,row in enumerate(media['numeric'],len(media['links'])):
            dst = row['namespace']+':'+row['id']
            if 'container' in row:
                ends[row['container']] = row['position']+row['size']
                row['containerCandidate'] = _depot(opus_candidate(row['container']))
            yield (key,dst,sid,ordinal,index,'m',row['role'],row['location'],json.dumps(row))
    db.executemany('INSERT INTO edges(src,dst,sid,ordinal,pos,label,verb,location,guard) '
                   'VALUES(?,?,?,?,?,?,?,?,?)',edges())
    for number, length in ends.items():
        if {row[0] for row in provider(_depot(opus_candidate(number)))} != {length}:
            raise ValueError(f'Opus container {number} cannot be reconciled with its listed size')
    return Counter({media['status']:1, 'links':len(media['links']), 'numeric':len(media['numeric']),
                    'containers':len(ends), 'candidates':candidates})


def _media(db, base, inputs, source):
    stats = Counter(dict(links=0,numeric=0,inspected=0,noTable=0,unsupported=0,containers=0,candidates=0))
    no_tables = ('RIFF audio','Bink video','ICU data')
    groups = defaultdict(list)
    for row in db.execute("SELECT kind,sid,ordinal,k FROM inspections WHERE status='other'"):
        if row[0] in no_tables:
            stats['noTable'] += 1
        else:
            groups[row[1]].append(row)
    for sid,rows in groups.items():
        info = source.execute('SELECT * FROM sources WHERE id=?',(sid,)).fetchone()
        path = base / info['name']
        archive = verify_source(path,inputs['archives'][info['name']],info)
        with db:
            for row in rows:
                try:
                    stats.update(_media_source(db,path,archive,row))
                except ValueError as exc:
                    db.execute("UPDATE inspections SET status='failed',reason=? WHERE sid=? AND ordinal=?",
                               (str(exc)[:500],row[1],row[2]))
                    stats['failed'] += 1
    if stats['unsupported']:
        raise ValueError('Unsupported media metadata. Previous catalog retained.')
    return dict(stats)


def _formats(db):
    def suffix(path):
        if not path:
            return 'unnamed'
        return path.rsplit('.',1)[-1].lower() if '.' in path else 'no suffix'
    db.create_function('extension',1,suffix,deterministic=True)
    rows = db.execute("""
        SELECT extension((SELECT name FROM names n WHERE n.k=i.k ORDER BY name LIMIT 1)) AS ext,
            COUNT(*),SUM(status='decoded'),SUM(status='other'),SUM(status='failed'),
            SUM(CASE WHEN imports=0 THEN 1 ELSE 0 END),SUM(CASE WHEN imports>0 THEN 1 ELSE 0 END),
            COALESCE(SUM(imports),0),COALESCE(SUM(embedded),0)
        FROM inspections i GROUP BY ext ORDER BY count(*) DESC, ext""")
    by_format = [dict(zip(('format',*COLUMNS),row)) for row in rows]
    counts = {field:sum(r[field] for r in by_format) for field in COLUMNS}
    return dict(counts,formats=by_format)


def _address(db):
    """Resolve external paths only. A local embedded import is scoped by physical owner."""
    db.execute("""CREATE TEMP TABLE targets AS SELECT dst, count(*) AS occurrences
                  FROM edges WHERE verb='imports' GROUP BY dst""")
    return db.execute("""SELECT COUNT(*), COALESCE(SUM(occurrences),0)
                         FROM targets t WHERE NOT EXISTS (SELECT 1 FROM providers p WHERE p.k=t.dst)""").fetchone()


def _stage(db, inventory, ledger):
    # Read-only URI attachments keep all changes in the new generation.
    for alias, file in [('base',inventory),('work',ledger)]:
        db.execute('ATTACH DATABASE ? AS '+alias,(file.resolve().as_uri()+'?mode=ro&immutable=1',))
    db.execute('PRAGMA cache_size=-131072')
    db.execute('CREATE TABLE inspections AS SELECT * FROM work.result')
    db.execute('CREATE UNIQUE INDEX inspection_source ON inspections(sid,ordinal)')
    db.execute('CREATE INDEX inspection_key ON inspections(k)')
    with db:
        db.execute('INSERT INTO sources SELECT * FROM base.sources')
        db.execute('INSERT INTO providers SELECT * FROM base.providers')
        db.execute('CREATE INDEX providers_key ON providers(k,sid,ordinal)')
        db.execute("""INSERT INTO names SELECT * FROM base.names
                    WHERE origin NOT LIKE 'CR2W %' AND origin!='Media table'""")
        db.execute('INSERT INTO edges(src,dst,sid,ordinal,pos,label,verb,location,guard) '
                   'SELECT src,dst,sid,ordinal,pos,label,verb,location,guard '
                   'FROM base.edges WHERE label IS NULL ORDER BY rowid')
    if db.execute("""SELECT count(*) FROM providers p LEFT JOIN inspections i
                      ON p.sid=i.sid AND p.ordinal=i.ordinal AND p.k=i.k WHERE i.k IS NULL""").fetchone()[0]:
        raise ValueError('Missing or inconsistent physical inspection rows')
    if db.execute("""SELECT count(*) FROM sources s LEFT JOIN work.progress w ON s.id=w.sid
                     WHERE w.next IS NULL OR w.next!=s.total OR w.idx!=s.idx""").fetchone()[0]:
        raise ValueError('Source checkpoint is incomplete')
    if db.execute("SELECT 1 FROM inspections WHERE status='failed' LIMIT 1").fetchone():
        raise ValueError('Header failures remain. Details retained in the inspection ledger.')
    with db:
        db.execute("""INSERT INTO edges(src,dst,sid,ordinal,pos,label,verb,location,guard)
            SELECT r.k,l.dst,l.sid,l.ordinal,l.pos,'h',
                   CASE WHEN l.owners IS NULL THEN 'imports' ELSE 'embeds' END,
                   l.byte,json_array(l.path,l.flags,l.className,l.owners)
            FROM work.links l JOIN inspections r ON r.sid=l.sid AND r.ordinal=l.ordinal
            ORDER BY l.sid,l.ordinal,l.pos""")
        db.execute("""INSERT OR IGNORE INTO names SELECT dst,path,'CR2W import'
                      FROM work.links GROUP BY dst,path ORDER BY dst,path""")
        db.execute("CREATE INDEX name_lookup ON names(name COLLATE NOCASE)")


def publish(home, catalog, root, *, progress=None, strict_correspondence=True):
    root = Path(root).absolute()
    inputs = manifest(root)
    from .stock import verify_game
    verify_game(root,inputs)
    inventory = current(home,catalog)
    ledger = ledger_path(home,catalog,inputs)
    def announce(message):
        check_space(home)
        if progress:
            progress(message)
    with exclusive(ledger.parent,catalog), closing(open_readonly(inventory)) as source:
        info = read_info(source)
        if info['id'] != catalog or info['kind'] != 'stock' or info['build'] != inputs['build']:
            raise ValueError('Not a matching stock snapshot')
        base_id = info.get('inventorySnapshot',info['snapshot'])
        if not ledger.is_file():
            raise ValueError('No matching inspection ledger')
        with ledger.open('rb') as f:
            receipt = hashlib.file_digest(f, 'sha256').hexdigest()
        with Build(home,catalog,[EDITION,DECODER,base_id,inputs],clean=True) as job:
            db = job.db
            announce('Checking every archive row and preserving both kinds of reference')
            _stage(db,inventory,ledger)
            announce('Reading sound bank, audio index and JSON metadata')
            media = _media(db,root/'archive'/'pc',inputs,source)
            announce('Grouping resources by file type and checking import targets')
            deep = _formats(db)
            deep['media'] = media
            deep['missing'],deep['missingOccurrences'] = _address(db)
            deep['versions'] = dict(db.execute("SELECT CAST(version AS TEXT),count(*) FROM inspections "
                                               "WHERE status='decoded' GROUP BY version"))
            deep['byKind'] = dict(db.execute("SELECT kind,count(*) FROM inspections GROUP BY kind"))
            deep['flags'] = dict(db.execute("SELECT CAST(flags AS TEXT),count(*) FROM work.links GROUP BY flags"))
            deep['distinctExternal'] = db.execute('SELECT COUNT(*) FROM targets').fetchone()[0]
            deep['ledger'] = receipt
            deep['missingExamples'] = [r[0] for r in db.execute(
                'SELECT dst FROM targets t WHERE NOT EXISTS (SELECT 1 FROM providers p WHERE p.k=t.dst) '
                'ORDER BY occurrences DESC,dst LIMIT 10')]
            raw = info.get('rdarEdges',info['edges'])
            total = db.execute('SELECT count(*) FROM edges').fetchone()[0]
            if (deep['checked'] != info['rows'] or deep['decoded']+deep['other']+media.get('failed',0) != info['rows']
                    or deep['other'] != media['inspected']+media['noTable']
                    or deep['imports']+raw+media['numeric']+media['links'] != total
                    or deep['imports'] != sum(deep['flags'].values())):
                raise ValueError('Internal reference counts do not reconcile')
            linked = link_edges(db)
            composition = correspondence_report(db, strict=strict_correspondence)
            expected = raw if strict_correspondence else composition['matchedPairs']
            if linked != composition['matchedPairs'] or linked != expected or composition['archiveDependencyRows'] != raw:
                raise ValueError('Archive dependency correspondence does not match the dependency rows')
            deep['composition'] = {k: composition[k] for k in (
                'archiveDependencyRows', 'flag0HeaderImports', 'headerImportRows',
                'cr2wExternalImports', 'cr2wEmbeddedHandles', 'headerFlags', 'mediaRows',
                'edgeRows', 'matchedPairs', 'unmatchedDependencies', 'unmatchedFlag0Imports',
                'mappingSha256')}
            named = db.execute('SELECT COUNT(*) FROM (SELECT DISTINCT k FROM providers) p '
                               'WHERE EXISTS (SELECT 1 FROM names n WHERE n.k=p.k)').fetchone()[0]
            names_distinct = db.execute('SELECT COUNT(DISTINCT k) FROM names').fetchone()[0]
            info.pop('headers',None)
            info.update(deep=deep,inventorySnapshot=base_id,headerParser=EDITION,imports=deep['imports'],
                        rdarEdges=raw,edges=total,missingImports=deep['missing'],named=named,
                        namesDistinct=names_distinct,
                        scope='Every stock archive entry was checked. File references and media tables '
                              'do not establish which actions occur during play.')
            announce('Indexing forward and reverse links and checking the new database')
            def final_check():
                if manifest(root) != inputs or current(home,catalog) != inventory:
                    raise ValueError('Inventory changed during publication')
                check_space(home)
            return job.publish(info,[receipt,deep],final_check)


def deepen(home, catalog, root, *, tick=None, progress=None, stop=None, strict_correspondence=True):
    collect(home,catalog,root,tick=tick,stop=stop)
    if stop is not None:
        return {'paused':True,'checkpoint':stop}
    return publish(home,catalog,root,progress=progress,strict_correspondence=strict_correspondence)
