# EDGEdb

EDGEdb is an offline, read-only index of the shipped Cyberpunk 2077 files (stock 2.5 and 2.51).
It records every stored file copy, the import links between files, names, TweakDB records, materials, scenes, world sectors, quest resources, and the evidence for keys that files ask for but the build lacks.

Every count describes files on disk. Nothing here claims runtime behaviour of the game.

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

- Node.js 24 or newer, and the packages in `pg/package.json` (`npm install`);
- a PostgreSQL database with the `edb_*` tables loaded;
- the files inside `pg/` itself.

It does **not** need the Python package or any Python script to run. Python is used only in two optional cases:

- **Texture preview** (`/api/preview/:key`, off by default): starts `tools/preview_texture.py`, which imports `edgedb/preview.py`. It also needs the local `.local/` catalogs and a local game install with the REDbridge decoder.
- **Rebuilding the built-in docs** (`pg/docs.html` and the other `pg/docs-*.html` pages): runs `python -B pg/build-docs.py` on the source fragments in `pg/docs-src/`. The built pages are already in `pg/`.

Start it:

```powershell
cd pg
npm install
$env:EDGEDB_PGHOST='localhost'; $env:EDGEDB_PGPORT='5432'
$env:EDGEDB_PGUSER='edgedb'; $env:EDGEDB_PGDATABASE='edgedb'
$env:EDGEDB_PGPASSWORD='<password>'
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

With the API running, check the data routes, page routes and static assets:

```powershell
node test-api.mjs
```

The script prints one `OK` line per check and ends with `ALL PASS` when every check succeeds (or `N FAILURES` and a non-zero exit code). `npm test` in `pg/` runs the same script.

### Loading the database

`etl.mjs` builds or refreshes the PostgreSQL tables. Its inputs are local data that is not in this repository:

- `.local/` — SQLite catalogs and catalog pointers (`stock25.json`, `stock251.json`, ...);
- `planning/` — evidence JSON files and planning documents.

`etl.mjs` applies `pg/schema.sql` and `pg/schema-extras.sql` itself. Set the five `EDGEDB_PG*` variables from the section above, create the PostgreSQL role and database once, then run:

```powershell
cd pg
node etl.mjs
```

See [`pg/README.md`](pg/README.md) for every route, table, environment variable and ETL flag.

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

The extension source is in `clients/edgedatabase/src/extension.ts`. To rebuild it, run `npm install` and `npm run build` in `clients/edgedatabase/`. `npm run package` writes a new `.vsix` to `dist/` and downloads `@vscode/vsce` for that step. The `edgedatabase-0.1.1.vsix` file next to the extension README is the build of version 0.1.1. To test the extension logic without the editor, run `node test-ext.cjs` in the same folder after `npm run build`. The test reads the API at `http://127.0.0.1:8787` with the local data loaded.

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

- Web API and pages: start `node api.mjs` in `pg/`, then run `node test-api.mjs` in `pg/`.
- Python: `python -m unittest discover -s tests` from the repository root. On a clean clone, 757 tests run: 563 pass, 101 skip, 14 fail and 79 error. 92 of the 93 failures and errors come from files that are not in this repository: the local data (`planning/`, `.local/`, `artifacts/`, `docs/`) or the working notes (`HANDOFF.md`, `CHECKPOINT.md`). The other one is a check in `tests/test_p6_anim_join.py` that looks for old status lines in `README.md`; those lines are now in `PROJECT_STATUS.md`.

## What is not in this repository

The database, the generated reports and the study notes stay on the machine that built them:

| Folder | Size | Content |
| --- | ---: | --- |
| `.local/` | ~37 GB | SQLite catalogs, PostgreSQL data directory, local team state |
| `artifacts/` | ~16 GB | Generated HTML reports, readers and images |
| `planning/` | ~0.7 GB | Evidence JSON and planning documents |
| `docs/` | ~1 MB | 149 study guides for the phases and data questions |

Links in `PROJECT_STATUS.md`, `ROADMAP.md`, `ROADMAP.html`, `REPORT.html` and the generated readers that point to `docs/`, `artifacts/`, `planning/`, or working notes such as `HANDOFF.md` and `CHECKPOINT.md` need files that are not in this repository. Some scripts in `tools/` read the same folders and also need them to run.

No game files are shipped. Catalogs are built locally from your own game installation; see [`PROJECT_STATUS.md`](PROJECT_STATUS.md) for the workflow notes and [`pg/README.md`](pg/README.md) for the database import steps.
