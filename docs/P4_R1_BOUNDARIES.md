# P4 · R1 experiment boundaries — the four questions that size the resource queue

**Status: APPROVED (2026-12-23). No live run has been performed yet.**
Machine-readable twin: `planning/p4-r1-boundaries.json`.
Precedent and format: [`docs/P8_BOUNDARY.md`](P8_BOUNDARY.md) (approved 2026-12-22, not yet run).

These four boundaries are the gate required by [`R1`](RULES.md) for the four live
questions that the [resource-queue triage](P4_RESOURCE_TRIAGE.md) identified. Stored
evidence is exhausted for the 15,503 rows these questions reach; each question is one
bounded observation. Drafting is offline work and produces no runtime claim. Every
static artifact keeps `runtimeClaimsMade = false` until a run produces a pinned trace.

## Shared sections (apply to every experiment below)

**Pins.** Build `3.0.5832351` (2.51) · catalog `stock251` · snapshot `207aaafddfd63b7f9cbc1e0ee4b8e5df0ad271d5dd5418093284173c99611dff` · generation `499bcbf9209296e614c73ed189558dfe158439a2191ab457f0416eae1421af77` · executable `D:\Games\Comparison251\bin\x64\Cyberpunk2077.exe`, expected sha256 `d9e567071cf23b4d7ba2cc6c2e9c2333da43292aba3a5a5405c4752b90d299b2` (pre-flight verified read-only for P8; re-verify at each launch — a mismatch stops the experiment).

**Environment.** Stock GOG 2.51, base edition, `en-us`. Normal client launch permitted under `R7`, including the platform handshake; the network is never an evidence source.

**Isolation.** Back up the save directory before launch or use a disposable slot; no personal save enters a report. No game-file mutation — instrumentation attaches, it does not patch shipped archives. Catalogues unchanged (`R2`). EdgeCharacter, EdgeNPC, EdgeTerrain, CG and Springfield untouched.

**Instrumentation.** Every item installed is recorded in a manifest — name, version, source, `sha256`, install path — and the uninstall path must be known **before** installing. No restore path, no experiment. Candidates per experiment: REDbridge attach, a RED4ext logging plugin (e.g. a resource-load logger), or a debugger breakpoint. The observation is only interpretable alongside the exact manifest that produced it.

**Data collected.** Session id; build and release; catalog snapshot and generation; observed executable hash at launch; instrumentation manifest; the resource-load events for the subject and control keys with timestamps; the user's visual verdict where the observation is visual. **Not collected:** personal save contents, account or platform identifiers, network traffic, unrelated telemetry.

**Stop conditions.** Stop immediately if: the observed executable hash differs from the pin; an unrecorded plugin or override is detected; the game or DLC edition differs; the instrumentation cannot reach the subject or controls (report instrumentation failure — **do not infer absence**); any save other than the designated slot is touched.

**Recovery.** Quit and detach; restore the save directory from backup; remove installed plugins and confirm install hashes return to pre-run values; run `tools/handoff.py --verify` and `tools/team.py check`.

**Labels.** `observed` · `contradicted` · `unobserved` · `dropped` · `unmapped`. `unobserved` never becomes "impossible"; `contradicted` is a valid, publishable result; dropped events record their cause.

**Visual verification.** The owner performs all in-game visual checks (standing user rule — no agent-driven screen capture). The experiment design states exactly what to look at; the recorded verdict is the owner's word pinned to the session.

---

## Experiment 1 — Lip-sync map selector (reaches 13,180 rows)

