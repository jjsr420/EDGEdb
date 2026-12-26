# Recreating the complete EDGEdb database

The reference database contains **347 tables and 129,942,874 rows**. This is the complete application dataset defined by the preserved SQLite and JSON inputs. The [reference inventory](../pg/reference-tables.json) lists every table, its columns and expected counts. The [release record](../pg/publication.json) identifies the matching files.

There are two ways to put this database on another computer. Each requires one private file alongside the repository. The private files contain research data and historical evidence. Keep them outside Git and share them only with authorized recipients.

| What you have | Command option | What happens |
| --- | --- | --- |
| `EDGEdb-complete.pgarchive` | `--all --backup` | Restore the prepared PostgreSQL database and compare it with the published inventory. |
| `EDGEdb-full-inputs.zip` | `--all --archive` | Verify and unpack the 304 original source files, import all layers into PostgreSQL, then compare the result directly with the sources. |
| Extracted input pack with `manifest.json` | `--all --source` | Run the same import and comparison without extracting the ZIP again. |
| Game files and decoder libraries only | [Build from a game folder](../README.md#build-from-a-game-folder) | Recompute the core graph for one or both versions. Historical observations and classifications require the preserved evidence. |

Neither complete route needs the game, an editor, a live probe, or access to the computer that made the archive. Cloning the public repository alone gives you the code and the reference inventory. It cannot supply the private files.

The prepared backup is approximately **6.85 GB** and the source ZIP is **11.10 GB**. The PostgreSQL database takes approximately **26.76 GB**. These are decimal sizes. Allow additional disk space for PostgreSQL transaction logs, index construction and temporary files. The source route also needs **26.36 GB** for extraction.

For older copies, see [how to remove local identifiers and repack](REDACTION.md). The current kit replaces account paths with a portable profile placeholder and zeros the device and file IDs in 582 exported source stamps. The report includes six identity checks. All six should show zero flagged rows.

## Prepare the destination

The tested environment uses Python 3.14, PostgreSQL 18.3 and Node 24. A restore requires a running PostgreSQL server and a client machine with Python, `psql` and `pg_restore`. For a local Windows installation, install the PostgreSQL 18 server and command line tools together. Node is required for an import from the source pack and for the explorer. Keep the matching checkout and backup together.

Open PowerShell 7 in the repository root. For a fresh local installation, connect as the PostgreSQL administrator. Adjust the executable path and port for your installation.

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

In PowerShell 7, start in the repository root and set these variables for the current terminal. Replace the sample paths and connection settings. Enter the password at the local prompt.

```powershell
$pg = 'C:\Program Files\PostgreSQL\18\bin'
$env:EDGEDB_PGHOST = '127.0.0.1'
$env:EDGEDB_PGPORT = '5432'
$env:EDGEDB_PGUSER = 'edgedb'
$env:EDGEDB_PGDATABASE = 'edgedb_rebuilt'
$env:EDGEDB_PGPASSWORD = Read-Host 'PostgreSQL password' -MaskInput
```

## Route A · Restore the prepared database

Use the private PostgreSQL archive matching this release. The first command is an optional read-only check of the table inventory and backup checksum. The second repeats those checks, restores the backup in a single transaction without owner or permission changes from the source system, then runs the verifier.

```powershell
$backup = 'D:\EDGEdb-backups\EDGEdb-complete.pgarchive'
python -B tools/rebuild.py --all --backup $backup --check
python -B tools/rebuild.py --all --backup $backup --pg-bin $pg
```

The backup contains the application schemas and data. PostgreSQL server settings, login roles, passwords, unrelated databases and local media stay outside it. Configure your own access permissions after a successful restore.

## Route B · Build from the source pack

Use this route to run the importer on another machine, examine the portable study inputs or repeat the comparison against SQLite. The source ZIP contains 26,354,988,323 bytes before compression. Allow that much workspace for extraction in addition to space for the archive, PostgreSQL data, indexes, temporary files and transaction log. `--scratch` selects an existing directory on a drive with enough free space. When omitted, the system temporary directory is used.

```powershell
npm ci --prefix pg
$pack = 'D:\EDGEdb-backups\EDGEdb-full-inputs.zip'
python -B tools/rebuild.py --all --archive $pack --scratch 'D:\Work' --pg-bin $pg
```

The loader checks the complete file list against the release fingerprint, checks every file digest, follows both catalog pointers and verifies both deep ledgers. It checks every input before opening a write transaction. The importer loads the tables, builds secondary indexes and commits. The verifier then compares the published data in a read-only transaction. Only the temporary extraction is removed.

To keep the extracted sources for repeated use, run the following instead.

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
| Planning JSON files | 222 | Original documents, classifications, P5 motion, P6 joins and P8 observations |

The public schema has 32 application tables. It includes one manifest row per structure table. Row totals include overlapping representations such as an import in the graph and its position in a ledger. They count physical database rows.

One retained impact study has a `.stage.sqlite` suffix. Its original SHA-256 identifies it as the completed extract. The loader excludes other stages, duplicate extracts and the misplaced empty stock catalog. Historical notes mention an earlier 343-table publication. The preserved source inventory now contains 347. The discarded migration copies named `edb_stock*` and `edb_struct_*` outside the explorer's canonical table list are not part of this release. `edb_struct_import` is the canonical manifest and is included.

## Check the result

The default report is `.local/recovery/verification.json`. Set `--output` to choose another JSON file. To verify a previously built database from the public inventory, run this from the same shell.

```powershell
python -B tools/verify_complete_database.py --reference pg/reference-tables.json --pg-bin $pg --output .local/recovery/verification.json
```

A passing result requires matching schemas, table and column definitions, row counts, catalog splits, source identities, structure manifest entries and selected detailed data. The verifier compares projections for the classifications, document metadata, motion and animation joins, catalog metadata and P8 rows. It checks the large SQLite tables by schema and exact row counts. The input files themselves have full SHA-256 checksums. This is a logical database comparison. PostgreSQL storage pages, object IDs and load timestamps can differ.

A preflight failure leaves PostgreSQL unchanged. An import error rolls back the transaction. A verification failure **after commit** leaves the target in place for inspection. Check the report, fix the source or configuration, and use a fresh destination for another import. Do not promote a failed verification.

## Open the explorer

On a newly populated, dedicated database, refresh PostgreSQL planner statistics before opening the explorer. Without statistics, the table listing may scan hundreds of tables on its first request. This command prompts for the destination login password. It updates database statistics and leaves the imported rows alone.

```powershell
& "$pg\psql.exe" -X -h $env:EDGEDB_PGHOST -p $env:EDGEDB_PGPORT -U $env:EDGEDB_PGUSER -d $env:EDGEDB_PGDATABASE -c 'ANALYZE'
```

The ordinary database owner can see warnings about skipping shared PostgreSQL catalogs such as `pg_authid`. Those are expected. Check any warning that names an EDGEdb or study table.

With the same connection variables, start the explorer. Install dependencies once if you restored from the backup.

```powershell
npm ci --prefix pg
node pg/api.mjs
```

Open <http://127.0.0.1:8787/>. From another terminal in the repository root, run `node pg/test-core.mjs` and `node pg/test-api.mjs`. Texture previews remain optional and require the local game and runtime. Remove the password from the shell environment when finished with `Remove-Item Env:EDGEDB_PGPASSWORD`.

## Preserving the source

Keep both private files with the corresponding Git commit. [The packer](../tools/pack_database.py) selects the ETL inputs from a complete, idle study directory. It excludes game archives, binaries, saves, the PostgreSQL cluster, logs, team records and generated HTML. Planning documents may contain private study details.

```powershell
python -B tools/sanitize_publication.py --planning 'D:\Research\EDGEdb\planning'
python -B tools/pack_database.py create --source 'D:\Research\EDGEdb' --output 'D:\Backups\EDGEdb-full-inputs.zip'
```

If the preview lists a change, review it and follow [the repair steps](REDACTION.md#1-preview-and-correct-the-recorded-path) before packing. Always use the portable inputs for the full release. Device and file IDs in an active game catalog are needed for local validation.

The file-list fingerprint identifies a particular publication. A different study, even one with matching totals, needs its own reviewed inventory. Repacking identical input bytes preserves the file-list fingerprint even if ZIP metadata changes. The lower-level import options are documented in [the PostgreSQL guide](../pg/README.md).
