# Phase 7.1 — World, Block & Streaming-Sector Index

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Local SQLite index: `.local/p7/world.sqlite` (read-only inputs; `runtimeClaimsMade = false`).

## Coverage Totals

| Metric | Count |
| --- | ---: |
| `worldWorldListResource` indexed | 1 |
| `worldStreamingWorld` indexed | 2 |
| `worldStreamingBlock` indexed | 5 |
| Block sector descriptors | 50,087 |
| Descriptors with 3D `streamingBox` bounds | 50,087 |
| Descriptors missing 3D bounds | 0 |
| Conditional/layer `variants` rows | 34,544 |
| `worldStreamingSector` rows indexed | 47,988 |
| Distinct decoded sector keys | 26,386 |
| Decoded sector rows matched to a block descriptor | 47,988 |
| Decoded sector rows **without** a block descriptor | 0 |
| Total `nodes` array count across sectors | 3,503,272 |
| Total `nodeRefs` array count across sectors | 2,232,139 |
| `worldStreamingSectorInplaceContent` indexed | 7,324 |

## Sector Categories (Decoded Sectors)

| Category | Count |
| --- | ---: |
| `Exterior` | 31,347 |
| `Navigation` | 7,657 |
| `Interior` | 5,934 |
| `Quest` | 3,041 |
| `AlwaysLoaded` | 9 |

## Top 20 Node Classes Inside `worldStreamingSector`

| Node Class | Chunk Count |
| --- | ---: |
| `physicsFilterData` | 1,103,253 |
| `worldInstancedDestructibleMeshNode` | 985,729 |
| `worldFoliageNode` | 382,108 |
| `worldStaticLightNode` | 280,819 |
| `worldEntityNode` | 272,405 |
| `worldSmartObjectNode` | 255,405 |
| `gameCoverDefinition` | 233,611 |
| `worldAISpotNode` | 173,450 |
| `AIActionSpot` | 170,351 |
| `worldWaterPatchNode` | 154,121 |
| `entEntityInstanceData` | 152,268 |
| `AITrafficWorkspotCompiled` | 123,654 |
| `worldEntityProxyMeshNode` | 101,883 |
| `worldStaticParticleNode` | 100,873 |
| `worldOffMeshSmartObjectUserData` | 98,909 |
| `communitySpawnPhase` | 78,522 |
| `audioAmbientAreaSettings` | 78,221 |
| `worldFoliageCompiledResource` | 77,620 |
| `AreaShapeOutline` | 73,242 |
| `CMaterialInstance` | 63,328 |
