# Phase 10 — Preparation & Readiness Baseline

- Status: **`prep-ready`** (not started — no P10 exit checks run yet)
- `runtimeClaimsMade`: `false`
- Baseline handoff: `artifacts/EDGEdb-handoff-4450d3beef8a07a1.zip`
- Machine-readable twin: planning/p10-prep.json

## Upstream Exit Matrix (Exact Current Disk State)

| Phase | Artifact | Status | Checks | `allChecksPassed` | `runtimeClaimsMade` | All Checks Have `witness` |
| --- | --- | --- | --- | :---: | :---: | :---: |
| P3 | `planning/phase3-exit.json` | `passed` | `—` | `—` | `—` | `—` |
| P4 | `planning/p4-exit.json` | `complete-offline` | `—` | `—` | `—` | `—` |
| P5 | `planning/p5-exit.json` | `passed-offline` | `—` | `true` | `false` | `—` |
| P6 | `planning/p6-exit.json` | `passed-offline` | `—` | `true` | `false` | `yes` |
| P7 | `planning/p7-exit.json` | `passed-offline` | `5/5` | `true` | `false` | `no` |
| P8 | `planning/p8-exit.json` | `passed-scoped-live` | `5/5` | `true` | `true` (`p8-tdb-squad-fence-base` only, mirror) | `yes` |
| P9 | `planning/p9-exit.json` | `passed-offline` | `9/9` | `true` | `false` (`0` `xbm` changed) | `yes` |

## Existing Foundations to Build On

- **`edgedb/service.py`**: shared loopback-only, read-only `dispatch()` contract used by both CLI and HTTP, supporting `catalogs`, `evidence`, `classifications`, `repairs`, `gameplay`, `search`, `inspect`, `world`, `impact`, `structure`, `bindings`, `type`, `variant`, `uses`, `usedBy`, and `paths`.
- **`edgedb/demo.py` + `edgedb/demo.json`**: portable synthetic catalog (`demo`) that runs with **zero game installation** and intentionally includes one malformed link to exercise incomplete-coverage diagnostics.

## P10.1–P10.5 Execution Queue

1. **P10.1 · Stabilize the interface** — add a versioned `capabilities` action (independent `schemaVersion`, `transportVersion`, `capabilities`), structured error codes for unsupported requests, typed Python client wrapper, and bounded read-only MCP adapter contract.
2. **P10.2 · Prove integration** — build two independent sample clients (property inspector + region/map viewer) exercising `capabilities`, `search`, `inspect`, `usedBy`, scenario filters, diagnostics, and unavailable-service handling against the portable `demo` catalog without reading each other's files.
3. **P10.3 · Package for local use** — document local install, opt-in indexing, resource budgets, repair, migration, small-report export, generated-data removal, and dependency/dictionary rights (`0` extracted game content shipped).
4. **P10.4 · Verify release quality** — run automated checks for correctness, cancellation/interruption, failed-migration preservation of old catalog, privacy, supported builds (`stock25` `3.0.5813403`, `stock251` `3.0.5832351`), known blind spots, and fresh-setup `demo` run.
5. **P10.5 · Establish maintenance** — record maintainer ownership and runbooks for reporting a bad link, reproducing a disputed result, adding a parser, and validating a new game patch.

## Exit Criteria (To Verify in P10)

- Two independent clients obtain equivalent answers for the same query and scope, including unknowns.
- An unsupported request returns a specific reason and structured error code.
- A failed migration preserves the previous catalog snapshot intact.
- Fresh setup can run the portable `demo` example with no game installation.
