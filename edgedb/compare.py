"""Compare two pinned stock catalogs without opening the game archives."""

from contextlib import closing
from itertools import groupby
import json
from operator import itemgetter
from pathlib import Path
from typing import Any

from .storage import SCHEMA, open_readonly


_EXAMPLES = 5


def _metadata(db):
    row = db.execute("SELECT v FROM meta WHERE k='info'").fetchone()
    info = json.loads(row[0]) if row else {}
    if info.get("schema") != SCHEMA or info.get("kind") != "stock":
        raise ValueError("Comparison requires two published stock catalogs")
    return {k: info[k] for k in ("id", "snapshot", "build", "parser", "rows", "distinct")}


def _groups(db, sources):
    # Each cursor follows providers_key. Keep only one ID's rows from each
    # snapshot. sid and ordinal are local to a build and cannot identify a source.
    names = {row["id"]: name for name, row in sources.items()}
    rows = db.execute("SELECT k, sid, digest FROM providers ORDER BY k")
    for key, group in groupby(rows, key=itemgetter(0)):
        archives, digests = [], []
        for _, sid, digest in group:
            archives.append(names[sid])
            digests.append(digest)
        # Lists retain repeated rows even when the same digest occurs twice.
        archives.sort()
        digests.sort()
        yield key, archives, digests


def compare(left: Path, right: Path) -> dict:
    """Return global ID and per-archive differences, with bounded examples.

    Index and ID-set change counts apply to paired sources. Added and removed
    sources are listed separately, including empty archives.
    """
    with closing(open_readonly(left)) as a, closing(open_readonly(right)) as b:
        left_info, right_info = _metadata(a), _metadata(b)
        old = {r["name"]: r for r in a.execute("SELECT id,name,idx FROM sources")}
        new = {r["name"]: r for r in b.execute("SELECT id,name,idx FROM sources")}
        paired = old.keys() & new.keys()
        changes: dict[str, dict[str, Any]] = {}
        for name in sorted(old.keys() | new.keys()):
            status = "paired" if name in paired else "added" if name in new else "removed"
            changes[name] = {
                "status": status,
                "indexChanged": old[name]["idx"] != new[name]["idx"] if name in paired else None,
                "leftOnly": 0, "rightOnly": 0,
            }

        examples: dict[str, list[str]] = {label: [] for label in ("leftOnly", "rightOnly", "changedProviders", "changedDigests")}
        counts = dict.fromkeys(examples, 0)

        def note(label, key):
            counts[label] += 1
            if len(examples[label]) < _EXAMPLES:
                examples[label].append(key)

        left_groups, right_groups = _groups(a, old), _groups(b, new)
        x, y = next(left_groups, None), next(right_groups, None)
        common = 0
        while x or y:
            if x is not None and (y is None or x[0] < y[0]):
                note("leftOnly", x[0])
                for name in set(x[1]):
                    changes[name]["leftOnly"] += 1
                x = next(left_groups, None)
            elif y is not None and (x is None or y[0] < x[0]):
                note("rightOnly", y[0])
                for name in set(y[1]):
                    changes[name]["rightOnly"] += 1
                y = next(right_groups, None)
            else:
                # Both cursors are present here: a missing left went to the first
                # branch and a missing right to the second.
                assert x is not None and y is not None
                common += 1
                if x[1] != y[1]:
                    note("changedProviders", x[0])
                    # Multiplicity affects providers but not per-archive ID sets.
                    before, after = set(x[1]), set(y[1])
                    for name in before - after:
                        changes[name]["leftOnly"] += 1
                    for name in after - before:
                        changes[name]["rightOnly"] += 1
                if x[2] != y[2]:
                    note("changedDigests", x[0])
                x, y = next(left_groups, None), next(right_groups, None)

        for info, side in ((left_info, "leftOnly"), (right_info, "rightOnly")):
            if info["distinct"] != common + counts[side]:
                raise ValueError("Catalog distinct ID count mismatch")

        affected = {k: v for k, v in changes.items() if v["leftOnly"] or v["rightOnly"]}
        return {
            "left": left_info, "right": right_info, "common": common, **counts,
            "changedIndexes": sum(changes[k]["indexChanged"] for k in paired),
            "changedPathIdSets": len(affected.keys() & paired),
            "addedSources": sorted(new.keys() - old.keys()),
            "removedSources": sorted(old.keys() - new.keys()),
            "archiveChanges": {
                k: v for k, v in changes.items()
                if k not in paired or v["indexChanged"] or k in affected
            },
            "examples": examples,
            "scope": (
                "Raw indexes and distinct path ID sets compare paired archives by name. "
                "Provider counts per source and stored digest multisets compare common IDs only. "
                "A digest difference does not establish a payload change. "
                "Payloads and load order were not inspected."
            ),
        }
