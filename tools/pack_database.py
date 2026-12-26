"""Pack or check ETL inputs. Keep local research exports separate from reviewed public releases."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import sys
from tempfile import TemporaryDirectory
import time
import zipfile

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.redact_stamps import has_stamps, sanitized_copy

FORMAT = "EDGEdb-private-inputs-1"
CATALOGS = ("stock25", "stock251")
PINNED_STAGE = "5df5819d18a742a99a26dd2c883c9f56.impact.stage.sqlite"
STAGE_HASH = "61e0f07576beea5809896cff86d01536c68f4b6a4d6ea1d3e17833c3bae47ea0"
REQUIRED = {
    ".local/p6/scenes.sqlite", ".local/p6/quests.sqlite", ".local/p7/world.sqlite",
    "planning/classifications.json", "planning/p5-motion-index.json",
    "planning/p6-anim-join.json", "planning/p8-exit.json",
}
SQLITE = re.compile(r"stock251?-[a-f0-9]{64}\.sqlite")
HASH = re.compile(r"[a-f0-9]{64}")
BLOCK = 4 << 20
MAX_MANIFEST = 4 << 20


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_path(path, directory=False):
    """Exclude links, junctions and aliased files even on Windows."""
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"Linked path rejected: {path}")
    if directory:
        require(stat.S_ISDIR(info.st_mode), f"Expected directory: {path}")
    else:
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, f"Expected regular unlinked file: {path}")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def safe_base(path):
    path = Path(path).absolute()
    require(".." not in path.parts, "Parent traversal is not supported")
    for component in [*reversed(path.parents), path]:
        check_path(component, directory=True)
    return path


def input_stamp(path, *, original=False):
    """WAL sidecars are not packed. Refuse values that may depend on them."""
    if path.suffix == ".sqlite":
        # The original retained impact extract has a stale rollback journal. Its
        # standalone database is pinned below by SHA-256. Never copy the journal.
        suffixes = ("-wal",) if original and path.name == PINNED_STAGE else ("-wal", "-journal")
        require(not any(os.path.lexists(str(path) + ext) for ext in suffixes),
                f"Close active SQLite writers before packing or verifying: {path.name}")
    return check_path(path)


def category(name):
    require(isinstance(name, str), "Invalid file name")
    if name in REQUIRED and name.startswith(".local/"):
        return name.split("/")[1]
    if name in {f".local/{tag}.json" for tag in CATALOGS}:
        return "pointers"
    parent, _, leaf = name.rpartition("/")
    if parent in (".local", ".local/deep") and SQLITE.fullmatch(leaf):
        return "catalogs" if parent == ".local" else "deep"
    if (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,220}", leaf)
            and not re.fullmatch(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])", leaf.split(".")[0], re.I)):
        if parent == "planning" and leaf.endswith(".json"):
            return "planning"
        if (parent == ".local/structures" and leaf.endswith(".sqlite") and not SQLITE.fullmatch(leaf)
                and (leaf == PINNED_STAGE or not leaf.endswith(".stage.sqlite"))):
            return "structures"
    raise ValueError(f"Unexpected archive path: {name!r}")


def transfer(source, target=None):
    digest = sha256()
    size = 0
    while chunk := source.read(BLOCK):
        digest.update(chunk)
        size += len(chunk)
        if target is not None:
            target.write(chunk)
    return digest.hexdigest(), size


def select_inputs(root):
    """Only published snapshots, their own ledgers and the ETL's study inputs."""
    local = root / ".local"
    for folder in (local, local/"deep", local/"p6", local/"p7", local/"structures", root/"planning"):
        check_path(folder, directory=True)
    selected = set(REQUIRED)
    pins = {}
    for tag in CATALOGS:
        pointer = local / f"{tag}.json"
        require(check_path(pointer)[2] <= 4096, f"Invalid pointer size: {tag}")
        obj = json.loads(pointer.read_bytes())
        require(isinstance(obj, dict), f"Invalid pointer: {tag}")
        snapshot = obj.get("snapshot")
        require(obj.get("schema") == 1 and isinstance(snapshot, str) and HASH.fullmatch(snapshot),
                f"Invalid pointer: {tag}")
        dbfile = local / f"{tag}-{snapshot}.sqlite"
        check_path(dbfile)
        with closing(sqlite3.connect(dbfile.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            row = db.execute("SELECT v FROM meta WHERE k='info'").fetchone()
            require(row, f"Missing catalog metadata: {tag}")
            info = json.loads(row[0])
        require(isinstance(info, dict) and isinstance(info.get("deep"), dict),
                f"Invalid deep metadata: {tag}")
        pin = info["deep"].get("ledger")
        require(info.get("id") == tag and info.get("snapshot") == snapshot
                and isinstance(pin, str) and HASH.fullmatch(pin), f"Invalid catalog metadata: {tag}")
        selected.update((f".local/{pointer.name}", f".local/{dbfile.name}"))
        candidates = sorted(p for p in (local/"deep").iterdir()
                            if p.name.startswith(tag + "-") and SQLITE.fullmatch(p.name))
        for candidate in candidates:
            check_path(candidate)
            if len(candidates) > 1:
                with candidate.open("rb") as stream:
                    if transfer(stream)[0] != pin:
                        continue
            name = ".local/deep/" + candidate.name
            pins[name] = pin
            selected.add(name)
            break
        else:
            raise ValueError(f"No matching ledger: {tag}")
    for file in (local/"structures").iterdir():
        if file.name.endswith(".sqlite") and not SQLITE.fullmatch(file.name):
            if file.name.endswith(".stage.sqlite"):
                # A single historical impact table was retained in the published database.
                if file.name != PINNED_STAGE:
                    continue
                pins[".local/structures/" + file.name] = STAGE_HASH
            selected.add(".local/structures/" + file.name)
    selected.update("planning/" + p.name for p in (root/"planning").iterdir() if p.name.endswith(".json"))
    return sorted(selected), pins


def manifest_for(files):
    counts = {}
    names = set()
    total = 0
    for item in files:
        require(isinstance(item, dict) and set(item) == {"path", "bytes", "sha256"}, "Invalid file record")
        name = item["path"]
        group = category(name)
        require(name.lower() not in names, f"Duplicate file: {name}")
        names.add(name.lower())
        counts[group] = counts.get(group, 0) + 1
        require(type(item["bytes"]) is int and item["bytes"] > 0 and isinstance(item["sha256"], str)
                and HASH.fullmatch(item["sha256"]), f"Invalid size or digest: {name}")
        total += item["bytes"]
        if name.endswith("/" + PINNED_STAGE):
            require(item["sha256"] == STAGE_HASH, "Retained historical impact file changed")
    require(REQUIRED <= names and all(counts.get(key) == 2 for key in ("pointers", "catalogs", "deep"))
            and counts.get("structures"), "Incomplete database pack")
    return dict(format=FORMAT, fileCount=len(files), totalBytes=total, counts=counts, files=files)


def create(source, output):
    from tools.sanitize_publication import sanitize

    root = safe_base(source)
    output = Path(output).absolute()
    safe_base(output.parent)
    require(not output.is_relative_to(root), "The private archive belongs outside the source tree")
    require(not os.path.lexists(output), "Output already exists")
    names, pins = select_inputs(root)
    stamps = {}
    for name in names:
        category(name)
        stamps[name] = input_stamp(root/name, original=True)
    if sanitize(root / "planning")["changed"]:
        raise ValueError("Identifying Windows profile path detected. Preview tools/sanitize_publication.py "
                         "--planning <path> and rerun it with --apply before packing. See docs/REDACTION.md.")
    total = sum(stamp[2] for stamp in stamps.values())
    print(f"Packing {len(names)} files, {total:,} bytes. Local study exports need privacy review.", file=sys.stderr, flush=True)
    start = time.monotonic()
    with TemporaryDirectory(prefix=".private-pack-", dir=output.parent) as work:
        temp = Path(work) / "payload.zip"
        files = []
        done = 0
        last = 0
        with zipfile.ZipFile(temp, "x", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
            for name in names:
                source_path = root / name
                expected = stamps[name][2]
                if has_stamps(name):
                    # Keep the original file identities for local game validation only.
                    source_path = sanitized_copy(name, source_path, Path(work) / "portable.sqlite")
                    expected = source_path.stat().st_size
                with source_path.open("rb") as src, archive.open(name, "w", force_zip64=True) as dst:
                    digest, size = transfer(src, dst)
                if has_stamps(name):
                    source_path.unlink()
                require(size == expected and pins.get(name, digest) == digest,
                        f"Size or pinned SHA-256 mismatch: {name}")
                files.append(dict(path=name, bytes=size, sha256=digest))
                done += stamps[name][2]
                if done - last >= 512 << 20 or done == total:
                    last = done
                    print(f"{done*100/total:.1f}%  {done:,}/{total:,} bytes  {time.monotonic()-start:.1f}s",
                          file=sys.stderr, flush=True)
            require(all(input_stamp(root/name, original=True) == stamps[name] for name in names),
                    "Source changed during creation")
            manifest = manifest_for(files)
            data = json.dumps(manifest, indent=2).encode("utf8")
            require(len(data) <= MAX_MANIFEST, "Manifest too large")
            archive.writestr("manifest.json", data)
        if os.name == "nt":
            temp.rename(output)
        else:
            os.link(temp, output)
    return manifest


def checked_manifest(data):
    require(len(data) <= MAX_MANIFEST, "Manifest too large")
    value = json.loads(data)
    require(isinstance(value, dict) and isinstance(value.get("files"), list), "Invalid manifest")
    require(value == manifest_for(value["files"]), "Manifest totals or format do not match")
    return value


def check_selection(root, manifest):
    names, pins = select_inputs(root)
    hashes = {item["path"]: item["sha256"] for item in manifest["files"]}
    require(set(names) == set(hashes), "Manifest does not match the selected ETL inputs")
    for path, digest in pins.items():
        require(hashes[path] == digest, f"Pinned SHA-256 mismatch: {path}")


def verify_directory(root):
    """Verify a private extracted tree, including the catalog-to-ledger bindings."""
    root = safe_base(root)
    path = root / "manifest.json"
    require(check_path(path)[2] <= MAX_MANIFEST, "Manifest too large")
    manifest = checked_manifest(path.read_bytes())
    stamps = {}
    for item in manifest["files"]:
        file = root / item["path"]
        safe_base(file.parent)
        stamps[file] = input_stamp(file)
        require(stamps[file][2] == item["bytes"], f"Size mismatch: {file.name}")
        with file.open("rb") as stream:
            digest, _ = transfer(stream)
        require(digest == item["sha256"], f"Checksum mismatch: {file.name}")
    check_selection(root, manifest)
    require(all(input_stamp(file) == stamp for file, stamp in stamps.items()), "Inputs changed during verification")
    return manifest


def archive_manifest(archive):
    # Check every central-directory record before opening a single data member.
    entries = archive.infolist()
    require(len(entries) <= 20000, "Too many entries")
    files = {}
    for entry in entries:
        name = entry.filename
        require(name == entry.orig_filename and name not in files, "Duplicate or ambiguous ZIP entry")
        require((entry.flag_bits & 1) == 0 and entry.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                f"Unsupported ZIP entry: {name}")
        mode = stat.S_IFMT(entry.external_attr >> 16)
        require(mode in (0, stat.S_IFREG) and not entry.is_dir(), "Only regular ZIP files are supported")
        if name != "manifest.json":
            category(name)
        files[name] = entry.file_size
    require(0 < files.pop("manifest.json", 0) <= MAX_MANIFEST, "Missing or oversized manifest")
    data = archive.read("manifest.json")
    manifest = checked_manifest(data)
    require(files == {item["path"]: item["bytes"] for item in manifest["files"]},
            "ZIP member names or sizes do not match the manifest")
    return manifest, data


def extract(archive, destination):
    """Stage a verified extraction next to its destination. Never merge or overwrite."""
    target = Path(destination).absolute()
    safe_base(target.parent)
    if os.path.lexists(target):
        check_path(target, directory=True)
        require(not any(target.iterdir()), "A new or empty destination directory is required")
    with zipfile.ZipFile(archive) as source:
        manifest, data = archive_manifest(source)
        available = shutil.disk_usage(target.parent).free
        require(manifest["totalBytes"] + len(data) < available, "Insufficient free space for extraction")
        with TemporaryDirectory(prefix=".private-restore-", dir=target.parent) as temp:
            stage = Path(temp) / "inputs"
            stage.mkdir()
            done = last = 0
            for item in manifest["files"]:
                name = item["path"]
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with source.open(name) as src, path.open("xb") as out:
                    digest, size = transfer(src, out)
                require(digest == item["sha256"] and size == item["bytes"], f"Checksum mismatch: {name}")
                done += size
                if done - last >= 1 << 30:
                    print(f"Extracted and checked {done:,} bytes", file=sys.stderr, flush=True)
                    last = done
            check_selection(stage, manifest)
            (stage / "manifest.json").write_bytes(data)
            if os.path.lexists(target):
                check_path(target, directory=True)
                target.rmdir()  # Succeeds only if the requested directory is still empty.
            stage.rename(target)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    maker = sub.add_parser("create")
    maker.add_argument("--source", type=Path, required=True)
    maker.add_argument("--output", type=Path, required=True)
    unpacker = sub.add_parser("extract")
    unpacker.add_argument("--archive", type=Path, required=True)
    unpacker.add_argument("--destination", type=Path, required=True)
    verifier = sub.add_parser("verify")
    verifier.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "create":
            manifest = create(args.source, args.output)
        elif args.command == "extract":
            manifest = extract(args.archive, args.destination)
        else:
            manifest = verify_directory(args.source)
        print(json.dumps({k:v for k,v in manifest.items() if k != "files"}))
    except (ValueError, OSError, sqlite3.Error, zipfile.BadZipFile) as exc:
        parser.exit(1, f"Pack failed: {exc}\n")


if __name__ == "__main__":
    main()
