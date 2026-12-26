# EDGEdb · World atlas and compiled records

Open the World Atlas (`artifacts/World.html`) on the scan computer. Choose the build, coordinate space, archive source and layer. Click a cell or move with the arrow keys. **Save cell JSON** preserves the selected counts and example source locations. The atlas works offline.

For the underlying records, start **Open EDGEcore.cmd** first. A **Source records** link opens one matching record per layer and archive family on the local explorer at `127.0.0.1:8765`. Use the explorer's world examples to switch from a placement to its owner, follow the smart object link, open the points of a cover node or trace a referring field back to its source. **Save text** and **Save JSON** export the current page. Use Ctrl+C in the launcher window to close the service.

View a placement (`artifacts/world-nodes-stock251.png`) · Inspect a compiled node (`artifacts/world-smart-stock251.png`) · Read cooked data (`artifacts/world-tails-stock251.png`) · [Compare builds](../REPORT.html)

## Later Phase 3 evidence

The investigations dashboard (`artifacts/Investigations.html`) adds [traffic](TRAFFIC.md), [resource resolution](WORLD-RESOLUTION.md), [animation selection](ANIMATION.md), [sector mesh fields](SECTOR_LOOKS.md) and [material impact](IMPACT.md). For the 2,457,837 bytes per build originally left open below, 989,232 bytes now have exact global ID matches, 479,373 carry a candidate path distance and 989,232 are still unexplained zeros. The original receipts preserve the earlier denominators.

## What the grid measures

Each 128 m square counts stored origins at every height. The faint sector background gives context when the selected layer is sparse. Color follows a logarithmic scale capped at the 99th percentile. Use the exact counts for comparisons. Overlapping base and expansion records each count once per physical archive occurrence. These data cannot tell us which copy wins, when a sector streams, or whether an NPC ever uses a point.

Night City, main menu and vehicle cover resources occupy separate views based on their paths. This keeps vehicle coordinates and menu layouts out of the city totals. For example, the 2.51 city view has 320,325 smart objects. Across all three views the same build has 321,960. Every placement and smart object had a finite X and Y. Multiple records at the origin remain there.

The private grid JSON (`artifacts/world-grid.json`) has one entry per catalog under `builds`. Under `worlds` each key combines the space and archive family, such as `city/ep1`. A row is `[cellX, cellY, placements, cover, shooting, other, placementExample, coverExample, shootingExample, otherExample]`. Cell indices are `floor(coordinate / cellSize)`. Examples are null or `[key, sid, ordinal, index, x, y, z]`. The example is one source for that layer in that cell. Use the paged index for individual records.

## One route from a placement to an animation

On stock 2.51, open `exterior_-8_10_-1_2.streamingsector`, archive 5, row 45786. Placement 97 starts at byte 13,968 in the decoded `nodeData` buffer. It points to object 3, a `worldCompiledSmartObjectsNode`. Its resource field at byte 9,594 in the decoded first segment names `so_-012_0017_0000.smartobjects`.

The target's first cover node owns 390 point occurrences. On its first point, property 1 pairs with transform 1. The animation name and set ID match clip 73, `idle_stand_to_idle_low`, from `mb_gang_unarmed_locomotion_stealth.anims`. This is stored motion evidence. Actual animation selection requires gameplay evidence. The readback (`planning/world.json`) records the corresponding archive rows in both builds.

```powershell
python -m edgedb world stock251 8113259128326302312 --sid 5 --ordinal 45786 --group nodes --chunk 3 --text
python -m edgedb world stock251 8113259128326302312 --sid 5 --ordinal 45786 --group links --chunk 3
python -m edgedb world stock251 13849221550856283924 --group smart
python -m edgedb world stock251 13849221550856283924 --group points --chunk 3
python -m edgedb world stock251 13849221550856283924 --group clips --offset 73
python -m edgedb world stock251 13849221550856283924 --group links
```

## Query contract

For a single machine-readable summary, read world.json (`planning/world.json`). Each catalog includes counts, totals by coordinate space and archive family, exceptions, byte coverage and a verified route. The grid audit recomputes each layer total, checks every example against its cell and rejects duplicate cells or a stale snapshot.

Use `GET /api/world?catalog=stock251&key=depot:13849221550856283924&group=points&chunk=3&offset=0` on the local service. The CLI returns JSON by default. Keep large depot IDs as strings. Retain `catalog`, `snapshot`, `generation`, `key`, `sid` and `ordinal` with exported positions. If multiple copies exist, list them with `/api/structure` first and pass both `sid` and `ordinal`.

| Resource | Group | Answers |
|---|---|---|
| Sector | `nodes` | Where was the node placed and which object owns it? |
| Sector | `tails` | Which cooked records, extra fields, mesh or material IDs, shapes and traffic handles were stored? |
| Either | `links` | Which sector fields point to this smart resource, or which smart resources does this sector name? |
| Smart | `smart` | Which compiled nodes, positions, memberships and point ranges were stored? |
| Smart | `points` | Which property and transform occur at this position in the node's lists? |
| Smart | `properties` | What animation name, set, type and local clip candidates does this dictionary entry contain? |
| Smart | `clips` | Which motion samples and animation set belong to this clip? |
| Smart | `rigs`, `paths` | What body-type sets, overrides and verified spellings were stored? |

The optional `chunk` filters by owning object. For a link it selects the sector owner. Follow `nextOffset` until null with the same arguments. Each page has at most 40 rows. The request offset is a zero-based position in the filtered result. A row's `index` is its record number and its `offset` is a byte position in the named `coordinateSpace`. Placement offsets start in the decoded buffer. Smart records, cooked sector data and sector fields use their decoded first segment. A smart resource's inbound link gives the sector's source archive and row.

