"""Durable, single-writer builds and immutable, pinned SQLite readers."""
import hashlib
import json
import os
from contextlib import contextmanager, closing
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parent.parent
HOME = ROOT / ".local"
SCHEMA = 1
DDL = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sources(
 id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, stamp TEXT, header TEXT, idx TEXT,
 size INTEGER, total INTEGER, distinctIds INTEGER, dependencies INTEGER);
CREATE TABLE IF NOT EXISTS providers(
 k TEXT NOT NULL, sid INTEGER NOT NULL, ordinal INTEGER NOT NULL, digest TEXT,
 storedSize INTEGER, rawSize INTEGER, segLo INTEGER, segHi INTEGER, depLo INTEGER, depHi INTEGER);
CREATE TABLE IF NOT EXISTS names(k TEXT NOT NULL, name TEXT NOT NULL, origin TEXT NOT NULL,
 PRIMARY KEY(k, name, origin)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS edges(src TEXT, dst TEXT, sid INTEGER, ordinal INTEGER, pos INTEGER,
 label TEXT, verb TEXT, location TEXT, guard TEXT, corresponds INTEGER);
CREATE TABLE IF NOT EXISTS issues(location TEXT, reason TEXT);
"""
INDEXES = (
    "CREATE INDEX IF NOT EXISTS providers_key ON providers(k,sid,ordinal)",
    "CREATE INDEX IF NOT EXISTS by_source ON edges(src)",
    "CREATE INDEX IF NOT EXISTS by_target ON edges(dst)",
    "CREATE INDEX IF NOT EXISTS name_lookup ON names(name COLLATE NOCASE)",
)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def validate_id(catalog):
    if not re.fullmatch(r'[a-z][a-z0-9_-]{0,39}', catalog):
        raise ValueError('Catalog ID must be lower-case letters, digits, dash or underscore')
    return catalog


def open_readonly(path):
    con = sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA query_only=ON')
    return con


def current(home, catalog):
    pointer = home / (validate_id(catalog) + '.json')
    value = json.loads(pointer.read_text(encoding='utf8'))
    if value.get('schema') != SCHEMA or not re.fullmatch('[0-9a-f]{64}', value['snapshot']):
        raise ValueError(pointer.name + ': unsupported snapshot pointer')
    return home / (catalog + '-' + value['snapshot'] + '.sqlite')


def published(home):
    return {file.stem: current(home, file.stem) for file in sorted(home.glob('*.json'))}


@contextmanager
def exclusive(home, catalog):
    """An OS lock is released on crash. Never discard another writer's stage."""
    home.mkdir(parents=True, exist_ok=True)
    with (home / (validate_id(catalog) + '.lock')).open('a+b') as handle:
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Build:
    """Only the active pointer changes. An interrupted stage stays resumable."""

    def __init__(self, home, catalog, inputs, clean=False):
        self.home = Path(home)
        self.catalog = validate_id(catalog)
        self.signature = fingerprint([SCHEMA, catalog, inputs])
        self.clean = clean
        self.stage = self.home / (catalog + '.stage.sqlite')
        self.db = None

    def __enter__(self):
        self.guard = exclusive(self.home, self.catalog)
        self.guard.__enter__()
        try:
            self.db = sqlite3.connect(self.stage, uri=True)
            self.db.execute('PRAGMA cache_size=-65536')
            self.db.execute('PRAGMA temp_store=FILE')
            self.db.executescript(DDL)
            saved = self.db.execute("SELECT v FROM meta WHERE k='signature'").fetchone()
            if saved and (self.clean or saved[0] != self.signature):
                with self.db:
                    for table in ('providers', 'sources', 'names', 'edges', 'issues', 'meta', 'inspections'):
                        self.db.execute('DROP TABLE IF EXISTS ' + table)
                self.db.executescript(DDL)
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO meta VALUES('signature',?)", (self.signature,))
            return self
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def __exit__(self, *exc):
        if self.db is not None:
            self.db.close()
        self.guard.__exit__(*exc)

    def publish(self, info, identity, check=None):
        db = self.db
        for sql in INDEXES:
            db.execute(sql)
        info = dict(info, id=self.catalog, schema=SCHEMA,
                    snapshot=fingerprint([self.signature, identity]))
        with db:
            db.execute("INSERT OR REPLACE INTO meta VALUES('info',?)", (json.dumps(info),))
        if db.execute("PRAGMA quick_check").fetchone() != ('ok',):
            raise ValueError('SQLite validation failed')
        if check:
            check()
        db.close()
        self.db = None
        final = self.home / (self.catalog + '-' + info['snapshot'] + '.sqlite')
        if final.exists():
            # Same immutable identity. Existing readers can safely keep their handle.
            with closing(open_readonly(final)) as existing:
                if json.loads(existing.execute("SELECT v FROM meta WHERE k='info'").fetchone()[0]) != info:
                    raise ValueError('Inconsistent results for same inputs')
            self.stage.unlink()
        else:
            self.stage.replace(final)
        tmp = self.home / (self.catalog + '.pending')
        with tmp.open('w', encoding='utf8') as out:
            json.dump({'schema': SCHEMA, 'snapshot': info['snapshot']}, out)
            out.flush()
            os.fsync(out.fileno())
        tmp.replace(self.home / (self.catalog + '.json'))
        return info
