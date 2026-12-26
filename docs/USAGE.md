# Working with EDGEdb

## Start with a question

**How do I check a Phase 4 result?** Open Phase 4 (`artifacts/Gameplay.html#view=exit`) and select the game version and gameplay cache. Choose an equipment and buff combination for an explanation with source bytes. The six adjacent tabs cover missing records, spellings, condition inputs, call targets, exclusions and physical assets. **Export evidence** saves the selected cache and its supporting studies. See [all 15 additional queries](P4_EXIT.md) for the local API and CLI.

**Will a stock update affect my record?** Open Version changes (`artifacts/Gameplay.html#view=investigate&area=10`). Select the same gameplay edition on both sides using the cache selector. Search direct differences under **Find a change**. For indirect paths launch **Open EDGEcore.cmd**, select **Gameplay & scripts**, then **Search indexes** and **Compare record by ID or name**. The [guide](P4_VERSIONS.md) distinguishes field changes from dependencies and possible script behavior.

**Which states can follow sprint?** Open Player states (`artifacts/Gameplay.html#view=investigate&area=5`), choose **Locomotion**, then **sprint**. Follow a destination or pick a different machine. Open the parameter table for exact values. The [guide](P4_OWNERSHIP.md) explains why a token can lead to several states.

**Which characters could request a missing effect?** Open Resource use (`artifacts/Gameplay.html#view=investigate&area=9`) and choose **Weapon equipment**. Start **Open EDGEcore.cmd** to follow the full set of consumers. Select **selection** to restrict the results to the documented gameplay choices. [Evidence types](P4_CONSUMERS.md) explain what each link means.

**What happens when a vehicle weapon fires?** In Gameplay investigations (`artifacts/Gameplay.html#view=investigate&area=0&family=4`), inspect Panam's Panzer, its projectile and explosion. Switch to **Missing links** to see the difference between a missing record and a missing archive file. The [guide](P4_INVESTIGATIONS.md) explains exact source queries, script dispatch and alternate spellings.

**What can trigger an item effect?** Open Gameplay and scripts (`artifacts/Gameplay.html`). Try **Unequipped** and **Buff unknown** on the item trace. Switch to **Conditions** for equipment, fact, stat, difficulty and time examples. Double-click **Open EDGEcore.cmd**, choose **Gameplay & scripts**, then **Search indexes** to inspect any record or edit an input. Follow the [API examples](PHASE4.md) for the same evidence as JSON.

**Which variants could use a changed texture?** Open Resource selection (`artifacts/Selection.html#view=exit`) and filter by template ID or appearance name. Start **Open EDGEcore.cmd** and choose **Changed texture** in the material inspector for a live local query. Switch among applicable, possible, indirect and excluded paths. The [guide](SELECTION.md) includes API examples and coverage limits.

**What did the latest six checks establish?** Open Inside the game files (`artifacts/Phase3.html`), choose the stock build and select a card. Try **Compare copies** and search for `cyberware__03.mi`. Expand both records to see how equal filenames can point to different paths. **Save JSON** includes the current build and the fingerprints of the source reports. See the [six-study guide](PHASE3.md) for full results and reproducible queries.

**Which material does a character use?** Open Phase 3 investigations (`artifacts/Investigations.html`). Launch **Open EDGEcore.cmd**, select **Material inspector** and follow the [vendor example](IMPACT.md). Use the combined JSON (`planning/investigations.json`) to compare the whole-game passes.

**Where are the cover nodes?** Open the World Atlas (`artifacts/World.html`), choose **Cover** and select a cell. Start **Open EDGEcore.cmd** to open an example source. The [world guide](WORLD.md) follows a real cover point into its motion data and explains the build-specific JSON pages.

**Which exact field uses a file?** Open **Inspect structure** and select **Referring files**. Choose a source to jump to the field. A package byte is relative to its decoded buffer. Use the [structure guide](STRUCTURES.md) for object selection, name matching, JSON pages, offsets and the offline rebuild.

**What mentions the missing facial animations?** Open the [report](../REPORT.html). Expand the examples to see both vendor routes and the exact positions of the references. Open **Browse the scan by file type** to compare formats and versions. The report works directly from disk.

