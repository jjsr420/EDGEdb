# Verification and release plan

## Phase 4 results

**Complete offline.** [Read the exit tests](../docs/P4_EXIT.md) or open the four checks (`artifacts/Gameplay.html#view=exit`). Both stock builds passed in base and expansion gameplay caches. All 460,318 direct calls and 17,957 virtual calls were checked in the two script files. The known direct target is unique, both GetCount implementations survive, all 36 item cases give the expected results and the exclusion ledgers explain 564,967 removals. All 70,464 no-input condition evaluations and 192 new scenario tests passed.

The machine-readable decision (`planning/p4-exit.json`) pins 32 study hashes. The combined reader incorporates that decision as its 33rd report. Browser tests cover 47 operations in each scope. Earlier checkpoints below show how the coverage developed.

The [later script trace](../docs/TRACE_DISPATCH.md) checks another 1,205 disputed sites in each build. Stored assignments narrow 102, including 31 sites with a single remaining candidate. The other 1,174 still have competing targets. The site results (`planning/trace-dispatch.json`) preserve the evidence without asserting which calls execute.

The [T07 and T08 checks](../tests/test_p4_verification.py) verify both stock SetMargin overloads, the native boundary and HUDManager callback selection. A hand-labelled truth table checks nested AND, OR and inversion for all 27 combinations of three quest facts, including missing inputs.

### Previous validation

The [build comparison](../docs/P4_VERSIONS.md) verifies flat positions, original typed values and shortest schema witnesses in both versions. All four caches pass the 204 decision controls. All 3,338 records in the decision pass return unknown without observations. The [script comparison](../docs/P4_SCRIPT_DIFF.md) preserves unmatched signatures. The [fallback review](../docs/P4_FALLBACKS.md) treats physical availability and alternative paths independently. The combined build verifies 26 input studies and the browser checks cover 32 operations.

The [player and field audit](../docs/P4_OWNERSHIP.md) reconciles every previously unassigned field in all four files. Verification reopens all 33 entry states per cache, compares example readers with their flat keys and validates transition targets within the selected machine. The [additional condition pass](../docs/P4_CONDITIONS.md) checks 168 scenario outcomes and 8,270 no-input results. The [script context](../docs/P4_CONTEXT.md) review retains the 3,394 competing sites in each build. The [resource audit](../docs/P4_CONSUMERS.md) covers 670 per-cache resource pages and 37,138 record-to-resource traces. The [perk comparison](../docs/P4_PERK.md) verifies the purchase package across versions. The preceding build pinned 19 input reports and checked 23 gameplay operations.

The [additional studies](../docs/P4_INVESTIGATIONS.md) recheck 12,883,596 flat entries, all 22,708 previously unsupported conditions with no supplied state, 28 examples across seven gameplay families, 168 additional condition scenarios, 24 explicit gate cases and six dispatch examples per build. Exit verification evaluates all 16 stored condition examples in each of the four caches with true, false and unknown inputs, asserting every labelled result and reason (192 scenarios). Candidate path names must reproduce the entire stored depot ID. Missing resources remain classified by physical provider checks. The earlier browser supported seventeen read-only operations.

The gameplay reader (`artifacts/Gameplay.html`) checks two builds and two TweakDB caches per build. For each cache the combined report (`planning/phase4.json`) reconciles every flat with a schema field, candidate or unassigned entry. It rechecks 22 real item fields against the gameplay browser and verifies the single direct target and both virtual targets. The 20 item scenarios and 96 condition examples include missing inputs and reasons for exclusions. The [methods](../docs/PHASE4.md) explain which conclusions still depend on unknown engine state.

## Phase 3 results

All four structural exit criteria (`planning/phase3-exit.json`) passed against stock 2.5 and 2.51. The report (`artifacts/Selection.html`) and [reproduction guide](../docs/SELECTION.md) describe the independent forward comparison, negative variant control, same-name identities, vendor template readback, cache coverage and visibility checks. Unknown defaults, live archive priority, game activation, rendering and performance remain outside this pass.

