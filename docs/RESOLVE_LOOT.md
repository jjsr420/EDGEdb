# Loot at the actual placement

Placement evidence (`planning/resolve-loot.json`) follows the 14 unnamed world IDs left by the [loot spelling screen](CLOSE_LOOT.md) and the six unnamed template item IDs in the [record review](REPAIR_RECORDS.md). All 20 original keys still lack a confirmed spelling and a stock record. The sector data identifies where they occur and, in 15 cases, the weapon stored on a placed entity.

## Findings in each build

| Check | 2.5 | 2.51 |
| --- | ---: | ---: |
| World IDs with a placement for every use | 14 / 14 | 14 / 14 |
| World uses linked by archive and node ID | 60 / 60 | 60 / 60 |
| Physical world placements | 58 | 58 |
| Unnamed template IDs connected to placed items | 4 / 6 | 4 / 6 |
| Placed item slots with a record in both base and EP1 | 15 / 15 | 15 / 15 |
| Distinct placed weapon records | 11 | 11 |
| Placed items equal to the original template ID | 0 | 0 |

The placement counts include repeated physical providers. A placement can carry several IDs. Cross-checking against the base and EP1 directories does not show that a given sector loads in either edition.

### Read a template alongside its placed value

| Original template ID | Template | Placements | Stored item evidence |
| --- | --- | ---: | --- |
| `103430291066` | Q203 knife | 2 | `Items.Preset_Knife_Military` |
| `147224598885` | Q203 katana | 2 | `Items.Preset_Katana_Military` |
| `118580859451` | Q105 cocktail stick | 2 | `Items.Preset_Katana_Cocktail` |
| `109980999919` | Q115 equipment and netrunner suit | 9 | All nine import the equipment template. They hold eight distinct weapons, including `Items.Preset_Liberty_Rogue`, `Items.Preset_Masamune_Rogue` and two shovel placements. |
| `81782510425` | Q001 and SQ031 jackets | 0 | No direct placed item found. |
| `105497452252` | Q105 Fingers gun | 0 | No direct placed item found. |

For example, `q203_knife_token` in archive 5, sector ordinal 46191, chunk 118 stores the full item text. Its TweakDBID is `117883533320`. The template contains `103430291066`. Replacing the template key with the placed ID would lose evidence. The stock data alone does not establish which value wins at runtime.

### Read a world use

* World key `141155541236` appears 26 times across MA WAT KAB 08 providers. It occurs on corpses, containers and a shard. The node labels identify the location but cannot determine the table contents.
* Key `133528575846` repeats in a placed `lootTables` field on a small consumable kit in STS EP1 04. This is the only same-key repeat among the 60 uses.
* A Q305 bunker node named `{cyberware_upgrade_shards}` has a separate placed table ID, `170428779410`. Combining those label words with the stock `LootTables.` prefix and `Reward` suffix reproduces that full ID as `LootTables.CyberwareUpgradeShardsReward`. It remains a proposed spelling with no record. The original world key is `117709031789`.

## Follow the bytes

Select `catalogs.stock25` or `catalogs.stock251` in the report. IDs are decimal strings. Every placement reference uses a zero-based index into that catalog's `placements` array.

1. In `world[].uses[]`, follow `placements[]` from the loot appendix byte offset `at`. The stock catalog, physical archive `sid` and unsigned global node ID must agree. The tool recomputes each linked sector reference string's node ID.
2. In `compiled[]`, compare `locations[]` with `placements[].index` and the placed slot's `id`. The sector's typed `entityTemplate` import must target the template depot key. Shared template IDs can have multiple source files.
3. In the placement, `index` is the sector row number and `placementAt` is its byte offset in the 144-byte row buffer. The sector header digest, chunk, position, reference strings, template import and any instance data are retained.
4. In `instance.values[]`, `at` and `width` refer to the decoded instance package. Seven fields preserve literal text. Legacy versions 2 and 3 use a two-byte length and UTF-8 text. Version 4 stores an eight-byte numeric ID per element. The reader checks widths and compares legacy spellings with available directory names.
5. Look up the placed ID in `editions.base.records` and `editions.ep1.records` for the name, class and directory byte offset. A null entry means no record was found. Candidate spellings stay separate.

## Reproduce offline

Run from the EDGEdb root with the pinned local structures, stock catalogs, original stock archives, gameplay indexes and prior reports available.

```powershell
python.exe tools/resolve_loot.py --check
```

The check rebuilds the evidence in memory, verifies source pins, sector headers and cache digests, and compares the full result with the saved report. Omitting `--check` regenerates only this report. No game launch, database change or deployment is required.
