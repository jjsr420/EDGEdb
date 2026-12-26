# Priority-triage records — Regina cyberpsycho rewards & the TEST harness (offline)

- Version `p4-triage-findings-1`, build `3.0.5832351`, snapshot `207aaafddfd6...`; `runtimeClaimsMade = false`.
- Static data and code inspection only. Referencing flats, indices and offsets are pinned per cache edition in planning/fresh-records.json; typed classes, getters, code uses and the record-lookup miss semantics are pinned in planning/re-record-lookup.json. No game execution and no proof that any branch runs.

## Group 1 — Items.CapacityBooster*_Regina (9 records)

The live reward loot tables of Regina's cyberpsycho quests reference these items:
`LootTables.cyberpsychos_reward_inline7..14.itemID` (defined LootItem records) point at the
Uncommon..LegendaryPlus tiers, and the nine tiers chain via `nextUpgradeItem` among themselves.
The defined non-Regina boosters exist only in the EP1 caches:

- `Items.CapacityBoosterEpic` (Item)
- `Items.CapacityBoosterEpicPlus` (Item)
- `Items.CapacityBoosterLegendary` (Item)
- `Items.CapacityBoosterLegendaryPlus` (Item)
- `Items.CapacityBoosterLegendaryPlusPlus` (Item)
- `Items.CapacityBoosterRare` (Item)
- `Items.CapacityBoosterRarePlus` (Item)
- `Items.CapacityBoosterUncommon` (Item)
- `Items.CapacityBoosterUncommonPlus` (Item)
- Every absent `_Regina` item's two inline records (GameplayLogicPackage + UIData) ARE defined: 18 total, e.g. `Items.CapacityBoosterEpicPlus_Regina_inline0`, `Items.CapacityBoosterEpicPlus_Regina_inline1`, `Items.CapacityBoosterEpic_Regina_inline0`, `Items.CapacityBoosterEpic_Regina_inline1`, …

## Group 2 — TEST.* dev cyberdecks (5 records)

The internal build/test harness references them from defined, named records: `ProgressionBuilds.GymSmoketestMaxedBuild_inline0.cyberware`, `BuildSets.mech_AdvancedNetrunner_inline0.cyberware`, `BuildSets.q003_royce_AdvancedNetrunner_inline0.cyberware`, `BuildSets.q110_sasquatch_AdvancedNetrunner_inline0.cyberware`, and the `.blueprint` flats of seven TEST cyberdeck records — all targeting the absent shared `TEST.FunctionalTestCyberdeckBlueprint` (the anchor `TEST.FunctionalTestCyberdeck` itself is a defined Item).

## Per-record findings

| ID | Name | Candidate / getter | Code uses | Fields | Referencing records (all defined) |
| --- | --- | --- | ---: | ---: | --- |
| `154760143524` | `Items.CapacityBoosterUncommon_Regina` | Item / `GetItemRecord` | 1 | 92 | LootTables.cyberpsychos_reward_inline7 |
| `174814986488` | `Items.CapacityBoosterUncommonPlus_Regina` | Item / `GetItemRecord` | 2 | 92 | Items.CapacityBoosterUncommon_Regina, LootTables.cyberpsychos_reward_inline8 |
| `138324836173` | `Items.CapacityBoosterRare_Regina` | Item / `GetItemRecord` | 2 | 92 | Items.CapacityBoosterUncommonPlus_Regina, LootTables.cyberpsychos_reward_inline9 |
| `157105246022` | `Items.CapacityBoosterRarePlus_Regina` | Item / `GetItemRecord` | 2 | 92 | Items.CapacityBoosterRare_Regina, LootTables.cyberpsychos_reward_inline10 |
| `139915071992` | `Items.CapacityBoosterEpic_Regina` | Item / `GetItemRecord` | 2 | 92 | Items.CapacityBoosterRarePlus_Regina, LootTables.cyberpsychos_reward_inline11 |
| `154822131344` | `Items.CapacityBoosterEpicPlus_Regina` | Item / `GetItemRecord` | 2 | 92 | Items.CapacityBoosterEpic_Regina, LootTables.cyberpsychos_reward_inline12 |
| `163087693037` | `Items.CapacityBoosterLegendary_Regina` | Item / `GetItemRecord` | 2 | 92 | Items.CapacityBoosterEpicPlus_Regina, LootTables.cyberpsychos_reward_inline13 |
| `178963076412` | `Items.CapacityBoosterLegendaryPlus_Regina` | Item / `GetItemRecord` | 2 | 92 | Items.CapacityBoosterLegendary_Regina, LootTables.cyberpsychos_reward_inline14 |
| `196544717080` | `Items.CapacityBoosterLegendaryPlusPlus_Regina` | Item / `GetItemRecord` | 1 | 92 | Items.CapacityBoosterLegendaryPlus_Regina |
| `112433300465` | `TEST.GymSmoketestCyberdeck` | Item / `GetItemRecord` | 1 | 91 | ProgressionBuilds.GymSmoketestMaxedBuild_inline0 |
| `127850857991` | `TEST.mech_netrunner_cyberdeck` | Item / `GetItemRecord` | 1 | 91 | BuildSets.mech_AdvancedNetrunner_inline0 |
| `150882984867` | `TEST.q003_royce_netrunner_cyberdeck` | Item / `GetItemRecord` | 1 | 90 | BuildSets.q003_royce_AdvancedNetrunner_inline0 |
| `170026231318` | `TEST.q110_sasquatch_netrunner_cyberdeck` | Item / `GetItemRecord` | 1 | 91 | BuildSets.q110_sasquatch_AdvancedNetrunner_inline0 |
| `162028654996` | `TEST.FunctionalTestCyberdeckBlueprint` | ItemBlueprint / `GetItemBlueprintRecord` | 7 | 1 | TEST.FunctionalTestCyberdeck, TEST.GymSmoketestCyberdeck, TEST.mech_netrunner_cyberdeck, TEST.q003_royce_netrunner_cyberdeck, TEST.q110_sasquatch_netrunner_cyberdeck, TEST.q112_oda_netrunner_cyberdeck, TEST.q113_smasher_netrunner_cyberdeck |

## Runtime resolution (static, from the executable study)

- Typed record lookup at `0x157f2f0`, miss path `0x157f376`.
- The typed lookup returns an empty handle on a missing entry or incompatible class. This differs from looking up a field by its own key.

## Verdict

All 14 records are absent from all four caches while fully-defined, fully-named live records reference them. Every reference resolves through typed Item/ItemBlueprint getters whose miss path provably returns an empty handle, so the stock dependency is inert by construction (handled lookup failure), not a crash risk. The reward-table entries and harness build entries are retained stock data; nothing is invented to fill the missing definitions.

Classification impact: the 14 `tdb:` review entries move from `priority` to a handled lookup failure (`handled` flag, review explained). The reference chains stay visible as retained stock data; no runtime behavior is claimed and nothing is invented to fill the missing definitions.
