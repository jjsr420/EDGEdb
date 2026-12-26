# EDGEdb study index

[GitHub recovery guide](FULL_DATABASE.md) · [Versions and provenance](TOOLCHAIN.md) · [P8 reproduction](P8_REPRODUCTION.md) · [Script order](RUN_ORDER.md)

The 149 entries below cover the original study guides. Public summaries replace personal experiment notes. Machine paths are examples. Paths shown in code for `planning/`, `.local/` and `artifacts/` require local outputs. Exact report checks may require the original working copies of the guides. Use the linked filenames to open a study. Search by subject, phase or filename. The original guides preserve the understanding at the time each was written. The project handoff and PostgreSQL notes cover different parts of the system.

## Start with the project records

| File | What to look for |
|---|---|
| [HANDOFF.md](../HANDOFF.md) | Rebuild options, evidence scope and recovery |
| [CHECKPOINT.md](../CHECKPOINT.md) | Reference counts, source scope and verification |
| [README.md](../README.md) | Getting started and verification |
| [FULL_DATABASE.md](FULL_DATABASE.md) | Download the public backup or source ZIP, recreate all 347 PostgreSQL tables and open the explorer |
| [REDACTION.md](REDACTION.md) | Protect original local studies and migrate older exports |
| [ROADMAP.md](../ROADMAP.md) | Dependencies and exit criteria for each phase |
| [pg/README.md](../pg/README.md) | PostgreSQL, data tables, API and optional preview |
| [pg/UI_HANDOFF.md](../pg/UI_HANDOFF.md) | Later migration history, table names, classifications and UI verification |

## Orientation and operating rules (6)

- [PLAIN_GUIDE.md](PLAIN_GUIDE.md) — The whole database, in plain words
- [USAGE.md](USAGE.md) — Working with EDGEdb
- [ARCHITECTURE.md](ARCHITECTURE.md) — EDGEdb architecture
- [VERIFICATION.md](VERIFICATION.md) — Verification and release plan
- [RULES.md](RULES.md) — EDGEdb rules
- [PUBLIC_UNSHIPPED.md](PUBLIC_UNSHIPPED.md) — Public unshipped-path cross-check

## Build identity, comparisons and source evidence (5)

- [SOURCE_AUDIT.md](SOURCE_AUDIT.md) — Game source audit
- [COMPARE_GAME_SOURCE.md](COMPARE_GAME_SOURCE.md) — Compare a future game installation
- [FRESH_INSTALL.md](FRESH_INSTALL.md) — Fresh 2.51 comparison
- [SOURCE_ALTERNATIVES.md](SOURCE_ALTERNATIVES.md) — Matching resources across versions
- [SOURCE_CACHES.md](SOURCE_CACHES.md) — Script and gameplay cache inputs

## Programming interfaces, maintenance and release (4)

- [P10_PREP.md](P10_PREP.md) — Phase 10 — Preparation & Readiness Baseline
- [P10_PACKAGING.md](P10_PACKAGING.md) — Phase 10.3 — Local Packaging, Migration & Rights Guide
- [P10_MAINTENANCE.md](P10_MAINTENANCE.md) — Phase 10.5 — Maintenance & Patch Validation Runbook
- [P10_EXIT.md](P10_EXIT.md) — Phase 10 — Shared Offline EDGEkit Release Exit Summary

## Resource structure, world indexes and Phase 3 (17)