## What counts as evidence

This plan covers current and future tests. The [checkpoint](../CHECKPOINT.md) records the most recent verified work. Report each result as pending, passed, failed, blocked or out of scope with a reason.

For each run, retain a test ID, date, build, enabled packs, input fingerprints, tool and parser versions, scope, command, expected result, measured result, discrepancies and report location. Remove personal paths and copyrighted payloads from shared reports. Make the expected answer independent of the code under test.

### Coverage denominators

The investigation report (`planning/investigations.json`) keeps physical and distinct counts separate across the current snapshots. The impact readback (`planning/impact-checks.json`) walks each exact component-to-look route, partitions every corresponding slot by mask bit, and verifies the vendor texture link in both directions. The sector readback (`planning/sector-look-checks.json`) checks physical ownership and alternate providers. For interpretation and test commands, see [material impact](../docs/IMPACT.md).

The compiled world readback (`planning/world.json`) reconciles the remaining bytes from the original structure pass with known, inferred and unresolved layouts. It checks a placement, sector field, cover record, point and motion clip in both builds. The [world guide](../docs/WORLD.md) distinguishes physical copies from distinct resource IDs and projected points from stored references. The atlas test follows source links into the published records. Runtime streaming, visibility and AI selection remain unverified.

The Phase 3 readback (`planning/structure-checks.json`) verifies the two pinned builds, one sample from each root class, cross-page jumps on the largest sector lists and exact vendor selection. Per-class totals (`planning/structures.json`) reconcile every header slot. The vendor check (`planning/structure-pilot.json`) counts outer and compiled references separately. The [structure guide](../docs/STRUCTURES.md) describes the reproduction steps and remaining unknowns.

| Measure | Count separately | Meaning of a shortfall |
|---|---|---|
| Source inventory | Selected, readable, rejected and unvisited sources | Entire catalog scope may be incomplete |
| Physical resources | All archive rows, per-archive unique IDs, global unique IDs and unnamed IDs | Duplicate rows and unknown names need accounting |
| Parsing | Eligible, fully decoded, partly decoded, unsupported and failed by family | Unread fields may hide dependencies |
| Relationships | Occurrences, unique pairs and unique targets by verb and evidence | One event may have many consumers |
| Resolution | Selected, ambiguous, absent in scope, inaccessible and unknown | Provider existence and successful use are separate |
| Conditions | True, false and unknown evaluations by scenario | Unsupported rules or missing facts may change results |
| Observation | Sessions, positive controls, observed events, collection shortfalls and unmapped events | Missing events cannot establish non-use |

When a denominator is unknown, display counts and state why coverage cannot be calculated. When traversal stops at a configured limit, report the stopping reason and saved continuation. A claim of zero known uses must include the searched domains and omissions.

### P2 · Whole-game header checks

The current results (`planning/calibration.json`) cover two local stock installations. The unmatched list totals (`planning/gaps.json`) are tied to the same two snapshots.

1. Account for each physical entry by archive and row, including repeated IDs. Require a result for each entry. Check that headers with imports plus empty headers equal the decoded count. Reconcile each format and the overall totals. Read failures prevent publication.
2. Compare each import list with its stored occurrences. Keep file paths, embedded ownership and numeric media identities separate. Check every archive dependency against flag 0 header imports by archive, physical row, target and repeat count. Record any differences without assuming this correspondence for future builds.
3. Require the two vendor files as positive controls. Check the two missing facial animation IDs as both providers and direct import targets. Count distinct source IDs separately from mentions. Reconcile the complete list of absent external header targets with the published counters. Check both version-specific differences and shared IDs.
4. Independently decode selected first segments. The local cross-check covered 160 files per version, including repeated rows, large sectors, older headers, embedded objects and empty lists. All 553,621 sampled occurrences matched. Separately check the boundaries and audio signatures of all 74,289 indexed Opus packets per version.
5. Test recovery from a pause or changed source. A failed build must leave readers pinned to the previous catalog. Exercise both browser readers, a reverse query whose first page omits the answer, filtered coverage, large lists, and readable text exports. See [the guide](../docs/USAGE.md) for commands.

