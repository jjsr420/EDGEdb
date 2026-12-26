# EDGEdb · How much can the stored scripts tell us about a call?

Interface controllers (`artifacts/Repairs.html#study=widgets`) · Other classes (`artifacts/Repairs.html#study=calls`) · Receiver inputs (`artifacts/Repairs.html#study=writes`) · [Original template study](REPAIR_SCRIPTS.md)

Of the original **2,160 open call sites per build**, the template study provided conditional examples for 722. A controller or another recorded class supplies a further 233 examples. That leaves 1,205 sites without this level of evidence. The active receiver remains unknown at runtime.

A class example answers which implementations would be eligible **if** a call ran on that class. A site can have several examples. Combining their implementation sets can recover every original option even if an individual example narrows the list. EDGEdb retains the original alternatives.

| Conditional evidence | Additional sites | Smaller combined set | One observed implementation |
|---|---:|---:|---:|
| Ink controller (`planning/resolve-widgets.json`) | 170 | 48 | 6 |
| Construction and stored classes (`planning/resolve-calls.json`) | 63 | 33 | 18 |
| Total across these two passes | 233 | 81 | 24 |

## Inspect the same interface in two forms

The widget reader examines 1,702 widget files per build. The embedded layout contains 5,554 items in 2.5 and 5,555 in 2.51. A compiled copy exists for 5,505 and 5,506 respectively. Each side is read independently. The reader follows the controller handles from the library entry, retaining the source file, library item, compiled buffer, object, pointer location and class. A stored class is only eligible for these call examples when supported by both forms.

The reachable class sets agree for 5,497 / 5,498 paired items. Eight more in each build have additional compiled classes. Forty-nine lack a compiled copy. The comparison exposes these cases separately. For each of the 170 script sites, the reader shows the controller, supporting item and eligible declarations. It cannot establish which instance receives an event.

## Inspect other receiver classes

The next pass checks 5,419 creation instructions, 7,964 direct AI handles from 259 behavior files, 136 state rows, and 12,366 / 12,404 prerequisite records. It looks for an explicitly named class compatible with the enclosing method and follows the nearest applicable method declaration. Of the 63 new examples, 29 come from construction instructions, 21 from AI handles, nine from states and four from prerequisites. All 63 have support in both gameplay editions. Native selection, timing and object lifetime remain unobserved.

## Distinguish an input from the last write

Receiver inputs (`planning/resolve-writes.json`) includes all 1,205 outstanding sites. Of these, 791 use symbols for local variables, parameters or fields. The others are implicit receivers, call results, array elements and casts. Exact field symbols, earlier local assignments and compatible argument positions supply 741 candidate inputs across 104 sites.

| Receiver source | Inspected | Typed lead |
|---|---:|---:|
| Local | 329 | 5 |
| Parameter | 183 | 16 |
| Field | 162 | 30 |
| Scoped field | 117 | 53 |

The input sets narrow 92 of these 104 and give one implementation for 41. None of the 104 is counted as resolved. Another instance may own a field, an assignment may be skipped, and the value may change again before use. There are 1,101 sites without a typed lead. A stronger claim requires evidence about object identity, branch reachability and the last assignment that actually reaches the call.

## Reproduce

```powershell
python.exe -m edgedb repairs stock251 widgets --q ComputerInkGameController --limit 1
python.exe -m edgedb repairs stock251 widgets --kind different
python.exe -m edgedb repairs stock25 study --kind writes
python.exe tools/resolve_widgets.py --check
python.exe tools/resolve_calls.py --check
python.exe tools/resolve_writes.py --check
```

The commands use the pinned script, package and gameplay indexes. Run the same three tools in order without `--check` to regenerate the studies. The widget check uses the collected layout data. The [cache audit](SOURCE_CACHES.md) documents both registered script files and their SDK comparisons.
