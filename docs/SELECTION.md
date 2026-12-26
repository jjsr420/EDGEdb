# EDGEdb · Phase 3 completion

Open Resource selection (`artifacts/Selection.html`) · Combined JSON (`planning/selection.json`) · Exit checks (`planning/phase3-exit.json`) · Full texture control (`artifacts/changed-texture.json`)

**Status on 21 December 2026 — Passed for both local stock builds.** The whole-game inventory includes 592,631 physical archive entries in 2.5 and 592,669 in 2.51. Each build uses 57 archives across the base game and Phantom Liberty. Duplicate physical providers remain distinct, including identical copies. These are measurements of stored structures and relationships. Verification reads only the registered game inputs and the associated indexes.

Open the dashboard directly from disk to compare the builds, filter material conflicts, switch shadow modes or inspect the four exit checks. **Save JSON** exports the selected stock snapshot, fingerprints and results. Start **Open EDGEcore.cmd** for precise source jumps and live local queries. Local queries read the indexes. They require no game process.

## Verification against the original roadmap

| Test | Measured result in each stock build |
|---|---|
| Separate two components that share a name | Three components named `box` belong to three definitions of `valuable_crate_small.app`. Their component IDs, package objects and mesh locations are individually addressable. |
| Resolve a multi-variant asset without a first-entry fallback | The three exposed crate names resolve to definition objects 2, 3 and 4. The second option selects a different mesh from the first. An invented missing name returns `missing`. |
| Decode game references and reproduce their exact locations | The vendor template and appearance contain 206 outer and 437 compiled reference locations. Both builds reproduce the same location fingerprint across all 643 references. |
| Show applicable variant paths separately from possible indirect consumers | Reverse lookup of `windows_opaque_streaky_01_200_d.xbm` finds 38 structurally applicable paths across six exposed names and 76 slot occurrences. Independent forward traversal recovers the exact same multiset. |

The vendor check (`planning/structure-pilot.json`) matches `vendors_ma_vendor_ma_05` to `vendor_ma_05` at zero-based row 4 of 87, chunk 97. The two selected packages contain 398 compiled objects. The 643 locations reach 289 distinct external paths. Fourteen locations refer to 12 targets absent from the registered archives. A successful check verifies the stored references and keeps those targets unresolved.

### Try the changed-texture test

Choose Review the checks (`artifacts/Selection.html#view=exit`). The example texture supplies a roughness parameter on the filled whiskey glass. Its stored component mask enables two matching slots. Inspect its template choice, compiled package, look name, material field and offset. A source and slot may appear on more than one path.

| Stored path class | 2.5 | 2.51 |
|---|---:|---:|
| Applicable | 38 | 38 |
| Possible | 411 | 411 |
| Indirect | 4,914 | 4,966 |
| Excluded | 2,839 | 2,927 |
| Compiled routes checked by independent forward scan | 177,848 | 179,376 |

**Applicable** requires a uniquely named exposed choice, a compiled component with no explicit disable, an exact named mesh look, unambiguous material path, aligned slot and chunk sequences, a set component bit and the scene flag. An omitted enable field is preserved. Runtime hiding, camera distance, LOD choice, archive mount order and live drawing remain unknown.

**Possible** preserves uncertain inputs such as an omitted mask, unnamed choice, unverified part projection or competing provider. An omitted look can yield candidates for several appearances. An invalid explicit look never selects the first entry.

**Indirect** includes paths through additional resources, header-only links, looks without a matching component and stored terminal fields without a downstream slot. **Excluded** gives the exact blocking reason under the structural model. A closer parameter with the same name, a cleared bit, an explicit disable or absence of a scene role blocks an individual path. Other paths to that texture can remain applicable. Use **All material fields** for direct source occurrences and the sector views for world usage. This is a material and variant index. Script-created consumers and runtime replacements require separate evidence.