**Where are the other missing matches?** Open Unresolved.html (`artifacts/Unresolved.html`) on the scan computer. Search the missing names or type `service__vendor_ma.app` under **Mentioned by**. Expand either result to see the source, exact path and ID. Clear that filter to see all sources. The version filter compares the unmatched lists. An ID can leave a list if its mention disappears or if a matching file becomes available. **Changed counts** shows shared IDs with different totals for sources or mentions. A stable total can still hide changes to individual sources.

For any other resource, double-click **Open EDGEcore.cmd** in the EDGEdb folder. It starts a read-only service on this computer and opens a browser. Leave the command window open. Press Ctrl+C in that window when finished. The launcher uses published catalogs and does not initiate a game scan.

1. Choose the game version. Type `vendor appearance`, `3D models`, `animation set`, part of a filename or a numeric ID. Press Enter.
2. Pick a result. Read what the file type does, what the catalog found and which conclusions are still open. Friendly names usually come from filenames. **Technical details** shows the basis of the description, the exact ID and candidate names.
3. Choose **Missing · Mantis blade facial animation** in the shortcuts. Follow **Vendor appearance options** and then **Vendor character template**. Each step opens the relevant file. **Show evidence** records the position of the original reference.
4. Choose **Scan coverage** to see readable headers, empty lists and other formats. Choose **Save explanation** for a local text report. It includes the pages of links already opened. A partial list means more pages are available in the explorer or query interface.
5. Switch between 2.5 and 2.51 and open the same ID again. Compare its **Referring files** and **Show evidence** results. Keep the game version with every exported route.

A reference means a file entry mentions another resource. The game might never follow it. A blank list can mean EDGEdb has not read the relevant part of a file. A missing file means the scanned archive tables contained no matching entry. None of these results alone justify deleting a binding.

## Find a path between two resources

Start in either stock catalog with **Missing · Mantis blade facial animation**. Choose **Find paths** and search for `service__vendor_ma.ent`. Select the vendor template. Use **Trace back to referring files** with **Max steps** set to 1 and choose **Trace paths**. The first step finds no direct connection. Choose **Continue to 2 steps** to reveal one path through the vendor appearance and another through the mechanic appearance. Both are real references. Activation remains unknown.

- **Show evidence** gives the source, target, file copy and exact location for each step. The arrows point from the file declaring the reference to its target, including when reading a route backwards.
- **Links per page** limits work. The explorer checks up to 500 links and returns at most 10 paths per request by default. Continue to check another page. A step limit offers the next depth, up to 64. A partial result can hide other paths.
- **Cancel** stops the in-flight request. The last completed page is still available. Closing and reopening the dialog for that same inspection keeps completed pages. Changing the starting resource, destination, direction, step setting or scenario starts a fresh search.
- **Save paths** downloads the accumulated routes, conditions and evidence. If more work is possible, the final line contains JSON for the next request. Save before changing resource or closing the tab to retain that continuation.
- **Find paths** follows stored references. Activation during play remains unknown.

## Command line

Use PowerShell in the EDGEdb directory. The core uses the Python standard library. Tests here used 64-bit Python 3.14 and SQLite 3.50.4. Start the local reader from the published catalogs with the following command.

```powershell
python.exe -m edgedb serve --open --port 8765
```

The following examples use the two published local catalogs. The output of `explain` and `paths --text` is a readable report. The other query commands emit JSON.

```powershell
python.exe -m edgedb catalogs
python.exe -m edgedb search stock25 "vendor appearance"
python.exe -m edgedb explain stock251 9562379042030747676
python.exe -m edgedb inspect stock25 6983223067121973451 --limit 200
python.exe -m edgedb paths stock251 9562379042030747676 16981794023684367237 --direction usedBy --depth 2 --text
python.exe -m edgedb compare stock25 stock251
```

### Resume a saved search

PowerShell can capture a partial JSON page and continue in a fresh process. This example deliberately stops after one step.

```powershell
$route = @('paths','stock251','9562379042030747676','16981794023684367237','--direction','usedBy')
$page = python.exe -m edgedb @route --depth 1 | ConvertFrom-Json
python.exe -m edgedb @route --depth 2 --continuation $page.nextCursor --text
```

To resume from the explorer’s partial text export, replace the example filename below. The last line already contains the required next depth. The new page contains only additional routes. Keep the earlier pages with the new result.

