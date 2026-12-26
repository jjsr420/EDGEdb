# EDGEdb | Matching resources across versions

Machine-readable comparisons (`planning/source-alternatives.json`) · Source gaps (`planning/source-gaps.json`) · Placement evidence (`planning/sector-gaps.json`)

Eleven IDs have no direct provider in one catalog and a direct provider in the other. Each request survives in its original owner at the same import slot and byte location in both builds. **Six missing EP1 sector resources have matching local content under a different ID. Five missing corpse appearances have no complete local match.** This study preserves the requested IDs and makes no redirects.

## Six local sector alternatives

For each missing EP1 path, the corresponding base path omits the `ep1` directory. The comparison checks the full decoded SHA-256, byte length, segment count, decoded segment lengths and recorded archive digest against two other resources. Those are the exact EP1 target and the base resource in the other build. All three physical copies agree in each row.

| Build missing the EP1 ID | Filename stem | Local decoded bytes | Placement records |
| --- | --- | ---: | ---: |
| 2.5 RedModFix | `55ff5b4fa62071b1` | 9,271 | 1 |
| 2.5 RedModFix | `bcdbb21d9a0b14d0` | 31,028 | 7 |
| 2.5 RedModFix | `33e65325dca2647b` | 2,572 | 3 |
| 2.51 | `d1ad27992135d8cc` | 21,199 | 3 |
| 2.51 | `d144c6371f8532ec` | 5,060 | 1 |
| 2.51 | `809806c99b5b4026` | 1,768 | 2 |

The nine sector owners changed bytes. Each still uses the same `externInplaceResource` import. Independent reads of the node buffers confirm all 17 placement requests across the two builds. Matching by owner, global node ID and instance preserves each node type, transform, node reference and external target. One lift terminal moved from record 222 to 223 with a different variant index. The JSON records per-field differences for every pair.

A reviewer can inspect the local base payload for each of these six resources. The archive still lacks the exact EP1 key, and this evidence cannot establish whether the engine tries the base path.

## Five appearance files supplied by 2.51

The `mq061_haze_body.ent` and `mq062_escape_exit_body_dummy.ent` owners have the same decoded bytes in both catalogs. Their five appearance entries select a definition called `corpse`. Each exact 2.51 provider in `content/basegame_4_appearance.archive` contains that definition. None of the five complete decoded payloads exists under any indexed 2.5 ID.

Three compiled component packages do occur in 2.5. Comparing parameter buffers shows why none can stand in for its complete target.

| Requested inmate chip | Same package bytes in 2.5 | First parameter buffer in 2.51 | First parameter buffer in 2.5 |
| --- | --- | ---: | ---: |
| 11 | 01 | 1,688 bytes | 1,712 bytes |
| 12 | 05 | 257,349 bytes | 257,397 bytes |
| 13 | 02 | 257,489 bytes | 257,525 bytes |

The biker and inmate chip 10 lack even an identical indexed component package in 2.5.

### Where the missing variants are selected

The study follows every direct archive import of those two templates, reads the `worldEntityNode` selector on each importing chunk and checks its placements. The 68 physical bindings in 2.5 include four uses of the missing names in two physical copies of `quest_3b3f7e398c312302.streamingsector`. They represent two distinct placements.

* Node `2003975264066172712` explicitly selects chip 11 in 2.5. No matching chip 11 selection through this template appears in the 2.51 sector.
* Node `2242222417383185271` explicitly selects chip 13 in both builds at the same position. The 2.51 catalog supplies the requested appearance.

The 66 physical bindings in 2.51 include two copies of the latter selection. The direct archive study found no selections for the other three missing names. Dynamic choices, quest execution and live rendering remain unverified.

## Reproduce from local artifacts

Run from EDGEdb with the existing structure, payload, component package, placement and reference indexes available. The first command writes the comparison report. The second rebuilds and checks it in memory.

~~~powershell
python.exe tools/source_alternatives.py
python.exe tools/source_alternatives.py --check
~~~

The JSON keeps each catalog's snapshot, source study hashes, physical archive addresses, complete payload hashes, import fields, placement identities, selector names and package hashes. The script stops if a target acquires a direct provider, an indexed payload changes, the candidate paths no longer match the expected pattern or the placement evidence disagrees.
