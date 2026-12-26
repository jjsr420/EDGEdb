# Script order from the game folder to the database

[Inputs and versions](TOOLCHAIN.md) · [Study index](STUDY_INDEX.md) · [Project handoff](../HANDOFF.md)

This is the dependency order reconstructed from the current source, saved inputs and the authors' rebuild sections. Some studies were developed in parallel and some earlier reports were regenerated after later studies. The new `tools/rebuild.py` command runs the first two steps for one installation and can import the result into PostgreSQL. The remaining historical studies have separate prerequisites. The examples use today's package name, `edgedb`. Historical files sometimes use `edgecore`.

| Goal | Shortest path |
|---|---|
| Recreate all 347 application tables | [Follow the complete rebuild guide](FULL_DATABASE.md) to download the [recovery-v1 release](https://github.com/jjsr420/EDGEdb/releases/tag/recovery-v1) with `tools/download_database.py` and restore or import it with `tools/rebuild.py --all` |
| Migrate older research data | [Repair recorded account paths and exported device IDs](REDACTION.md) before packaging or importing |
| Explore existing local data | `python.exe -B -m edgedb catalogs` then `python.exe -B -m edgedb serve --port 8765` |
| Build the core SQLite database | Steps 1 and 2 for each required build |
| Use the existing saved SQLite files and JSON in a new PostgreSQL database | Step 7, after checking its input list |
| Verify the public P8 exit report offline | `python.exe -B tools/p8_report.py --public --check` |

**Read before replaying.** Examples that build data write to the working project's `.local`, `planning` and `artifacts` trees. Some advance the active snapshot pointers. PostgreSQL imports replace rows. Use an isolated working copy and separate target database for a reconstruction. Avoid overwriting historical receipts. The historical studies require local libraries, stock data and saved evidence. The core SQLite build and the public P8 replay work independently.

## 1. Identify and inventory both sources

Run from the EDGEdb project root. Choose the paths for the builds you have. The comparison folder is optional. Follow [the toolchain guide](TOOLCHAIN.md) to identify each build. The first example runs a complete SQLite build for 2.51.

```powershell
$old = 'D:\Games\Stock25'
$new = 'D:\Games\Stock251'
$fresh = 'D:\Games\Comparison251'
$env:EDGEDB_STOCK25_ROOT = $old
$env:EDGEDB_STOCK251_ROOT = $new
$env:EDGEDB_FRESH_ROOT = $fresh
$env:EDGEDB_REDBRIDGE = Join-Path $env:APPDATA 'EDGEkit\User\globalStorage\edgemodders.redcode-cyberpunk\bridge\0.24.0'
python.exe -B tools/rebuild.py --game-root $new --catalog stock251
```

Use `--check` for a read-only check of the 60 files, dictionary and decoder. Add `--postgres` to a build to load core rows after publication. Run separately for `$old` with `--catalog stock25` when needed.

### Manual inventory commands

The following commands and step 2 show what the wrapper runs. Skip both when the wrapper has already completed. A manual scan advances the active pointer to an inventory until the next successful deepen.

```powershell
$names = Join-Path $env:EDGEDB_REDBRIDGE 'WolvenKit.Common.dll'

python.exe -B -m edgedb scan stock25 $old --names $names
python.exe -B -m edgedb scan stock251 $new --names $names
```

`edgedb/__main__.py` dispatches to `edgedb/stock.py`. The manifest selects a profile by EXE file version, validates the exact file list and checksums, then `rdar.py` reads the archive directories. The scanner publishes sources, providers, names and archive dependencies. `--names` supplies the dictionary used in both actual catalogs. Omitting it gives an ID-only inventory. `--header` is a limited optional pilot. `demo` is a separate synthetic example.

## 2. Read every archive entry and publish SQLite

```powershell
python.exe -B -m edgedb deepen stock25 $old
python.exe -B -m edgedb deepen stock251 $new
```

`edgedb/publication.py` runs collection and publication. `deep.py` keeps resumable work in `.local/deep`. The readers decode CR2W headers and supported media structures, keep import slots and positions, then index forward and reverse edges. Each successful run publishes `.local/<catalog>-<snapshot>.sqlite` and advances `.local/<catalog>.json`. Older generations remain alongside the active files. Follow the pointer rather than picking a filename by date.

**Stop here for the core SQLite graph.** The three caches were authenticated at input. Their detailed gameplay interpretation comes later.

The existing verification sequence includes `tools/p1_reproducibility.py --root "stock25=$old" --root "stock251=$new" --check`, `tools/calibrate.py --check` and `tools/check_phase2.py --check`. The audit reads `planning/calibration.json`. `tools/gaps.py` and `tools/check_routes.py` produce additional results. Baselines and proofs must exist for comparison mode. `calibrate.py --record` deliberately replaces a reference baseline. See [usage](USAGE.md) and [source audit](SOURCE_AUDIT.md).

## 3. Build types, structures, world and selection indexes

The documented input order matters. `tools/structures.py` includes the ordered snapshot list and the C# worker source digest in its generation identifier.

```powershell
New-Item -ItemType Directory -Force -Path planning, artifacts | Out-Null
$inputs = @('--input',"stock251=$new",'--input',"stock25=$old")
python.exe -B tools/types/build.py
python.exe -B tools/structures.py prepare @inputs
python.exe -B tools/structures.py scan @inputs --jobs 5
python.exe -B tools/structures.py publish @inputs
python.exe -B tools/index_media.py --stock25 $old --stock251 $new
python.exe -B tools/index_packages.py
python.exe -B tools/index_packages.py --audit
```

The .NET workers derive type declarations and decode resource structures. Outputs include `.local/types/types.sqlite`, `.local/structures/<generation>/index.sqlite`, binary shards, `.local/structures/current.json` and specialist databases for media and packages. `index_packages.py` and its dependents read the `EDGEDB_STOCK25_ROOT` and `EDGEDB_STOCK251_ROOT` environment variables. Some comparisons still require the original receipts and paths. The generation changes when the worker source changes.

In the lists below, bare script names are relative to `tools/`. Run Python files from the project root with `python.exe -B tools/<file>`. The guides contain exact check and display commands. The checkers in this section that compare saved JSON with `--check` write the first receipt when run in their generation mode.

| Sequence | Scripts in dependency order | Study |
|---|---|---|
| Structure checks | `check_structure_pilot.py` → `check_structures.py` | [Structures](STRUCTURES.md) |
| World | `index_sector_nodes.py` → `index_sector_tails.py --stock25 $old --stock251 $new --jobs 2` → `index_tail_users.py` → `index_smart.py` → `check_smart.py` → `check_sector_gaps.py` → `check_workspots.py` → `world_grid.py` → `atlas.py` → `check_world.py` | [World](WORLD.md) |
| Special studies after world indexing | `traffic_analysis.py`, `resolve_world.py` and `animation_analysis.py --refresh` → `check_animation_analysis.py`. Build both resolution and animation results before `exceptions.py`. | [Traffic](TRAFFIC.md), [world resolution](WORLD-RESOLUTION.md), [animation](ANIMATION.md) |
| Component and material impact | `impact_components.py` → `impact_materials.py` → `impact_join.py` → `impact_measure.py` → `sector_looks.py` → `check_sector_looks.py` → `check_impact.py` → `investigations.py` | [Impact](IMPACT.md) |
| Six studies | `quest_identities.py` → `traffic_exceptions.py` → `animation_semantics.py` → `p3_geometry.py` → `p3_contexts.py` → `p3_equipment.py` → `p3_rigs.py` → `p3_aliases.py` → `p3_render.py` → `p3_chain_gaps.py` → refresh impact checks and `investigations.py` → `phase3.py` | [Phase 3](PHASE3.md) |
| Selection | `selection_materials.py` → `selection_visibility.py` → `selection_world.py` → `selection_shadow.py` → `selection_equipment.py` → `selection_animation.py` → `selection_rigs.py` → recheck structures and impact → refresh `investigations.py` and `phase3.py` → `phase3_exit.py` → `selection.py` | [Selection](SELECTION.md) |

## 4. Decode the caches and script graph

The [Phase 4 guide](PHASE4.md) provides the ordered commands. It covers base and EP1 TweakDB for each build. The equipment schema and database from step 3 are inputs to the first command. This list uses full filenames to show the two runs of `p4_consumers.py` and the required script build switch.

```text
p4_labels.py → p4_records.py → p4_sparse.py → p4_scripts.py --build
p4_dictionary.py → p4_fields.py → p4_gaps.py → p4_dispatch.py
p4_conditions.py → p4_rules.py → p4_domains.py → p4_chain.py
p4_materials.py → p4_loot.py → p4_motion.py → p4_pilot.py
p4_ownership.py → p4_spatial.py → p4_context.py
p4_consumers.py --scan → p4_consumers.py → p4_perk.py
p4_decisions.py → p4_states.py → p4_execution.py → p4_script_diff.py
p4_fallbacks.py → p4_versions.py → p4_depots.py → p4_resolution.py
p4_spellings.py → p4_predicates.py → p4_receivers.py → p4_providers.py
p4_exclusions.py → p4_exit.py → phase4.py
```

`p4_scripts_reader.py` and `p4_chain_visuals.py` are imported helpers. `p4_providers.py --refresh` forces regeneration of its private inputs. [P4 exit](P4_EXIT.md) describes the checks. Later `repair_record_names.py` builds a separately traceable repair layer.

## 5. Build the explanations and preserve the historical inputs

The authors' [repair sequence](REPAIRS.md) covers the following groups. Each short name takes the prefix shown in the first column and a `.py` suffix.

| Group | Order inside the group |
|---|---|
| `repair_` | `payloads → bridge → refs → versions → names` |
| `repair_` | `structures → world → spatial → wind → visuals → media` |
| `repair_` | `conditions → scripts → records → animation → pilot → clients` |
| `close_` | `names → world → rigs → materials → resources → conditions → loot → reach → origins → dialogue → audio → voice` |
| `resolve_` | `widgets → calls → writes → handlers → world_names → loot` |

Then reconcile the seven `source_` studies (files, GOG, integrity, caches, gaps, alternatives, scenes) and the seven original `trace_` studies (records, materials, text, scenes, dispatch, donor, videos). Their report mapping is in `edgedb/repairs.py`. Run `check_routes.py`, `repairs.py`, `repairs.py --check`, `check_repairs.py` and `check_sources.py`. Some source and SDK receipts describe historical installation identities that have since changed.

The 2.51 comparison is a separate branch. [compare_game_source.py usage](COMPARE_GAME_SOURCE.md) explains the saved `fresh-install-files.json` comparison. The tool emits JSON to standard output. `fresh_imports.py`, `fresh_donor.py`, `fresh_records.py $fresh`, `fresh_videos.py` and ten `re_*.py` studies feed `fresh_report.py`. Their exact input list is `tools/fresh_report.py`. `re_class_fields.py` requires the fresh root. See [fresh installation](FRESH_INSTALL.md).

For the current `stock251` explanations, `tools/classifications.py` list the prerequisite receipts. These include `classify_imports.py`, `classify_physical.py`, `classify_anims.py`, `classify_json.py`, `classify_resources.py`, `lipsync_twins.py`, eight targeted traces, P4 triage and later P4 R1 evidence. The owner decision is applied separately. Then `classifications.py` writes `planning/classifications.json` and its reader. The optional [evidence studies](EVIDENCE.md) add patterns, history, structure and engine results before `evidence.py`.

**Reconstruction limit.** A fresh copy of the game can supply stock bytes. It cannot recreate the original session evidence, historical comparisons or the owner's decisions. Preserve those source documents. A default PostgreSQL import reads the saved classification file directly and has no reason to rerun those studies.

## 6. Build the later study indexes

| Order | Scripts and dependencies | Principal result |
|---|---|---|
| Motion | `p5_motion.py` → `p5_analysis.py` → `p5_recovery.py` | [P5](P5_EXIT.md) motion and recovery evidence. A source rebuild requires the private `artifacts/animation-semantics.json`. |
| Quests and scenes | `p6_kickoff.py` → `p6_quests.py` → `p6_scenes.py` → `p6_presentation.py` → `p6_ui.py` | [P6](P6_EXIT.md), `.local/p6/quests.sqlite` and `.local/p6/scenes.sqlite` |
| Complete the P5/P6 join | After scenes, run `p51_closure.py`, `p51_animset_census.py` and `p6_indirect_reach.py`. Then run `p6_anim_join.py` before `p5_exit.py` and `p6_eval.py`. | [Animation join](P6_ANIM_JOIN.md). The final P5 exit reads P6 evidence. Running every script in numerical order would miss this dependency. |
| World | `p7_kickoff.py` → `p7_world.py` → `p7_infra.py` → `p7_spatial.py` → `p7_activation.py` → `p7_eval.py` | [P7](P7_EXIT.md), `.local/p7/world.sqlite`. Activation also reads the P6 databases. |
| P8 | `p8_replay.py` prepared predictions. An approved boundary, `p8_observe.py` and the historical live probe supplied the other inputs. `p8_report.py` built the exit. `p8_runbook.py` consumes it. | [P8 evidence and limits](P8_REPRODUCTION.md). Use `python.exe -B tools/p8_report.py --public` to write the public report from preserved evidence. No new live experiment is required. |
| Diff and release checks | `p9_diff.py` and `p10_verify.py` | [P9](P9_EXIT.md) and [P10](P10_EXIT.md). Neither creates the core catalog. |

## 7. Populate PostgreSQL for the web explorer

[PostgreSQL setup](../pg/README.md) lists the role and environment variables. Provision a separate database, set the credentials in the environment, and run these commands at the repository root. Use `stock25` instead of `stock251` for the older version. Omit `--catalog stock251` only when both catalogs are ready.

```powershell
npm ci --prefix pg
node pg/etl.mjs --core-only --catalog stock251 --check
node pg/etl.mjs --core-only --catalog stock251
node pg/api.mjs
# In a second terminal from the root
node pg/test-core.mjs
```

The first ETL invocation checks the sources without opening a database connection. The second replaces core rows for the selected catalog in a transaction. The API listens at `http://127.0.0.1:8787`. The Python SQLite reader uses port 8765.

### Additional imports

Select each group independently. For example, run `node pg/etl.mjs --deep --catalog stock251 --check` and remove `--check` after the inputs pass. Repeat with `--p8` after generating the public P8 report. A failed import rolls back that invocation.

| Mode | Inputs | Output |
| --- | --- | --- |
| `--core-only` | `.local/<catalog>.json` and the referenced deepened SQLite catalog | Catalog metadata, names, providers, inspections, sources and edges |
| No mode flag | Both catalogs by default, `planning/classifications.json`, `.local/p6/{scenes,quests}.sqlite`, `.local/p7/world.sqlite` | Core and historical classification, scene, quest and world tables |
| `--docs` | Top-level `planning/*.json` | `edb_documents`. Markdown and JSONL are separate. |
| `--p8` | `planning/p8-exit.json` | `edb_p8_predictions` |
| `--typed` | `planning/p5-motion-index.json`, `planning/p6-anim-join.json` and `planning/p8-exit.json` | P5 motion tables, P6 animation join and P8 predictions |
| `--deep` | Matching `.local/deep/*.sqlite` ledgers verified against `info.deep.ledger` | `edb_deep_result`, `edb_deep_links` and `edb_deep_progress` |
| `--structures` | Top-level study databases in `.local/structures`. The importer keeps one impact extract by digest and excludes other stages and misplaced stock snapshots. | Per-file `s_*` schemas and `edb_struct_import` |

`--catalog` alone leaves the classification, P6 and P7 requirements in place for a regular import. `node pg/etl.mjs --all` selects every layer in one transaction on an empty target. Use the [full Python wrapper](FULL_DATABASE.md) for release checks and final verification. `EDGEDB_DATA_ROOT` selects the parent of `.local` and `planning` in the Node importer. The Python wrapper sets it to the verified input root for a full build or the current checkout for a game scan.

### Verify the data

```sql
SELECT catalog, count(*) AS inspections, count(embedded), count(reason), count(sha)
FROM edb_deep_result GROUP BY catalog;
SELECT catalog, count(*) AS links, count(owners)
FROM edb_deep_links GROUP BY catalog;
SELECT id, label, runtime_claim, session,
       prediction ->> 'runtimeClaimMade' AS json_claim,
       prediction ->> 'sessionId' AS json_session
FROM edb_p8_predictions WHERE label = 'observed';
```

The public report yields one observed row with a true claim and the recorded session. Compare non-null counts to the source ledger. Reason and owner fields may legitimately be empty. See [the checkpoint](../CHECKPOINT.md) for expected stock counts.

The older migration described in [UI handoff](../pg/UI_HANDOFF.md) used other table names. Use the Node importer for this explorer.
