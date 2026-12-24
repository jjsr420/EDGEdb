"""Match archive dependency rows with CR2W flag-0 external import rows."""
from hashlib import sha256

DEPENDENCY_SQL = """SELECT rowid, sid, ordinal, src, dst,
       row_number() OVER (PARTITION BY sid,ordinal,dst ORDER BY rowid) AS occurrence
    FROM edges WHERE label IS NULL
    ORDER BY sid,ordinal,dst,occurrence"""
FLAG0_SQL = """SELECT rowid, sid, ordinal, src, dst,
       row_number() OVER (PARTITION BY sid,ordinal,dst ORDER BY rowid) AS occurrence
    FROM edges WHERE label='h' AND verb='imports'
      AND json_extract(guard,'$[1]')=0
    ORDER BY sid,ordinal,dst,occurrence"""


def has_correspondence_column(db):
    return any(row[1] == 'corresponds' for row in db.execute('PRAGMA table_info(edges)'))


def matched_pairs(db):
    """Yield exact one-to-one (dependency rowid, import rowid) matches in key order."""
    left = db.execute(DEPENDENCY_SQL)
    right = db.execute(FLAG0_SQL)
    dep = left.fetchone()
    imp = right.fetchone()
    while dep is not None and imp is not None:
        dk = (dep[1], dep[2], dep[4], dep[5])
        ik = (imp[1], imp[2], imp[4], imp[5])
        if dk != ik:
            raise ValueError(f'Archive dependency and flag-0 header import differ: {dk} versus {ik}')
        if dep[3] != imp[3]:
            raise ValueError(f'Archive dependency source differs from header source: {dep[0]} versus {imp[0]}')
        yield dep[0], imp[0], dep[1], dep[2], dep[3], dep[4]
        dep = left.fetchone()
        imp = right.fetchone()
    if dep is not None or imp is not None:
        extra = ('dependency', tuple(dep[:3]) + (dep[4],)) if dep is not None else ('flag-0 import', tuple(imp[:3]) + (imp[4],))
        raise ValueError(f'Unmatched {extra[0]} after correspondence: {extra[1]}')
    left.close()
    right.close()


def tolerant_pairs(db):
    """Yield exact one-to-one matches by occurrence key, skipping unmatched rows."""
    left = db.execute(DEPENDENCY_SQL).fetchall()
    right = db.execute(FLAG0_SQL).fetchall()

    def key(row):
        return row[1], row[2], row[3], row[4], row[5]

    i = j = 0
    while i < len(left) and j < len(right):
        dk, ik = key(left[i]), key(right[j])
        if dk == ik:
            dep, imp = left[i], right[j]
            yield dep[0], imp[0], dep[1], dep[2], dep[3], dep[4]
            i += 1
            j += 1
        elif dk < ik:
            i += 1
        else:
            j += 1


def report(db, strict=True):
    """Return composition counts, a deterministic mapping digest and examples.

    Pinned catalogs lack a corresponds column, so strict mode verifies the exact
    multiset equality per archive row, target and repeat occurrence. Tolerant
    mode is for new publication: it records unmatched rows instead of raising.
    """
    digest = sha256()
    count = 0
    examples = []
    pairs = matched_pairs(db) if strict else tolerant_pairs(db)
    for dep_id, imp_id, sid, ordinal, src, dst in pairs:
        digest.update(f'{dep_id}|{imp_id}\n'.encode('ascii'))
        count += 1
        if len(examples) < 3:
            examples.append(dict(dependencyRowid=dep_id, importRowid=imp_id, sid=sid,
                                 ordinal=ordinal, source=src, target=dst,
                                 dependencyPosition=_position(db, dep_id),
                                 importPosition=_position(db, imp_id)))
    deps = db.execute('SELECT count(*) FROM edges WHERE label IS NULL').fetchone()[0]
    flag0 = db.execute("""SELECT count(*) FROM edges WHERE label='h' AND verb='imports'
                          AND json_extract(guard,'$[1]')=0""").fetchone()[0]
    if deps != count or flag0 != count:
        if strict:
            raise ValueError(f'Correspondence coverage mismatch: {count} matched, {deps} dependencies, {flag0} flag-0 imports')
    flags = dict(db.execute("""SELECT CAST(json_extract(guard,'$[1]') AS TEXT),count(*)
                               FROM edges WHERE label='h' GROUP BY 1"""))
    embedded = db.execute("SELECT count(*) FROM edges WHERE label='h' AND verb='embeds'").fetchone()[0]
    media = db.execute("SELECT count(*) FROM edges WHERE label='m'").fetchone()[0]
    header_rows = db.execute("SELECT count(*) FROM edges WHERE label='h'").fetchone()[0]
    total = db.execute('SELECT count(*) FROM edges').fetchone()[0]
    external = int(flags.get('0', 0)) + int(flags.get('4', 0))
    if header_rows != sum(int(value) for value in flags.values()):
        raise ValueError('CR2W header edge rows do not match their stored flags')
    if strict:
        if int(flags.get('8', 0)) != embedded:
            raise ValueError('Embedded edge rows do not match flag 8')
        if header_rows != int(flags.get('0', 0)) + int(flags.get('4', 0)) + embedded:
            raise ValueError('CR2W header edge rows do not match flag and embedded composition')
    if total != deps + header_rows + media:
        raise ValueError('Edge rows do not match dependency, header and media composition')
    return dict(
        archiveDependencyRows=deps,
        flag0HeaderImports=flag0,
        headerImportRows=header_rows,
        cr2wExternalImports=external,
        cr2wEmbeddedHandles=embedded,
        headerFlags=dict(sorted(flags.items())),
        mediaRows=media,
        edgeRows=total,
        matchedPairs=count,
        unmatchedDependencies=deps - count,
        unmatchedFlag0Imports=flag0 - count,
        mappingSha256=digest.hexdigest(),
        examples=examples,
    )


def _position(db, rowid):
    row = db.execute('SELECT pos FROM edges WHERE rowid=?', (rowid,)).fetchone()
    return row[0]


def link_edges(db):
    """Populate edges.corresponds in both directions for exact occurrence matches."""
    if not has_correspondence_column(db):
        raise ValueError('Catalog edges table lacks a corresponds column')
    pairs = list(tolerant_pairs(db))
    with db:
        db.execute('CREATE TEMP TABLE correspondence(dep INTEGER PRIMARY KEY, imp INTEGER UNIQUE NOT NULL)')
        db.executemany('INSERT INTO correspondence VALUES (?,?)', [(dep, imp) for dep, imp, *_ in pairs])
        db.execute("""UPDATE edges SET corresponds=(
                         SELECT imp FROM correspondence WHERE dep=edges.rowid)
                      WHERE label IS NULL""")
        db.execute("""UPDATE edges SET corresponds=(
                         SELECT dep FROM correspondence WHERE imp=edges.rowid)
                      WHERE rowid IN (SELECT imp FROM correspondence)""")
        db.execute('DROP TABLE correspondence')
    reverse = db.execute("""SELECT count(*) FROM edges e JOIN edges r
                            ON r.rowid=e.corresponds AND r.corresponds=e.rowid
                            WHERE e.corresponds IS NOT NULL""").fetchone()[0]
    expected = 2 * len(pairs)
    if reverse != expected:
        raise ValueError('Dependency correspondence is not symmetric')
    return len(pairs)
