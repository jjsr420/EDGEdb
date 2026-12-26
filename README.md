# EDGEdb

EDGEdb is an offline, read-only index of the shipped Cyberpunk 2077 files (stock 2.5 and 2.51).
It records every stored file copy, the import links between files, names, TweakDB records, materials, scenes, world sectors, quest resources, and the evidence for keys that files ask for but the build lacks.

Stock results describe files on disk. [The P8 study](docs/P8_REPRODUCTION.md) separately preserves one scoped runtime observation.

[Script order](docs/RUN_ORDER.md) · [Tool versions and game provenance](docs/TOOLCHAIN.md) · [149 study guides](docs/STUDY_INDEX.md) · [Handoff](HANDOFF.md) · [Reference counts](CHECKPOINT.md)

## Recreate the complete database

To explore both game versions and the historical studies, start with the **[GitHub recovery release](https://github.com/jjsr420/EDGEdb/releases/tag/recovery-v1)**. The complete PostgreSQL database has **347 tables and 129,942,874 rows**. You can restore it without the game, REDbridge or a previous EDGEdb installation.

**[Follow the Windows setup guide](docs/FULL_DATABASE.md)** for the PostgreSQL login, empty database, verification and browser launch. The restore uses Python and PostgreSQL 18. The web app and the optional source import use Node.js 24 and npm.

In PowerShell 7, get the matching code and download the prepared backup. The download tool assembles the numbered release files and checks their SHA-256 digests.

```powershell
git clone https://github.com/jjsr420/EDGEdb.git
Set-Location EDGEdb
git checkout recovery-v1
python -B tools/download_database.py --backup
```

After [preparing the destination](docs/FULL_DATABASE.md#prepare-the-destination), run the restore from the repository root in the same terminal.

```powershell
python -B tools/rebuild.py --all --backup .local/recovery/EDGEdb-complete.pgarchive --pg-bin $pg
```

The command verifies the database and writes `.local/recovery/verification.json`. When it reports `"ok": true`, [refresh statistics and open the explorer](docs/FULL_DATABASE.md#open-the-explorer) at <http://127.0.0.1:8787/>.

**Prefer to import from SQLite and JSON?** Choose [route B](docs/FULL_DATABASE.md#choose-a-download) instead. It uses `python -B tools/download_database.py --archive` and imports all 304 inputs. Choose one route per empty database.

[Download checksums](pg/release-assets.json) · [Complete file checksums](pg/publication.json) · [Table inventory](pg/reference-tables.json) · [Check every database row](docs/FULL_DATABASE.md#check-every-row)

**Need the entire December 24 database including the older migration tables?** The [sanitized historical release](https://github.com/jjsr420/EDGEdb/releases/tag/historical-v1) restores all **639 tables, 219,895,532 rows and 503 indexes**. Use the [historical restore instructions](docs/FULL_DATABASE.md#companion-database-dump) and a separate database. Keep the original ZIP private.

**Upgrading an older kit?** Follow [the redaction and migration guide](docs/REDACTION.md) to correct recorded Windows profile paths, export portable file stamps and check an existing database. Use the matching recovery files for this release.

## Build from a game folder

You can rebuild the core database from one supported game installation. Each build needs Windows x64, 64-bit Python 3.12+, a matching stock game including EP1, and the two pinned DLLs from REDbridge 0.24.0. Check [the file versions, hashes and default locations](docs/TOOLCHAIN.md) first. The older `2.5_RedModFix` catalog came from a retained GOG copy. The project includes no game downloader, downgrade tool or game files.

Run from the repository root. Substitute your installation. The wrapper recognizes `stock25` or `stock251` from the executable. Supply `--bridge` with the REDbridge directory or executable if it is outside the default EDGEkit location.

```powershell
$game = 'D:\Games\Cyberpunk 2077'
python -B tools/rebuild.py --game-root $game --check
python -B tools/rebuild.py --game-root $game
python -B -m edgedb catalogs
python -B -m edgedb serve --port 8765
```

The optional `--check` verifies 60 stock inputs, the dictionary and decoder without writing. The build runs `scan` and `deepen`, reconciles references and checks the published SQLite counts. It reads the stock files multiple times. Keep the installation unchanged during the build and allow space for the inventory, ledger, staged database and final snapshot. Open <http://127.0.0.1:8765/> for SQLite.

Repeat the build command after an interruption. A matching active database is revalidated and reused. To move the active pointer to a different input set, use a separate checkout or specify `--rebuild`. The previous snapshot remains on disk. For PostgreSQL, follow [the import steps](#loading-the-database) or add `--postgres` to the build after configuring `pg/` and the database connection. This option replaces the selected catalog's core rows.

## Reproduce the P8 report without a game

```powershell
python -B tools/p8_replay.py --public --check
python -B tools/p8_report.py --public --check
python -B tools/p8_report.py --public
```

The first two commands check the synthetic replay and rollup offline. The third writes `planning/p8-exit.json` and [the P8 report](docs/P8_EXIT.md) from four redacted fixtures. It refuses to overwrite conflicting outputs. One prediction was observed and fourteen remain unobserved. The public JSON retains those results and excludes private machine details. See [how the original report was made](docs/P8_REPRODUCTION.md).

## Repository layout

| Path | What it is |
| --- | --- |
| [`pg/`](pg/) | Web app: read-only Node HTTP API, browser explorer, whole-database graph, table heatmap, built-in docs, PostgreSQL schema, ETL, MCP server, API smoke test |
| [`edgedb/`](edgedb/) | Python package: SQLite catalog storage, local explorer, query commands, offline release contract |
| [`tools/`](tools/) | Generators and check scripts: catalog scans, structure readers, evidence builders, live probes |
| [`tests/`](tests/) | Python unit tests |
| [`clients/`](clients/) | Editor clients: the **EDGEdatabase** extension for EDGEkit with its `.vsix` (`edgedatabase/`), and an older sample (`edgecore-inspector/`) |
| [`ROADMAP.md`](ROADMAP.md) | Milestones and work packages |
| [`ROADMAP.html`](ROADMAP.html) | Reading edition of the roadmap |
| [`REPORT.html`](REPORT.html) | Root-class report, readable offline |
| [`PROJECT_STATUS.md`](PROJECT_STATUS.md) | Earlier phase-by-phase status report (kept for reference) |

## The web app

The web app lives in [`pg/`](pg/). It is a Node.js server with a browser front end and a PostgreSQL database behind it.

It needs only:

- Node.js 24 or newer, and the packages in `pg/package.json` (`npm ci`);
- a PostgreSQL database with the `edb_*` tables loaded;
- the files inside `pg/` itself.

It does **not** need the Python package or any Python script to run. Python is used only in two optional cases:

- **Texture preview** (`/api/preview/:key`, off by default): starts `tools/preview_texture.py`, which imports `edgedb/preview.py`. It also needs the local `.local/` catalogs and a local game install with the REDbridge decoder.
- **Rebuilding the built-in docs** (`pg/docs.html` and the other `pg/docs-*.html` pages): runs `python -B pg/build-docs.py` on the source fragments in `pg/docs-src/`. The built pages are already in `pg/`.

If you restored or imported the complete database, [continue in the same PowerShell session](docs/FULL_DATABASE.md#open-the-explorer) to use its existing connection settings. For a separately configured database, use the following example and substitute your database name and login.

```powershell
cd pg
npm ci
$env:EDGEDB_PGHOST='localhost'; $env:EDGEDB_PGPORT='5432'
$env:EDGEDB_PGUSER='edgedb'; $env:EDGEDB_PGDATABASE='edgedb'
$env:EDGEDB_PGPASSWORD = Read-Host 'PostgreSQL password' -MaskInput
node api.mjs
```

Open <http://127.0.0.1:8787/>. The main pages are:

| Page | Path |
| --- | --- |
| Explorer home | `/` |
| Whole-database graph | `/graph` |
| Table heatmap | `/heatmap` |
| Built-in documentation | `/docs.html` |
| Legacy SQL console | `/console` |

With the API running, check the loaded catalogs and data routes:

```powershell
node test-core.mjs
```

`node test-api.mjs` and `npm test` in `pg/` run the larger smoke suite for a fully populated historical study.

### Loading the database

Create a dedicated PostgreSQL database and role. Use the `EDGEDB_PG*` settings above. From the repository root, run the following for 2.51. Substitute `stock25` for the older build. The first ETL command checks the source without contacting PostgreSQL.

```powershell
npm ci --prefix pg
node pg/etl.mjs --core-only --catalog stock251 --check
node pg/etl.mjs --core-only --catalog stock251
node pg/api.mjs
# Run in a second terminal from the repository root
node pg/test-core.mjs
```

The importer applies both schemas and commits the selected changes in one transaction. Optional `--deep --catalog stock251` loads the matching ledger. `--p8` loads the generated report. A bare `node pg/etl.mjs` expects both catalogs, classifications, P6 and P7 inputs. See [the import matrix](docs/RUN_ORDER.md#7-populate-postgresql-for-the-web-explorer) and [the API guide](pg/README.md).

## Use from EDGEkit

[`clients/edgedatabase/`](clients/edgedatabase/) holds **EDGEdatabase**, an extension for the EDGEkit editor (a build of Code - OSS, the open-source core of VS Code). It adds a sidebar view. You can search the database, open the dossier for a key, and jump to the same key in the web explorer.

The extension is only a client. It stores no data and it does not start the server. It sends three read-only requests to the HTTP API:

| Request | Use |
| --- | --- |
| `GET /health` | Shows if the API is reachable, and how many catalogs it serves |
| `GET /api/search?q=<text>&per=10&deep=1` | Search |
| `GET /api/key/<key>` | Key dossier |

The API address comes from the **EDGEdatabase: Api Url** setting. The default is `http://127.0.0.1:8787`.

Steps for one EDGEkit editor:

1. Start the API (see [The web app](#the-web-app)), or use a copy of the database hosted at another address.
2. Install `clients/edgedatabase/edgedatabase-0.1.1.vsix` into the editor that EDGEkit starts. Use **Extensions** → `...` → **Install from VSIX...**, or the `bin\edgekit.cmd` file of the EDGEkit host:

   ```powershell
   <EDGEkit>\bin\edgekit.cmd --install-extension clients\edgedatabase\edgedatabase-0.1.1.vsix
   ```

3. Open the **EDGEdatabase** icon in the activity bar and type two or more characters.
4. If the API uses another address, set **EDGEdatabase: Api Url** in the settings. New searches use the new address.

The extension source is in `clients/edgedatabase/src/extension.ts`. To rebuild it, run `npm ci` and `npm run build` in `clients/edgedatabase/`. `npm run package` writes a new `.vsix` to `dist/` and downloads `@vscode/vsce` for that step. The `edgedatabase-0.1.1.vsix` file next to the extension README is the build of version 0.1.1. To test the extension logic without the editor, run `node test-ext.cjs` in the same folder after `npm run build`. The test reads the API at `http://127.0.0.1:8787` with the local data loaded.

An EDGEkit tool can also connect in these ways:

- **MCP server** (`pg/mcp.mjs`): ten read-only tools for an AI assistant in the editor (`edgedb_search`, `edgedb_key`, `edgedb_sql`, ...). It needs the API running. Example for Claude Code: `claude mcp add edgedb -- node pg/mcp.mjs`.
- **Python service** (`python -m edgedb serve --port 8765`): serves the local SQLite catalogs over loopback. The older sample in `clients/edgecore-inspector/` calls this service.
- **OpenAPI description** (`pg/openapi.json`): describes the HTTP API for any other client you write.

Every client is read-only. No client changes game files. EDGEkit does not start the API for you.

## The Python package

`edgedb/` is the original Python implementation. It uses the Python standard library only (Python 3.12 or newer) and reads its catalogs from `.local/`.

```powershell
python -m edgedb demo                      # synthetic catalog; needs no game install
python -m edgedb serve --port 8765 --open  # local explorer
```

On Windows, `Open EDGEcore.cmd` runs the same two commands. Some prebuilt readers in `edgedb/*.html` link to dashboards and `planning/` data that are not in this repository.

## Tests

Run these from the repository root. The Python suite and importer fixtures work without a game installation. The Python suite reports skips for tests that require additional local studies. The core API smoke test above requires an imported database.

```powershell
python -B -m unittest discover -s tests
npm ci --prefix pg
node --test pg/test-etl.mjs
npm ci
npm run check:roadmap
```

## Reconstruction limits

The Git checkout contains the code, study guides and a redacted P8 evidence set. The [release downloads](https://github.com/jjsr420/EDGEdb/releases/tag/recovery-v1) provide a portable database backup and the inputs used to build it. The original working directory, private session logs, generated `artifacts/` reports and game binaries stay outside the release. Links to local outputs in older status pages and readers may require those files.

A game folder can reproduce the core graph. Historical classifications depend on saved comparisons, observations and review decisions. The [release input pack](docs/FULL_DATABASE.md) preserves the results used by the importer. Snapshot identifiers can differ across new scans. [The run order](docs/RUN_ORDER.md) separates the catalog build, optional indexes, historical studies and database imports. [The checkpoint](CHECKPOINT.md) lists comparable counts.