The independent forward comparison is specific to the direct texture control. It starts from the stored choices and compiled components, tests the original material entries, mask and render headers, then compares template identity, route, slot, owner and byte offset. Additional synthetic tests exercise inherited shadowing, provider conflicts, disabled components, unknown masks, missing links and cycles.

## Five deeper studies

### 1. Material provider precedence

Compare all 44 IDs (`artifacts/Selection.html#view=materials`) · Machine evidence (`planning/selection-materials.json`)

The new scan accounts for 4,564,153 stored material fields in 2.5 and 4,565,343 in 2.51. It distinguishes embedded references, equal payloads, competing copies and missing first parents.

| Parent category | 2.5 | 2.51 |
|---|---:|---:|
| External references with one distinct payload | 891,405 | 891,889 |
| Embedded parent | 326 | 326 |
| Differing copies | 8,956 | 8,958 |
| Missing provider | 477 | 477 |
| Total | 901,164 | 901,650 |

Another 123 references per build point to the disputed IDs through other material fields. Across all disputed references, 6,772 have one matching copy in the caller's archive and 37 have multiple copies there. The remaining 2,270 and 2,272 have no matching copy in that archive. An archive-local rule cannot decide the full population.

Search for `cyberware__03.mi` to see why the full depot identity matters. Expand a result and compare archive names, rows, differing values and byte offsets. The child repeats every differing name on 2,153 references per stock, and repeats some on 74. The reader preserves both competing copies and the parameters that may survive a nearer override. It never treats the archive's numeric ID or query order as engine priority.

### 2. Equipment definitions

Inspect equipment (`artifacts/EquipmentSelection.html`) · [Methods](SELECTION_EQUIPMENT.md) · JSON (`planning/selection-equipment.json`)

The base and EP1 caches were parsed separately for each build, including all 12,883,596 flat-directory entries across the four files. All 19 compiled slot IDs have actual attachment records. The missing name from the earlier audit, `147178870363`, maps to `AttachmentSlots.PanamVehicleTurret`. It supplies entity slot `turret` and both compiled uses reach `turret_neck`. The 25 parameters that omit a slot ID remain separate.

The EP1 data contains 40,475 and 40,489 equipment paths respectively. Every path has item and slot records. The 2.51 data has 20,930 paths with equip or unequip conditions. Base-only data has 28,440 and 28,454 paths. Counting editions independently avoids adding overlapping caches. Seven Caliburn parameter uses and 20 EP1 loot uses over 14 IDs remain unconfirmed. A recorded condition does not establish its live value.

### 3. Animation priority

Inspect animation selection (`artifacts/AnimationSelection.html`) · [Methods](SELECTION_ANIMATION.md) · JSON (`planning/selection-animation.json`)

The scan reads 146,928 and 146,982 physical animation entries in 14,028 and 14,036 sets. There are 5,722 and 5,735 competing same-rig, same-name groups. Of these, 3,600 occur together on at least one assignment list in each build. Across 487 comparable contexts, 32 have differing priorities. Three have disjoint numeric values. Twelve order reversals involve repeated slots.

Oda's authored mantis set lacks all nine required jump names. Two sets on the same rig contain them. All 155 matched compiled navigation positions use the relaxed set at stored priority 90. The SMG set has priority 100. A highest-number rule alone fails this comparison. The relaxed assignment also names `OdaCybMalfunctionWrapper`. Its runtime activation remains unverified.

### 4. Host-dependent skeletons

Inspect hosts (`artifacts/RigSelection.html`) · [Methods](SELECTION_RIGS.md) · JSON (`planning/selection-rigs.json`)

All 972,228 physical component routes across both builds led to 3,998,117 host checks. Of 1,205 previously context-dependent routes per build, 1,006 have complete weighted-name coverage on every individual host and 199 only on some. The animation-set rig link supplies all weighted names for 5,593 additional routes per build. The remaining ten such paths use Evelyn's coat fur shadow mesh and lack four shoulder joints. Omitted bindings, ambiguous edges, unverified weights and unavailable rigs retain separate classifications. Bone names do not establish deformation.

