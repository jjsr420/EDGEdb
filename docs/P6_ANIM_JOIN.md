# P5 × P6 — Scene → Animation Event Join (Offline)

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Joins named and unnamed scene resource edges (`.local/p6/scenes.sqlite`) to the full decoded census of every existing scene-referenced `.anims` set (`planning/p51-animset-census.json`), carrying every animation pair and every decoded event row (type, name, raw startFrame/durationFrames, chunk and offset) plus edge pair/event counts.
- **Seam status:** `joinComplete = true` — 0 open items remain and 4 items are closed (`allChecksPassed = true`).

## Summary

| Metric | Count |
| --- | ---: |
| Scene → existing `.anims` edge rows | 43,801 |
| Distinct scene copies importing an existing `.anims` set | 2,940 |
| Scenes with **1+** direct P6.1 quest callers | 1,218 |
| Existing scene-referenced `.anims` sets joined | 3,509 of 3,509 (100.0%) |
| Decoded animation pairs joined | 35,604 of 35,604 (100.0%) |
| Decoded animation event records joined | 86,659 of 86,659 (100.0%) |
| Distinct event types | 20 |

## Seam Status (`joinComplete: true`)

- `joinComplete`: `true`; `allChecksPassed`: `true`; `runtimeClaimsMade`: `false`.
- Direct scene-import join: 43,801 edges, 2,940 scenes, 1,218 with quest callers, 3,509 of 3,509 sets, 35,604 of 35,604 pairs, 86,659 of 86,659 events.
- Remaining existing sets, pairs and events outside the join: 0, 0, 0.
- Scene-referenced `.anims` keys absent in stock: 17,320 of 20,829 across all scene copies (17,315 of 20,824 named-scene + 5 unnamed-scene-only); they have no provider and stay absent negative evidence, not unjoined existing sets.
- Incoming host roots to all 3,509 sets: `workWorkspotResource` 50,846, `scnSceneResource` 43,801, `entEntityTemplate` 41,520, `appearanceAppearanceResource` 7,829, `worldStreamingSectorInplaceContent` 206, `worldCookedPrefabData` 205, `animAnimSetupResource` 68, `gameSmartObjectResource` 11.

### Closed Items

- **P5-scope · `P5.1-graph-ownership`** (`closed` / `mis-scoped`, scope `P5.1`): animAnimGraph per-pair node ownership decode (closed as mis-scoped). Closed as mis-scoped. animAnimGraph is a pose graph with no animset-typed property or property path: none of the 21 animAnimSet-typed properties across 20 classes belongs to animAnimGraph or its 47 reachable classes; the additionalAnimDatabases -> animGenericAnimDatabase -> rows -> animationData path ends without an animset reference. Decoding all 533 graphs would yield zero animset ownership; the 483 zero-import copies are expected.
- **P5-scope · `P5.1-animset-population-coverage`** (`closed` / `population-census`, scope `P5.1`): P5.1 animset population coverage (all 3,509 existing scene-referenced sets decoded). Closed with the full decoded census (planning/p51-animset-census.json, docs/P51_ANIMSET_CENSUS.md, planning/p51-closure.json, docs/P51_CLOSURE.md): all 3,509 existing scene-referenced animsets are decoded, covering 35,605 animation entries (35,604 distinct set/name pairs) and 86,659 linked event records, with 43,801 scene import edge rows (43,793 from named scenes and 8 from unnamed scene copies).
- **P5-scope · `P5.1-scene-anims-absent-in-stock`** (`closed` / `absent-characterized`, scope `P5.1`): Scene-referenced .anims targets absent in stock (17,320 across all scene copies). 17,320 of 20,829 distinct .anims keys referenced by all scene copies have no provider in stock 2.51 (83.2%): 17,315 are referenced by named scenes (of 20,824) and 5 are referenced only by 2 unnamed scene copies; 3,509 exist. The absent population is fully characterized against the classification layer in planning/p51-closure.json: priority 9,819 (including all 5 unnamed-only keys), explained 4,141, mixed 3,360, all kind anims, including 4,601 keys with a confirmed covered localized twin. No provider was created and these keys are not unjoined existing sets.
- **P6-scope · `P6-indirect-scene-reachability`** (`closed` / `indirect-route-run`, scope `P6.2`): Indirect scene reachability through entity templates and workspots to .anims. The indirect route has been run (planning/p6-indirect-reach.json, docs/P6_INDIRECT_REACH.md). On the earlier 30-set sample, the workspot route recovered exactly 1 set the direct join missed (`base\animations\vehicle\special\v_militech_wyvern\av_militech_wyvern.anims`, +4 pairs, +8 events); the entity-template route has no scene entry point (0 named-scene -> .ent edges) and nested scenes add nothing by construction. With the full decoded census, all 3,509 existing scene-referenced sets join directly through scene import edges; the 17,320 absent keys (17,315 named-scene + 5 unnamed-only) have no provider and stay absent evidence.

