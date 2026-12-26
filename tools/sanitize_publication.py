"""Remove local profile paths and optionally prepare the public study records.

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


# Work on JSON bytes to preserve whitespace, line endings, escapes and key order.
# A drive is required: "ep1\\users\\..." is a game depot path.
PROFILE = re.compile(
    rb'(?<![a-z0-9_])[a-z]:(?P<sep>\\{2,}|\\?/)(?:Users|Documents and Settings)(?P=sep)'
    rb'(?P<name>(?:\\u[a-f0-9]{4}|[^\\/:*?"<>|\x00-\x1f])+)(?=[\\/"\x00-\x1f]|$)', re.I
)
PUBLIC = {b"public", b"default", b"default user", b"all users", b"%username%"}
NESTED = Path("p4-r1-observations/p4-r1-lipsync-map-selector.json")
_OBSERVATIONS = {
    "p4-r1-atlas-observation.json", "p4-r1-lipsync-observation.json",
    "p4-r1-material-sweep.json", "p4-r1-proxy-gates.json", NESTED.name,
}
_RELEASE_DOCS = _OBSERVATIONS | {
    "owner-close-2026-12-23.json", "p4-r1-boundaries.json", "p4-r2-boundaries.json",
    "p8-observation.json", "p8-exit.json",
}
_SAVE = re.compile(r"\b(?:manual|quick|auto)save[-_ ]?\d+(?:\s*\([^)]*\))?", re.I)


def redact(data):
    """Replace just the local user-dependent prefix. Never rewrite depot keys."""
    if b":\\" not in data and b":/" not in data:
        return data
    return PROFILE.sub(lambda m: m[0] if m["name"].lower() in PUBLIC else b"%USERPROFILE%", data)


def _isolation(record):
    # Keep the recorded comparison result, including any changes during play.
    for key in ("savesBefore", "savesAfter"):
        record.pop(key, None)
    if "savesNote" in record:
        record["savesNote"] = "Gameplay writes were recorded. Backup details were withheld."
    for event in record.get("events", []):
        tag = event.get("event")
        if tag == "saves-snapshot-before":
            event["detail"] = "Save metadata was recorded before launch."
        elif tag == "saves-snapshot-after":
            event["detail"] = "Save metadata was compared after the session."
        elif tag == "save-loaded":
            event["detail"] = "A local save was loaded."
        elif tag == "verdict-received":
            event["detail"] = "The visual verdict was recorded."
        elif tag == "trigger-ignored":
            event["detail"] = "The probe ignored an input outside the expected trigger sequence."


def _observation(name, doc):
    _isolation(doc)
    if "ownerNote" in doc:
        del doc["ownerNote"]
        doc["visualSummary"] = "See the recorded visual verdict and technical findings."
    if "save" in doc.get("subject", {}):
        doc["subject"]["save"] = "Local save"
    # Some reports paraphrased most of the verdict but kept short direct
    # quotations. Retain the rest of the probe's measurements and scope.
    if "lipsync" in name:
        if "outcomeBasis" in doc:
            doc["outcomeBasis"] = re.sub(
                r"^Owner visual verdict \([^)]*\)", "Visual confirmation of facial animation for both subjects",
                doc["outcomeBasis"])
        if "reason" in doc:
            doc["reason"] = re.sub(
                r"The absent legacy request twin loaded and .*? \(owner verdict, labelled observed\)",
                "The legacy request twin loaded and the visual check confirmed facial motion during dialogue",
                doc["reason"])
    if name == "p4-r1-proxy-gates.json":
        if "clarification" in doc:
            doc["clarification"] = re.sub(
                r"^Owner tested multiple city .*?\. ", "The tested city gates blocked both movement and shots. ",
                doc["clarification"])
        if "reason" in doc:
            doc["reason"] = re.sub(
                r"and walked into them - .*?\. ", "and confirmed that collision blocked both shots and movement. ",
                doc["reason"])


def public_redact(name: str, data: bytes) -> bytes:
    """Prepare one public JSON receipt without changing the original or unrelated projections."""
    data = redact(data)
    if name not in _RELEASE_DOCS:
        return data
    doc = json.loads(data)
    if not isinstance(doc, dict):
        raise ValueError("Invalid publication document")
    original = json.dumps(doc, ensure_ascii=False, indent=2)
    if name in _OBSERVATIONS:
        _observation(name, doc)
    elif name == "owner-close-2026-12-23.json":
        if "verbatimOrder" in doc:
            del doc["verbatimOrder"]
            doc["decision"] = "The owner requested closure. This decision adds no new observational evidence."
    elif name == "p4-r1-boundaries.json":
        for experiment in doc.get("experiments", []):
            amendment = experiment.get("amendment") or {}
            if "reach" in amendment:
                amendment["reach"] = _SAVE.sub("a local save", amendment["reach"])
            report = experiment.get("postObservation") or {}
            if "gate_decorative" in report.get("note", ""):
                report["note"] = re.sub(r"\): .*?\. ", "): shots and movement were blocked. ",
                                        report["note"], count=1)
    elif name == "p4-r2-boundaries.json":
        for entry in doc.get("shared", {}).get("declaredEnvironment", []):
            if "restore" in entry:
                entry["restore"] = re.sub(r"(?i)\b[a-z]:[/\\][^;\n]*backup[^;\n]*",
                                          "the recorded backup location", entry["restore"])
    elif name == "p8-observation.json":
        _isolation(doc)
    elif name == "p8-exit.json":
        for check in doc.get("checks", []):
            witness = check.get("witness")
            if isinstance(witness, dict):
                _isolation(witness)
    updated = json.dumps(doc, ensure_ascii=False, indent=2)
    if updated == original:
        return data
    return (updated + "\n").encode("utf-8")


def documents(planning):
    from tools.pack_database import check_path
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


def planned_changes(paths, *, public=False):
    changes = {}
    for path in paths:
        data = path.read_bytes()
        result = public_redact(path.name, data) if public else redact(data)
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
    from tools.pack_database import check_path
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


def sanitize(planning, *, apply=False, public=False):
    from tools.pack_database import safe_base
    planning = safe_base(planning)
    paths = documents(planning)
    changes = planned_changes(paths, public=public)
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
    parser.add_argument("--public", action="store_true",
                        help="Also remove owner remarks and save details from known study records. "
                             "Use on an export copy and review new records separately.")
    parser.add_argument("--apply", action="store_true", help="Apply changes after previewing them")
    args = parser.parse_args()
    try:
        print(json.dumps(sanitize(args.planning, apply=args.apply, public=args.public), indent=2))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Sanitization failed ({type(exc).__name__}). Check the input tree and file access.\n")


if __name__ == "__main__":
    main()
