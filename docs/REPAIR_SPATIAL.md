# EDGEdb · Traffic spatial index

Open the report (`planning/repair-spatial.json`) · [Review the decoder](../tools/repair_spatial.py)

Both stock builds have three spatial appendices. The empty main menu layout takes 15 bytes. Night City has two physical providers with different lane populations. Keep their archive IDs separate when joining lane numbers. The counts below are per stock build.

| Archive | Spatial bytes | Lanes | Neighbor groups | Cells | Lane memberships | Centerline vertices |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 15 | 0 | 0 | 0 | 0 | 0 |
| 5 | 814,717 | 31,718 | 5,705 | 9,578 | 106,770 | 251,780 |
| 34 | 865,265 | 33,953 | 6,484 | 9,937 | 112,673 | 279,916 |

## Reading the data

A 32-bit count precedes a permutation of lane numbers. Each row stores an unsigned 64-bit node hash, five more signature bytes and a 16-bit lane index. All 65,671 indices and node hashes match the traffic profiles. The serialized neighbor arrays group all lanes exactly once. Every profile’s neighborGroupIndex points back to its array. Within each archive the groups map one-to-one to node hashes. The five intermediate bytes distinguish signatures within a node. Their individual roles remain open.

A variable-length count precedes lists of 16-bit lane indices. Each list has its own variable-length count and ends in a signed 32-bit −1. A separate 32-bit count precedes signed 16-bit Y, signed 16-bit X and a 32-bit list index per cell. Each coordinate pair and list index occurs exactly once. Another −1 follows. All 219,443 memberships address valid lanes without repeats within a cell.

For each centerline point, applying floor to world X and Y divided by 50 finds a cell containing its lane. This holds for all 531,696 points and gives direct vertex evidence for 139,601 distinct memberships. A cell can also intersect the span between vertices or the road surface. The remaining 79,842 memberships have no centerline vertex in their cell. The precise rule for adding those cells remains unknown.

## GPS evidence and short tails

A variable-length bit count precedes storage padded to 64-bit words. A variable-length count then introduces pairs of unsigned 32-bit widths and starting bit offsets. Each width equals the number of distinct stronglyConnectedComponentId values in the corresponding playerGPSInfo subGraphId. Squaring each width gives the distance to the next offset. Across the two Night City providers the tables cover 156 subgraphs, 275 component positions and 7,479 bits. Only diagonal bits are set. The bytes alone cannot explain a runtime routing decision.

Five 17-byte traffic profile tails contain `07 00` followed by the main menu’s entire empty spatial representation. Two lane-spots tails each contain four zero bytes. These seven small tails are preserved as observations with offsets and digests. No semantic interpretation is assigned. The spatial decoder itself accounts for 1,679,997 bytes through the end of all three spans.

## Reproduce or inspect a lane

Run from EDGEdb with its private stock indexes present.

```powershell
python.exe tools/repair_spatial.py
python.exe tools/repair_spatial.py --check
python.exe tools/repair_spatial.py --catalog stock251 --sid 5 --lane 0
python.exe tools/repair_spatial.py --catalog stock25 --sid 34 --cell 0 0
```

The two queries are read-only. Lane 0 in archive 5 includes the cell at X −30, Y −28. Its grid row is at byte 871,957 and the membership is at byte 562,433 of that spatial resource. The command also returns the profile and polygon provider IDs and byte locations. The cell query takes X then Y and lists every local lane. Checks verify snapshot and generation, digest of each input span, joins and exact byte consumption. The report supplements the earlier opaque-span inventory.
