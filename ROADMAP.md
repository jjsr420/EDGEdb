# EDGEdb development roadmap

**Planning edition 21 · 21 December 2026 UTC · 11 phases**

**All eleven phases passed their scoped checks: P0–P7, P9 and P10 complete offline; P8 passed-scoped-live for one prediction only (`p8-tdb-squad-fence-base`; 1 of 15 observed, 14 unobserved; the only runtime claim). The P5×P6 join is complete (`seam.joinComplete = true`): all 3,509 existing scene-referenced sets, 35,604 pairs and 86,659 events are joined with zero remaining, and all four seam items are closed (`P5.1-graph-ownership` mis-scoped; `P5.1-animset-population-coverage` population-census; `P5.1-scene-anims-absent-in-stock` absent-characterized; `P6-indirect-scene-reachability` indirect-route-run). Selected 2.5_RedModFix and 2.51 files.** P5.1–P5.5 and the five scoped offline exit checks are complete within the declared offline scope. The [scoped Phase 5 exit report](docs/P5_EXIT.md), exit evidence (`planning/p5-exit.json`), motion and event index and vendor reader (`artifacts/P5Motion.html`) and behavior/effect/selector and case reader (`artifacts/P5Analysis.html`) cover stock `2.5` and `2.51` with no runtime claims. P5.1 indexes 622 decoded smart-object pairs and 3,952 event records; the 17,520 missing `.anims` files stay an exposure summary. **The P5 × P6 animation-event join is complete** ([join status](docs/P6_ANIM_JOIN.md), seam block (`planning/p6-anim-join.json`), `seam.joinComplete = true`, zero remaining): the full decoded census ([census](docs/P51_ANIMSET_CENSUS.md)) covers all 3,509 existing scene-referenced sets (35,605 animation entries, 35,604 distinct pairs, 86,659 events), and 43,801 scene import edge rows join 3,509 of 3,509 sets, 35,604 of 35,604 pairs and 86,659 of 86,659 events. **All seam items are closed and none remain open:** `P5.1-graph-ownership` (mis-scoped: `animAnimGraph` has no animset-typed property or property path), `P5.1-animset-population-coverage` (population-census: full decoded 3,509-set census), `P5.1-scene-anims-absent-in-stock` (absent-characterized: 17,320 of 20,829 scene-referenced `.anims` keys across all scene copies have no provider in stock — 17,315 named-scene of 20,824 + 5 unnamed-only; all classified, no provider created) and `P6-indirect-scene-reachability` (indirect-route-run: workspot route recovered 1 set on the earlier 30-set sample; entity-template route has no scene entry point; all existing scene-referenced sets now join directly). The offline repair review (`artifacts/Repairs.html`) and [remaining evidence](docs/REPAIRS.md) supersede earlier residual counts where the new studies revisited them. The original phase exits remain reproducible. Stock omissions, inferred layouts, comparison candidates and unobserved engine choices stay visible as separate findings.

## Purpose and decisions

**Reader who is not technical?** The whole database is explained without jargon in the plain guide (`artifacts/PlainGuide.html`) ([text version](docs/PLAIN_GUIDE.md)).

Open all six checks (`artifacts/Evidence.html`) · [Guide](docs/EVIDENCE.md) · Machine index (`planning/evidence.json`) · Full evidence as JSON Lines (`planning/evidence.jsonl`)

**Six checks for every reference.** The stock 2.51 study covers all 27,530 resource keys, including the previously explained set. Each row preserves stored callers, naming patterns, version history, structural comparisons, selection behavior and negative evidence. The report restores 2,724 IDs where a direct actor mapping previously hid a confirmed scene revision. It also identifies 147 candidate path spellings, leaving 413 keys without a name. Exposure flags and exact providers remain independent of explanatory evidence.

[Public handoff](HANDOFF.md) · Open the current evidence (`artifacts/Classifications.html`) · [Classification rules](docs/CLASSIFICATIONS.md) · Widget dependency trace (`artifacts/WidgetDeps.html`) · Widget atlas trace (`artifacts/InkAtlas.html`) · Remaining items trace (`artifacts/RemainingTrace.html`) · Appearance field trace (`artifacts/Appearances.html`)

The 2.51 replay classifies 27,530 absent resource IDs. Of these, 17,189 were reviewed and classified. Another 19 TweakDB IDs require separate investigation. All eleven phases passed their scoped checks: P0–P7, P9 and P10 complete offline; P8 passed-scoped-live for one prediction only ([P8 exit report](docs/P8_EXIT.md)). Phase 5 is complete by owner direction with scoped offline results ([exit report](docs/P5_EXIT.md)): P5.1–P5.5 evidence and five scoped exit checks are complete offline, and all P5-scope seam items are closed (`P5.1-graph-ownership` mis-scoped, `P5.1-animset-population-coverage` population-census with the full decoded 3,509-set census [census](docs/P51_ANIMSET_CENSUS.md), `P5.1-scene-anims-absent-in-stock` absent-characterized with 17,320 absent keys across all scene copies (17,315 named-scene + 5 unnamed-only) [closure study](docs/P51_CLOSURE.md)). P5.1's smart-object index keeps 622 pairs and 3,952 event records; the 17,520 missing `.anims` stay an exposure summary. The P5 × P6 animation-event join is complete ([join status](docs/P6_ANIM_JOIN.md), `seam.joinComplete = true`, zero remaining; all 3,509 existing scene-referenced sets, 35,604 pairs and 86,659 events joined), with the indirect route run as a closed P6-scope item ([study](docs/P6_INDIRECT_REACH.md)). All 67 missing `.inkatlas` IDs are directly requested by `textureAtlas` fields in stock widget library items: 667 authored references and 512 compiled references across 61 IDs, with 6 IDs only in authored items without a compiled buffer. They stay open and move from unexplained to priority; [the study and limits](docs/TRACE_INKATLAS.md) remain separate from the 215 `.xbm` atlas texture IDs. The [37 remaining missing non-atlas widget dependencies](docs/TRACE_WIDGETDEPS.md) are directly requested by typed fields in stock widget items or roots: 157 authored and 157 compiled item references across 36 IDs, and one animation library only in a root `animationLibraryResRef`. They also stay open and move from unexplained to priority. The [remaining items trace](docs/TRACE_REMAINING.md) accounts for the final 165 resources and 5 records: 116 referenced resources move to risk / priority, while 48 unowned cache flats, 1 unselected parent material and 5 orphan records stay unexplained. The [appearance field trace](docs/TRACE_APPEARANCES.md) decodes all 30 missing `.app` owners and records direct field bindings for every ID; 6 have a stored caller path to an owner and 24 occur only in unreachable owners, where stored direct-field exposure is the only evidence.

