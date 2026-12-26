# EDGEdb · Widget texture atlas references

Open the EDGE reader (`artifacts/InkAtlas.html`) · Evidence for all 67 IDs (`planning/trace-inkatlas.json`) · [Resource classification](CLASSIFY_RESOURCES.md) · [Replay tool](../tools/trace_inkatlas.py)

**All 67 missing `.inkatlas` IDs are directly requested by stock widget library items.** The earlier root import review knew only that a library indexed the dependency. The package contents now show the requesting object, the exact `textureAtlas` field and the byte offset. The 67 IDs move from `unexplained` to `risk` / `priority` and remain open. No provider is added and no redirect is applied. The open resource count stays 17,189.

## Evidence map

| Evidence | Count | Detail |
|---|---:|---|
| Missing `.inkatlas` IDs | 67 | All have `kind='inkatlas'` and are shared with the 2.5 comparison. |
| Root library packages | 134 | Distinct `.inkwidget` library IDs. They provide 196 `externalDependenciesForInternalItems[]` slots, all with import flag 4 (Soft). |
| Library items scanned | 544 | Every item in the 134 library packages. |
| Items with a compiled buffer | 528 | Items with a `libraryItems[i].packageData` buffer. |
| Items without a compiled buffer | 16 | Inline authored packages only. They include 11 items that reference seven missing atlases and five items that do not. |
| Authored `textureAtlas` references | 667 | Every missing atlas has at least one authored reference. |
| Compiled `textureAtlas` references | 512 | 61 IDs. Per-item authored and compiled counts agree for all 528 items with a buffer. |
| Authored-only item references | 155 | References in the 11 items that have no `packageData` buffer. |

The field type is `raRef:inkTextureAtlas` for every reference, so the import flag 4 (Soft) is expected. That flag does not establish runtime demand or a fallback. The widget types are:

| Widget type | Authored | Compiled |
|---|---:|---:|
| `inkImageWidget` | 650 | 495 |
| `inkLinePatternWidget` | 16 | 16 |
| `inkMaskWidget` | 1 | 1 |

The root `externalDependenciesForInternalItems[]` array and the inline authored item packages both name the missing path. The compiled `packageData` buffers provide an independent second form for 61 IDs. For every library item with a buffer, the authored and compiled reference counters agree; the import path sets also agree. The tool checks each root import path, flag, decoded field offset and import index against the existing `classify-imports` trace.

### Six IDs with no compiled reference

| Missing ID | Requested path | Requesting widget library | Items | Authored references |
|---|---|---|---:|---:|
| `depot:12174221568656759028` | `base\gameplay\gui\widgets\vehicle\mizutani\shion_even_newer.inkatlas` | `mizutani_shion_nomad.inkwidget` | 1 | 1 |
| `depot:12394874706962563766` | `base\gameplay\gui\widgets\vehicle\archer\archer_quartz_nomad_layout.inkatlas` | `quartz_nomad_ui.inkwidget` | 1 | 1 |
| `depot:13653973444725102524` | `base\gameplay\gui\widgets\vehicle\resources.inkatlas` | `fluff.inkwidget` | 5 | 93 |
| `depot:14511503222836033658` | `base\gameplay\gui\widgets\scanning\atlas_scanner_assets.inkatlas` | `artist_test_area_k.inkwidget` | 1 | 57 |
| `depot:2740412866640637173` | `base\gameplay\gui\widgets\vehicle\thorton_all\thorton_galena_nomad_template.inkatlas` | `galena_nomad_ui.inkwidget` | 1 | 1 |
| `depot:3427764469561510608` | `base\gameplay\gui\widgets\vehicle\bratsk\zeya_layout_texture.inkatlas` | `zeya_interior_ui.inkwidget` | 1 | 1 |

A seventh ID, `depot:4960728640264828822` (`base\gameplay\gui\widgets\vehicle\v_standard2_thorton_galena\thrton.inkatlas`), has one authored-only item reference. Its other six authored references match six compiled references in items with a buffer. It belongs to the dual-form group. The 155 authored-only references cover seven distinct atlas IDs.

## Examples

`depot:10427689374557874026`, `base\movies\arcade\run_and_gun_bkgrnd_spritesheet.inkatlas`:

