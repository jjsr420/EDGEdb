# P4 · R2 experiment boundaries — the four questions that close the resource queue

**Status: APPROVED (2026-12-23, owner `Go.`). No live run has been performed yet.**
Machine-readable twin: `planning/p4-r2-boundaries.json` (promoted from
`collaboration/session-pi-r2/` once the publish claim releases).
Precedent and format: [`docs/P4_R1_BOUNDARIES.md`](P4_R1_BOUNDARIES.md) (approved and executed 2026-12-23).

The R1 arc answered the selector/inheritance/substitution questions for their observed
sub-families and closed 7,553 rows. Stored evidence plus those observations leave four
questions that reach the remaining 7,822 of 9,636 open rows. Drafting is offline work
and produces no runtime claim. Every static artifact keeps `runtimeClaimsMade = false`
until a run produces a pinned trace.

## Shared sections (identical to R1 — carried verbatim in the JSON twin)

**Pins.** Build `3.0.5832351` (2.51) · catalog `stock251` · snapshot `207aaafd…` ·
generation `499bcbf9…` · executable
`D:\Games\Comparison251\bin\x64\Cyberpunk2077.exe`, expected sha256
`d9e567071cf23b4d…d299b2` (re-verify at each launch — a mismatch stops the experiment).

**Environment / isolation / instrumentation / data / stop conditions / recovery /
labels / visual verification.** Exactly the R1 shared sections: zero-install read-only
probes (`PROCESS_VM_READ`) preferred; every installed item manifest-recorded with its
uninstall path; the owner performs all in-game visual checks; labels
`observed · contradicted · unobserved · dropped · unmapped`; stop on any pin drift,
unrecorded plugin, edition change, unreachable subject (report — do not infer absence),
or save touched outside the designated slot.

---

## Experiment 5 — Clothing proxy substitution (reaches 186 rows)

**Question.** When a clothing item's proxy mesh dependency is absent but the item's
appearance shares a supplied mesh dependency, does the engine use the supplied mesh for
the proxy role (garment renders and collides), or does the proxy resolve empty?

| Role | Key | What it is |
| --- | --- | --- |
| **Subject** | `depot:10271619340981373282` — `base\characters\appearances\player\items\legs\proxy\l1_formal_04_rich_03_m\l1_formal_04_rich_03_m.mesh` | Absent proxy mesh; 1 of 1 proxy fields share an appearance with a supplied mesh dependency. This is the originally drafted R1 experiment-3 subject, untested when that run amended to the gate families |
| Control (positive) | An equipped garment whose proxy meshes are all present | Renders and collides normally |
| Control (negative) | A proxy field with no supplied sibling (the river_photomode / asian_vendor class, 0 of 1 shared) | Establishes what an unresolved proxy looks like |

**Success criteria.** *Observed*: the garment renders and behaves like the positive
control with the sibling mesh loaded for the proxy role. *Contradicted*: it behaves like
the negative control. *Inconclusive*: the item cannot be reached in normal play.

**Scope note.** One observation settles the substitution mechanism for the clothing
role; the no-sibling population (0 of N rows) is established by the negative control
under the same review rules. Alternate clothing subject if a confirmation run is needed:
`depot:10398993499711281326` (torso coat, 2 of 2 shared).

## Experiment 6 — Sector prop proxy (reaches 16 rows)

**Question.** When a world-sector prop's proxy mesh dependency is absent but its
appearance shares a supplied mesh dependency, does the in-world prop keep its collision
and interaction role through the sibling mesh?

| Role | Key | What it is |
| --- | --- | --- |
| **Subject** | `depot:10081102546057826939` — `base\worlds\03_night_city\sectors\_external\proxy\2586672975\hinged_a.mesh` | Absent proxy mesh; 24 of 24 proxy fields share an appearance with a supplied mesh dependency |
| Control (positive) | A neighbouring prop of the same family whose meshes are all present | Renders, collides, reacts to impact |
| Control (negative) | The no-sibling proxy population | Establishes the unresolved-proxy appearance |

