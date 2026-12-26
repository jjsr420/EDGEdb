# P4 · R1 four-experiment arc — closing record

**Four approved live experiments, executed 2026-12-23. Three `observed`, one `unmapped`
with a refined blocker. 7,357 resource rows closed by live observation. Open resources:
17,189 → 9,648 after the owner audit (see below).**

[Boundaries](P4_R1_BOUNDARIES.md) · [Runbook](P4_R1_RUNBOOK.md) · Records: lipsync (`planning/p4-r1-observations/p4-r1-lipsync-map-selector.json`) · material (`planning/p4-r1-observations/p4-r1-material-override-sweep.json`) · gates (`planning/p4-r1-observations/p4-r1-mesh-proxy-substitution.json`) · atlas (`planning/p4-r1-observations/p4-r1-atlas-slot-selection.json`) · consumer mapping (`planning/p4-r1-atlas-consumers.json`)

## Results

| # | Experiment | Outcome | Closed | Instrument |
|---|---|---|---:|---|
| 1 | Lip-sync map selector (amended subject: Epistrophy scan scene) | **observed** | 5,599 | Owner visual (cab screen lip-sync) + memory movement pattern |
| 2 | Material-override inheritance (amended subject: q003 area class-row props) | **observed** | 1,673 | Owner photo-mode sweep — no breakage across class-row props |
| 3 | Mesh proxy substitution (amended subject: city gate/shutter families) | **observed** | 85 | The tested gates blocked both movement and shots. Impacts produced sparks. |
| 4 | Atlas slot selection | **observed** (via mapping) | 210 | Live runs strictly cleared two device families; the catalog usedBy index resolved the family to the elevator UI, whose panel had already rendered fine with the HD variants absent |

Every outcome is keyed to a pinned session (build `3.0.5832351`, catalog `stock251`,
snapshot `207aaafd…`, generation `499bcbf9…`, launch-time executable hash). All probes
were zero-install read-only (`PROCESS_VM_READ`); nothing was written into the game
install; the owner performed every visual and physical check.

## Reading the historical results

The first review counted the atlas case as unmapped. A later lookup identified its device family. The table includes that update. The four row counts refer to separate review categories and observation scopes. A category can have thousands of rows even when only a few examples were seen. The observation reports above are public summaries. A fresh scan cannot reproduce those decisions.