1. The library `depot:7388084478829102926`, `base\gameplay\gui\world\arcade_games\shooter\old\shooter.inkwidget`, stores the atlas at root import 0, offset 722, in field `externalDependenciesForInternalItems[0]` at byte 13088 with flag 4 (Soft).
2. Library item 1 (`Platform`) contains an `inkImageWidget` at authored object 4 (offset 1521) whose `textureAtlas` field selects the missing atlas. Two more items, `Fence` and `Tile`, do the same.
3. The compiled package confirms three references at compiled objects 7 (`Platform`), 5 (`Fence`) and 5 (`Tile`), with equal per-item counts.

`depot:13653973444725102524`, `base\gameplay\gui\widgets\vehicle\resources.inkatlas`:

1. `fluff.inkwidget` references it in five items: `Root`, `3D_effect_hexagons01`, `scrolling_H_graphYELLOW`, `scrolling_H_graph1` and `scaling_V_bars02`.
2. All 93 references are in authored `inkImageWidget.textureAtlas` fields.
3. The five items have no `packageData` buffer, so no compiled form exists for these references.

## What is proved and what stays open

- Every missing ID has a direct field request, a resolving root import slot, and a decoded field location. The root slot alone was not enough for the old `unexplained` state.
- The exact requested paths are still absent from the stock provider table. The naming-pattern study finds no ID-reproducing candidate spelling for any of the 67 IDs. Its published states are 54 `no_peer`, 8 `single_peer`, 3 `other_format` and 2 `ambiguous`. Of the 8 `single_peer` rows, 6 list one distinct tested peer and 2 list several (2 and 5) because other pattern rules also hit. The 3 `other_format` rows each list one peer with another extension at the same path stem; the 2 `ambiguous` rows list 5 and 2 same-filename peers. None of those peers reproduces the requested ID, and no automatic substitution is established.
- Import flag 4 is the Soft flag for an asynchronous `raRef` field. Soft status alone does not prove runtime demand, optionality or a fallback. The risk flag rests on the decoded direct `textureAtlas` field consumers, not on the import flag.
- A second atlas or an automatic fallback is not established. A missing `textureAtlas` reference is a concrete static exposure, but it does not show a crash, a visible failure or a particular active screen.
- The active screen, the selected library item and runtime visibility remain unverified. All 67 IDs are also absent in 2.5, so this is not a new regression introduced between the two compared builds.
- The authored decoder leaves 1,096 `LocalizationString` fields opaque in 78 library items. All found atlas references are in decoded `textureAtlas` fields with type `raRef:inkTextureAtlas`.

## Classification and evidence changes

The 67 IDs now have flags `['missing', 'risk']`, primary state `risk` and review state `priority`. Their reasons state the direct `textureAtlas` references, the authored and compiled counts and the requirement that the referencing widget item and active screen load. No ID was closed or removed from the open queue.

| Measure | Before | After |
|---|---:|---:|
| Resource primary `risk` | 16,264 | 16,331 |
| Resource primary `unexplained` | 925 | 858 |
| Resource review `priority` | 12,225 | 12,292 |
| Resource open queue | 17,189 | 17,189 |
| TweakDB open queue | 19 | 19 |
| Total open IDs | 17,208 | 17,208 |

The evidence index adds the `widgetAtlas` tag to the same 67 IDs. This tag is separate from the `atlas` tag, which covers 215 `.xbm` texture IDs in material and resource bindings. The evidence question for these IDs is: “Which active widget item requests this atlas, and what does the item show when the atlas is missing?”

## Reproduction and reader

Run from the project directory with the pinned stock 2.51 installation and local catalogs:

```powershell
python.exe -B tools/trace_inkatlas.py --check
python.exe -B tools/classifications.py --check
python.exe -B tools/evidence.py --check
```

`tools/trace_inkatlas.py` replays the 134 widget libraries from the pinned in-place stock reinstall at `D:\Games\Comparison251`. It validates each archive header and index against the stock `sources` table, checks each decoded block SHA-256 against the `inspections` table, walks every root field and inline CR2W package, and decodes every supplied `packageData` REDpackage. Without `--check` it writes `planning/trace-inkatlas.json` and `artifacts/InkAtlas.html`. The reader is offline and works directly from disk.

The JSON schema is `edgedb.trace-inkatlas.1`. It pins the three input receipts and keeps `owners`, `counts` and one `byID` row per atlas with every root slot, authored witness and compiled witness. Join rows on the full `depot:` key.
