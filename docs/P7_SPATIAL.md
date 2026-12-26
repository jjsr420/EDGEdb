# Phase 7.3 — Spatial Lookup & Shared-Asset Instances (Offline)

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Queries run directly against `.local/p7/world.sqlite` and `stock251` read-only (`runtimeClaimsMade = false`).

## Spatial Index Coverage

| Metric | Count |
| --- | ---: |
| Indexed descriptors with 3D bounds | 50,087 |
| Indexed descriptors missing 3D bounds (still searchable) | 0 |
| Descriptors crossing origin plane `X = 0` | 7,799 |
| Descriptors crossing origin plane `Y = 0` | 8,128 |

## Live Query Witnesses

- **Point query** at `(-296.254, 764.102, -109.139)`: matched **200** overlapping sector descriptors (first: `depot:12419143503659180403`).
- **Bounds query** (`±50 m` cube around witness point): matched **500** sector descriptors.
- **Shared-asset reverse lookup** (`depot:17816199495627602957`, `engine\meshes\global_ocean_patch\global_ocean_patch.mesh`): referenced by **3,219** distinct streaming-sector keys (**6,375** sector edge occurrences; catalog total is **6,376** edge occurrences across **3,220** distinct sources, excluding **1** non-sector source).
