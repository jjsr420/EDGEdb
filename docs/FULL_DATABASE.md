# Recreating the complete EDGEdb database

Use the [**recovery-v1 GitHub release**](https://github.com/jjsr420/EDGEdb/releases/tag/recovery-v1) to recreate **347 tables and 129,942,874 rows** covering both stock builds and the historical studies. The quickest route restores a PostgreSQL backup. The other route imports the 304 SQLite and JSON inputs that produced the database. **Choose one download** and use an empty database.

These instructions use Windows, PowerShell 7, Git, Python 3.14 and PostgreSQL 18.3. Install the PostgreSQL server and command line tools, including `psql` and `pg_restore`. You can also connect to an existing server with those client tools. Install Node.js 24 with npm for the web explorer or source import. The backup restore and verification work without Node. Neither route requires the game, REDbridge, an editor or a live probe.

## Get the matching code

In PowerShell 7, start in the parent directory where you want to create `EDGEdb`. If you followed the README and already downloaded the backup, skip to [Prepare the destination](#prepare-the-destination).

```powershell
git clone https://github.com/jjsr420/EDGEdb.git
Set-Location EDGEdb
git checkout recovery-v1
```

Stay in the repository root for the rest of the guide. Git includes the tools, [checksums for the numbered parts](../pg/release-assets.json), [complete file checksums](../pg/publication.json) and [table inventory](../pg/reference-tables.json). The large database files are attached separately to the release.

## Companion database dump

The original database dump ZIP is part of the EDGEdb collection. It contains `edgedb_18.3.dump`, a PostgreSQL custom-format backup made on December 24, 2026, plus the archive listing, dump log, plan and installation guide. It has **639 tables and 503 indexes**. It contains personal details and should stay private.

The historical database and the explorer edition share 343 table names. The historical database also has 296 older migration tables. The current database adds four tables under `s_nodes` and corrects study field types and projections. The editions overlap. Keep them in separate databases. Both explorer recovery routes work independently of the original ZIP.

## Choose a download

| Route | Parts | Download | Assembled file in `.local/recovery/` |
| --- | ---: | ---: | --- |
| [A. Restore the prepared database](#restore-the-prepared-database) | 26 | About 6.85 GB | `EDGEdb-complete.pgarchive` |
| [B. Build from the source pack](#build-from-the-source-pack) | 42 | About 11.10 GB | `EDGEdb-full-inputs.zip` |

PostgreSQL stores about **26.76 GB** of data and indexes. Leave additional space for transaction logs, index construction and temporary files. Route B also needs **26.36 GB** for extraction. If you keep the downloaded parts, allow room for both those parts and the assembled file. Sizes use decimal GB.

For **route A**, run this command.

```powershell
python -B tools/download_database.py --backup
```

For **route B**, run this command instead.

```powershell
python -B tools/download_database.py --archive
```

The downloader checks the SHA-256 digest of each part and the assembled file. **If interrupted, repeat the same command.** It rechecks completed parts before reusing them. An existing matching file is reused. If a different file has that name, choose a new destination.

To place the assembled file on another drive, append `--destination 'D:\EDGEdb-downloads'` and use that folder in place of `.local/recovery` for the backup or ZIP path below. Continue to [Prepare the destination](#prepare-the-destination) after the download completes.

### If you downloaded the parts manually

Under **Assets** on the [release page](https://github.com/jjsr420/EDGEdb/releases/tag/recovery-v1), save every numbered part for your chosen route in one folder. Keep the original names and leading zeros. Each part is 256 MiB except the last part of each file. GitHub's automatic **Source code** downloads contain the checkout only.

* For the backup, get `EDGEdb-complete.pgarchive.001` through `EDGEdb-complete.pgarchive.026`.
* For the source pack, get `EDGEdb-full-inputs.zip.001` through `EDGEdb-full-inputs.zip.042`.

Run the following for the backup, or change `--backup` to `--archive` for the source pack. This uses your local parts and writes the assembled file to `.local/recovery` by default.

```powershell
python -B tools/download_database.py --backup --from-parts 'D:\EDGEdb-parts'
```

If verification fails, check the reported filename against [the part list](../pg/release-assets.json) and download the affected part again from the same release. Keep the expected hashes unchanged. The rebuild commands below take the assembled file.

## Prepare the destination

For a fresh local installation, connect as the PostgreSQL administrator. Adjust the executable path and port for your installation. If you already have an empty database owned by your login, skip to [Set the connection](#set-the-connection).

```powershell
$pg = 'C:\Program Files\PostgreSQL\18\bin'
& "$pg\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d postgres
```

At the `psql` prompt, create a login and use `\password` to set its password without putting the password in a command. Skip these two lines if you already have the intended login.

```sql
CREATE ROLE edgedb LOGIN;
\password edgedb
```

Create an empty database owned by this login. Exit `psql` with `\q`.

```sql
CREATE DATABASE edgedb_rebuilt OWNER edgedb ENCODING 'UTF8' TEMPLATE template0;
\q
```

Use a dedicated database. The loader needs to create tables, indexes and schemas. The complete rebuild refuses a destination that already contains EDGEdb or study tables. It performs no cleanup of an existing publication. Use a new database for another build.

### Set the connection

Back in PowerShell 7, set the connection for this terminal. Enter the password for the destination login at the prompt. Keep the same terminal open for the rebuild, verification and web app.

```powershell
$pg = 'C:\Program Files\PostgreSQL\18\bin'
$env:EDGEDB_PGHOST = '127.0.0.1'
$env:EDGEDB_PGPORT = '5432'
$env:EDGEDB_PGUSER = 'edgedb'
$env:EDGEDB_PGDATABASE = 'edgedb_rebuilt'
$env:EDGEDB_PGPASSWORD = Read-Host 'PostgreSQL password' -MaskInput
```

## Restore the prepared database

For **route A**, use the assembled backup. The wrapper checks the table inventory and backup checksum, restores the backup in one transaction without importing ownership or permission settings, then runs the verifier.

```powershell
$backup = '.local/recovery/EDGEdb-complete.pgarchive'
python -B tools/rebuild.py --all --backup $backup --pg-bin $pg
```

Continue to [Check the result](#check-the-result). The backup contains the application schemas and data. PostgreSQL server settings, login roles, passwords, unrelated databases and local media stay outside it. For an optional offline preflight before restoring, use `python -B tools/rebuild.py --all --backup $backup --check`.

## Build from the source pack

For **route B**, use the assembled ZIP. This route runs the importer and compares the result directly with SQLite and JSON. The default extraction location is the system temporary directory. To change drives, append `--scratch 'D:\Work'` to the rebuild command and make sure that folder already exists.

```powershell
npm ci --prefix pg
$pack = '.local/recovery/EDGEdb-full-inputs.zip'
python -B tools/rebuild.py --all --archive $pack --pg-bin $pg
```

The loader checks the complete file list against the release fingerprint, checks every file digest, follows both catalog pointers and verifies both deep ledgers. It checks every input before opening a write transaction. The importer loads the tables, builds secondary indexes and commits. The verifier then compares the published data in a read-only transaction. Only the temporary extraction is removed.

To keep the extracted sources for repeated use, replace the rebuild command above with the two commands below after defining `$source`. Use a folder separate from an active study. If you have already extracted the pack, set `$source` to the directory containing `manifest.json`, `.local` and `planning` and run just the last command.

```powershell
$source = 'D:\Work\EDGEdb-full-inputs'
python -B tools/pack_database.py extract --archive $pack --destination $source
python -B tools/rebuild.py --all --source $source --pg-bin $pg
```

The extraction destination must be new or empty. Add `--check` to either full rebuild command to verify inputs without connecting to PostgreSQL. Checking and importing are separate full reads when run consecutively.

## What gets loaded

| Input | Count | Purpose |
| --- | ---: | --- |
| Catalog pointers | 2 | Select the original published snapshots |
| Deepened SQLite catalogs | 2 | Metadata, file copies, inspections, names, sources and edges |
| Inspection ledgers | 2 | Deep results, import positions, flags, owners, digests and archive progress |
| P6 databases | 2 | Quest and scene resources, nodes, sockets, facts and callers |
| P7 database | 1 | World sectors, blocks, descriptors, variants and node classes |
| Structure databases | 73 | 315 tables totaling 102,088,837 rows |
| Planning JSON files | 222 | Portable study documents, classifications, P5 motion, P6 joins and P8 observations |

The public schema has 32 application tables. It includes one manifest row per structure table. Row totals include overlapping representations such as an import in the graph and its position in a ledger. They count physical database rows.

One retained impact study has a `.stage.sqlite` suffix. Its original SHA-256 identifies it as the completed extract. The loader excludes other stages, duplicate extracts and the misplaced empty stock catalog. Historical notes mention an earlier 343-table publication. The preserved source inventory now contains 347. The discarded migration copies named `edb_stock*` and `edb_struct_*` outside the explorer's canonical table list are not part of this release. `edb_struct_import` is the canonical manifest and is included.

## Check the result

Both routes run verification automatically. Stop if the command reports an error. After a successful run, inspect the default report in PowerShell. Use `--output` on the rebuild command to choose another JSON file.

```powershell
$report = Get-Content .local/recovery/verification.json -Raw | ConvertFrom-Json
$report.ok
$report.actual
$report.identityChecks
```

Expect `True`, **347 tables**, **129,942,874 rows**, **73 structure schemas**, **315 structure tables** and **222 documents**. Every `flagged` count should be zero. Continue to [Open the explorer](#open-the-explorer).

To recheck an existing database against the published inventory, run this command with the same connection settings.

```powershell
python -B tools/verify_complete_database.py --reference pg/reference-tables.json --pg-bin $pg --output .local/recovery/verification.json
```

A passing result requires matching schemas, table and column definitions, row counts, catalog splits, source identities, structure manifest entries and selected detailed data. The verifier compares projections for the classifications, document metadata, motion and animation joins, catalog metadata and P8 rows. It checks the large SQLite tables by schema and exact row counts. The input files themselves have full SHA-256 checksums. This is a logical database comparison. PostgreSQL storage pages, object IDs and load timestamps can differ.

### Check every row

For the strongest comparison, keep the same connection settings and run this additional read-only check on PostgreSQL 18. It reads all 129,942,874 rows and can use several minutes of CPU and temporary disk space.

```powershell
python -B tools/verify_complete_database.py --reference pg/reference-tables.json --all-rows --pg-bin $pg --output .local/recovery/all-rows.json
$full = Get-Content .local/recovery/all-rows.json -Raw | ConvertFrom-Json
$full.ok
($full.tables | Where-Object { $_.rowChecksumMatches }).Count
```

Expect `True` and `347`. This compares the [published table checksums](../pg/row-checksums.json) with SHA-256 fingerprints of PostgreSQL's binary row values. The check includes repeated rows and distinguishes nulls from empty strings. It sorts row hashes in 256 groups so physical row order can vary. Only `edb_catalogs.imported_at`, `edb_documents.loaded_at` and `edb_struct_import.completed_at` are excluded because each import sets these timestamps. Use the tested PostgreSQL version and UTF-8 encoding when investigating a mismatch. The report names any tables with differing content.

A preflight failure leaves PostgreSQL unchanged. An import error rolls back the transaction. A verification failure **after commit** leaves the target in place for inspection. Check the report, fix the source or configuration, and use a fresh destination for another import. Do not promote a failed verification.

## Open the explorer

On a newly populated, dedicated database, refresh PostgreSQL planner statistics before opening the explorer. Without statistics, the table listing may scan hundreds of tables on its first request. This command prompts for the destination login password. It updates database statistics and leaves the imported rows alone.

```powershell
& "$pg\psql.exe" -X -h $env:EDGEDB_PGHOST -p $env:EDGEDB_PGPORT -U $env:EDGEDB_PGUSER -d $env:EDGEDB_PGDATABASE -c 'ANALYZE'
```

The ordinary database owner can see warnings about skipping shared PostgreSQL catalogs such as `pg_authid`. Those are expected. Check any warning that names an EDGEdb or study table.

With the same connection variables, install the dependencies and start the explorer. Skip the first line if you already ran it for the source import.

```powershell
npm ci --prefix pg
node pg/api.mjs
```

Open **<http://127.0.0.1:8787/>**. Keep the server running. In a second terminal in the repository root, check the catalog and the web API.

```powershell
node pg/test-core.mjs
node pg/test-api.mjs
```

For an optional browser test, install the repository's separate test dependencies and use an existing Google Chrome installation. Run this in the second terminal with the API still running. The test uses a temporary browser profile, searches for `q305`, opens a file, checks all 15 P8 labels through the table preview and expands a structure schema.

```powershell
npm ci
node tools/check-recovery.cjs
```

Texture previews remain optional and require the local game and runtime. When finished, stop the server with Ctrl+C and clear the password in the first terminal with `Remove-Item Env:EDGEDB_PGPASSWORD`.

## Preserving the source

Keep the assembled file with its matching tagged checkout and verification report. The public ZIP contains the portable inputs needed to reproduce the application tables. It omits raw owner quotations, save inventory fingerprints and local save details while preserving the recorded study outcomes. It also replaces personal Windows paths with a placeholder and zeros the device and file IDs in 582 exported source stamps.

**Keep the original research workspace private.** The public ZIP is separate from the owner's original records, unredacted P8 inputs and game-validation receipts. Use the [offline P8 reproduction](P8_REPRODUCTION.md) to check the recorded result. For a new stock scan, follow [Build from a game folder](../README.md#build-from-a-game-folder).

The following commands are for maintainers preparing an export from a separate, idle study copy. [The packer](../tools/pack_database.py) selects importer inputs and excludes game archives, binaries, saves, the PostgreSQL cluster, logs, team records and generated HTML. Planning documents can still contain personal details. Review the [redaction guide](REDACTION.md) before exporting.

```powershell
python -B tools/sanitize_publication.py --planning 'D:\Research\EDGEdb\planning' --public
```

If the preview lists a change, review it and follow [the repair steps](REDACTION.md#1-preview-and-correct-the-recorded-path) before packing. Always use the portable inputs for the full release. Device and file IDs in an active game catalog are needed for local validation.

```powershell
python -B tools/pack_database.py create --source 'D:\Research\EDGEdb' --output 'D:\Backups\EDGEdb-full-inputs.zip'
```

The file-list fingerprint identifies a particular publication. A different study, even one with matching totals, needs its own reviewed inventory. Repacking identical input bytes preserves the file-list fingerprint even if ZIP metadata changes. The lower-level import options are documented in [the PostgreSQL guide](../pg/README.md).
