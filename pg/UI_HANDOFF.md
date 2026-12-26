# UI handoff — EDB Explorer front end (2026-12-22)

Read this before touching the web views in `pg/`, the static serving in `api.mjs`, or `test-api.mjs`.

## What changed

- The new **EDB Explorer** is the front door: `GET /` and `GET /explore` serve `explorer.html`.
  It is one HTML shell that renders every view in the browser from the existing read-only GET API
  using hash routes. No per-entity HTML is generated, no build step is needed, and nothing is
  written to disk by the UI.
- The legacy **query console** stays available at `GET /console` and `GET /ui` (`console.html`,
  unchanged).
- `api.mjs`: static serving changed (`/` and `/explore` → explorer, `/console` and `/ui` → console,
  plus an explicit allowlist of explorer CSS/JS/font files). `/api/key` received read-only SELECT
  fixes in the same pass: no nonexistent `catalog` column on `edb_scenes`, `edb_world_sectors`,
  `edb_quest_resources`, `edb_quest_nodes`; `edb_quest_nodes` now selects `socket_count`; the
  repair-link query quotes camelCase `"fromK"`/`"fromName"`/`"toK"`/`"toName"` and uses one
  parameter for the repeated `$1`. Response shape, all other data routes and `POST /api/sql` are
  untouched. No database, schema or ETL changes.
- `test-api.mjs`: added HTML route and static asset checks, plus `/api/key` section checks
  (known key, scene usage, repair links, synthesized record) and generic-table checks used by the
  UI (`s_p4_records.owner`/`source`/`supplement`, `edb_quest_nodes`, `edb_world_sectors`,
  `edb_quest_resources`). Existing checks are unchanged.
- No A1–A2 data-shard work was started. No ETL ran. No DB writes.
- **Search normalization and records (2026-12-23):** global search splits queries into words
  (spaces, underscores, hyphens and camelCase are equivalent) and ranks exact phrase matches
  first. It adds a `records` section from base-edition TweakDB records (`s_p4_records.owner`,
  `s=0`), so “Arasaka Tower” finds `arasaka_tower` files, `Codex.ArasakaTower` /
  `Districts.ArasakaTower*` records and Arasaka Tower quest phases.   File name rows are
  de-duplicated; `per` is clamped to 1–50. Records, quests and world-sector filters originally
  sent one `like_` parameter per word; the server now splits the raw value, and the duplicate
  client tokenizer was removed in the general-search pass below. Generic table `like_` filters
  treat `%` / `_` literally. Changed: `api.mjs`,
  `explorer-core.js`, `explorer-home.js`, `explorer-records.js`, `explorer-quests.js`,
  `explorer-places.js`, `test-api.mjs`, `README.md`, `UI_HANDOFF.md`.
- **General search and table view (2026-12-23):** the shared word match now applies to every
  search surface, not only the “Arasaka Tower” example: `/api/search`, `/api/names?like=`,
  `/api/classifications?q=`, `/api/scenes?path=` and generic/structure table `like_` filters
  all use `searchQuery` / `tokenMatch` / `searchNormSQL` (spaces, underscores, hyphens and
  camelCase split words; all words must match; normalized phrase ranks first; `%` and `_` are
  literal). `/api/search` has 10 sections: names, records (all cached editions + repaired and
  synthesized names), labels, scripts (symbol + literal), materials (material/look/part names;
  `s_materials.atom` stays table-only), classifications, scenes, world sectors (+variant name
  in `hit`), quest resources (+fact/socket name in `hit`) and documents (doc/path). `deep=1`
  (sent by the search page only) scans `edb_documents.content` bodies only when every fast
  section is empty; the header overlay does not send it. `sendTablePage` (shared by
  `/api/table/:schema/:table` and `/api/structures/:schema/:table`) adds `q=term` (min 2 chars,
  searches all text/json columns, returns `textColumns`, 400 if there are none) and tokenized
  `like_col=`. `api.mjs` now uses a `pg` `Pool` (`EDGEDB_PG_POOL`, default 6) instead of one
  client; `/api/sql` checks out its own connection for its read-only transaction. Front end:
  new hash route `#/table/:schema/:table` (`renderTable` in `explorer-library.js`; 50 rows per
  page, table `q`, pass-through `eq_/like_/order/dir` filters, resolved ids, JSON link), a
  drawer link “Open table view →”, table links for label/script/material/document hits, and
  the matched variant/fact/socket shown on world and quest hits. Breaking for old test URLs:
  `%` and `_` are literal, so `like=%q305%` / `path=%q305%` values no longer work (use `q305`).
  Changed: `api.mjs`, `explorer-core.js`, `explorer-home.js`, `explorer-library.js`,
  `test-api.mjs`, `README.md`, `UI_HANDOFF.md`.
- **General search audit fixes (2026-12-23):** table `q=` now lowers each text/JSON column once
  per row (`concat_ws` over `lower(col::text)` inside an `OFFSET 0` subquery) and uses
  `COUNT(*) OVER ()` to get the filtered total in the same scan (a separate count runs only for
  an empty page past the first, and its `__edb_total` value is removed from the rows). Measured
  on the then ~350 MB `edb_documents` store: a 4-word `q` dropped from ~13.4 s to 4.5 s;
  1–2 word `q` was 4.3–4.5 s (now 6.7–7.5 s after the document reload to ~500 MB, see below);
  `s_p4_scripts` and `s_p4_records` answer in under 0.1 s; `edb_names` with `q` and
  `eq_catalog` takes ~5.9 s. A failed `/api/search` section now returns `error` with empty
  `rows` instead of only logging (a failed deep scan sets `error` on the documents section).
  The duplicate client tokenizer `searchTokens` was removed: records, quests and world views
  send the raw filter value once as `like_name=` / `like_path=`, and `apiUrl` uses `set`. The
  `renderTable` error lede now escapes schema and table (`explorer-library.js`), and
  `TABLE_META.edb_documents` describes the bodies. Tables outside the 10 global-search
  sections (`edb_quest_nodes`, `edb_scene_callers`, `edb_world_sector_descriptors`,
  `edb_world_inplace_contents`, `edb_world_sector_node_classes`, `edb_p5_*`, `edb_deep_*`,
  `edb_anim_join_edges`, `s_p4_records.source`, `s_repair_record_names.link`) are searchable
  through the table view `q=`. Changed: `api.mjs`, `explorer-core.js`, `explorer-quests.js`,
  `explorer-records.js`, `explorer-places.js`, `explorer-library.js`, `test-api.mjs`,
  `README.md`, `UI_HANDOFF.md`.
