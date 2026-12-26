# Removing local identifiers from EDGEdb

[Full database setup](FULL_DATABASE.md) · [Inputs and versions](TOOLCHAIN.md) · [Release inventory](../pg/reference-tables.json)

For a new installation, [download the recovery-v1 release and restore or rebuild](FULL_DATABASE.md). The public files preserve the recorded study outcomes and omit local Windows account paths, device and file IDs, raw owner quotations, save inventory fingerprints and local save details. You do not need the original research workspace.

Use this guide when migrating an older kit, correcting local paths or preparing a new export. **Keep the original studies, earlier backups and unreviewed exports private.** Work on a separate copy. A PostgreSQL dump made from earlier inputs retains the earlier data.

## What changed

| Location | Fix | What stays intact |
| --- | --- | --- |
| `planning/p4-r1-lipsync-observation.json` and the original nested copy at `planning/p4-r1-observations/p4-r1-lipsync-map-selector.json` | Remove local save details. Use `%USERPROFILE%` for a retained generic profile path. Only the first file is an input to PostgreSQL. | The observation, verdict and session evidence |
| Planning documents, embedded classification proofs and P8 records | Remove original freeform owner quotations, local save details and fingerprints of save inventories from export copies. Check nested copies as well as the source document. | Recorded verdicts, labels, evidence scope and save comparison outcomes |
| Both stock catalogs, `sources.stamp` | Set the last two elements of each exported four-integer stamp to zero | File size, modification time, file hashes and stock identity |
| `repair-payloads.sqlite` → `done`, `source-files.sqlite` → `files`, `source-integrity.sqlite` → `checks` | Apply the same rule in the export copies | Study rows, comparisons, paths relative to the game and recorded results |
| Live probes, scripts and generated reports | Resolve the current user's directory at runtime. Use a placeholder in stored notes. | The original game and save files remain untouched. No probe is required to restore the database. |

The release covers 582 stamp rows across five SQLite inputs. The packer creates disposable copies and checks for residual identifiers in old SQLite pages. Compaction can change file sizes and checksums. The working catalogs must retain their actual receipts for local file-change detection. Keep the portable files separate from an active game scan.

## I have the previous source ZIP

