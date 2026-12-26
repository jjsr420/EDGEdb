# Phase 10.3 — Local Packaging, Migration & Rights Guide

This Phase 10 guide covers the **local, read-only** indexing tool and synthetic demo. The [public recovery release](FULL_DATABASE.md) separately provides a PostgreSQL database and portable study inputs. Game installation archives, saves and private binaries stay outside both packages.

## Local Installation & Portable Demo

- Requires Python 3.12+ (standard library only; no runtime pip dependencies required for core contract or `demo`).
- Run the portable synthetic example with **zero game installation**:
  ```powershell
  python.exe -B -m edgedb demo
  ```
- Inspect the generated catalog using the shared loopback contract (`edgedb.p10_contract.EdgedbClient` or `edgedb.service.dispatch`).

## Opt-In Indexing & Resource Budgets

- Game archive indexing is strictly **opt-in** and read-only against user-selected stock game directories.
- Each catalog snapshot is stored as an immutable, SHA-256 content-addressed SQLite file under `.local/` with a small atomic pointer JSON (`stock25.json`, `stock251.json`, `demo.json`).
- Keep query pagination bounded (`limit`, `cursor`) and pass `timeout_ms` / cancellation predicates for graph traversal (`paths`).

## Repair, Migration & Removal

- **Repair:** Re-run the phase/catalog generator with `--check` to detect drift or corruption without mutating published snapshots.
- **Migration:** Write the new snapshot to a new content-addressed file and swap the pointer JSON atomically (`tmp.replace(ptr)`). If migration fails before swap, the previous catalog snapshot stays intact and active readers remain consistent.
- **Small-report export:** Export JSON/Markdown summaries from `planning/` and `docs/` without copying `.local/*.sqlite` catalogs.
- **Removal:** Delete `.local/` to remove all generated catalog data without touching any game directory or save folder.

## Dependency & Dictionary Rights

- Core Python package uses the Python standard library only.
- Optional reading-edition build (`tools/build-roadmap.cjs`) uses `marked` (MIT) and bundles zero game assets.
- External name dictionaries and stock game archives remain strictly user-local and excluded from packaged deliverables.