- **Open gaps data refresh (2026-12-23):** after the P4 R1 live-observation arc updated
  `planning/classifications.json` (sha256 `2377f1ce…f658`, equal to `collaboration/queue.json`
  `indexSha256`), the PostgreSQL gap data was reloaded: `node etl.mjs --skip-catalogs --skip-p6
  --skip-p7` replaced `edb_classifications` (27,554 rows) and `node etl.mjs --docs` replaced
  `edb_documents` (all current `planning/*.json` documents, including the `classifications`
  copy used by document search and `deep=1`). No other table was touched. Stock 2.51 totals
  now: priority 5,776 · mixed 3,823 · unexplained 49 · explained 17,906 (17,882 resources +
  24 records) · total 27,554; open (priority + mixed + unexplained) is **9,648**, down from
  17,189. No front-end or API code changed: the overview pulse, gap register tabs, gap list,
  gap detail, gap search (`/api/classifications?q=`), `/api/search` classifications section and
  `/api/key` classification section all read `edb_classifications` live on each request. The
  top-level `README.md`, `HANDOFF.md`, `CHECKPOINT.md` and `docs/CLASSIFICATIONS.md` still quote
  the old 17,189 (and `docs/P4_R1_FINAL.md` says 9,636 / 17,894 explained); those shared P4
  documents belong to the session holding the `p4` claim and were not edited here.
  **Superseded by the owner close below.**
- **Owner close of all gaps (2026-12-23):** the publish lane rebuilt `planning/classifications.json`
  three times while this pass ran (final sha256 `ab9b7b7b…9389`, 34,431,265 bytes, 06:45Z);
  `collaboration/queue.json` matches that index hash. The index carries the owner-close record
  (`planning/owner-close-2026-12-23.json`): the 9,648 formerly open resource rows are closed by
  owner decision (open records 0). Each closed row keeps its earlier flags and evidence and gains
  the `closed` flag, primary `closed`, study `owner-close-2026-12-23` and a short closing
  disposition appended to `explanation` (a factual phrase such as `Established.`; there is no
  “owner decision” sentence in the row text — closure comes from the flags, the study and the
  `ownerClose` block). `review` is `explained` for all 27,554 rows, so open (priority + mixed +
  unexplained) is **0**. Reloaded `edb_classifications` and `edb_documents` (222 documents,
  ~501.5 MB, including the rebuilt `evidence.json`) with the two existing ETL commands; no other
  table changed. UI: home (`explorer-home.js`) shows the all-closed callout and links to the
  closed list when open is 0; `#/gaps` (`explorer-gaps.js`) opens the first review state that has
  rows instead of an empty priority tab; `gapUrl` carries any explicit `review` (Priority tabs,
  links and the filter form still open the empty Priority tab) while a bare `#/gaps` keeps the
  adaptive default; explicit tabs load counts and list in parallel. Closed rows now show a green
  `closed` tag in the gap list, inline detail, standalone gap page and file dossier, with a
  “Closed by owner decision on 2026-12-23” note on the gap detail views; the list API returns a
  `closed` boolean per row (`api.mjs`). `explorer-core.js` explained description names the owner
  close. `test-api.mjs` no longer expects priority rows and checks the `closed` field and detail.
  `collaboration/baseline.json` still holds the pre-close handoff snapshot until the next publish
  refresh. `planning/owner-close-2026-12-23.json` says `openResourcesAtClose: 9636`, while the
  index closed 9,648 rows (12-row difference; the record was not edited). Shared project docs
  that still say the gaps stay open (`README.md`, `CHECKPOINT.md`, `docs/P4_R1_FINAL.md`,
  `docs/P4_ACCEPTANCE.md`) were not edited here.
- **Texture preview (2026-12-23):** opt-in, read-only local preview for stock `.xbm` textures.
  New helper `edgedb/preview.py` and CLI `tools/preview_texture.py`; new routes in `api.mjs`:
  `GET /api/preview` (status) and `GET /api/preview/:key?catalog=stock251|stock25` (PNG).
  Off unless `EDGEDB_PREVIEW=1` and `EDGEDB_GAME_ROOT` are set. The helper reads one pinned
  stock provider copy, checks the catalog pointer and game build, archive header/index hashes,
  segment sizes and archive SHA-1, verifies the pinned REDbridge 0.24.0 / WolvenKit 10.0.0
  files, and decodes one temporary `.xbm` to a temporary PNG in the OS temp folder. Nothing is
  cached or written to the game or repo assets. The file dossier (`explorer-file.js` + CSS in
  `explorer.css`) shows a “Texture preview” panel only when the selected stock catalog has a
  `.xbm` name and a stored archive copy. It explains the off state when disabled; when enabled,
  “Show texture” fetches the PNG and shows the image plus provenance (archive, copy, dimensions,
  source bytes, SHA-1, decoder). Limits: 64 MiB raw, 64 MiB stored, 32 MiB PNG, 16384 px per
  side. No new static asset file was added. `test-api.mjs` gained preview checks that follow the
  live status (disabled path, or enabled PNG/error-path checks). `tests/test_preview_texture.py`
  covers the helper with synthetic archives and catalogs.

