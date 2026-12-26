"""Download and verify one EDGEdb recovery file, or join its numbered parts offline."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESTINATION = ROOT / ".local/recovery"
TAG = "recovery-v1"
BASE = f"https://github.com/jjsr420/EDGEdb/releases/download/{TAG}/"
HISTORICAL_TAG = "historical-v1"
NAMES = {"backup": "EDGEdb-complete.pgarchive", "archive": "EDGEdb-full-inputs.zip",
         "historical": "EDGEdb-historical.pgarchive"}
BLOCK = 4 * 1024 * 1024
ATTEMPTS = 4


def log(message):
    print(message, file=sys.stderr, flush=True)


def file_record(kind):
    """The local release list describes the split. Publication pins the whole file."""
    historic = kind == "historical"
    parts_file = ROOT / ("pg/historical-release.json" if historic else "pg/release-assets.json")
    reference = ROOT / ("pg/historical-tables.json" if historic else "pg/publication.json")
    tag = HISTORICAL_TAG if historic else TAG
    release = json.loads(parts_file.read_bytes())
    publication = json.loads(reference.read_bytes())
    if not isinstance(release, dict) or release.get("tag") != tag:
        raise ValueError(f"Expected release {tag} in {parts_file.name}")
    name = NAMES[kind]
    record = release["files"][kind]

    def validate(item, expected):
        if (not isinstance(item, dict) or item.get("name") != expected
                or type(item.get("bytes")) is not int or item["bytes"] <= 0
                or not isinstance(item.get("sha256"), str)
                or not re.fullmatch("[0-9a-f]{64}", item["sha256"])):
            raise ValueError(f"Invalid release metadata for {expected}")

    validate(record, name)
    if (record["bytes"] != publication[kind + "Bytes"]
            or record["sha256"] != publication[kind + "Sha256"]):
        raise ValueError(f"{name} does not match pg/{reference.name}")
    parts = record.get("parts")
    if not isinstance(parts, list) or not parts:
        raise ValueError(f"No parts listed for {name}")
    for number, part in enumerate(parts, 1):
        validate(part, f"{name}.{number:03d}")
    if sum(part["bytes"] for part in parts) != record["bytes"]:
        raise ValueError(f"Part sizes do not add up for {name}")
    return record


class SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if url.scheme != "https" or not url.hostname or url.username is not None:
            raise ValueError("Unexpected release redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_part(name):
    # Always start with the public release URL. Signed CDN redirects can expire.
    base = BASE.replace(TAG, HISTORICAL_TAG) if name.startswith(NAMES["historical"] + ".") else BASE
    request = Request(base + name, headers={"User-Agent": "EDGEdb-recovery",
                                           "Accept": "application/octet-stream",
                                           "Accept-Encoding": "identity"})
    return build_opener(SecureRedirect()).open(request, timeout=90)


def check_regular(path, info):
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f"Refusing a linked or non-regular file at {path}")


@contextmanager
def partial_file(path):
    """Lock the resumable payload itself so interrupted runs leave no lockfile."""
    if os.path.lexists(path):
        check_regular(path, path.lstat())
        stream = path.open("r+b")
    else:
        stream = path.open("x+b")
    with stream:
        check_regular(path, os.fstat(stream.fileno()))
        if not os.path.samestat(path.lstat(), os.fstat(stream.fileno())):
            raise ValueError(f"The partial file changed while opening {path}")
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError(f"Cannot lock {path.name}. Check for another active download.") from exc
        yield stream


def copy_part(source, part, target=None):
    """Read exactly one part. Resume checks have another part immediately after it."""
    remaining = part["bytes"]
    digest = hashlib.sha256()
    last = time.monotonic()
    while remaining:
        chunk = source.read(min(BLOCK, remaining))
        if not chunk:
            return False
        digest.update(chunk)
        if target is not None:
            target.write(chunk)
        remaining -= len(chunk)
        if time.monotonic() - last >= 15:
            log(f"{part['name']}  {100 * (1 - remaining / part['bytes']):.0f}%")
            last = time.monotonic()
    return digest.hexdigest() == part["sha256"] and (target is None or not source.read(1))


def append_part(stream, part, from_parts):
    name = part["name"]
    offset = stream.tell()
    retries = ATTEMPTS if from_parts is None else 1
    for attempt in range(retries):
        try:
            source = open_part(name) if from_parts is None else (from_parts / name).open("rb")
            with source:
                if from_parts is None and source.status != 200:
                    raise ValueError(f"Unexpected HTTP status {source.status} for {name}")
                good = copy_part(source, part, stream)
            if good:
                stream.flush()
                os.fsync(stream.fileno())
                return
            reason = "incorrect size or SHA-256"
        except HTTPError as exc:
            exc.close()
            reason = f"HTTP {exc.code}"
            if exc.code < 500 and exc.code not in (408, 429):
                raise ValueError(f"{name} returned {reason}") from None
        except (HTTPException, URLError, TimeoutError, ConnectionError) as exc:
            reason = type(exc).__name__
        stream.seek(offset)
        stream.truncate()
        if attempt + 1 == retries:
            raise ValueError(f"{name} failed verification or download ({reason}). Rerun to resume.")
        delay = 2 ** attempt
        log(f"{name} failed ({reason}). Retrying in {delay}s.")
        time.sleep(delay)


def verify_file(stream, record):
    if os.fstat(stream.fileno()).st_size != record["bytes"]:
        return False
    stream.seek(0)
    return hashlib.file_digest(stream, "sha256").hexdigest() == record["sha256"]


def download(kind, destination=DEFAULT_DESTINATION, from_parts=None):
    record = file_record(kind)
    folder = Path(destination).expanduser().absolute()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / record["name"]
    partial = folder / f".{target.name}.{record['sha256'][:16]}.part"
    if os.path.lexists(target):
        check_regular(target, target.lstat())
        with target.open("rb") as stream:
            if not verify_file(stream, record):
                raise ValueError(f"Different file already exists at {target}. Choose another destination.")
        log(f"Existing {target.name} verified.")
        return target
    if from_parts is not None:
        from_parts = Path(from_parts).expanduser()
    parts = record["parts"]
    log(f"{'Joining' if from_parts is not None else 'Downloading'} {target.name} "
        f"({len(parts)} parts, {record['bytes']:,} bytes).")
    with partial_file(partial) as stream:
        size = os.fstat(stream.fileno()).st_size
        if size > record["bytes"]:
            raise ValueError(f"Oversized partial file at {partial}. Choose another destination.")
        for index, part in enumerate(parts, 1):
            start = stream.tell()
            if size >= start + part["bytes"] and copy_part(stream, part):
                log(f"Reused verified part {index}/{len(parts)}.")
                continue
            if size != start:
                # A partial or corrupt part and all following bytes must be fetched again.
                stream.seek(start)
                stream.truncate()
                size = start
            if shutil.disk_usage(folder).free < record["bytes"] - start:
                raise ValueError("Insufficient free space to finish this file.")
            log(f"Reading {part['name']} ({index}/{len(parts)}).")
            append_part(stream, part, from_parts)
            size = stream.tell()
            log(f"Verified {index}/{len(parts)} parts ({size:,} bytes).")
        log("Verifying assembled file against the release checksum.")
        if not verify_file(stream, record):
            raise ValueError("Assembled file failed SHA-256 or length verification.")
    # Neither operation replaces a file that appeared while we were downloading.
    if os.name == "nt":
        partial.rename(target)
    else:
        os.link(partial, target)
        partial.unlink()
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Rerun the same command to resume. Completed parts are checked before reuse. "
        "The final file is verified against the selected release. Existing files are never replaced."))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--backup", action="store_const", dest="kind", const="backup",
                       help="PostgreSQL backup for direct restore")
    group.add_argument("--archive", action="store_const", dest="kind", const="archive",
                       help="ZIP of SQLite and JSON inputs for a full rebuild")
    group.add_argument("--historical", action="store_const", dest="kind", const="historical",
                       help="Sanitized December 24 database with the 296 older migration tables")
    parser.add_argument("--destination", type=Path, default=DEFAULT_DESTINATION, metavar="DIR",
                        help="output folder (default .local/recovery under the repository root)")
    parser.add_argument("--from-parts", type=Path, metavar="DIR",
                        help="join local .001, .002, ... files without connecting to GitHub")
    args = parser.parse_args(argv)
    try:
        print(download(args.kind, args.destination, args.from_parts))
    except (ValueError, OSError, TypeError, KeyError, HTTPException) as exc:
        parser.exit(1, f"Recovery file unavailable: {exc}\n")
    except KeyboardInterrupt:
        parser.exit(130, "\nInterrupted. Rerun the same command to resume.\n")


if __name__ == "__main__":
    main()