**Success criteria.** *Observed*: the prop behaves like the positive control — impact
response and solid collision, sibling mesh loaded. *Contradicted*: walks-through, no
impact response. *Inconclusive*: the prop cannot be located.

**Scope note.** With experiment 5 this covers the mesh-proxy residual class (333 rows).
Alternate subject: `depot:12611154378974004696` (`data_term01.mesh`, 8 of 8 shared, an
interactable data terminal). The R1 gate/shutter observation (86 rows handled) is the
in-family precedent.

## Experiment 7 — Lip-sync absent-key endpoint (reaches 7,603 rows)

**Question.** When an actor's local lip-sync index selects an absent key — no English
map row and no supplied twin — does scene playback skip that actor's lip-sync gracefully
(the scene continues, covered actors sync), or does the missing key break the scene's
presentation?

| Role | Key | What it is |
| --- | --- | --- |
| **Subject** | `depot:14279459194675414880` — `base\quest\main_quests\part1\q103\scenes\lipsync\en\q103_11_tunnel_drive\v.anims` | Absent key, no English map row, no supplied twin — the uncovered binding in a mixed scene: the same conversation binds Panam through a supplied localized twin |
| Control (positive) | Panam's supplied twin (`depot:2736023989466305544`) in the same scene — the proven selector loads it | Memory presence moves during the conversation; Panam syncs |
| Control (negative) | The subject key itself, plus two frozen twins from unrelated scenes | Nothing loads for the subject; the frozen twins bound the movement pattern |

**Success criteria.** *Observed*: the scene plays; covered actors sync; the uncovered
actor's line plays without lip-sync and without stalling or breaking the scene.
*Contradicted*: the scene stalls, crashes, or all lip-sync in the scene breaks.
*Inconclusive*: the scene is not reachable in a normal playthrough.

**Scope note.** The selector mechanism is proven (R1 experiment 1); this experiment
settles the failure endpoint for the no-map (2,493), partial-coverage (2,040) and
map-supplied-other-key (542) families by the pre-registered class rule: the engine either
degrades one actor's lip-sync or it does not. Per-row verdicts stay keyed to the session
pin.

## Experiment 8 — Material override with no ancestor (reaches 17 rows)

**Question.** When a material override fails and no ancestor supplies the parameter,
does the surface render the engine default value, render empty, or fall back to another
supplied texture?

| Role | Key | What it is |
| --- | --- | --- |
| **Subject** | `depot:10920329654427998189` — `base\characters\appearances\player\items\weapons\meshes\textures\a0_003_wa__mantisblade_barghest_rm01.xbm` | Absent override texture; 0 of 6 material overrides have a supplied ancestor value for the same parameter |
| Control (positive) | A failed override WITH a supplied ancestor | The behaviour proven by R1 experiment 2 — renders the ancestor value |
| Control (negative) | The same parameter's raw engine default on an unaffected surface | Establishes what default looks like |

**Success criteria.** *Observed*: the parameter renders a definite default state and the
surface otherwise renders correctly. *Contradicted*: the surface renders
broken/untextured beyond the parameter default — a publishable result. *Inconclusive*:
the skin cannot be viewed in normal play.

**Scope note.** Either outcome closes the material class fully. Alternate subject:
`depot:11862411681707259849` (braindance particle masks, 0 of 2).

---

## Out of scope

General gameplay telemetry; performance measurement; mod behaviour beyond the
instrumentation manifest; any build other than `3.0.5832351`; any runtime claim for
artifacts outside these experiments; the direct-exposure and partial-alternative tails
(~1,347 rows — owner acceptance decisions, not experiments); the `preventInQueueAgain`
type-discrepancy question (separate owner decision).

## Approval

| | |
| --- | --- |
| Required | **yes** |
| Approved | **yes** |
| Approved by | owner (2026-12-23) |

Approved on 2026-12-23 (`Go.`) — all four experiments together, as in the R1 arc. Each run proceeds
under the guardrails in [`docs/RULES.md`](RULES.md), records its own session, build and
snapshot pins, and follows [`docs/P4_R2_RUNBOOK.md`](P4_R2_RUNBOOK.md).
