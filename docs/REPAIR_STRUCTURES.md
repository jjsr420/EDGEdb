# EDGEdb · Structural readback and local ownership

Read the measurements (`planning/repair-structures.json`) · [Generic structure index](STRUCTURES.md) · [World layouts](WORLD.md)

Every stock CR2W file previously marked partial is accounted for in both builds. The original receipts and generic reader remain intact. The additional SQLite index records recovered fields, byte positions, signatures, explicit buffers and pointers to the existing world readers.

| Physical files | 2.5 | 2.51 |
| --- | ---: | ---: |
| Previously partial | 51,734 | 51,741 |
| Existing world or smart object reader | 36,387 | 36,390 |
| Newly read with typed layouts | 13,802 | 13,806 |
| Newly read with some inferred channel tables | 1,145 | 1,145 |
| Buffer contents still opaque | 400 | 400 |
| Separate material ownership check | 1 | 1 |

The four rows following the partial count partition that count. The material ownership check is outside it. Counts preserve physical copies and include both archive families in each build.

## What was recovered

* Two large physics arrays per physical geometry cache were above the generic reader's count limit. Rechecking their exact row markers, declared property names, types and byte lengths exposes 270,686 geometry keys and the same number of cache entries per build. Missing optional fields stay absent.
* Animation and effect curves preserve interpolation and link settings. Fixed-width curves retain their time and value keys. The multi-channel header exposes a byte buffer. Within that buffer each observed channel descriptor gives an inferred count and two offsets. The reader requires the arrays to cover the remaining payload exactly, with no gaps, overlaps or nonfinite values. The arrays are called `first` and `second` and neither is assigned a playback role.
* Dialogue and journal data retain the localization prefix and string separately. Scene animation data uses the stored type to distinguish CName entries from numeric references. An omitted type stays marked as omitted.
* Each build exposes 73,021 device rows and 39,062 loot rows. The loot appendix contains 57,235 TweakDBID occurrences across 1,149 distinct IDs. Comparing them against existing definitions and populated query lists leaves 118 IDs across 1,107 uses in the base cache and 102 IDs across 1,091 uses in the expansion cache. Each ID retains a physical host and exact example byte. This inventory has no overlap with the 14 unresolved IDs in [the compiled loot audit](P4_LOOT.md).
* Lane connections expose 65,671 lane rows, 124,507 stored outgoing links and 124,507 incoming indices per build. These are stored directions. Matching counts alone cannot prove reciprocal connections. Polygon rows reuse the earlier traffic reader.

## The remaining import slot

The glass material `depot:9803108648990846434` has eight imported entries. Its seven ordinary fields reference slots 0 through 6. At byte 2,648 the owner table records one-based import 8, local chunk 1 and a zero path hash. The corresponding import at byte 2,528 names `base\surfaces\parallax\placeholder\parallax_night.xbm`. Chunk 1 is a 1,024 × 256 bitmap. A handle at byte 3,164 links it to render blob 2.

This closes the ownership question. Slot 7 still has no material parameter using it. The reader reports `fieldConsumer=false` and makes no visibility claim.

## Evidence boundaries

The new pass types 58,417,008 bytes in 2.5 and 58,418,183 in 2.51 outside the world readers. Each build has 702,978 additional bytes under the inferred channel interpretation. Six classes retain 2,078,280 explicit buffer bytes across 400 files, primarily spatial traffic data and tree wind payloads. A buffer's boundary and digest do not explain its contents. The original world reader's 2,457,837 open bytes remain on their own ledger. The later [traffic work](TRAFFIC_EXCEPTIONS.md) distinguishes ID matches, distances and unexplained zeros within that earlier scope.

The typed layouts were checked against the installed WolvenKit.RED4 10.0 library pinned in the existing type index. The relevant reader methods include `ReadLocalizationString`, `ReadMultiChannelCurve` and each supported resource's `Read` method. Every new range must consume exactly its prior extent and match the original SHA-256 digest. Stock metadata and first-block digests are checked while populating the isolated capture. Identical first blocks are decoded once and mapped to all physical owners.

## Reproduce and query

Run in EDGEdb. A full fresh capture requires both pinned stock installations and the existing structural, smart object, sector and record indexes. No game process is needed.

```powershell
python.exe tools/repair_structures.py --refresh
python.exe tools/repair_structures.py --check
python.exe -m unittest discover -s tests -p test_repair_structures.py
```

```python
from edgedb.repair_structures import search, inspect

glass = inspect("stock251", "9803108648990846434")
host = search("stock251", "gameLootResource")["rows"][0]
page = inspect("stock251", host["key"], host["sid"], host["ordinal"], offset=0, limit=50)
```

The reader returns each entry's parent object, field, containing range and value. Offsets refer to the decoded first segment. Full-width IDs remain decimal strings. Choose a physical archive ID and ordinal when a key has multiple providers. Specialist entries expose their accounting under `stats` and keep their detailed rows in the existing world readers. The private index lives at `.local/structures/repair-structures.sqlite`.
