# Removing local identifiers from EDGEdb

[Full database setup](FULL_DATABASE.md) · [Inputs and versions](TOOLCHAIN.md) · [Release inventory](../pg/reference-tables.json)

A new installation needs the study results. It never needs the original Windows account, the original save directory or the original disk and file IDs. For a current recovery kit, use [the normal restore or rebuild](FULL_DATABASE.md). The changes below are already included. Use this guide when migrating an older kit, correcting local paths or preparing a new export.

## What changed

| Location | Fix | What stays intact |
| --- | --- | --- |
| `planning/p4-r1-lipsync-observation.json` and the original nested copy at `planning/p4-r1-observations/p4-r1-lipsync-map-selector.json` | Replace the Windows account prefix in `savesNote` with `%USERPROFILE%`. Only the first file is an input to PostgreSQL. | The backup note, observation, verdict and session evidence |
| Both stock catalogs, `sources.stamp` | Set the last two elements of each exported four-integer stamp to zero | File size, modification time, file hashes and stock identity |
| `repair-payloads.sqlite` → `done`, `source-files.sqlite` → `files`, `source-integrity.sqlite` → `checks` | Apply the same rule in the export copies | Study rows, comparisons, paths relative to the game and recorded results |
| Live probes, scripts and generated reports | Resolve the current user's directory at runtime. Use a placeholder in stored notes. | The original game and save files remain untouched. No probe is required to restore the database. |

The release covers 582 stamp rows across five SQLite inputs. The packer creates disposable copies and checks for residual identifiers in old SQLite pages. Compaction can change file sizes and checksums. The working catalogs must retain their actual receipts for local file-change detection. Keep the portable files separate from an active game scan.

## I have the previous source ZIP

Use PowerShell 7 in the updated repository root. These examples assume `D:\Work` exists and has room for extraction, repacking and temporary copies. Choose new output paths. Use the Python and Node versions in [the toolchain](TOOLCHAIN.md).

```powershell
$old = 'D:\Backups\previous\EDGEdb-full-inputs.zip'
$study = 'D:\Work\EDGEdb-inputs'
$new = 'D:\Work\EDGEdb-full-inputs.zip'
python -B tools/pack_database.py extract --archive $old --destination $study
```

If you have the existing research directory instead, set `$study` to its root, containing `planning` and `.local`. Close study writers. Skip extraction.

### 1. Preview and correct the recorded path

```powershell
python -B tools/sanitize_publication.py --planning "$study\planning"
python -B tools/sanitize_publication.py --planning "$study\planning" --apply
python -B tools/sanitize_publication.py --planning "$study\planning"
```

The first run lists affected files without printing their contents. The second rewrites the matching prefixes and exact references to changed JSON file digests. Unrelated historical pins remain unchanged. The last run should give `"changed": []`. The tool covers top-level planning JSON, the known nested observation and the two catalog pointers. It does not scan the entire computer.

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

Expect `ok` to be true and every `flagged` count to be zero. The verifier checks Windows profile paths in 222 planning documents and 27,554 classification evidence rows. It also checks the following stamp columns.

| PostgreSQL table | Rows checked |
| --- | ---: |
| `public.edb_sources` | 114 |
| `s_repair_payloads.done` | 114 |
| `s_source_files.files` | 240 |
| `s_source_integrity.checks` | 114 |

The checks look for specific known patterns. Review any newly written free-text notes, screenshots or logs before sharing them. The tool cannot identify every possible name, account, token or personal detail.

## I have a previous PostgreSQL database or backup

A correction to the ZIP does not update a database or backup made earlier. The quickest migration uses the new `EDGEdb-complete.pgarchive` with its matching checkout. A previous backup fails the new checksum check by design. If only the older backup is available, obtain the matching redacted kit before using `--backup`. A new database can also be built with the corrected ZIP above. Do not replace the expected digest with the digest of an old file.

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

The repository contains the tools and reference fingerprints. The recovery archives are distributed separately. Keep the source ZIP, database backup, matching code, verification reports and checksum list together.