An EDGEkit user should be able to select a game file, property, record, function or event and follow the trail from the object that requests it to the resource that satisfies the request. If the trail stops, EDGEdb should show where it stopped and which evidence is missing.

EDGEdb serves all of EDGEkit from **registered official game data only**. Each catalog pins its own build, selected archives and gameplay caches. All eleven phases passed their scoped checks: P0–P7, P9 and P10 complete offline; P8 passed-scoped-live for one prediction only ([P8 exit report](docs/P8_EXIT.md)). [Phase 5 is complete by owner direction](docs/P5_EXIT.md) with scoped offline results; all P5-scope seam items are closed (`P5.1-graph-ownership` mis-scoped, `P5.1-animset-population-coverage` population-census, `P5.1-scene-anims-absent-in-stock` absent-characterized). The P5 × P6 animation-event join is complete ([join status](docs/P6_ANIM_JOIN.md), `seam.joinComplete = true`, zero remaining; all 3,509 existing scene-referenced sets, 35,604 pairs and 86,659 events joined); `P6-indirect-scene-reachability` is closed as a P6-scope item. The repair review (`artifacts/Repairs.html`) updates the original phase results wherever later checks found stronger evidence.

**Every result needs a version people can understand.** Describe the resource, show how it connects to other files, describe the conditions for use and say what is still unknown. Keep the original identifiers, technical evidence and machine-readable result available alongside that explanation. A new decoder should ship with readable labels and at least one checked example.

### The questions every client should be able to ask

1. What is this object, where did it come from and which versions contain it?
2. What does it reference directly? What would it need through nested dependencies?
3. Which files, functions, events, placements and inherited settings can lead to it?
4. What must be true for each link to apply? Which inputs are unknown?
5. Which archive or cache contains the requested item for this build, edition and language?
6. What changed between the two game patches? Which callers or variants warrant another check?
7. Can the user inspect the exact field, record, instruction or observation behind each answer?

### First useful demonstration

Select `service__vendor_ma.ent` in the structure reader. Trace `vendors_ma_vendor_ma_05` to zero-based row 4 of `service__vendor_ma.app` and inspect the stored `vendor_ma_05` definition. Follow one missing facial animation ID back to its outer and compiled reference locations. Switch builds and check whether either its references or its providers changed.

Repeat the analysis for the changed texture in the selection reader (`artifacts/Selection.html`). Compare the direct material paths with the possible indirect consumers. A stored reference proves a request, while the actual selection can remain unknown.

### Meaning of whole-game coverage

Every discovered resource in the registered game sources gets an inventory entry, including unnamed, duplicate, unreadable and unsupported records. Deeper coverage is measured separately for structure, relationships, conditions, call resolution and runtime observation. An unfamiliar file format stays visible with the reason it could not be analyzed. A complete inventory alone never establishes that every caller is known.

## Delivery sequence

P0 through P4 passed the local feasibility, inventory, reference, structural and gameplay checks. The [illustrated findings](REPORT.html) and [current checkpoint](CHECKPOINT.md) give measured coverage for stock 2.5 and 2.51. The [Phase 4 exit report](docs/P4_EXIT.md) documents the checks and remaining limits. P5 has scoped offline results ([exit report](docs/P5_EXIT.md)); all P5-scope seam items are closed (`P5.1-graph-ownership` mis-scoped, `P5.1-animset-population-coverage` population-census with the full decoded 3,509-set census, `P5.1-scene-anims-absent-in-stock` absent-characterized). P6 is complete offline ([exit report](docs/P6_EXIT.md), exit evidence (`planning/p6-exit.json`)); indirect scene reachability is closed with the route run ([study](docs/P6_INDIRECT_REACH.md)). The P5 × P6 animation-event join is complete (`seam.joinComplete = true`, zero remaining; [join status](docs/P6_ANIM_JOIN.md)). P7 is complete offline ([exit report](docs/P7_EXIT.md), exit evidence (`planning/p7-exit.json`)). P8 passed-scoped-live for one prediction only (`p8-tdb-squad-fence-base`; 1 of 15 observed, 14 unobserved; the only runtime claim; [exit report](docs/P8_EXIT.md), exit evidence (`planning/p8-exit.json`)), with P8.1 complete offline. P9 and P10 are complete offline ([P9 exit report](docs/P9_EXIT.md), P9 exit evidence (`planning/p9-exit.json`); [P10 exit report](docs/P10_EXIT.md), P10 exit evidence (`planning/p10-exit.json`); 9/9 checks each).

| Milestone | Required work | Demonstration | Decision |
|---|---|---|---|
| M0 · Feasibility | P0 | A synthetic case and two different client queries agree | Select the first storage and worker design |
| M1 · Inventory | P1 | Locate any indexed ID and compare two stock builds | Start broad parsing when accounting and recovery pass |
| M2 · Usable explorer | P2–P3 | Follow a named reference in both directions and open the original field | Offer a read-only preview to extension authors |
| M3 · Conditional analysis | P4–P7 | Trace behavior, a quest branch and a world placement within explicit scenarios | Publish per-domain coverage |
| M4 · Change analysis | P9 plus applicable domain phases | Explain a patch and an edition difference from pinned inputs | Publish scoped impact reports and verify snapshot recovery |
| M5 · Shared release | P10 | Two independently developed clients use one stable snapshot | Publish a supported integration contract |

