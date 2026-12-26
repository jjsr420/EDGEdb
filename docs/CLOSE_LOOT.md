# EDGEdb · Additional loot spellings

Inspect the evidence (`planning/close-loot.json`) · [Earlier record and loot review](REPAIR_RECORDS.md) · [Entity references](P4_LOOT.md)

Both stock versions and both gameplay cache editions yield the same additional spelling candidates. The counts below concern the 102 world loot IDs absent from both editions. Sixteen further IDs with expansion definitions were already separated in the earlier report.

| Archive evidence | IDs | Physical uses |
| --- | ---: | ---: |
| Earlier spelling proposals | 46 | 904 |
| Additional clothing proposals | 30 | 99 |
| Other new proposals | 12 | 28 |
| All proposals | 88 | 1,031 |
| Still unnamed | 14 | 60 |

## A worked example

Eight physical references use ID `186711773288`. The name `Loot.AldecaldosGenericRangedGruntClothingT1` reproduces that ID. A 2.51 example occurs in archive 5, ordinal 78437, byte 191968. The nearby stock vocabulary includes `Loot.AldecaldosDrop`, `Loot.AldecaldosGenericRangedGruntT1_nova` and `Loot.BadlandsClothing`. Together they supply the faction, role, tier and item category used to test the spelling. No definition or query exists for that key in either cache.

One remaining key illustrates the limit of adjacency. ID `141155541236` occurs 26 times and all 26 groups include `DeviceContentAssignment.kabuki_generic`. Eighteen also contain the ammo table and twelve contain the money table. This identifies a common setting while leaving the missing table’s name and contents open.

## Independent name and definition checks

The reader considers only factions found in stock LootTable names for that edition. It takes role fragments at word boundaries and combines them with observed stock categories, a tier or an empty ending. Each candidate must have the encoded byte length and reproduce the entire TweakDBID. Every accepted spelling remains a proposal. The search tested 696,394 combinations in each base cache and 815,232 in each EP1 cache, counting repeated spellings from different decompositions.

None of the 56 starting archive keys or the six still-unnamed entity keys has a full name in the three reviewed dictionary sections or the compiled script name, string and tweak tables. No supplied definition, query or ordinary loot-table suffix was found for those 56 keys. The entity keys form a separate population and gained no proposed names.

All 24 absent record targets have a matching full name in the installed dictionary. No such full spelling appeared in the checked script tables. Neither a name nor a matching getter can recreate their missing record directory entries. Their earlier class proposals remain conditional.

## Reproduce

Run `python.exe tools/close_loot.py` in EDGEdb to build the report. Run `python.exe tools/close_loot.py --check` to verify it by recomputation. Each edition includes `archive` with the additional candidates and remaining open IDs, `entities` with the separate unresolved entity IDs, and `absent` with dictionary witnesses and earlier class hypotheses. The prior report (`planning/repair-records.json`) retains every archive occurrence under `archiveUses`. Join by decimal ID within the same catalog.
