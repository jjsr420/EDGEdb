# EDGEdb · Six checks for every missing reference

Open the EDGE reader (`artifacts/Evidence.html`) · Index and column definitions (`planning/evidence.json`) · Complete records as JSON Lines (`planning/evidence.jsonl`) · [Review classifications](CLASSIFICATIONS.md)

All 27,530 resource IDs from the verified stock PC 2.51 inventory were checked six ways. This includes the 10,341 currently marked explained: 9,315 with handling, an alternative or a compiled counterpart, and 1,026 placement origins recorded as retained metadata. The comparison build is stock 2.5. Each approach has a result on every row, including negative findings and limits. The 24 separate TweakDB record gaps are outside this population.

**The aim is to explain what a reference means and when it can matter.** Physical availability, a demonstrated branch and a visible outcome answer different questions. None of the six checks changes a game file or creates a replacement. Every statement here is based on local stock data. The reader highlights an open question per ID.

## A reporting error that hid 2,724 IDs

Open the affected group (`artifacts/Evidence.html#tag=restored`) · One concrete example (`artifacts/Evidence.html#key=depot%3A10003492020320554045`)

An actor in one version of a scene can have a valid English mapping while an actor in another version still points to the old name. The earlier report kept only revision evidence for IDs without a supplied mapping. In the example above the current scene has a direct result, and a revision has an independent comparison. The two scenes have different IDs. Both observations are now visible together.

| Independent test | IDs |
|---|---:|
| Confirmed actor comparison in the scene version database | 8,354 |
| Of those, IDs with a supplied direct mapping as well | 2,724 |
| Of those, IDs without a supplied direct mapping | 5,630 |
| Same localized target, scene stem and voice beyond the confirmed set | 30 |
| Total with the path and voice relationship | 8,384 |

All 9,592 physical comparison rows are retained, including 9,591 actor confirmations and one comparison without that confirmation. The earlier difference of 2,744 open IDs comprised 2,714 already recorded comparisons omitted from display and 30 additional matches. Ten more omitted IDs were outside the risk queue. The earlier headline therefore overstated how many relationships were new. The direct binding, any incoming actor choice, all revision rows, original source positions and path evidence now coexist.

## How to read the six checks

1. **Stored references.** The union of 26,185 external imports and 1,412 supplemental cases contains 67 overlaps. We checked every import and flag against the exact archive row, all available incoming catalog edges and compiled package uses. The 41,701 import slots bind 66,884 typed fields. A separate 6,264 archive dependency rows and 43,850 compiled uses describe overlapping references, so adding those numbers would overcount. There are 17,193 distinct direct source keys, 18,465 routes from the six selected source groups and one stored example chain for every external ID. A route of length zero means the starting set contains the key itself. The 1,026 placement-origin keys carry the `metadata` tag and the review state `explained`: no archive import requests them, and their value is stored in placement records.
2. **[Naming patterns](EVIDENCE_PATTERNS.md).** A name can reproduce a missing ID without providing a file. The study tested localized paths, versions, other languages, sibling names, formats, component labels and generated candidates. It found 147 new candidate names (`artifacts/Evidence.html#tag=hash`), including 79 for the eyebrow materials on one head mesh and 65 from name-family tests. The 12 supplied comparison slots there prevent a blanket change of body token. 413 keys (`artifacts/Evidence.html#tag=unnamed`) still have no spelling: 279 placement origins, 121 gameplay references, 4 material parents and nine meshes.
3. **[Builds and revisions](EVIDENCE_HISTORY.md).** We paired 41,614 of 41,701 current import positions one-to-one with earlier gaps. Of the 87 remaining, 73 have additional generated-sector comparisons under changed owner IDs. Only three missing IDs (`artifacts/Evidence.html#tag=prior`) had an exact 2.5 provider. The comparison includes eight controls that actually gained providers outside this population. Among 100,447 historical clip requests, 100,411 agree on line ID, clip and gender in the compared scenes. Ten IDs (`artifacts/Evidence.html#tag=clipGap`) account for the 36 differences. Name agreement cannot establish identical animation data.
4. **[Structural comparisons](EVIDENCE_STRUCTURE.md).** Of the 66,884 fields, 31,058 have a supplied sibling in the same array, 39,830 have an equal reference layout in another caller and 12,360 of those also match literal field positions. The tests overlap. Placement, material, cache and package comparisons remain separate when a key has multiple roles. A sibling is a control. Selection requires independent evidence.
5. **Selection and failure.** We replayed both scene actor arrays against the English map, preserving actor ordinal, declared slot, selected key, incoming choices, event links and revision comparisons. Separate sources describe localization loaders, atlas mode, selection gates, world companions, equipment and material references. When only a stored consumer is known, the report leaves failure behavior open. The [widget atlas trace](TRACE_INKATLAS.md) adds direct `textureAtlas` field evidence for all 67 missing `.inkatlas` IDs: 667 authored references and 512 compiled references for 61 IDs; 6 IDs occur only in authored items without a compiled buffer. The `widgetAtlas` tag covers those 67 IDs, which move to `risk` / `priority` and remain open. The [widget dependency trace](TRACE_WIDGETDEPS.md) adds direct typed field evidence for all 37 remaining missing non-atlas widget dependencies: 157 authored and 157 compiled library-item references for 36 IDs, plus one root `animationLibraryResRef` reference for one animation library. The `widgetDependency` tag covers those 37 IDs, which also move to `risk` / `priority` and remain open.
6. **Negative evidence.** None of the 27,530 keys is present among the 553,511 current provider IDs. The pass looked for stock swaps, host-local entries, executable literals and exact unaligned 64-bit occurrences in the three original caches. The base database contains 161 positions for 160 keys. The EP1 database contains 176 for 175 keys. Every position matches a typed value. The compiled script cache contains no such literal. Two world IDs occur as executable literals. Two stock swap sources lead to absent destinations. Seventeen IDs have host-local entries to examine. These checks cannot exclude dynamic requests or prove author intent.

