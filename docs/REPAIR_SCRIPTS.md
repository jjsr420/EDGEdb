# EDGEdb · Script evidence from stock templates

Report and six controls (`planning/repair-scripts.json`) · Queryable ledger (`.local/structures/repair-scripts.sqlite`) · [Original receiver inventory](P4_RECEIVERS.md)

## One instruction, four different choices

In 2.51, `Device.OnSpiderbotOrderCompletedEvent` calls `GetDevicePS` at **11008832**. The original list contains 124 alternatives. The stored classes of a door, bunker door, camera and turret each select their own nearest method under ordinary dispatch. The report preserves a concrete archive, ordinal, entity template, object, offset and declaration for each example. The game could instantiate a different receiver. The original alternatives stay intact.

The study starts with all **2,160** formerly open call sites in each build. A witness is one stored class and compatible path. Multiple templates containing the same class can share a witness. A matching class cannot establish the active instance, trigger conditions or execution.

| Evidence per build | Sites |
|---|---:|
| Same object class on an entity, component or linked persistent state | 647 |
| Nested return constrained by a stored class | 24 |
| Component owner hypothesis only | 51 |
| Any conditional template path | 722 |
| Multiple targets across templates | 705 |
| One target across observed examples | 17 |
| No narrower example | 1,438 |

The importer reads 22,309 physical entity-template package occurrences in 2.5 and 22,318 in 2.51. Identical content can be shared. It requires a verified entity root, matching component IDs or a direct `persistentState` handle from an accepted object. For example, `double_door_cerberus.ent` stores a `BunkerDoorControllerPS` object through a handle. The class must match the script name exactly and admit the enclosing method under ordinary dispatch. The component-owner hypothesis additionally assumes that a call to `GetOwner` returns the package host. Engine ownership and dynamic replacement remain unverified.

## Constructed names

All 525 formerly open name-building sites were inspected per build. Twenty have 134 literal input paths. Of those paths, 106 match stock keys or names. The query distinguishes 40 paths using caller evidence from 94 that rely on an earlier operand with possible intervening uses. A same-invocation substitution keeps parameters together. It stops at repeated call sites or five callers. At 2.51 byte 18497851 a ventilation helper receives `BaseStatusEffect.Bleeding`. Both editions store that exact record.

Another 12 sites have 104 spelling leads from a fixed prefix and suffix surrounding one unknown. For instance, 65 stored vehicle offers fit the same World Map name pattern. No caller thereby selects an offer. The remaining 493 operations have neither kind of evidence. They include 65 MonoDisc expressions with a mutable path. The search did not find matching stored names for those expressions in the tested name sources. A missing label cannot establish the absence of an underlying key.

## Hidden fields and conflicting labels

| Per edition, either build | Base | EP1 |
|---|---:|---:|
| Conflicting flat names retained | 2,090 | 2,091 |
| Proposed class has a compatible compiled getter | 1,948 | 1,949 |
| Alternate suffix observed only in other value pools | 1,180 | 1,181 |

The reader follows declared superclass links. It tests the exact capitalized suffix against a getter without arguments or a single output-array parameter. A weak or strong record reference corresponds to a TweakDBID. A compatible shape supports a proposed name. It cannot demonstrate how the native getter is implemented.

For the 13 unlabelled keys in 2.5 and 14 in 2.51, each has one proposal with both a compatible getter and an observed matching field type. Four keys also have competing labels. Key `231873663451` stores true. The `Character_Record.ExcludedFromSurroundingNPCs` getter returns Bool. The competing `GyroData` name lacks corresponding getter support. Both are retained. Missing owners stay absent.

## Query and verify

```python
from edgedb.repair_scripts import search, detail

paths = detail("stock251", 11008832, limit=10)
offers = search("stock251", "Vehicle.", kind="matches", limit=10)
drone = search("stock251", "231873663451", kind="fields", edition="ep1")
```

Select `calls`, `paths`, `names`, `matches`, `fields` or `conflicts`. Page using `total`, `limit` and `offset`. The detail key is a script byte offset for calls and names, or a cache directory byte offset for fields and conflicts. The `example` package is a deterministic witness. Use the physical and instance tables for additional occurrences.

Run `python.exe tools/repair_scripts.py` to rebuild the isolated index. Run `python.exe tools/repair_scripts.py --check` to check source pins, coverage, path membership, declaration targets, name operands, spelling consistency, field positions and report equality. Synthetic controls use `python.exe -m unittest discover -s tests -p test_repair_scripts.py`.
