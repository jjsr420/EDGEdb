# EDGEdb | Stock history of 27,530 absent resource keys

Only three of the 27,530 missing 2.51 keys had an exact provider in the stock 2.5 index. All three are EP1 sector resources. Six current imports still name those keys. For each one, a differently named base resource in 2.51 has the same payload SHA-256 as the old EP1 resource. Nothing in this comparison shows an engine redirect. All three current lookups remain absent.

Eight different missing keys from 2.5 gained exact providers in 2.51. Five are generated corpse appearances and three are EP1 sector resources. The same owner, archive, slot and flags still request each key. These eight positive controls are recorded separately in `suppliedControls`, outside the current 27,530.

## How the import requests changed

Both catalogs contain 26,185 missing external keys, with 26,177 in common. The two sets differ even though their sizes match. There are 41,706 earlier and 41,701 current physical import positions. The fresh 2.51 union adds 1,412 keys from separate field inspections with 67 overlapping the imports.

| 2.51 slots | Evidence |
| ---: | --- |
| 40,803 | Same requested key, requester key, requesting file SHA-256, slot, byte, flags and typed bindings |
| 809 | Changed requester bytes with matching source, flags and field names and types. Of these, 595 also preserve every field and import coordinate |
| 2 | The animation map shifted from entry 922 to 923 or from 619 to 620. Scene, preview, voice and animation array member still agree |
| 87 | No remaining unique earlier gap slot at the same owner and field |

Each earlier slot can enter the first three rows only once. Archive copies remain separate. Matches favor exact bytes first, then a shared archive and position. The 87 remaining positions break down as follows.

* **73 generated sector requests across 18 IDs.** The same parent sector, archive, import slot, byte and flags name differently keyed `_inplace` files. The external header entries agree in order and the embedded path multisets agree. The embedded order and file hashes differ. Both child files request the same missing target at identical field and import coordinates. These comparisons use 71 distinct earlier slots, with 11 of the 73 comparisons requiring a child copy from another archive. They are context only. They do not create extra unique matches or show why generated names changed.
* **Six imports of the three formerly supplied sectors.** Their requests are also in the earlier catalog. Since 2.5 supplied the targets, these positions were outside its gap list.
* **Five MQ062 requests.** The unnumbered scenes have no indexed direct callers, explicit version links or map rows in the study. The numbered comparison cannot establish a revision by itself.
* **Two elevator copies.** For `depot:17816935876001076511` the earlier bytes now occur in archive 37. Archive 10 has changed variants with the same `RoughMetalBlend` fields. These are extra physical copies.
* **One animation request.** For `depot:9562379042030747676` the outer prefab changed from `depot:2590166892022367511` to `depot:17769915545040798223`. The same embedded package SHA-256 contains `animations.gameplay[7].animSet` in object 13 at byte 4805, import 19. The outer imports differ.

The current key set also has 84 earlier positions left outside the one-to-one match. For example, the two earlier `sq006_civilian_ma.ent` variants both import the same eight absent animations. The surviving bytes match the earlier archive 37 version at slots 107–114. The older archive 10 variant used slots 89–96. Counting those eight lost positions as repaired IDs would misstate the change.

## Scene revisions are a separate comparison

All 4,438 explicit before-to-main links agree across the two catalogs. For the following counts the before scene and the revised scene are **both in 2.51**. For 10,987 missing IDs at least one unmatched actor is on a recorded before scene. A revised actor with the same voice and a supplied English target is confirmed for 8,354 IDs. For 8,347 of them at least one nonzero primary screenplay line ID, exact clip name and gender also agree.

Across 9,591 confirmed actor comparisons, 106,055 of 106,464 earlier line IDs recur on a matching revised actor. Of those, 94,137 have a matching named clip for at least one gender. Counting individual line, clip and gender combinations, 100,411 of 100,447 earlier clip comparisons recur. The remaining 36 have no exact match under this test. Counts deduplicate within each earlier actor comparison. Actors with no comparable lines receive no full-coverage credit.

Four MQ062 comparisons gain a confirmed revised actor in 2.51. For example, `depot:15430851331623370833` occurs on the earlier scene `depot:11143268806819643971`. Revision 9 links it to `depot:2523469621304933938`. Line indices 76 and 33 share line ID `5506872780370374656` and clip `f_4C6C579DF93E7000`. The clip belongs to the recorded English comparison target. The original key remains absent. These data do not establish which revision or language is selected in play.

## Independent field inspections

Of 1,412 keys, 1,409 have earlier observations in the same family. All compared coordinates and their multiplicities agree for 1,377 keys. Each row below has its own unit. These observations can overlap the import counts.

| Field family | Matching | 2.51 | 2.5 | Match basis within one target |
| --- | ---: | ---: | ---: | --- |
| Placement origin | 38,173 | 38,173 | 38,193 | Sector, archive and XYZ. Origin metadata alone cannot establish a request |
| Cooked mesh | 974 | 1,329 | 1,329 | Host, archive, role and array index |
| In-place sector | 10 | 13 | 10 | Owner, archive and import slot in the gap inventories |
| Animation | 7 | 7 | 7 | Owner, archive and field path |
| Material parent | 477 | 477 | 477 | Child, archive, object and assignment state |
| Gameplay cache | 553 | 553 | 553 | Edition, flat and array index |
| Component package | 41,139 | 41,390 | 41,380 | Host, archive, package SHA-256, slot, object, field and byte |

A different array index alone can fail the mesh comparison. Equal field coordinates alone cannot establish equal bytes. A missing provider in these pinned stock indexes does not establish a failure during gameplay.

## Replay and inspection

From the EDGEdb project directory, run `python.exe -B tools/evidence_history.py --check`. This rebuilds the study from the pinned indexes and stock reports in memory and compares UTF-8 bytes against the saved evidence (`planning/evidence-history.json`). Omitting `--check` writes only that JSON. No game launch, external calls or mod providers are involved.

The file records both snapshots and the structure generation. Look up the full `depot:…` key in `byID`. Every entry has a state, plain-language summary and exact 2.5 provider count. The `columns` object decodes compact arrays. Each `requests` row records the current owner and physical slot. A matched row adds four earlier coordinates. `firstField` samples the first current request. `changes` points to zero-based current request indices. `physical` compares counts and supplies a sample from each available build. `scene` records the scope of actor and clip evidence, where applicable. `priorEvidence` separates exact earlier providers from differently keyed current siblings. A missing optional section means the relevant comparison was unavailable or outside that key's evidence family.
