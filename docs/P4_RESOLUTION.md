# EDGEdb · Missing records and competing names

Inspect missing records and field collisions (`artifacts/Gameplay.html#view=exit&panel=1`) · Inspect proposed record names (`artifacts/Gameplay.html#view=exit&panel=2`)

[RTDB.SquadFenceBase](TRACE_RECORDS.md) illustrates why an absent record row and absent data are different findings. All 24 shared record gaps have stored fields in each of the four caches. The current comparison (`artifacts/Gameplay.html#catalog=stock251&edition=ep1&view=exit&panel=1`) shows both equally ranked fences and the original Float values.

Start with the numeric ID and the selected cache. Three questions need different evidence.

| What you found | Where to look | What can be established |
|---|---|---|
| A reference points to an ID missing from the record directory | Resolution report (`planning/p4-resolution.json`) | Which fields share its prefix, which records resemble it and whether another edition defines it |
| Two complete field names reproduce one flat key | Full resolution ledger (`.local/structures/p4-resolution.sqlite`) | Both spellings, the stored value type, the proposed owner and how often the field appears on each class |
| A definition exists but its name is unknown | Spelling proposals (`planning/p4-spellings.json`) | Candidate names that reproduce the record key and every checked member key |

A **flat** is a separately stored field value. A group of flats can survive without a corresponding record definition. All comparisons below preserve the original record directory of each cache.

## Where the missing references lead

| Stock cache | Stored records | References to missing IDs | Distinct missing IDs | Defined in the other edition | Absent from both |
|---|---:|---:|---:|---:|---:|
| 2.5 base | 196,423 | 715 | 458 | 434 | 24 |
| 2.5 EP1 | 213,586 | 57 | 24 | 0 | 24 |
| 2.51 base | 196,568 | 715 | 458 | 434 | 24 |
| 2.51 EP1 | 213,731 | 57 | 24 | 0 | 24 |

In each base cache, 658 references point to 434 IDs that EP1 defines. Comparing the base field groups with those definitions gives 37,981 matching typed values across 38,258 base fields. **362 groups** match in full. A second comparison includes additional fields associated only by their EP1 name prefix. This gives **387 full matches** under the wider comparison. The two totals use different field sets. Neither comparison supplies an EP1 definition to the base cache.

The remaining **57 references to 24 IDs** occur in all four caches. They cover nine Regina capacity boosters, five `RTDB` names, five `TEST` names and five `Character` names. The comparison ranks classes by the number of shared field names and storage pools, then by the fewest unmatched fields. It retains all ties. Twenty-three groups have a single highest-ranking class. Eighteen have additional support from resolved references on the same source class and field.

For the remaining class tie, `Character.CPO_Enemy_Items_Base` has only the `items` array. Four classes share that field pattern. The two referring names end in `.itemGroups`, a field whose resolved targets support `InventoryItemGroup`. Neither referring prefix has a record, so this is weaker evidence than a reference from a known owner. All four classes remain in the ledger.

### Tech perk · fourteen exact matches

`NewPerks.Tech_Central_Perk_3_3.levels[0]` contains **91068214685**, matching `RTDB.NewPerkLevelData`. Each 2.5 cache has five associated fields, covering two localization strings, `pointsCost`, `uiData` and `dataPackage`. The 2.51 caches add a proposed `onBuyDataPackage` field whose value is zero. Its proposal flag remains visible in `proof.fields`.

Of 236 existing level records, **14 match every compared field and typed value** in each cache. They include `NewPerks.Tech_Central_Perk_3_2_inline0` and `NewPerks.Cool_Right_Perk_2_1_inline0`. The matching shape suggests shared default values. The evidence gives no basis for choosing any one of those 14 records as a replacement. The summary names a representative in `nearest`. Open `proof.nearest` for all ties. The [perk trace](P4_PERK.md) also follows the 2.51 getter and purchase branch.

### Regina · an extra field under the prefix

`Items.CapacityBoosterRare_Regina` has 92 associated fields. Its closest stored item is `Items.CapacityBoosterRare`. The main comparison finds 88 equal fields, different values for `OnEquip`, `nextUpgradeItem` and `tags`, and one extra field on the Regina side.

That extra field, `amountOfCapacityGivenForRipperdocUI`, also exists under the stored item's prefix. Its typed value agrees. It appears separately in `proof.prefixOnly` because the field was associated by prefix. All nine Regina groups have this extra match. The LegendaryPlusPlus case already agrees on `nextUpgradeItem`, leaving `OnEquip` and `tags` different. The nine missing definitions stay open.

## When two field names share one key

Both builds have **2,090 conflicting flat keys in base** and **2,091 in EP1**. For every conflict, both full names reproduce the stored key, including the encoded length. Each edition has 48 conflicts involving a candidate field. The other 2,042 base and 2,043 EP1 conflicts involve schema fields.