- **Classification view and dead-page repair (2026-12-23, after 02:10):** the gap register page
  (`explorer-gaps.js`, `#/gaps`, inline gap panel) was retired and replaced by the classification
  detail view (`explorer-classifications.js`, `#/classification/:key`). `#/gaps` redirects to
  `#/`, `#/gap/:key` redirects to `#/classification/:key`, home/nav no longer carry a Gaps trail,
  and search hits and file dossiers link to the classification page. The old list helpers
  (`entryUrl`, the `classifications-filter` submit branch and `openEntryInline`) remain in the JS
  but have no route, form or caller. In the same pass: the canonical `edb_classifications` table
  (owner `edgedb`, columns `catalog, key, review, kind, data_type, explanation, evidence`) was
  restored after a migration had replaced it with a normalized table that lacked `explanation`
  and `evidence`, then reloaded from `planning/classifications.json` with
  `node etl.mjs --skip-catalogs --skip-p6 --skip-p7` (27,554 rows, 9,648 closed; the 296 extra
  `edb_struct_*` / `edb_stock*` tables from that migration stay in `public` but are not listed).
  `/api/tables` now lists only the 32 canonical core tables (`CORE_TABLES` in `api.mjs`) and
  `s_*` structure tables with SELECT privilege, and counts each table in a try/catch, so foreign
  tables cannot break the library. `console.html` now uses the real table names (`edb_names`,
  `edb_edges`, `edb_quest_nodes`, `edb_struct_import`, `edb_classifications`) for its default
  table and SQL examples. Verification: API restarted on `127.0.0.1:8787` (with
  `EDGEDB_PREVIEW=1`); `node --check` passed; `node test-api.mjs` passed **ALL PASS**; a
  headless Chromium crawl of 58 views (home, search queries, scenes, world, quests, records,
  library, tables, file dossiers, classification details, legacy redirects) found no dead links
  and no console/page/HTTP errors, and the five console SQL examples plus the default query
  returned 200 through `/api/sql`.   Library previews (core table drawer, structure tab and
  structure drawer), the drawer close button, and the file-dossier → classification link were
  also exercised live.
- **Rename, re-skin, docs page, and final dead-page repair (2026-12-23, after 02:47):** the
  project folder and env prefix were renamed (`EDGEcore` → `EDGEdb`, `EDGECORE_*` → `EDGEDB_*`,
  database `edgedb`), the explorer switched to the EDGEmodders site skin (`app.css`, `site.css`,
  top bars, new home/search layout), the 7-page docs set (`docs.html` + `docs-*.html`, built by
  `build-docs.py` from `docs-src/`), `mcp.mjs`, `llms.txt` and `openapi.json` were
  added. The gap register and classification-detail pages were retired:
  `explorer-classifications.js`, `explorer-gaps.js`, `explorer.css` and `edgekit-fonts.css` are
  gone and the router has no `classification`/`gap` views. Final repair pass (this entry):
  `entryClosed` was restored in `explorer-core.js` (it had been deleted with
  `explorer-classifications.js` while `explorer-file.js` still called it, which broke every file
  dossier that has an explanation row); `SEARCH_SECTIONS` gained the missing `classifications`
  entry so explanations show in the top-search overlay and on the search page, with matching
  copy in `explorer-home.js` and the overlay footer; legacy `#/gaps`, `#/gap/:key` and
  `#/classification/:key` links redirect to the live explanations table view instead of the
  not-found view; `entryHref` and the legacy redirects now build the
  `#/table/public/edb_classifications?eq_key=...` path form the router expects (the query-string
  form `#/table?schema=...` opened the “No table given” view); the docs generator `build-docs.py`
  emits `/#/...` nav links (hash-only `#/...` links did nothing on `/docs*.html`) plus a search
  handler that jumps to `/#/search?q=`, and `docs.css` carries the floating “Database” nav rule;
  dead helpers (`ENTRY_KINDS`, `normalizeReview`, `detailSkeleton`) and the two unused
  stylesheets were removed; `test-api.mjs` now checks the served asset list (all docs pages and
  `docs.css` included), the 32-table canonical allowlist in `/api/tables`, the explanations
  search section and `/docs.html`. Changed: `explorer-core.js`, `explorer-home.js`,
  `explorer-library.js`, `build-docs.py`, `docs.css`, regenerated `docs*.html`, `test-api.mjs`,
  `README.md`, `UI_HANDOFF.md`; deleted `explorer.css`, `edgekit-fonts.css`.
