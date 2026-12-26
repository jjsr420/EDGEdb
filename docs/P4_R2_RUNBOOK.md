# P4 · R2 runbook — how each approved experiment runs

**Status: APPROVED 2026-12-23 (`Go.`) — each run follows this order.**
Precedent and shared pre-flight: [`docs/P4_R1_RUNBOOK.md`](P4_R1_RUNBOOK.md) — the same
zero-install read-only probe pattern (`PROCESS_VM_READ`), the same pre-flight order.

Offline only: this page records *how a run proceeds*. It answers nothing by itself and
makes no runtime claim. The owner launches the game and performs every visual check
(standing rule — no agent-driven screen capture).

## Shared pre-flight (identical to R1, before every experiment)

Run in order; any failure stops the experiment before launch:

1. **Pin check** — executable hashes to `d9e567071cf23b4d…d299b2`, reports `3.0.5832351`.
2. **Plugin sweep** — zero unrecorded plugins/overrides beyond the experiment's manifest.
3. **Save snapshot** — record the save-directory count and digest; only the designated
   slot may change.
4. **Catalogue pins** — `stock251` · snapshot `207aaafd…` · generation `499bcbf9…`,
   recorded with the session id on every observation.
5. **Manifest** — write the instrumentation manifest before attaching; uninstall path
   known first.

## Experiment 5 — Clothing proxy substitution

**Probe.** `python.exe -B tools/p4_live_probe_r2_clothing.py` (verdict via `.local/p4r2-clothing.trigger`)

**Subject.** `depot:10271619340981373282` — the legs item
`l1_formal_04_rich_03_m` (proxy mesh absent; 1 of 1 proxy fields share an appearance
with a supplied mesh dependency).

1. Resolve the sibling mesh key for the shared appearance from the catalog before launch
   (probe keyset: subject, sibling, positive-control garment, negative-control class).
2. Launch; attach the probe; confirm the pre-flight record.
3. Owner: acquire the legs item (clothing vendor or closet), equip it, enter photo mode,
   then walk and sprint.
4. Owner records: does the garment render on the legs slot, and does it behave like a
   normal equipped garment (movement, no gaps/clipping anomalies beyond the item's own)?
5. Probe records: mesh loads for the sibling key against the absent subject key.
6. Outcome labels: `observed` / `contradicted` / `unobserved` per the boundaries doc.

## Experiment 6 — Sector prop proxy

**Probe.** `python.exe -B tools/p4_live_probe_r2_sector.py` (verdict via `.local/p4r2-sector.trigger`)

**Subject.** `depot:10081102546057826939` — `hinged_a.mesh` in sector 2586672975
(24 of 24 proxy fields shared). Alternate: `depot:12611154378974004696`
(`data_term01.mesh`, 8 of 8).

1. Resolve the sibling key and the in-world location for the selected prop from the
   catalog before launch.
2. Launch; attach the probe.
3. Owner: travel to the prop, melee or shoot it, then walk into it.
4. Owner records: impact response present? collision solid?
5. Probe records: which mesh handles the prop's proxy role.
6. Outcome labels as above.

## Experiment 7 — Lip-sync absent-key endpoint

**Probe.** `python.exe -B tools/p4_live_probe_r2_lipsync_absent.py` (baseline/post triggers + verdict via `.local/p4r2-lipsync.trigger`)

**Subject.** `depot:10019032449223711007` — the q108 riots crowd actor
(`civ_high_m_37_rus_40`), no English map row, actor index selects the absent key.

1. Build the probe keyset: the subject key, plus every resolving actor binding in the
   same scene (positive controls), from the catalog's scene→lipsync edges.
2. Launch; attach the probe; load a save at or before the q108 riots scene.
3. Owner: play the scene; during the crowd actor's line, watch its mouth/face.
4. Owner records: does the scene continue normally? do the covered actors sync? does the
   uncovered actor's line play without lip-sync?
5. Probe records: the absent-key request (negative control), the resolving bindings'
   loads (positive controls), and no stall/crash markers.
6. Outcome labels as above. A crash or stall here is `contradicted` — a publishable result.

## Experiment 8 — Material override with no ancestor

**Probe.** `python.exe -B tools/p4_live_probe_r2_noancestor.py` (verdict via `.local/p4r2-noancestor.trigger`)

**Subject.** `depot:10920329654427998189` — the mantis-blade Barghest skin texture
(0 of 6 overrides have a supplied ancestor).

1. Probe keyset: the subject, the positive-control material (a failed override with an
   ancestor from the R1 sweep class), and the surface's remaining supplied textures.
2. Launch; attach the probe.
3. Owner: view the mantis-blade Barghest skin (photo mode with the blade equipped, or a
   ripperdoc/vendor preview).
4. Owner records: does the skin render completely apart from a definite default texture
   state, or does it look broken/untextured?
5. Probe records: the failed loads with no ancestor fallback.
6. Outcome labels as above; `contradicted` (visible defect) is a publishable result.

## After every run

Record the session record (pins, manifest, events, owner verdict, probe defects) into
`planning/p4-r2-observations/<experimentId>.json`; run `tools/handoff.py --verify` and
`tools/team.py check`; post the outcome to the board under `p4-kickoff`.
