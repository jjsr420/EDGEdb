# Phase 7.5 — Exit Report (Offline)

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Status: **passed-offline** (**5 / 5** checks passed; `runtimeClaimsMade = false`).

## Exit Checks

| # | Check | Kind | Result | Evidence |
| ---: | --- | --- | --- | --- |
| 1 | `nestedTransformAndBoundaryMatchFixture` | `exit-check` | **PASS** | transform=[10.0, 26.0, 10.0, 3.0, 120.0]; real descriptors crossing X=0: 7,799 |
| 2 | `sharedAssetReportsEachInstanceOnce` | `exit-check` | **PASS** | `depot:17816199495627602957`: 3,219 distinct sectors from 6,375 edge rows |
| 3 | `nearbyTriggerWithoutLinkStaysProximity` | `exit-check` | **PASS** | no-edge+nearby => `proximity-only`; edge+nearby => `explicit-edge` |
| 4 | `conditionallyDisabledLayerRemainsDiscoverable` | `exit-check` | **PASS** | sector `depot:16069231061949110761` (`Exterior`, 10 variants) remains indexed |
| 5 | `staticAnalysisMakesNoRuntimeStreamingClaim` | `regression-pin` | **PASS** | runtimeClaimsMade=false across 5 JSONs; prose scan hits=0 across 5 docs |

## Independent Client Demonstration

- **Map client (`region/bounds` query)** on `[-346.254, 714.102, -159.139, -246.254, 814.102, -59.139]`: returned **500** overlapping sector descriptors (first: `depot:12419143503659180403`).
- **Resource client (`shared-asset` reverse lookup)** on `depot:17816199495627602957` (`engine\meshes\global_ocean_patch\global_ocean_patch.mesh`): returned **3,219** distinct importing streaming-sector keys (**6,375** sector edge occurrences; catalog total is **6,376** edge occurrences across **3,220** distinct sources, excluding **1** non-sector source).

## Upstream Artifacts

- `planning/p7-kickoff.json` / `docs/P7_KICKOFF.md`
- `planning/p7-world.json` / `docs/P7_WORLD.md` / `.local/p7/world.sqlite`
- `planning/p7-infra.json` / `docs/P7_INFRA.md`
- `planning/p7-spatial.json` / `docs/P7_SPATIAL.md`
- `planning/p7-activation.json` / `docs/P7_ACTIVATION.md`
- `planning/p7-exit.json` / `docs/P7_EXIT.md`
