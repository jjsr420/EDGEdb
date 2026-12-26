# EDGEdb · A missing record can still have stored fields

[Fresh 2.51 field and typed lookup trace](RE_RECORD_LOOKUP.md) · Explore the 24 shared IDs (`artifacts/FreshInstall.html#view=records`)

Compare the fence values (`artifacts/Gameplay.html#catalog=stock251&edition=ep1&view=exit&panel=1`) · Browse all 24 IDs (`artifacts/Repairs.html#study=fences`) · Read the underlying fields (`planning/trace-records.json`)

## What the warning means

The 2.5 and 2.51 base and expansion-inclusive gameplay caches share 24 requested IDs with **no matching record row**. All 24 have stored flat fields under the requested name prefix. In TweakDB the record table describes individual records, while the flat table stores values under field keys. Finding the second is useful even when the first lookup fails. This is an offline inventory result. It does not diagnose a compiler failure.

In each build all 960 `RTDB.*` labels in the pinned WolvenKit record dictionary match the names of compiled `*_Record` classes after removing the prefix and suffix. Recomputing the numeric IDs against each game cache finds 20 corresponding inline record rows and 940 without a row. Five of the 24 shared gaps occur in this class-name group. The other 19 use different prefixes. This comparison separates the external spelling evidence from the numeric keys and data in the game.

## RTDB.SquadFenceBase

ID `82487012538` has two Float values in every cache. The table below reproduces the values from the recorded byte offsets. Both alternatives differ on both typed fields. Ranking by the number of equal fields produces a tie.

| Name | paddingInnerFence | paddingOuterFence | Record row |
|---|---:|---:|---|
| RTDB.SquadFenceBase | 0.0 | 0.0 | Absent |
| Squads.DefensiveFence | 1.0 | 1.0 | Present |
| Squads.OffensiveFence | 3.0 | 3.0 | Present |

There are four references apiece from `Squads.DefaultSquad`, `Squads.Squad_Player` and the field group `RTDB.SquadBase`. They are left and right, offensive and defensive. That accounts for the 12 uses shown in the reader. The first two are listed squads. The other four are fields on a class-name prefix. The remaining 13 base or 23 expansion-inclusive squads contribute 52 or 92 other references.

All nine fields in `Squads.DefaultSquad` share value pool entries with `RTDB.SquadBase`. The player squad differs only in `scriptHandler`. The compiled declarations specify four fence getters with handle variants, two Float getters and a record lookup. A default value group is a plausible explanation. The data does not establish the expansion of the acronym, an authored parent, native fallback behavior or whether the game needs to generate anything. Substituting either listed fence would change both values.

!EDGE view of the fence padding comparison (`artifacts/squad-fence.png`)

## Replay

`tools/trace_records.py` checks class labels, numeric record and member keys, callers, peer ties and the selected caches. The receipt stores each padding value with its flat position and value offset, the squad comparisons, class declarations, snapshot and cache digest. The reference counts are per cache. The expansion cache includes base content.

```powershell
python.exe tools/trace_records.py --check
python.exe -m edgedb repairs stock251 study --kind fences
```

The [fresh installation comparison](COMPARE_GAME_SOURCE.md) can establish whether a separate source has matching file bytes. It cannot determine the native lookup result.