For reverse references use `/api/bindings?catalog=stock251&key=depot:16276890957210087814`. Pass the returned `nextCursor` unchanged as `cursor` until null. A world result carries `worldGroup`, `worldOffset` and `worldEntry` for the source page and selected record. Projected point occurrences can reuse one stored property field. Counting every projection as a separate stored reference would inflate the result.

## Whole-game checks

Both builds include every physical copy in the 57 stock base and expansion archives. Counts are independent per build. Identical payloads can share a decoded map. The published results preserve their separate archive locations.

| Checked population | Stock 2.5 | Stock 2.51 |
|---|---:|---:|
| Streaming sectors | 47,987 | 47,988 |
| Placements linked to owners | 15,453,419 | 15,455,087 |
| Global IDs matched to a local node reference | 2,020,556 | 2,020,511 |
| Additional cooked and field records | 14,158,725 | 14,158,904 |
| Compiled smart resources | 1,595 | 1,597 |
| Cover nodes | 250,774 | 251,739 |
| Shooting spots | 25,747 | 25,793 |
| Other compiled nodes | 44,332 | 44,428 |
| Paired point occurrences | 112,088,701 | 112,493,029 |
| Stored motion samples | 10,913,034 | 10,932,514 |

- Placement checks (`planning/sector-nodes.json`) link every 144-byte record to a sector node. All 218 nonfinite values per build occur in the secondary reference point distance. They are preserved separately from finite transforms.
- Smart-object checks (`planning/smart-objects.json`) validate every property ID, sequence length and transform ID. Pairing the lists by index is a structural inference. A zero-point node may omit the empty sequence. There are 2,273 sector fields across 1,646 sectors per build, covering 1,173 of 1,177 distinct smart resource IDs. Every direct target exists. The other four include two world-level databases and two vehicle cover resources.
- Animation checks (`planning/smart-checks.json`) found 836 vehicle cover properties per build without a matching local clip. All have a matching animation name and set in another resource. Those matches remain candidates. Six body-type fields name `base\animations\vehicle\special\drone_base.anims`, which has no provider in either catalog. An unmatched optional auxiliary ID alone cannot establish a missing file.
- External placement checks (`planning/sector-gaps.json`) found 1,039 unmatched nonzero external resource IDs per build. Of these, 1,036 occur in both lists and three per build have providers in the opposite build. Thirteen same-filename clues have different paths. No substitution is made.
- Cooked record checks (`planning/sector-tails.json`) include collision, mesh, deformation, foliage, decals, acoustic data, traffic, curves and AI spots. The target inventory (`planning/sector-targets.json`) includes 310 zero material slots per build as raw observations. The reader treats these as empty. The remaining 1,329 unmatched occurrences concern 50 nonzero mesh IDs per build.
- Workspot checks (`planning/workspots.json`) link all 123,654 traffic workspots per build to exactly one parent via serialized handles. Two words at offsets 4 and 32 are always zero. None of 31,548 distinct 64-bit values at offset 36 matched a provider. The reader exposes these words and the first value's float interpretation without assigning gameplay semantics.

The baseline (`planning/structures.json`) preserves what the generic reader could decode. The supplement (`planning/world.json`) reconciles its previously unknown bytes in these two families. In 2.51, 1,062,770,253 bytes match known layouts, 13,159,890 have inferred layouts and 2,457,837 remain uninterpreted across 455 sectors. In 2.5 the corresponding figures are 1,061,220,957, 13,161,346 and 2,457,837. A few bytes of some workspot prefixes already counted in the baseline are excluded from this remainder. The separate placement buffers contribute another 2,225,532,528 decoded bytes in 2.51 and 2,225,292,336 in 2.5.

## Rebuild on the scan computer

Start from the matching [published structural catalogs](STRUCTURES.md). The smart and placement builders use the two local roots below. The tools read stock archives and stage private indexes under `.local/structures`. Keep the raw indexes, examples, grid and rendered atlas local. Stop on any failed check. Rebuild changed inputs before regenerating the report. The four `--check` commands compare saved evidence without writing; omit `--check` only when regenerating. In check mode `check_workspots.py` builds a temporary stage in `.local/structures`, compares the saved rows and planning receipt, then deletes the stage without replacing the published `workspots.sqlite`.

```powershell
$env:EDGEDB_STOCK251_ROOT = 'D:\Games\Stock251'
$env:EDGEDB_STOCK25_ROOT = 'D:\Games\Stock25'
python tools/index_sector_nodes.py
python tools/index_sector_tails.py --stock25 $env:EDGEDB_STOCK25_ROOT --stock251 $env:EDGEDB_STOCK251_ROOT --jobs 2
python tools/index_tail_users.py
python tools/index_smart.py
python tools/check_smart.py --check
python tools/check_sector_gaps.py --check
python tools/check_workspots.py --check
python tools/world_grid.py
python tools/atlas.py
python tools/check_world.py --check
# Continue with the investigation readers and report in IMPACT.md.
python -m unittest discover -q
node tools/check-atlas.cjs
node tools/check-world.cjs --capture --launcher-port
```

The browser checks use local Chrome and Playwright. The atlas test runs offline. The explorer test uses a temporary loopback service, follows actual links from the atlas for both builds and closes the service on exit. Close the interactive explorer before running with `--launcher-port` so port 8765 is available. Omit that option to test in parallel with an open explorer on a separate port.
