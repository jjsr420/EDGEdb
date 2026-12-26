# EDGEdb · Game source audit

Compare sources (`artifacts/Repairs.html#study=trust`) · Review file fingerprints (`planning/source-files.json`) · [Check a fresh installation](COMPARE_GAME_SOURCE.md)

**The four original folders are copies from one lineage.** Matching file fingerprints establish agreement at the time of the comparison. Any inherited change could be shared. The catalogs describe the selected game inputs. The subsequent [2.51 reinstall comparison](FRESH_INSTALL.md) matched all 60 inputs on different physical file identities. Publisher checksums and an independent 2.5 installation remain unavailable.

## Which inputs are allowed

| Catalog | GOG build | Executable version | Selected bytes |
|---|---|---|---:|
| stock25 | 2.5_RedModFix · 60152385347545148 | 3.0.5813403 | 79,909,392,050 |
| stock251 | 2.51 · 60276269017283646 | 3.0.5832351 | 79,918,925,680 |

Each build has 32 content archives, 25 expansion archives and [three caches](SOURCE_CACHES.md). The [registered build profiles](../edgedb/game-builds.json) specify relative paths, sizes and SHA-256 fingerprints. Only these files enter the game inventory. Unlisted files stay outside the graph and source studies, even if they sit in a selected directory. Mods are out of scope throughout EDGEdb. No other cache bundle or external override is a source of evidence.

The executable supplies version metadata. The registered WolvenKit dictionary supplies candidate names. Names must reproduce the stored numeric key. Neither a spelling nor a tool's successful lookup supplies a missing asset. A full scan, deep collection and publication each verify the selected file contents. The gate rejects unregistered builds, redirected file paths, unregistered dictionaries and differing game bytes. A new build needs its own reviewed inventory. The existing catalog stays in place if a check fails.

The GOG receipt (`planning/source-gog.json`) confirms expected paths for both builds. It supplies no publisher file checksums. Historical receipts (`planning/source-files.json`) cover 240 files across four locations. The two other 2.51 copies agreed with the selected 2.51 files in all 120 comparisons. The 2.5 build had no second complete copy among those folders. The 240-file history predates the reinstall. The separate new receipt (`planning/fresh-install-files.json`) records the 60 selected files read from the reused comparisonA folder.

## What recurs across builds

| Measure | 2.5 | 2.51 |
|---|---:|---:|
| Physical entries | 592,631 | 592,669 |
| Files requesting an unmatched import | 16,510 | 16,512 |
| Digest mismatches on those files | 0 | 0 |
| Unmatched import slots | 41,706 | 41,701 |
| Exact cross-build matches by requesting bytes, slot, byte position, flags and field list | 40,803 | 40,803 |
| Distinct unmatched IDs | 26,185 | 26,185 |
| Common IDs with a shared requester | 26,177 | 26,177 |
| Common IDs with an exact matching requester and slot | 25,898 | 25,898 |
| IDs unmatched only in this build | 8 | 8 |

The archive check (`planning/source-integrity.json`) found three video entries in each build that differ from their recorded archive digests. They share decoded content across builds. The [video inspection](TRACE_VIDEOS.md) checked all 384,585 frame boundaries per build. The cause of the digest differences is still unknown.

The 279 shared IDs without a byte-identical requester account for 732 slots per build. Of these IDs, 277 retain the same field path and field type on the same requesting resource. The other two move by one English lip-sync map row. The Misty dialogue entry moves from 922 to 923 and the MQ061 medical center entry moves from 619 to 620. Both retain their scene, preview, voice, animation array position and target. In **Source comparison**, filter the records by **Scene and voice** to see both entries. The local API returns field comparisons in `fieldMatches` for a single changed ID.

The 16 build-specific IDs fall into three groups. The original direct paths remain unresolved in their respective builds.

1. **Six sector IDs** each have a corresponding local file under a base path. Its entire decoded payload matches the EP1 file supplied by the other build. All 17 placements match across builds. The exact EP1 keys remain absent locally. No alias or automatic redirect was assumed.
2. **Five generated corpse appearances** are requested by identical entities and supplied only in 2.51. The earlier build has no complete payload match. Three component packages agree with other appearances, with differences elsewhere in the files. See [sector and appearance evidence](SOURCE_ALTERNATIVES.md).
3. **Five English animation requests** belong to two additional unnumbered `mq062` scenes in 2.51. No indexed caller, direct lip-sync map entry or scene-version link identifies either scene. The numbered scenes have five direct quest references in each build. Of 56 shared dialogue IDs, 28 have the same voice, 26 differ and two lack comparable voices. The scene evidence (`planning/source-scenes.json`) keeps these separate.

The [vendor reference trace](TRACE_DONOR.md) covers 12 missing paths. Two animation sets appear in ordinary external import slots. The other ten have different sources, including stored effect names.

## Archive and header evidence

`tools/check_phase2.py --check` recomputes Phase 2 (`planning/phase2.json`) without writing. The header import tables contain 8,225,919 CR2W import entries across both builds. They are not archive dependency rows:

| Row kind | 2.5 | 2.51 | Both builds |
|---|---:|---:|---:|
| Archive dependency rows (`edges` without a header label) | 856,777 | 856,912 | 1,713,689 |
| CR2W header import entries | 4,112,323 | 4,113,596 | 8,225,919 |
| — flag 0 | 856,777 | 856,912 | 1,713,689 |
| — flag 4 | 2,640,899 | 2,641,580 | 5,282,479 |
| — flag 8 (embedded rows) | 614,647 | 615,104 | 1,229,751 |
| Matching flag-0 rows | 856,777 | 856,912 | 1,713,689 |
| Unmatched dependencies or flag-0 imports | 0 | 0 | 0 |

The matching requires identical archive row, source, target and repeat occurrence. The other header entries remain recorded with their own flags and verbs; do not count both tables as new, independent relationships.

Two join traps are guarded by `tools/calibrate.py --check`:

- `sources.name` is `content/basegame_1_engine.archive`; profile keys are `archive/pc/content/basegame_1_engine.archive`. Calibration checks this prefix mapping for all 57 registered archives per build.
- `names` counts differ by meaning: 1,580,408 / 1,580,909 rows, 1,194,299 / 1,194,787 distinct keys, and 553,465 / 553,496 provider IDs matched to a file name out of 553,470 / 553,511 provider IDs. `names` holds candidate spellings, not one row per provider.

## Verification modes

Run from the project root after the selected sources are stable.

| Command | What it checks |
|---|---|
| `python.exe tools/check_sources.py` | Seven published source studies, all 240 recorded fingerprints against the build profiles and current inventory and file metadata for 120 selected files. The peer, GOG and SDK receipts are historical. |
| `python.exe tools/check_sources.py --rehash-selected` | Also rereads and hashes the 120 selected files. |
| `python.exe tools/check_sources.py --live-peers` | Requires both historical peer folders, GOG and SDK inputs for a live comparison of the original set. |
| `python.exe tools/check_sources.py --rehash` | Requires all four original roots and hashes all 240 files again. |

Use the [separate comparison tool](COMPARE_GAME_SOURCE.md) for a fresh installation. It reports differences without rewriting the fingerprints or switching catalogs. If the version differs, compare that build separately. A file mismatch alone cannot explain its cause.

!EDGE source reader (`artifacts/source-review.png`)