- [STRUCTURES.md](STRUCTURES.md) — Inside a game resource
- [WORLD.md](WORLD.md) — World atlas and compiled records
- [WORLD-RESOLUTION.md](WORLD-RESOLUTION.md) — World resource resolution
- [TRAFFIC.md](TRAFFIC.md) — Traffic workspots
- [TRAFFIC_EXCEPTIONS.md](TRAFFIC_EXCEPTIONS.md) — Phase 3 · Traffic exceptions
- [ANIMATION.md](ANIMATION.md) — How a smart object points to an animation
- [ANIMATION_SEMANTICS.md](ANIMATION_SEMANTICS.md) — Motion selection
- [IMPACT.md](IMPACT.md) — Variant and material impact
- [SECTOR_LOOKS.md](SECTOR_LOOKS.md) — Mesh selections in world sectors
- [PHASE3.md](PHASE3.md) — Six whole-game investigations
- [QUEST_IDENTITIES.md](QUEST_IDENTITIES.md) — EDGEdb • Placement identities
- [EQUIPMENT.md](EQUIPMENT.md) — EDGEdb • Equipment and loot
- [CHAIN_GAPS.md](CHAIN_GAPS.md) — Material parent gaps
- [SELECTION.md](SELECTION.md) — Phase 3 completion
- [SELECTION_ANIMATION.md](SELECTION_ANIMATION.md) — Animation priority
- [SELECTION_EQUIPMENT.md](SELECTION_EQUIPMENT.md) — EDGEdb • Equipment selection
- [SELECTION_RIGS.md](SELECTION_RIGS.md) — Phase 3 · Host-specific rig selection

## Phase 4 gameplay data, script analysis and comparisons (6)

- [PHASE4.md](PHASE4.md) — Gameplay records, scripts and conditions
- [TWEAKDB_INVENTORY.md](TWEAKDB_INVENTORY.md) — TweakDB gap inventory — consolidated state
- [P4_SCRIPTS.md](P4_SCRIPTS.md) — Compiled gameplay scripts
- [P4_INVESTIGATIONS.md](P4_INVESTIGATIONS.md) — Phase 4 investigations
- [P4_EXIT.md](P4_EXIT.md) — Phase 4 offline verification
- [P4_ACCEPTANCE.md](P4_ACCEPTANCE.md) — P4 · The acceptance-decision package

## Phase 4 follow-up experiments (8)

- [P4_R1_BOUNDARIES.md](P4_R1_BOUNDARIES.md) — P4 · R1 experiment boundaries — the four questions that size the resource queue
- [P4_R1_FINAL.md](P4_R1_FINAL.md) — P4 · R1 four-experiment arc — closing record
- [P4_R1_OBSERVATION_ATLAS.md](P4_R1_OBSERVATION_ATLAS.md) — P4 · R1 live observation — atlas slot selection: two device families strictly cleared, family devices still unidentified
- [P4_R1_OBSERVATION_LIPSYNC.md](P4_R1_OBSERVATION_LIPSYNC.md) — P4 · R1 live observation — the lip-sync map selector resolves via the twins
- [P4_R1_OBSERVATION_MATERIAL.md](P4_R1_OBSERVATION_MATERIAL.md) — P4 · R1 live observation — material-override inheritance: the fallback renders, nothing breaks
- [P4_R1_RUNBOOK.md](P4_R1_RUNBOOK.md) — P4 · R1 runbook — how each approved experiment runs
- [P4_R2_BOUNDARIES.md](P4_R2_BOUNDARIES.md) — P4 · R2 experiment boundaries — the four questions that close the resource queue
- [P4_R2_RUNBOOK.md](P4_R2_RUNBOOK.md) — P4 · R2 runbook — how each approved experiment runs

## Phase 4 specialist studies (24)

