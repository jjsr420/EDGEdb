# P5.1 — Full decoded scene-referenced animset census (Offline)

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Decodes every existing animset referenced by a scene (all 3,509 sets referenced by named scenes): animation entries, raw durations and linked event records, plus all 43,801 scene import edge rows that reference each set (43,793 from named scenes and 8 from 2 unnamed scene copies).
- Runtime claims: `false`. Offline static evidence only.

## Population

| Metric | Count |
| --- | ---: |
| Named scenes | 8,612 |
| Named-scene-referenced `.anims` keys | 20,824 |
| Existing decoded sets | 3,509 |
| Absent in stock — named scenes (negative evidence) | 17,315 |
| All scene keys (named + 2 unnamed) `.anims` keys | 20,829 |
| …existing in stock | 3,509 |
| …absent in stock (negative evidence) | 17,320 |
| …referenced only by unnamed scene copies (all absent) | 5 |
| Scene → existing-set edge rows (all scene copies) | 43,801 |
| …from named scenes (excludes 8 rows from unnamed scene copies) | 43,793 |
| Distinct (scene, set) references (all scene copies) | 42,464 |
| Distinct scenes referencing existing sets | 2,940 |
| Scenes with quest callers | 1,218 |

## Decoded content

| Metric | Count |
| --- | ---: |
| Sets decoded | 3,509 |
| Animation entries | 35,605 |
| Distinct (set, animation) pairs | 35,604 |
| Pairs with events | 14,176 |
| Sets with events | 2,163 |
| Event records | 86,659 |
| Events with startFrame | 82,336 |
| Events with durationInFrames | 7,744 |
| Events with eventName | 86,616 |
| Distinct event types | 20 |
| Distinct event names | 3,645 |
| Sets with a rig import | 3,509 |

## Event types

| Event type | Count |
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

## Incoming host root classes (whole graph)

| Root class | Edge rows |
| --- | ---: |
| `workWorkspotResource` | 50,846 |
| `scnSceneResource` | 43,801 |
| `entEntityTemplate` | 41,520 |
| `appearanceAppearanceResource` | 7,829 |
| `worldStreamingSectorInplaceContent` | 206 |
| `worldCookedPrefabData` | 205 |
| `animAnimSetupResource` | 68 |
| `gameSmartObjectResource` | 11 |

## Top referenced existing sets

| Animset | Scenes | Edge rows | Pairs | Events |
| --- | ---: | ---: | ---: | ---: |
| `base\animations\facial\male_average\interactive_scene\generic_average_male_facial_gestures.anims` | 1,666 | 1,666 | 94 | 1 |
| `base\animations\facial\female_average\interactive_scene\generic_average_female_facial_gestures.anims` | 1,468 | 1,468 | 81 | 0 |
| `base\animations\player\male\body\player_locomotion_sick.anims` | 1,188 | 1,188 | 2 | 17 |
| `base\animations\player\female\body\player_locomotion_johnny_guitar.anims` | 1,157 | 1,157 | 2 | 23 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_average_male_transitions.anims` | 1,018 | 1,037 | 1,246 | 1,348 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_average_female_transitions.anims` | 801 | 809 | 1,288 | 1,337 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand__2h_on_sides__01.anims` | 758 | 762 | 292 | 307 |
| `base\animations\facial\generic\interactive_scene\generic_facial_gestures.anims` | 634 | 634 | 20 | 0 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand__arms_crossed_front__01.anims` | 549 | 549 | 211 | 271 |
| `base\animations\player\interactive_scene\player_male__transitions.anims` | 526 | 532 | 127 | 312 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_female_average__stand__arms_crossed_front__01.anims` | 430 | 430 | 223 | 159 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_average_female_stand__2h_on_sides.anims` | 410 | 410 | 29 | 3 |
| `base\animations\npc\generic_characters\male_big\interactive_scene\generic_big_male_transitions.anims` | 368 | 368 | 487 | 812 |
| `base\animations\player\interactive_scene\player_female__transitions.anims` | 338 | 338 | 66 | 142 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_average_female_stand_2h_on_sides.anims` | 322 | 322 | 247 | 67 |
| `base\animations\facial\generic\interactive_scene\generic_facial_additives.anims` | 310 | 310 | 25 | 0 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__sit_chair__2h_on_lap__01.anims` | 305 | 308 | 147 | 72 |
| `base\animations\npc\main_characters\johnny\interactive_scene\johnny__transitions.anims` | 305 | 317 | 94 | 103 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand__2h_on_hip__01.anims` | 292 | 292 | 73 | 123 |
| `base\animations\npc\generic_characters\male_big\interactive_scene\generic_big_male_stand_2h_on_sides.anims` | 290 | 290 | 229 | 125 |
| `base\animations\npc\generic_characters\male_average\open_world\generic_male_average_work__transitions.anims` | 254 | 275 | 286 | 309 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_female_average__stand__rh_on_hip__01.anims` | 238 | 238 | 77 | 147 |
| `base\animations\npc\generic_characters\male_big\interactive_scene\generic_male_big__stand__arms_crossed_front__01.anims` | 191 | 191 | 183 | 217 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand_wall_lean180__arms_crossed_front__01.anims` | 188 | 188 | 20 | 20 |
| `base\animations\player\interactive_scene\player_male__stand__2h_on_sides.anims` | 185 | 186 | 25 | 32 |
| `base\animations\npc\generic_characters\female_average\open_world\generic_female_average_work__transitions.anims` | 176 | 182 | 271 | 545 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand_wall_lean180__2h_on_sides__01.anims` | 159 | 159 | 11 | 3 |
| `base\animations\npc\main_characters\johnny\interactive_scene\johnny__stand__lh_pocket__01.anims` | 158 | 158 | 32 | 4 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_female_average__stand__2h_on_hip__01.anims` | 155 | 155 | 63 | 8 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand__2h_back__01.anims` | 154 | 154 | 42 | 47 |

## Coverage

- All 3,509 existing scene-referenced animsets decoded; every set has at least one scene import edge.
- All 35,605 animation entries decoded (35,604 distinct set/name pairs; 1 set/name pair repeats a name within its set).
- All 86,659 linked event records decoded; per-pair timelines and raw values are in `planning/p51-animset-census.json`.

## Limits

- Offline static decode only. No live game launch, debugger, save access or playback claim.
- A stored animation entry or event record does not prove runtime selection, delivery or playback.
- 17,320 scene-referenced .anims keys across all scene copies (17,315 named-scene + 5 unnamed-scene-only) have no stock provider and remain absent negative evidence (docs/P51_CLOSURE.md).
- Frame rate, explicit clip tags, sync slots and raw event payload bytes are not decoded.
- Decoded event fields keep raw scalar values; unknown or class-specific fields stay visible in eventFieldRows.
