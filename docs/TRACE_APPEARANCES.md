# EDGEdb · Appearance field trace

Open the EDGE reader (`artifacts/Appearances.html`) · Evidence for all 30 IDs (`planning/trace-appearances.json`) · [Remaining gaps trace](TRACE_REMAINING.md) · [Resource classification](CLASSIFY_RESOURCES.md) · [Replay tool](../tools/trace_appearances.py)

**All 30 missing `.app` appearance resources are directly referenced by typed `raRef:appearanceAppearanceResource` fields in stock owner templates or main-menu presets.** Every ID has a stored field request, so all 30 move from `unexplained` to `risk` / `priority` under the current review rule and stay open because no provider exists. Six IDs also have a stored stock path to an owner template. The other 24 occur only in owner templates with no stored archive or TweakDB caller; for those 24, stored direct-field exposure is the only evidence and owner loading remains unproven.

## Summary

| Measure | Count |
|---|---:|
| Missing `.app` IDs | 30 |
| Import slots | 556 |
| Unique owner templates | 534 |
| Physical provider copies | 556 |
| Typed field bindings | 915 |
| Distinct target field bindings | 893 |
| Import slots with flag 4 (Soft) | 556 |
| Owner templates with a stored path | 499 |
| Owner templates with no stored path | 35 |

Owner templates are 532 `entEntityTemplate` objects and 2 `gameuiCharacterCustomizationPreset` objects. The 532 entity templates contain 91,927 appearance entries: 889 entries target a missing `.app`, and all 91,038 other entries use a supplied `.app` provider. Of those owner templates, 33 have every appearance entry pointing to the missing target, 499 have a partial match and 2 presets have no appearance array.

## Exposure classes

| Class | IDs | Meaning |
|---|---:|---|
| `world-sector` | 2 | Entity templates are imported by streaming sector files. |
| `tweakdb-character` | 3 | Entity templates are directly referenced by TweakDB Character records. |
| `menu-preset` | 1 | Main-menu character customization presets are imported by `base\gameplay\gui\cp_2077.inkgamesettings`. |
| `unreferenced` | 24 | Owner templates have no stored archive edge and no TweakDB reference; only the direct field binding is present. |

The `risk` class follows the current review rule: a stored typed field reference marks a concrete stored exposure. It does not prove that an unreferenced owner template loads or that the selected variant runs.

Selected checks:

- **`ma_mq_001_01_scorpion_corpse` (`depot:10238372031910139762`, `world-sector`).** 513 import slots across 491 owner templates, with 88,855 appearance entries. The target occurs at index 17 in all 491 matching templates as one of 491 matching entries; 490 of the 491 templates have incoming streaming-sector edges (1,776 stored edge rows, 1,203 unique occurrence rows). One owner template is unreachable.
- **`wa_generic_passenger_08_corpse` (`depot:11412616981788400391`, `world-sector`).** 2 owner templates, 258 appearance entries, 2 matching entries at index 78. Both templates have incoming streaming-sector edges (93 edge rows, 71 unique occurrence rows).
- **`demo_player_ma` (`depot:13115559139177659881`, `tweakdb-character`).** 5 owner templates, 22 appearance entries, 5 matching entries across indices 0 and 1. Two owner templates have 6 TweakDB resource references; the other three have no stored caller.
- **`demo_player_wa` (`depot:16047072151977215027`, `tweakdb-character`).** 3 owner templates, 4 appearance entries, 3 matching entries at index 0. Two owner templates have 8 TweakDB resource references.
- **`q108_kerry` (`depot:6432206449474091277`, `tweakdb-character`).** 2 owner templates, 2 matching entries at index 0. One template has 5 TweakDB resource references across three Character records; the other is unreachable.
- **`h0_000_basehead_anim_component.app` (`depot:480426455955526164`, `menu-preset`).** Two `gameuiCharacterCustomizationPreset` presets (`default_female.ccstate` and `default_male.ccstate`) each hold two `headGroups[0/3].customization[0].resource` fields. Both presets are imported by `base\gameplay\gui\cp_2077.inkgamesettings`. The exact settings path occurs once in `Cyberpunk2077.exe` at byte offset 72,617,800 (UTF-8).
- **Unreferenced apps (24 IDs).** 29 owner templates and 29 import slots hold 386 field bindings across 2,786 appearance entries. No stored archive edge and no TweakDB reference reaches any of those owner templates. No stored caller path exists for these 24 IDs.

Across all 30 IDs, 1,871 incoming archive edge rows (1,276 unique occurrence rows) reach 494 owner templates, and 19 TweakDB resource references reach 5 owner templates. No direct TweakDB reference to any of the 30 `.app` keys was found.

## Negative checks

- **TweakDB caches.** The pinned base and EP1 caches were scanned for `TweakDBID` and `raRef:CResource` fields. All 19 owner references use verified value offsets and directory field names; no `.app` target key appears directly.
- **Script and executable literals.** All 564 unique `.app` and owner-template basenames were searched in printable UTF-8 and UTF-16LE runs of `r6/cache/final.redscripts` and `bin/x64/Cyberpunk2077.exe`. No path literal matched. The main-menu settings path is the only positive control and occurs once in the executable.
- **Companion entries.** Every appearance entry in a matching entity template that does not use the missing target resolves to a supplied `.app` provider. No missing companion is hidden in those templates.

## Method and replay

`tools/trace_appearances.py` reads only the pinned in-place stock reinstall and saved indexes. It validates the stock snapshot, the fresh import inventory, all 556 provider rows and decoded block hashes, then pairs every import slot with the field bindings from `planning/classify-imports.json`. It decodes the owner object, checks the appearance array and preset fields, resolves every appearance entry to its import, verifies companion providers, queries incoming archive edges and TweakDB references, and runs the literal checks. It does not edit a game file or choose a substitute.

The output schema is `edgedb.trace-appearances.1`. Each `byID` row stores the class, counts, root types, matching indices and names, TweakDB records, every owner template with its reachability and incoming sources, and every field witness.

```powershell
python.exe -B tools/trace_appearances.py --check
python.exe -B tools/trace_remaining.py --check
python.exe -B tools/classifications.py --check
python.exe -B tools/evidence.py --check
python.exe -B -m unittest tests/test_trace_appearances.py tests/test_remaining_traces.py tests/test_classification.py tests/test_evidence.py -v
```

## Limits

The Soft import flag does not prove optional handling or a fallback. The trace records stored references and negative reachability evidence, not live behavior. Active owners, runtime activation, the selected appearance variant and the visible outcome remain unverified. No redirect exists. For the 24 unreferenced IDs, no stored caller path to the owner templates is present in the stock evidence.