P8 is a separate, optional runtime evidence track. **`R1` was lifted on 2026-12-22** ([rules](docs/RULES.md)), so live observation is permitted; `P8.2` is approved, `P8.3` completed one live observation, and `P8.4` verified the scoped rollup (`passed-scoped-live`, one prediction only: `p8-tdb-squad-fence-base`; 1 of 15 observed, 14 unobserved; the only runtime claim). `P8.1` is complete offline. Static releases still proceed with explicit untested labels; instrumentation and environment changes are permitted for observation under [`R7`](docs/RULES.md).

### Dependencies and sequencing

- P0 → P1 → P2 → P3 is the common path. Build the minimum query interface in P0 and exercise it in every phase.
- P4 and P7 depend on P3. P4 and P7 are complete offline.
- P5 and P6 both depend on P4. P5 is complete. Join scenes to animation events only after both sets of evidence are available.
- Start the comparison engine at P1. Compare typed fields after P3. Finish P9 against the domains covered in the impact report.
- P10 stabilizes APIs used since P0. Never require a particular extension to be installed to build the core.

### Scheduling and cost

Plan milestones by demonstrated outcomes. First measure archive read speed, decode failures, edge density, disk growth and memory use. After P1, estimate the cost of the full structural scan by file type and size band. After P3, estimate domain work by the number of unresolved relationship types and the cost of representative fixtures. Full-game storage and completion dates remain unmeasured. Reforecast after major parser or game updates.

## P0 · Scope and technical proof

**Depends on** — Local workspace setup only. **Effort** — Medium. **Status** — Local proof passed.

**Outcome** — A small local demonstration shows that two tools can ask questions about the same facts, even when one lookup fails.

### Work packages

- **P0.1 · Inventory the interfaces.** Check the installed EDGEkit, REDcode, REDbridge and WolvenKit capabilities on the selected machine. Record supported versions, licensing and distribution constraints, read-only behavior, unavailable methods and recovery paths. Distinguish an installed adapter from a successful request.
- **P0.2 · Define the first contract.** Specify source snapshots, typed IDs, field locations, relationship types, condition evaluation, evidence and the response to an incomplete search. Keep unsigned IDs exact at every boundary.
- **P0.3 · Build a synthetic test world.** Include two archive providers, a repeated entry, an unnamed ID, a missing target, a reference cycle, two named selectors, a conditional consumer and a corrupt record. Include a vehicle material case independent of NPCs.
- **P0.4 · Compare storage options.** Prototype indexed SQLite tables and an in-memory reference implementation. Compare forward, reverse, filtered and bounded multi-step queries. Record correctness, timings, peak memory, disk cost and restart behavior.

**Deliver** — Capability matrix, version 0 query contract, synthetic fixture pack, benchmark report and decision log.

**Exit** — Two clients agree on exact paths and uncertainty. Selecting another build changes the snapshot under inspection without editing either catalog. A failed rebuild leaves the previous snapshot readable. The owner can inspect the evidence for each answer.

## P1 · Whole-game inventory

**Depends on** — P0. **Effort** — Medium. **Status** — Archive inventory verified on two builds. Other data sources remain separately scoped.

**Outcome** — A versioned census accounts for the physical occurrences of every discovered stock resource and preserves names that remain unknown.

### Work packages

- **P1.1 · Select a source.** Match the executable version to the game register. Verify the size and SHA-256 of each named input. Track content, expansion, language archives and the three gameplay caches separately. Ignore paths outside the register.
- **P1.2 · Scan file tables.** Retain record ordinal, path ID, archive identity, stored digest, segment spans and sizes. Detect truncated tables, bounds errors, repeated IDs and aliases. Do not extract full payloads during the census.
- **P1.3 · Resolve names.** Store each candidate string with its source and version. Verify known path-to-ID pairs, preserve conflicts and allow direct lookup by numeric ID.
- **P1.4 · Publish snapshots.** Checkpoint per source. Support pause, cancellation, resumption and a clean rescan. Publish complete results atomically. Compare the inventory to an independent reader.
- **P1.5 · Compare builds.** Report additions, removals, changed providers and changed digests independently. Verify content changes with extracted payloads where required.

**Deliver** — Inventory command, local catalog, per-source fingerprints, coverage report and two-build comparison.

**Exit** — Account for every row of each readable index. Explain each rejected archive. Pass the pinned game calibration checks for each build. Two unchanged scans agree. Recovery and a full rebuild yield equivalent snapshots.

## P2 · Forward and reverse references

**Depends on** — P1. **Effort** — High. **Status** — Complete for the two local stock catalogs.

**Outcome** — Given any known ID, EDGEdb can show source references and consumers in a declared scan scope. A missing target is still searchable.

**Measured coverage** — All 1,185,300 archive entries across the two builds were checked. The reader decoded 935,361 CR2W headers and recorded 8,225,919 import-table entries across them, counting each version separately. These comprise 1,713,689 flag-0 entries (matching the 856,777 and 856,912 archive dependency rows), 5,282,479 flag-4 entries and 1,229,751 flag-8 embedded entries. Only flag-0 entries correspond to archive dependency rows; flag-4 and flag-8 entries are header-table entries with other roles. Other archive entries include audio metadata and recognized media formats. The audit (`planning/phase2.json`) records this composition and the exact dependency-to-flag-0 mapping, and reconciled all forward and reverse occurrences. The search tests (`planning/routes.json`) recovered three links beyond the old first page in each build after cancellation and restart. P3 covers the properties that use these imports.

