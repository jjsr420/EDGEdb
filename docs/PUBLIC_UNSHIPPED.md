# EDGEdb · Public unshipped-path cross-check

[Public source](https://github.com/VanStorm/Cyberpunk-Modding) · [Repair guide](REPAIRS.md) · Fresh imports (`planning/fresh-imports.json`) · [Classification guide](CLASSIFICATIONS.md)

**A public path database names 26,174 of the 26,185 missing external IDs in stock 2.51, with the same path strings as EDGEdb.** The comparison matches the 64-bit FNV-1a path hash and then checks the path text exactly. The owner requested this check on 2026-12-21.

This is an external cross-check, not stock game evidence. It does not change any provider, count, review state or scope rule, and it adds no game input to the [source allowlist](SOURCE_AUDIT.md).

## Source

| Item | Value |
| --- | --- |
| Repository | [VanStorm/Cyberpunk-Modding](https://github.com/VanStorm/Cyberpunk-Modding), `cyberpunk2077-resource-paths/cyberpunk2077-resource-paths.7z` |
| License | CC BY 4.0 |
| Archive size and SHA-256 | 37,477,478 bytes · `381e8c8cef85ecee860bfa3459a0e87bf6dc7a78283851bc9e5853262b709535` |
| Extracted database SHA-256 | `816c3f8f5eaf4038869a93617506e9dd05d3ad02a3bdf4ed180c16a258835c58` |
| Tables | `files_2310` 544,670 rows · `files_2500` 553,470 · `files_2510` 553,511 · `unshipped` 206,778 |
| Archive-index scans | 2.31 and 2.5 on 2026-11-03 · 2.51 on 2026-12-09 |

The public README says unshipped paths are valid paths that resolve by hash but that no shipped archive contains. It lists cut content, development-only assets, source assets and files renamed or merged before shipping. The top-level README quotes 206,780 unshipped paths; the published table holds 206,778 rows and is the source used here.

## Result for stock 2.51

`planning/fresh-imports.json` holds 26,185 `missing` entries with typed keys. Each `depot:` key equals the FNV-1a 64 hash of its candidate path. I looked up each hash (as signed 64-bit) in the public tables and compared path strings exactly.

| Kind | Missing IDs | In `unshipped` | Same path |
| --- | ---: | ---: | ---: |
| Animation sets (`.anims`) | 17,520 | 17,520 | 17,520 |
| Structured data (`.json`) | 5,460 | 5,460 | 5,460 |
| Textures (`.xbm`) | 1,577 | 1,577 | 1,577 |
| Models (`.mesh`) | 473 | 473 | 473 |
| Remaining types | 1,155 | 1,144 | 1,144 |
| **Total** | **26,185** | **26,174** | **26,174** |

- No matched path differs. All 26,174 path strings are identical.
- At check time, the table covered all 9,315 missing external IDs with the `explained` review state in `planning/classifications.json`, plus 12,180 of 12,184 `priority`, 4,027 of 4,027 `mixed` and 652 of 659 `unexplained` IDs. The 11 exceptions were 4 `priority` and 7 `unexplained`. Later studies can change these review states; the cross-check result does not depend on them.
- None of the 26,185 hashes is shipped in 2.51 or is an unresolved path row (`path IS NULL`) in any public version. The other unresolved path hashes in that database (50 in 2.31, 578 in 2.5 and 582 in 2.51) do not include any of the 26,185.

## The 11 exceptions

Five were shipped in 2.31 and/or 2.5 and are absent from 2.51. Six are absent from every public table, including 2.31. "Shipped" means the version table has this hash with a non-null path. "Absent" means no row in that version's table. None of the 11 is in `unshipped` or in any unresolved path row.

| Kind | ID | Path | 2.31 | 2.5 | 2.51 |
| --- | --- | --- | --- | --- | --- |
| `bk2` | `depot:10084013667498660883` | `base\movies\fullscreen\e3_2020_ending_montage\cp2077_e3_handson_demo_endingmontage_1080p.bk2` | shipped | absent | absent |
| `streamingsector_inplace` | `depot:11046533773606631805` | `base\worlds\03_night_city\_compiled\default\ep1\d1ad27992135d8cc.streamingsector_inplace` | absent | shipped | absent |
| `streamingsector_inplace` | `depot:13673159351179509952` | `base\worlds\03_night_city\_compiled\default\ep1\675c966dc58f43ac.streamingsector_inplace` | shipped | absent | absent |
| `streamingsector_inplace` | `depot:14712565954458588620` | `base\worlds\03_night_city\_compiled\default\ep1\d144c6371f8532ec.streamingsector_inplace` | absent | shipped | absent |
| `streamingsector_inplace` | `depot:15491055870935154950` | `base\worlds\03_night_city\_compiled\default\ep1\809806c99b5b4026.streamingsector_inplace` | shipped | shipped | absent |
| `res` | `depot:14751632667475621898` | `localmaterial_00000000[00000000].res` | absent | absent | absent |
| `res` | `depot:17139444718688822904` | `localmaterial_00000006[00000000].res` | absent | absent | absent |
| `res` | `depot:17663428224865527731` | `localmaterial_00000010[00000000].res` | absent | absent | absent |
| `res` | `depot:9287103211467750861` | `localmaterial_00000001[00000000].res` | absent | absent | absent |
| `res` | `depot:9562024890680603324` | `localmaterial_00000002[00000000].res` | absent | absent | absent |
| `tooltipslibrary_4k` | `depot:13065730423571689228` | `tooltipslibrary_4k` | absent | absent | absent |

### What the 2.31 data adds

- 2.31 ships 3 of the 11 IDs: the `.bk2` video and the sectors `675c966dc58f43ac` and `809806c99b5b4026`. The sector `809806c99b5b4026` also ships in 2.5.
- With 2.5 included, 5 of the 11 have a provider in an earlier build: 3 in 2.5 and 3 in 2.31, with one sector in both. These five are absent from 2.51. The three 2.5 providers agree with the existing other-build count in the [repair guide](REPAIRS.md).
- Compared with the 2.5 and 2.51 tables alone, the 2.31 table places 2 more of the 11 in an earlier shipped build: the `.bk2` video and sector `675c966dc58f43ac`.
- The 2.31 data does not resolve the six unlisted IDs. None has a row in `files_2310` (shipped or unresolved), and none is in `unshipped`. Five names look like generated local-material keys, and one has no extension.

## Limits

- The evidence is a third-party database, not a registered stock file. Counts, providers and review states in EDGEdb do not change.
- The 26,174 names confirm that an independent public project knows the same paths. They do not show why each file is absent or how the game handles a failed lookup.
- Absence from the public tables does not prove that an ID is invalid. A path can be constructed at runtime or can be missing from that project's collection.
- The public README lists several collection methods: CR2W import extraction, string scans, external lists and assisted name search. A path string there is not independent proof that a file existed in a shipped build.

## Reproduction

Download the public archive named above and unpack `cyberpunk2077-resource-paths.db`. The check follows the method above: hash each candidate path with FNV-1a 64 (lowercase text), convert the hash to signed int64, and compare the `unshipped` row text.

The session script `collaboration/buffy/crosscheck_public_paths.py --db <path-to-db>` repeats the comparison. It is a workspace file and is not in the handoff ZIP. It prints the FNV hash check, the totals by kind, the path differences, the review split from `planning/classifications.json` and every exception with its state in 2.31, 2.5 and 2.51. The source sizes, hashes and method details are also in the session note `collaboration/buffy/PUBLIC_UNSHIPPED.md`. The downloaded archive and database were deleted after the check.