### Seam Checks

| Check | Passed | Evidence |
| --- | :---: | --- |
| `joinCompleteIsTrue` | YES | `joinComplete = true`: all 3,509 existing scene-referenced animsets, 35,604 pairs and 86,659 decoded event records join directly to scene import edges with zero remaining; no open seam items; 17,320 absent scene-referenced keys across all scene copies (17,315 named + 5 unnamed-only) stay recorded as absent negative evidence. |
| `directCountsRecomputedFromRows` | YES | Direct counts (43,801 edges, 2,940 scenes, 1,218 with quest callers, 3,509 sets, 35,604 pairs, 86,659 events) and every pair event row/edge pair and event count are recomputed from decoded census rows and catalog edges; remaining is zero. |
| `p5ScopeCorrectionRecorded` | YES | `P5.1-graph-ownership` is closed as `mis-scoped` (no animset-typed property or property path on animAnimGraph). `P5.1-animset-population-coverage` is closed by the full 3,509-set decoded census; `P5.1-scene-anims-absent-in-stock` is closed with all 17,320 absent keys across all scene copies (17,315 named + 5 unnamed-only) characterized against the classification layer; `P6-indirect-scene-reachability` is closed with the indirect route study. |
| `indirectSceneReachabilityClosedRecorded` | YES | Closed P6-scope item `P6-indirect-scene-reachability` (indirect route run): the workspot route recovered 1 set on the earlier 30-set sample (`base\animations\vehicle\special\v_militech_wyvern\av_militech_wyvern.anims`, +4 pairs, +8 events); the entity-template route has no scene entry point and nested scenes add nothing. The full census now joins every existing scene-referenced set directly; 17,320 absent scene-referenced keys across all scene copies (17,315 named + 5 unnamed-only) have no provider. |
| `incomingHostEvidenceMatchesRecovery` | YES | Incoming host roots to all 3,509 sets sum to 144,486 (`workWorkspotResource` 50,846, `scnSceneResource` 43,801, `entEntityTemplate` 41,520, `appearanceAppearanceResource` 7,829, `worldStreamingSectorInplaceContent` 206, `worldCookedPrefabData` 205, `animAnimSetupResource` 68, `gameSmartObjectResource` 11); `scnSceneResource` = 43,801 matches the scene edge rows; `animAnimGraph` = 0. |
| `runtimeClaimsStayFalse` | YES | No runtime, playback, save or mod claims are made by the seam block, the census, its items or the scene join. |

## Event Type Breakdown (All Joined Pairs)

| Event Type | Count |
| --- | ---: |
| `animAnimEvent_FoleyAction` | 28,508 |
| `animAnimEvent_FootPlant` | 22,588 |
| `animAnimEvent_Sound` | 15,139 |
| `animAnimEvent_FootPhase` | 5,539 |
| `animAnimEvent_Valued` | 4,029 |
| `animAnimEvent_WorkspotItem` | 2,751 |
| `animAnimEvent_ItemEffect` | 2,380 |
| `animAnimEvent_Phase` | 1,891 |
| `animAnimEvent_Effect` | 1,271 |
| `animAnimEvent_WorkspotPlayFacialAnim` | 926 |
| `animAnimEvent_SoundFromEmitter` | 627 |
| `animAnimEvent_SimpleDuration` | 327 |
| `animAnimEvent_KeyPose` | 214 |
| `animAnimEvent_GameplayVo` | 142 |
| `animAnimEvent_SceneItem` | 92 |
| `animAnimEvent_ItemEffectDuration` | 65 |
| `animAnimEvent_EffectDuration` | 63 |
| `animAnimEvent_WorkspotFastExitCutoff` | 53 |
| `animAnimEvent_Simple` | 48 |
| `animAnimEvent_Slide` | 6 |

## Top 25 Existing Sets by Scene References

