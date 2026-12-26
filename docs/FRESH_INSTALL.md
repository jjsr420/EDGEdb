# EDGEdb · Fresh 2.51 comparison

Open the EDGE report (`artifacts/FreshInstall.html`) · Summary JSON (`planning/fresh-install.json`) · File receipt (`planning/fresh-install-files.json`) · All archive positions (`planning/fresh-imports.json`)

**The owner’s fresh installation reproduces the missing references.** The 57 approved archives and three gameplay caches in `D:\Games\Comparison251` match EDGEdb’s pinned 2.51 inputs byte for byte. They total 79,918,925,680 bytes. None of the 60 current file identities appears among the 240 recorded before the reinstall. EDGEdb found the same references in stock data without reading mod directories. The fingerprint comparison covers these 60 files only. It does not certify the publisher’s original distribution or every file in the folder.

## Start with the twelve assets

Inspect the twelve rows (`artifacts/FreshInstall.html#view=vendor`) · Fresh package evidence (`planning/fresh-donor.json`) · [Earlier comparison across builds](TRACE_DONOR.md)

All 41,390 compiled fields were found at the expected positions in 12,931 packages across 3,031 physical hosts. The three groups behave differently. Open a row for its original game path, component, import, offset and native evidence.

| Requested asset | Stored fields | What the inspected code can do |
|---|---:|---|
| [Cover action CSV](RE_COVER.md) | 1,985 | A controller can visit every table after obtaining an action database. An empty table result contributes nothing on the checked path. Smart objects have a separate motion database. |
| [Two facial animation sets](RE_FACIAL.md) | 21,864 | Unavailable keys drop out before priority is read. 21,847 fields have a supplied peer on the same list. The other 17 belong to Mantis Blade. |
| [Nine Kerenzikov effects](RE_DODGES.md) | 17,541 | Animation events select descriptors by label. The selected path is requested separately from placement data. A shared event ID alone cannot supply the effect. |

## What the rest of the comparison measures

| View | Result in the selected 2.51 data |
|---|---|
| Resources (`artifacts/FreshInstall.html#view=resources`) | Replayed 592,669 archive entries, including 467,695 CR2W first segments and 4,113,596 imports. Of 3,498,492 external positions, 41,701 refer to 26,185 IDs with no archive provider. Further physical checks cover 1,412 IDs with 67 in common. The union is **27,530 IDs**. |
| [Packaging flags](RE_IMPORT_FLAGS.md) | 35,437 missing positions are Soft and 6,264 Default. Default positions also occur in the archive dependency list. Count them once. |
| [Worlds](RE_WORLD_PATHS.md) | Every one of the 807 checked world slots has a compiled companion field. Night City and the main menu have supplied compiled worlds covering 698 slots. Both versions of the path lack a provider for the other 109 slots. |
| [English lip-sync](RE_LIPMAP.md) | The scene and voice selector can supply an English alternative for all examined bindings of 4,601 missing IDs, some bindings of 2,747, and none for 9,971. The test requires a matching loaded map. A nonzero mapped key can itself be missing. |
| [TweakDB](RE_RECORD_LOOKUP.md) | Both caches contain 57 links to 24 IDs absent from both record directories. Those IDs still own 1,277 fields in each edition. The base cache also has 434 targets listed in EP1. A field can be read directly while a typed record lookup returns an empty handle. |
| [Class fields](RE_CLASS_FIELDS.md) and [other IDs](RE_ORPHAN_GROUPS.md) | Five of the 24 fit class prefixes, including `RTDB.SquadFenceBase`. Of the other 19, thirteen have listed callers, one is reachable indirectly and five CPO targets have no listed route under these checks. |
| Video (`planning/fresh-videos.json`) | The same three digest discrepancies remain. All 42,795 checked extents passed the structural test. The reason for the discrepancy and actual playback are unresolved. |

A stored field, a possible request, a supplied file and a successful runtime load are separate observations. The counts above use different units. The video and TweakDB results do not add IDs to the resource union. EDGEdb retains each unresolved ID, including those with a plausible alternative.

The report uses the existing 2.51 snapshot and matching structural index. The executable was read as data. No live hooks, game launches, writes to the installation, settings changes, save access or deployments were used. No change was made to the active catalog.

## Does the game redirect the missing keys?

The [optional loader table](RE_REDIRECTS.md) comes from `base\censorship_swap_list.csv`. Testing both sides of every row against the 27,530 resource IDs leaves just two source matches, both billboard textures. Their shared destination is absent as well. None of the twelve original keys occurs in the table. This conclusion holds for all subsets of the 220 rows. It does not require reading user settings.

## Repeat the checks offline

Use PowerShell from EDGEdb with the recorded fresh installation, matching local indexes, and the same Windows Python environment. The first command streams the 60 files again. Omit `--rehash` for a comparison of the saved receipts and generated reader only. Each `--check` compares the result with its saved evidence.

```powershell
python.exe -B tools/fresh_report.py --check --rehash
python.exe -B tools/fresh_imports.py --check
python.exe -B tools/fresh_donor.py --check
python.exe -B tools/fresh_records.py 'D:\Games\Comparison251' --check
python.exe -B tools/fresh_videos.py --check
python.exe -B tools/re_cover.py --check
python.exe -B tools/re_facial.py --check
python.exe -B tools/re_dodges.py --check
python.exe -B tools/re_redirects.py --check
python.exe -B tools/re_record_lookup.py --check
python.exe -B tools/re_class_fields.py 'D:\Games\Comparison251' --check
python.exe -B tools/re_orphan_groups.py --check
python.exe -B tools/re_import_flags.py --check
python.exe -B tools/re_lipmap.py --check
python.exe -B tools/re_world_paths.py --check
```

Run `python.exe -B tools/fresh_report.py` to assemble the local reader and machine summary from the receipts. The summary pins each study by its file hash. The [reader test](../tools/check-fresh.cjs) uses local Playwright and installed Chrome in offline mode. It checks all eight views at widths from 320 to 1,440 pixels, including JSON exports and navigation. Preview the expanded cover row (`artifacts/fresh-install.png`).
