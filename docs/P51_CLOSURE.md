# P5.1 Closure — Animset Population Census & Absent-in-Stock Study (Offline)

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Complements the full decoded animation census of all 3,509 existing scene-referenced sets (`planning/p51-animset-census.json`, [P51_ANIMSET_CENSUS.md](P51_ANIMSET_CENSUS.md): 35,605 entries, 35,604 distinct pairs, 86,659 events): this study gives the population/edge census and characterizes the absent-in-stock population against the classification layer.
- Sources: stock251 catalog import edges, `.local/p6/scenes.sqlite`, `planning/classifications.json`. `runtimeClaimsMade = false`.

## Population (recomputed, pinned)

| Metric | Count |
| --- | ---: |
| Named scenes | 8,612 |
| Named-scene-referenced `.anims` keys | 20,824 |
| Existing in stock (census population) | 3,509 |
| Absent in stock — named scenes | 17,315 |
| All distinct scene keys (named + 2 unnamed) | 8,614 |
| All-scene-referenced `.anims` keys | 20,829 |
| Existing in stock (all scene copies) | 3,509 |
| Absent in stock — all scene copies (study population) | 17,320 |
| …referenced only by unnamed scene copies | 5 |

## Study A — census of the 3,509 existing scene-referenced animsets (all scene copies)

| Metric | Count |
| --- | ---: |
| Sets | 3,509 |
| Scene → anims edge rows touching them | 43,801 |
| Distinct (set, scene) references | 42,464 |
| Scenes per set — median / p90 / max | 4 / 17 / 1,666 |
| Edge rows per set — median / p90 / max | 4 / 18 / 1,666 |
| Sets referenced by exactly one scene | 590 |
| Sets referenced by 10+ scenes | 675 |

### Top referenced sets (by distinct scenes)

