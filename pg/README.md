# EDGEdb PostgreSQL + JavaScript API

The read-only HTTP API can serve a single stock catalog or both builds.
Classifications, decoded scenes and quests, world data, and study results
are additional imports.

> For both stock builds and all historical tables, use the
> [recovery-v1 downloads](https://github.com/jjsr420/EDGEdb/releases/tag/recovery-v1)
> and the [Windows setup guide](../docs/FULL_DATABASE.md). The Git checkout contains
> code and checksums. The database files are GitHub release assets.
> The [historical recovery guide](../docs/FULL_DATABASE.md#companion-database-dump)
> covers the separate 639-table snapshot, including the legacy migration tables.
>
> Read [UI_HANDOFF.md](UI_HANDOFF.md) before changing the explorer, the static serving in
> `api.mjs`, or `test-api.mjs`.

## Layout

| File | Role |
|---|---|
| `schema.sql` | 22 tables, all prefixed `edb_`, with indexes |
| `etl.mjs`, `etl-extras.mjs` | Check selected SQLite and JSON inputs, then load them into PostgreSQL |
| `test-etl.mjs`, `test-core.mjs` | Isolated importer tests and a live API check for either stock build |
| `api.mjs` | read-only HTTP API + static host for the explorer and console on `127.0.0.1:8787`; opt-in local texture preview routes |
| `test-api.mjs` | smoke test (API data routes + explorer/console HTML routes/assets + `/api/key`, UI generic-table and preview checks) against a running API |
| `explorer.html`, `app.css`, `site.css`, `explorer-*.js`, `docs*.html`, `docs.css`, `build-docs.py`, `docs-src/` | on-demand EDB Explorer front end (one HTML shell + static assets) and the 7-page documentation set (built from `docs-src/`; see below) |
| `mcp.mjs`, `llms.txt`, `openapi.json` | stdio MCP server over the HTTP API, plain-text agent guide, OpenAPI spec |
| `console.html` | legacy query console (served at `/console` and `/ui`) |
| `UI_HANDOFF.md` | change log and notes for the explorer, graph, docs and API work |

Use Node 24+ with built-in `node:sqlite`. Run `npm ci` in this folder for the locked dependencies.

## Load the complete publication

Use the `recovery-v1` checkout and [prepare a new PostgreSQL target](../docs/FULL_DATABASE.md#prepare-the-destination).
Run these commands from the **repository root** with the guide's `$pg` and
`EDGEDB_PG*` settings. Restoring the backup needs only Python and PostgreSQL.

```powershell
python -B tools/download_database.py --backup
python -B tools/rebuild.py --all --backup .local/recovery/EDGEdb-complete.pgarchive --pg-bin $pg
```

When the [verification report](../docs/FULL_DATABASE.md#check-the-result) passes,
[refresh statistics and start the explorer](../docs/FULL_DATABASE.md#open-the-explorer).
The explorer uses Node.js 24 and the locked packages in this folder.

To import all 304 SQLite and JSON inputs instead, choose [route B](../docs/FULL_DATABASE.md#choose-a-download).
Use `--archive` on the downloader and `--all --archive .local/recovery/EDGEdb-full-inputs.zip`
on the rebuild command. With an extracted pack, use `--all --source <unpacked-directory>`.
Each route needs a new target with no `public.edb_*` or `s_*` study tables.

The underlying `node etl.mjs --all` command in `pg/` reads both catalogs and
ledgers, the P6 and P7 databases, classifications, planning documents, typed
tables and structures in one transaction. `--check` can be combined with `--all`.
Use the Python wrapper for the release checksum checks and post-import comparison.
The Node loader builds secondary indexes after the bulk writes.

For an older database, [audit and repair local identifiers](../docs/REDACTION.md).
The full verifier checks the imported documents, classification evidence and
four destination tables with file stamps.

## Load one stock catalog

First run the Python scan and deepen steps in the [repository guide](../README.md).
Run the following commands **in `pg/`**. Substitute `stock25` for `stock251` if you have
only the older build. Omit `--catalog stock251` to load both.

```powershell
node etl.mjs --core-only --catalog stock251 --check
```

This checks the selected pointer, published SQLite metadata, table projections and
row counts without connecting to PostgreSQL. The ETL reads `.local/` and `planning/`
under the repository root by default. Set `EDGEDB_DATA_ROOT` to their common parent to
read another local workspace. A scan alone lacks the inspections required by the loader.

Create the database and role once. Use a separate database for an independent rebuild.
The loader creates tables and indexes and replaces the selected rows. Supply the
database credentials in the environment.

```powershell
$env:EDGEDB_PGHOST='localhost'; $env:EDGEDB_PGPORT='5432'
$env:EDGEDB_PGUSER='edgedb'; $env:EDGEDB_PGDATABASE='edgedb'
$env:EDGEDB_PGPASSWORD = Read-Host 'PostgreSQL password' -MaskInput
node etl.mjs --core-only --catalog stock251
node api.mjs
```

Run `node test-core.mjs` in another terminal with the same `EDGEDB_API_PORT` (default
8787). The test uses keys discovered from every imported catalog. It verifies health,
catalogs, counts, inspections, providers, edges, key details and search. The API
defaults to stock251 when available at startup, or stock25 if that is the sole build.
Search sections that need unloaded structure tables return `unavailable: true` and
empty rows. Run `node --test test-etl.mjs` for fixture tests without a game or database
server. The larger `node test-api.mjs` suite assumes the original studies are loaded.

## Load additional data

Every import validates the selected inputs before connecting and runs in a single
transaction. A failure rolls back the request. Append `--check` to validate local
inputs alone. The check cannot verify PostgreSQL privileges or type conversions.

| Command in `pg/` | Inputs and scope |
|---|---|
| `node etl.mjs` | Both published catalogs, `planning/classifications.json`, `.local/p6/{scenes,quests}.sqlite` and `.local/p7/world.sqlite` |
| `node etl.mjs --skip-catalogs --skip-p6 --skip-p7` | Refresh the classification file only. `--skip-classifications` omits that layer in other regular imports. |
| `node etl.mjs --deep --catalog stock251` | Import only the selected inspection ledger. The loader matches the file in `.local/deep/` against the SHA-256 recorded in the active catalog. Omit the catalog flag for both builds. |
| `node etl.mjs --p8` | Replace just the prediction table from `planning/p8-exit.json`. |
| `node etl.mjs --typed` | Load `p5-motion-index.json`, `p6-anim-join.json` and `p8-exit.json` from `planning/` together. |
| `node etl.mjs --docs` | Replace the document store with all top-level `planning/*.json` documents. |
| `node etl.mjs --structures` | Import the SQLite study tables from `.local/structures/`. Previously recorded tables are skipped individually. Use a new database for changed study contents. |

The extras flags `--deep`, `--docs`, `--typed`, `--p8` and `--structures` can be
combined. They always run separately from the regular or core import. For example,
when all local evidence is available, run `node etl.mjs` and then
`node etl.mjs --docs --typed --deep --structures`. A core refresh preserves
previously imported studies. Keep related studies and catalog snapshots together.

`--structures` excludes unfinished `*.stage.sqlite` files except the one
retained impact extract, whose exact name and SHA-256 are pinned. It also skips stock
snapshot filenames that belong directly under `.local/`. Other empty or invalid
study files stop the import. The loader acquires a transaction lock to serialize
concurrent imports into the same database. Large tables report progress every
500,000 rows.

Restart `api.mjs` after updating it: an older process does not serve the explorer static
routes. Open `http://127.0.0.1:8787/` (or `/explore`) for the EDB Explorer, or
`http://127.0.0.1:8787/console` (also `/ui`) for the legacy console.

`api.mjs` uses a `pg` connection pool; set `EDGEDB_PG_POOL` to change its size (default 6).
`/api/sql` checks out its own connection for its read-only transaction.

### Optional local texture preview

The `.xbm` texture preview is off by default and stays local-only. It needs a matching stock
game install (read-only) and the pinned REDbridge 0.24.0 / WolvenKit 10.0.0 runtime:

```powershell
$env:EDGEDB_PREVIEW='1'
$env:EDGEDB_GAME_ROOT='D:\Games\Cyberpunk 2077'
# Optional overrides: $env:EDGEDB_PYTHON='python.exe'; $env:EDGEDB_REDBRIDGE='<bridge folder or REDbridge.exe>'
# Optional timeout:      $env:EDGEDB_PREVIEW_TIMEOUT_MS='90000'
node api.mjs
```

The Node route spawns `python.exe -B tools/preview_texture.py` (`edgedb/preview.py`). The
helper reads one stored stock copy from the pinned SQLite catalog, checks the catalog pointer
and game build, the archive header/index hashes, segment sizes and archive SHA-1, checks the
pinned decoder files, and asks REDbridge to decode one temporary `.xbm` to a temporary PNG in
the OS temp folder. Temporary files are removed after the response; nothing is cached or
written to the game folder or repo assets. Limits: 64 MiB raw, 64 MiB stored, 32 MiB PNG and
16384 pixels per side. This slice supports only `.xbm` names with a stored copy.

## Web explorer (on demand)

The front door at `/` and `/explore` is the EDB Explorer. One HTML shell (`explorer.html`)
plus static CSS/JS/font assets renders every view in the browser from the GET API below,
using hash routes: `#/` overview, `#/search?q=`, `#/file/:key?catalog=stock251|stock25`,
`#/scenes`, `#/scene/:key`, `#/world?category=&path=`, `#/sector/:key`, `#/quests`,
`#/quest/:key`, `#/records?q=`, `#/record/:id`, `#/library`,
`#/table/:schema/:table?q=&page=&order=&dir=&eq_/like_=`. The retired gap register and
classification-detail links redirect to the live explanations table view: `#/gaps` opens
`public.edb_classifications`, and `#/gap/:key` / `#/classification/:key` open the same table
filtered with `eq_key=<key>`. Classifications (search section `classifications`) are reached
from search hits and file dossiers, or through `edb_classifications` in the data library.
No per-entity HTML files are generated; nothing is written to disk by the UI. Static assets
are allowlisted in `api.mjs` (`/app.css`, `/site.css`, `/docs.css`, `/assets/brand/icon.png`,
`/docs.html`, `/docs-explorer.html`, `/docs-keys.html`, `/docs-data.html`, `/docs-api.html`,
`/docs-recipes.html`, `/docs-ai.html`, `/explorer-core.js`, `/explorer-home.js`,
`/explorer-file.js`, `/explorer-places.js`, `/explorer-quests.js`, `/explorer-records.js`,
`/explorer-library.js`, `/graph`, `/graph.js`, `/heatmap`, `/heatmap.js`), plus
`/llms.txt` and `/openapi.json`. The **Graph** page (`/graph?tab=&cat=&verb=&view=&family=&area=&key=&table=`) shows the whole database as a map: 13 file-type families (level 0), one family's top 240 files by folder area (level 1), one file's loads and loaders (level 2), plus a **Data** tab for the 32 core and 6 lookup tables and their joins. `/heatmap` is a treemap of every table. The 7 documentation pages are
static files built by `python -B pg/build-docs.py` from the fragments in `pg/docs-src/`; edit the
fragments and rebuild, not the generated `docs-*.html`. Their nav links point to `/#/...` so they
work from `/docs*.html`, and their search box jumps to `/#/search?q=`. `POST /api/sql` runs
read-only; `/api/key` keeps its response shape (see `UI_HANDOFF.md`). The legacy console remains
at `/console` and `/ui`.

## Tables (`edb_` prefix)

- Catalog data per `catalog` column (`stock25` / `stock251`): `edb_catalogs`, `edb_names`,
  `edb_edges` (import graph, ~10.09M rows), `edb_providers`, `edb_inspections`,
  `edb_sources`, `edb_meta`.
- `edb_classifications` — one row per key (27,554): `review`, `kind`, `explanation`,
  full row as `evidence` JSONB. Review values: `explained` / `priority` / `mixed` /
  `unexplained` (`open` = priority + mixed + unexplained, computed). Since the owner close
  of 2026-12-23 all rows are `explained` (open = 0); the 9,648 owner-closed rows keep their
  earlier flags and gain the `closed` flag, the `owner-close-2026-12-23` study and a short
  closing disposition in `explanation` (see `UI_HANDOFF.md`).
- P6: `edb_scenes`, `edb_scene_callers`, `edb_quest_resources`, `edb_quest_nodes`,
  `edb_quest_connections`, `edb_quest_sockets`, `edb_quest_facts`.
- P7: `edb_worlds`, `edb_world_blocks`, `edb_world_sectors`,
  `edb_world_sector_descriptors`, `edb_world_sector_variants`,
  `edb_world_inplace_contents`, `edb_world_sector_node_classes`.

## API routes (GET; JSON except preview PNG)

- `GET /health` — liveness + catalog count
- `GET /api/catalogs` · `GET /api/stats` — what is loaded, row counts
- `GET /api/names?catalog=&key=&like=&limit=&offset=` — `like=` uses the shared word match
  below: every word must appear in the name, in any order; `%` and `_` are literal
- `GET /api/edges?catalog=&src=|dst=&limit=&offset=` (at least one of src/dst required)
- `GET /api/providers?catalog=&key=` · `GET /api/inspections?catalog=&key=&status=`
- `GET /api/sources?catalog=`
- `GET /api/classifications?catalog=&review=&kind=&data_type=&q=&limit=&offset=` — `q=` matches
  words across the gap key, evidence path, explanation and evidence JSON text, phrase first;
  each list row carries a `closed` boolean from the owner-close `closed` flag
- `GET /api/classifications/:key?catalog=` (404 when absent)
- `GET /api/scenes?k=&path=` · `GET /api/scenes/key/:k` (with quest callers) — `path=` matches
  words in the scene path
- `GET /api/quests/resources?k=` · `GET /api/quests/target/:key`
- `GET /api/world/sectors?k=` · `GET /api/world/sector/:k` (with descriptors + variant sample)
- `GET /api/tables` — the 32 canonical `edb_*` tables from `schema.sql` / `schema-extras.sql`
  (group `core`) plus the imported `s_*` structure tables (group `structures`), with row counts.
  Structure counts come directly from `edb_struct_import`, including zero-row studies.
  Other counts use planner estimates with an exact count when the estimate is absent or zero.
  Other objects in `public` (migration or side tables) are skipped, and tables without SELECT
  privilege for the API role are left out.
- `GET /api/table/:schema/:table?...` — generic paged/filterable/sortable access to any table
  ('public' for edb_* tables or any s_* schema); same filter operators as the structures route.
  Responses carry a `resolved` map: raw numeric record ids are auto-resolved to human-readable
  names via s_p4_dictionary.label (3.68M TweakDB labels, 99.97% coverage), the equipment
  definition table, and edb_names — so structure pages read as
  `Items.Solo_01_Set_Jacket · 103079403264`, not bare ids. `like_col=` values use the shared word
  match: spaces, underscores, hyphens and camelCase split words, every word must appear in that
  column, repeated `like_col=` values are ANDed, and `%` / `_` are literal. `q=term` (at least
  2 characters) searches every text and JSON column of the table with the same word rules; the
  response lists those columns as `textColumns` and returns 400 if the table has none. `q=`
  lowers the text columns once per row and returns the filtered total in the same scan, so a
  1–4 word `q` on `edb_documents` takes about 7 s (it scans ~500 MB of JSON text, the full
  `planning/*.json` document store); most structure tables answer in under a second. The explorer's records, quests and world filters
  send the raw filter value once as `like_name=` / `like_path=`; the server splits it.
- `GET /api/graph/map?catalog=` — whole-database file-type map: 13 families with file counts and
  the real link totals between families (links, loads, embeds, container, other). Cached in the
  API process for 15 minutes with stale-while-revalidate; the first build takes ~15 s on
  stock251 and is warmed at API start.
- `GET /api/graph/class/:family?catalog=&area=` — one family: top 240 files by total links,
  folder-area counts, links among those files (up to 800), the self-link total and the in/out
  family links taken from the map. Optional `area=` filters to one folder area. Unknown family
  returns 404.
- `GET /api/graph/file/:key?catalog=` — one key: names, archive copies, stored size, inspection
  kind, explanation row, and the top 12 files it loads and that load it with link-type counts
  and totals. Unknown key returns 404.
- `GET /api/graph/:key?depth=1..3&maxNodes=&maxEdges=` — BFS neighbourhood of a key over the
  import edges, with node names and file-extension classes (used by the explorer dossier)
- `GET /api/heatmap` — every PostgreSQL table with planner row estimate and on-disk size,
  grouped by schema (feeds the `/heatmap` page)
- `GET /api/path?from=&to=&hops=1..4` — up to 5 shortest import-edge paths between two keys,
  forward and reverse
- `GET /api/search?q=&per=&deep=1` — one query across these indexed text sections, returned as
  `sections`: `names` (file names), `records` (TweakDB record names from all cached editions
  plus repaired and synthesized names, one row per id), `labels` (`s_p4_dictionary.label`),
  `scripts` (symbol names and literals), `materials` (material, look and part names),
  `classifications` (gap key, path, explanation, evidence text), `scenes`, `world_sectors`
  (path and variant names; `hit` names the matched variant), `quest_resources` (path plus fact
  and socket names; `hit` names the matched fact or socket) and `documents` (planning-document
  name and path). `per` is clamped to 1–50. All search and filter routes share one word split:
  spaces, underscores, hyphens and camelCase are treated alike, every word must match, word
  order does not matter, and matches of the normalized phrase sort first (`Arasaka Tower`,
  `Arasaka_Tower` and `ArasakaTower` match `arasaka_tower` and `Codex.ArasakaTower`); `%` and
  `_` are literal. With `deep=1` (the search page sends it; the header overlay does not) and
  only when every section above is empty, the route also scans planning-document bodies
  (`edb_documents.content`, about 500 MB of JSON text) and returns those rows with a short
  `snippet` and `hit: "content"`; the documents section then carries `contentSearch: true`.
  A section that fails returns `error` with empty `rows`; the other sections still return.
  Search covers imported data only; it does not contain dialogue or localization text. Tables
  outside these sections (for example `edb_quest_nodes`, `edb_scene_callers`,
  `edb_world_sector_descriptors`, `edb_world_inplace_contents`,
  `edb_world_sector_node_classes`, `edb_p5_*`, `edb_deep_*`, `edb_anim_join_edges`,
  `s_p4_records.source`, `s_repair_record_names.link`), the large `s_materials.atom` table and
  all other structure tables are searchable with `q=` in the table view.
- `GET /api/key/:key` — everything recorded about one key (names, providers, inspections,
  classification, edges in/out, scenes, sectors, quests)
- `GET /api/preview` — local texture preview status (always 200): `{enabled, reason,
  formats: ['.xbm'], local: true, limits?}`. Disabled unless `EDGEDB_PREVIEW=1` and
  `EDGEDB_GAME_ROOT` are set.
- `GET /api/preview/:key?catalog=stock251|stock25` — opt-in, read-only PNG of one stored
  `.xbm` copy. Returns `501` with `code: "preview_disabled"` while disabled. Error JSON carries
  a `code`: 400 bad key/catalog, 415 not a texture, 404 no stored copy, 409 snapshot/hash/digest
  disagreement, 413 size/dimension limit, 422 decoder input failure, 503 decoder/config
  unavailable, 504 timeout. PNG responses carry `Cache-Control: no-store`,
  `X-Content-Type-Options: nosniff` and `X-EDGECore-Preview-*` provenance headers (archive,
  copy, copies, source bytes, PNG bytes, dimensions, SHA-1, snapshot, decoder). Only GET is
  routed; other methods return 404.
- `GET /api/structures` — all imported structure schemas: tables, rows, bytes, source file
  (counts are live; read them from the response rather than hardcoding)
- `GET /api/structures/:schema` — the tables of one schema with row counts
- `GET /api/structures/:schema/:table?limit=&offset=&cols=a,b&order=col&dir=asc|desc
  &eq_col=v&ne_col=v&lt_col=v&gt_col=v&lte_col=v&gte_col=v&like_col=v&q=term`
  — paged rows of any imported structure table. Schema/table must be recorded in
  `edb_struct_import`; columns are validated against `information_schema` and every
  value is parameterized. Unfiltered totals come from `reltuples` (exact count when the
  table has never been analyzed); filtered totals are exact. `like_col=` and `q=` work as on
  `/api/table/:schema/:table`.

- `POST /api/sql` {"sql": "...", "limit": n} — read-only SQL console endpoint: exactly one
  SELECT/WITH statement, no semicolons, run inside `BEGIN; SET LOCAL transaction_read_only = on;
  SET LOCAL statement_timeout = '30s'`, auto-LIMIT capped at 2000 rows. Anything else is a 400.
- `GET /` (also `/explore`) — serves `explorer.html`: the on-demand EDB Explorer (hash-routed
  views rendered in the browser from the GET API above; one static HTML shell, no build step).
- `GET /console` (also `/ui`) — serves `console.html`: the legacy browser console over every
  route (overview KPIs, structures browser with filters/order/projection, catalog lookups,
  edge explorer, SQL tab). Static file, no build step.

Errors: 400 for missing required params, 404 for unknown route/key, 500 with message on
query failure. All queries are parameterized.

## Provenance

The `edb_catalogs` table records each imported catalog and snapshot. The generation
field stays null when the source catalog has no generation. Ordinary catalog rows
describe stored references. Only the P8 import writes `edb_p8_predictions`, preserving
each prediction's `runtimeClaimMade` and `sessionId` as `runtime_claim` and `session`.
Reading that report never launches the game or repeats an observation.
