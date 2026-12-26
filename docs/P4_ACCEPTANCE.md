# P4 · The acceptance-decision package

**Date: 2026-12-23 · Catalog stock251 · snapshot `207aaafd…` · generation `499bcbf9…`**
Package data (`planning/p4-acceptance-package.json`) · [Triage attestation](P4_RESOURCE_TRIAGE.md) · [Arc record](P4_R1_FINAL.md)

Two groups in the open queue carry concrete references with no demonstrated handling:
the stored evidence names the caller and the request path, but nothing in shipped data
shows how the engine responds when the target is absent. These are not experiment
questions — the four executed experiments answered the mechanism questions; these groups
need a **disposition decision**.

## Group 1 — Direct exposure (1,080 rows)

Placed entities name an absent template, parent materials are referenced by children,
widgets declare absent external libraries, streaming worlds lack their compiled
companions — the stored caller is explicit and nothing in the data handles the miss.

| Kind | Rows | What the caller is |
|---|---:|---|
| ent (placed entity templates) | 105 | A placed entity node names the absent template |
| parent (materials) | 102 | A child material references the absent parent |
| inkwidget | 96 | A widget declares the absent external library dependency |
| mesh / particle / cache / inkatlas / scene / bk2 / streamingworld / world | 445 | Structure, effect and world companions lacking providers |
| 37 further kinds | 332 | Rigs, workspots, envprobes, quest phases, styles, fonts… |

**The decision:** accept the exposure as documented (keyed to this package), or
commission targeted observations per family (the runbook pattern applies; the highest-
visibility families are the placed entities and the parent materials — both trivially
reachable in any city save).

## Group 2 — Partial alternatives (267 rows)

Rows whose stored evidence supplies an alternative **under conditions** — e.g. the
lip-sync rows where the map covers some bindings and the remaining bindings take
different absent local keys (the residual check (`planning/p4-r1-lipsync-residual-check.json`)
shows those keys have no twins, so the exposure is real).

| Kind | Rows |
|---|---:|
| anims (partial map coverage) | 184 |
| cache (unowned flats) | 49 |
| json / effect / csv / ent | 34 |

**The decision:** these stay open until their scenes are observed live (the lip-sync
184) or the owner accepts the conditional state as final.

## How to dispose

For either group, the owner states one of:

1. **Accept** — the rows move to a documented accepted-risk state keyed to this package
   (reason cites the decision; the risk evidence is preserved, not deleted).
2. **Commission** — name the family and the observation follows the
   [runbook pattern](P4_R1_RUNBOOK.md).
3. **Hold** — the rows stay exactly as they are, pending future evidence.

Nothing moves without the owner's call. The evidence behind every row is preserved
either way; accepting an exposure records a decision, not a disappearance.