### Work packages

- **P2.1 · Read resource headers.** Extract import tables, available dependency lists, resource flags and embedded-file ownership. Track header evidence separately from decoded fields.
- **P2.2 · Store every occurrence.** Preserve repeated references from different properties. Index source and target, record each role and distinguish local handles from external references.
- **P2.3 · Resolve per snapshot.** Return available candidates and their origin. Keep absent, ambiguous, inaccessible, unsupported and failed extraction states distinct. Require evidence of precedence.
- **P2.4 · Traverse safely.** Add direct and reverse lookup, shortest explainable paths, bounded expansion, cycle detection, pagination, cancellation and a record of unexplored branches.
- **P2.5 · Publish a first query client.** Show why one selected resource is missing, every known referring field and the scans that contributed to the result.

**Deliver** — Typed occurrence tables, reference queries, explanation paths and a minimal command-line explorer.

**Exit** — A fixture with an empty header dependency list reports incomplete field coverage. Repeated header imports retain their distinct locations. A cyclic fixture terminates and returns the exact path to a missing file. Forward and reverse counts reconcile.

## P3 · Internal structures and explorer

**Status** — Complete for the two local stock catalogs. The selection reader (`artifacts/Selection.html`) and exit report (`planning/phase3-exit.json`) cover all four required checks. Three identically labeled crate components retain distinct IDs. Exact variant selection rejects a missing choice. The vendor check (`planning/structure-pilot.json`) reproduces 643 stored reference locations per build. Independent forward and reverse scans agree on 38 applicable paths and 76 slots for a changed texture in each build. [Methods and limits](docs/SELECTION.md) preserve unresolved selections and distinguish them from runtime behavior.

**Six further studies** — Inside the game files (`artifacts/Phase3.html`) and its JSON (`planning/phase3.json`) trace all disputed quest placements, slot and equipment bindings, weighted rig paths, divergent material parents, traffic geometry and animation alternatives. Both builds reconcile all 331 distance discrepancies. [Verified coverage and remaining questions](docs/PHASE3.md) include unknown original paths, unresolved providers, host-dependent rigs and unverified runtime priorities.

**Deep inspection** — Both stock catalogs now include [traffic workspot links](docs/TRAFFIC.md), [world resource evidence](docs/WORLD-RESOLUTION.md), [animation sources](docs/ANIMATION.md), [sector mesh selections](docs/SECTOR_LOOKS.md) and [variant and material impact](docs/IMPACT.md). See the combined results (`planning/investigations.json`). The six subsequent studies follow the exceptions identified in this baseline.

**World records** — The [world guide](docs/WORLD.md) covers all 47,987 stock sectors in 2.5 and 47,988 in 2.51 (95,975 sector rows across both builds) and 3,192 compiled smart resources across both builds. The atlas links stored positions to the explorer. Unresolved traffic values, resource IDs and animation conditions remain recorded in their respective studies. Streaming conditions and gameplay activation remain separate questions.

**Measured coverage** — The [structural reader](docs/STRUCTURES.md) covers all stock archive entries in both snapshots. It records 122 CR2W root classes, container layouts, compiled entity and appearance packages, and typed reference locations. The vendor template and its appearance reproduce 206 outer references and 437 compiled references per build. Partial object layouts, absent component IDs and indirect material and rig selection still limit impact analysis.

**Depends on** — P2. **Effort** — High.

**Outcome** — A user can inspect individual objects and navigate between authored and compiled representations with the original locations preserved.

### Work packages

- **P3.1 · Define parser adapters.** Version each decoder against the actual source build. Capture root classes, RTTI types, inheritance, structs, enums, arrays, component IDs, handles, buffers, flags and embedded resources.
- **P3.2 · Expand structured data.** Begin with entity, appearance, mesh, material, rig and effect types. Map root, field and element identities. Record large binary data by location and fingerprint until needed.
- **P3.3 · Link representations.** Compare authored components with compiled chunks by verified identity. Preserve mismatches, handle aliases and computed values. Record the input dependencies for each known derived value.
- **P3.4 · Resolve appearance and material selections.** Follow exact exposed and internal names, inherited variants, material parents, texture bindings, masks, rig compatibility and slot references. Reject ambiguous selection.
- **P3.5 · Build the first explorer.** Present properties, dependencies, used-by results, scope, evidence and unsupported data. Deep-link a result to a precise resource and field where the editor supports it.

**Deliver** — Versioned structural parsers, field-level inspector, reverse lookup UI and a reusable read API.

**Exit** — Distinguish two components that share a visible name. Resolve a multi-variant asset without choosing the first entry as a fallback. Reproduce the vendor template and appearance reference counts and locations. A changed texture reports only the applicable variant paths and separately lists possible indirect consumers.

## P4 · Gameplay records, scripts and conditions

**Status** — Complete offline for stock 2.5 and 2.51. All four exit checks passed in each gameplay cache. The EDGE reader (`artifacts/Gameplay.html#view=exit`), exit evidence (`planning/p4-exit.json`) and [verification guide](docs/P4_EXIT.md) cover both script files and the base and expansion editions of each build. Whole-game JSON (`planning/phase4.json`) includes 32 source studies and the exit report.

[Missing definitions and names](docs/P4_RESOLUTION.md), [condition boundaries](docs/P4_PREDICATES.md), [caller evidence](docs/P4_RECEIVERS.md) and [physical exceptions](docs/P4_PROVIDERS.md) remain available for review. The [dispatch follow-up](docs/TRACE_DISPATCH.md) narrows 102 of 1,205 remaining sites per build. Of these, 31 retain one candidate. A total of 1,174 sites still have multiple candidates. Live event delivery and native choices remain unobserved.

**Depends on** — P3. **Effort** — High.

**Outcome** — Follow a gameplay record to the field, function or event that can select it. See the prerequisites and the unresolved parts of the call chain.

