# Phase 7.2 — Shared Infrastructure Support Matrix (Offline)

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Derived from `.local/p7/world.sqlite` (`sector_node_classes`) and `planning/p7-kickoff.json` (`rootCounts`); `runtimeClaimsMade = false`.

## Domain Support Matrix

| Domain | Distinct Node Classes | Total Chunks | Share of Chunks | Top Classes |
| --- | ---: | ---: | ---: | --- |
| `other` | 105 | 2,427,744 | 39.1% | `physicsFilterData` (1,103,253), `worldSmartObjectNode` (255,405), `gameCoverDefinition` (233,611) |
| `geometry` | 32 | 1,528,269 | 24.6% | `worldInstancedDestructibleMeshNode` (985,729), `worldEntityProxyMeshNode` (101,883), `worldOffMeshSmartObjectUserData` (98,909) |
| `population_spawners` | 20 | 798,867 | 12.9% | `worldEntityNode` (272,405), `worldAISpotNode` (173,450), `entEntityInstanceData` (152,268) |
| `vegetation` | 3 | 465,116 | 7.5% | `worldFoliageNode` (382,108), `worldFoliageCompiledResource` (77,620), `worldCookedFoliageDestructionNode` (5,388) |
| `lighting` | 14 | 310,820 | 5.0% | `worldStaticLightNode` (280,819), `worldReflectionProbeNode` (13,837), `worldLightChannelVolumeNode` (6,800) |
| `roads_traffic` | 10 | 204,527 | 3.3% | `AITrafficWorkspotCompiled` (123,654), `AITrafficExternalWorkspotDefinition` (44,447), `worldTrafficCompiledNode` (12,189) |
| `audio` | 13 | 196,993 | 3.2% | `audioAmbientAreaSettings` (78,221), `worldStaticSoundEmitterNode` (62,326), `worldCookedAcousticSectorNode` (21,752) |
| `prefabs_effects` | 4 | 118,959 | 1.9% | `worldStaticParticleNode` (100,873), `worldEffectNode` (18,043), `gameEffectTriggerNode` (22) |
| `navigation` | 4 | 69,955 | 1.1% | `worldNavigationNode` (34,607), `worldNavigationTileResource` (34,607), `AIPatrolPathParameters` (739) |
| `collision` | 6 | 52,258 | 0.8% | `worldCookedCollisionNode` (27,216), `worldTriggerAreaNode` (21,166), `worldCrowdNullAreaNode` (3,736) |
| `terrain` | 1 | 31,610 | 0.5% | `worldTerrainCollisionNode` (31,610) |

## Descriptor vs Decoded Sector Reconciliation

- Block descriptors referencing a sector key: **50,087** (**26,386** distinct keys).
- Distinct decoded `worldStreamingSector` keys: **26,386** (**47,988** decoded rows).
- Described sector keys resolved to a decoded sector: **26,386**.
- Described sector keys **unresolved** (`providers = 0` or undecoded): **0**.

## Limits

- Classification is deterministic by node-class name tokens; `other` holds unclassified node/helper classes.
- 0 distinct sector keys referenced by `worldStreamingBlock.descriptors` are not in decoded `sectors` (0 with `providers = 0`).
- Counts reflect decoded CR2W chunks across all 47,988 stock PC 2.51 `worldStreamingSector` rows; no runtime streaming claim is made.
