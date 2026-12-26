# EDGEdb · What changed from 2.5 to 2.51?

Compare the two builds (`artifacts/Gameplay.html#view=investigate&area=10`) · Gameplay changes (`planning/p4-versions.json`) · Archive changes (`planning/p4-depots.json`) · [Script comparison](P4_SCRIPT_DIFF.md)

## A guard's equipment

The ID `200988405036` appears in `Character.mq062_ncpd_guard_mb_defender.archetypeData` in 2.5. In 2.51 that same ID occurs in `primaryEquipment`. Its definition changed from `ArchetypeData` to `NPCEquipmentGroup`. Selecting a record by ID without checking its build and class could direct an edit to a different part of the character.

The Cool perk, Sihil sword ability, Double Trouble status effect and a progression build also reuse inline IDs. Across all 16 class changes the most important question for an editor is whether the field that used to point to an ID still has the same meaning. The version reader shows both targets and their original byte positions. It also follows an otherwise unchanged loot table through several references to a changed class.

## Census

Each edition compares the complete 2.5 cache against the corresponding 2.51 cache. The base and expansion-inclusive columns overlap.

| Measurement | Base | With Phantom Liberty |
|---|---:|---:|
| Distinct record IDs across builds | 196,570 | 213,733 |
| Added definitions | 147 | 147 |
| Removed definitions | 2 | 2 |
| Retained ID with a different class | 16 | 16 |
| Same class with changed fields | 391 | 394 |
| All direct record changes | 556 | 559 |
| Unchanged records with a path to a direct change | 16,829 | 21,301 |
| Of these, records with a path to a changed class | 167 | 167 |
| Added flat keys | 1,887 | 1,887 |
| Removed flat keys | 80 | 80 |
| Retained keys with different values | 206 | 209 |
| Changed query lists out of 459 | 0 | 0 |
| Added tags | 1 | 1 |
| Referenced resource IDs with changed archive evidence | 20 | 24 |

The two removed definitions are constant stat modifiers under `BaseStatusEffect.DoubleTroubleLogic`. Their absence alone does not establish that the parent effect was removed. `BaseStats.BonusRicochetDamage.flags` now contains `EquipOnPlayer`. This fact supplies no missing visual resource.

## How the comparison works

- Inspect every record ID and class hash and every flat key and pool index against each original cache file. Pair ordered directories by the exact ID. Compare decoded types and values with array order intact. A moved offset or equal value under a new pool index is ignored. Candidate and unassigned fields retain their evidence labels. A changed attribution alone is kept separate from a changed value.
- Compare each record's directly associated fields and class. Candidate fields can contribute to the direct comparison. A changed loose field has no invented parent. Query members and tag values are separate comparisons.
- Traverse the incoming schema links independently in each build, starting with all changed definitions and then with class changes alone. Count distinct root IDs across the two traversals. A cycle cannot visit the same node twice per traversal. Each result preserves a shortest witness to one change, with field and array index. The route verifier checks all stored edges and the decrease in distance to the destination. References can represent checks or exclusions. Indirect reachability alone does not predict an effect in play.
- Compare every physical archive provider in each stock catalog using archive name, stored payload digest and raw size. Keep duplicate copies. Ignore ordinal-only changes. Across 553,643 depot IDs in the union, 528,718 have the same provider evidence, 24,620 shared IDs differ, 173 appear only in 2.51 and 132 only in 2.5. The full archive JSON (`planning/p4-depots.json`) includes every difference and its typed gameplay use counts. The combined reader embeds the gameplay subset. An archive digest is the evidence already recorded in the index. This pass does not resimulate the engine's load order.
- [Script comparison](P4_SCRIPT_DIFF.md) pairs exact function signatures and normalizes instructions. [Script paths](P4_EXECUTION.md) show alternative callers, named operations and native boundaries. The 2.51 helper `TryConsumeNeedFirstEquipDualWield` connects equipment code to the fact identified in the [purchase comparison](P4_PERK.md). Whether the helper runs depends on the guard conditions and evaluation order.

## Player state execution

Open the state investigation (`artifacts/Gameplay.html#view=investigate&area=11`) · State evidence (`planning/p4-states.json`) · [Original graphs](P4_OWNERSHIP.md)

The 33 listed machines in each cache have 394 state entries, 1,553 transition tokens and 1,959 lifecycle flags. Of 1,248 enabled flags, 1,233 match at least one method, including 298 with matches on base classes only. Fifteen enabled flags have no matching method in the inspected hierarchy. Exact method signatures on a more derived class mark 254 parameter read occurrences on base methods as potentially overridden. An explicit call to a base method remains possible.

Of 148 explicit condition names, 139 have matching methods. For 331 equals tokens the reader separately tests the inferred name `To` plus the destination. 323 have matching candidates. The shorthand is provisional. NoAmmoDecisions has a ToReload method. HeavyWeapon still omits reload from its list.

None of the twelve unmatched state entries has an incoming transition through the listed names and aliases of its own machine. For each entry the scan also tests all 467 observed player state field suffixes against the full key directory. No key matched. Three names have longer alternatives in the same package. They are retained separately. A native or external transition remains possible.

For 221 entries, an enabled lifecycle hook has a direct-call route within the StateFunctor hierarchy to a targeted animation API. A label shared with a clip name is not enough to identify a clip. In `SlideEvents.OnEnter` the bytecode contains an explicit branch over a single `PushAnimationEvent` call. The `slide` and `slideAfterFall` records point to the same class and supply opposite `pushAnimEventOnEnter` values. The stored values would pass and skip that isolated call respectively if this code runs. The script reading a flag, an event reaching the animation graph and a clip playing are separate questions.

## Reproduce a lookup

```powershell
python.exe -m edgedb gameplay stock251 changes --kind "class changed"
python.exe -m edgedb gameplay stock251 change --key Character.mq062_ncpd_guard_mb_defender
python.exe -m edgedb gameplay stock251 differences --q BonusRicochetDamage
python.exe -m edgedb gameplay stock251 depots --q player
python.exe -m edgedb gameplay stock251 lifecycle --key playerStateMachineLocomotion.slide
python.exe -m edgedb gameplay stock251 execution --key 57640
python.exe -m edgedb gameplay stock251 fallbacks --q Chimera
python.exe -m edgedb gameplay stock251 fallback --key depot:6978246230271148369
python.exe -m edgedb gameplay stock251 exception --kind pilot --key depot:628304274119368619
```

The paired queries always run from 2.5 to 2.51. Choose `--edition base` to compare the two base caches. `changes` accepts `added`, `removed`, `fields changed`, `class changed`, `indirect`, `class path`, `unchanged` or `all`. The default is direct changes. `differences` supports `flat`, `query`, `tag` and `resource` groups. `exception` uses `world`, `pilot` or `material`. For newly supported conditions use the existing `condition` operation and the [decision inputs](P4_DECISIONS.md).