| Animset | Key | Pairs | Events | Scenes | Edge rows |
| --- | --- | ---: | ---: | ---: | ---: |
| `base\animations\facial\male_average\interactive_scene\generic_average_male_facial_gestures.anims` | `depot:14236163381689650530` | 94 | 1 | 1,666 | 1,666 |
| `base\animations\facial\female_average\interactive_scene\generic_average_female_facial_gestures.anims` | `depot:1672196914660634560` | 81 | 0 | 1,468 | 1,468 |
| `base\animations\player\male\body\player_locomotion_sick.anims` | `depot:12750465397715137875` | 2 | 17 | 1,188 | 1,188 |
| `base\animations\player\female\body\player_locomotion_johnny_guitar.anims` | `depot:7165180008197550395` | 2 | 23 | 1,157 | 1,157 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_average_male_transitions.anims` | `depot:947171574441109320` | 1,246 | 1,348 | 1,018 | 1,037 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_average_female_transitions.anims` | `depot:7775655270558567570` | 1,288 | 1,337 | 801 | 809 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand__2h_on_sides__01.anims` | `depot:9548333872749378703` | 292 | 307 | 758 | 762 |
| `base\animations\facial\generic\interactive_scene\generic_facial_gestures.anims` | `depot:13622938216345237388` | 20 | 0 | 634 | 634 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand__arms_crossed_front__01.anims` | `depot:8671292563774338345` | 211 | 271 | 549 | 549 |
| `base\animations\player\interactive_scene\player_male__transitions.anims` | `depot:6595108147490670966` | 127 | 312 | 526 | 532 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_female_average__stand__arms_crossed_front__01.anims` | `depot:15208001937622970951` | 223 | 159 | 430 | 430 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_average_female_stand__2h_on_sides.anims` | `depot:710386306246766065` | 29 | 3 | 410 | 410 |
| `base\animations\npc\generic_characters\male_big\interactive_scene\generic_big_male_transitions.anims` | `depot:9561602924182483752` | 487 | 812 | 368 | 368 |
| `base\animations\player\interactive_scene\player_female__transitions.anims` | `depot:6376269937817837121` | 66 | 142 | 338 | 338 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_average_female_stand_2h_on_sides.anims` | `depot:17983473078845721468` | 247 | 67 | 322 | 322 |
| `base\animations\facial\generic\interactive_scene\generic_facial_additives.anims` | `depot:1349464784567840761` | 25 | 0 | 310 | 310 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__sit_chair__2h_on_lap__01.anims` | `depot:1862801181207921588` | 147 | 72 | 305 | 308 |
| `base\animations\npc\main_characters\johnny\interactive_scene\johnny__transitions.anims` | `depot:9524346288235869019` | 94 | 103 | 305 | 317 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand__2h_on_hip__01.anims` | `depot:16893157165591140114` | 73 | 123 | 292 | 292 |
| `base\animations\npc\generic_characters\male_big\interactive_scene\generic_big_male_stand_2h_on_sides.anims` | `depot:11613628784602503282` | 229 | 125 | 290 | 290 |
| `base\animations\npc\generic_characters\male_average\open_world\generic_male_average_work__transitions.anims` | `depot:13353034419496374343` | 286 | 309 | 254 | 275 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_female_average__stand__rh_on_hip__01.anims` | `depot:8257850033801774740` | 77 | 147 | 238 | 238 |
| `base\animations\npc\generic_characters\male_big\interactive_scene\generic_male_big__stand__arms_crossed_front__01.anims` | `depot:10670963648603067887` | 183 | 217 | 191 | 191 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand_wall_lean180__arms_crossed_front__01.anims` | `depot:10137583182182576574` | 20 | 20 | 188 | 188 |
| `base\animations\player\interactive_scene\player_male__stand__2h_on_sides.anims` | `depot:16941493391338809037` | 25 | 32 | 185 | 186 |

## Full Data

- All 3,509 joined sets and 43,801 scene edges are listed in `planning/p6-anim-join.json`.
- The complete decoded animation census is in `planning/p51-animset-census.json` (35,604 pairs, 86,659 events) and explained in [P51_ANIMSET_CENSUS.md](P51_ANIMSET_CENSUS.md).

## Limits

- Strictly offline static join of stock PC 2.51 scene import edges to the full decoded census of existing scene-referenced animsets (planning/p51-animset-census.json).
- Proves scene import edges reach every existing scene-referenced set and records its decoded animation pairs and event timelines; it does not prove which clip or event plays in a live scene.
- The join is complete for all 3,509 existing scene-referenced sets (35,604 pairs, 86,659 events; zero remaining) and carries the full decoded event rows on every pair in planning/p6-anim-join.json. 17,320 scene-referenced .anims keys across all scene copies (17,315 named + 5 unnamed-only) have no provider in stock and are recorded as absent negative evidence, not as unjoined existing sets.
- Closed P5-scope items: `P5.1-graph-ownership` (mis-scoped), `P5.1-animset-population-coverage` (population-census), `P5.1-scene-anims-absent-in-stock` (absent-characterized). Closed P6-scope item: `P6-indirect-scene-reachability` (indirect-route-run).
- The join is set-level for import reachability; per-set membership includes every decoded animation entry and event record (with raw startFrame/durationFrames and object chunk/offset) in the join/census, but it does not claim runtime clip selection.
- Built offline from decoded stock data; no live run, no save access or mods, and no playback assertions (`runtimeClaimsMade = false`).
