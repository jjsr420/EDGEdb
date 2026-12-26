# EDGEdb public handoff

## Start here

Start with [the rebuild instructions](README.md#build-from-a-game-folder) and [tool versions and inputs](docs/TOOLCHAIN.md). [Run order](docs/RUN_ORDER.md) maps the scripts from the game folder to each database. The [study index](docs/STUDY_INDEX.md) groups the guides by question and phase.

## What to build

* For the complete publication on another computer, use [the full rebuild and restore instructions](docs/FULL_DATABASE.md). Take the matching private backup or input pack with the source checkout. The repository contains the verifier and table inventory.
* For a previous kit or an existing database, use the [identifier checks and migration instructions](docs/REDACTION.md). Keep active game-validation receipts separate from the portable export.
* For a file or dependency lookup, build one registered game version with `tools/rebuild.py`. The SQLite reader works directly on that result. [Current checks](CHECKPOINT.md) list the counts to expect.
* For the web explorer, provision an empty PostgreSQL database for EDGEdb and import that catalog. [PostgreSQL setup](pg/README.md) covers the connection, import modes and smoke tests.
* For the earlier runtime study, follow [P8 reproduction](docs/P8_REPRODUCTION.md). The four public fixtures preserve the recorded prediction outcomes. A replay uses the original snapshot and session identifiers. Keep them separate from a new scan.
* For historical classifications, motion, quest or world analysis, read the relevant study before generating anything. A game-only build has no recorded play session, owner decisions, second installation or prior comparison receipts. Some studies require these inputs. An empty study table tells you the study is unloaded.

## How to continue a build

Run commands from the repository root unless a guide explicitly changes directories. A scan writes the inventory before deep inspection. After an interruption, use the same build command with the same folder. Keep the deep ledger and the published database together. A mismatched catalog requires an explicit rescan or a separate checkout. Read `.local/<catalog>.json` to identify the active generation.

The earlier [project status](PROJECT_STATUS.md), [roadmap](ROADMAP.md) and [rules](docs/RULES.md) describe the original investigation. [P5/P6 animation join](docs/P6_ANIM_JOIN.md) records `joinComplete = true` for four closed questions. They cover graph ownership (`P5.1-graph-ownership`), population coverage (`P5.1-animset-population-coverage`), absent stock animations (`P5.1-scene-anims-absent-in-stock`) and indirect scene reachability (`P6-indirect-scene-reachability`). These are historical static results.

## What to preserve

Keep stock archives, DLLs, game caches, saves, database files, passwords and personal observation logs outside Git. This handoff describes the public workflow. Private coordination records and machine-specific directions are omitted. Historical experiment permissions in the guides apply only to those experiments. Rebuilding and replaying the public fixtures require no game launch.
