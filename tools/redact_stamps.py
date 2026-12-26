"""Remove machine-specific file identities from disposable copies of stock receipts."""
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory


_CATALOG = re.compile(r"\.local/stock251?-[a-f0-9]{64}\.sqlite")
_STRUCTURES = {
    ".local/structures/repair-payloads.sqlite": "done",
    ".local/structures/source-files.sqlite": "files",
    ".local/structures/source-integrity.sqlite": "checks",
}
_BLOCK = 4 << 20
_PAIR = re.compile(rb", ?(-?\d{1,40}), ?(-?\d{1,40})\]")


def has_stamps(name):
    return bool(_CATALOG.fullmatch(name)) or name in _STRUCTURES


def _redact(copy, table):
    with closing(sqlite3.connect(copy)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA journal_mode=MEMORY")
        if db.execute("PRAGMA secure_delete=ON").fetchone() != (1,):
            raise ValueError("SQLite secure_delete is required")
        if db.execute("PRAGMA encoding").fetchone() != ("UTF-8",):
            raise ValueError("Expected UTF-8 SQLite data")
        if db.execute("SELECT 1 FROM sqlite_schema WHERE type='trigger'").fetchone():
            raise ValueError("Unexpected trigger in source copy")
        expected = Counter()
        changes = {}
        pairs = set()
        for value, in db.execute(f'SELECT stamp FROM "{table}"'):
            fields = json.loads(value) if isinstance(value, str) else None
            if (not isinstance(fields, list) or len(fields) != 4
                    or any(type(field) is not int for field in fields)
                    or fields[0] < 0 or fields[2] < 0 or fields[3] < 0):
                raise ValueError("Invalid source stamp")
            size, modified, device, inode = fields
            replacement = json.dumps([size, modified, 0, 0]) if device or inode else value
            expected[replacement] += 1
            if replacement != value:
                changes[value] = replacement
                pairs.add((str(device).encode(), str(inode).encode()))
        if not expected:
            raise ValueError("Empty source stamp table")
        # Avoid even a redundant UPDATE on a sanitized input so that its
        # SQLite change counter and archive checksum remain unchanged.
        if changes:
            with db:
                db.executemany(f'UPDATE "{table}" SET stamp=? WHERE stamp=?',
                               ((new, old) for old, new in changes.items()))
    return expected, pairs


def _residual(copy, pairs):
    # Include unused page regions and records crossing a read boundary.
    devices = {dev for dev, _ in pairs if len(dev) >= 12}
    inodes = {ino for _, ino in pairs if len(ino) >= 12}
    tail = b""
    with copy.open("rb") as stream:
        while block := stream.read(_BLOCK):
            block = tail + block
            if any(device in block for device in devices):
                return True
            for match in _PAIR.finditer(block):
                if match.groups() in pairs or match[2] in inodes:
                    return True
            tail = block[-128:]
    return False


def sanitized_copy(name, source, output):
    """Write a new ETL input. Never update an original or replace an existing file."""
    if not has_stamps(name):
        raise ValueError("Not a supported stock stamp store")
    source, output = Path(source), Path(output)
    if os.path.lexists(output):
        raise FileExistsError(output)
    if any(os.path.lexists(str(source) + suffix) for suffix in ("-journal", "-wal")):
        raise ValueError("Close SQLite writers before sanitizing")
    table = _STRUCTURES.get(name, "sources")
    with TemporaryDirectory(prefix=".redact-", dir=output.parent) as work:
        temp = Path(work) / "study.sqlite"
        shutil.copyfile(source, temp)
        expected, pairs = _redact(temp, table)
        # secure_delete covers new deletions only. Old page splits left
        # additional stamp copies even in some databases with zero free pages.
        if pairs and _residual(temp, pairs):
            compact = Path(work) / "compact.sqlite"
            with closing(sqlite3.connect(temp)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("VACUUM INTO ?", (str(compact.absolute()),))
            temp = compact
            if _residual(temp, pairs):
                raise ValueError("Residual file identity in sanitized SQLite bytes")
        with closing(sqlite3.connect(temp.absolute().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            if (db.execute(f'PRAGMA integrity_check("{table}")').fetchall() != [("ok",)]
                    or Counter(row[0] for row in db.execute(f'SELECT stamp FROM "{table}"')) != expected):
                raise ValueError("Sanitized stamp table failed verification")
        if os.name == "nt":
            temp.rename(output)
        else:
            os.link(temp, output)
    return output
