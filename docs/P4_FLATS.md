# EDGEdb · Unassigned flat fields — characterization pilot

Pilot report (`planning/p4-flat-pilot.json`) · Field audit (`planning/p4-fields.json`) · Full audit index (`.local/structures/p4-fields.sqlite`) · Sparse proposals (`planning/p4-sparse.json`)

This study characterizes the 81,608 unassigned TweakDB flat fields of the stock 2.51
expansion cache (all four stock caches are covered). It changes no classification and
rewrites no provider. Its purpose is to put a later decision about this queue on
measured ground.

## What "unassigned" means

Every flat in a TweakDB cache is either a member of a record's field list or sits in
the value pools with no owning record. The field audit (`planning/p4-fields.json`) binds each flat
against the record directory, three WolvenKit name tables and compiled-script
literals. Flats that end up with no owner and only a dictionary spelling (or none)
are the unassigned population. They are orphans **by construction**: `0` of the 81,608
appear in any record membership and `0` in any marker across the cache.

## Population (stock 2.51 EP1)

| Measure | Count |
|---|---:|
| Flats examined in the cache | 3,436,440 |
| Unassigned (loose) flats | 81,608 (2.37%) |
| Named by the flat dictionary | 81,594 (99.983%) |
| Unlabelled | 14 |
| Distinct spellings among the named | 81,594 (no collisions) |
| Distinct value types | 21 of 22 |

The value-type mix is led by `Bool` (17,878), `TweakDBID` (16,661), `CName`
(10,822), `Float` (10,735) and `array:TweakDBID` (8,761).

## Who the spellings name

| Ownership of the 81,594 spellings | Count |
|---|---:|
| Prefix matches an existing record in the same cache | 4,789 (2,532 distinct prefixes) |
| Prefix matches no record | 76,805 (2,622 distinct prefixes) |

Record-prefix families are led by `Items` (2,589), `Attacks` (445), `Character`
(440) and `scanning` (429). No-record families are led by `Character` (53,864 —
70.1% of the whole queue), `RTDB` (7,442) and the `playerStateMachine*` cluster
(locomotion, melee, input context, look-at presets and their variants).

## The 14 unlabelled

All 14 values are now known exactly: two `TweakDBID` flats hold `"0"` (null
handles, sharing one pool slot) and twelve `Bool` flats hold 11 × `false` and
1 × `true`. No sparse proposal from the sparse study (`planning/p4-sparse.json`) attaches to any
of them. Thirteen are byte-identical across all four caches; the fourteenth —
`164490893497`, a null `TweakDBID` — was added in the 2.51 build.

## Cross-cache stability

| Transition | Shared | Added | Dropped |
|---|---:|---:|---:|
| stock 2.5 base → EP1 | 81,010 | 597 | 54,533 |
| stock 2.51 base → EP1 | 81,011 | 597 | 54,533 |

The EP1-only additions (597 per build: 389 no-record, 208 record-prefix) are
2.51/EP1 content; the 54,533 dropped keys are base-cache loose flats the expansion
caches do not carry. The 2.5 → 2.51 build delta adds exactly one key (the null
`TweakDBID` above).

## What could still reach them

* **Scripted hash lookups.** 393 of the 81,608 keys also occur as tweak literals in
  the compiled scripts (304 no-record, 89 record-prefix). A script can resolve a flat
  by computed ID with no record wiring, so these are the only stored live-by-hash
  candidates. The samples (`player.hitVFX.delay`, `weapons.position.posX`,
  `scanning.pulse.duration`) read like flat lookup bags for generic systems.
* **Values that point somewhere.** 15,079 loose flats hold non-empty `TweakDBID`s
  targeting 2,404 distinct existing records, and 584 hold non-empty
  `raRef:CResource` depot targets. These are the orphans' own values, not inbound
  references; nothing consumes them from the caches alone.

## Decision this feeds

The queue is a stable, almost fully named, unreferenced-by-records population whose
only stored route to execution is the 393 scripted hash lookups. Any next step
(explaining the 4,789 record-prefix rows as detached fields, resolving the 14
unlabelled values, or closing the queue as documented dead weight) can now be sized
against these numbers. This pilot establishes no runtime observation: whether a
script actually queries one of the 393 flats at run time remains unverified.

## Method and verification

`tools/p4_flat_pilot.py` reads the field audit (`.local/structures/p4-fields.sqlite`)
(sha pinned in the report), the record directory and the selection pools, and writes
planning/p4-flat-pilot.json. The report pins the
audit generation and catalog snapshots from the audit itself and refuses mixed
scans. [tests/test_p4_flat_pilot.py](../tests/test_p4_flat_pilot.py) pins every
headline number above. Spellings come from the dictionary study; this pilot adds no
new spellings and proposes no names.
