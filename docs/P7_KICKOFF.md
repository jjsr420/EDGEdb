# Phase 7 Kickoff — World, Streaming & Spatial Queries (Offline)

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Status: **`ready-to-start`** (`runtimeClaimsMade = False`).
- Dependencies satisfied: **P3** (structures) and **P4** (gameplay conditions) are complete; **P6** quest/scene indexes are available offline for `P7.4` joins.

## Stock PC `2.51` World / Streaming / Spatial Census

- Matched decoded root classes: **25**
- Total matched decoded entries: **68,973**

| Root Class | Decoded Entries |
| --- | ---: |
| `worldStreamingSector` | 47,988 |
| `worldStreamingSectorInplaceContent` | 7,324 |
| `worldAcousticDataResource` | 7,084 |
| `worldEffect` | 4,925 |
| `worldCookedPrefabData` | 677 |
| `worldFoliageCompiledResource` | 439 |
| `worldEnvironmentDefinition` | 238 |
| `worldEnvironmentAreaParameters` | 214 |
| `CFoliageProfile` | 30 |
| `worldFoliageBrush` | 15 |
| `worldStreamingBlock` | 5 |
| `worldTrafficPersistentResource` | 5 |
| `navLocomotionPathResource` | 3 |
| `worldStreamingQueryDataResource` | 3 |
| `worldTrafficCollisionResource` | 3 |
| `worldTrafficNullAreaCollisionResource` | 3 |
| `worldTrafficPersistentLaneConnectionsResource` | 3 |
| `worldTrafficPersistentLanePolygonResource` | 3 |
| `worldTrafficPersistentSpatialResource` | 3 |
| `worldStreamingWorld` | 2 |
| `worldTrafficLanesSpotsResource` | 2 |
| `CTerrainSetup` | 1 |
| `worldAutoFoliageMapping` | 1 |
| `worldFoliageDestructionResource` | 1 |
| `worldWorldListResource` | 1 |

## Planned Work Packages (`P7.1`–`P7.5`)

- **P7.1 — Model physical placement:** Index `worldWorldListResource`, `worldStreamingWorld`, `worldStreamingBlock`, and `worldStreamingSector` / `worldStreamingSectorInplaceContent` hierarchy and transforms (`.local/p7/world.sqlite`).
- **P7.2 — Trace shared infrastructure:** Support matrix across geometry, terrain, foliage, collision, navigation, acoustic zones, effects, prefabs, environment, and traffic resources.
- **P7.3 — Spatial lookup:** Point/bounds/neighborhood queries over indexed placements and bounds; preserve cross-sector instances and entries with missing coordinates.
- **P7.4 — Link activation rules:** Annotate streaming/distance/restriction/quest rules where stored and join P6 routes by explicit evidence (keeping spatial overlap separate).
- **P7.5 — Independent client demo & exit checks:** Verify nested transforms, boundary-crossing placement, shared-asset instance accounting, proximity-only triggers, and discoverable disabled layers.

## P5 × P6 Seam Status (`joinComplete: true`)

- Direct scene import join ([animation join](P6_ANIM_JOIN.md), `planning/p6-anim-join.json`) covers **3,509 of 3,509** sets (100.0%), **35,604 of 35,604** pairs (100.0%), and **86,659 of 86,659** events (100.0%).
- Remaining outside the direct join: **0 sets**, **0 pairs**, **0 events**. The join is **complete** (`joinComplete = true`); 6 of 6 seam checks pass (`allChecksPassed = true`). 17,320 scene-referenced `.anims` keys absent in stock across all scene copies (17,315 named-scene + 5 unnamed-only) remain absent negative evidence.
- **Closed P5-scope item `P5.1-graph-ownership`** (`closed` / `mis-scoped`, scope `P5.1`): Closed as mis-scoped. animAnimGraph is a pose graph with no animset-typed property or property path: none of the 21 animAnimSet-typed properties across 20 classes belongs to animAnimGraph or its 47 reachable classes; the additionalAnimDatabases -> animGenericAnimDatabase -> rows -> animationData path ends without an animset reference. Decoding all 533 graphs would yield zero animset ownership; the 483 zero-import copies are expected.
- **Closed P5-scope item `P5.1-animset-population-coverage`** (`closed` / `population-census`, scope `P5.1`): Closed with the full decoded census (planning/p51-animset-census.json, docs/P51_ANIMSET_CENSUS.md, planning/p51-closure.json, docs/P51_CLOSURE.md): all 3,509 existing scene-referenced animsets are decoded, covering 35,605 animation entries (35,604 distinct set/name pairs) and 86,659 linked event records, with 43,801 scene import edge rows (43,793 from named scenes and 8 from unnamed scene copies).
- **Closed P5-scope item `P5.1-scene-anims-absent-in-stock`** (`closed` / `absent-characterized`, scope `P5.1`): 17,320 of 20,829 distinct .anims keys referenced by all scene copies have no provider in stock 2.51 (83.2%): 17,315 are referenced by named scenes (of 20,824) and 5 are referenced only by 2 unnamed scene copies; 3,509 exist. The absent population is fully characterized against the classification layer in planning/p51-closure.json: priority 9,819 (including all 5 unnamed-only keys), explained 4,141, mixed 3,360, all kind anims, including 4,601 keys with a confirmed covered localized twin. No provider was created and these keys are not unjoined existing sets.
- **Closed P6-scope item `P6-indirect-scene-reachability`** (`closed` / `indirect-route-run`, scope `P6.2`): The indirect route has been run (planning/p6-indirect-reach.json, docs/P6_INDIRECT_REACH.md). On the earlier 30-set sample, the workspot route recovered exactly 1 set the direct join missed (`base\animations\vehicle\special\v_militech_wyvern\av_militech_wyvern.anims`, +4 pairs, +8 events); the entity-template route has no scene entry point (0 named-scene -> .ent edges) and nested scenes add nothing by construction. With the full decoded census, all 3,509 existing scene-referenced sets join directly through scene import edges; the 17,320 absent keys (17,315 named-scene + 5 unnamed-only) have no provider and stay absent evidence.
