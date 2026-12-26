# EDGEdb · What missing paths can tell us

Per-ID evidence (`planning/evidence-patterns.json`) · [Replay tool](../tools/evidence_patterns.py) · Fresh import inventory (`planning/fresh-imports.json`)

**147 previously unspelled keys now have candidate paths that reproduce their exact depot IDs.** 82 come from metadata tests, including 79 eyebrow materials in Arif Iqbal's head mesh. Another 65 come from name-family tests built from supplied spellings, folders, labels and owner names. None of these paths has a supplied archive file. Actual load behavior remains unverified.

This stock 2.51 pass takes the union of 26,185 imported IDs and 1,412 physical gaps, with 67 overlaps. It checks all **27,530 distinct missing keys** against 553,511 supplied depot IDs, including 553,496 with verified spellings. Fifteen supplied IDs lack a name for these comparisons. All original gaps remain in the report.

## Recovering spellings from metadata

The starting evidence contains 26,970 exact path-to-ID matches and 560 unspelled keys. After these passes, 27,117 keys have at least one spelling that reproduces the ID. **413 remain unspelled.** Hash agreement alone cannot establish which spelling the author used.

The metadata and label tests alone:

| Missing group | Initially unspelled | Source labels tested | Newly matched | Still unspelled |
| --- | ---: | ---: | ---: | ---: |
| Placement origins | 316 | 175 | 0 | 316 |
| Meshes | 9 | 0 | 0 | 9 |
| Material parents | 103 | 103 | 82 | 21 |
| Gameplay assets | 132 | 132 | 0 | 132 |
| **Total** | **560** | **410** | **82** | **478** |

A second pass tests name families for the 478 keys still unspelled after the metadata tests. It finds 65 more spellings:

| Missing group | Unspelled after metadata tests | Family matches | Still unspelled |
| --- | ---: | ---: | ---: |
| Placement origins | 316 | 37 | 279 |
| Meshes | 9 | 0 | 9 |
| Material parents | 21 | 17 | 4 |
| Gameplay assets | 132 | 11 | 121 |
| **Total** | **478** | **65** | **413** |

**A worked example.** In `heb_001_ma_b__arif_iqbal.mesh`, material block 100068 stores the `blonde_01` parent at byte 34,455. The supplied `eyebrows_wa_01_blonde.mi` has key `depot:3088746109321569052`. Changing only the filename's body token gives `eyebrows_ma_01_blonde.mi`. That full path reproduces the stored missing key `depot:8100561727238214562`. The mesh's separate material label confirms the color and number.

The checker changed one `wa`, `ma`, `pwa` or `pma` token at a time across relevant supplied filenames and directory names. Of 34,087 trials, 79 matched an unspelled key. Each match agrees with an independent label, parent key, material owner and byte position. The other 12 slots in the same mesh explicitly use supplied `wa` files, including `brown_01`, each of the eight color slots numbered 11, `default`, `arif_iqbal` and `kojima`. This provides a control against treating the tokens as interchangeable. These results establish no automatic retry or compatible replacement.

Three more material spellings come from the label and directory test.

| Depot ID | Candidate filename | Directory evidence |
| --- | --- | --- |
| `13542893816130167108` | `ml_int_nkt_jp_apartment_a_01_pebbles.mi` | Mesh's textures directory |
| `7424318527477918961` | `mi_int_ent_apartment_a_default.mi` | Mesh's textures directory |
| `7778198090532488501` | `hologram_beam.mi` | A supplied file with the same stem in the hologram directory |

This test combined at most 12 distinct source labels per key with local folders, up to 24 observed same-stem directories per label and the 24 most frequent directories for each relevant extension and group. The report retains the evidence source, sample labels, trial count and any exact matches. Across the 410 unspelled IDs with usable labels the code tested 98,751 combinations. Another 150 lack a usable label in this metadata. For controls, it removed the target's own contribution to the directory frequency and repeated the test on already named entries. It recovered 64 of 425 probed placements, 2 of 32 material parents and 5 of 43 gameplay assets. This limited recall is one reason to preserve all misses.

## English animation paths

For 17,319 IDs the checker moves the `lipsync\en` portion to `base\localization\en-us\lipsync`, retains the original content root underneath it and separately tests removing a `versions\<build>` directory. The raw rewrite reaches 7,354 supplied IDs. Removing the version component where present increases that to **12,992**. A negative control that prepends the English prefix while keeping the old language directory reaches zero.

| Primary evidence, counted once per ID | IDs |
| --- | ---: |
| Direct scene and voice match with supplied target | 7,348 |
| Direct scene and voice match with missing target | 2 |
| Recorded scene revision with supplied match, no direct match | 5,630 |
| Normalized scene and voice match without a confirmed revision or direct match | 7 |
| Supplied path alone | 7 |
| Same English folder with other actor names | 3,339 |
| No named set in the projected folder | 986 |

The map checks independently join actor scene keys and voice tags to English table rows. The checker compares every positive destination with the path projection. An additional check normalizes the **owner scene** before matching its voice. This verifies 8,384 normalized scene matches, 2,747 of which also have direct mappings. Of the 8,384, the indexed revision comparison confirms 8,354. The remaining 30 split into 23 with a direct match elsewhere and seven without. The JSON preserves the overlapping `direct`, `normalizedScene` and `revision` indicators. A normalized scene's mapping gives comparison evidence only.

Of 12,992 supplied projections, 12,805 reuse a filename found in multiple places. Even among projected targets with no supplied file, 4,131 share a filename with a supplied file elsewhere. This rules out relying on the actor filename by itself.

## Other names and variants

The remaining 9,651 named paths have no original English actor rewrite. Tests cover content roots, numeric proxy folders, path tails, extensions, editor tags, separators, number tokens, side and body tokens and localization. They found 254 IDs with one match on the leading filename or location pattern, 68 with multiple matches on that pattern, 125 led by another extension and 140 led by another locale. For 9,064 IDs none of the tested relations yielded a supplied name.

For example, the missing `pasted__ml_tank_industrial_large_a_bits_masksset.mlmask` has a same-directory peer after removing the pasted prefix. The Shion `ml_v_sport2_mizutani_shion__ext01.mlsetup` name has a supplied peer with one underscore before `ext01`. Eight IDs have at least one peer after changing only the numeric proxy directory.

For localization, 138 language peers involve non-subtitle JSON. The only two subtitle paths with other-locale matches are the base and expansion `db-db\subtitles\subtitles.json` indexes. The other 5,320 subtitle names have no match under these tests. Locale matches preserve the relative path and content root. The same-language relocation test also preserves the locale.

In each row, `pattern` selects the first matching rule in the published `patterns` order. `hits` counts every applicable rule, `examples` shows up to two leading matches in key order and `distinctPeers` counts the union. Across all tests 218 IDs have multiple supplied peers, including six with one match on the leading rule. Those counts measure naming ambiguity. They do not establish runtime selection, asset equivalence, or a file move.

## Replay

Run from the EDGEdb directory using the pinned stock catalog, repair indexes, material index and local reports. This pass reads the source reports listed in `sources` independently of the classifications reader and animation report. It never launches the game or changes the catalog.

```powershell
python.exe -B tools/evidence_patterns.py --check
python.exe -B -m unittest discover -s tests -p test_evidence_patterns.py
```

The first command compares the full UTF-8 output byte for byte. Omit `--check` to regenerate only the evidence JSON. The tests check path boundaries, token matching, full ID coverage and the keys of every displayed candidate.
