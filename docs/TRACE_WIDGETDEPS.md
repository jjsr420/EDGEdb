# EDGEdb · Widget dependencies

Open the EDGE reader (`artifacts/WidgetDeps.html`) · Evidence for all 37 IDs (`planning/trace-widgetdeps.json`) · [Resource classification](CLASSIFY_RESOURCES.md) · [Replay tool](../tools/trace_widgetdeps.py)

**All 37 missing non-atlas widget dependencies are directly requested by typed fields in stock widget packages.** The earlier root import review knew only that a widget library indexed each dependency. The package contents now show the requesting widget field, object type and byte offset. The 37 IDs move from `unexplained` to `risk` / `priority` and remain open. No provider is added and no redirect is applied. The open resource count stays 17,189.

The 67 missing `.inkatlas` IDs are a separate set, covered by the [widget atlas trace](TRACE_INKATLAS.md).

## Selection rule

The group is the output of `edgedb/widgetdeps.py:select_keys` on the saved fresh 2.51 missing resources and the `classify-imports` trace. An ID enters the group when:

- the missing resource kind is not `inkatlas`;
- at least one root import slot belongs to an owner whose path ends in `.inkwidget`;
- that slot has a binding to `inkWidgetLibraryResource.externalDependenciesForInternalItems[]` or `inkWidgetLibraryResource.animationLibraryResRef`.

All root import slots of a selected ID stay in the group, including companion slots owned by `.inkanim` files. The rule keeps every non-atlas widget-library dependency already indexed by a widget root and adds no ID without a direct widget root binding.

One included ID has a different earlier review reason. `depot:6563618645903929974` (`fortuneteller_glitches_v01.bk2`) was described only as “A UI definition lists this resource...” rather than as a widget-library dependency. Its `fortune_teller_animated_noadvertisment.inkwidget` root matches the rule above, so it belongs to this group and brings its companion `.inkanim` root evidence with it.

## Evidence map

| Evidence | Count | Detail |
|---|---:|---|
| Missing widget dependencies | 37 | 26 `.bk2`, 6 `.inkstyle`, 3 `.inkshapecollection`, 1 tooltip library and 1 `.inkanim`. |
| Root owners | 81 | 80 `.inkwidget` libraries and one `.inkanim` animation root. |
| Root import slots | 95 | Every slot uses import flag 4 (Soft). |
| Root field references | 96 | 90 `externalDependenciesForInternalItems[]` entries and 6 typed root fields. |
| Widget libraries scanned | 80 | All root `.inkwidget` owners of the 37 targets. |
| Library items scanned | 199 | Every item has a compiled `packageData` buffer. |
| Items with target references | 93 | 157 authored and 157 compiled item references. |
| IDs with item references | 36 | Equal authored and compiled target counts for every item. |
| IDs with only a root typed field | 1 | `contra_animations.inkanim` occurs in `animationLibraryResRef`. |

All 37 IDs have at least one direct typed field reference. The root `externalDependenciesForInternalItems[]` entries use type `raRef:CResource` and flag 4 (Soft). Soft status alone does not prove runtime demand, optionality or a fallback. The risk flag rests on the decoded direct field consumers, not on the import flag.

### Direct fields

| Field owner | Type | Authored | Compiled | Where |
|---|---|---:|---:|---|
| `inkVideoWidget.videoResource` | `raRef:Bink` | 67 | 67 | Library items |
| `inkStyleResourceWrapper.styleResource` | `raRef:inkStyleResource` | 41 | 41 | Library items |
| `inkShapeWidget.shapeResource` | `rRef:inkShapeCollectionResource` | 41 | 41 | Library items |
| `inkDexLimoGameController.videoPath.resource` | `raRef:CResource` | 4 | 4 | Library items |
| `inkVideoSequenceController.videoSequence[k].videoResource` | `raRef:Bink` | 2 | 2 | Library items |
| `inkLanguageSpecificVideoController.specificVideoForLanguage` | `raRef:Bink` | 1 | 1 | Library items |
| `gameuiTooltipsManager.TooltipsLibrary.resource` | `raRef:CResource` | 1 | 1 | Library items |
| `inkanimPlayVideoEvent.videoResource` | `raRef:Bink` | 5 | 0 | `.inkanim` root only |
| `inkWidgetLibraryResource.animationLibraryResRef` | `raRef:inkanimAnimationLibraryResource` | 1 | 0 | `.inkwidget` root only |

The item totals reconcile to 157 authored and 157 compiled references across 36 IDs. The six typed root references cover five IDs: four Fortune Teller glitch videos add five `inkanimPlayVideoEvent.videoResource` references, and `contra_animations.inkanim` adds one root `animationLibraryResRef` reference.

