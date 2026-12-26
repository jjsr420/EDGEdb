# EDGEdb inputs and tool versions

Choose the smallest set of tools for the result you need. The versions in the last column identify the original build or the audit environment. Only the rows marked as pinned require those exact files.

| Task | Required inputs | Recorded versions |
| --- | --- | --- |
| Run the synthetic demo, read an existing SQLite catalog or [reproduce the P8 report](P8_REPRODUCTION.md) | Python 3.12+ with its standard library, including SQLite | Python 3.14.0, SQLite 3.50.4 |
| [Restore and verify the complete database](FULL_DATABASE.md) | Git, the [recovery-v1 backup](https://github.com/jjsr420/EDGEdb/releases/tag/recovery-v1), Python, a PostgreSQL server, `psql` and `pg_restore`. The source ZIP route also needs Node and the locked packages. | Python 3.14.0, PostgreSQL 18.3, Node.js 24.22.0 for the source route |
| Build the named SQLite graph from one game installation | Windows x64, 64-bit Python, one registered game profile, pinned `WolvenKit.Common.dll` and `kraken.dll` | REDbridge 0.24.0 distribution, WolvenKit 10.0.0 |
| Build the type and structural indexes | .NET 10 **SDK**, pinned `WolvenKit.Core.dll`, `WolvenKit.RED4.dll` and `kraken.dll` | SDK 10.0.302 |
| Run selected geometry, schema and gameplay studies | NumPy for [geometry](../tools/p3_geometry.py) and some follow-up studies. PowerShell 7 (`pwsh`) for [equipment reflection](../tools/selection_equipment_schema.ps1) and other helpers | NumPy 2.3.5, PowerShell 7.6.9 in the audit environment |
| Load or serve the [PostgreSQL explorer](../pg/README.md) | Node.js 24+ with built-in `node:sqlite`, a PostgreSQL database and the [pg lockfile](../pg/package-lock.json) packages | PostgreSQL 18.3 in the project notes. Node.js 24.22.0 and npm 11.19.1 during audit. Locked `pg` 8.23.1 and `pg-copy-streams` 7.0.0 |

## Identify your game files

Use an existing installation or a backup of a copy you own. The game root contains `archive`, `bin` and `r6`. Check the executable's **FileVersion** and, where available, the GOG build ID. The product version alone can say `2.5` for different releases.

| Catalog | GOG Windows release | GOG build ID | EXE file version | Total bytes in the 60 registered files |
| --- | --- | --- | --- | ---: |
| `stock25` | `2.5_RedModFix` | `60152385347545148` | `3.0.5813403` | 79,909,392,050 |
| `stock251` | `2.51` | `60276269017283646` | `3.0.5832351` | 79,918,925,680 |

The [profiles](../edgedb/game-builds.json) list 32 base archives, 25 Phantom Liberty archives and three files in `r6\cache` for each build. These are `final.redscripts`, `tweakdb.bin` and `tweakdb_ep1.bin`. The [scanner](../edgedb/stock.py) identifies the profile from executable metadata and verifies each selected file by size and SHA-256. Extra files and mod directories stay outside the catalog. An installation with different language archives, cache changes or another release can fail verification.

Run these examples from the repository root in PowerShell. Replace the example paths with actual local folders. One matching installation suffices for a single catalog.

```powershell
$env:EDGEDB_STOCK251_ROOT = 'D:\Games\Cyberpunk 2077'
$game = $env:EDGEDB_STOCK251_ROOT
(Get-Item -LiteralPath (Join-Path $game 'bin\x64\Cyberpunk2077.exe')).VersionInfo |
    Select-Object FileVersion, ProductVersion
$info = Join-Path $game 'goggame-1423049311.info'
if (Test-Path -LiteralPath $info) {
    (Get-Content -LiteralPath $info -Raw | ConvertFrom-Json).buildId
}
```

### How the original project retained 2.5_RedModFix

The project used a development copy made on December 2, 2026, before the December 4 release of 2.51. The contemporaneous comparison found 7,098 files totaling 77.03 GiB with matching relative paths and sizes. The copy included existing mods. Later, the catalog selected only the registered stock inputs and checked their hashes.

[The GOG audit](../tools/source_gog.py) matched installed product metadata to a cached public Windows build list. Plain `2.5` had build ID `60148683633405433`. The October 22 `2.5_RedModFix` entry had the ID in the table above and manifest `1832ea3a875f806203b92644e9edb617`. The name came from GOG. No EDGEdb download, rollback or REDmod patch produced that build. The records do not identify how the earlier original installation was delivered, and current availability from GOG is unverified.

If you only have 2.51, build `stock251`. To reproduce the older catalog, look for the matching build in an existing backup or your GOG library's available installers or versions. The later fresh-install comparison covered 2.51 only. The reference hashes measure agreement with local files, without publisher checksum attestation.

## Locate the REDbridge bundle

The original environment used EDGEkit 1.143.3 and REDcode 0.10.19. Look for REDcode's versioned runtime in an existing EDGEkit profile, or recover the matching bundle from an authorized backup. The project does not distribute the game or the runtime. A verified standalone download location for the historical bundle is unavailable here.

```powershell
$cache = Join-Path $env:APPDATA 'EDGEkit\User\globalStorage\edgemodders.redcode-cyberpunk\bridge'
Get-ChildItem -LiteralPath $cache -Directory
$env:EDGEDB_REDBRIDGE = Join-Path $cache '0.24.0'
$files = 'WolvenKit.Common.dll', 'WolvenKit.Core.dll', 'WolvenKit.RED4.dll', 'kraken.dll'
foreach ($file in $files) {
    Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $env:EDGEDB_REDBRIDGE $file)
}
```

For a relocated bundle, set `EDGEDB_REDBRIDGE` to its directory or the complete path to `REDbridge.exe`. Keep the companion files together. The [Python decoder](../edgedb/names.py) reads the embedded dictionary and loads the checked native decoder. It needs no running editor or bridge process. The [type reader](../tools/types/Program.cs) checks the two metadata assemblies against [these constants](../edgedb/types_index.py).

| Pinned file | Bytes | SHA-256 |
| --- | ---: | --- |
| `WolvenKit.Common.dll` | 16,662,528 | `c781d73e47d3a9a355bd51fae754fb10450c5ec4557097d8751b04137d311830` |
| `WolvenKit.Core.dll` | 89,088 | `b76752aa4a297b98382a35bb701a94d2bd57d3291f7cb5fb51cd42abb0fa47cc` |
| `WolvenKit.RED4.dll` | 12,552,704 | `63f26d57f0530de9c54382dbeca56ef540b289a12661a9b4e6cd621d1868a22f` |
| `kraken.dll` | 214,016 | `41827e9ce3b4e8a9f8743a6a71d7a893a8ed80b6266e1ecf02b62949ddc4e939` |

The three managed DLLs report file version `10.0.0.0` and product version `10.0.0-beta.1`. Their hashes also matched a later development bundle. The executable and other resources can differ between bundles. The optional [private bridge reader](../edgedb/bridge.py) and [texture preview](../edgedb/preview.py) use the executable, whose 0.24.0 runtime configuration targets `Microsoft.NETCore.App` 10.0. The preview has additional texture-library checks in `DECODER_FILES`.

## Verify before building

```powershell
python.exe -B -c "import sys, sqlite3, struct; print(sys.version, sqlite3.sqlite_version, struct.calcsize('P') * 8)"
python.exe -B tools/rebuild.py --game-root $game --catalog stock251 --check
```

The [check](../tools/rebuild.py) reads the 60 selected files and checks the scanner's dictionary and decoder without publishing a database. It does not check the optional type or texture libraries. A complete read is about 80 GB per game profile. For the older build, use its game folder and `--catalog stock25`.

[Input resolution](../edgedb/paths.py) accepts `EDGEDB_STOCK25_ROOT` and `EDGEDB_STOCK251_ROOT` for the two-build study tools. Set them before starting Python. The standalone scanner and rebuild commands take the game root explicitly. The rebuild and type commands accept `--bridge` ahead of `EDGEDB_REDBRIDGE`. Some older schema studies prefer a sibling `EDGEkit-dev/runtime/REDbridge` when no override is set. Explicit configuration keeps them on the same bundle.

`EDGEDB_FRESH_ROOT` selects the separate 2.51 input for follow-up studies. The historical source-comparison tools still check the identities of the original locations and saved receipts. Changing this variable cannot reproduce an earlier reinstall. The [structure generation](../tools/structures.py) includes the ordered catalog snapshots and the C# worker source hash. The portable worker now accepts a decoder path, so new generations can differ from the historical one. Keep each generation with the evidence built from it.

## Optional adapters and research tools

| Component | Version and scope |
| --- | --- |
| [MCP server](../pg/mcp.mjs) | Server 1.0.0 uses `@modelcontextprotocol/sdk` 1.32.3 and `zod` 4.6.7 from the pg lockfile. It calls the HTTP API at `EDGEDB_API_URL`, default `http://127.0.0.1:8787`. |
| [EDGEdatabase](../clients/edgedatabase/package.json) | Extension 0.1.1 uses the HTTP API. Its manifest specifies VS Code `^1.80.0` and Node `>=18`. Its [build lockfile](../clients/edgedatabase/package-lock.json) selects esbuild 0.21.5 and TypeScript 5.9.3. |
| [Older inspector](../clients/edgecore-inspector/package.json) | Version 0.1.0 targets VS Code `^1.85.0` and the Python service on port 8765. |
| Browser checks and roadmap rendering | [Playwright 1.66.1](../package-lock.json) runs Chrome checks. The audit machine used Chrome 159.0.8154.113. The [roadmap generator](../tools/build-roadmap.cjs) separately requires `marked`, pinned at 18.4.2 in the root lockfile. |
| Script and executable comparisons | REDmod SDK binaries reported product 2.5, file 2.5.0.0. Some comparisons use SDK source. MSVC `dumpbin` was used in static research. Version 14.51.36252.0 was available at audit time. The [cache reader](../tools/p4_scripts_reader.py) is Python. |
| P8 evidence | The original Windows observer identified itself as 1.0.0. Cyber Engine Tweaks 1.39.2 was setup tooling in a later session. The public report replay uses saved inputs and Python alone. |

The PostgreSQL path in this checkout is [Node ETL](../pg/etl.mjs). A separate historical Python migration used `psycopg2-binary` 2.9.12 in the audit environment and targeted a different schema. It is outside the explorer setup.
