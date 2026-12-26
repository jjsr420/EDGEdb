# Inside a game resource

Open the [offline report](../REPORT.html) and expand the root-class table to compare the two stock builds. The explorer (`Open%20EDGEdb.cmd`) runs on this computer. Use **Inspect structure** on a search result to read its current page. See the vendor example (`artifacts/structure-stock251.png`).

For streaming sectors and compiled smart objects, use the [world guide](WORLD.md) and atlas (`artifacts/World.html`). The generic structure reader preserves its original partial ranges. The world reader adds separate coverage for those ranges and the placement buffers.

## A route you can verify

1. Choose the vendor character template in either catalog. It has one outer object, 410 field records, 86 appearance choices and one buffer. The buffer carries 348 compiled objects.
2. In **Stored fields**, open `appearances[0].appearanceResource`. Its target is `service__vendor_ma.app`. The adjacent `appearanceName` is `vendor_ma_05`. The public name on the template is `vendors_ma_vendor_ma_05`.
3. Inspect the appearance resource. Search the objects for `vendor_ma_05`. It is object 97, the fifth appearance definition. The first is `vendor_ma_01`. The template also has one choice in a different appearance file. Matching by position would be unreliable.
4. Open **Referring files** and choose a source to return to the field. **Copy link** preserves the location. **Save text** and **Save JSON** export this page. Follow the page controls for additional rows.

## Read the same evidence from code

Run these commands in the EDGEdb directory. Both `stock25` and `stock251` are local catalog names. All commands below use the private indexes without opening the installed game.

```powershell
python -m edgedb catalogs
python -m edgedb structure stock251 16981794023684367237 --text
python -m edgedb structure stock251 6983223067121973451 --chunk 97
python -m edgedb structure stock251 16981794023684367237 --field-offset 80 --compiled-offset 200
python -m edgedb variant stock251 16981794023684367237 vendors_ma_vendor_ma_05
python -m edgedb bindings stock251 6983223067121973451
python -m edgedb type stock251 'array:handle:entEntity'
```

For HTTP, start `python -m edgedb serve` and send GET requests to `http://127.0.0.1:8765/api/` with the operation name appended. Use `catalog` and `key` for every operation. Keys may be exact depot paths, decimal IDs or typed IDs. For `type`, supply a RED name or expression. Keep 64-bit IDs as strings. Every structural result carries its catalog snapshot. Type declarations instead identify the pinned editor assembly.

| Operation | How to continue |
|---|---|
| `structure` | Choose `sid` plus `ordinal` from `copies` when multiple providers exist. Use `q` to filter the object list. `offset` pages objects in groups of 60. `chunk` selects a zero-based object. `fieldOffset` pages 80 fields. `byteOffset` jumps to a field's starting byte. `compiledOffset` pages each compiled list by 200 independently. Continue using non-null `nextOffset`, `nextFieldOffset` and `nextCompiledOffset`. |
| `bindings` | Returns up to 50 referring fields per page. Supply the opaque `nextCursor` as `cursor` on the next call with the same key and snapshot. `package` distinguishes compiled references. The owner, object index and original field offset distinguish repeated names. |
| `variant` | Supply `name` exactly. A template choice must have a single matching target provider and a single matching internal name. Inspect `steps` for all candidates when a name is ambiguous. Missing, inherited or omitted selections receive no automatic first-row fallback. |
| `type` | Review a type’s parent classes, property owners, enumeration values, flag definitions and wrappers. A declaration does not prove that a particular file stores the field. |

A resource with multiple physical copies requires a choice. For example, `python -m edgedb structure stock251 539214763179621144` returns the copies. Add `--sid 34 --ordinal 1199 --field-offset 506240` to read the last fields in the 2.51 expansion copy. Those coordinates are specific to this snapshot.

## Reading the counts

