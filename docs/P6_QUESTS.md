# Phase 6.1 — Quest Control-Flow Index

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Local SQLite index: `.local/p6/quests.sqlite` (read-only inputs; `runtimeClaimsMade = false`).

## Coverage Totals

| Metric | Count |
| --- | ---: |
| `questQuestResource` indexed | 738 |
| `questQuestPhaseResource` indexed | 3,908 |
| Total quest/phase resources | 4,646 |
| `questGraphDefinition` chunks | 23,125 |
| Quest node chunks (`quest*NodeDefinition`) | 451,415 |
| Socket chunks (`questSocketDefinition`) | 1,564,184 |
| Connection chunks (`graphGraphConnectionDefinition`) | 506,800 |
| Fact setters (`questSetVar_NodeType`) | 30,171 |
| Fact conditions (`questVarComparison_ConditionType`) | 32,461 |
| Scene call nodes (`questSceneNodeDefinition` with `sceneFile` import) | 5,827 |
| Phase call nodes (`questPhaseNodeDefinition` with `phaseResource` import) | 5,982 |
| Distinct scene targets called | 1,992 |
| Scene targets with **2+** distinct call sites (`sid, ordinal, chunk`) | 1,040 |
| Scene targets with **2+** distinct `node_id` values | 807 |
| Scene targets with **2+** distinct caller resources (`sid, ordinal`) | 737 |

## Top Quest Node Classes

| Node Class | Count |
| --- | ---: |
| `questPauseConditionNodeDefinition` | 101,570 |
| `questSpawnManagerNodeDefinition` | 35,459 |
| `questFactsDBManagerNodeDefinition` | 30,172 |
| `questInputNodeDefinition` | 26,037 |
| `questJournalNodeDefinition` | 23,702 |
| `questPhaseNodeDefinition` | 23,269 |
| `questOutputNodeDefinition` | 22,147 |
| `questConditionNodeDefinition` | 21,489 |
| `questLogicalHubNodeDefinition` | 17,624 |
| `questEventManagerNodeDefinition` | 13,271 |
| `questVehicleNodeDefinition` | 12,182 |
| `questWorldDataManagerNodeDefinition` | 11,490 |
| `questInteractiveObjectManagerNodeDefinition` | 10,301 |
| `questCharacterManagerNodeDefinition` | 9,652 |
| `questCombatNodeDefinition` | 9,603 |
| `questDeletionMarkerNodeDefinition` | 8,298 |
| `questCutControlNodeDefinition` | 7,030 |
| `questSceneNodeDefinition` | 5,827 |
| `questLogicalXorNodeDefinition` | 5,510 |
| `questLogicalAndNodeDefinition` | 5,353 |

## Top Fact Comparison Types

| Comparison | Count |
| --- | ---: |
| `(default:Equal)` | 13,583 |
| `Equal` | 8,329 |
| `GreaterOrEqual` | 8,019 |
| `Less` | 2,123 |
| `LessOrEqual` | 310 |
| `NotEqual` | 97 |
