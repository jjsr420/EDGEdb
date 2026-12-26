# EDGEdb · Why the Night City world path is missing

Inspect all 807 pairs (`planning/re-world-paths.json`) · [Offline verifier](../tools/re_world_paths.py) · [Field and import controls](RE_IMPORT_FLAGS.md)

## A source name and a packaged companion

The 2.51 archives contain no ordinary file at `base\worlds\03_night_city\03_night_city.world`. Every one of its 696 references sits next to a stored reference to `base\worlds\03_night_city\_compiled\default\03_night_city.streamingworld`. That second path **has a provider**. Its root class is `worldStreamingWorld`, and both of its block references have supplied `worldStreamingBlock` objects.

The main menu follows the same pattern. Together these two compiled companions account for 698 of 807 original positions. The source paths remain absent. A compiled companion is evidence of how content was packaged. Game activation, load order, selection of a particular block copy and runtime fallback remain unverified.

| Original world | Paired positions | Compiled provider | Supplied block references |
|---|---:|---|---:|
| Night City | 696 | Archive 5, row 39,389 | 2 of 2 |
| Main menu | 2 | Archive 4, row 22 | 1 of 1 |
| Other 48 worlds | 109 | No matching provider | Unknown |

The 48 other world paths include 25 under `test`, nine under `user`, one under `gyms`, twelve under `ep1` and one under `base`. The first three folders account for 96 of the 109 positions. Folder names cannot establish whether a resource is unused.

## How to verify the link

The local 2.51 executable contains references to `world`, `_compiled\`, `default\`, `console\` and `.streamingworld`. A second path references `_compiled\` and `.world`. The verifier checks the executable's full fingerprint, these image-relative string references and both direct call destinations. The associated Windows archive fields identify the `default` variant in every observed pair. Merely seeing the console literal establishes no console behavior.

For each original path, replace the final filename's `.world` suffix with `.streamingworld` and insert `_compiled\default\` immediately before that filename. Recompute its depot ID. Match by archive, physical row, source ID and property in the same object. Both fields carry import flag 4. Every compiled import occupies the next header slot, eight header bytes later. In the object data its typed field is ten bytes after the world field.

There are 805 game definitions with a paired `world` and `streamingWorld`, plus two pairs in one `worldWorldListResource`. The list at `base\worlds\worlds.reslist`, archive 10 row 35,838, proves why matching by file alone is insufficient.

| List element | World slot | Compiled slot | World field byte | Compiled field byte |
|---|---:|---:|---:|---:|
| `worlds[0]` · Night City | 0 | 1 | 758 | 768 |
| `worlds[1]` · Main menu | 2 | 3 | 803 | 813 |

The 49 missing `.streamingworld` IDs have 134 positions. The 48 missing companions account for 109. Another 25 definitions contain the same empty-stem path `_compiled\default\.streamingworld` without a corresponding decoded `world` field. These positions are separate from the 807 pairs. Generating a new world name from the empty stem would invent evidence.

## Replay

```powershell
python.exe -B tools/re_world_paths.py --check
```

The check reads executable bytes at the fresh GOG 2.51 root, the published 2.51 inventory, the missing import ledger and the matching structural pages. It never launches the executable. The JSON records all 50 original IDs, the generated and stored companion keys, physical sources, both field offsets, downstream block copies and each empty-stem case. All reported ordinals and slots are zero-based.