```powershell
$saved = Get-Content -LiteralPath '.\saved-paths.txt' -Tail 1 | ConvertFrom-Json
$route = @('paths',$saved.catalog,$saved.start,$saved.end,'--direction',$saved.direction,
           '--depth',$saved.depth,'--continuation',$saved.continuation,'--text')
if ($saved.scenario) { $route += @('--scenario',$saved.scenario) }
if ($saved.applicable) { $route += '--applicable' }
python.exe -m edgedb @route
```

During a CLI path search, Ctrl+C requests cancellation and prints the partial page with its cursor before exiting with code 130. Set `--timeout-ms` for a cooperative time budget per page. The default is 2,000 ms.

## Rebuilding a catalog

Use a Windows game root matching one of the two entries in the [game register](../edgedb/game-builds.json). Each requires all 32 named content archives, 25 expansion archives and three gameplay caches. The caches are `r6/cache/final.redscripts`, `r6/cache/tweakdb.bin` and `r6/cache/tweakdb_ep1.bin`. Choosing the base cache for a gameplay query still requires the complete registered source when rebuilding.

| Published catalog | Game release | Executable file version | GOG build ID |
|---|---|---|---|
| `stock25` | 2.5 | `3.0.5813403` | `60152385347545148` |
| `stock251` | 2.51 | `3.0.5832351` | `60276269017283646` |

The scanner verifies each named file’s size and full SHA-256 against the local register. It rejects unsupported versions, absent files, redirected inputs and mismatched bytes. Files outside that list do not contribute to the scan. These checks establish agreement with the reviewed inputs. They do not authenticate a publisher signature.

Set `$root` to the matching installation directory. The temporary catalog name `trial` keeps the two published results available. Scanning under another name leaves the game register unchanged.

```powershell
$root = 'D:\Games\Cyberpunk 2077'
$names = Join-Path $env:APPDATA 'EDGEkit\User\globalStorage\edgemodders.redcode-cyberpunk\bridge\0.24.0\WolvenKit.Common.dll'
python.exe -m edgedb scan trial $root --names $names
python.exe -m edgedb deepen trial $root
```

- Omit `--names $names` for an ID-only inventory. To add depot spellings, use the registered `WolvenKit.Common.dll` with the exact reviewed SHA-256. Check the path in the example against your local installation. A dictionary supplies candidate names only.
- `scan` reads the archive tables and publishes an inventory. Its optional `--header` accepts up to 32 unambiguous IDs or paths for a small test. `deepen` uses the published inventory for this build, checks every archive entry and publishes a new catalog after validation. It also works from an earlier partial or full header catalog. The old generation stays available until publication succeeds.
- The reader recognizes CR2W versions 191–195. It limits compressed and decoded resource segments to 64 MiB each and uses the fingerprinted local Windows x64 decoder for compressed segments. It reads supported media tables separately. For ordinary audio, video and language data it identifies the format by signature.
- To pause, add `--pause-after 2` to either command. Repeat that command without the option to resume. Ctrl+C also interrupts the worker. The full scan records progress every 2,048 files and at archive boundaries in `.local/deep`. Changed inputs require a matching inventory. The `scan --clean` option restarts inventory staging only.
- Allow space for the earlier snapshots, the work ledger, a fresh catalog and temporary SQLite indexes. The two current full catalogs alone occupy about 4.19 GB combined. A 2 GiB free-space check at checkpoints only tests the remaining reserve.
- The local service pins catalogs when it starts. Restart it to pick up new publications. Old generations stay under `.local` for reproducibility. Keep that directory private. The stored archive digest is metadata. It is not an independent check of extracted contents.

## Query contract 0.1

Use the loopback address printed by `serve`. The service accepts read-only GETs from this machine. It provides no file browser, game controls or configuration endpoint. Each request accepts one value per parameter.

| Route | Required parameters | Optional parameters |
|---|---|---|
| `/api/catalogs` | None | None |
| `/api/impact` | `catalog`, `key` | `group`, `name`, `sid`, `ordinal`, `chunk`, `offset` |
| `/api/world` | `catalog`, `key` | `group`, `sid`, `ordinal`, `chunk`, `offset` |
| `/api/structure` | `catalog`, `key` | `sid`, `ordinal`, `chunk`, `q`, `offset`, `fieldOffset`, `byteOffset`, `compiledOffset` |
| `/api/bindings` | `catalog`, `key` | `cursor` |
| `/api/search` | `catalog` | `q`, `limit` |
| `/api/inspect` | `catalog`, `key` | `limit` |
| `/api/uses`, `/api/usedBy` | `catalog`, `key` | `cursor`, `limit` |
| `/api/paths` | `catalog`, `start`, `end` | `direction`, `depth`, `budget`, `limit`, `timeout_ms`, `continuation`, `applicable` |

