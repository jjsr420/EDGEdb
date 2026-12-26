# EDGEdb · The 19 unlisted item, test and character targets

Evidence and field offsets (`planning/re-orphan-groups.json`) · Fresh cache comparison (`planning/fresh-records.json`) · [Class prefixes](RE_CLASS_FIELDS.md) · [Rebuild tool](../tools/re_orphan_groups.py)

Both 2.51 caches contain 34 uses of the same 19 unlisted IDs outside RTDB. Thirteen IDs have direct callers in the record directory, accounting for 14 uses. One is reached only by continuing through another missing record's fields. Five have no route from a listed caller in the TweakDB links examined.

| Targets | Directly from listed records | Via another unlisted ID only | No listed route found |
|---|---:|---:|---:|
| Regina boosters | 8 | 1 | 0 |
| Test decks and blueprint | 5 | 0 | 0 |
| CPO inventory | 0 | 0 | 5 |

A listed caller establishes a stored reference. A script, quest or native system would still need to select the caller for the behavior to occur. The checked sources cannot settle activation.

## Regina reward

LootTables.cyberpsychos_reward is a listed table with 13 direct entries and an inclusion of LootTables.CraftingMaterialRewardTable. Its mode is dropChance. The table stores six for both minimum and maximum items. All 13 direct entries have dropChance 1.0 and both count bounds set to one. Their prerequisites evaluate the Owner Level stat. There is no incoming record link, supplemental flat link, query membership, indexed compiled equipment use or direct TweakDB literal in the compiled script index for the table. A dynamic lookup or a different caller mechanism remains possible.

The first five direct entries reference listed items. The remaining eight use Items.CapacityBooster followed by the tier and _Regina. The ranges below assume integer levels and reproduce inclusive lower bounds and exclusive upper bounds.

| Array index | Item or Regina tier | Level condition |
|---:|---|---|
| 0 | Items.GenericMod1_Rare | Below 25 |
| 1 | Items.GenericMod1_Epic | 25–32 |
| 2 | Items.CWCapacityPermaReward_2_Epic | Below 25 |
| 3 | Items.GenericMod1_Legendary | 33 or higher |
| 4 | Items.CWCapacityPermaReward_2_Legendary | 25 or higher |
| 5 | Uncommon | Below 17 |
| 6 | UncommonPlus | 17–19 |
| 7 | Rare | 20–26 |
| 8 | RarePlus | 27–29 |
| 9 | Epic | 30–36 |
| 10 | EpicPlus | 37–39 |
| 11 | Legendary | 40–46 |
| 12 | LegendaryPlus | 47 or higher |

The eight Regina gates partition the level range. LegendaryPlusPlus has no direct slot. LegendaryPlus points to it through nextUpgradeItem. All nine retain field groups. The ordinary items with the same names minus _Regina have record rows in the expansion-inclusive cache only. Their flat groups exist in both editions.

The comparison recomputes all 92 keys under both prefixes, including the separately stored amountOfCapacityGivenForRipperdocUI field. That field reads 70.0 on both sides. Eight pairs match on 89 fields, differing in tags, OnEquip and nextUpgradeItem. The last pair matches on 90 because the upgrade chain terminates. The ordinary tags include IllegalItem and the Regina tags omit it. The two OnEquip references lead to distinct listed packages, whose other inspected properties agree. Their UI records agree on every inspected property, including the successive integer values 40, 43, 47, 50, 54, 57, 61, 65 and 70. Neither a UI value nor an entry's dropChance proves a resulting reward.

## Test decks

Four listed inline cyberware records point to unlisted decks. The roots are ProgressionBuilds.GymSmoketestMaxedBuild and the mech, q003_royce and q110_sasquatch AdvancedNetrunner BuildSets. Seven blueprint fields point to TEST.FunctionalTestCyberdeckBlueprint. Two callers are listed, TEST.FunctionalTestCyberdeck and TEST.q113_smasher_netrunner_cyberdeck. The other five are the four unlisted decks and the q112_oda deck field group.

The blueprint's rootElement still points to a listed record. Its root slot is AttachmentSlots.GenericItemRoot. Its eight listed children contain AttachmentSlots.CyberdeckProgram1 through CyberdeckProgram8. This preserves the slot structure without establishing whether native lookup succeeds for the blueprint itself.

## Character inventory

The unlisted Character.CPO_Current_Combat_Enemy and its Alarmed variant reference Character.CPO_Enemy_Items_Base through itemGroups. That group's items array contains six listed entries followed by four unlisted inventory entries for Lexington, Copperhead, Tactician and Nue. Character.CPO_Scientist_Test also references the Nue inventory. The three outer source groups have no incoming record or supplemental links. The four unlisted inventories each point to a listed Items.CPO_Enemy weapon of the corresponding name with quantity one. A listed target downstream does not make the upstream group a listed record.

## Replay

Run `python.exe -B tools/re_orphan_groups.py --check` from the project root. The check uses the fresh-cache receipt, matching snapshot and cache fingerprints, and the local 2.51 record, equipment, resolution and compiled-script indexes. Each edition retains the direct source offsets, array indices, parent links, gate tests, peer data and child slot records. No missing row has been created or substituted.