### Work packages

- **P4.1 · Index gameplay data.** Map TweakDB records, flats, types, arrays, record references and resource references. Preserve authored values, derived values, source order and any missing inheritance information.
- **P4.2 · Build a symbol index.** Use available, permitted source or compiled script metadata. Identify classes, signatures, overrides, direct calls, field reads and writes, callbacks, subscriptions and dispatch sites. Keep overloaded methods distinct.
- **P4.3 · Handle uncertain calls.** Record possible override sets, constructed names, indirect events and native boundaries explicitly. Store the narrowing evidence for each candidate. A shared string alone is a search hit.
- **P4.4 · Model conditions.** Represent boolean structure, comparisons, prerequisite records, tags, equipment, difficulty, time and quest facts. Evaluate against explicit scenarios with true, false and unknown results. Preserve a readable explanation for each outcome.
- **P4.5 · Test a gameplay chain.** Start with an item or weapon record. Trace equipment rules, a stat modifier, a status effect, the associated visual and the enclosing script or event where recoverable. Show both candidate and excluded paths.

**Deliver** — Record browser, symbol and call index, scenario evaluator and field-level provenance for derived values.

**Exit** — A known direct call resolves to one signature. An ambiguous virtual call retains all plausible targets. A conditional item effect changes with the supplied equipment and stays unknown when a required input is absent. Every reported exclusion has evidence.

## P5 · Animation, behavior and effects

**Depends on** — P4. **Effort** — High. **Status** — Complete (offline scope; five exit checks pass).

**Outcome** — Explain which behavior can select a motion and which events that motion can issue, including cases where a requested effect has no available provider.

### Work packages

- **P5.1 · Index motion.** Capture rig and graph ownership, animation sets, clips, tags, sync slots, event tracks, timestamps and payloads. Preserve source units, frame rate and exact clip identity.
- **P5.2 · Follow behavior selection.** Connect AI actions, action data, behavior trees, workspots, locomotion, equipment constraints, combat roles and animation database entries. Represent alternatives and weighted choices.
- **P5.3 · Resolve effects.** Link start and stop events to effect names, component bindings, visual resources, sounds and any required material parameters. Record the scope of each name and keep absent targets searchable.
- **P5.4 · Distinguish selectors.** Separate body type, rig, controller, active set, state and scene override. Check facial animation, voice and lipsync selection independently. Show conflicts without assuming which fallback the engine uses.
- **P5.5 · Verify the game controls.** Use the vendor template’s two facial animation targets, nine Kerenzikov effects and cover-action CSV. Trace forward from stored action or animation references and backwards from each missing request. Preserve each source location.

**Deliver** — Motion and event inspector, behavior trace, cross-links to records and effects, and per-case uncertainty reports.

**Exit** — Reproduce all 14 reference locations for the 12 absent vendor targets per build. Demonstrate an event with a present target as a positive control. A matching clip label alone cannot establish an effect request. Keep the cover record path and the missing CSV separate. Report unresolved selection rules and runtime behavior explicitly.

**Status** — Complete by owner direction. Scoped offline exit checks passed for stock `2.5` and `2.51` (`passed-offline`), and P5.5 is complete offline. All P5-scope items are closed: `P5.1-graph-ownership` (mis-scoped), `P5.1-animset-population-coverage` (population-census: full decoded census of all 3,509 existing scene-referenced sets, 35,605 entries, 35,604 distinct pairs, 86,659 events, 43,801 scene edges) and `P5.1-scene-anims-absent-in-stock` (absent-characterized: 17,320 scene-referenced `.anims` keys across all scene copies absent in stock: 17,315 named-scene + 5 unnamed-only). Results are in planning/p5-exit.json (`planning/p5-exit.json`) and [docs/P5_EXIT.md](docs/P5_EXIT.md), with offline readers at artifacts/P5Motion.html (`artifacts/P5Motion.html`) (`P5.1` motion/event index + exposure summary + `P5.5`) and artifacts/P5Analysis.html (`artifacts/P5Analysis.html`) (`P5.2`–`P5.4`, conflicts and case uncertainty). All 14 exact reference locations for all 12 absent vendor targets match identically across both builds. P5.1–P5.5 evidence and the five scoped exit checks are complete within the offline scope; `P5.1-graph-ownership` is closed as mis-scoped. P5.1 indexes all 622 decoded smart-object pairs and 3,952 event records (rig/set/source identity, clips, event names/types, raw event startFrame/durationFrames, raw timeline durations, alternatives, workspots/priorities and digests); the 17,520 missing `.anims` stay an exposure summary because their files have no local provider. Frame rate is derived for 622/622 pairs in `planning/p5-recovery.json`, explicit tags appear on 61/622 pairs, and sync slots are absent in the checked sets. Raw event payload bytes remain unobserved offline. `P5.1-graph-ownership` is closed as mis-scoped: `animAnimGraph` has no animset-typed property or property path (483 of 533 decoded copies have `imports = 0`, `directAnimGraphHostCount = 0`). Closed P5-scope items `P5.1-animset-population-coverage` (population-census: full decoded 3,509-set census in `planning/p51-animset-census.json` and `docs/P51_ANIMSET_CENSUS.md`) and `P5.1-scene-anims-absent-in-stock` (absent-characterized: 17,320 of 20,829 scene-referenced `.anims` keys across all scene copies absent — 17,315 named-scene of 20,824 + 5 unnamed-only — classified in `planning/p51-closure.json`) are recorded in `planning/p5-motion-index.json`, `planning/p5-exit.json` and the `seam.closedItems` block of `planning/p6-anim-join.json`; `seam.openItems` is empty. P5.2 retains 300 wrapper variables, 436 override rows, the three Oda wrapper actions with weights 1/0, cover database counts and stored priorities, and recovers 124 decoded edges across 88 hosts with 154 binding chunks; full action/action-data, locomotion, equipment and weighted-probability selection remain unobserved offline. P5.3 links all nine Kerenzikov `events[0]` records to effect names and explicit descriptors and keeps the unnumbered particle comparison asset, and recovers 33 shipped incoming edges across 30 decoded hosts; sound and per-target material parameter fields are absent in those hosts, and runtime playback remains unobserved offline. P5.4 separates nine selector dimensions with six conflict rows and eight per-case uncertainty reports; a stored body-type selector field was not found; per-dimension status is one absent-unobserved, one offline-resolved-scoped and seven partially-resolved offline; runtime fallback precedence is unobserved. The scoped motion/event inspector, reader cross-links and per-case uncertainty reports exist offline; whole-game runtime behavior and weighted-probability selection remain outside the offline scope.