These checks measure archive contents, header lists and selected media tables. Conditions, field ownership, playback and successful loading require separate evidence.

### P2 · Traversal and acceptance

The full audit (`planning/phase2.json`) and route checks (`planning/routes.json`) passed on the two published snapshots. Run `tools/check_phase2.py --check` (read-only comparison) and `tools/check_routes.py` against those catalogs before rebuilding the comparison report. The audit records exact header composition: 8,225,919 CR2W import-table entries across both builds comprise 1,713,689 flag-0 rows, 5,282,479 flag-4 rows and 1,229,751 flag-8 embedded rows. All 1,713,689 archive dependency rows match flag-0 imports by archive, physical row, target and repeat count. Only flag-0 rows correspond to archive dependency rows.

| Check | Result |
|---|---|
| Physical coverage and bidirectional indexes | Both database integrity checks passed. All 1,185,300 copies matched their inspections. The same 5,044,207 occurrences in 2.5 and 5,045,615 in 2.51 can be looked up by either end |
| Repeated occurrences and T04 | The cyclic fixture retained both distinct locations pointing to the absent target. Forward and backward paths matched the independent enumeration. Duplicate face references in separate physical game files retained their exact owners |
| Empty lists and the P2 part of T05 | A header with no imports reports missing field coverage. Two stock copies with empty lists remain distinct. Following decoded fields belongs to P3 |
| Wide and interrupted queries | Searches continued past link 200, stopped after check 10,337 and resumed to the end of the one-step search. All three expected player references appeared in each build |
| Controls and clients | Tests cover pre-work cancellation, midpage cancellation, disconnect, time limit, step limit, scenario filters, bad continuations and reopening readers. The explorer retained previous pages on cancellation and the saved text resumed over the local API |

## Game calibration

The baseline register (`planning/baselines.json`) pins each game snapshot, its archive accounting and the selected reference counts. Run `python.exe tools/p1_reproducibility.py --check --root stock25=PATH --root stock251=PATH` to repeat two independent read-only scans of all 57 registered archive headers and indexes per build, compare them and compare the published `sources` table with the stored proof (`planning/p1-reproducibility.json`). Run `python.exe tools/calibrate.py --check` from the EDGEdb directory to compare both catalogs with the pinned evidence and the published calibration (`planning/calibration.json`); it also requires the reproducibility proof and verifies the 57 `sources.name` to `archive/pc/` profile-key mappings and the separate `names` counts. A new game build requires a separately reviewed file list and baseline.

### H1 · Stock archive accounting

Each build in the [game register](../edgedb/game-builds.json) contributes 32 content archives, 25 expansion archives and three gameplay caches. The following table counts only the registered archive indexes. The totals exclude the contents of the gameplay caches. They cannot establish runtime language, loading or activation.

| Metric | 2.5 · 3.0.5813403 | 2.51 · 3.0.5832351 |
|---|---:|---:|
| Archives | 57 | 57 |
| Raw file-table rows | 592,631 | 592,669 |
| Repeat rows within archives | 560 | 561 |
| Sum of per-archive distinct IDs | 592,071 | 592,108 |
| Globally distinct path IDs | 553,470 | 553,511 |
| Vendor template and appearance IDs present | 2 | 2 |
| Missing facial animation controls with providers | 0 | 0 |

The two builds shared **553,338** path IDs. The first alone had 132 and the second alone had 173. Of the 57 paired archives, 56 raw index fingerprints changed and six had different path-ID sets. Test all three comparisons separately. A stable ID set does not establish identical payloads.