- [P4_CHAIN.md](P4_CHAIN.md) — Conditional item effects
- [P4_CONDITIONS.md](P4_CONDITIONS.md) — Gameplay conditions
- [P4_CONSUMERS.md](P4_CONSUMERS.md) — Missing resource consumers
- [P4_CONTEXT.md](P4_CONTEXT.md) — Caller and event context
- [P4_CPO_ITEMS.md](P4_CPO_ITEMS.md) — CPO enemy inventory records — reference-driven explanation (offline)
- [P4_DECISIONS.md](P4_DECISIONS.md) — Action and combat decisions
- [P4_DETACHED_FIELDS.md](P4_DETACHED_FIELDS.md) — Detached record-prefix loose flats
- [P4_DISPATCH.md](P4_DISPATCH.md) — How scripts choose the next function
- [P4_DOMAINS.md](P4_DOMAINS.md) — Seven gameplay families
- [P4_EXECUTION.md](P4_EXECUTION.md) — Following a compiled script
- [P4_FALLBACKS.md](P4_FALLBACKS.md) — Phase 4 · Alternatives and exclusions
- [P4_FLATS.md](P4_FLATS.md) — Unassigned flat fields — characterization pilot
- [P4_FLAT_LIVE.md](P4_FLAT_LIVE.md) — Live routes to the unassigned flat fields
- [P4_LOOT.md](P4_LOOT.md) — Equipment exceptions revisited
- [P4_OWNERSHIP.md](P4_OWNERSHIP.md) — Player states and field ownership
- [P4_PERK.md](P4_PERK.md) — Perk purchase packages
- [P4_PREDICATES.md](P4_PREDICATES.md) — Remaining conditions and timer evidence
- [P4_PROVIDERS.md](P4_PROVIDERS.md) — Phase 4 · Physical resource evidence
- [P4_RECEIVERS.md](P4_RECEIVERS.md) — Which method can run?
- [P4_RESOLUTION.md](P4_RESOLUTION.md) — Missing records and competing names
- [P4_RESOURCE_TRIAGE.md](P4_RESOURCE_TRIAGE.md) — Resource-queue triage attestation
- [P4_SCRIPT_DIFF.md](P4_SCRIPT_DIFF.md) — Comparing stock scripts
- [P4_TRIAGE_FINDINGS.md](P4_TRIAGE_FINDINGS.md) — Priority-triage records — Regina cyberpsycho rewards & the TEST harness (offline)
- [P4_VERSIONS.md](P4_VERSIONS.md) — What changed from 2.5 to 2.51?

## Repairs, resolutions and closure studies (21)

- [REPAIRS.md](REPAIRS.md) — Repairs and open gaps
- [CLOSE_CONDITIONS.md](CLOSE_CONDITIONS.md) — Conditional branches and cooldowns
- [CLOSE_LOOT.md](CLOSE_LOOT.md) — Additional loot spellings
- [CLOSE_MATERIALS.md](CLOSE_MATERIALS.md) — Comparing the material inputs
- [CLOSE_NAMES.md](CLOSE_NAMES.md) — Names for stock archive entries
- [CLOSE_RESOURCES.md](CLOSE_RESOURCES.md) — Gameplay resource spellings and comparison records
- [CLOSE_WORLD.md](CLOSE_WORLD.md) — World identities and physical evidence
- [REPAIR_ANIMATION.md](REPAIR_ANIMATION.md) — Animation weights, motion groups and player states
- [REPAIR_CONDITIONS.md](REPAIR_CONDITIONS.md) — Compiled condition follow-up
- [REPAIR_MEDIA.md](REPAIR_MEDIA.md) — Media directories and sound events
- [REPAIR_PILOT.md](REPAIR_PILOT.md) — Donor animation evidence
- [REPAIR_RECORDS.md](REPAIR_RECORDS.md) — Missing loot and record classes
- [REPAIR_RECORD_NAMES.md](REPAIR_RECORD_NAMES.md) — Record-name repairs (offline, evidence-backed)
- [REPAIR_SCRIPTS.md](REPAIR_SCRIPTS.md) — Script evidence from stock templates
- [REPAIR_SPATIAL.md](REPAIR_SPATIAL.md) — Traffic spatial index
- [REPAIR_STRUCTURES.md](REPAIR_STRUCTURES.md) — Structural readback and local ownership
- [REPAIR_WORLD.md](REPAIR_WORLD.md) — Lane topology and workspot evidence
- [RESOLVE_HANDLERS.md](RESOLVE_HANDLERS.md) — Remaining handlers and cooldown start fields
- [RESOLVE_LOOT.md](RESOLVE_LOOT.md) — Loot at the actual placement
- [RESOLVE_SCRIPTS.md](RESOLVE_SCRIPTS.md) — How much can the stored scripts tell us about a call?
- [RESOLVE_WORLD.md](RESOLVE_WORLD.md) — Additional prefab and mesh names

