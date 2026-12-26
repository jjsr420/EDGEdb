# EDGEdb · Perk purchase packages

Machine-readable trace (`planning/p4-perk.json`) · Offline stock data · Phase 4

## What changed

Every named `NewPerkLevelData` record was checked using its proposed field key. A missing directory key and a present zero ID are different results.

| Build | Cache | Levels | Matching onBuyDataPackage keys | Zero | Nonzero | Matching unassigned RTDB keys |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2.5 | Base | 236 | 0 | 0 | 0 | 5 |
| 2.5 | EP1 | 236 | 0 | 0 | 0 | 5 |
| 2.51 | Base | 236 | 236 | 235 | 1 | 6 |
| 2.51 | EP1 | 236 | 236 | 235 | 1 | 6 |

In 2.51, `NewPerks.Cool_Central_Milestone_2_inline0` has the only nonzero purchase ID. Key `251922035382` stores `177650627956` at byte 20086191 in base and 22905796 in EP1. That ID points to `_inline2`. Its first effector `_inline3` names `SetFactEffector`, references `Prereqs.AlwaysTruePrereq` and has candidate fields `fact = NeedFirstEquipDualWield` and `value = 1`. The class initializer uses the literals `.fact` and `.value`. Its `ActionOn` body accesses `m_fact` and `m_value` in the call to `SetFact` at byte 14930463.

The same two inline IDs in 2.5 belong to the regular package and its status effector. The 2.51 regular package instead uses `_inline4` and `_inline5`. Both regular paths reference `BaseStatusEffect.DoubleTroubleLogic` and `Prereqs.CoolDualWieldGunsHeldPrereq`, with count 1 and `removeWithEffector` set. Always interpret inline IDs within their own build.

## Who reads the purchase package

Both editions share their respective build's stock script cache. Byte positions below use 2.51 `final.redscripts`.

- `PlayerDevelopmentData.GetNewPerkOnBuyGLPackageTDBID` obtains a perk record, checks the level count and accesses a level. It directly calls `NewPerkLevelData_Record.OnBuyDataPackage` at 13348471, followed by `GetID` at 13348493. The helper and getter are absent in 2.5.
- `BuyNewPerk` at 13673649 passes true to `ActivateNewPerk`. `OnRestored` at 13344795 passes false. The branch at 13348139 tests `isJustBought`. False jumps to 13348210, skipping the purchase helper at 13348153 and `ApplyPackage` at 13348183. The regular package sequence follows.
- `HandleRemovingPerkLevel` calls `DeactivateNewPerk` at 13675976. The purchase helper at 13670671 precedes `RemovePackage` at 13670701. Regular package removal follows at 13670759. These calls alone do not establish whether removing a package reverses a fact change.

## The missing Tech level

In all four caches, `NewPerks.Tech_Central_Perk_3_3.levels[0]` stores `91068214685`. No record owns that ID. It matches the proposed spelling `RTDB.NewPerkLevelData`. Extending that spelling with the level fields yields five unassigned matches in 2.5 and six in 2.51. The added `.onBuyDataPackage` key `164490893497` stores zero. This pattern is consistent with default data. The proposed prefix, field ownership and meaning of the missing target remain unconfirmed. Neither this probe nor its report creates a record, promotes labels or verifies runtime effects.

## Reproduce

From EDGEdb run `python.exe tools/p4_perk.py` to generate the report. Run `python.exe tools/p4_perk.py --check` to recompute and compare without writing. Both modes read the existing indexes, verify pinned stock cache hashes and inspect direct bytecode operands and field positions. Catalog-level `methods` retains direct call sites, callers and the activation guard. Edition-level `regular`, `purchase`, `purchaseKey` and `tech` retain directory and value evidence.