To recreate the public database, [download the current source ZIP](FULL_DATABASE.md#choose-a-download) and use a new target. The steps below are for maintaining a separate copy of older research data. Correcting a path alone cannot establish that a local export matches the reviewed release.

Use PowerShell 7 in the updated repository root. These examples assume `D:\Work` exists and has room for extraction, repacking and temporary copies. Choose new output paths. Use the Python and Node versions in [the toolchain](TOOLCHAIN.md).

```powershell
$old = 'D:\Backups\previous\EDGEdb-full-inputs.zip'
$study = 'D:\Work\EDGEdb-inputs'
$new = 'D:\Work\EDGEdb-full-inputs.zip'
python -B tools/pack_database.py extract --archive $old --destination $study
```

If you have the existing research directory instead, close study writers and make a separate working copy. Set `$study` to that copy's root, containing `planning` and `.local`. Skip extraction.

### 1. Preview and correct the recorded path

```powershell
python -B tools/sanitize_publication.py --planning "$study\planning" --public
python -B tools/sanitize_publication.py --planning "$study\planning" --public --apply
python -B tools/sanitize_publication.py --planning "$study\planning" --public
```

The first run lists affected files without printing their contents. Review that list before running the second command, which applies changes and updates exact references to changed JSON file digests. Unrelated historical pins remain unchanged. The last run should give `"changed": []`. The tool covers top-level planning JSON, the known nested observation and the two catalog pointers.

Use `--public` on the export copy. It removes quoted instructions and observation notes, save slot numbers, save inventory fingerprints and the repeated details in event logs and P8 witnesses. It preserves technical outcomes, controls and predictions. Without `--public` the tool only corrects profile paths and matching digest references. Review any other free text, nested evidence and new studies separately before sharing.

The older Python classification viewer also checks individual study hashes. In the release, 11 of 26 sources match the historical hash directly. Ten use the renamed schema prefix, and five are redacted copies. For those 15 studies the [reader](../edgedb/classification.py) checks the exact study name and both hashes. A detail result identifies the revision under `evidenceProvenance`. If the reader reports changed evidence, restore the document and overlay from the matching ZIP. Keep the original study hashes in `classifications.json`. The PostgreSQL import uses the complete input manifest.

### 2. Repack and verify

```powershell
python -B tools/pack_database.py create --source $study --output $new
npm ci --prefix pg
python -B tools/rebuild.py --all --archive $new --check
```

The packer refuses remaining Windows profile prefixes. It sanitizes device and file IDs in temporary copies and creates a new manifest. After editing an extracted folder, the old `manifest.json` no longer describes it. Use the newly packed ZIP for the import. For a retained extracted copy, extract the new ZIP to a fresh folder.

A file-list mismatch means the inputs differ from this release. Compare the checkout, catalog snapshots, input names and content hashes. SQLite versions can produce different physical bytes during compaction. Use the matching release ZIP if available. Keep the verification checks enabled. A new, independent study needs a new reviewed reference.

### 3. Recreate PostgreSQL and check the result

Follow [Prepare the destination](FULL_DATABASE.md#prepare-the-destination) to create a new empty database, set the five connection variables and define `$pg`. Use that same terminal.

```powershell
python -B tools/rebuild.py --all --archive $new --scratch 'D:\Work' --pg-bin $pg
$report = Get-Content .local\recovery\verification.json -Raw | ConvertFrom-Json
$report.ok
$report.actual
$report.identityChecks
```

Expect `ok` to be true and every `flagged` count to be zero. The verifier checks 222 planning documents and 27,554 classification evidence rows for Windows profile paths, numbered save slots and the fields `ownerNote`, `verbatimOrder`, `savesBefore` and `savesAfter`. It also checks the following stamp columns.

| PostgreSQL table | Rows checked |
| --- | ---: |
| `public.edb_sources` | 114 |
| `s_repair_payloads.done` | 114 |
| `s_source_files.files` | 240 |
| `s_source_integrity.checks` | 114 |

The checks look for specific known patterns. Review any newly written free-text notes, screenshots or logs before sharing them. The tool cannot identify every possible name, account, token or personal detail.

## I have a previous PostgreSQL database or backup

### December 24 companion ZIP

Keep the original ZIP and its logs private. It contains an earlier database layout with extra copies of the catalog and source receipts. A check of the explorer's six locations alone misses these copies. To retain that layout, use the [sanitized 639-table release](FULL_DATABASE.md#companion-database-dump) in a new database. Use the matching `historical-v1` checkout and the historical verification command, not the 347-table reference.

In the historical release the same four stamp tables account for 582 rows. The two `edb_stock*_sources` copies add 114 rows and `edb_struct_repair_payloads_done` adds another 114. The two other legacy stamp tables, `edb_struct_source_files_files` and `edb_struct_source_integrity_checks`, are empty. All nine stamp columns and both document columns are checked. The historical export retains the original paths relative to the study directory and the earlier study names.

If a check fails, download the appropriate edition into a new directory, confirm the file checksum with `--check`, then restore into another empty UTF-8 database. Never attach the original ZIP to a public issue. Report the failed table names and counts without copying row values.

### Explorer database

A correction to the ZIP does not update a database or backup made earlier. Use the `recovery-v1` checkout and run `python -B tools/download_database.py --backup` for the matching `EDGEdb-complete.pgarchive`. [Restore it to an empty database](FULL_DATABASE.md#prepare-the-destination). A previous backup fails the new checksum check by design. Keep the expected digest unchanged.

To inspect an existing dedicated target, set the connection variables for that target and use a new report path. This comparison is read-only.

```powershell
python -B tools/verify_complete_database.py --reference pg/reference-tables.json --pg-bin $pg --output .local/recovery/previous-audit.json
(Get-Content .local/recovery/previous-audit.json -Raw | ConvertFrom-Json).identityChecks
```

For a flagged document, correct the JSON under `planning` and repack. For a flagged stamp, use the packer on an original, idle study folder. Rebuild into a fresh target. Once the new target passes, point `EDGEDB_PGDATABASE` at it and restart the API. Retire earlier copies under your own retention policy. Changing a document in PostgreSQL alone leaves prior copies in the ZIP, dumps and potentially older database pages.

## Fix a local path or a generated copy

To locate the current Windows login or machine name in a local research folder, run this optional check with ripgrep. It prints matching filenames only. Inspect each match in context. A short account name can also appear in unrelated game text.

```powershell
rg --hidden --no-ignore --files-with-matches --ignore-case --fixed-strings -e $env:USERNAME -e $env:COMPUTERNAME -g '!**/.git/**' -g '!**/node_modules/**' -g '!**/pgdata/**' -g '!*.sqlite*' -g '!*.pgarchive' -g '!*.zip' $study
```

* **Save directory.** Python code should use `Path.home() / 'Saved Games' / 'CD Projekt Red' / 'Cyberpunk 2077'`. Stored evidence may use `%USERPROFILE%` literally. PowerShell uses `$env:USERPROFILE`. Never create a fake user account to make an old path work.
* **Editor and tool paths.** Locate the runtime on the destination, then set `$env:EDGEDB_REDBRIDGE` or use `--bridge` for a game-folder build. Use `$env:APPDATA` for a per-user editor profile. Neither recovery method requires a decoder or an editor.
* **Generated HTML and local helpers.** Regenerate affected reports from corrected inputs, or replace the profile prefix in the generated text. Fix the template as well. For Node helpers use `require('node:os').homedir()` or `process.env.APPDATA`. Keep machine-specific caches, command logs, database directories and screenshots outside the kit.
* **Archived diagnostic logs.** Check database initialization text and user-role errors. Replace the operating-system account name with `[local-user]` in closed copies. Never edit a running server's data directory. Recompile corrected Python helpers with `python -m compileall -f tools` if their old bytecode still contains a literal path. Regenerated development caches can record the current machine's paths again.
* **Passwords.** Use `$env:EDGEDB_PGPASSWORD = Read-Host 'PostgreSQL password' -MaskInput` in PowerShell 7. Clear it after use with `Remove-Item Env:EDGEDB_PGPASSWORD`. Exclude shell transcripts and connection files from exports.
* **Saved evidence.** The P8 session IDs, checked outcomes and save comparison results support the historical study. Redacting the profile path does not require a new game session. Do not replace those results with synthetic observations.

The [recovery-v1 release](https://github.com/jjsr420/EDGEdb/releases/tag/recovery-v1) provides the public files. Keep your chosen download, tagged checkout, verification report and [checksums](../pg/publication.json) together. A newly generated local archive still needs its own privacy review.
