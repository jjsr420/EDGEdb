"""Check a complete EDGEdb publication against PostgreSQL without changing either.

Run from the checkout with --source pointing at the parent of .local/ and
planning/. Only the resulting verification manifest is written.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BUILDS = {'stock25': '3.0.5813403', 'stock251': '3.0.5832351'}
IMPACT = '5df5819d18a742a99a26dd2c883c9f56.impact.stage.sqlite'
IMPACT_SHA256 = '61e0f07576beea5809896cff86d01536c68f4b6a4d6ea1d3e17833c3bae47ea0'
CORE = ('meta', 'names', 'providers', 'sources', 'inspections', 'edges')
DEEP = ('result', 'links', 'progress')
STUDIES = {
    'p6/scenes.sqlite': {'scenes': 'scenes', 'callers': 'scene_callers'},
    'p6/quests.sqlite': {name: 'quest_' + name for name in ('resources', 'nodes', 'connections', 'sockets', 'facts')},
    'p7/world.sqlite': {name: 'world_' + name if name != 'worlds' else name for name in (
        'worlds', 'blocks', 'sectors', 'sector_descriptors', 'sector_variants', 'inplace_contents', 'sector_node_classes')},
}
TYPED = ('edb_p5_animsets', 'edb_p5_pairs', 'edb_p5_events', 'edb_anim_join_edges', 'edb_p8_predictions')
CATALOG_TABLES = ('edb_catalogs', *('edb_' + name for name in CORE),
                  *('edb_deep_' + name for name in DEEP), 'edb_classifications')


def require(ok, why):
    if not ok:
        raise ValueError(why)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4 << 20), b''):
            h.update(block)
    return h.hexdigest()


def study_file(name):
    return (name.endswith('.sqlite') and (name == IMPACT or not name.endswith('.stage.sqlite'))
            and not re.fullmatch(r'stock251?-[a-f0-9]{64}\.sqlite', name))


def structure_schema(file):
    """Match pg/etl-extras.mjs, including its signed 32-bit filename hash."""
    base = file.removesuffix('.sqlite')
    name = 's_' + re.sub('[^a-z0-9]+', '_', base.lower()).strip('_')
    if len(name) <= 63:
        return name
    h = 7
    for ch in base:
        code = ord(ch)
        if code > 65535:  # JS for-of iterates code points, charCodeAt(0) returns the first UTF-16 unit.
            code = 0xd800 + ((code - 0x10000) >> 10)
        h = (h * 31 + code) & 0xffffffff
    h = abs(h if h < 2**31 else h - 2**32)
    suffix = ''
    while h:
        h, digit = divmod(h, 36)
        suffix = '0123456789abcdefghijklmnopqrstuvwxyz'[digit] + suffix
    return name[:54] + '_' + suffix.zfill(7)


def quote(name):
    require(name and len(name.encode()) <= 63, 'Unsupported identifier in SQLite study')
    return '"' + name.replace('"', '""') + '"'


def database(path):
    require(path.is_file() and path.stat().st_size, f'Missing or empty source {path.name}')
    wal = path.with_name(path.name + '-wal')
    require(not wal.exists() or not wal.stat().st_size, f'Uncheckpointed WAL for {path.name}')
    return closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True))


def count(db, name):
    return db.execute('SELECT count(*) FROM ' + quote(name)).fetchone()[0]


def public_columns():
    """The two checked-in DDLs define the complete public column order and types."""
    result = {}
    for name in ('schema.sql', 'schema-extras.sql'):
        sql = (ROOT / 'pg' / name).read_text(encoding='utf-8')
        for table, body in re.findall(r'CREATE TABLE IF NOT EXISTS (edb_\w+)\s*\((.*?)\);', sql, re.S):
            columns = re.findall(r'(\w+)\s+(text|bigint|double precision|boolean|jsonb|timestamptz)\b', body)
            result[('public', table)] = [(k, 'timestamp with time zone' if t == 'timestamptz' else t)
                                         for k, t in columns]
    return result


def study_columns(db, table):
    columns = []
    for row in db.execute(f'PRAGMA table_info({quote(table)})'):
        name = row[1]
        col = quote(name)
        kind = {'BLOB': 'bytea', 'REAL': 'double precision', 'TEXT': 'text'}.get(row[2].upper())
        if not kind:
            # Match the importer's bounded sample. INTEGER affinity permits
            # nonnumeric values such as equipment condition arrays.
            integer = row[2].upper() in ('INT', 'INTEGER')
            where = '' if integer else f'WHERE {col} IS NOT NULL'
            kinds = {r[0] for r in db.execute(
                f'SELECT typeof({col}) FROM {quote(table)} {where} LIMIT 100')} - {'null'}
            kind = 'bigint' if integer and not kinds else 'text'
            if len(kinds) == 1:
                kind = {'integer': 'bigint', 'real': 'double precision',
                        'blob': 'bytea'}.get(next(iter(kinds)), 'text')
        columns.append((name, kind))
    require(columns, f'No columns in {table}')
    return columns


def canonical(row):
    return json.dumps(row, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


@dataclass
class Inventory:
    counts: dict = field(default_factory=dict)
    columns: dict = field(default_factory=dict)
    split: dict = field(default_factory=lambda: defaultdict(dict))
    # Store fingerprints of typed rows and metadata, never write their contents to the manifest.
    details: dict = field(default_factory=lambda: defaultdict(Counter))
    projections: dict = field(default_factory=dict)
    catalogs: dict = field(default_factory=dict)
    manifest: dict = field(default_factory=dict)
    schemas: set = field(default_factory=set)
    excluded: list = field(default_factory=list)
    redactions: dict = field(default_factory=dict)
    row_checksums: dict = field(default_factory=dict)

    def detail(self, table, row):
        self.details[table][hashlib.sha256(canonical(row).encode()).digest()] += 1

    def projection(self, table):
        """Order-independent digest with explicit multiplicity for duplicate rows."""
        if table in self.projections:
            return self.projections[table]
        if table not in self.details:
            return None
        h = hashlib.sha256()
        for fingerprint, copies in sorted(self.details[table].items()):
            h.update(fingerprint)
            h.update(copies.to_bytes(8, byteorder='big'))
        return h.hexdigest()

    def core(self, table, catalog, n):
        self.split[table][catalog] = n
        self.counts['public', table] = sum(self.split[table].values())


def collect_catalog(inv, local, catalog, profiles):
    pointer = read(local / (catalog + '.json'))
    snapshot = pointer['snapshot']
    require(pointer['schema'] == 1 and re.fullmatch('[a-f0-9]{64}', snapshot), f'Invalid pointer for {catalog}')
    with database(local / f'{catalog}-{snapshot}.sqlite') as db:
        rows = db.execute('SELECT k,v FROM meta').fetchall()
        info = json.loads(dict(rows)['info'])
        require(info['id'] == catalog and info['kind'] == 'stock' and info['build'] == BUILDS[catalog]
                and info['snapshot'] == snapshot, f'Wrong stock identity for {catalog}')
        require(info['deep']['checked'] == info['rows'] > 0 and info['sources'] == 57, f'Incomplete {catalog}')
        expected = {'providers': info['rows'], 'inspections': info['deep']['checked'],
                    'edges': info['edges'], 'sources': info['sources']}
        for source in CORE:
            n = count(db, source)
            require(n > 0 and expected.get(source, n) == n, f'Invalid {catalog}.{source} count')
            inv.core('edb_' + source, catalog, n)
        for k, v in rows:
            inv.detail('edb_meta', [catalog, k, v])
    release = info.get('release') or profiles[info['build']]['release']
    inv.catalogs[catalog] = [snapshot, info.get('generation'), info['build'], release, info['edges']]
    inv.core('edb_catalogs', catalog, 1)
    deep = info['deep']
    # The published ledger digest is a content digest, not the filename suffix.
    candidates = (f for f in sorted((local / 'deep').glob(catalog + '-*.sqlite'))
                  if re.fullmatch(catalog + '-[a-f0-9]{64}\\.sqlite', f.name))
    ledger = next((f for f in candidates if digest(f) == deep['ledger']), None)
    require(ledger, f'Missing or mismatched deep ledger for {catalog}')
    with database(ledger) as db:
        for table, expected in zip(DEEP, (deep['checked'], deep['imports'], info['sources']), strict=True):
            n = count(db, table)
            require(n == expected and n > 0, f'Invalid {catalog} deep {table} count')
            inv.core('edb_deep_' + table, catalog, n)


def collect_structures(inv, local):
    folder = local / 'structures'
    for path in sorted(folder.glob('*.sqlite')):
        if not study_file(path.name):
            inv.excluded.append(path.name)
            continue
        if path.name == IMPACT:
            require(digest(path) == IMPACT_SHA256, 'Unrecognized retained impact extract')
        schema = structure_schema(path.name)
        require(schema not in inv.schemas, f'Duplicate structure schema {schema}')
        inv.schemas.add(schema)
        with database(path) as db:
            tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
            require(tables, f'No tables in {path.name}')
            for (table,) in tables:
                key = schema, table
                inv.columns[key] = study_columns(db, table)
                n = inv.counts[key] = count(db, table)
                inv.manifest[key] = [path.name, n, path.stat().st_size]
    inv.counts['public', 'edb_struct_import'] = len(inv.manifest)


def typed_row(inv, name, values):
    # COPY transmits string representations. Convert SQLite/JSON values as
    # PostgreSQL does before comparing the complete typed rows as multisets.
    row = []
    for (_, kind), value in zip(inv.columns['public', name], values, strict=True):
        if value is not None:
            if kind == 'text':
                value = str(value)
            elif kind == 'double precision':
                value = float(value)
            elif kind == 'bigint':
                value = int(value)
        row.append(value)
    inv.detail(name, row)


def predictions(inv, doc):
    rows = doc['predictions']
    claims = [r for r in rows if r['runtimeClaimMade'] is True]
    require(doc['schema'] == 'edgedb.p8-exit.1' and doc['allChecksPassed'] is True and
            doc['passedChecks'] == doc['totalChecks'] == len(doc['checks']) == 5 and
            all(c['passed'] is True for c in doc['checks']), 'P8 report did not pass its checks')
    require(len(rows) == len({r['id'] for r in rows}) == doc['counts']['totalPredictions'] == 15
            and len(claims) == doc['counts']['runtimeClaimsMadeCount'] == 1
            and claims[0]['id'] == 'p8-tdb-squad-fence-base'
            and doc['runtimeClaimsScope'] == [claims[0]['id']]
            and doc['staticArtifactsUpgraded'] is False
            and Counter(r['label'] for r in rows) == Counter(observed=1, unobserved=14)
            and Counter(r['label'] for r in rows) == Counter(doc['counts']['labels']),
            'P8 prediction scope or labels drifted')
    for r in rows:
        claimed = r['label'] == 'observed'
        require(r['runtimeClaimMade'] is claimed and doc['liveSessionId']
                and r['sessionId'] == (doc['liveSessionId'] if claimed else None),
                'P8 session or runtime claim mismatch')
        inv.detail('edb_p8_predictions', [r['id'], r['kind'], r['label'], r['runtimeClaimMade'], r['sessionId'], r])


def collect_documents(inv, plan):
    docs = sorted(path for path in plan.iterdir() if path.name.endswith('.json'))
    for path in docs:
        require(path.is_file() and path.stat().st_size, f'Invalid document {path.name}')
        inv.detail('edb_documents', [path.stem, 'planning/' + path.name, path.stat().st_size, True])
    inv.counts['public', 'edb_documents'] = len(docs)
    require(len(docs) >= 222, 'Incomplete historical planning documents')

    def pinned(name):
        doc = read(plan / (name + '.json'))
        require(doc['catalog'] == 'stock251' and doc['snapshot'] == inv.catalogs['stock251'][0],
                f'{name} does not match the active stock251 catalog')
        return doc

    p8 = pinned('p8-exit')
    predictions(inv, p8)
    generation = p8['generation']
    require(re.fullmatch('[a-f0-9]{64}', generation), 'Invalid P8 generation')
    data = pinned('classifications')
    require(data['generation'] == generation, 'Mismatched classification generation')
    seen = set()
    for group in ('resource', 'record'):
        entries = data[group + 's']
        require(entries, f'Empty {group} classification set')
        for row in entries:
            require(row['key'] and row['key'] not in seen, 'Invalid or duplicate classification key')
            seen.add(row['key'])
            inv.detail('edb_classifications', ['stock251', row['key'], row.get('review'), row.get('kind'),
                                               group, row.get('reason'), True])
    inv.core('edb_classifications', 'stock251', len(seen))
    del data

    join = pinned('p6-anim-join')
    require(join['generation'] == generation and len(join['edges']) == join['counts']['edges'] > 0,
            'Mismatched P6 animation join')
    edge_counts = Counter()
    for edge in join['edges']:
        edge_counts[edge['animsetKey']] += 1
        typed_row(inv, 'edb_anim_join_edges', [edge.get(k) for k in (
            'sceneKey', 'scenePath', 'sceneSid', 'sceneOrdinal', 'edgePos', 'edgeLabel', 'callerCount',
            'animsetKey', 'animsetName', 'pairCount', 'eventCount')])
    del join
    motion = pinned('p5-motion-index')
    require(motion['generation'] == generation and len(motion['pairs']) == motion['counts']['pairs'] > 0,
            'Mismatched P5 motion index')
    sets = {}
    for pair in motion['pairs']:
        key, timeline = pair['set'], pair['timeline']
        events = timeline['events']
        s = sets.setdefault(key, [key, pair.get('setName'), 0, 0, edge_counts[key]])
        s[2] += 1
        s[3] += len(events)
        typed_row(inv, 'edb_p5_pairs', [key, pair['pair'], pair.get('animation'), timeline.get('duration'), len(events)])
        for event in events:
            typed_row(inv, 'edb_p5_events', [pair['pair'], *(event.get(k) for k in (
                'index', 'type', 'name', 'startFrame', 'durationFrames', 'chunk', 'offset'))])
    for row in sets.values():
        typed_row(inv, 'edb_p5_animsets', row)
    for table in TYPED:
        inv.counts['public', table] = sum(inv.details[table].values())
    require(inv.counts['public', 'edb_p5_events'] == motion['counts']['eventRecords'] > 0,
            'Incomplete P5 event index')


def source_inventory(root):
    root = Path(root)
    local = root / '.local'
    inv = Inventory(columns=public_columns())
    profiles = read(ROOT / 'edgedb/game-builds.json')
    for catalog in BUILDS:
        collect_catalog(inv, local, catalog, profiles)
    for file, tables in STUDIES.items():
        with database(local / file) as db:
            for src, target in tables.items():
                n = count(db, src)
                require(n > 0, f'Empty study table {file}/{src}')
                inv.counts['public', 'edb_' + target] = n
    collect_documents(inv, root / 'planning')
    collect_structures(inv, local)
    require(len(inv.schemas) >= 73 and len(inv.manifest) >= 315 and structure_schema(IMPACT) in inv.schemas,
            'Missing historical structure databases or tables')
    require(inv.counts.keys() == inv.columns.keys(), 'The verifier table list differs from the ETL schema')
    return inv


def identity(value):
    """An unpacked identity is a list. A public reference keeps just its digest."""
    return value if isinstance(value, str) else hashlib.sha256(canonical(value).encode()).hexdigest()


def public_reference(source):
    """Return a JSON-safe inventory. Passing an Inventory reuses all file reads."""
    if not isinstance(source, Inventory):
        source = source_inventory(source)
    tables = []
    for (schema, name), rows in sorted(source.counts.items()):
        key = schema, name
        item = dict(schema=schema, table=name, rows=rows, columns=[list(c) for c in source.columns[key]])
        if schema == 'public':
            if name in source.split:
                item['catalogRows'] = dict(source.split[name])
            if source.projection(name) is not None:
                item['projectionSha256'] = source.projection(name)
        else:
            item['manifestSha256'] = identity(source.manifest[key])
        tables.append(item)
    return dict(schema='edgedb.complete-reference.1', tables=tables,
                catalogSha256={k: identity(v) for k, v in sorted(source.catalogs.items())})


def inventory_from_reference(reference):
    """Read a public reference in memory. Identifiers here never become SQL."""
    require(reference['schema'] == 'edgedb.complete-reference.1', 'Unsupported reference schema')
    inv = Inventory()

    def sha(value):
        require(re.fullmatch('[a-f0-9]{64}', value), 'Invalid reference digest')
        return value

    inv.catalogs = {k: sha(v) for k, v in reference['catalogSha256'].items()}
    for item in reference['tables']:
        key = schema, name = item['schema'], item['table']
        rows = item['rows']
        require(type(rows) is int and rows >= 0 and key not in inv.counts, 'Invalid or duplicate reference table')
        inv.counts[key] = rows
        inv.columns[key] = [tuple(c) for c in item['columns']]
        require(inv.columns[key] and all(len(c) == 2 for c in inv.columns[key]), 'Invalid reference columns')
        if schema != 'public':
            inv.schemas.add(schema)
            inv.manifest[key] = sha(item['manifestSha256'])
        else:
            if name in CATALOG_TABLES:
                split = item['catalogRows']
                require(all(type(n) is int and n >= 0 for n in split.values()) and sum(split.values()) == rows,
                        f'Incorrect catalog split for {name}')
                inv.split[name] = split
            if name in (*TYPED, 'edb_documents', 'edb_meta', 'edb_classifications'):
                inv.projections[name] = sha(item['projectionSha256'])
    return inv


def check_reference(inv):
    require(set(inv.catalogs) == set(BUILDS) and len(inv.schemas) >= 73 and len(inv.manifest) >= 315
            and structure_schema(IMPACT) in inv.schemas, 'Incomplete reference inventory')
    require({key: value for key, value in inv.columns.items() if key[0] == 'public'} == public_columns(),
            'Reference public schema does not match this checkout')
    require(inv.counts['public', 'edb_documents'] >= 222 and inv.counts['public', 'edb_p8_predictions'] == 15
            and inv.counts['public', 'edb_struct_import'] == len(inv.manifest),
            'Reference document, prediction or manifest counts are incomplete')
    for table in CATALOG_TABLES:
        required = {'stock251'} if table == 'edb_classifications' else set(BUILDS)
        require(set(inv.split[table]) == required and all(inv.split[table].values()),
                f'Incomplete catalog split on {table}')


STAMP_TABLES = ('public.edb_sources', 's_source_files.files',
                's_source_integrity.checks', 's_repair_payloads.done')
DOCUMENT_TABLES = {'public.edb_documents': 'content', 'public.edb_classifications': 'evidence'}


def redaction_sql(stamp_tables=STAMP_TABLES):
    """Report counts only, never a profile name or a device/file identifier."""
    profile = (r'(?<![a-z0-9_])[a-z]:[\\/]+(users|documents and settings)[\\/]+'
               r'(?!(public|default|default user|all users|%username%)([\\/]|"))[^\\/"]')
    sensitive = r'"(ownerNote|verbatimOrder|savesBefore|savesAfter)"\s*:|\m(manual|quick|auto)save[-_ ]?[0-9]+'
    stamp = r'^\s*\[\s*[0-9]+\s*,\s*-?[0-9]+\s*,\s*0\s*,\s*0\s*\]\s*$'
    for table in (*stamp_tables, *DOCUMENT_TABLES):
        if table in stamp_tables:
            problem = f"stamp IS NULL OR stamp !~ '{stamp}'"
        else:
            problem = f"{DOCUMENT_TABLES[table]}::text ~* '{profile}|{sensitive}'"
        yield f"""SELECT $cmd$SELECT json_build_array('redaction','{table}',count(*),
                count(*) FILTER (WHERE {problem})) FROM {table}$cmd$
            WHERE to_regclass('{table}') IS NOT NULL
            \\gexec"""


def row_checksum_sql(tables):
    """Hash each binary record, including repeats, without relying on heap order."""
    # Use 256 buckets so that no aggregate needs to hold a whole table. All
    # identifiers come from the PostgreSQL catalog, quoted by format(%I).
    return f"""
        SET LOCAL work_mem = '64MB';
        SELECT format($cmd$
          WITH buckets AS (
            SELECT get_byte(h,0) AS b, count(*) AS n,
                   sha256(string_agg(h,''::bytea ORDER BY h)) AS d
            FROM (SELECT sha256(record_send(ROW(%s))) AS h FROM %I.%I) AS sub
            GROUP BY 1
          )
          SELECT json_build_array('checksum',%L,coalesce(sum(n),0),
                   encode(sha256(coalesce(string_agg(d,''::bytea ORDER BY b),''::bytea)),'hex'))
          FROM buckets
        $cmd$, (SELECT string_agg(format('%I',a.attname),',' ORDER BY a.attnum)
                FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
                  AND (n.nspname, c.relname, a.attname) NOT IN (
                    ('public','edb_catalogs','imported_at'), ('public','edb_documents','loaded_at'),
                    ('public','edb_struct_import','completed_at'))),
                n.nspname, c.relname, n.nspname||'.'||c.relname)
        {tables} ORDER BY n.nspname,c.relname
        \\gexec"""


def verification_sql(*, all_rows=False):
    # psql \gexec expands only SELECT statements. Identifiers from PostgreSQL's
    # catalog use format(%I), never string concatenation. Missing relations are
    # omitted here and reported individually during comparison.
    tables = """FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r','p') AND
        ((n.nspname = 'public' AND left(c.relname,4) = 'edb_') OR left(n.nspname,2) = 's_')"""
    chunks = [
        "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;",
        "SET LOCAL standard_conforming_strings = on;",
        "SET LOCAL search_path = pg_catalog;",
        "SET LOCAL extra_float_digits = 3;",
        "SELECT json_build_array('schema',nspname) FROM pg_namespace WHERE left(nspname,2)='s_';",
        f"""SELECT json_build_array('columns', n.nspname, c.relname,
            (SELECT json_agg(json_build_array(a.attname, format_type(a.atttypid, a.atttypmod)) ORDER BY a.attnum)
             FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped))
            {tables};""",
        f"""SELECT format($cmd$SELECT json_build_array('count',%L,%L,count(*)) FROM %I.%I$cmd$,
            n.nspname,c.relname,n.nspname,c.relname) {tables} ORDER BY n.nspname,c.relname
            \\gexec""",
    ]

    def query(table, tag, fields, tail=''):
        chunks.append(f"""SELECT $cmd$SELECT json_build_array('{tag}','{table}',{fields})
                FROM public.{table} {tail}$cmd$ WHERE to_regclass('public.{table}') IS NOT NULL
            \\gexec""")

    for table in CATALOG_TABLES:
        query(table, 'split', 'catalog,count(*)', 'GROUP BY catalog')
    query('edb_catalogs', 'catalog', 'catalog,snapshot,generation,build,release,edge_count')
    query('edb_struct_import', 'manifest', 'schema_name,table_name,src_file,rows,bytes')
    query('edb_documents', 'detail', 'doc,path,bytes,content IS NOT NULL')
    query('edb_meta', 'detail', 'catalog,k,v')
    query('edb_classifications', 'detail', """catalog,key,review,kind,data_type,explanation,
          (key = evidence->>'key' AND review IS NOT DISTINCT FROM evidence->>'review'
            AND kind IS NOT DISTINCT FROM evidence->>'kind' AND explanation IS NOT DISTINCT FROM evidence->>'reason')""")
    columns = public_columns()
    for table in TYPED:
        query(table, 'detail', ','.join(quote(k) for k, _ in columns['public', table]))
    chunks.extend(redaction_sql())
    if all_rows:
        chunks.append(row_checksum_sql(tables))
    chunks.append('COMMIT;')
    return '\n'.join(chunks) + '\n'


def parse_rows(raw):
    inv = Inventory()
    for line in raw.splitlines():
        if not line.strip():
            continue
        tag, name, *row = json.loads(line)
        if tag == 'schema':
            inv.schemas.add(name)
        elif tag == 'columns':
            inv.columns[name, row[0]] = [tuple(pair) for pair in row[1] or ()]
        elif tag == 'count':
            inv.counts[name, row[0]] = row[1]
        elif tag == 'split':
            inv.split[name][row[0]] = row[1]
        elif tag == 'catalog':
            inv.catalogs[row[0]] = row[1:]
        elif tag == 'manifest':
            inv.manifest[row[0], row[1]] = row[2:]
        elif tag == 'detail':
            if name in TYPED:
                typed_row(inv, name, row)
            else:
                inv.detail(name, row)
        elif tag == 'redaction':
            inv.redactions[name] = {'checked': row[0], 'flagged': row[1]}
        elif tag == 'checksum':
            require(name not in inv.row_checksums and len(row) == 2 and type(row[0]) is int
                    and row[0] >= 0 and re.fullmatch('[0-9a-f]{64}', row[1]), 'Invalid table checksum')
            inv.row_checksums[name] = row
        else:
            raise ValueError('Unexpected result from PostgreSQL')
    return inv


def run_psql(pg_bin, sql):
    psql = 'psql.exe' if os.name == 'nt' else 'psql'
    if pg_bin is not None:
        psql = str(pg_bin / psql if pg_bin.is_dir() else pg_bin)
    env = dict(os.environ)
    for key, default in {'PGHOST': 'localhost', 'PGPORT': '5432', 'PGUSER': 'edgedb',
                         'PGDATABASE': 'edgedb', 'PGPASSWORD': ''}.items():
        env[key] = env.get('EDGEDB_' + key, default)
    env.update(PGAPPNAME='edgedb-complete-verifier', PGCLIENTENCODING='UTF8', PGOPTIONS='-c default_transaction_read_only=on')
    result = subprocess.run([psql, '-X', '-qAt', '-w', '-v', 'ON_ERROR_STOP=1', '-f', '-'],
                            input=sql.encode(), env=env, capture_output=True)
    if result.returncode:
        diagnostic = result.stderr.decode('utf-8', 'replace')
        if env['PGPASSWORD']:
            diagnostic = diagnostic.replace(env['PGPASSWORD'], '[redacted]')
        print(diagnostic[:1500], file=sys.stderr)
        raise ValueError(f'psql failed with exit code {result.returncode}. See stderr.')
    return result.stdout


def pg_inventory(pg_bin, *, all_rows=False):
    return parse_rows(run_psql(pg_bin, verification_sql(all_rows=all_rows)))


def compare(source, pg, *, require_redaction=False, checksums=None):
    errors = []
    tables = []
    for schema, table in sorted(source.counts.keys() | pg.counts.keys() | source.manifest.keys() | pg.manifest.keys()):
        key = schema, table
        expected, actual = source.counts.get(key), pg.counts.get(key)
        item = dict(schema=schema, table=table, expected=expected, actual=actual)
        problems = []
        if expected is None:
            problems.append('unexpected table or manifest entry')
        if actual is None:
            problems.append('missing table')
        elif expected != actual:
            problems.append('row count')
        columns = source.columns.get(key, [])
        observed = pg.columns.get(key, [])
        if columns != observed:
            fallback = [(k, 'bytea' if typ == 'bytea' else 'text') for k, typ in columns]
            if schema != 'public' and observed == fallback:
                item['textFallback'] = True
            problems.append('column names, order or types')
        item['columns'] = len(observed)
        if checksums is not None:
            name = f'{schema}.{table}'
            measured = pg.row_checksums.get(name)
            item['rowChecksumMatches'] = bool(measured and measured[0] == expected and measured == checksums.get(name))
            if not item['rowChecksumMatches']:
                problems.append('row checksum')
        if schema == 'public':
            if table in source.split:
                item['catalogs'] = dict(expected=source.split[table], actual=pg.split.get(table, {}))
                if source.split[table] != pg.split.get(table):
                    problems.append('catalog splits')
            if table in source.details or table in source.projections:
                item['projectionMatches'] = source.projection(table) == pg.projection(table)
                if not item['projectionMatches']:
                    problems.append('projected rows')
        else:
            item['manifestMatches'] = (key in source.manifest and key in pg.manifest and
                                       identity(source.manifest[key]) == identity(pg.manifest[key]))
            if not item['manifestMatches']:
                problems.append('structure manifest')
        item['ok'] = not problems
        tables.append(item)
        if problems:
            errors.append(f'{schema}.{table}: ' + ', '.join(problems))
    if source.schemas != pg.schemas:
        errors.append('Structure schema set differs')
    catalog_match = ({k: identity(v) for k, v in source.catalogs.items()} ==
                     {k: identity(v) for k, v in pg.catalogs.items()})
    if not catalog_match:
        errors.append('Catalog identities, generations, releases or edge counts differ')
    if require_redaction:
        for table in (*STAMP_TABLES, *DOCUMENT_TABLES):
            receipt = pg.redactions.get(table)
            count = source.counts.get(tuple(table.split('.')))
            if not receipt or receipt['checked'] != count or receipt['flagged'] != 0:
                errors.append(f'{table}: missing or failed identity check. See docs/REDACTION.md')

    def totals(inv):
        return dict(tables=len(inv.counts), rows=sum(inv.counts.values()), structureSchemas=len(inv.schemas),
                    structureTables=sum(1 for schema, _ in inv.counts if schema != 'public'),
                    structureRows=sum(n for (schema, _), n in inv.counts.items() if schema != 'public'),
                    documents=inv.counts.get(('public', 'edb_documents')))

    if checksums is not None and set(checksums) != {f'{s}.{t}' for s, t in source.counts}:
        errors.append('Row checksum inventory does not match the expected tables')
    coverage = ('SHA-256 of every row, excluding three database load timestamps.' if checksums is not None else
                'Large SQLite tables are checked by counts and schema, without a row-by-row content comparison.')
    return dict(schema='edgedb.complete-verification.1', ok=not errors, errors=errors, tables=tables,
                expected=totals(source), actual=totals(pg), catalogIdentityMatches=catalog_match,
                missingSchemas=sorted(source.schemas - pg.schemas), unexpectedSchemas=sorted(pg.schemas - source.schemas),
                excludedSources=source.excluded, identityChecks=pg.redactions,
                coverage='Exact table counts, catalog splits, columns, structure manifest, document names and byte '
                         'counts, classification projections, catalog metadata, P5/P6 join and P8 projected rows. '
                         + coverage)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument('--source', type=Path, help='Read .local and planning under this folder.')
    inputs.add_argument('--reference', type=Path, help='Check a restore against a published reference without SQLite files.')
    parser.add_argument('--save-reference', type=Path, help='Also export public counts, types and row digests from --source.')
    parser.add_argument('--all-rows', action='store_true',
                        help='Additionally checksum all application rows against pg/row-checksums.json (PostgreSQL 18).')
    parser.add_argument('--pg-bin', type=Path, help='PostgreSQL bin directory or psql executable. Defaults to PATH.')
    parser.add_argument('--output', type=Path, required=True, help='Verification manifest outside the input data folders.')
    args = parser.parse_args(argv)
    output = args.output.resolve()
    root = (args.source or Path(os.environ.get('EDGEDB_DATA_ROOT', ROOT))).resolve()
    if args.reference and (args.save_reference or output == args.reference.resolve()):
        parser.error('Use a separate --output file, and only use --save-reference with source data.')
    if args.save_reference and output == args.save_reference.resolve():
        parser.error('The report and the public reference must use different files.')
    if not args.reference and any(path.resolve().is_relative_to((root / name).resolve())
                                  for name in ('.local', 'planning') for path in (output, args.save_reference) if path):
        parser.error('Choose output files outside .local/ and planning/.')
    reference = None
    try:
        if args.reference:
            source = inventory_from_reference(read(args.reference))
            check_reference(source)
        else:
            print('Counting published SQLite and planning inputs...', file=sys.stderr, flush=True)
            source = source_inventory(root)
            reference = public_reference(source)
            check_reference(inventory_from_reference(reference))
            if args.save_reference:
                args.save_reference.parent.mkdir(exist_ok=True, parents=True)
                args.save_reference.write_text(json.dumps(reference, indent=2) + '\n', encoding='utf-8')
        print(f'Checking PostgreSQL against {len(source.counts)} tables...', file=sys.stderr, flush=True)
        if args.all_rows:
            print('Hashing every row. This can take several minutes.', file=sys.stderr, flush=True)
        pg = pg_inventory(args.pg_bin, all_rows=args.all_rows)
        checksums = read(ROOT / 'pg/row-checksums.json') if args.all_rows else None
        if args.all_rows:
            require(isinstance(checksums, dict) and len(checksums) == len(source.counts), 'Invalid checksum inventory')
        report = compare(source, pg, require_redaction=True, checksums=checksums)
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        report = dict(schema='edgedb.complete-verification.1', ok=False, errors=[str(error)])
    # Keep a portable summary of the exact inputs used for this comparison.
    # It can be extracted from the report for a later restore without SQLite.
    if reference is not None:
        report['sourceReference'] = reference
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k in ('ok', 'errors', 'expected', 'actual')}))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