The proposed class uses the same field and storage type elsewhere in every case. In each cache, 1,813 alternate prefixes also lead to an existing record. None of those alternate classes has another observed use of the same typed field. That supports the original interpretation while preserving the alternative spelling. The JSON shows four examples per edition. The ledger and CLI preserve every pair.

| Flat key in 2.51 EP1 | Proposed field | Alternate spelling | Evidence |
|---|---|---|---|
| `121585044309` | `Items.Cap_01_old_01.itemType` | `Items.BerserkC1MK3_inline0.B` | TweakDBID. The clothing schema uses this field on 2,073 other records. |
| `161782554265` | `Items.Preset_Palica_Neon.hide_nametag` | `Character.YoungsterMaleBig.halfHeight` | Boolean. The weapon field is a candidate with 1,786 other same-class uses. |

Read `at` as a cache directory byte offset, `dictionaryAt` as a dictionary offset and `entry` as the value-pool index. `sameClassUses` excludes the current field. `alternateClassUses` checks the alternative's class, suffix and pool. The `prefix` ledger category separately tracks 4,367 additional base fields and 4,789 EP1 fields with existing record prefixes. Only 10 and 12 respectively have independent same-class field support.

## Existing records with proposed names

| Stock cache | Unnamed definitions | One tested proposal | Compiled literal | Alternate dictionary | Other patterns | Members checked |
|---|---:|---:|---:|---:|---:|---:|
| 2.5 base | 11 | 11 | 4 | 7 | 0 | 74 |
| 2.5 EP1 | 15 | 15 | 4 | 11 | 0 | 229 |
| 2.51 base | 157 | 157 | 5 | 7 | 145 | 1,653 |
| 2.51 EP1 | 162 | 162 | 5 | 11 | 146 | 1,810 |

Each row has exactly one distinct spelling among the candidates tested. The tested patterns are finite. A key match cannot guarantee unique authorship, and a spelling proposal leaves the catalog unchanged. Identical proposed names are grouped under their first supporting rule.

- **Compiled literal.** `GOGProfileGameController.PopulateRewardsList` supplies the full Twitch reward names for Rebecca, Entropism, Neokitsch and Neomilitarism in both builds. The Rebecca key `317398111592` matches `CPGOGRewards.twitch_drops_patch2400_unique_paintjobs_quadra_turbo_rebecca`. In 2.51, symbol 150334 supplies the literal at byte 16013125.
- **Alternate dictionary section.** The local WolvenKit dictionary preserves the unusual double prefix in `Vehicle.vehicle.q304_spaceport_ow_vehicle_001`. Its entry in section 1 at byte 188022101 matches EP1 vehicle ID `195894797873`. The vehicle's 124 fields include 121 schema fields and three candidates. Its three unnamed children add 31 fields. All 155 member keys agree in each EP1 cache. The dictionary provides spelling evidence, while the cache supplies the record and member bytes.
- **Sibling pattern.** In 2.51 EP1, `Items.KnifeKurtWeaponMod` suggests the candidate `Items.BoarCarverWeaponMod` for ID `108939230060`. All 90 member keys check out, including one candidate field. Other rules test equipment families, quest prefixes, numbered inline children and gameplay-specific field patterns.

The spelling report gives the record byte offset in `at`, total checked fields in `fields`, schema-only count in `schema` and evidence in `options[].rule` and `options[].source`. `children` lists matching unnamed inline IDs. `incoming` gives the referring record ID, member and array position from the declared reference index.

## Inspect or reproduce

Run these commands from the EDGEdb folder. Change `stock251` to `stock25` or `ep1` to `base` to review another cache.

```powershell
python.exe -m edgedb gameplay stock251 resolutions --edition ep1
python.exe -m edgedb gameplay stock251 resolution --key RTDB.NewPerkLevelData --edition ep1
python.exe -m edgedb gameplay stock251 resolution --key Items.CapacityBoosterRare_Regina --edition ep1
python.exe -m edgedb gameplay stock251 collisions --edition ep1 --limit 50 --offset 0
python.exe -m edgedb gameplay stock251 collision --key 121585044309 --edition ep1
python.exe -m edgedb gameplay stock251 spellings --q Boar --edition ep1
```

Use `total` and `rows` to page through results. The plural `resolutions` view omits the detailed proof. A single `resolution` includes incoming uses, typed fields and their byte offsets, class rankings, peer comparisons and tied records. `comparison.onlyLeft` refers to the missing target's field group. `onlyRight` refers to the compared record. For an edition comparison, `withPrefix` gives the wider result separately.

Run `python.exe tools/p4_resolution.py --check` to recompute the cache comparisons and verify the ordered ledger digest and JSON. Run `python.exe tools/p4_spellings.py --check` to regenerate the candidate set in memory and compare the report. Both tools check the stock cache hashes. The spelling report also records the script and dictionary fingerprints. Without `--check`, the tools publish new EDGEdb reports. These checks do not test engine fallbacks, item grants or gameplay.
