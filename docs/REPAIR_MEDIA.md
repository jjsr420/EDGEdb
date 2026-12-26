# EDGEdb · Media directories and sound events

Machine report (`planning/repair-media.json`) · Original structural census (`planning/media-structure.json`)

The offline pass reads 877 physical files per build, covering all Bink videos, Wwise banks, ICU packages and Opus audio indexes in the pinned inventories. The original media ledger remains unchanged. The supplemental evidence has 610,302 rows in 2.5 and 610,335 in 2.51.

## How an event relates to sound

In both builds, the Wwise bank `depot:10724008520302239807` contains this example. Positions are byte offsets from the start of the resource.

1. Event **793905** at 14,076,201 holds action ID 425179846.
2. That action at 14,076,174 has target 92972820.
3. Sound 92972820 at 6,896,008 has source number 1064715529.
4. The separate audio index `depot:13202986303976309285` has a group at 1,871,720 for event 793905. Its sole entry is 1064715529.

There are **6,519 distinct events** with this direct numeric agreement in each build. The test allows at least one matching chain per event across the catalog. It does not simulate branch selection, bank loading or playback.

| Observation | 2.5 | 2.51 |
|---|---:|---:|
| Bank files | 204 | 204 |
| HIRC sections | 71 | 71 |
| Bounded hierarchy objects | 204,877 | 204,910 |
| Sound objects | 106,895 | 106,895 |
| Event objects | 23,634 | 23,634 |
| Distinct event IDs | 23,530 | 23,530 |
| Event action entries | 31,428 | 31,430 |

The reader walks each HIRC section by stored type, byte length and ID. Every event entry names an action object. Duplicate event IDs have identical action lists. Other object types retain their boundaries and numeric types. Only selected event, sound and action fields have been interpreted.

## Opus trailer

All 144,289 formerly opaque words parse into 20,638 groups of event ID, count and media numbers. Every group ID has a corresponding Wwise event. All 74,289 Opus index IDs occur in both the groups and Wwise sound source fields. 4,274 groups have zero entries.

Of 103,013 slots, 102,169 name indexed media, 637 store zero, and 207 carry 181 distinct nonzero numbers outside the index. Those 181 numbers have no match in the embedded bank media directories, numeric WEM basenames or sound source fields checked here. Their meaning remains unresolved. The report retains their full list. A numeric mismatch does not establish a missing physical file.

## Video and ICU

All 671 videos per build supply 384,585 strictly increasing frame intervals. Clearing the low flag bit yields a contiguous sequence from the end of the directory to the exact file size. Each maximum frame length equals the header value. 74,700 offsets carry the low flag. The two BIKi audio track records both record 48,000 Hz and flags 0x7000. Track words and the KB2j extension word remain numeric. No video or audio stream was decoded.

The ICU directory contains 200 named items across 11 formats, including 185 resource bundles. Each item's magic, header size, byte order, format tag and version fields were read independently. Item extents run up to the next directory entry and may include alignment. Locale contents remain unparsed.

## Reproduce and inspect

```powershell
python.exe tools/repair_media.py
python.exe tools/repair_media.py --check
python.exe -m unittest discover -s tests -p test_repair_media.py
python.exe tools/repair_media.py --cat stock251 --id 793905
python.exe tools/repair_media.py --cat stock25 --kind hirc --id 425179846
python.exe tools/repair_media.py --kind frame --key depot:2657702140675487026 --offset 100
python.exe tools/repair_media.py --kind icu
```

The check regenerates and compares every unit and physical host. The inspector reads `.local/structures/repair-media.sqlite` in pages of 100. Every row identifies the archive, ordinal, resource, offset and length. Use the row's kind to interpret its numeric columns.

| Kind | id | value | aux | info |
|---|---|---|---|---|
| hirc | Object ID | Object type | Action target or sound source | Event actions, action word or sound metadata |
| group | Event ID | Number of entries | Empty | Ordered numbers including zeros |
| frame | Zero-based frame number | Low flag | Index byte offset | Empty |
| track | Track ID | Sample rate | Flags | Raw word and companion offsets |
| icu | Entry index | Header length | Name byte offset | Name, format and versions |

Frame byte intervals refer to encoded payload. A track row points to the first track word, with the other two locations in its metadata. No payload data is exported.