- Each archive provider named in the [game register](../edgedb/game-builds.json) has a structural or container record in its corresponding snapshot. The 32 content archives and 25 expansion archives per build may contain repeated entries. Script and gameplay caches are [covered separately](PHASE4.md).
- A standard resource stores an export table of objects. A field count includes parent records, nested properties, array headers and individual elements. A large numeric array can instead have a bulk record with its location, stride, count and digest. A buffer descriptor carries the recorded CRC. Opaque fields and object tails retain offsets and SHA-256 fingerprints. A mapped outer layout can still refer to a buffer whose contents are unknown.
- A field points to an import slot within one physical file. Several fields can share that slot. Header entries, repeated field references and package imports measure different things. A reference can be mapped even when its target file is missing. **Find paths** still follows the Phase 2 graph. Use **Referring files** for the Phase 3 fields.
- CR2W field offsets start at zero in the decoded first segment. The class header’s parent value is preserved as recorded. Outer object, import and buffer links use zero-based indices. Embedded import slots belong to their original archive row. Compiled package buffer numbers preserve the one-based on-disk pointer. Package offsets are local to the decoded package. A compiled component is identified by provider, owner, buffer and object index, with a serialized ID where present.
- Object and package counts should be read separately. A root table ID and the ID stored on a component provide an internal check. The stock packages contain no independent authored arrays. Each build has 393 roots with zero table ID and no serialized component ID.
- The vendor check (`planning/structure-pilot.json`) reproduces 206 outer references and 437 compiled references in the two game files per build. The 643 physical locations reach 289 external paths. Fourteen locations request 12 targets with no matching archive entry, including the two facial animation sets.

  In the appearance resource, chunk 97 stores the Mantis blade reference at `resolvedDependencies[7]` and the blunt finisher reference at `resolvedDependencies[51]`. Their offsets are 33,582 and 33,670. In decoded buffer 10, object 2, the corresponding `animations.gameplay` entries point to the same IDs at offsets 3,840 and 4,458. Keep the outer and package offsets in their own coordinate systems.
- The media reader verifies container and section spans. Compressed sound, video frames and other unsupported contents remain opaque. Partial records describe known ranges and explicitly count unknown bytes.

## Rebuild and verify locally

Use Python 3.14, the .NET 10 SDK, both published Phase 2 snapshots and the pinned local REDbridge 0.24.0 files. First check both inventories against [the registered game builds](TOOLCHAIN.md). The structural worker checks each decoded segment against its published SHA-256 and loads only the recognized native decoder. The editor metadata reader uses the pinned assembly declarations. Choose local roots in the example below. The package builder reads them from the environment.

```powershell
$env:DOTNET_CLI_HOME = "$PWD\.local\structures\.dotnet"
$env:EDGEDB_STOCK251_ROOT = 'D:\Games\Stock251'
$env:EDGEDB_STOCK25_ROOT = 'D:\Games\Stock25'
$inputs = @('--input',"stock251=$env:EDGEDB_STOCK251_ROOT",'--input',"stock25=$env:EDGEDB_STOCK25_ROOT")
python tools/types/build.py
python tools/structures.py prepare @inputs
python tools/structures.py scan @inputs --jobs 5
python tools/structures.py publish @inputs
python tools/index_media.py --stock25 $env:EDGEDB_STOCK25_ROOT --stock251 $env:EDGEDB_STOCK251_ROOT
python tools/index_packages.py
python tools/index_packages.py --audit
python.exe tools/check_structure_pilot.py --check
python tools/check_structures.py --check
# Both --check commands compare saved evidence without writing. Omit --check only to regenerate.
# Continue with the world indexes and report in WORLD.md after these baseline checks.
python -m unittest discover -q
node tools/check-structures.cjs --capture
```

The browser check requires the local Playwright package and Chrome. The vendor check uses the published game catalogs, structural indexes and registered game sources. Stop on any build error. A completed shard has both a binary file and a final index file. Repeat the scan command to resume. Publication verifies each planned digest, row count and file length, reconciles against the two existing catalogs, checks SQLite integrity, then changes the generation pointer. A changed stock snapshot requires a new scan.

The machine-readable summaries are resource structures (`planning/structures.json`), container structures (`planning/media-structure.json`), compiled packages (`planning/packages.json`) and readback checks (`planning/structure-checks.json`). The full object maps and game-derived values remain local.