**Question.** Does the English lip-sync map selector resolve a scene under
`versions\<token>\` to the same-stem current scene's map row — so the actor's missing
legacy `.anims` request is satisfied by the localized twin — or does the map's
exact-scene-ID keying leave the local actor index selecting the missing key?

| Role | Key | What it is |
| --- | --- | --- |
| **Subject** | `depot:1000576166128932167` — `base\quest\main_quests\part1\q114\scenes\versions\gold\lipsync\en\q114_09a_construction\teddy.anims` | Absent legacy path; the English map holds a row for the same-stem current scene `q114_09a_construction.scene`, same voice tag, same actor file, pointing at the supplied localized twin |
| Control (positive) | A current-scene (non-`versions`) lipsync import whose map row points at its twin | Should play lip-sync from the twin — proves the map+ twin path works when the IDs line up |
| Control (negative) | A lipsync import with no map row and no twin | Should show absent lip-sync — proves the check detects absence |

**Success criteria.** *Observed*: both controls resolve as designed and the versions-scene
actor's lines show lip-sync driven by the twin. *Contradicted*: controls resolve but the
versions-scene actor shows no lip-sync (or the log shows the missing key requested and no
twin load). *Inconclusive*: the scene cannot be reached in a normal playthrough — report
`unobserved` with cause.

**Scope note.** One scene observation settles the selector question for the class; it
does not verify every one of the 13,180 rows. A single observed result justifies moving
the class per the review rules; per-row verdicts stay keyed to this experiment's pin.

## Experiment 2 — Material-override inheritance (reaches 1,690 rows)

**Question.** When a material instance's override texture fails to load, does the
rendered surface use the parent material's ancestor parameter value, or does the
parameter render empty/default?

| Role | Key | What it is |
| --- | --- | --- |
| **Subject** | `depot:10000091156986136612` — `base\worlds\03_night_city\sectors\_external\proxy\1178130208\rt_2lanes_highway_10m_no_barrier_side_l_e.xbm` | Absent override texture; all 4 of 4 material overrides have a supplied ancestor value for the same parameter |
| Control (positive) | A material whose override texture is present | Should render the override — proves the observation point shows overrides |
| Control (negative) | The parent material's parameter value | Establishes what the inherited value looks like |

**Success criteria.** *Observed*: the surface renders with the ancestor's texture where
the override is absent. *Contradicted*: the surface renders empty/default/untextured in
that parameter. The owner records the visual verdict at the specified location;
instrumentation logs the failed resource load.

## Experiment 3 — Mesh proxy substitution (reaches 418 rows)

**Question.** When an entity's proxy mesh dependency is absent but an
appearance-sharing sibling supplies the same mesh, does the engine use the supplied
mesh for the proxy role, or does the proxy resolve empty?

| Role | Key | What it is |
| --- | --- | --- |
| **Subject** | `depot:10271619340981373282` — `base\characters\appearances\player\items\legs\proxy\l1_formal_04_rich_03_m\…` | Absent proxy mesh; 1 of 1 proxy fields share an appearance with a supplied mesh dependency |
| Control (positive) | An appearance whose proxy mesh is present | Proxy renders/collides normally |
| Control (negative) | The same appearance with the proxy field verified absent | Establishes what "no proxy" looks like |

**Success criteria.** *Observed*: the subject's proxy role behaves like the positive
control (lod/collision evidence at the item). *Contradicted*: it behaves like the
negative control. The distinction is recorded by the owner's visual check plus the
resource-load log.

## Experiment 4 — Atlas slot selection (reaches 215 rows)

**Question.** When an atlas binding's mapped-slot texture is absent, does atlas
selection fall back to another numbered slot holding a supplied texture, or does the
binding resolve empty ("a nonzero missing key bypasses the empty-key search")?

| Role | Key | What it is |
| --- | --- | --- |
| **Subject** | `depot:10143588524992009886` — `base\gameplay\gui\widgets\devices\libraries\base\atlas_base_milit_hd.xbm` | Absent atlas texture; 1 of 1 atlas bindings have a supplied texture in another numbered slot |
| Control (positive) | An atlas binding whose mapped slot is present | Renders the mapped slot |
| Control (negative) | A binding with no supplied slot anywhere | Establishes what an empty atlas slot looks like |

**Success criteria.** *Observed*: the widget/device renders the supplied alternate-slot
texture. *Contradicted*: the slot renders empty. The "selected resolution can change the
request" caveat is recorded: the observation pins the resolution in use.

---

## Out of scope (all four experiments)

General gameplay telemetry; performance measurement; mod behaviour beyond the
instrumentation manifest; any build other than `3.0.5832351`; any runtime claim for
artifacts outside these experiments; the `preventInQueueAgain` type-discrepancy question
(separate owner decision).

## Approval

| | |
| --- | --- |
| Required | **yes** |
| Approved | **yes** |
| Approved by | owner (2026-12-23) |

Approved on 2026-12-23 (`Go.`) — all four experiments together, as in
[`docs/P8_BOUNDARY.md`](P8_BOUNDARY.md). Approval authorizes the experiments; no run has
been performed. Each run proceeds under the eight guardrails in [`docs/RULES.md`](RULES.md)
and records its own session, build and snapshot pins; the runbook is
[`docs/P4_R1_RUNBOOK.md`](P4_R1_RUNBOOK.md).
