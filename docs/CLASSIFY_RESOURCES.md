# EDGEdb · Material, UI, world and other resource references

[Classification guide](CLASSIFICATIONS.md) · Offline reader (`artifacts/Classifications.html`) · Machine evidence (`planning/classify-resources.json`) · [Replay](../tools/classify_resources.py)

This study covers 3,205 external IDs and 14,148 typed bindings outside the animation and JSON groups in stock PC 2.51. Each row describes what requests that key and the evidence for selection. Keys are counted once within the study. A key can have several owners, fields or roles. The import study preserves the full list.

## What a second resource proves

| Binding | Result | Remaining question |
|---|---|---|
| Material override | 1,673 of 1,690 IDs have a supplied value for the same parameter on at least one ancestor chain. | Does a failed explicit value inherit that parameter, use a default or leave it empty? |
| Atlas texture | 203 of 215 IDs have another supplied numbered slot on at least one binding. | Which resolution and single-texture mode actually apply? |
| Appearance proxy | 418 IDs have proxy fields. The evidence counts other supplied mesh dependencies in that appearance. | Does the active representation request this proxy? |
| World | Night City and Main Menu have supplied streaming companions and block references. | Which branch consumes the original world path? |
| In-place sector | Three of the sector comparisons here have the same payload under a different stock key in the comparison evidence. | Is that key selected? Byte equality cannot answer this. |

A synchronous import paired with an archive dependency is a review signal. Specific consumers such as placed nodes, quest nodes, effect tracks, rig and workspot references can also justify review. An asynchronous entry by itself establishes only that the stored link exists. The tool preserves the relevant field names, exact parameter walks, stop reasons and examples. It never rewrites a resource key or promotes a comparison to a provider.

## Widget atlas packages

The 67 missing `.inkatlas` IDs are a separate set from the 215 `.xbm` atlas texture IDs in the table above. The [widget atlas trace](TRACE_INKATLAS.md) reads the stock `.inkwidget` library packages and finds a direct `textureAtlas` field reference for every one of the 67 IDs: 667 authored references during a scan of 544 library items across 134 widget libraries, with compiled REDpackage confirmation of 512 references for 61 IDs. The other 6 IDs occur only in authored items without a `packageData` buffer. The root library import alone did not show the requesting item. The [new evidence](TRACE_INKATLAS.md) moves these 67 IDs from `unexplained` to `risk` / `priority`; they remain open because the missing atlas has no supplied provider and no automatic replacement is established.

## Widget library dependencies

The [widget dependency trace](TRACE_WIDGETDEPS.md) covers the 37 remaining non-atlas dependencies indexed by `.inkwidget` roots. Every one has a direct typed field reference in a stock widget item or root. Thirty-six IDs have 157 authored and 157 compiled library-item references with equal per-item counts across 93 of 199 scanned items in 80 widget libraries. The other ID, `contra_animations.inkanim`, occurs only in `inkWidgetLibraryResource.animationLibraryResRef` on the `panzer_minigame.inkwidget` root. All 95 root import slots use flag 4 (Soft); Soft status alone does not prove optional handling. The 37 IDs move from `unexplained` to `risk` / `priority` and remain open because the targets have no supplied provider and no automatic fallback is established. One compiled item buffer lists an extra supplied import that the inline package does not list; target reference counts and paths still agree.

## Remaining stock gaps

The [remaining gaps trace](TRACE_REMAINING.md) accounts for all 165 resources and 5 TweakDB records left unexplained by earlier studies. 116 referenced resources have stored typed field bindings and move from `unexplained` to `risk` / `priority`: 30 `app`, 26 `scene`, 20 `mi`, 18 `bk2`, 10 `json`, 5 `res`, 3 `w2mesh`, 1 `effect`, 1 `xbm`, 1 `rig` and 1 `streamingworld`. The tool counts typed field bindings, import slots, unique host owners and physical host entries separately. The other 49 resources (48 unowned TweakDB cache flats and 1 unselected-only parent material) and 5 orphan records keep the `unexplained` label because the available stock data shows no owner, selected slot or caller.

The [appearance field trace](TRACE_APPEARANCES.md) decodes the owners of all 30 missing `.app` resources. Every one has a direct `raRef:appearanceAppearanceResource` field binding: 556 import slots across 534 owner templates (532 `entEntityTemplate` and 2 `gameuiCharacterCustomizationPreset`), 915 field bindings and 893 distinct target field bindings. The 532 entity templates contain 91,927 appearance entries; 889 target a missing `.app` and all 91,038 other entries use supplied providers. Six IDs have a stored stock caller path to an owner template: 2 streaming-sector groups reach 494 owner templates through 1,871 archive edge rows (1,276 unique occurrence rows), 3 TweakDB Character groups reach 5 owner templates through 19 resource references, and 1 main-menu preset is imported by `base\gameplay\gui\cp_2077.inkgamesettings`. The other 24 IDs occur only in 29 owner templates with no stored archive or TweakDB caller. All 30 move to `risk` / `priority` because the direct field binding is stored; owner loading and live selection remain unproven. No provider was added.

## Why an atlas can have an alternative and still be risky

The pinned executable registers the resolution byte at +0x41, the texture at +0x48, three slots at +0x98 with stride 40 bytes, and single-texture mode at +0x128. The constructor initializes the latter to true. The selection at RVA 0xbb6c55 reads the indexed key. Single-texture mode at 0xbb6d86 overrides it with slot zero.

When the fallback option is enabled and the selected key is zero, this path tries the root texture and then scans the three slots if needed. **A missing file with a nonzero key bypasses this empty-key search.** The request at 0xbb6e4f goes through 0x3583e0, 0x356500 and 0x356380. The optional content substitution precedes the source lookup. The branch at 0x3564a3 can skip cache insertion while retaining the original nonzero key. This does not demonstrate what the caller does after a failed load. See the [stock swap evidence](RE_REDIRECTS.md).

## Image and source checks

The replay checks the exact executable fingerprint, registrations, instructions and relative destinations as read-only data. It tests unaligned little-endian 64-bit literals for all 27,530 resource IDs, with a known literal as a positive control. Only two keys have matches. Night City and Main Menu together account for nine positions. `keyOffsets` contains file offsets, distinct from the relative virtual addresses above. Dynamically constructed names and IDs can be used without appearing as literals. An occurrence alone cannot prove a call.

Run `python.exe -B tools/classify_resources.py --check` from EDGEdb with the matching local indexes, existing import evidence, NumPy and the pinned fresh game executable available for reading. No game process is needed. Review [world paths](RE_WORLD_PATHS.md), [material sources](TRACE_MATERIALS.md), [widget dependencies](TRACE_WIDGETDEPS.md) and [source comparisons](SOURCE_ALTERNATIVES.md) for the earlier investigations.
