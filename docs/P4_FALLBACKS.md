# Phase 4 · Alternatives and exclusions

The audit compares every absent gameplay resource in both editions of each stock build. The catalog names are `stock25` and `stock251`. A comparison covers the same TweakDB flat and the same array ordinal, plus any independently demonstrable selector branch. Provider presence is measured in that build's stock archive set. Switching the gameplay cache leaves that archive set unchanged.

## Results per build

| Evidence | Base | EP1 |
| --- | ---: | ---: |
| Missing IDs / occurrences | 160 / 264 | 175 / 289 |
| IDs with an owning record | 112 | 127 |
| IDs with an indexed getter call | 4 | 4 |
| Same record with a supplied template in the other edition | 0 | 2 |
| Ordered advertisement format twins / matching widget names | 7 / 44 | 8 / 52 |
| IDs excluded by the main Chimera weakspot selector | 0 | 13 |
| IDs with a supplied adjacent field / different array position | 7 / 1 | 7 / 1 |
| Proven automatic load-failure redirects | 0 | 0 |

The 48 ownerless IDs have field data, but matching their text to an absent owner cannot establish use. A native getter with no indexed script calls also cannot prove that its underlying record is unreachable.

### Where the evidence is strongest

* **Character templates.** The 88 stored fields of each `Character.NightlifeMaleBig` and `Character.ServiceSpecialistMale` agree between editions except for `entityTemplatePath`. The base templates are `base\characters\entities\citizen\citizen__nightlife_mb.ent` and `base\characters\entities\service\service__specialist_ma.ent`. EP1 supplies a different ID in each flat. These are reproducible comparison candidates. A cache override would require separate compatibility evidence. The four positive comparisons in the EP1 counters are two records times two base builds.
* **Advertisements.** Match every ordered `definitions[]` TweakDBID, follow each `libraryName`, then require that the supplied peer widget has the exact `libraryItems[].name` CName. All 52 EP1 requests match. Multiple records can share one missing ID. The named entries demonstrate available layouts. Motion and runtime selection remain unknown.
* **Chimera.** The 17 entries in `Character.main_boss_chimera.weakspots[]` all lead to supplied entity templates. Fourteen other records refer to 13 missing IDs. Those records are excluded from this particular list. Their attachment slots alone cannot establish equivalence or obsolescence.
* **Computer UI.** `DevicesUIDefinitions.Computer_3x4` selects two independent screen types. The computer getter reads the resource and returns a local string with no assignment in the function. It has no indexed incoming calls. The terminal getter returns the resource directly and has a virtual call from `SetDevicesMenu`. In 2.51 the two reads occur at byte positions 13955117 and 13955206 of the script bundle. Neither method tests for asset load failure.
* **Vehicle UI.** `InitializeWidgetStyleSheet` passes the stylesheet local to `SetStyle` without a branch. This does not establish what native style handling does with a missing asset. Similarly, the trail effects, menu and loading screen contexts, and rig list positions remain distinct authored choices.

## Physical evidence shared across both editions

**Donor animation cases.** All 114 cover rows in the supplied action database use the very same clip for `animationName` and `fallbackAnimationName`. Elsewhere 114 rows differ. The clip fallback cannot provide `cover_action.csv`. Nine finisher slots have paired body and facial animation buffers in five scenarios. For the nine absent Kerenzikov effects, 114 other animation entries share an exact rig and clip name with the SMG entries. None has an attached effect name on the inspected event chain. Set selection still matters. No donor request was cleared.

**Materials.** The 477 references to 135 absent parents yield 770 exact mesh part assignments. The route join requires the same catalog, mesh depot ID, decoded layout, mesh object and selected look. It finds one stored component route. In `citizen__youngster_ma.app`, `he_003_ma_a__young.mesh` uses the `bartender` look with `eyelashes_MAT1` at sequence zero. The parent is `depot:11617654044085747748`. All 43 alternative assignments at that position have a supplied parent. Forty-two use `eyelashes_ma_01_lod1.mi`. This is a useful inspection candidate. The component lacks an explicit mask here, and material compatibility remains open. Across all looks, 3,536 of 22,940 other assignments at the same part position have a different supplied direct parent. Assignment counts can repeat assets and include multiple physical copies.

**World.** The 1,090 exception IDs include 17 placements whose cooked companions point to meshes using an absent material parent, across 59 companion occurrences. For example, `depot:10670223766466050225` has a companion `street_trash_b.mesh` with parent `depot:5476833015040645700`. The companion is independently present. This join cannot establish the original placement identity, selected look or visibility.

## Reproduce and inspect

Run from the EDGEdb root using existing private indexes. The build stages a new isolated SQLite file and publishes the report after the database integrity check.

```powershell
python.exe tools/p4_fallbacks.py
python.exe tools/p4_fallbacks.py --check
python.exe -m unittest discover -s tests -p test_p4_fallbacks.py
```

The public summary is planning/p4-fallbacks.json. The detailed evidence remains local in `.local/structures/p4-fallbacks.sqlite`. All depot keys stay decimal strings. The reader accepts either the unsigned decimal form or its `depot:` prefix.

```python
from edgedb.p4_fallbacks import search, inspect, phase3

page = search("stock251", "ep1", "edition peer")
route = inspect("stock251", "ep1", page["rows"][0]["key"])
cover = phase3("stock251", "pilot", "628304274119368619")
material = phase3("stock251", "material", "11617654044085747748")
world = phase3("stock251", "world", "10670223766466050225")
```

`uses` and `counterparts` preserve each flat and ordinal. `alternatives` lists supplied candidates and the precise fields behind each. `selectors`, `scripts`, `arraySlots`, `atlasParts` and `branches` preserve positive and negative evidence separately. Atlas part-name coincidences alone establish no visual identity. The verifier checks all expected physical IDs, gameplay IDs, comparison counts, alternate field readbacks and stock provider counts. The audit is offline and changes no gameplay data.