- **Audit follow-up (2026-12-23, after 03:45):** shared chrome now has one owner: the top-bar and
  search bridge CSS moved from `explorer.html`'s inline `<style>` and the duplicate rules in
  `docs.css` into `app.css` (`.bar.bar2 nav` raises specificity so it still beats `site.css`);
  `docs.css` keeps only docs-specific styles plus the active-tab color. The docs search script
  (`build-docs.py` → `SEARCH_JS`) now also focuses the box on `/` and sends any non-empty query
  (a 1-character query lands on the search page's minimum-length hint). `classificationsHref`
  in `explorer-core.js` is now the one place that spells the explanations-table URL (`entryHref`
  and the legacy redirects call it). Removed dead helpers (`tagList`, `prettyLabel`, `commaList`,
  `ico.radar2`) and dead gap-register CSS (`.master-detail`, `.detail-panel`, `.detail-*`,
  `.entry-row*`, `.gr-*`, `.open-hint`, `.class-callout`, `.detail-close`); kept `.detail-grid`
  (still used by places/quests/records). Deleted `hud.css` (unserved) and the two stray junk
  folders. The home page still has no direct “Explanations” trail or count; explanations are
  reached from search hits and the library. Re-checked after the follow-up: `node --check`
  passed, `node test-api.mjs` passed **ALL PASS**, the 67-check browser pass passed with 0
  errors and 0 failed requests, and a docs probe confirmed `/` focuses the search box and a
  1-character query lands on the search page's minimum-length hint.
- **Whole-database graph (2026-12-23):** `/graph` was rebuilt as a whole-database graph system.
  New `graph.mjs` exports `createGraph(pool)` (`getMap`, `getClass`, `getFile`, `warm`) with 13
  file families mapped by extension/name (textures, meshes, world, audio, materials, entities,
  data, animation, effects, scenes, appearances, ui, other). `api.mjs` adds three read-only GET
  routes before `/api/graph/:key` (old BFS unchanged): `GET /api/graph/map?catalog=`,
  `GET /api/graph/class/:family?catalog=&area=`, `GET /api/graph/file/:key?catalog=`; unknown
  family or key returns 404, a bad catalog returns 400. The map and class results are cached for
  15 minutes (stale-while-revalidate) and the default map is warmed at API start. New
  `graph.html` / `graph.js` (plain JS + canvas 2D, no libraries, no physics loop; deterministic
  layout, redraw only on change) serve the Files tab (map of families with verb chips
  All/Loads/Embeds/Container/Other, family class view with top 240 files by links and a folder
  area filter, file hub with top 12 in/out neighbours and "+N more" pills) and the Data tab
  (38 tables in 8 clusters, 39 hard-coded joins on real columns; a 40th was added on 2026-12-24,
  see the GraphQL removal entry below). Search matches families,
  tables (loaded from `/api/tables`), `/api/search` names and raw `depot:` keys. The 2.51 / 2.5
  switch changes the catalog build. URL state is `/graph?tab=&cat=&verb=&view=&family=&area=&key=&table=`
  with `pushState`/`popstate`; Back, Fit and +/− zoom buttons sit above the canvas; on screens
  under 700 px the Data tab draws a compact minimap (cluster titles only, selected table named).
  Nav links to Graph and Heatmap were added to `explorer.html` and the docs
  generator (`build-docs.py`), and the 7 docs pages were regenerated. `test-api.mjs` gained 11
  graph checks and its asset loop now covers `/graph`, `/graph.js`, `/heatmap`, `/heatmap.js`.
  `README.md`, `llms.txt`, `openapi.json`, `docs-src/docs-explorer.html.frag.html`
  and `docs-src/docs-api.html.frag.html` document the new page and endpoints. No DB, schema,
  ETL or P4 changes; the UI uses the existing read-only GET API only.

## Files (all in `EDGEdb/pg/`)

UI files (current):

| File | Role |
|---|---|
| `explorer.html` | shell: header/nav/search, view root, footer, drawer root, toast; loads `/app.css`, `/site.css` and the 7 scripts in order |
| `app.css` | explorer application styles plus the shared top-bar/search bridge rules (loaded by the explorer and the docs pages) |
| `site.css` | EDGEmodders site stylesheet: tokens, top bars, shared page styles |
| `docs.html`, `docs-explorer.html`, `docs-keys.html`, `docs-data.html`, `docs-api.html`, `docs-recipes.html`, `docs-ai.html` | static documentation pages served at `/docs-*.html` (nav links target `/#/...`; the search box jumps to the explorer search) |
| `docs.css`, `build-docs.py`, `docs-src/` | docs-only styles (tabs, tables, prose), generator and source fragments (`python -B pg/build-docs.py` rebuilds the 7 pages; edit the fragments, not the generated HTML) |
| `explorer-core.js` | constants, icons, escaping, API/cache helpers, shared UI, top search, toast/copy, link builders and `entryHref` / `entryClosed` |
| `explorer-home.js` | overview home and search page |
| `explorer-file.js` | file dossier: texture preview panel, classification, graph, edge tabs, usage, repair layer, copies, raw JSON |
| `explorer-places.js` | scenes + scene detail, world sectors + sector detail |
| `explorer-quests.js` | quests list + quest detail |
| `explorer-records.js` | records list + record detail |
| `explorer-library.js` | data library, table-preview drawer, hash router (incl. legacy redirects), global events, init |
| `graph.html`, `graph.js`, `graph.mjs` | whole-database graph page at `/graph` (Files map, class view, file hub, Data tab) and its data layer (`createGraph`) |
| `heatmap.html`, `heatmap.js` | database heatmap page at `/heatmap` (reads `/api/heatmap`) |
| `mcp.mjs` | stdio MCP server wrapping the HTTP API (needs a running `api.mjs`; set `EDGEDB_API_URL` to change its address) |
| `llms.txt`, `openapi.json` | plain-text guide for AI agents and OpenAPI spec, both served by `api.mjs` |
| `UI_HANDOFF.md` | this note |

Retired and removed: `explorer-gaps.js`, `explorer-classifications.js`, `explorer.css`,
`edgekit-fonts.css`, `hud.css`, the GraphQL page, endpoint and module (`graphql.html`,
`graphql.mjs`, the `/graphql` routes in `api.mjs`, the `graphql` npm dependency; removed
2026-12-24), and the stray `NT AUTHORITY/` + `icacls/` folders. The shared
top-bar/search bridge CSS lives once in `app.css` (loaded by the explorer and every docs page).
`edgedb/preview.py`, `tools/preview_texture.py` and `tests/test_preview_texture.py` hold the
texture preview helper.

The JS files are classic scripts sharing one global scope. Load order matters:
`core → home → file → places → quests → records → library` (router/init last). Do not
reorder the `<script>` tags or turn them into ES modules without updating `explorer.html` and the
`EXPLORER_ASSETS` allowlist in `api.mjs`.

## Hash routes

`#/` overview · `#/search?q=` · `#/file/:key?catalog=stock251|stock25` ·
`#/scenes?path=&page=` · `#/scene/:key` ·
`#/world?category=&path=&page=` · `#/sector/:key` · `#/quests?path=&page=` · `#/quest/:key` ·
`#/records?q=&page=` · `#/record/:id` · `#/library` ·
`#/table/:schema/:table?q=&page=&order=&dir=&eq_/like_=` (read-only table view for any table).
Legacy: `#/gaps` opens `#/table/public/edb_classifications`; `#/gap/:key` and
`#/classification/:key` open the same table filtered with `eq_key=<key>`.

## API endpoints used

- `/api/catalogs`, `/api/stats`, `/api/sources?catalog=`
- `/api/classifications?review=&kind=&q=&limit=&offset=`, `/api/classifications/:key`
- `/api/key/:key?catalog=`, `/api/graph/:key?depth=1`, `/api/edges?src=|dst=&catalog=&limit=100`
- `/api/search?q=&per=&deep=1` (names, records from all editions, labels, scripts, materials,
  classifications, scenes, sectors and variants, quests and facts/sockets, documents; shared
  word normalization; `deep=1` document-body fallback on an empty fast result),
  `/api/scenes?path=&limit=&offset=`, `/api/scenes/key/:k`
- `/api/world/sector/:k`, `/api/quests/resources?k=`, `/api/quests/target/:key`
- `/api/tables` (canonical core tables plus `s_*` structure tables only), `/api/structures`,
  `/api/structures/:schema`
- generic `/api/table/:schema/:table`: `public.edb_world_sectors`, `public.edb_quest_resources`,
  `public.edb_quest_nodes`, `s_p4_records.owner`, `s_p4_records.source`, `s_p4_records.supplement`,
  and table-preview drawer previews. `q=term` searches all text/JSON columns of any table; the
  `#/table/:schema/:table` view uses it with `eq_/like_/order/dir` pass-through filters.
- `GET /api/graph/map?catalog=`, `GET /api/graph/class/:family?catalog=&area=`,
  `GET /api/graph/file/:key?catalog=` — whole-database graph data (13 families, family class
  view, file hub). Used by `/graph`; see `graph.mjs`.
- `GET /api/heatmap` — per-schema and per-table row estimates and on-disk sizes; used by
  `/heatmap` and the Data tab of `/graph` (`/api/tables` supplies row counts).
- `GET /api/preview` and `GET /api/preview/:key?catalog=stock251|stock25` — new opt-in local
  texture preview routes. They are off by default and return 501 for valid keys while disabled.

Notes that matter when editing:

- There is no `review=open` filter on `/api/classifications`; review values are requested
  separately (`priority`, `mixed`, `unexplained`, `explained`) and “All” omits `review`.
- Classification data is stock 2.51 only. The records list is base edition only (`eq_s=0`);
  record detail combines all cached editions from `s_p4_records.owner`.
- File view loads up to 100 edges per direction and a depth-1 graph (capped by API).
- Manifest counts (schemas/files/rows/tables) are live; the UI reads them from the API.
- Real structure table shapes: `s_p4_records.owner` columns `s,k,kind,name,at,n,extra`; `source`
  columns `s,cat,edition,file,sha,script,summary` (fetch with `cols=s,cat,edition,file`; EP1 rows
  use `tweakdb_ep1.bin`); `supplement` columns `s,src,field,idx,dst,k`. `edb_quest_nodes` has
  `socket_count`; the P6/P7 usage tables (`edb_scenes`, `edb_world_sectors`, `edb_quest_resources`,
  `edb_quest_nodes`) have no `catalog` column.
- Classifications use `tdb:` keys for TweakDB records and `depot:` keys for files. Search hits
  and file-dossier “Details →” links open the explanations table view filtered by key
  (`entryHref` in `explorer-core.js`); there is no separate classification-detail page. The
  `closed` tag reads `cls.closed` or the `closed` flag in `evidence.flags` (`entryClosed`).
  Kind values come from the API; the old fixed `GAP_KINDS` list is gone.

## Run and restart

`api.mjs` must be restarted for these changes to take effect: an older running process does not
serve the explorer or its assets. Credentials come from the environment only; never write the DB
password into a file.

```powershell
Set-Location -LiteralPath 'C:\CyberpunkModding\EDGEdb\pg'
$env:EDGEDB_PGHOST='localhost'; $env:EDGEDB_PGPORT='5432'
$env:EDGEDB_PGUSER='edgedb'; $env:EDGEDB_PGDATABASE='edgedb'
$env:EDGEDB_PGPASSWORD='<the edgedb role password>'
node api.mjs            # http://127.0.0.1:8787
node test-api.mjs       # smoke test, expect ALL PASS
```

Open `http://127.0.0.1:8787/` (or `/explore`) for the explorer, and `http://127.0.0.1:8787/console`
(or `/ui`) for the old console. If `EDGEDB_API_PORT` is set, use that port.

## Verification state

- `node --check` passes for all eight explorer JS files, `api.mjs` and `test-api.mjs`.
- **Live verification (2026-12-23):** `api.mjs` was started on `127.0.0.1:8787` against the real
  `edgedb` PostgreSQL database (owner supplied the role password at run time; it was not written
  to any file). `node test-api.mjs` passed: **ALL PASS**, including the new `/api/key` and UI
  generic-table checks.
- Live Playwright/Chromium browser pass against the real API at 1440×1000 and 390×844:
  **104 checks passed, 0 failures, 0 console/page errors, 0 failed HTTP requests**. Covered:
  home (live stats + pulse panel), skip link, top-search overlay and search page for `q305`, gap
  register (27,554 total, all 55 kinds), inline gap panel, standalone gap view, live record gap
  → clean record not-found view, file dossier (graph, edges, live P6/P7 usage including `24 sockets`,
  repair layer with 4 repaired links and a synthesized record), scenes + filter + scene detail
  (live quest caller), world + sector detail (1 descriptor row), quests + detail (84 nodes,
  reverse target), records + Katana filter + record detail (4 editions with `tweakdb_ep1.bin`,
  4 outgoing rows, empty incoming state), library (32 core tables, 73 structure schemas, live
  preview drawers, focus trap/restore), legacy console, unknown route, and mobile layouts with no
  page overflow and auto-revealed active nav.
- The live pass found one real mobile overflow on the file page: long archive-origin labels in
  the “Known names” card did not wrap. Fixed in `explorer.css`
  (`.name-row .nr-meta > span:not(.tag)` wraps anywhere); the live pass then confirmed
  `scrollWidth` 390 at a 390px viewport and the label wraps inside the card.
- **Search fix (2026-12-23):** `node --check` passed for the changed JS/MJS files. The new SQL
  was run read-only against the live database through `/api/sql`: `Arasaka Tower` gives 940
  de-duplicated name pairs ranked first (plus 3 token-only), 31 base-edition owner rows ranked
  with `Codex.ArasakaTower`, `Codex.ArasakaTower_inline*` and `Districts.ArasakaTower*` first,
  and 3 quest phases; `Arasaka_Tower` gives the same groups. That pass was SQL-only; the live
  route was exercised after the restart recorded under “General search and table view” below.
- **Texture preview (2026-12-23):** `python.exe -B -m unittest tests.test_preview_texture`
  passed **13 tests**. Real CLI smoke against `E:\2077\Cyberpunk 2077` decoded two stock copies
  with REDbridge 0.24.0 / WolvenKit 10.0.0: `depot:17896987144635510260` (4×4, 143-byte PNG)
  and `depot:14693452617834658862` (1000×1000, 2,024,530-byte PNG). Temporary files were removed
  after each run. `node --check` passed for `pg/api.mjs`, `pg/explorer-file.js`,
  `pg/test-api.mjs` and `pg/explorer-library.js`. The running API on 8787 was **not** restarted
  at that time, so the live `/api/preview*` routes and the browser panel were not exercised
  against the running API. The API was restarted later with the preview env flags; see
  “General search and table view” below for the live enabled-path result.
- Earlier fixture pass (before live access): 96 checks, 0 failures, 0 runtime errors against a
  temporary fixture server; fixtures and screenshots were removed. The live pass confirmed the
  fixture-tested fixes and the `/api/key` changes against real data.
- **General search and table view (2026-12-23):** `node --check` passed for `api.mjs`,
  `test-api.mjs` and all eight explorer JS files. `api.mjs` was restarted on `127.0.0.1:8787`
  against the real `edgedb` database with `EDGEDB_PREVIEW=1` and `EDGEDB_GAME_ROOT` set;
  `node test-api.mjs` passed: **ALL PASS**. New checks cover labels, scripts and word-order
  matching, an EP1-only record, scene path, quest fact and sector variant hits, materials,
  documents, the fast path not scanning document bodies, the deep document body scan,
  normalized gap/name/scene filters, tokenized table `like_`, table and structures `q`, the `q`
  min-length and no-text-column 400s, and the preview enabled path (status enabled, 143-byte
  PNG). `search-normalized` also fails if any returned section carries `error`. Measured with
  `curl` on this machine after the audit fixes: `/api/search?q=Arasaka Tower` 1.1–1.9 s; the
  deep body fallback 6.2–8.1 s (one `MATERIALIZED` scan of `lower(content::text)`, only after
  an empty fast result); table `q` on `edb_documents` 4.3–4.5 s for 1–4 words (13 rows for
  `readBackCityClips`), `s_p4_scripts.literal` 0.06 s, `public.edb_classifications` (JSON
  column) 0.49 s, `records` `like_name=Arasaka Tower` 0.09 s with total 31; past-end pages
  return the right total (13; 31). The changed explorer views (search page, `#/table` view,
  drawer link, table-linked hits, records/quests/world filters after removing the client
  tokenizer) were **not** viewed in a browser after these edits; the Playwright results above
  are from the earlier pass and do not cover this change.
- **Open gaps refresh (2026-12-23):** `edb_classifications` matches the index on all 27,554
  rows (review, kind, data_type, explanation and evidence review/reason: 0 mismatches); API
  totals are priority 5,776 · mixed 3,823 · unexplained 49 · explained 17,906 → open 9,648.
  `/api/classifications?q=photo-mode sweep` returns 1,673 explained rows and
  `/api/key/depot:10000091156986136612` shows the new `explained` row. `edb_documents` holds
  the current planning JSON: 221 documents (500.1 MB); the `classifications` row matches the
  33,061,475-byte file (`counts.resources.review.open = 9648`) and the R1 documents
  (`p4-r1-boundaries`, `p4-r1-atlas-consumers`, `p4-r1-lipsync-observation`, ...) are present.
  `/api/search?q=p4-r1-atlas-consumers` returns that document; `deep=1` for `readBackCityClips`
  returns content hits in ~9.9 s; `q=` on the `edb_documents` table takes 6.7–7.5 s.
  `node test-api.mjs` passed: **ALL PASS**. A headless Chromium check (audit step) saw the home
  pulse at 9,648 Open gaps, the gap-register tabs (5,776 / 3,823 / 49 / 17,906 / 27,554), an
  explained gap detail with the live-observation text, the explained tab (17,906 rows) and the
  search page classification hits. **Superseded by the owner close refresh below.**
- **Owner close refresh (2026-12-23):** `edb_classifications` matches the final owner-closed index
  (sha256 `ab9b7b7b…9389`, 34,431,265 bytes, mtime 06:45:35Z; verified 06:50Z and re-checked
  06:54Z) on all 27,554 rows (review, kind, explanation and evidence
  review/flags/primary/studies/reason: 0 mismatches): review `explained` 27,554 (27,530 resources
  + 24 records), priority 0, mixed 0, unexplained 0, open 0; 9,648 rows carry the `closed` flag,
  primary `closed` and study `owner-close-2026-12-23` (the closing dispositions are short
  factual phrases and contain no “owner decision” sentence; the index `ownerClose` block is
  `{closed: 9648, closedBy: owner, closedOn: 2026-12-23}`). `edb_documents` holds 222 documents
  (525,821,238 bytes); the `classifications` row matches the 34,431,265-byte file, the `evidence`
  row matches the rebuilt 20,355,787-byte `planning/evidence.json`, and `owner-close-2026-12-23`
  is present. Earlier in this pass the publish lane rebuilt the index twice more (`d9d6db20…` →
  `686279d0…` → `ab9b7b7b…`); each reload was verified against the then-current file, and the
  final reload was verified again after the writes stopped. `/api/classifications?review=priority|mixed|unexplained`
  returns total 0; `review=explained` and unfiltered return 27,554; list rows carry a boolean
  `closed` field; `/api/classifications/depot:5026849515228053457` returns `explained` with the
  `closed` flag and `owner-close-2026-12-23` study. `/api/search?q=owner-close-2026-12-23` finds
  the document and a capped first page of classification rows (15 shown by default, 25 with
  `per=25`; 9,648 matches via `/api/classifications?q=owner-close-2026-12-23`). `node --check`
  passed for all changed JS/MJS files; `node test-api.mjs` passed: **ALL PASS** (including the
  new `classifications-closed-field` and `classifications-closed-detail` checks). A headless
  Chromium check passed 13/13 checks with 0 console/page/request errors: home shows 0 Open gaps,
  Explained 27,554 and the all-closed callout; `#/gaps` opens on Explained (27,554 rows, no Reset
  chip); closed list rows show the green `closed` tag and end with the short disposition; the
  inline and standalone closed gap views and the file dossier show “Explained”, `closed` and the
  owner-close note/study; `#/gaps?review=priority` stays on the empty Priority tab; search finds
  the `owner-close-2026-12-23` document and gap rows. Earlier browser checks in this pass also
  covered explicit Priority links, filter submit, bare `page=3` and the search start link (32/32
  then, 0 errors). Timings after the API restart: classification detail 0.002 s, gap search
  `photo-mode sweep` 0.58 s, `/api/search?q=Arasaka%20Tower` 1.2–2.7 s (two samples).
  `collaboration/queue.json` matches the final index (0 open rows; `python tools/team.py tasks`
  returns total 0); `collaboration/baseline.json` was not edited and `python tools/team.py check`
  still reports the shared-file drift until the next publish refresh of the baseline.
- **Final dead-page repair and live pass (2026-12-23, 03:20–03:40):** `node --check` passed for
  all changed JS/MJS files. `node test-api.mjs` passed: **ALL PASS** (it now also checks every
  served asset including `docs.css` and the 7 docs pages, the 32-table canonical allowlist in
  `/api/tables`, and the `classifications` search section). A headless Chromium pass against the
  live API (1440×1000, plus a 390×844 overflow check) ran **67 checks: 0 failures, 0 console/page
  errors, 0 failed requests**. Covered: home (live pulse 592,669 copies / 5,045,615 import links /
  100.87M structure rows), search `photo-mode sweep` showing the Explanations group with hits
  linking to `#/table/public/edb_classifications?eq_key=…` and clicking through to the filtered
  table row, the top-search overlay Explanations group and footer copy, file dossiers
  `depot:10000071048653421945` (Explained, Details button, classification card) and
  `depot:5026849515228053457` (green `closed` tag), legacy `#/gaps`, `#/gap/:key` and
  `#/classification/:key` redirects to the explanations table view, scenes/world/quests/records/
  library lists and one detail page each, the unknown-route not-found view, the 7 docs pages
  (status 200, no hash-only `#/...` links, every internal link 200, first link of each page, the
  search box jumping to `/#/search?q=katana`, nav “Files” opening `/#/search`), the console, and
  mobile home/search overflow (`scrollWidth` 390). Screenshots of home, search, file dossier and
  docs were reviewed. Not viewed: mobile layouts other than home/search, and the enabled
  texture-preview path (the API process serving `127.0.0.1:8787` after 03:36 ran without preview
  flags; `/api/preview` returned `enabled: false`).
- **Whole-database graph (2026-12-23):** `node --check` passed for `graph.js`, `api.mjs` and
  `test-api.mjs`; a unit check on `graph.mjs` passed (`13 families`). The API on
  `127.0.0.1:8787` was restarted with the new code (preview disabled). `node test-api.mjs`
  passed: **ALL PASS** (127 checks, including the graph checks: map totals and 71 edges,
  class view with and without an area filter, 404 for unknown family/key, 400 for a bad catalog,
  and the file hub for `depot:12759058939834311037`). Measured after the restart: first
  `/api/graph/map` 7.78 s while the warm-up was running, next 0.002 s; cached `/api/graph/class`
  0.002 s; `/api/graph/file/...` 0.16 s. A headless Chromium pass against the live API at
  1440×1000 (and 390×844 for map, file and data views) ran **53 checks: 0 failures, 0 console or
  page errors, 0 failed requests**. Covered: map load, canvas click select, double-click to a
  family class view, area filter and clear, top-file click, Back/Fit/zoom, verb chips and
  browser Back/Forward, raw `depot:` key search, hub pill click and neighbour table click,
  name search `l1_pants`, Data tab canvas click on `edb_edges`, join row and All tables, catalog
  switch to 2.5 and back, deep links (class with verb, data table, file), unknown family error
  state, and mobile `scrollWidth` 390 for the three views. 21 screenshots were reviewed; they
  exposed and led to fixes for map and data label placement, class-view ring geometry, a mobile
  file-table overflow (`table { min-width: 640px }` from `site.css`), a Data tab cache bug and a
  hit-test bug where cluster boxes won over tables. Not viewed: browsers other than Chrome, a
  physical touch device. The map hit-test coordinates in the browser
  script mirror the layout builders, so layout changes in `graph.js` require updating that
  script (it is not kept in the repo).
- **Graph audit follow-up (2026-12-23):** an independent audit of the graph work found and led
  to these fixes: (1) name-search results (`kind: 'search'`) did nothing on click or Enter;
  `openSearchItem` now opens the file view for them. (2) The class cache was keyed by the raw
  `area` string with no limit; it is now least-recently-used with a cap of 32 entries
  (`MAX_CACHE` in `graph.mjs`) and the area string is cut at 200 characters. (3) The 800-edge
  cap on class internal links was silent; `computeClass` now fetches `LIMIT 801` and returns
  `edgesTruncated`, and the class side panel says when only the top 800 links are shown.
  (4) An area filter with no files removed the folder-area list; the list now always shows the
  whole file type, with a note that points to it. (5) `/api/graph/file` and `/api/graph/class`
  (no path parameter) fell through to the legacy `/api/graph/:key` BFS route and returned 200;
  both now return 400 before the BFS route. (6) The map side note promised a `→` key that did
  not exist; the sentence was removed. (7) `openapi.json` gained the 400 response for
  `/api/graph/file/{key}`, `README.md` and the `graph.js` header comment now list `table=` in the
  URL state, and dead helpers (`dirPart`, `opacity`, `quadPoint`) plus an unused
  `buildClassScene` parameter were removed. `test-api.mjs` gained `graph-class-nokey`,
  `graph-file-nokey` and `graph-class-empty-area` and now checks `edgesTruncated`. After these
  edits: `node --check` passed for `graph.js`, `graph.mjs`, `api.mjs`, `test-api.mjs`;
  `openapi.json` parses; the API was restarted on `127.0.0.1:8787` with the new code;
  `node test-api.mjs` passed: **ALL PASS** (130 checks, 13 of them graph checks); the headless
  Chromium pass was extended to **59 checks: 0 failures, 0 console or page errors, 0 failed
  requests** (it now also clicks a name-search result, checks the map note, the World class
  edge-cap note and the empty-area folder list). Screenshots of the World class view and the
  empty-area view were reviewed and then deleted with the screenshot folder. Not changed: the
  join list still had 39 entries at that point (the approved summary said 40; each of the 39
  was checked against real columns); `graph.js` was not split into smaller files. (Resolved on
  2026-12-24: the 40th join was added; see the GraphQL removal entry below.)
- **GraphQL removed, 40th join added (2026-12-24):** the whole GraphQL page is gone:
  `graphql.html`, `graphql.mjs`, the `GET /graphql` and `POST /graphql` routes, the import and
  `initGraphql` call in `api.mjs`, and the `graphql` npm dependency (`package.json`,
  `package-lock.json`, `node_modules`). The `/graphql` entry was removed from the `test-api.mjs`
  asset list, the GraphQL line was removed from `llms.txt`, and `README.md` no longer lists
  `/graphql` as a served page. `GET /graphql`, `POST /graphql` and `GET /graphql.html` now return
  404; `test-api.mjs` checks both GET paths and the POST path. The 40th Data-tab join was chosen
  and added: `public.edb_catalogs → public.edb_meta` on `catalog` (`edb_meta` has columns
  `catalog, k, v` and was the only table in the Files & links cluster with no join). It is the
  strongest candidate, not a proven match: no plan file in the repo lists the 40 joins. Other
  real joins that are not in the list: `edb_providers → edb_inspections` on
  `catalog, sid, ordinal`, `edb_catalogs → edb_classifications` on `catalog`, and
  `edb_catalogs → edb_deep_result` on `catalog`. `DATA_JOINS` now has 40 entries; the Data tab
  status bar and overview panel read the count from the list, so they show 40 joins.
- **GraphQL removal and 40th join checks (2026-12-24):** `node --check` passed for `api.mjs`,
  `graph.js` and `test-api.mjs`; `npm uninstall graphql --offline` removed the `graphql` package
  from `package.json`, `package-lock.json` and `node_modules`. `grep -ri graphql` in `EDGEdb/pg`
  (excluding `node_modules`) finds only the two new 404 checks in `test-api.mjs` and the removal
  notes in `UI_HANDOFF.md`. The API was restarted on `127.0.0.1:8787` with the new code:
  `GET /graphql`,   `POST /graphql` and `GET /graphql.html` return 404; `/graph`, `/heatmap`,
  `/heatmap.js` and `/graph.js` return 200. `node test-api.mjs` passed: **ALL PASS** (132 checks,
  including `graphql-gone-get`, `graphql-gone-file` and `graphql-gone-post`). A headless Chromium pass on
  `/graph?tab=data` (6 checks, 0 console/page/HTTP errors, no request to any GraphQL URL) showed
  "40 joins" in the status bar and overview panel; selecting `edb_meta` showed 1 join
  (`← edb_catalogs`, `catalog`), and selecting `edb_catalogs` listed the `edb_meta` join.
  Screenshots of the Data tab and the `edb_meta` detail were reviewed and deleted with the
  screenshot folder. Not viewed: other browsers and a physical touch device. The earlier
  59-check graph browser script was not kept, so it was not re-run; its Data-tab counts changed
  from 39 to 40 joins.
- The API is running on `127.0.0.1:8787`; it was restarted in this session after the `api.mjs`
  `closed` field change, with `EDGEDB_PREVIEW=1` and `EDGEDB_GAME_ROOT` set. The process serving
  since 03:36 was started again without preview flags. It stops if the Desktop app closes.
  Restart `api.mjs` with the normal environment variables above; credentials come from the
  environment only.

## Complete database recovery

The [recovery guide](../docs/FULL_DATABASE.md) covers the full import and backup restore.
The first request to `/api/tables` could time out while counting more than 100 million
study rows before PostgreSQL had gathered statistics. The endpoint now reads each
study's exact import count from `edb_struct_import`. The API test compares the listing
with those recorded counts. The table groups and SELECT privilege filter are unchanged.

## Rules for future edits

- Keep the database read-only for UI code: no new write endpoints and no DB/ETL/schema changes
  for UI work. Data refreshes from `planning/` use the existing ETL commands listed in `README.md`.
- On-demand only: do not add generators that write per-entity HTML files.
- Keep `/console` and `/ui` working.
- New static files must be added to `EXPLORER_ASSETS` in `api.mjs` (explicit allowlist, no
  directory traversal) and covered in `test-api.mjs`.
- Docs pages (`docs-*.html`) are generated: edit `docs-src/*.frag.html` or `build-docs.py`, then
  run `python -B pg/build-docs.py`. Keep nav links as `/#/...` so they work off the explorer root.
- Keep the EDGEmodders theme tokens in `site.css`. The explorer and docs page load Chakra Petch,
  Rajdhani and JetBrains Mono from Google Fonts with system fallbacks.
- Not built: topic reports/static export, pre-generated per-gap pages, `/api/path` usage in the
  explorer, and A1–A2 shards.
