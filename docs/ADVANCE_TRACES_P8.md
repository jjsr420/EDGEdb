# EDGEdb · Mesh/Cache/Parent Traces, Animation Exposure Tiers & P8.1 Schema

**Stock PC 2.51 only · Offline · No live run authorized**

This document records the three advancement workstreams integrated after the widget dependency trace. Every existing provider gap remains open; no substitution or redirect was invented.

## 1. Previously unexplained `mesh`, `cache` and `parent` traces

| Study | Generator | Reader | Planning JSON | Traced IDs | Moved to `risk` / `priority` | Kept `unexplained` |
|---|---|---|---|---:|---:|---:|
| Mesh proxies & deps | `tools/trace_mesh_proxies.py` | artifacts/MeshTrace.html | `planning/trace-mesh-proxies.json` | 456 | 456 | 0 |
| TweakDB cache refs | `tools/trace_cache_refs.py` | artifacts/CacheRefs.html | `planning/trace-cache-refs.json` | 162 | 114 | 48 |
| Missing parent materials | `tools/trace_parent_materials.py` | artifacts/ParentMaterials.html | `planning/trace-parent-materials.json` | 101 | 100 | 1 |

Key splits:
- **Mesh (`456`)**: `418` `appearanceAppearanceDefinition.proxyMesh` (`287` with a supplied peer mesh in the appearance, `129` without, `2` also in `resolvedDependencies[]`), `35` `resolvedDependencies[]`, and `3` physical-only cooked world mesh slots with explicit visibility off. (442 were previously `unexplained`; 14 were already `priority`.)
- **Cache (`162`)**: `114` owned TweakDB record fields (`94` owned-record-only, `20` owned with archive consumer uses) across `base`/`ep1`, and `48` genuinely unowned flats kept `unexplained`.
- **Parent materials (`101`)**: `100` `assigned-mesh-slot` parents across `210` assigned mesh material uses (`0` every-look, `0` embedded), and `1` `unselected-only` parent kept `unexplained`.

Integrated `stock251` classification counts after these three traces:
- `unexplained`: **821 → 165** (-656)
- `risk`: **16,368 → 17,024** (+656)
- `priority`: **12,329 → 12,985** (+656)
- `mixed`: **4,039** (unchanged) · `explained`: **10,341** (unchanged) · `open`: **17,189** (unchanged) · `missing`: **27,530** (unchanged)

A later [remaining gaps trace](TRACE_REMAINING.md) covers those 165 resources and 5 records. It moves 116 referenced resources to `risk` / `priority` and leaves 49 resources plus 5 records `unexplained`. The current totals are `unexplained` 49, `risk` 17,140 and `priority` 13,101. The [appearance field trace](TRACE_APPEARANCES.md) decodes all 30 missing `.app` owners.

## 2. Cross-actor animation selection & lip-sync exposure tiers

Generator: `tools/trace_anims_selection.py` · Reader: artifacts/AnimsSelection.html · Data: `planning/trace-anims-selection.json`

Partitions all **17,520** missing `.anims` IDs (`13,379` open + `4,141` covered controls) directly from upstream `classify-anims.json` and `lipsync-twins.json` (acyclic):

| Tier | Open IDs | With linked events | Meaning |
|---|---:|---:|---|
| `cross-actor-direct` | 277 | 277 | Owning actor's English map lookup succeeds, but another actor misses and lands on an absent key via `differentMissing` |
| `direct-miss-no-twin` | 4,277 | 1,315 | Actor misses and no supplied localized twin exists in `en-us` |
| `direct-miss-twin-unconfirmed` | 575 | 566 | Localized twin exists without a confirmed scene-version actor comparison |
| `direct-miss-confirmed-revision` | 8,049 | 7,855 | Confirmed `versions\<token>\` same-voice comparison (`revision-only` or `direct-and-revision`) |
| `non-scene-or-other` | 201 | 0 | Outside the scene lipmap path |

Across the entire set, **2,591** IDs have cross-actor `differentMissing` collisions. Every `.anims` row in `planning/classifications.json` now carries `animExposure`.

## 3. P5/P8 offline observation schema & synthetic replay

Module: `edgedb/observations.py` · Generator: `tools/p8_replay.py` · Reader: artifacts/Observations.html
Prediction pack: `planning/p8-predictions.json` · Synthetic replay report: `planning/p8-synthetic-replay.json`

- Versioned `edgedb.observation.1` schema pins `catalog`, `build`, `snapshot`, and `generation` — any mismatch raises `SnapshotMismatchError` and is never silently joined.
- Bounded prediction pack covers **15** real stock 2.51 targets: `RTDB.SquadFenceBase`, a sample missing `.inkatlas` library, cross-actor `q305_02b_nix.scene` (`depot:10019914969587089628`), and all **12** pilot blockers.
- Offline synthetic replay verified all five outcomes (`observed: 1`, `contradicted: 1`, `dropped: 1`, `unobserved: 12`, `unmapped: 1`) and `mismatchRejectionVerified: true`.

No live game run, debugger, deployment, or save access is authorized.

## Verification

```powershell
python.exe -B tools/trace_mesh_proxies.py --check
python.exe -B tools/trace_cache_refs.py --check
python.exe -B tools/trace_parent_materials.py --check
python.exe -B tools/trace_anims_selection.py --check
python.exe -B tools/p8_replay.py --check
python.exe -B tools/classifications.py --check
python.exe -B -m unittest tests/test_advance_traces.py tests/test_observations.py tests/test_classification.py -v
```