Reconcile physical rows before deduplication. Compare archive-level ID sets and global sets independently. Verify known files separately by reading their stored references. A truncated index must produce an explicit failure and leave the previous usable generation intact.

### H2 · Missing targets and repeated references

The vendor template and appearance have IDs `16981794023684367237` and `6983223067121973451`. Both builds include both files. The template leads to the appearance, which directly names both missing facial animations. The Mantis blade target `9562379042030747676` has 1,049 mentions across 1,047 source IDs in each build. The blunt finisher target `15310493020661802135` has 1,036 mentions across 1,034 source IDs. Neither has an archive provider in either build.

Run `python.exe tools/check_structure_pilot.py --check` to reproduce the structural evidence (`planning/structure-pilot.json`). The first of 86 choices, `vendors_ma_vendor_ma_05`, selects `vendor_ma_05` at zero-based row 4 of 87 in the appearance resource. Its object is chunk 97. The two inspected packages contain 398 compiled objects in all.

Across the two files per build there are 206 outer and 437 compiled reference locations, or 643 in total. These reach 289 distinct external paths. Fourteen locations address 12 absent targets. These comprise one cover CSV, nine Kerenzikov effects and two facial animation sets. The two facial IDs each occur in both outer and compiled data. Recording these locations leaves the question of runtime activation open.

### H3 · A changed texture

For `windows_opaque_streaky_01_200_d.xbm`, the selection exit (`planning/phase3-exit.json`) compares independent forward and reverse searches in each version. Both recover 38 applicable paths across six exposed names and 76 slot occurrences. Check the full set of paths with multiplicity. Keep possible indirect consumers separate.

### H4 · Scene differences across game patches

The mq062 comparison (`planning/source-scenes.json`) follows five scene fields in three quest phases to two numbered scenes in both builds. Their direct caller IDs and English voice providers agree. Two additional unnumbered scenes appear only in 2.51. Six actor fields in those files bind five missing lip-sync imports. Neither additional scene has an indexed caller.

The extra files share 56 dialogue IDs with the numbered scenes. Of those, 28 match by voice tag, 26 differ and two lack a comparable tag. A shared line alone cannot establish an interchangeable lip-sync provider or show which scene plays.

## Portable acceptance suite

Author the small inputs and expected paths separately. Run them on a machine with no game installation. Use them in continuous testing before considering a game-sized run.

| ID | Phase | Input or fault | Required outcome |
|---|---|---|---|
| T01 | P0 | Two namespaces and an unsigned key above 2⁵³ | Round-trip without collisions or rounding in both clients |
| T02 | P0–P1 | Duplicate archive rows, two providers and an unnamed key | Preserve every row. Resolve by ID. Report ambiguous order |
| T03 | P1 | Truncated input and a source changed mid-read | Quarantine incomplete results and retain the last published version |
| T04 | P2 | A→B→A with two references from B to absent C | Terminate, preserve both locations and trace backwards from C |
| T05 | P2–P3 | No header dependencies but a decoded field points to D | Show incomplete coverage before decoding and the field after decoding |
| T06 | P3 | Shared vehicle mesh, two trims, inherited material, different textures | Trace only applicable material paths per trim. Keep both unfiltered paths |
| T07 | P4 | Overloaded call, event callback and opaque native target | Resolve known signatures, preserve ambiguity and mark the boundary |
| T08 | P4 | Nested all, any and negation with missing facts | Match a hand-labeled truth table, including unknown |
| T09 | P5 | Equal clip labels, different event payloads and rig constraints | Resolve each request only in its proper set and retain timing. P5.1 retains raw event startFrame/durationFrames and raw durations for 622 smart-object pairs (3,952 event records). Frame rate, wall-clock timestamps and per-clip timing for the 17,520 missing `.anims` remain undecoded; see [P5 exit limits](../docs/P5_EXIT.md). |
| T10 | P6 | Shared scene, two socket callers, absent voice pack, interrupted branch | Distinguish entry conditions, language availability and cleanup |
| T11 | P7 | Rotated parent, two placements and a nearby unlinked trigger | Correct world bounds and instance counts. No invented activation edge |
| T12 | P8 | Synthetic trace with lost events and a different build | Show loss, reject the mismatched join and leave static facts intact |
| T13 | P9 | Hand-labelled patch and edition changes with one repeated provider | Separate the two dimensions of change. Preserve both physical copies when the selection rule is unknown |
| T14 | P9 | Change one parser or dictionary and rebuild | Same canonical output as a clean scan. Reuse independent data |
| T15 | P10 | Two concurrent clients, interrupted migration and unavailable service | Preserve active queries, recover safely and display exact limitations |
| T16 | P10 | Export an explanation containing local paths and opaque buffers | Exclude private roots and binary payloads from the default export |