| Animset | Scenes | Edge rows |
| --- | ---: | ---: |
| `base\animations\facial\male_average\interactive_scene\generic_average_male_facial_gestures.anims` | 1,666 | 1,666 |
| `base\animations\facial\female_average\interactive_scene\generic_average_female_facial_gestures.anims` | 1,468 | 1,468 |
| `base\animations\player\male\body\player_locomotion_sick.anims` | 1,188 | 1,188 |
| `base\animations\player\female\body\player_locomotion_johnny_guitar.anims` | 1,157 | 1,157 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_average_male_transitions.anims` | 1,018 | 1,037 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_average_female_transitions.anims` | 801 | 809 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand__2h_on_sides__01.anims` | 758 | 762 |
| `base\animations\facial\generic\interactive_scene\generic_facial_gestures.anims` | 634 | 634 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand__arms_crossed_front__01.anims` | 549 | 549 |
| `base\animations\player\interactive_scene\player_male__transitions.anims` | 526 | 532 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_female_average__stand__arms_crossed_front__01.anims` | 430 | 430 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_average_female_stand__2h_on_sides.anims` | 410 | 410 |
| `base\animations\npc\generic_characters\male_big\interactive_scene\generic_big_male_transitions.anims` | 368 | 368 |
| `base\animations\player\interactive_scene\player_female__transitions.anims` | 338 | 338 |
| `base\animations\npc\generic_characters\female_average\interactive_scene\generic_average_female_stand_2h_on_sides.anims` | 322 | 322 |
| `base\animations\facial\generic\interactive_scene\generic_facial_additives.anims` | 310 | 310 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__sit_chair__2h_on_lap__01.anims` | 305 | 308 |
| `base\animations\npc\main_characters\johnny\interactive_scene\johnny__transitions.anims` | 305 | 317 |
| `base\animations\npc\generic_characters\male_average\interactive_scene\generic_male_average__stand__2h_on_hip__01.anims` | 292 | 292 |
| `base\animations\npc\generic_characters\male_big\interactive_scene\generic_big_male_stand_2h_on_sides.anims` | 290 | 290 |

## Study B — the absent-in-stock population (17,320 keys across all scene copies)

| Metric | Count |
| --- | ---: |
| Keys | 17,320 |
| …from named scenes | 17,315 |
| …referenced only by 2 unnamed scene copies | 5 |
| Without a classification row | 0 |
| Scenes per key — median / p90 / max | 1 / 2 / 6 |

### Review distribution (from the classification layer)

| Review | Keys |
| --- | ---: |
| `priority` | 9,819 |
| `explained` | 4,141 |
| `mixed` | 3,360 |

### Kind distribution

| Kind | Keys |
| --- | ---: |
| `anims` | 17,320 |

### Localized-twin coverage (lipsyncTwin.cls)

| Twin class | Keys |
| --- | ---: |
| `revision` | 5,637 |
| `covered` | 4,601 |
| `no-twin` | 4,327 |
| `covered+revision` | 2,747 |
| `unmapped-twin` | 7 |
| `not-scene-request` | 1 |

### Most referenced absent keys (by distinct scenes)

| Key | Name | Scenes | Review | Twin |
| --- | --- | ---: | --- | --- |
| `depot:6437764227526704371` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_03_car_ride\civ_low_m_99_jap_30.anims` | 6 | mixed | covered+revision |
| `depot:8923760666711170333` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_03_car_ride\johnny.anims` | 6 | priority | no-twin |
| `depot:8365676123432768857` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_03_car_ride\takemura.anims` | 6 | mixed | covered+revision |
| `depot:12509779388958507457` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_03_car_ride\v.anims` | 6 | priority | no-twin |
| `depot:8284256430025506086` | `base\quest\main_quests\epilogue\q202\scenes\lipsync\en\q202_06_border_running\carol.anims` | 5 | mixed | covered+revision |
| `depot:7239107237898633441` | `base\quest\main_quests\epilogue\q202\scenes\lipsync\en\q202_06_border_running\cassidy.anims` | 5 | mixed | covered+revision |
| `depot:13385081815450831051` | `base\quest\main_quests\epilogue\q202\scenes\lipsync\en\q202_06_border_running\judy.anims` | 5 | mixed | covered+revision |
| `depot:3337157891420273162` | `base\quest\main_quests\epilogue\q202\scenes\lipsync\en\q202_06_border_running\mitch.anims` | 5 | mixed | covered+revision |
| `depot:12385485915078348650` | `base\quest\main_quests\epilogue\q202\scenes\lipsync\en\q202_06_border_running\panam.anims` | 5 | mixed | covered+revision |
| `depot:7947271196561123969` | `base\quest\main_quests\epilogue\q202\scenes\lipsync\en\q202_06_border_running\v.anims` | 5 | mixed | covered+revision |
| `depot:17851752168022576023` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_01_covered_in_trash\dexter.anims` | 5 | priority | no-twin |
| `depot:15469979294188008803` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_01_covered_in_trash\takemura.anims` | 5 | priority | no-twin |
| `depot:840127881763087579` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_01_covered_in_trash\v.anims` | 5 | priority | no-twin |
| `depot:9391512425056683367` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_07c_johnny_triggers\johnny.anims` | 5 | mixed | covered+revision |
| `depot:2657461653962923837` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_07c_johnny_triggers\misty.anims` | 5 | mixed | covered+revision |
| `depot:15086447954897244036` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_07c_johnny_triggers\stanley_media_radio.anims` | 5 | mixed | covered+revision |
| `depot:18356496226475844763` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_07c_johnny_triggers\v.anims` | 5 | priority | no-twin |
| `depot:5642137220079586674` | `base\quest\main_quests\part1\q101\scenes\lipsync\en\q101_07c_johnny_triggers\victor_vector.anims` | 5 | priority | no-twin |
| `depot:1081544432587240991` | `base\quest\main_quests\part1\q105\scenes\lipsync\en\q105_06b_fingers_interrogation\fingers.anims` | 5 | mixed | covered+revision |
| `depot:7702940184196267599` | `base\quest\main_quests\part1\q105\scenes\lipsync\en\q105_06b_fingers_interrogation\johnny.anims` | 5 | priority | no-twin |

## Incoming `.anims` edge rows by host extension (whole graph)

| Host extension | Edge rows |
| --- | ---: |
| `.ent` | 207,800 |
| `.workspot` | 99,152 |
| `.scene` | 65,848 |
| `.app` | 27,511 |
| `.lipmap` | 7,354 |
| `.streamingsector_inplace` | 3,378 |
| `.cookedprefab` | 978 |
| `.cookedanims` | 820 |
| `.smartobject` | 117 |
| `.(unnamed)` | 46 |

## Limits

- Population/edge-level study over stored import edges of stock251; no animgraph decode, no runtime observation. The full animation decode of all 3,509 existing scene-referenced sets (35,605 entries, 35,604 distinct pairs, 86,659 events) is in planning/p51-animset-census.json and docs/P51_ANIMSET_CENSUS.md.
- Named-scene population: 20,824 .anims keys (3,509 existing, 17,315 missing). All distinct scene keys in scenes.sqlite (8,612 named + 2 unnamed) give 20,829 keys (3,509 existing, 17,320 missing); the 5 unnamed-scene-only missing keys are included in the absent characterization.
- Census describes which existing scene-referenced animsets exist, how scenes reference them and which other host classes import them; it does not prove which animation plays.
- Absent characterization joins the classifications layer (review, kind, lipsyncTwin coverage); it does not create providers and does not force review states.
- No runtime claim is made; runtimeClaimsMade = false.