## Tracing missing resources and native behavior (21)

- [RE_CLASS_FIELDS.md](RE_CLASS_FIELDS.md) — What a class name under RTDB can tell us
- [RE_COVER.md](RE_COVER.md) — What happens to cover_action.csv
- [RE_DODGES.md](RE_DODGES.md) — What requests the nine Kerenzikov dodge effects?
- [RE_FACIAL.md](RE_FACIAL.md) — Facial animation selection in stock 2.51
- [RE_IMPORT_FLAGS.md](RE_IMPORT_FLAGS.md) — Why two missing references can be packaged differently
- [RE_LIPMAP.md](RE_LIPMAP.md) — How the English lip-sync map is selected
- [RE_ORPHAN_GROUPS.md](RE_ORPHAN_GROUPS.md) — The 19 unlisted item, test and character targets
- [RE_RECORD_LOOKUP.md](RE_RECORD_LOOKUP.md) — How the game reads RTDB fields and records
- [RE_REDIRECTS.md](RE_REDIRECTS.md) — Does the stock loader swap any of the twelve missing keys?
- [RE_WORLD_PATHS.md](RE_WORLD_PATHS.md) — Why the Night City world path is missing
- [TRACE_APPEARANCES.md](TRACE_APPEARANCES.md) — Appearance field trace
- [TRACE_DISPATCH.md](TRACE_DISPATCH.md) — Which receiver can reach this call?
- [TRACE_DONOR.md](TRACE_DONOR.md) — Twelve stock animation and effect references
- [TRACE_INKATLAS.md](TRACE_INKATLAS.md) — Widget texture atlas references
- [TRACE_MATERIALS.md](TRACE_MATERIALS.md) — Where the missing material parents are used
- [TRACE_RECORDS.md](TRACE_RECORDS.md) — A missing record can still have stored fields
- [TRACE_REMAINING.md](TRACE_REMAINING.md) — Remaining stock gaps trace
- [TRACE_SCENES.md](TRACE_SCENES.md) — Dialogue event routes
- [TRACE_TEXT.md](TRACE_TEXT.md) — Which missing localization paths have stored text evidence?
- [TRACE_VIDEOS.md](TRACE_VIDEOS.md) — Three recorded video digest mismatches
- [TRACE_WIDGETDEPS.md](TRACE_WIDGETDEPS.md) — Widget dependencies

## Classifications, comparison methods and evidence (10)

- [CLASSIFICATIONS.md](CLASSIFICATIONS.md) — Reading the stock 2.51 gaps
- [EVIDENCE.md](EVIDENCE.md) — Six checks for every missing reference
- [LIPSYNC_TWINS.md](LIPSYNC_TWINS.md) — Localized lip-sync twins and scene revisions
- [CLASSIFY_ANIMS.md](CLASSIFY_ANIMS.md) — Missing animation files in stock 2.51
- [CLASSIFY_JSON.md](CLASSIFY_JSON.md) — Localization requests in stock 2.51
- [CLASSIFY_PHYSICAL.md](CLASSIFY_PHYSICAL.md) — Stock physical references beyond the twelve
- [CLASSIFY_RESOURCES.md](CLASSIFY_RESOURCES.md) — Material, UI, world and other resource references
- [EVIDENCE_HISTORY.md](EVIDENCE_HISTORY.md) — Stock history of 27,530 absent resource keys
- [EVIDENCE_PATTERNS.md](EVIDENCE_PATTERNS.md) — What missing paths can tell us
- [EVIDENCE_STRUCTURE.md](EVIDENCE_STRUCTURE.md) — Structural evidence for stock 2.51

