# P8.2 — Experiment boundary: RTDB.SquadFenceBase

**Historical plan, approved 2026-12-22.** See the [subsequent result](P8_OBSERVATION.md).
Machine-readable twin: `planning/p8-boundary.json`.

This document is the gate required by `R1`. Nothing launches until it is approved. Drafting it is offline work and produces no runtime claim.

## 1. The question

> Do the 12 uses of `RTDB.SquadFenceBase` read inner/outer fence padding as `0.0` through direct flat access while the typed record getter returns absent?

One prediction, from `planning/p8-predictions.json` id `p8-tdb-squad-fence-base`:

| Field | Value |
| --- | --- |
| Target | `RTDB.SquadFenceBase` |
| Kind | `tweakdb-lookup` |
| Expected outcome | `direct-flat-returns-zero-getter-null` |
| Prior evidence | `docs/RE_RECORD_LOOKUP.md`, `docs/TRACE_RECORDS.md` |

## 2. Pins

| Pin | Value |
| --- | --- |
| Build | `3.0.5832351` (2.51) |
| Catalog | `stock251` |
| Snapshot | `207aaafddfd63b7f9cbc1e0ee4b8e5df0ad271d5dd5418093284173c99611dff` |
| Generation | `499bcbf9209296e614c73ed189558dfe158439a2191ab457f0416eae1421af77` |
| Executable | `D:\Games\Comparison251\bin\x64\Cyberpunk2077.exe` |
| Expected `sha256` | `d9e567071cf23b4d7ba2cc6c2e9c2333da43292aba3a5a5405c4752b90d299b2` |

**Pre-flight already done, read-only:** the live executable hashes to `d9e5670…d299b2`, identical to the catalog pin, and reports file version `3.0.5832351`. A trace from this install may join `stock251` without a build mismatch. Re-verify at launch; a mismatch stops the experiment.

## 3. Controls — declared before the run

| Role | Record | Flat inner/outer | Record row | Getter should |
| --- | --- | ---: | --- | --- |
| Positive (high) | `Squads.OffensiveFence` | 3.0 / 3.0 | present | return 3.0 |
| Positive (low) | `Squads.DefensiveFence` | 1.0 / 1.0 | present | return 1.0 |
| **Subject** | `RTDB.SquadFenceBase` | 0.0 / 0.0 | **absent** | be absent or null |

Two positives with *different* non-zero values bracket the subject. If all three read `0.0` the getter is broken and the result is **inconclusive**, not confirming. If both positives resolve and the subject does not, the prediction is **observed**. A constant `0.0` or a constant `1.0` cannot pass as a result.

## 4. Environment

Stock GOG 2.51, base edition, `en-us`. Normal client launch is permitted under `R7`, including the platform handshake; the network is never an evidence source. The offline product is unaffected either way.

## 5. Isolation

- **Saves:** back up the save directory before launch, or use a disposable slot. No personal save enters the data set or a report. Save inspection is limited to the padding fields under test.
- **Game files:** no mutation. Instrumentation attaches; it does not patch shipped archives.
- **Catalogues:** unchanged — `R2` still requires catalogue inputs to be registered stock archives only.
- **Other projects:** EdgeCharacter, EdgeNPC, EdgeTerrain and CG are untouched.

## 6. Instrumentation

Candidates: REDbridge attach, a RED4ext plugin, or a debugger breakpoint on the getter. Every item used must be recorded in a manifest — name, version, source, `sha256`, install path — **and the uninstall path must be known before installing**. No restore path, no experiment.

Instrumentation changes runtime behaviour, so the observation is only interpretable alongside the exact manifest that produced it.

## 7. Data collected

Session id; build and release; catalogue snapshot and generation; observed executable hash at launch; instrumentation manifest; for each of the three records the raw flat bytes at the recorded offsets, the direct-flat value and the typed getter result; the event sequence with timestamps; and any dropped or unmapped events with their cause.

**Not collected:** personal save contents, account or platform identifiers, network traffic, unrelated gameplay telemetry, or logs outside scope.

## 8. Stop conditions

Stop immediately if:

1. the observed executable hash differs from the pin — the trace cannot join `stock251`
2. an unrecorded plugin or override is detected in the install
3. the game or a required DLC edition differs from the pinned edition
4. the getter cannot be reached with any of the three records — report instrumentation failure; **do not infer absence**
5. any save other than the designated slot is touched
6. more than the three records are read

## 9. Recovery

Quit and detach; restore the save directory from the pre-launch backup; remove installed plugins and confirm install hashes return to their pre-run values; then run `tools/handoff.py --verify` and `tools/team.py check` to confirm the repository is unchanged.

## 10. Labels

`observed` · `contradicted` · `unobserved` · `dropped` · `unmapped`

- `unobserved` never becomes "impossible"
- `contradicted` is a valid, publishable result
- a dropped event records its cause; an unmapped event records its raw payload

## 11. Success criteria

| Outcome | Condition |
| --- | --- |
| **Observed** | Both positives resolve through the getter; `RTDB.SquadFenceBase` does not, and its flat fields read `0.0` |
| **Contradicted** | `RTDB.SquadFenceBase` resolves through the getter, or its flat fields are not `0.0` |
| **Inconclusive** | Positives fail to resolve, or instrumentation cannot reach the getter → report `unobserved` with cause |

## 12. Out of scope

The other 14 predictions; general gameplay telemetry; performance measurement; mod behaviour; any build other than `3.0.5832351`; and any runtime claim for an artifact outside this experiment.

## 13. Approval

| | |
| --- | --- |
| Required | yes |
| Approved | **yes** |
| Approved by | owner (2026-12-22) |

Approved on 2026-12-22 (`Proceed.`). Execution proceeds under the eight guardrails in [`docs/RULES.md`](RULES.md).
