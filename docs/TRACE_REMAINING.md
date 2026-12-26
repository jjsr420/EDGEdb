# EDGEdb · Remaining stock gaps trace

Open the EDGE reader (`artifacts/RemainingTrace.html`) · Evidence for all 170 items (`planning/trace-remaining.json`) · [Resource classification](CLASSIFY_RESOURCES.md) · [Replay tool](../tools/trace_remaining.py)

**The 165 stock 2.51 resources and 5 TweakDB records left unexplained by earlier studies are now traced individually.** Of the 165 resources, 116 have a stored typed field binding in stock data. They move from `unexplained` to `risk` / `priority` and remain open. The other 49 resources and all 5 records keep `unexplained` because the available stock data shows no owner, no selected slot or no caller. No provider was added and no redirect was applied.

## Result

| Result | Resources | Records | Classification |
|---|---:|---:|---|
| Referenced resource with stored typed field bindings | 116 | — | `missing` + `risk` / `priority` |
| Unowned TweakDB cache flat | 48 | — | `missing` + `unexplained` |
| Unselected-only parent material | 1 | — | `missing` + `unexplained` |
| Orphan TweakDB record candidate | — | 5 | `unexplained` |
| **Total traced** | **165** | **5** | |

The 116 referenced resources cover 11 kinds: `app` 30, `scene` 26, `mi` 20, `bk2` 18, `json` 10, `res` 5, `w2mesh` 3, `effect` 1, `xbm` 1, `rig` 1 and `streamingworld` 1. Each referenced row records the number of typed field bindings, import slots, unique logical host owners and physical host entries, plus its roles and reachability groups. A binding count is not a file count: one app ID has 513 field bindings in 513 import slots across 491 host owners.

The 30 missing `.app` resources are also covered by the deeper [appearance field trace](TRACE_APPEARANCES.md). It decodes every referenced owner template and records which of them have a stored caller path. For the 24 unreferenced app IDs, stored direct-field exposure is the only evidence and owner loading remains unproven.

## What stays unexplained

- **48 unowned TweakDB cache flats.** The value survives in the pinned base and EP1 caches, but no record owns a field that requests the key. Cache reference trace (`planning/trace-cache-refs.json`) records each flat and its upstream reason.
- **1 unselected-only parent material.** The parent value is stored in mesh material slots, but no selected material slot uses it. Parent material trace (`planning/trace-parent-materials.json`) records the negative selection evidence.
- **5 orphan TweakDB records.** `Character.CPO_Enemy_Items_Base`, `Character.CPO_Enemy_Nue_Inventory`, `Character.CPO_Enemy_Lexington_Inventory`, `Character.CPO_Enemy_Tactician_Inventory` and `Character.CPO_Enemy_Copperhead_Inventory` have fields in both cache editions, but no listed record reaches them. Their effective runtime class and caller remain unproven.

These 54 items remain in the unexplained queues. Missing providers stay missing.

## Method and replay

`tools/trace_remaining.py` rebuilds the 165-resource and 5-record population from the pinned upstream JSON receipts without reading `planning/classifications.json`, so the split remains acyclic. It then derives each referenced row from `planning/classify-imports.json`: it sums typed field bindings from every import slot, counts unique logical host owners by owner key, counts physical host entries by `(sid, ordinal)`, and uses the stored roles and reachability groups. Unowned cache, parent and orphan record rows copy the verified counts and reasons from their source studies.

The output schema is `edgedb.trace-remaining.1`. `byID` holds the 165 resources and `recordsByID` holds the 5 records. Join on the full `depot:` key or the typed `tdb:` record key.

```powershell
python.exe -B tools/trace_remaining.py --check
python.exe -B tools/trace_appearances.py --check
python.exe -B tools/classifications.py --check
python.exe -B tools/evidence.py --check
python.exe -B -m unittest tests/test_remaining_traces.py tests/test_trace_appearances.py tests/test_classification.py tests/test_evidence.py -v
node tools/check-remaining.cjs
```

## Limits

A stored typed field binding proves a request in the authored data. It does not prove that an owner is active, that a selected variant runs or that a failed load produces a visible result. The 116 referenced IDs remain open because their providers are absent and no automatic replacement is established. The 49 resources and 5 records in the unexplained queues have no stronger classification in the available stock evidence.
