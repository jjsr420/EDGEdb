# Phase 6 Kickoff — Quests, Scenes, Dialogue & Presentation

- Catalog: `stock251` (snapshot `207aaafddfd6...`, structure generation `499bcbf92092...`).
- Mode: **built offline** from decoded stock data; no live run, no save access, no mods, no playback claims.
- Dependency status: **P4 complete**, **P5 complete** within its offline scope.

## Measured Decoded Input Inventory (`stock251`)

| CR2W Root Class | Decoded Entries (`sid`, `ordinal`) |
| --- | ---: |
| `questQuestResource` | 738 |
| `questQuestPhaseResource` | 3,908 |
| `scnSceneResource` | 8,667 |
| `JsonResource` | 74,072 |
| `inkWidgetLibraryResource` | 1,702 |
| `inkTextureAtlas` | 1,355 |
| `inkStyleResource` | 208 |
| `gameJournalResource` | 3 |

## Installed Language & Voice Pack Baseline

- Installed text languages (**19**, **38** archives across `content` + `ep1`): `ar, cs, de, en, es-es, es-mx, fr, hu, it, ja, ko, pl, pt, ru, th, tr, ua, zh-cn, zh-tw`.
- Installed voice languages (**1**, **2** archives across `content` + `ep1`): `en`.
- Text languages **without** an installed voice pack (**18**): `ar, cs, de, es-es, es-mx, fr, hu, it, ja, ko, pl, pt, ru, th, tr, ua, zh-cn, zh-tw` (must be distinguished from missing dialogue keys in P6.3).

## Work Packages

| ID | Title | Status | Primary Inputs |
| --- | --- | --- | --- |
| `P6.1` | Reconstruct control flow | `ready` | `questQuestResource`, `questQuestPhaseResource` |
| `P6.2` | Connect scenes | `ready` | `scnSceneResource`, `planning/p5-recovery.json`, `planning/p5-motion-index.json` |
| `P6.3` | Link presentation assets | `ready` | `JsonResource`, `lang_*_text.archive`, `lang_*_voice.archive` |
| `P6.4` | Extend to interface assets | `ready` | `inkWidgetLibraryResource`, `inkTextureAtlas`, `inkStyleResource`, `gameJournalResource` |
| `P6.5` | Evaluate branches | `ready` | `P6.1 index`, `P6.2 index` |

## Recommended Build Order

1. **P6.1 first** — Quest control-flow index (`questQuestResource` + `questQuestPhaseResource`): nodes, input/output sockets, subgraphs, facts, timers, interrupts, multiple entry paths.
2. **P6.2 second** — Scene graph & caller-socket connector (`scnSceneResource`), joining verified P5 evidence where available.
3. **P6.3 third** — Dialogue, subtitle, localization, and installed-language voice/lipsync coverage (`JsonResource` + 40 lang/voice archives).
4. **P6.4 fourth** — UI/journal/atlas/style traceability (`inkWidgetLibraryResource`, `inkTextureAtlas`, `inkStyleResource`, `gameJournalResource`).
5. **P6.5 last** — Bounded fact-comparison branch evaluator over P6.1 + P6.2 (testing all 5 exit criteria including T10).

## Exit Criteria (`ROADMAP.md`)

- Two caller sockets to the same scene remain distinct.
- A supplied fact excludes one route.
- Removing that fact restores uncertainty.
- A missing language pack is distinguished from a missing dialogue key.
- Static analysis makes no assertion of successful playback.
