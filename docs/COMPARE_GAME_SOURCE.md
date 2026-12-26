# EDGEdb · Compare a future game installation

[Comparison tool](../tools/compare_game_source.py) · [Build inventories](../edgedb/game-builds.json) · [Tests](../tests/test_compare_game_source.py)

**The original four local installations share one installation history.** Their agreement cannot serve as independent confirmation. The comparison tool refuses all four folders by default, including aliases that resolve to the same directory identity.

The [2.51 comparison](FRESH_INSTALL.md) at the former comparisonA path reproduced all 60 registered fingerprints. A separate path and identical file hashes cannot prove how that installation was obtained. Any assertion of a fresh installation needs independent installation records. The receipt (`planning/fresh-install-files.json`) preserves the distinction between byte identity and provenance.

## Command

The following examples use a hypothetical local folder on Windows. Run the tool from the EDGEdb root with the game folder that contains `bin`, `archive` and `r6`.

```powershell
python.exe tools/compare_game_source.py "D:\Fresh\Cyberpunk 2077"
python.exe tools/compare_game_source.py "D:\Fresh\Cyberpunk 2077" --expect-build 3.0.5832351 --json
```

The tool reads the version metadata of `bin/x64/Cyberpunk2077.exe` without running it. The detected executable version selects the inventory in `edgedb/game-builds.json`. The optional `--expect-build` argument requires an exact executable version. It cannot override a detected version or select another inventory. The build ID and release in the output describe the selected local profile.

### Reusing a former comparison folder

The historical `--reinstalled-in-place` mode is reserved for a completed reinstall in exactly the previous `comparisonA` or `comparisonB` folder. `EDGEDB_FRESH_ROOT` cannot change that gate. For a new independent folder, use the normal comparison above.

This mode permits only the exact two former comparison paths. Both active catalog directories remain excluded, even if the specified comparison folder shares a filesystem identity with an active catalog. The tool compares the directory identities before and after hashing. Redirects, file links and unsupported builds still cause refusal. For a separate folder, omit the flag.

A completed in-place comparison reports `directoryReused: true` and identifies the folder under `previousComparison`. A separate installation reports `false` and `null`, respectively. Reuse describes the directory only. The flag cannot establish that a reinstall took place, how it was performed or where its contents originated.

| Executable file version | Inventory release | Inventory build ID | Bytes across the 60 paths |
|---|---|---|---:|
| `3.0.5813403` | `2.5_RedModFix` | `60152385347545148` | 79,909,392,050 |
| `3.0.5832351` | `2.51` | `60276269017283646` | 79,918,925,680 |

The comparison reads 32 content archives, 25 EP1 archives, and the three cache files `final.redscripts`, `tweakdb.bin` and `tweakdb_ep1.bin`. Only listed paths are opened for hashing. The executable provides version metadata only. The tool never enumerates unrelated files, contacts a service, launches the game, installs anything or changes the catalog. It writes no report to disk.

## Results

The default output summarizes byte counts and lists any paths requiring attention. Interactive progress goes to standard error. With `--json`, standard output contains the complete result, including relative paths, expected sizes and SHA-256 values, and observed values for stable readable files. Root paths are omitted.

| Exit | Meaning |
|---:|---|
| 0 | All 60 selected files agree with the chosen inventory. |
| 1 | At least one selected file is missing, unreadable, changed during inspection, or has a different size or digest. |
| 2 | Comparison refused. Check the local folder, file version and path integrity. Active catalog roots, ineligible reused folders, unsupported versions, redirects, hard links and changed executables are rejected. |

The per-file statuses are `match`, `missing`, `differentSize`, `differentHash`, `unreadable` and `changed`. Each file contributes to one status. A size difference takes precedence over a digest difference. Hashing reads each stable file in full. Both `independentOriginVerified` and `publisherVerified` remain false even on a complete match.

The tool checks each required path component for redirects, including Windows junctions and other reparse points. It rejects hard-linked files, network paths and device prefixes. File identity, size, link count and modification time are checked around each read and again at the end. These checks can detect ordinary changes during a long scan. They cannot create an atomic filesystem snapshot. A mismatch establishes a difference from this build's local inventory. Its cause requires separate evidence.

## Offline tests

```powershell
python.exe -B -m unittest discover -s tests -p test_compare_game_source.py
```

The tests use the current inventories for their path lists and temporary synthetic payloads for content checks. They simulate executable metadata, extra links and reparse points, exercise all four default refusals and both eligible in-place folders, and verify that an alias of either active catalog is refused. They also cover missing files, equal-size changes, invalid inventories, interrupted reads and source changes. The tests do not open an installed game.