## P6 · Quests, scenes, dialogue and presentation

**Depends on** — P4. **Effort** — High. **Status** — Complete offline (`passed-offline`). P6.1–P6.5 and the five offline exit checks pass on stock PC `2.51` with `runtimeClaimsMade = false` ([docs/P6_EXIT.md](docs/P6_EXIT.md), planning/p6-exit.json (`planning/p6-exit.json`)). Check 5 (`staticAnalysisMakesNoPlaybackClaim`) is a regression-pin (flag + markdown regex scan). Disclosed limits: 32 of 1,992 distinct quest-called scene targets have `providers = 0` in stock `2.51` (itemized in `planning/p6-scenes.json`), 1 duplicate scene key has callers (`depot:3972557298831193486`, `sid=34`, `ordinal=9241/9242`), and 18 of 19 installed text languages have no installed voice pack in this stock installation. **All seam items are closed and none remain open.** `P6-indirect-scene-reachability` is closed (`indirect-route-run`): the indirect route study is in [docs/P6_INDIRECT_REACH.md](docs/P6_INDIRECT_REACH.md), the entity-template route has no scene entry point, and the full decoded census now joins every existing scene-referenced set directly. The [scene-to-animation-event join](docs/P6_ANIM_JOIN.md) (planning/p6-anim-join.json (`planning/p6-anim-join.json`), `seam.joinComplete = true`, zero remaining, all seam checks passed) covers 43,801 scene edges, `3,509 of 3,509` existing sets (`100%`), `35,604 of 35,604` decoded animation pairs (`100%`) and `86,659 of 86,659` decoded event records (`100%`), backed by the full decoded census ([docs/P51_ANIMSET_CENSUS.md](docs/P51_ANIMSET_CENSUS.md), `planning/p51-animset-census.json`: 35,605 animation entries, one duplicate name, 20 event types) and the population/absent study ([docs/P51_CLOSURE.md](docs/P51_CLOSURE.md)). Closed P5-scope items: `P5.1-graph-ownership` (`mis-scoped`: `animAnimGraph` has no animset-typed property or property path), `P5.1-animset-population-coverage` (`population-census`: all 3,509 existing scene-referenced sets decoded) and `P5.1-scene-anims-absent-in-stock` (`absent-characterized`: 17,320 of 20,829 scene-referenced `.anims` keys across all scene copies have no provider in stock — 17,315 named-scene of 20,824 + 5 unnamed-only — and are recorded as absent negative evidence, not unjoined existing sets). Host roots imported by the 3,509 sets include `workWorkspotResource` 50,846, `scnSceneResource` 43,801, `entEntityTemplate` 41,520, `appearanceAppearanceResource` 7,829 and five smaller host classes (144,486 incoming edge rows total). The join is set-level import reachability over every decoded pair and event in those sets; it does not claim live clip selection. Direct scene-targeted typed fields (e.g. `scnCinematicAnimSetSRRef.asyncAnimSet`) are the selection-bearing route.

**Outcome** — Starting from a scene, line, localized text, UI element or audio cue, trace the known ways it can be presented and the conditions that govern them.

### Work packages

- **P6.1 · Reconstruct control flow.** Index quest phases, nodes, input and output sockets, subgraphs, facts, conditions, timers, interrupts and cleanup branches. Retain multiple entry paths to the same node.
- **P6.2 · Connect scenes.** Preserve caller sockets, actors, roles, choice points, scene events, tracks, cameras and return routes. Join P5 data where available. Expose missing actor or animation resolution.
- **P6.3 · Link presentation assets.** Follow dialogue IDs, subtitles, localization keys, voice and language variants, audio events, banks, lipsync data and sequences. Report actual coverage by installed language.
- **P6.4 · Extend to interface assets.** Map widgets, controllers, styles, icons, atlases, journal entries and cinematic resources. Trace a displayed text string or icon back to the selecting record.
- **P6.5 · Evaluate branches.** Compare two sets of facts at the same entry socket. Trace repeatable and interrupted routes with bounded traversal. Preserve state transitions in order and report unsupported side effects.

**Deliver** — Quest and scene path inspector, localized usage search and a scenario comparison view.

**Exit** — Two caller sockets to the same scene remain distinct. A supplied fact excludes one route. Removing that fact restores uncertainty. A missing language pack is distinguished from a missing dialogue key. Static analysis makes no assertion of successful playback.

## P7 · World, streaming and spatial queries

**Depends on** — P3 for spatial data, P4 for gameplay conditions. **Effort** — High. **Status** — Complete offline (`passed-offline`, `5 / 5` checks including labeled `regression-pin` Check 5; `runtimeClaimsMade = false`). See [world index](docs/P7_WORLD.md), [infrastructure matrix](docs/P7_INFRA.md), [spatial lookup](docs/P7_SPATIAL.md), [activation & P6 join](docs/P7_ACTIVATION.md), and [exit report](docs/P7_EXIT.md).

**Outcome** — Select an area or object and see the placements, resources and triggers associated with it, with their coordinate and streaming context.

### Work packages

