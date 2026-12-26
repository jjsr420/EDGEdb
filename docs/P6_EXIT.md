# Phase 6 Exit Report — Offline (`P6.1`–`P6.5`)

- Catalog: `stock251` (snapshot `207aaafddfd6...`, generation `499bcbf92092...`).
- Status: **`passed-offline`** (`allChecksPassed = True`, `runtimeClaimsMade = False`). Phase 6 exit checks pass; the P5 × P6 scene-to-animation-event join is **complete** for all 3,509 existing scene-referenced sets (`seam.joinComplete = true`, zero remaining; see Open Items & Seam Status).

## Five Exit Checks (`ROADMAP.md`)

| # | Check | Kind | Passed | Evidence |
| --- | --- | --- | :---: | --- |
| 1 | `twoCallerSocketsRemainDistinct` | `check` | YES | Scene `depot:10000775688511553383` keeps 2 distinct caller nodes from 2 distinct caller resources (totals: 1,040 ≥2 call sites, 807 ≥2 distinct node IDs, 737 ≥2 distinct caller resources). |
| 2 | `suppliedFactExcludesOneRoute` | `check` | YES | Fact `ch05_just_ads_ad` (Equal 5) evaluates to `true` for `5` and `false` for `6` (excludes route). |
| 3 | `removingFactRestoresUncertainty` | `check` | YES | Removing `ch05_just_ads_ad` yields `unknown` (uncertainty restored). |
| 4 | `missingLanguagePackDistinctFromMissingKey` | `check` | YES | Live stock251 check: `en`+depot:41568544449178 -> `present`, `en`+`depot:0` -> `missing-dialogue-key`, `ja`+depot:41568544449178 -> `missing-language-pack`. |
| 5 | `staticAnalysisMakesNoPlaybackClaim` | `regression-pin` | YES | Regression-pin: all 5 upstream Phase 6 evidence JSONs carry `runtimeClaimsMade = false` and regex prose scan across 5 P6 docs found 0 affirmative playback-claim hits (regression-pin only, not semantic proof). |

## Phase 6 Artifact Coverage

- **P6.1**: `738` quests + `3,908` quest phases (`451,415` nodes, `506,800` connections).
- **P6.2**: `8,667` decoded scene rows (`8,614` distinct keys); `5,827` caller links across `1,992` distinct called scene keys (`1,960` resolved, **`32` unresolved with `providers = 0`**).
  - Multi-target definitions published separately: **`1,040`** with ≥2 distinct call sites (`sid, ordinal, chunk`), **`807`** with ≥2 distinct `caller_node_id`, **`737`** with ≥2 distinct caller resources (`sid, ordinal`).
  - Row vs key reconciliation: `1,961` + `6,706` = `8,667` rows; `1,960` + `6,654` = `8,614` distinct keys (1 duplicate scene key has callers: `depot:3972557298831193486`).
- **P6.3**: `40` archives (`73,055` text providers, `120,516` voice providers, `18` text languages missing voice pack in this stock installation).
- **P6.4**: `3,268` UI/journal resources (`61,622` atlas parts, `112,319` journal entry chunks).

## Open Items & Seam Status

- `seam.joinComplete = true` — source `planning/p6-anim-join.json`; seam checks passed: 6 / 6 (`allChecksPassed = true`).
- Direct scene join: 3509 of 3509 sets, 35604 of 35604 pairs and 86,659 of 86,659 events. Remaining outside the direct join: 0 sets, 0 pairs and 0 events.
- Closed P5-scope item(s): `P5.1-graph-ownership`, `P5.1-animset-population-coverage`, `P5.1-scene-anims-absent-in-stock`.
- Open P5-scope item(s): (none).
- Closed P6-scope item(s): `P6-indirect-scene-reachability`.

## Limits

- Offline static analysis of stock PC 2.51: built without a live run; no save access, mods or playback assertions.
- 32 of 1,992 distinct scene targets called by quests have `providers = 0` in stock PC 2.51 (itemized in `planning/p6-scenes.json` and `docs/P6_SCENES.md`).
- 1 duplicate decoded scene key has quest callers (`depot:3972557298831193486`, `sid=34`, `ordinal=9241/9242`), reconciling 1,961 scene rows vs 1,960 distinct keys with callers.
- 18 of 19 installed text languages have no installed voice pack in this stock installation (optional storefront audio downloads; not an EDGEdb defect).
- Check 5 (`staticAnalysisMakesNoPlaybackClaim`) is a regression-pin (flag + regex scan), not a semantic proof over prose.
- Closed P6-scope item `P6-indirect-scene-reachability` (`indirect-route-run`): the indirect scene reachability route has been run (docs/P6_INDIRECT_REACH.md); on the earlier 30-set sample the workspot route recovered 1 set (+4 pairs, +8 events) and the entity-template route had no scene entry point. The direct scene join (`seam.joinComplete = true`, `allChecksPassed = true`) now covers 3509 of 3509 sets, 35604 of 35604 pairs and 86,659 of 86,659 events using the full decoded census (planning/p51-animset-census.json); remaining sets, pairs and events are 0, 0 and 0. All 3,509 existing scene-referenced sets join directly; 17,315 scene-referenced `.anims` keys have no stock provider and remain absent negative evidence.
- Closed upstream P5-scope items: `P5.1-graph-ownership` (mis-scoped: `animAnimGraph` has no animset-typed property or property path), `P5.1-animset-population-coverage` (population-census: all 3,509 existing scene-referenced animsets decoded — 35,605 entries, 35,604 distinct pairs, 86,659 events, 43,801 scene edges) and `P5.1-scene-anims-absent-in-stock` (absent-characterized: 17,320 of 20,829 scene-referenced `.anims` keys across all scene copies absent in stock: 17,315 named-scene of 20,824 + 5 unnamed-only; all classified with no provider created); recorded in planning/p6-anim-join.json, planning/p51-animset-census.json and planning/p5-motion-index.json.
- Dynamic runtime fact side effects, live quest state transitions, and live audio/subtitle playback are outside offline scope.
