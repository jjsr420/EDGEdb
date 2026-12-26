# Phase 5 Offline Recovery (`P5.1`–`P5.4`)

Strictly offline read-only extraction from pinned stock PC `2.51` (`stock251`, snapshot `207aaafddfd6...`).
Built from decoded stock data without a live run; no save access and no mods. No runtime claims. Phase 5 is complete by owner direction.

## P5.3 — 14 Non-Kerenzikov Priority `.effect` Hosts

- Targets: **14** missing `.effect` IDs (`providers = 0` for all 14).
- Shipped incoming edges: **33** across **30** unique decoded host resources (**119** chunk-field bindings).
- Direct internal `.effect` sound/material-parameter tracks: **absent-no-provider** (0/14 shipped).
- Host-side fields actually recovered:
  - `entEffectDesc`: **29** binding(s)
  - `gameEffectExecutor_VisualEffectAtInstigator`: **2** binding(s)
  - `scnSceneResource`: **4** binding(s)
  - `worldEffectNode`: **84** binding(s)
- `entEffectDesc.compiledEffectInfo`: present on **29** chunks (`eventsSortedByRUID`, `placementInfos`, `placementTags`, `componentNames`, relative positions/rotations); zero sound or material-parameter fields.
- `gameEffectSet`: `piercing_grenade_body_pierce_effect.es` `effects[0]` tag=`pierce`, executors=`VisualEffectAtInstigator` x2 + `HitReaction`; zero sound or material-parameter fields.
- `scnSceneResource`: `q110_08a_agent.scene` (+ 3 versions) `effectDefinitions[1]` → `effectInstances[1]`; separate `questAudioMixNodeType` signposts recorded as non-direct audio context (**10** nodes in main scene).
- `worldEffectNode`: only `debugName`, `sourcePrefabHash`, and `effect`; zero sound or material-parameter fields.

## P5.1 — Smart-Object CR2W Recovery (622 Pairs)

- Unique decoded `.anims` hosts: **30** covering **622** smart-object pairs.
- Derived frame rate `(numFrames - 1) / duration`: recovered on **622 / 622** pairs (`30.0 fps`: 514 pairs).
- Explicit `animAnimation.tags`: present on **61 / 622** pairs (tag counts: `{'animatedFallback': 61}`).
- Sync-slot chunk classes in those 30 animsets: **0** (genuinely absent).
- Incoming host edges to the 30 `.anims` sets: **5625** (`direct animAnimGraph hosts: 0` — `{'entEntityTemplate': 4702, 'workWorkspotResource': 776, 'gameSmartObjectResource': 105, 'scnSceneResource': 28, 'animAnimSetupResource': 12, 'appearanceAppearanceResource': 2}`).
- Structured `animAnimEvent_*` extra scalar payload fields recovered across the 30 animsets:
  - `animAnimEvent_Effect`: `{'effectName': 60}`
  - `animAnimEvent_FoleyAction`: `{'actionName': 1155}`
  - `animAnimEvent_FootPlant`: `{'customEvent': 219}`
  - `animAnimEvent_ItemEffectDuration`: `{'breakAllLoopsOnStop': 3, 'effectName': 3}`
  - `animAnimEvent_Sound`: `{'onlyPlayOn': 13}`
  - `animAnimEvent_SoundFromEmitter`: `{'emitterName': 29}`
  - `animAnimEvent_Valued`: `{'value': 761}`
- Closed P5-scope item (`P5.1-graph-ownership`, `closed` / `mis-scoped`): `animAnimGraph` is a pose graph with no animset-typed property or property path. None of 21 `animAnimSet`-typed properties across 20 classes belongs to `animAnimGraph` or its 47 reachable classes (live schema query; the full sorted class list and traversal rule are recorded in `animGraphSchemaProof`); the additional-anim-database path ends without an animset reference. Of 533 decoded `animAnimGraph` copies (502 layouts, 526 distinct keys), 483 have `imports = 0` and 50 carry 114 imports total; zero animset ownership is expected.
- Closed P5-scope items (none open): `P5.1-animset-population-coverage` (`population-census`: full decoded census of all 3,509 existing scene-referenced sets — 35,605 entries, 35,604 distinct pairs, 86,659 events, 43,801 scene edges — in `planning/p51-animset-census.json` and `docs/P51_ANIMSET_CENSUS.md`; the 30-set/622-pair index above remains the smart-object sample) and `P5.1-scene-anims-absent-in-stock` (`absent-characterized`: 17,320 of 20,829 scene-referenced `.anims` keys across all scene copies have no provider — 17,315 named-scene of 20,824 + 5 unnamed-only — all classified in `planning/p51-closure.json`; absent negative evidence, not unjoined existing sets). The P5 × P6 scene join is complete (`seam.joinComplete = true`, zero remaining) in `planning/p6-anim-join.json`; see also `planning/p5-exit.json`.

## P5.4 — Per-Dimension Resolution (9 Dimensions)

- Total dimensions: **9** (`{'absent-unobserved': 1, 'offline-resolved-scoped': 1, 'partially-resolved': 7}`).

| Dimension | Status | Offline Evidence |
| --- | --- | --- |
| `bodyType` | `absent-unobserved` | No explicit bodyType field exists in classify-anims, trace-anims-selection, or p5-motion-index. |
| `sceneSelection` | `partially-resolved` | Scene vs non-scene IDs, actor/player role counts, and static flags are separated from stock tables. |
| `controllerHost` | `partially-resolved` | Non-scene animation host classes (components, variables, workspots, setup/map/drone IDs) are mapped. |
| `rigSelection` | `partially-resolved` | Rig name groups, competing groups, rig comparisons, and P5.5 facial target pairs are counted. |
| `activeSetState` | `partially-resolved` | Animation sets, empty sets, competing groups, explicit priorities, and graph variable counts are indexed. |
| `sceneOverrideAlternatives` | `partially-resolved` | Pairs with alternatives, coexisting clips, workspots, and variable priority ranges are indexed. |
| `facialAnimation` | `offline-resolved-scoped` | The two P5.5 facial animation targets and their shipped peer bindings are pinned directly. |
| `voiceSelection` | `partially-resolved` | Voice-miss, scene-miss, present-uses, absent-uses, and map entries are separated across 23,342 actor rows. |
| `lipsyncSelection` | `partially-resolved` | Lipsync twin coverage across all 17,520 IDs is classified (covered, covered+revision, revision, no-twin, not-scene-request, unmapped-twin). |

## P5.2 — Behavior & AI Host Recovery (53 Resources)

- Missing resources: **53** (`providers = 0` for all 53).
- Shipped incoming edges: **124** across **88** unique hosts.
- Edge counts by category: `{'ai-action-workspot': 80, 'ai-behavior-tree': 6, 'anim-database-csv': 2, 'animset-rig': 34, 'cover-action-csv-separate': 0, 'workspot-rig': 2}`.
- Decoded host binding chunks: **154** across **124** decoded edges (`{'AIActionSpot': 131, 'AIbehaviorSimpleParameterizedBehavior': 3, 'animAnimNode_AnimDatabase': 1, 'animAnimSet': 17, 'workWorkspotTree': 2}`).
- Weight values observed in wrapper evidence: `[0.0, 1.0]` (`probabilitiesDecoded = False`, `runtimeChoiceObserved = False`).
- Remaining limits: live AI equipment constraints, combat-role dispatch, and weighted-probability selection are unobserved offline.