- **P7.1 · Model physical placement.** Index world roots, sectors, blocks, instances, node references, transforms, bounds, parent chains and layer ownership. Preserve coordinate systems and any origin transformations.
- **P7.2 · Trace shared infrastructure.** Identify references to geometry, terrain, vegetation, collision, navigation, lighting, audio zones, roads, traffic, vehicle spawners, population and encounter templates. Publish a support matrix by type.
- **P7.3 · Add spatial lookup.** Support point, bounds and neighborhood queries. Retain instances crossing sector boundaries and distinguish a shared definition from each placement. Keep entries with missing coordinates searchable.
- **P7.4 · Link activation rules.** Annotate streaming groups, distance rules, time, restrictions, quest changes and actor spawn constraints when supported. Join P6 routes by explicit evidence. Spatial overlap is a separate result.
- **P7.5 · Demonstrate independent use.** Use a standalone map client to select a region and a resource client to inspect the same underlying mesh. Publish the shared query contract for other EDGEkit readers.

**Deliver** — Spatial index, placement and usage queries, region report and world coverage matrix.

**Exit** — A nested transform and a placement crossing a boundary match a hand-checked fixture. A shared asset reports each instance once. A nearby trigger with no link stays a proximity result. A conditionally disabled layer remains discoverable.

## P8 · Optional runtime observations

**Depends on** — Stable domain queries and an owner-authorized live scope (`R1` lifted and `R7` added 2026-12-22; instrumentation is permitted). **Effort** — High. **Status** — **`passed-scoped-live`**. `P8.1` complete offline (`planning/p8-predictions.json`: 15 predictions, 12 pilot blockers; `planning/p8-synthetic-replay.json`, `tools/p8_replay.py --check`). `P8.2` approved (`planning/p8-boundary.json`, `docs/P8_BOUNDARY.md`). `P8.3` live observation complete via read-only `PROCESS_VM_READ` mirror (`planning/p8-observation.json`, `docs/P8_OBSERVATION.md`, session `p8-live-7f332395ec94`, superseding `p8-live-bfc67ee6831d`; `Squads.OffensiveFence` FOUND/`3.0`, `Squads.DefensiveFence` FOUND/`1.0`, `RTDB.SquadFenceBase` ABSENT/`0.0`). `P8.4` scoped rollup verified (`planning/p8-exit.json`, `docs/P8_EXIT.md`: `5/5` checks, `1/15 observed`, `14/15 unobserved`, `staticArtifactsUpgraded: false`). Scope limit: the live probe mirrors `recordsByID` lookup in memory rather than invoking the C++ typed getter via breakpoint/hook.

**Outcome** — When authorized, test individual static predictions against observed behavior in a controlled scenario. The offline product remains usable without this capability.

### Work packages

- **P8.1 · Specify observations offline.** Design a minimal import format for session ID, build, catalog snapshot, scenario, event sequence, timestamps, resolution decisions and collection shortfalls. Develop the importer against synthetic logs.
- **P8.2 · Set the experiment boundary.** Before any live work, define the exact question, permitted environment, isolation, data collected, stop conditions and recovery plan. Keep personal saves and unrelated logs outside the dataset.
- **P8.3 · Compare predictions.** If separately authorized, use a known positive and a negative control. Correlate observations to the exact snapshot and input state. Preserve unexpected behavior for investigation.
- **P8.4 · Publish scoped results.** Label observed, contradicted, unobserved, dropped and unmapped events. Retain experiment provenance. Expire relevance when the build or scenario changes.

**Deliver** — Optional observation schema, synthetic replay tests and, only under separate authorization, scoped experiment reports.

**Exit** — A trace with lost events shows the shortfall. A mismatched build cannot silently join to the current catalog. A missing observation never proves impossibility. No live claim can pass without a matching, reviewable experiment.

## P9 · Game patches and edition changes

**Depends on** — P1 comparisons, P3 structure and every domain included in an impact report. **Effort** — High. **Status** — **`passed-offline`**. `P9.1`–`P9.5` complete offline (`planning/p9-diff.json`, `planning/p9-exit.json`, `docs/P9_DIFF.md`, `docs/P9_EXIT.md`: `9/9` checks with structured `witness` dicts, `claimBasis`, `limits`, and `openItems`; `runtimeClaimsMade: false`). Archive identity diff (`stock25` `3.0.5813403` → `stock251` `3.0.5832351`): `553,643` distinct depot IDs (`528,866` unchanged, `24,472` changed digest, `173` added, `132` removed, `84` provider count changed, **`0`** `xbm` textures changed — recorded negative result). Extension buckets partition `24,472` with zero missing entries, `depotKey` prefixes are single-prefixed (`depot:<id>`), and `changedNonSectorAssetCount = 861` (`24,472 − 23,603 streamingsector − 8 streamingsector_inplace`). Decoded TweakDB edition diff (`p4-versions.sqlite`, `base` `tweakdb.bin` vs `ep1` `tweakdb_ep1.bin`): `2,155` shared deltas (`2,147` same status), `39` `base`-only, `46` `ep1`-only. Atomic rollback rehearsal (`stock251` → `stock25`) ran in an isolated temp directory with game directory untouched.

**Outcome** — Compare registered game builds and base or expansion cache data side by side. Explain which resources change, why and what may be affected downstream.

### Work packages

- **P9.1 · Separate sources.** Pin the registered game versions and the SHA-256 of each selected source. Distinguish content, expansion and language archives. Keep base and expansion gameplay caches separate within each build.
- **P9.2 · Match identities.** Join archive entries by exact depot ID and gameplay values by their typed keys. Preserve duplicate providers, missing counterparts and uncertain renames. Report byte differences separately from decoded field changes.
- **P9.3 · Rebuild incrementally.** Invalidate dependent structures and results when a registered input, name dictionary or parser changes. Reuse unaffected data. Support clean rebuilds for verification.
- **P9.4 · Compute impact.** Separate confirmed changed fields, direct users, conditional paths and possible effects beyond unknown code. Rank by evidence and affected use cases. Produce a regression checklist linked to each change.
- **P9.5 · Rehearse rollback.** Compare the two registered builds and the two gameplay cache editions within each. Restore a previous catalog selection without editing a game directory. Verify readers open a consistent snapshot during publication.

