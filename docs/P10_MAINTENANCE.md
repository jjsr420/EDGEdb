# Phase 10.5 — Maintenance & Patch Validation Runbook

## Ownership Table

| Surface | Owner | Primary Files |
| --- | --- | --- |
| Core contract & error codes | EDGEdb Core Maintainer | `edgedb/p10_contract.py`, `edgedb/service.py` |
| Portable fixture & sample clients | Integration Maintainer | `edgedb/demo.py`, `tools/p10_client_inspector.py`, `tools/p10_client_map.py` |
| Domain parsers (P4–P7) | Domain Adapter Maintainers | `edgedb/p4_*.py`, `edgedb/p5_*.py`, `edgedb/p6_*.py`, `edgedb/p7_*.py` |
| Cross-build diff & rollback (P9) | Release Maintainer | `edgedb/p9_diff.py`, `tools/p9_diff.py` |
| Optional live observation (P8) | Live Scope Owner | `edgedb/p8_report.py`, `tools/p8_live_probe.py` |

## Runbook 1 — Report a Bad Link

1. Record the catalog name, snapshot SHA-256, `depotKey` (single-prefixed `depot:<id>`), and query parameters.
2. Reproduce with `dispatch_envelope()` or `EdgedbClient` and capture the full JSON response including `schemaVersion` and any `issues`.
3. Open a board post under the relevant phase topic with exact repro steps and negative evidence.

## Runbook 2 — Reproduce a Disputed Result

1. Pin the exact `build`, `snapshot`, and `generation` hashes from `planning/p*-exit.json`.
2. Run the corresponding tool with `--check` (read-only) and confirm byte-for-byte determinism.
3. Cross-check the check's structured `witness` dictionary against its underlying source database.

## Runbook 3 — Add a New Parser / Adapter

1. Claim the phase lane via `python.exe -B tools\team.py claim <lane> <session>`.
2. Keep parsers pure and deterministic; emit explicit `issues` / `openItems` for unreadable records.
3. Add a fail-closed unit test proving invalid or drifted inputs fail the exit check.
4. Register any new action in `edgedb/service.py` and `edgedb/p10_contract.py` (`SUPPORTED_ACTIONS`) and bump `descriptorVersion` if needed.

## Runbook 4 — Validate a New Game Patch

1. Register the new stock build and SHA-256 hashes separately without overwriting prior builds.
2. Run `tools/p9_diff.py` to generate archive identity diffs, `base` vs `ep1` TweakDB edition diffs, and incremental invalidation plans.
3. Rehearse atomic rollback in an isolated temporary directory before swapping any active pointer.
4. Record honest negative results (e.g., `0` changed textures) in both `limits` and `openItems`.
