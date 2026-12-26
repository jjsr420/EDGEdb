# EDGEdb • Placement identities

Open the offline EDGE reader (`artifacts/QuestIdentities.html`) · Public counts (`planning/quest-identities.json`) · Local evidence (`artifacts/quest-identities.json`)

Both stock builds contain the same 1,026 unnamed placement numbers. We can now identify the physical host, placement record and owning chunk for every use. **707 numbers also occur in a typed `sourcePrefabHash` field.** None of the 1,026 have a direct stock provider or a verified depot spelling. The classification review records all 1,026 as retained placement metadata, so they are no longer open review items. Runtime lookup by native or dynamic code remains unverified. Keep the original numeric keys available to consumers. Treating each as a missing external file would obscure evidence that many represent prefab provenance.

| Coverage | Stock 2.5 | Stock 2.51 |
|---|---:|---:|
| Sector providers checked | 47,987 | 47,988 |
| Placements with these numbers | 38,193 | 38,173 |
| Quest / always-loaded physical hosts | 76 / 7 | 75 / 7 |
| Hosts with an exact quest phase alias | 68 | 67 |
| Placements in those hosts | 35,243 | 35,223 |
| IDs matching at least one of their own nodes | 626 | 626 |
| Individual uses with a matching owner field | 7,799 | 7,783 |
| IDs matching only other nodes | 81 | 81 |
| IDs with cooked slots only | 319 | 319 |
| Placements of those 319 IDs | 8,517 | 8,517 |
| All placements aligned with cooked slots | 30,264 | 30,260 |
| Slots with a stock companion provider | 30,262 | 30,258 |
| Placements with a direct or child import | 3,790 | 3,790 |
| Placements with a local named node | 2,231 | 2,215 |

The three ID classes partition the 1,026. Evidence for individual uses can overlap. Physical copies count separately. Removing duplicate paths leaves 70 quest sectors and four always-loaded sectors per build. Filters select IDs. The occurrence navigator and JSON export retain every use of each selected ID.

## Follow one placement

Open stock 2.51 and choose `6931258883361968910`. Its first displayed placement is record 1,701 in sector copy `5/70427`, at offset 245,048 of the decoded placement buffer. Chunk 595 identifies `occluder_003`. It declares the exact same unsigned value at first-segment offset 1,592,783. The separate `mesh` field points to `depot:17333543996926295085`.

The host's streaming descriptor supplies `$/03_night_city/sw1/#q000_half_year_montage`. Normalizing the NodeRef and formatting its FNV-1a value as 16 lowercase hexadecimal digits reproduces `quest_e6340f4e7a9a4922.streamingsector`. The matching alias is recorded in `q000_montage.questphase` under `phasePrefabs[0].prefabNodeRef`. Range 3 carries `enabledByDefault`. This evidence explains authored membership. Whether the engine activates that variant on a particular playthrough remains untested.

## Checks and limits

- Walked 92,944 distinct sector first segments and 6,218,659 typed `sourcePrefabHash` fields. Expanded matches by physical provider. 500,105 / 500,089 fields in 13,394 / 13,393 sector copies carry one of the 707 values. As a control, none of the 6,717 / 6,725 placement IDs with actual providers appeared among those typed values in the combined scan.
- The **owner differs** filter isolates 12 placements of `11264773723790133237` per build. Their building proxy reports `13058289573785970755` instead. One matching use cannot establish equality for all placements of that ID.
- Scanned all five streaming block copies and 4,646 quest or quest phase file copies per build. Recovered 520 long NodeRefs per build from digest-checked stock bytes. Removing hash markers and semicolon suffixes within path segments reproduced all 5,151 / 5,153 descriptor quest filenames. Quest links require a matching standalone alias in a phase prefab field. Aliases can be reused. No activation order, load precedence or runtime caller is inferred.
- Eight generated filename forms per ID yielded zero corroborated paths among 8,208 candidates per build. Those forms test decimal and hexadecimal in-place names, quest sector names, and cooked static entity names. A host filename match cannot name a placement.
- Aligned each cooked companion by physical host, chunk and instance index. The 319 IDs lacking typed witnesses occur on cooked mesh, generic proxy or decal nodes. Their slots identify companion resources. Keep the slot target separate from the placement number. In total 950 IDs have at least one companion or linked import. For the remaining 76, retain their owner and streaming evidence.

## Machine interface

`catalogs.stock251` and `catalogs.stock25` contain `snapshot`, `counts`, `rows`, `hosts` and `assets` in the local JSON. Preserve the full `depot:` key as text. Each row includes its evidence class, totals, a typed example when available and every `placements[]` occurrence. Join `placement.host` to `hosts`, then `placement.chunk` to `owners`. Use `placement.range` with the host's `variants`. Range zero can have no authored override. Use `placement.cooked` and each owner import's `target` with `assets`. Placement offsets are relative to the decoded placement buffer. Field and cooked offsets refer to the decoded first segment. The public report stores summary counts, examples, generation, snapshots and the local evidence SHA-256.

## Rebuild and verify

From EDGEdb, with stock catalogs, structure and world indexes, world resolution and stock archives available locally, run the following. The browser check uses the existing Playwright installation and headless Chrome. It checks nine explorer jumps with an isolated loopback server.

```powershell
python.exe tools/quest_identities.py
python.exe -m unittest tests.test_quest_identities
node.exe tools/quest_identities_check.cjs
```

For staged reruns use `--scan`, `--quests`, `--analyze` and `--render` in that order. Rebuild caches on generation changes. The reader embeds its data and the shared EDGE fonts. Explorer links use the local EDGEdb service on port 8765. No game session or deployed mod is required.