**Deliver** — Build and edition comparisons, field changes, impact reports, an incremental indexer and snapshot recovery tests.

**Exit** — Reproduce a known texture change between builds. Distinguish a field added by a patch from a difference between cache editions. Ambiguous providers stay unresolved. Incremental and clean scans agree on canonical results. Canceling a change leaves active readers on a valid version.

## P10 · Shared EDGEkit release

**Depends on** — M1–M4 for the advertised static scope. P8 is optional for the offline release. **Effort** — Medium to high. **Status** — **`passed-offline`**. `P10.1`–`P10.5` complete offline (`edgedb/p10_contract.py`, `tools/p10_client_inspector.py`, `tools/p10_client_map.py`, `tools/p10_verify.py`, `planning/p10-exit.json`, `docs/P10_EXIT.md`, `docs/P10_PACKAGING.md`, `docs/P10_MAINTENANCE.md`: `9/9` checks with structured `witness` dicts, `claimBasis`, `limits`, and `openItems`; `runtimeClaimsMade: false`). Independent `descriptor`/`schema`/`transport` versions exposed via `capabilities`; two independent sample clients with zero cross-imports return identical envelopes against the portable `demo` catalog (no game install required); bounded read-only MCP adapter (`6` tools); failed-migration rollback rehearsal preserves the previous snapshot; `0` `.archive` files shipped outside `.local/`.

**Outcome** — Any EDGEkit client can discover capabilities and query one local catalog through a documented contract. Extensions can release independently.

### Work packages

- **P10.1 · Stabilize the interface.** Version the schema, transport and capability descriptors independently. Provide a typed client, CLI, local editor adapter and a bounded read-only MCP interface for assistants. Define cancellation, pagination and error handling.
- **P10.2 · Prove integration.** Use two independently developed clients, such as a property inspector and a map viewer. Exercise navigation, search, used-by, scenario filters, diagnostics and an unavailable service. Test that neither needs the other's files.
- **P10.3 · Package for local use.** Document installation, opt-in indexing, resource budgets, repair, migration, exporting small reports and removing generated data. Review distribution rights for dependencies and data dictionaries. Ship no extracted game content.
- **P10.4 · Verify release quality.** Run correctness, performance, interruption, upgrade and privacy checks on representative machines. Publish supported builds, known blind spots, capability changes and a reproducible sample.
- **P10.5 · Establish maintenance.** Assign maintainers for the core contract and domain adapters. Document how to report a bad link, reproduce a disputed result, introduce a parser and validate a new game patch.

**Deliver** — Supported offline release, integration guide, two sample clients, compatibility matrix and maintenance runbook.

**Exit** — Two clients obtain equivalent answers for the same query and scope, including unknowns. An unsupported request returns a specific reason. A failed migration preserves the old catalog. Fresh setup can run the portable example with no game installation.

## First work queue

This queue records the initial feasibility work. All eleven phases passed their scoped checks: P0–P7, P9 and P10 complete offline; P8 passed-scoped-live for one prediction only (`p8-tdb-squad-fence-base`; 1 of 15 observed, 14 unobserved; the only runtime claim). Follow the [checkpoint](CHECKPOINT.md) for the latest status.

| Order | Task | Evidence to keep |
|---|---|---|
| 1 | P0.1 · List installed interfaces, versions and integration boundaries | One capability table with availability, successful reads, failure cases and fallback options |
| 2 | P0.2 · Define the minimum result for lookup, uses, used-by and explain | Versioned JSON examples including an unknown condition, a cycle and a missing provider |
| 3 | P0.3 · Author portable fixtures and hand-label expected answers before testing | Inputs and independently reviewed expected paths, exclusions and counts |
| 4 | P0.4 · Implement a reference reader and compare a candidate persistent store | Agreement report, resource measurements, forced interruption and restart |
| 5 | M0 · Review results and choose storage, worker and API boundaries | Dated decision with evidence, rejected options and remaining risks |
| 6 | P1.1–P1.2 · Run a bounded read-only sample before widening the census | Read throughput, errors, disk estimate and stop thresholds for the selected machine |

The early clients can be a command-line inspector and an independent test program. Keep them small. Success means that a cyclic graph, a conditional caller and a genuinely unresolved target are understandable from either client.

## Risks and decisions to revisit

| Risk | First safeguard | When to reconsider |
|---|---|---|
| Catalog growth overwhelms local storage | Store offsets and typed facts first. Measure each parser's expansion | Before each broader scan and whenever measured growth exceeds the projection |
| A plausible name resolves to the wrong resource | Preserve typed IDs, aliases and original bytes or offsets | Any collision, dictionary change or failed positive control |
| An empty result gives false assurance | Include scanned scope, unsupported types and unfinished work | Every new decoder, integration and release |
| The data omits engine-only selection logic | Show the exact boundary and the unresolved input | When a new controlled observation or documented rule arrives |
| A decoder changes meaning after an update | Pin versions and run differential tests | Each game patch, adapter update or interpretation change |
| Editor responsiveness suffers | Run workers separately, cap queries and expose progress | Measured latency, disk or memory exceeds agreed limits |
| A particular editor becomes mandatory | Use a portable fixture and an independent query contract | Any new client requirement that affects core storage |
| Distribution includes restricted or private data | Keep machine-specific data local. Audit release contents | Before exporting reports, sharing databases or releasing packages |

Store implementation decisions with dates, alternatives, measurements, consequences and a review trigger. Revisit parser coverage, worker isolation and practical disk limits when adding a registered game build.
