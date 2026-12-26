# EDGEdb rules

Historical research policy. These permissions describe the original controlled environment. They grant no access to a reader’s installation or accounts.

Canonical list. Every other document that states a rule is restating one of these; if a restatement disagrees, this file wins and the other copy is the bug.

Rules are numbered `R1`…`R7`. Each records what is prohibited, what is permitted, why it exists, who may change it, and how it is enforced.

**Change control.** A rule changes only by owner direction, recorded as a dated entry in the change log at the bottom of this file. No session may relax a rule on its own initiative. Editing a rule without an entry here is a defect, not a decision.

---

## R1 — Live work is permitted. Record the bounds.

**Lifted 2026-12-22 by owner direction.** The previous blanket prohibition on live work is removed. This is what unblocks `P8.2`–`P8.4`.

**Permitted now:** launching the game; attaching a debugger or instrumentation; injecting an observer; inspecting saves; capturing logs, traces and runtime observations.

**Required whenever it is done:**
- write the experiment boundary first (`P8.2`): the question, environment, isolation, data collected, stop conditions and recovery plan
- pin the session id, build, catalog snapshot and generation to every observation
- label each result `observed`, `contradicted`, `unobserved`, `dropped` or `unmapped`
- a trace from a different build or snapshot must not silently join the current catalog

**Still prohibited:** secrets or credentials in any tracked file, artifact or board post (`R3`); building a catalogue from inputs that are not registered stock archives (`R2`). Everything else that used to sit in this list — instrumentation, mods, install edits, editor and EDGEkit settings, normal client launch — is now permitted under `R7`.

**Rationale for the lift.** Static evidence now covers P1–P7, and the questions that remain are runtime claims that static analysis cannot settle — which action actually fires, which branch actually plays. Continuing to forbid observation was blocking `P8` without protecting any static claim that is already reproducible from pinned bytes.

**What this lift does not do.** It permits live work; it does not make any live claim. Every existing artifact was produced offline and keeps `runtimeClaimsMade = false`. Those statements stay true — they record what was done, not what is now allowed. A live claim still requires an observation trace pinned to a snapshot, and no static artifact may be upgraded to a runtime claim without one.

**Enforced by.** `P8.2` boundary plus the `runtimeClaimsMade` labelling: `staticAnalysisMakesNo*Claim` checks assert `false` on static artifacts, and a live report must carry its own session, build and snapshot pins.

---

## R2 — Registered stock inputs only (catalogue inputs)

**Narrowed 2026-12-22.** This rule now governs **what may enter a catalogue**. It no longer prohibits instrumentation, mods or environment changes; those are `R7`.

**Prohibited:** building or extending a catalogue from any input not named in `edgedb/game-builds.json`; substituting extracted or re-exported files for the pinned originals inside a catalogue.

**Permitted:** the 57 archives and 3 gameplay caches registered per build, verified by size and SHA-256.

**Rationale.** Catalogues are only comparable if both builds are the same known inputs. Unregistered files make "absent in stock" unprovable — and that claim is the substance of P2, P3, P5 and P6.

**Enforced by.** `stock.py` rejects unlisted catalogue inputs; `verify_pointers` and the snapshot pins in every catalogue; `handoff.py --verify`.

---

## R7 — Instrumentation and environment changes are permitted

**Added 2026-12-22 by owner direction.** This is what actually unblocked live observation.

**Permitted:** installing and running instrumentation — RED4ext/redscript plugins, REDbridge attach, debuggers, hooks and third-party observation tools; mods and overrides installed *for observation*; installation edits; global editor and EDGEkit settings changes; launching the game through its normal client, including any network or account handshake that client performs.

**Required — recording, not gating:** for each experiment record what was installed (name, version, source, file hashes) and keep a restore path so the environment can return to its prior state. Instrumentation changes runtime behaviour, so an observation is only interpretable alongside the exact instrumentation that produced it.

**Why this is separate from `R2`.** `R2` protects what enters a catalogue. That protection never required forbidding mods. Conflating the two blocked live work while protecting nothing.

**Enforced by.** Experiment provenance in the `P8.2` boundary and `P8.4` report; the `runtimeClaimsMade` label on anything derived from a live run.

---

## R3 — No secrets in the project

**Prohibited:** API keys, tokens, credentials or personal data in any tracked file, generated artifact, or board post.

**Rationale.** The project is shared and its outputs are published to readers and a handoff archive.

**Enforced by.** Review. Flag any field that looks credential-shaped even when its shape suggests prose.

---

## R4 — The board is append-only

**Prohibited:** editing, retracting or deleting a posted message; rewriting history to remove a mistake.