The `inspect` result contains a `reading` object for displays and a `report` string for people, plus structured copies, references, source information, coverage and uncertainty. IDs remain strings in every client. Pass large unsigned IDs as strings even in JavaScript. The meaning of a given relationship stays tied to its snapshot. Reuse `nextCursor` only with the same snapshot, key and direction.

Search returns at most 200 results. Refine the query when clipped. An inspection returns the first 50 references each way by default. On stock catalogs, `totals` distinguishes all occurrences and distinct neighbors. `headerRows` shows the per-copy checks. A single file can appear in both the archive index and internal import list. The stored links retain their separate evidence.

Direct reference pages are capped at 200. Path searches have no 200-link cutoff. The CLI and API default to five steps, 1,000 checks, 25 results and a 2,000 ms time budget per request. Allowed ranges are 1–64 steps, 1–5,000 checks, 1–100 results and 1–30,000 ms. Paths are shortest first. `applicable=true` excludes proven-false branches while preserving unknowns.

| Response fields | Meaning |
|---|---|
| `paths`, `examined`, `cycles` | New paths, link checks and cycle closures on this page |
| `totalPaths`, `totalExamined`, `totalCycles` | Cumulative work including checks of earlier links when searching a longer path |
| `searchedFrom`, `traversal` | Actual starting end and direction. A busy first node can move the search to the other end. Results remain in requested order |
| `pending`, `cycleWitness` | Active branch, current step, count and example of branches that can extend, and the first cycle encountered |
| `truncated`, `limits` | A partial result and its reason. Possible reasons are budget, results, time, cancelled and depth |
| `nextCursor` | Opaque continuation tied to the catalog snapshot, endpoints, direction and query options. Pass it back as `continuation` |

After a depth stop, increase the depth. A partial page at the final 64-step boundary reports remaining branches with no cursor. Other partial pages can resume using different work budgets or page sizes. A completed search excludes paths only within the checked references and chosen rules. Stock `fieldCoverage` can say `separate-structure-index`. Use `/api/structure` to inspect the decoded fields behind the header.

## Verification and maintenance

These commands use the published [structure indexes](STRUCTURES.md), [world indexes and grid](WORLD.md). Build them first when changing snapshots.

```powershell
python.exe -m unittest discover -v
python.exe tools/benchmark.py
python.exe tools/calibrate.py --check
python.exe tools/check_structure_pilot.py --check
python.exe tools/trace_dispatch.py --check
python.exe tools/gaps.py
python.exe tools/check_phase2.py --check
python.exe tools/check_routes.py
python.exe tools/atlas.py
python.exe tools/check_world.py --check
# Requires the investigation indexes and reports described in IMPACT.md.
python.exe tools/traffic_view.py --render
python.exe tools/exceptions.py
python.exe tools/investigations.py
python.exe tools/investigations.py --check
python.exe tools/report.py
node.exe tools/build-roadmap.cjs
node.exe tools/check-readers.cjs --capture
node.exe tools/check-atlas.cjs
node.exe tools/check-impact.cjs
node.exe tools/check-investigations.cjs
node.exe tools/check-traffic.cjs
node.exe tools/check-exceptions.cjs
node.exe tools/check-world.cjs --capture
node.exe tools/check-explorer.cjs --stock --pilot --deep --capture
node.exe tools/build-roadmap.cjs --check
```

The game checks require both published catalogs named `stock25` and `stock251`. `calibrate.py --check` verifies the pinned inventories and reference controls against the calibration report (`planning/calibration.json`). `check_structure_pilot.py --check` independently reads the vendor template and appearance for both builds. `trace_dispatch.py --check` verifies the later script analysis. The gap generator writes a private HTML file and a JSON count and fingerprint record. The main report checks snapshots, totals, traces and the private report fingerprint. Keep the private HTML file under `artifacts` on the scan machine.

The browser checks use Node, Playwright and installed Chrome. The explorer check starts and stops its own loopback server. The readers check runs offline directly from the files. The roadmap generator uses Node 24 and marked 17.