### 5. Visibility

Compare visibility (`artifacts/Selection.html#view=visibility`) · Component flags (`planning/selection-visibility.json`) · World owners (`planning/selection-world.json`) · Shadow modes (`planning/selection-shadow.json`)

The component scan checks every material slot and retains the chunk's scene, shadow and LOD flags. Ordinal comparison requires equal, contiguous sequences. Exactly 435 slot occurrences on 17 matched routes per stock fail that check. In each build 164 owners explicitly set `isVisibleInGame` false. They account for 166 direct mesh fields per build.

All 1,836,256 and 1,836,260 direct sector mesh fields are compared with the presence of a shadow chunk. The owner policy can explicitly forbid a shadow even when the mesh supports it. Switch among conventional global, conventional local, ray-traced global and ray-traced local settings. Conventional and ray-traced local policies differ on 955,078 owners per stock, and global policies differ on 34. The counts represent policy evidence. A record that requests shadows may still be unloaded, culled or outside the active LOD.

## Local API and reproduction

Use `GET /api/impact` or the following local commands. The groups `applicable`, `possible`, `indirect` and `excluded` accept a depot path or unsigned decimal ID and an optional exact exposed name. Use `nextOffset` to retrieve remaining pages. Each page contains up to 30 paths. Long graph traversals fail explicitly at a cycle or the 32-layer limit.

```powershell
python.exe -m edgedb impact stock251 15813593587299879045 --group applicable --text
python.exe -m edgedb impact stock251 15813593587299879045 --group applicable --offset 30
python.exe -m edgedb impact stock25 15813593587299879045 --group indirect
python.exe -m edgedb impact stock251 3843054550470175322 --group equipment
python.exe -m edgedb impact stock251 8872699489692570524 --group sectors --offset 30
```

The combined record includes `generation`, `catalogs`, input hashes, detailed file hashes and limits. Retain unsigned IDs as strings. The new private indexes under `.local/structures` include `precedence.sqlite`, `visibility.sqlite`, `world-visible.sqlite`, `selection-equipment.sqlite` and `selection-rigs.sqlite`. Keep the rig reader's local folder and equipment reader's four data bundles alongside the HTML pages. The archived animation details are in selection-animation.json (`artifacts/selection-animation.json`).

After building the [earlier Phase 3 indexes](PHASE3.md), use the local Python, WolvenKit, Chrome, Node and Playwright environments listed in the specialist guides. The `--check` commands deliver compare-only verification; omit `--check` only when regenerating that receipt.

```powershell
python.exe tools/selection_materials.py
python.exe tools/selection_visibility.py
python.exe tools/selection_world.py
python.exe tools/selection_shadow.py
python.exe tools/selection_equipment.py
python.exe tools/selection_animation.py
python.exe tools/selection_rigs.py
python.exe tools/check_structures.py --check
python.exe tools/check_impact.py --check
python.exe tools/investigations.py
python.exe tools/phase3.py
python.exe tools/phase3_exit.py --check
python.exe tools/selection.py
python.exe tools/selection.py --check
python.exe tools/report.py
node.exe tools/build-roadmap.cjs
node.exe tools/build-roadmap.cjs --check
python.exe -m unittest discover -q
node.exe tools/check-selection.cjs
node.exe tools/check-phase3.cjs
node.exe tools/check-impact.cjs
node.exe tools/check-readers.cjs
node.exe tools/selection_equipment_check.cjs
node.exe tools/check-selection-animation.cjs
node.exe tools/check-selection-rigs.cjs
```

The exit runner checks the vendor files from the two game catalogs, verifies the structural catalog fingerprints and asserts all four conditions before publishing the result. The dashboard generator refuses stale evidence. Browser tests use a temporary local server for inspection and close it afterward. [Phase 4](PHASE4.md) extends the static evidence to gameplay conditions and scripts. Phase 3 makes no claim about live execution.
