# Where the missing material parents are used

Both stock builds contain the same **135 missing material parent IDs** identified by the [input comparison](CLOSE_MATERIALS.md). The new trace finds 127 on stored mesh appearances and one more on particle emitters. Three IDs occur only on material entries that no stored appearance selects. The remaining four occur only on standalone instances with no incoming stock edges. No replacement material or live rendering result is established.

## Follow the 477 child references

| Child reference in each build | Count | Evidence |
| --- | ---: | --- |
| Assigned to an appearance | 449 | 373 in mesh files, 41 in cooked prefabs and 35 in entity templates |
| Absent from all stored looks on its mesh | 16 | Every slot matched another named entry. No render name selects the unused entry. |
| Unbound proxy | 2 | Unnamed entry and unmatched slot on airport proxy meshes |
| Local particle material | 3 | Three emitters in the same placed fire effect |
| Standalone material | 7 | Four resource IDs across seven physical providers, with no incoming stock edge |

A parent can occur on both assigned and unselected children. The missing parent of `eyelashes_MAT1` has both cases. The machine report (`planning/trace-materials.json`) preserves these counts in `parentStates` and separates physical sources by archive ID and ordinal in `uses`.

## Check the geometry

The 449 children reach **770 appearance slots on 423 physical render chunks**. The tool verifies the source headers, reads the actual render buffers, and checks all 887,245 triangle index triples once per physical chunk. All refer to three different in-range vertex indices. This establishes index validity. Coincident positions, screen coverage and visible output remain untested.

Each appearance must have exactly the same number of consecutive slots as the mesh has chunks. Each slot must resolve by name to the specific material entry on that mesh. The trace checks the render offset, scene flags and level of detail against the visibility index. All 770 slots have a scene flag. An explicit index offset is present for 330. For 439 the first chunk exactly fills the space before the next offset or the buffer end. One more first chunk uses the same zero-origin interpretation with two bytes of alignment. The report labels that case separately.

Only 118 assigned slots have a stored render material name. In 116 cases it agrees with the appearance. Two disagree.

| Asset | Appearance slot | Render header |
| --- | --- | --- |
| `ld_dead_body.w2mesh` | orange | pbr_body |
| `half_sphere_red.w2mesh` | red | ld_colour_code_orange |

Both names and byte offsets remain visible. The static evidence does not establish engine priority.

## Which callers choose these materials?

Two compiled component records name affected looks in both builds. The reader checks the mesh, name and field offsets in the compiled component index. Neither record supplies a chunk mask or an enable flag.

* The skinned mesh in `citizen__youngster_ma.app` selects the bartender look at byte 6526. Chunk 0 uses `eyelashes_MAT1` with 436 index triples.
* The physical destruction component in `window_generic_w150_a_glass_yellow_dst.ent` selects yellow at byte 1534. Embedded mesh chunk 2 uses `L_1_D_int_yellow` with 2,462 index triples.

Among routes with no named look, 106 distinct component routes reach meshes where all stored looks include an affected entry and no explicit disable is present. Another 15 have an explicit disable. No named sector selector picks an affected slot. A further 217 pairs of child references and sector references lack a look and only some stored appearances select the affected entry. The report does not choose a default appearance.

Three `localMaterialInstance` handles lead to the missing shader `balckbodyradiation_v2.mt`. The spelling is retained as stored. The embedded particle system links through the effect track to a world effect node in `exterior_-33_-42_0_0.streamingsector`. Version 2.5 has node 928 and placement record 3295. Version 2.51 has node 950 and placement record 3354. All three emitters also record a separate generic material. No fallback or substitution is assumed.

## Reproduce offline

Run from EDGEdb with the pinned indexes and the two stock archive sets available. The check reads the evidence again without replacing the report.

```powershell
python.exe tools/trace_materials.py
python.exe tools/trace_materials.py --check
python.exe -m unittest discover -s tests -p test_trace_materials.py
```
