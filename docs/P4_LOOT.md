# EDGEdb · Equipment exceptions revisited

Machine-readable evidence (`planning/p4-loot.json`) · Equipment reader (`artifacts/EquipmentSelection.html`) · [Earlier findings](SELECTION_EQUIPMENT.md)

## Caliburn attachment slots

Both stock builds include seven renderPlane animation parameters with no matching physical slot in the Caliburn package. They name the left and right B and C power weapons and missile launchers A, B and C. The package does declare two A power weapon slots.

The follow-up scanned every Vehicle record in each independent TweakDB file using the exact entity template path ID `8275158621395845750`. Per build, 12 base records and 14 expansion records use that template. Every matching record has the same two entries, in this order.

| weapons index | VehicleWeapon record | Slot ID | Physical slot | Package offset |
|---|---|---|---|---:|
| 0 | Vehicle.Vehicle_Power_Weapon_Left_A | 171423873496 | VehiclePowerWeaponLeftA | 15562 |
| 1 | Vehicle.Vehicle_Power_Weapon_Right_A | 174628085241 | VehiclePowerWeaponRightA | 15620 |

The seven other parameters remain physically unmatched. No matching stock weapons array selects them. This distinction matters for tools that would flag a broken weapon attachment. Runtime equipment, scripts and mods could introduce additional choices.

## Compiled loot

Each stock build has 141 compiled loot occurrences with TweakDB IDs. Ten uses of seven IDs gain a definition in the expansion file, taking the matched count from 111 to 121. The other 20 uses remain unresolved in both caches. All 14 distinct IDs are absent as records and query result lists. Their eight-byte little-endian IDs are also absent from both cache files and stock final.redscripts. A constructed name in executable code could still evade that byte search.

### Candidate names

The existing loot records establish the Query.*Query naming pattern. The folded clothing pattern is supported by the sibling templates `sq023_prisonwear_folded.ent` and `sq023_switchblade_folded.ent`. Extending the pattern to the two SQ021 take-item entities gives matching stored IDs as well.

| ID | Matched candidate | Uses |
|---|---|---:|
| 74745381181 | Query.GadgetQuery | 1 |
| 78200396864 | Query.GrenadeQuery | 1 |
| 79207379317 | Query.InhalerQuery | 4 |
| 85834226747 | Query.InjectorQuery | 2 |
| 124917733959 | Items.sq023_prisonwear_folded | 1 |
| 129013722462 | Items.sq021_lab_costume_folded | 1 |
| 132528548742 | Items.sq023_switchblade_folded | 1 |
| 134121467808 | Items.sq021_wraiths_vest_folded | 1 |

Every proposed spelling reproduces both the stored byte length and CRC32 and has the correct field role. A matching ID cannot prove unique spelling or restore the item or query definition. The report keeps these leads separate from the original unresolved entries. No guessed replacement is written to TweakDB.

The remaining six IDs cover eight uses. Their source names refer to the Q001 and SQ031 jackets, Q203 knife and katana, Q105 Fingers gun and Cocktail Stick, and two Q115 Netrunner Suit sources. The report includes provider names, archive source and ordinal, package, object and field offset for every occurrence.

## Verification

```powershell
python.exe tools/p4_loot.py
python.exe tools/p4_loot.py --check
python.exe -m unittest tests.test_p4_loot
```

The build reads the pinned selection-equipment database, both stock archive catalogs, all four TweakDB files and both final.redscripts files. The check reconstructs the JSON and compares it to disk. All local slot offsets refer to the compiled package. Record and flat offsets refer to the indicated TweakDB file.
