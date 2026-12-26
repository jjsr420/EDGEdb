# EDGEdb · Resource-queue triage attestation

Open-queue index (`planning/classifications.json`) · Attestation report (`planning/p4-resource-triage.json`) · [Gap inventory](TWEAKDB_INVENTORY.md)

Every one of the **17,189 open resource rows** already carries a per-row reason and a
study list from the six-check evidence study and its dedicated traces. This pass verifies
that coverage end to end, groups the queue into blocker classes, and separates what a
live `R1` observation can move from what an owner decision can close. No flag changes;
no runtime claims.

## Verdict

**The queue is not waiting on study coverage — it is waiting on engine behavior.**
Eight blocker classes cover all 17,189 open rows:

| Blocker class | Rows | Kinds | What would close it |
|---|---:|---|---|
| Lip-sync map selector | 13,180 | anims | Live: does the selector resolve a `versions\<token>\` scene to the same-stem current scene row? |
| Material-override inheritance | 1,690 | xbm 1,316, mlsetup 200, mlmask 169 | Live: does a material inherit the ancestor parameter value when its override texture fails to load? |
| Direct exposure | 1,083 | ent 105, parent 102, inkwidget 96, … | Owner decision or live verification per reference chain |
| Mesh proxy substitution | 418 | mesh | Live: does proxy substitution engage when the proxy mesh is absent but an appearance-sharing dependency is supplied? |
| Partial alternative | 267 | anims 184, cache 49, json 22 | Mixed/unexplained rows awaiting their trace's next step |
| Modeled skip, residual risk | 256 | json | Final under the current rules (handled next to risk) |
| Atlas slot selection | 215 | xbm | Live: does atlas selection fall back to another numbered slot? |
| Engine behavior, unverified | 80 | app 24, cache 16, bk2 12 | Case-by-case |

The four live questions together reach **15,503 rows** (90.1% of the queue). Each is a
single, bounded observation under the recorded `R1` bounds — game launch, pinned
session id, build, catalog snapshot and generation on every observation, results
labelled observed / contradicted / unobserved. None has been run.

## Coverage attestation

* 17,189 of 17,189 open rows have a non-empty per-row reason; 0 lack an explanation.
* Every open row cites `classify-imports` + `classify-resources` plus its kind's
  dedicated trace where one exists.
* **53 thin-coverage rows** list a single study (`classify-physical`; kinds led by
  mesh 31, effect 9, cache 7). They keep valid explanations but carry the least
  corroboration in the queue — the first place to look if any row is pressed.
* Mixed rows (modeled handling next to a risk marker, e.g. the 256 localization-map
  skips) match the review rules exactly; no stored-data flip is available.

## Method and verification

`tools/p4_resource_triage.py` reads planning/classifications.json
(sha pinned in the report), asserts the open count against the index's own receipt,
classifies every open row by its reason's blocker class, and sizes the four live
questions against the classified rows. [tests/test_p4_resource_triage.py](../tests/test_p4_resource_triage.py)
pins every number above. The classification is a reading of the stored reasons; it
changes no flags and creates no provider.
