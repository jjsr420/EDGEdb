# EDGEdb · Script and gameplay cache inputs

View the reader (`artifacts/Repairs.html#study=caches`) · Cache evidence (`planning/source-caches.json`) · [Source audit](SOURCE_AUDIT.md)

EDGEdb takes exactly three game caches from each registered build. The file name and SHA-256 must match the selected build profile. No other cache file supplies game data.

| Relative path | Use |
|---|---|
| `r6/cache/final.redscripts` | Compiled types and functions shared by both editions |
| `r6/cache/tweakdb.bin` | Base game records and flat values |
| `r6/cache/tweakdb_ep1.bin` | Expansion-inclusive records and flat values |

The [fresh 2.51 comparison](FRESH_INSTALL.md) verified all three cache fingerprints. Both gameplay caches were also read again (`planning/fresh-records.json`) to check record membership and stored fields.

## Compiled functions

| Quantity | 2.5 | 2.51 |
|---|---:|---:|
| Functions | 53,875 | 53,875 |
| Scripted | 38,864 | 38,865 |
| Native declarations | 15,011 | 15,010 |
| Matched local SDK source files | 2,112 | 2,112 |
| Functions attributed to unlisted sources | 0 | 0 |
| Remaining token misses | 0 | 0 |

The SDK comparison checks official source filenames and function tokens. The receipt preserves source descriptors, compiler-generated operators and casts, file fingerprints and coverage limits. A function signature says what a caller can request. The implementation and result of a native function remain unobserved.

The [record trace](TRACE_RECORDS.md) distinguishes absent rows from stored values. The [script comparison](TRACE_DISPATCH.md) gives the latest static target counts. The [condition review](RESOLVE_HANDLERS.md) describes cases requiring additional inputs.

## Verification boundary

The existing selections and their local comparison files share a copied installation history. The cache receipts bind these exact bytes to the indexed data. No local distributor file checksums were available. Agreement among copies cannot rule out an inherited change.

`python.exe tools/check_sources.py` checks the published cache receipt against the build inventory and checks current selected file metadata. Use `--rehash-selected` to reread all 120 selected files. The SDK comparison is historical unless the original SDK and comparison inputs are explicitly available for replay. See [the verification modes](SOURCE_AUDIT.md) and [the procedure for a new installation](COMPARE_GAME_SOURCE.md).