**Permitted:** posting a correction that references the earlier message. Closed topics accept corrections only; new findings open a new topic.

**Rationale.** The record of what was claimed, when, and what was later corrected is the point. A retracted claim that leaves no trace teaches nothing.

**Enforced by.** `board.py check` (topic registry + tag vocabulary); messages before `topics.json` `enforcedFrom` are grandfathered, never rewritten.

---

## R5 — Claim a phase lane before editing it

**Required:** `team.py claim <phase> <session>` before touching files in that phase; `release` when finished.

**Permitted:** claiming a lane that already has work in flight — a claim asserts ownership, not cleanliness.

**Rationale.** Two sessions in one lane produce interleaved half-states and an unreviewable baseline.

**Enforced by.** `team.py check` reports `unclaimedPhaseWork` by name. Note: this reports, it does not block a publish refresh — see the residual gap in board `#45`.

---

## R6 — Evidence discipline

**Required:**
- a `--check` that recomputes and compares to the committed artifact, byte for byte
- deterministic output: sort anything built from a set
- checks gated on evidence rows, never on a tier label or a self-declared flag
- one claim per check with its command and exit code; no bundled multi-phase claims
- negative evidence is a result and is recorded, not deleted
- coverage stated with its denominator

**Rationale.** Every defect found in the P1–P7 audits was one of these six, not an arithmetic error.

**Enforced by.** Per-phase `--check` scripts, and the audit record in board topics `phase1-4-audit`, `p5-audit`, `p6-kickoff`, `p7-kickoff`.

---

## Guardrails for live work

Owner-approved 2026-12-22. These are **requirements attached to an authorized experiment, not blockers**. They exist so that a live run produces evidence instead of an anecdote.

1. **Saves are isolated.** Back up, or use a disposable slot. Personal saves are never part of the data set and never appear in a report. Nothing beyond the specific question is inspected.
2. **Instrumentation is recorded and reversible.** Keep a manifest — name, version, source, hashes — and know the uninstall path *before* installing. If the environment cannot be restored, the experiment does not start.
3. **The observation is pinned.** Session id, build, catalogue snapshot and generation travel with every observation. A trace without them is not evidence.
4. **Controls are declared first.** A positive and a negative control chosen before the run, so "nothing happened" cannot be mistaken for a result.
5. **Stop conditions are written down** in advance, together with what recovery looks like if the run ends badly.
6. **Labels are exhaustive and exclusive:** `observed`, `contradicted`, `unobserved`, `dropped`, `unmapped`. `unobserved` never becomes "impossible".
7. **No silent upgrades.** A static artifact never becomes a runtime claim without a trace from the experiment. `runtimeClaimsMade` flips only when a trace supports it.
8. **Evidence provenance stays local.** The network may be used to launch the client; it is never a source of evidence. Evidence is pinned files and recorded observations.

---

## Where the rule is restated

These documents carry copies of `R1`. They must stay consistent with this file; a divergence is a bug in the copy.

| Document | Statement |
| --- | --- |
| `HANDOFF.md` | operating limits |
| `CHECKPOINT.md` | per-checkpoint limits |
| `ROADMAP.md` | P8 scope boundary |
| `docs/REPAIRS.md` | phase gate |
| `collaboration/README.md` | advisory claim scope |

Per-artifact scope lines in `docs/P5_RECOVERY.md` and `docs/P6_*.md` are generated by their own tools and record that **those artifacts** were built offline. They are historical statements about past work and remain correct after the lift; none of them states a forward-looking prohibition.

## Change log

- **2026-12-22** — `RULES.md` created. `R1`–`R6` enumerated from existing practice.
- **2026-12-22** — **`R1` lifted by owner direction.** Live work (game launch, debugger, instrumentation, save inspection, runtime observation) is now permitted, subject to the recorded experiment boundary and snapshot pinning above. No artifact's `runtimeClaimsMade = false` statement is affected. This entry is the authorization for `P8.2`–`P8.4`.
- **2026-12-22** — **Live-work guardrails approved by owner direction**, added above as eight numbered requirements. They gate the *conduct* of an experiment, not the permission to run one.
- **2026-12-22** — **`R2` narrowed; `R7` added, by owner direction.** `R2` now governs catalogue inputs only. `R7` permits instrumentation, mods, installation edits, editor and EDGEkit settings changes, and normal client launch including its network/account handshake — with a standing requirement to record what was installed and keep a restore path. `R1` was lifted but observation was still impossible without this, because instrumentation is the only way to see runtime behaviour. **Deliberately retained:** `R3` no secrets, `R4` append-only board, `R5` phase claims, `R6` evidence discipline. None of them blocks progress, so lifting them would remove protection without unblocking anything.