## Examples

`depot:15915942748171294465`, `base\movies\white.bk2`:

1. It has 44 `inkVideoWidget.videoResource` references across 44 library items in 42 widget libraries.
2. Every authored item reference has a matching compiled REDpackage reference.
3. Examples include `tv_ui.inkwidget`, `lcdscreen.inkwidget` and `apartment_screen_10x1.inkwidget`.

`depot:6563618645903929974`, `base\gameplay\gui\world\adverts\fortune_teller\fortuneteller_glitches_v01.bk2`:

1. `fortune_teller_animated_noadvertisment.inkwidget` item 1 (`fortune_teller_front_3x4`) contains a direct `inkVideoWidget.videoResource` reference.
2. The companion `fortune_teller_animated_animations.inkanim` root stores two `inkanimPlayVideoEvent.videoResource` references at objects 310 and 320.
3. The root library also indexes the video once in `externalDependenciesForInternalItems[3]`. All three root references use flag 4 (Soft).

`depot:15958412125609460716`, `base\gameplay\gui\world\arcade_games\contra\contra_animations.inkanim`:

1. `panzer_minigame.inkwidget` stores one authored root reference at byte 32906 in `inkWidgetLibraryResource.animationLibraryResRef`, type `raRef:inkanimAnimationLibraryResource`.
2. No library item contains a reference to this animation library.

## What is proved and what stays open

- Every missing ID has a direct typed field reference, the requesting root file, the object type, the field name and the byte offset. The exact requested paths are still absent from the stock provider table.
- The original existing evidence remains: all 37 have an explicit import and the same request state in the history check. The naming-pattern study finds no ID-reproducing candidate spelling (32 `no_peer`, 3 `single_peer`, 1 `other_format` and 1 `ambiguous`). No supplied provider or automatic substitution is established.
- All 199 library items have a compiled buffer, and authored and compiled target reference counts agree for every item. One compiled item buffer (`bunker_minigame_reusebckp.inkwidget`, item 0) lists an extra supplied import (`hacking_minigame_style.inkstyle`) that the inline package does not list. The target reference counts and path still agree.
- Flag 4 is the Soft flag for an asynchronous reference. Soft status alone does not prove optional handling or a fallback. The risk flag rests on the decoded direct field consumers.
- A missing target is a concrete static exposure, but it does not show a visible failure, a crash, a particular active screen or a selected widget item. Those outcomes remain unverified.
- The authored decoder leaves 376 `LocalizationString` fields opaque in 41 library items. All target references are in decoded typed fields with the types listed above.

## Classification and evidence changes

The 37 IDs now have flags `['missing', 'risk']`, primary state `risk` and review state `priority`. Their reasons state the direct field references, the authored and compiled counts and the requirement that the referencing widget item or library and active screen load. No ID was closed or removed from the open queue.

| Measure | Before | After |
|---|---:|---:|
| Resource primary `risk` | 16,331 | 16,368 |
| Resource primary `unexplained` | 858 | 821 |
| Resource review `priority` | 12,292 | 12,329 |
| Resource open queue | 17,189 | 17,189 |
| TweakDB open queue | 19 | 19 |
| Total open IDs | 17,208 | 17,208 |

The evidence index adds the `widgetDependency` tag to the same 37 IDs. This tag is separate from `widgetAtlas` for the 67 `.inkatlas` IDs and `atlas` for the 215 `.xbm` texture IDs. The evidence question for these IDs is: “Which active widget item requests this resource, and what does the widget show when it is missing?”

## Reproduction and reader

Run from the project directory with the pinned stock 2.51 installation and local catalogs:

```powershell
python.exe -B tools/trace_widgetdeps.py --check
python.exe -B tools/classifications.py --check
python.exe -B tools/evidence.py --check
```

`tools/trace_widgetdeps.py` replays the 81 root owners from the pinned in-place stock reinstall at `D:\Games\Comparison251`. It validates each archive header and index against the stock `sources` table, checks each decoded block SHA-256 against the `inspections` table, walks every root field and inline CR2W package, decodes every supplied `packageData` REDpackage, and verifies each target import path, field offset, object type and import flag against the existing `classify-imports` trace. Without `--check` it writes `planning/trace-widgetdeps.json` and `artifacts/WidgetDeps.html`. The reader is offline and works directly from disk.

The JSON schema is `edgedb.trace-widgetdeps.1`. It pins three input receipts and keeps `owners`, `counts`, `compiledImportSetDiffs` and one `byID` row per widget dependency with every root, authored and compiled witness. Join rows on the full `depot:` key.
