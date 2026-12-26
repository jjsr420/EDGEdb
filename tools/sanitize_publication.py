"""Remove identifying Windows profile prefixes from planning evidence.

The default is a read-only preview. Only exact file-digest references to a
changed document advance. Historical or unrelated pins stay as recorded.
No original names or private backup files are emitted.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.pack_database import check_path, safe_base


# Work on JSON bytes to preserve whitespace, line endings, escapes and key order.
# A drive is required: "ep1\\users\\..." is a game depot path.
PROFILE = re.compile(
    rb'(?<![a-z0-9_])[a-z]:(?P<sep>\\{2,}|\\?/)(?:Users|Documents and Settings)(?P=sep)'
    rb'(?P<name>(?:\\u[a-f0-9]{4}|[^\\/:*?"<>|\x00-\x1f])+)(?=[\\/"\x00-\x1f]|$)', re.I
)
PUBLIC = {b"public", b"default", b"default user", b"all users", b"%username%"}
NESTED = Path("p4-r1-observations/p4-r1-lipsync-map-selector.json")


def redact(data):
    """Replace just the local user-dependent prefix. Never rewrite depot keys."""
    if b":\\" not in data and b":/" not in data:
        return data
    return PROFILE.sub(lambda m: m[0] if m["name"].lower() in PUBLIC else b"%USERPROFILE%", data)


def documents(planning):
    paths = sorted(planning.glob("*.json"))
    if not paths:
        raise ValueError("No planning documents")
    if os.path.lexists(planning/NESTED.parent):
        check_path(planning/NESTED.parent, directory=True)
        if os.path.lexists(planning/NESTED):
            paths.append(planning/NESTED)
    local = planning.parent / ".local"
    if os.path.lexists(local):
        check_path(local, directory=True)
        paths.extend(local/name for name in ("stock25.json", "stock251.json") if os.path.lexists(local/name))
    for path in paths:
        check_path(path)
    return paths


def pin(data):
    return b'"' + sha256(data).hexdigest().encode("ascii") + b'"'


def planned_changes(paths):
    changes = {}
    for path in paths:
        data = path.read_bytes()
        result = redact(data)
        if data != result:
            changes[path] = (data, result)
    # Propagate only exact, quoted SHA-256 references. A digest from a different
    # historical version is evidence about that version and must not be replaced.
    pending = {pin(a): pin(b) for a, b in changes.values()}
    for _ in range(len(paths) + 1):
        if not pending:
            break
        later = {}
        for path in paths:
            data = changes[path][1] if path in changes else path.read_bytes()
            new = data
            for old_hash, new_hash in pending.items():
                if old_hash in new:
                    new = new.replace(old_hash, new_hash)
            if new != data:
                original = changes[path][0] if path in changes else data
                changes[path] = (original, new)
                later[pin(data)] = pin(new)
        pending = later
    if pending:
        raise ValueError("Circular document references")
    for original, updated in changes.values():
        json.loads(original)
        json.loads(updated)
    return changes


def replace_bytes(path, old, new):
    check_path(path)
    if path.read_bytes() != old:
        raise ValueError("Document changed during redaction")
    with NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(new)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            out.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def sanitize(planning, *, apply=False):
    planning = safe_base(planning)
    paths = documents(planning)
    changes = planned_changes(paths)
    if apply:
        done = []
        try:
            for path, (old, new) in changes.items():
                replace_bytes(path, old, new)
                done.append(path)
        except BaseException:
            for path in reversed(done):
                old, new = changes[path]
                replace_bytes(path, new, old)
            raise
    return {"applied": apply, "checked": len(paths),
            "changed": [path.relative_to(planning.parent).as_posix() for path in changes]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--planning", type=Path, required=True, help="Path to the planning directory")
    parser.add_argument("--apply", action="store_true", help="Apply changes after previewing them")
    args = parser.parse_args()
    try:
        print(json.dumps(sanitize(args.planning, apply=args.apply), indent=2))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Sanitization failed ({type(exc).__name__}). Check the input tree and file access.\n")


if __name__ == "__main__":
    main()
