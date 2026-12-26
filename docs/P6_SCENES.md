# Phase 6.2 — Scene & Caller-Socket Index

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Local SQLite index: `.local/p6/scenes.sqlite` joined against `.local/p6/quests.sqlite` (`runtimeClaimsMade = false`).

## Coverage Totals

| Metric | Count |
| --- | ---: |
| `scnSceneResource` indexed | 8,667 |
| Distinct scene keys | 8,614 |
| Entry points | 72,809 |
| Exit points | 18,217 |
| Actor slots | 25,209 |
| Player actor slots | 3,692 |
| Prop slots | 9,189 |
| Effect definitions | 1,691 |
| Effect instances | 1,691 |
| Interruption scenarios | 9,667 |
| `scnChoiceNode` chunks | 20,571 |
| `scnSectionNode` chunks | 145,254 |
| `scnDialogLineEvent` chunks | 215,240 |
| `scnQuestNode` chunks | 377,651 |
| P6.1 caller links preserved | 5,827 |
| Distinct scene keys called by P6.1 | 1,992 |
| Called scene keys resolved to decoded `scnSceneResource` | 1,960 |
| Called scene keys **unresolved** (`providers = 0` in stock 2.51) | 32 |
| Scene targets with **2+** distinct call sites (`sid, ordinal, chunk`) | 1,040 |
| Scene targets with **2+** distinct `caller_node_id` values | 807 |
| Scene targets with **2+** distinct caller resources (`sid, ordinal`) | 737 |
| Decoded scene **rows** with P6.1 direct quest callers | 1,961 |
| Decoded scene **rows** with **0** P6.1 direct quest callers | 6,706 |
| Distinct decoded scene **keys** with P6.1 direct quest callers | 1,960 |
| Distinct decoded scene **keys** with **0** P6.1 direct quest callers | 6,654 |

## Duplicate Scene Keys With Callers

- `depot:3972557298831193486`: `sid=34, ordinal=9241` (`caller_count=1`), `sid=34, ordinal=9242` (`caller_count=1`) (explains why row count exceeds distinct key count by 1).

## Unresolved Scene Targets (32)

| Scene Key | Name | Providers | Caller Sites |
| --- | --- | ---: | ---: |
| `depot:10876158190698884641` | `ep1\openworld\street_stories\sts_ep1_02\scenes\sts_ep1_02_chats.scene` | 0 | 2 |
| `depot:1106097587300204071` | `base\quest\minor_quests\mq027\scenes\mq025_00_chickentest.scene` | 0 | 1 |
| `depot:11444508769825276086` | `base\quest\minor_quests\mq027\scenes\mq027_05_stunt_04.scene` | 0 | 1 |
| `depot:1190802698572810368` | `ep1\quest\main_quests\q306\scenes\q306_05_fia_trap.scene` | 0 | 3 |
| `depot:12364305067226653850` | `base\quest\main_quests\part1\q110\scenes\q110_17_to_mikoshi.scene` | 0 | 1 |
| `depot:12978640996507701909` | `base\open_world\street_stories\city_center\downtown\sts_cct_dtn_04\scenes\sts_cct_dnt_04_target_beg_for_help.scene` | 0 | 2 |
| `depot:13592358618541175319` | `ep1\quest\main_quests\q306\scenes\q306_13a_epilogue_myers.scene` | 0 | 1 |
| `depot:14057825663015547065` | `base\quest\side_quests\sq021\scenes\sq021_06_vr_game.scene` | 0 | 8 |
| `depot:14110212044275925050` | `base\quest\main_quests\part1\q105\scenes\q105_02b_road_to_dollhouse.scene` | 0 | 1 |
| `depot:14316417440431686877` | `ep1\quest\main_quests\q306\scenes\q306_00_meeting_reed.scene` | 0 | 2 |
| `depot:14435887631796866382` | `base\quest\minor_quests\mq062\scenes\mq062_stealth_wait.scene` | 0 | 1 |
| `depot:15020036171381204504` | `base\quest\main_quests\part1\q110\scenes\q110_07c_mall_outro.scene` | 0 | 1 |
| `depot:15986257399891051102` | `base\quest\main_quests\prologue\q005\scenes\q005_03_spiderbot_and_preparation.scene` | 0 | 5 |
| `depot:16767617780071913983` | `base\quest\main_quests\part1\q105\scenes\q105_04a_street_search.scene` | 0 | 1 |
| `depot:16948449784896876679` | `base\quest\main_quests\prologue\q000\scenes\q000_00_notell.scene` | 0 | 1 |
| `depot:1869840117981203534` | `base\quest\minor_quests\mq027\scenes\mq027_01_stunt_00.scene` | 0 | 5 |
| `depot:2167213640909340281` | `base\quest\main_quests\part1\q114\scenes\q114_00_victor.scene` | 0 | 1 |
| `depot:2649901545994861050` | `base\quest\main_quests\prologue\q005\scenes\q005_13_escape_netrunner.scene` | 0 | 2 |
| `depot:423803972921137626` | `base\quest\main_quests\part1\q105\definitions\q105_chicken_test.scene` | 0 | 3 |
| `depot:4307049836863075782` | `base\open_world\street_stories\santo_domingo\rancho_corronado\sts_std_rcr_02\scenes\sts_std_rcr_02_scene.scene` | 0 | 8 |
| `depot:4993437454079818981` | `base\quest\minor_quests\mq021\scenes\mq021_00_chicken.scene` | 0 | 2 |
| `depot:5283040878891057074` | `base\quest\minor_quests\mq027\scenes\mq027_03_stunt_02.scene` | 0 | 1 |
| `depot:5516265014719706241` | `base\quest\minor_quests\mq027\scenes\mq027_06_owstunt01.scene` | 0 | 1 |
| `depot:5777236349670829603` | `base\quest\main_quests\prologue\q005\scenes\q005_07_server.scene` | 0 | 1 |
| `depot:5780063222282616510` | `base\quest\side_quests\sq006\scenes\old\sq006_03a_ssi_hq.scene` | 0 | 2 |
| `depot:5953789540037327886` | `base\quest\minor_quests\mq062\scenes\mq062_recon.scene` | 0 | 1 |
| `depot:6891084585530184164` | `ep1\openworld\sandbox_activities\courier_spot\outro_quest\scene\sa_ep1_courier_outro_muamar_start.scene` | 0 | 1 |
| `depot:7179869246410623982` | `base\quest\minor_quests\mq027\scenes\mq027_04_stunt_03.scene` | 0 | 1 |
| `depot:7342337459665855854` | `ep1\quest\main_quests\q305\scenes\q305_02c_lc_vendor.scene` | 0 | 1 |
| `depot:8819906036362768106` | `base\quest\main_quests\part1\q110\scenes\q110_01b_confession.scene` | 0 | 1 |
| `depot:9604405701513486147` | `base\quest\minor_quests\mq027\scenes\mq027_07_owstunt02.scene` | 0 | 1 |
| `depot:9840105987036111132` | `base\quest\main_quests\prologue\q005\scenes\q005_12_escape_techie.scene` | 0 | 3 |

## P5 Evidence Join

- P5.3 priority scene-effect host scenes joined: **4** (`4` total).
- P5.1 smart-object `.anims` sets referenced directly by indexed scenes: **28**.