## When another actor selects the missing file

The replay covers 23,342 actor bindings. A supplied English map result accounts for 8,002. Three more requests reach absent nonzero map destinations. Of 15,337 map misses, the local index selects the same absent key 11,991 times and a different absent key 3,109 times. Another 236 indices are outside the array. One points to another actor’s supplied set. These alternatives sum to 23,342. The replay models the observed selector and stored ordering. No scene was executed.

There are 15,103 selections of 10,929 distinct absent keys. At least one selecting actor has a dialogue or persistent choice link for 8,037 of those IDs. Among 542 IDs covered on their original bindings (`artifacts/Evidence.html#tag=both`) another actor still selects the absent key. That actor has a linked event for 313 IDs (`artifacts/Evidence.html#tag=bothEvent`). This is stronger evidence of possible demand than the original field alone.

| Incoming catalog links to the requesting scene | Selections of an absent key | Selections with an event | Distinct IDs with an event |
|---|---:|---:|---:|
| Only scene version databases | 10,987 | 8,735 | 6,598 |
| A quest phase imports the scene | 2,172 | 689 | 668 |
| Other incoming references | 1,831 | 1,273 | 971 |
| No stored incoming catalog reference | 113 | 68 | 42 |

Selections are partitioned by their scene. Distinct keys may occur in multiple groups. These figures cover all scenes involved in the replay. The [localized counterpart study](LIPSYNC_TWINS.md) used the narrower 3,952 revision scenes. A quest import and an event prove stored connections. They cannot establish activation in a particular playthrough.

For the 215 atlas texture IDs there are 220 bindings. Under the stored single-texture mode, slot zero contains a different nonzero key in 208 bindings, the same absent key in four and no first key in six. Two allow resolution choice. The empty-key fallback is different from a failed load of a nonzero key. See [atlas selection](CLASSIFY_RESOURCES.md).

The [67 missing widget atlases](TRACE_INKATLAS.md) are a separate set from those 215 `.xbm` texture IDs. Their `widgetAtlas` evidence tag records direct references in stock `.inkwidget` library items. Root dependency slots: 196 across 134 libraries. Library items scanned: 544. Authored references: 667. Compiled references: 512 for 61 IDs. The active widget item, screen and visible outcome remain unverified.

The [37 missing non-atlas widget dependencies](TRACE_WIDGETDEPS.md) are a separate set. Their `widgetDependency` tag records direct typed fields in stock widget library items or roots: 157 authored and 157 compiled item references across 36 IDs, and one animation library only in root `animationLibraryResRef`. Root import slots: 95 across 81 owners, all flag 4 (Soft). The active screen and visible outcome remain unverified.

## Read and replay

The filter buttons select overlapping findings. Choose an approach and a result to inspect less common cases. Every detail page shows all six answers, original positions and a question that the data leaves open. **Save text** produces the short explanation. **Save JSON** includes all the evidence for that ID. **Save list** exports the filtered index. The existing classification reader (`artifacts/Classifications.html`) links to each ID.

From EDGEdb, these commands read the active stock251 evidence.

```powershell
python.exe -B -m edgedb evidence stock251 --key depot:10003492020320554045 --text
python.exe -B -m edgedb evidence stock251 --tag bothEvent --limit 1
python.exe -B -m edgedb evidence stock251 --method implicit --state hash_candidate --limit 2 --text
python.exe -B -m edgedb evidence stock251 --tag questEvent --limit 3 --text
```

On the local server use `/evidence` or `/api/evidence?catalog=stock251&tag=outside&limit=2`. The same query accepts `key`, `q`, `kind`, `method`, `state`, `tag`, `review`, `limit` and `offset`. Use row counts and `nextOffset` to page. IDs are strings. The index stores each line's byte offset, length including newline and SHA-256. The complete record contains `methods` with six named results, the scope of each test, flags, a remaining question and links through the typed key. Read compact arrays with the index's `columns` and `labels`. A control index belongs to its source study. Its resolved record is also included when available.

The snapshot, generation, data receipts and stock inputs must match. Run the following with `--check` to compare the saved reports without changing them. The engine study needs the three pinned fresh cache files and NumPy. The other studies reuse the corresponding local catalogs and structure indexes. The [classification guide](CLASSIFICATIONS.md) covers prerequisite studies. The historical receipt preserves its own snapshot. The public path list is outside all six checks.

```powershell
python.exe -B tools/classify_anims.py --check
python.exe -B tools/lipsync_twins.py --check
python.exe -B tools/trace_inkatlas.py --check
python.exe -B tools/trace_widgetdeps.py --check
python.exe -B tools/classifications.py --check
python.exe -B tools/evidence_patterns.py --check
python.exe -B tools/evidence_history.py --check
python.exe -B tools/evidence_structure.py --check
python.exe -B tools/evidence_engine.py --check
python.exe -B tools/evidence.py --check
```

Engine and caller data (`planning/evidence-engine.json`) · Historical data (`planning/evidence-history.json`) · Structural data (`planning/evidence-structure.json`) · Path data (`planning/evidence-patterns.json`) · [Publication code](../tools/evidence.py)
