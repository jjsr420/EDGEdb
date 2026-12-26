# EDGEdb public handoff

## Start here

To open the entire database, follow [the GitHub download, restore and web app guide](docs/FULL_DATABASE.md). For a new scan of your game installation, use [the game-folder instructions](README.md#build-from-a-game-folder) and [tool versions and inputs](docs/TOOLCHAIN.md). [Run order](docs/RUN_ORDER.md) maps the scripts from the game folder to each database. The [study index](docs/STUDY_INDEX.md) groups the guides by question and phase.

## What to build

* For the complete publication, use the [recovery-v1 release](https://github.com/jjsr420/EDGEdb/releases/tag/recovery-v1) with `git checkout recovery-v1`. Run `python -B tools/download_database.py --backup` for the prepared PostgreSQL database or use `--archive` for its 304 SQLite and JSON inputs. The [recovery guide](docs/FULL_DATABASE.md) covers both routes and verification of all 347 tables.
* For the December 24 snapshot, follow the [639-table restoration instructions](docs/FULL_DATABASE.md#companion-database-dump) with [historical-v1](https://github.com/jjsr420/EDGEdb/releases/tag/historical-v1) in another empty database. Keep the original ZIP private.
* For a previous kit or an existing database, use the [identifier checks and migration instructions](docs/REDACTION.md). Keep active game-validation receipts separate from the portable export.
* For a file or dependency lookup, build one registered game version with `tools/rebuild.py`. The SQLite reader works directly on that result. [Current checks](CHECKPOINT.md) list the counts to expect.
* For the web explorer, [start the API](docs/FULL_DATABASE.md#open-the-explorer) against the verified database. A single imported catalog also works with the core API. [PostgreSQL setup](pg/README.md) covers the connection, import modes and smoke tests.
* For the earlier runtime study, follow [P8 reproduction](docs/P8_REPRODUCTION.md). The four public fixtures preserve the recorded prediction outcomes. A replay uses the original snapshot and session identifiers. Keep them separate from a new scan.
* For historical classifications, motion, quest or world analysis, read the relevant study before generating anything. A game-only build has no recorded play session, owner decisions, second installation or prior comparison receipts. Some studies require these inputs. An empty study table tells you the study is unloaded.

## How to continue a build

Run commands from the repository root unless a guide explicitly changes directories. A scan writes the inventory before deep inspection. After an interruption, use the same build command with the same folder. Keep the deep ledger and the published database together. A mismatched catalog requires an explicit rescan or a separate checkout. Read `.local/<catalog>.json` to identify the active generation.

The earlier [project status](PROJECT_STATUS.md), [roadmap](ROADMAP.md) and [rules](docs/RULES.md) describe the original investigation. [P5/P6 animation join](docs/P6_ANIM_JOIN.md) records `joinComplete = true` for four closed questions. They cover graph ownership (`P5.1-graph-ownership`), population coverage (`P5.1-animset-population-coverage`), absent stock animations (`P5.1-scene-anims-absent-in-stock`) and indirect scene reachability (`P6-indirect-scene-reachability`). These are historical static results.

## What to preserve

Keep stock archives, DLLs, game caches, saves, database files, passwords and personal observation logs outside Git. The public release contains portable study results. Keep the original working directories, private coordination records and unredacted evidence separate from those downloads. Historical experiment permissions in the guides apply only to those experiments. Restoring the database and replaying the public fixtures require no game launch.