## Phases 5 and 6 motion, quests and scene relationships (12)

- [P5_EXIT.md](P5_EXIT.md) — Phase 5 Scoped Offline Exit Report
- [P5_RECOVERY.md](P5_RECOVERY.md) — Phase 5 Offline Recovery (`P5.1`–`P5.4`)
- [P51_ANIMSET_CENSUS.md](P51_ANIMSET_CENSUS.md) — P5.1 — Full decoded scene-referenced animset census (Offline)
- [P51_CLOSURE.md](P51_CLOSURE.md) — P5.1 Closure — Animset Population Census & Absent-in-Stock Study (Offline)
- [P6_KICKOFF.md](P6_KICKOFF.md) — Phase 6 Kickoff — Quests, Scenes, Dialogue & Presentation
- [P6_QUESTS.md](P6_QUESTS.md) — Phase 6.1 — Quest Control-Flow Index
- [P6_SCENES.md](P6_SCENES.md) — Phase 6.2 — Scene & Caller-Socket Index
- [P6_PRESENTATION.md](P6_PRESENTATION.md) — Phase 6.3 — Dialogue, Localization & Language Coverage
- [P6_UI.md](P6_UI.md) — Phase 6.4 — UI, Journal, Atlas & Style Traceability
- [P6_INDIRECT_REACH.md](P6_INDIRECT_REACH.md) — P6 — Indirect Scene → `.anims` Reachability (Offline)
- [P6_ANIM_JOIN.md](P6_ANIM_JOIN.md) — P5 × P6 — Scene → Animation Event Join (Offline)
- [P6_EXIT.md](P6_EXIT.md) — Phase 6 Exit Report — Offline (`P6.1`–`P6.5`)

## Phase 7 world and activation (6)

- [P7_KICKOFF.md](P7_KICKOFF.md) — Phase 7 Kickoff — World, Streaming & Spatial Queries (Offline)
- [P7_WORLD.md](P7_WORLD.md) — Phase 7.1 — World, Block & Streaming-Sector Index
- [P7_INFRA.md](P7_INFRA.md) — Phase 7.2 — Shared Infrastructure Support Matrix (Offline)
- [P7_SPATIAL.md](P7_SPATIAL.md) — Phase 7.3 — Spatial Lookup & Shared-Asset Instances (Offline)
- [P7_ACTIVATION.md](P7_ACTIVATION.md) — Phase 7.4 — Activation Rules & Explicit P6 Route Join (Offline)
- [P7_EXIT.md](P7_EXIT.md) — Phase 7.5 — Exit Report (Offline)

## Phase 8 scope, live evidence and later closure (7)

- [ADVANCE_TRACES_P8.md](ADVANCE_TRACES_P8.md) — Mesh/Cache/Parent Traces, Animation Exposure Tiers & P8.1 Schema
- [P8_EXPERIMENT_HANDOFF.md](P8_EXPERIMENT_HANDOFF.md) — P8 experiment hand-off
- [P8_BOUNDARY.md](P8_BOUNDARY.md) — P8.2 — Experiment boundary: RTDB.SquadFenceBase
- [P8_OBSERVATION.md](P8_OBSERVATION.md) — Phase 8.3 — Live Observation: RTDB.SquadFenceBase
- [P8_EXIT.md](P8_EXIT.md) — Phase 8.4 — Scoped Live Observation Rollup
- [P8_RUNBOOK.md](P8_RUNBOOK.md) — P8 run book — what each open prediction needs
- [P8_OWNER_CLOSURE.md](P8_OWNER_CLOSURE.md) — P8 — Owner Closure of the Live Verification Session (2026-12-22)

## Phase 9 build differences (2)

- [P9_DIFF.md](P9_DIFF.md) — Phase 9 — Cross-Build Diff: stock 2.5 vs stock 2.51
- [P9_EXIT.md](P9_EXIT.md) — Phase 9 — Offline Exit Summary