For path tests compare node keys, edge kinds, occurrence locations, condition results, origins and unknowns. Verify pagination by concatenating pages and comparing to an unpaged reference result. Test cancellation before the first result, during traversal and immediately before publication.

## Performance and operating limits

Start with portable data. After the storage decision, sample stock sources read-only. Keep game-sized output in a dedicated local data directory. Never stage temporary results in an installation or save directory.

1. **Record the machine.** Capture available disk and memory, CPU, storage type, worker count, software versions and cache state. Reserve space for the current index, staging, rollback and a user-defined free-space floor.
2. **Stratify the sample.** Separate source types, resource families and size bands. Include small, typical, large, highly connected, unsupported and malformed examples. Record the sampling seed. Keep unusual cases visible alongside weighted estimates.
3. **Measure each step.** Track input bytes, wall time, CPU time, peak memory, temporary writes, final bytes, records per second, edges per resource and failures by family. Time metadata reads independently from full decoding.
4. **Project scale.** Sum population times mean measured cost within each band. Report low, central and high scenarios with assumptions. Measure concurrency separately. Include peak staging and recovery overhead. Re-estimate after broader runs.
5. **Exercise readers.** Time cold and warm lookup, reverse references, bounded paths, scenario filters, regional queries and comparisons. Record median, p95, p99, cancellations and truncations with fixed query sets. Repeat under a background build.
6. **Stop safely.** Pause when the agreed space floor, memory limit or error threshold is exceeded. Preserve checkpoints. Verify resumption produces the same logical results as an uninterrupted run.

At M0 record proposed resource limits and latency targets for the reference machine. At M1 replace estimates with observed inventory costs. At M2 recalibrate for field and relationship density. Leave unmeasured parameters visible. Do not promise a final database size or indexing time from archive counts alone.

## Release gates and patch handling

| Gate | Minimum evidence | Blocks advancement |
|---|---|---|
| M0 | Portable reference answers, two clients, cancellation, benchmark decision and readable explanations | Unexplained disagreement or loss of a published result |
| M1 | Reconciled scan, positive controls, independent sample review and restart | Silent omission, rounded ID or unexplained counting discrepancy |
| M2 | Bidirectional field traces, cycle limits, variant selection and coverage report | False complete result or missing source evidence |
| M3 | Contrasting scenarios across gameplay, presentation and world data | Unknown conditions silently treated as false or proven |
| M4 | Clean versus incremental equivalence, patch and edition comparison, snapshot recovery | An unsupported match or provider choice presented as certain |
| M5 | Independent clients, compatibility and export tests, published support matrix | Private payload leakage, breaking migration or undocumented exclusions |

On a patch, create a new snapshot, check representative positives, compare source sets and declarations, identify changed formats, and rerun affected suites. Keep older results reproducible. Suspend affected capabilities on the new build when semantics cannot be verified.

A release can be explicitly scoped to supported formats and conditions. A claim about an observed game behavior always needs applicable live evidence. Synthetic replay does not meet that threshold.
