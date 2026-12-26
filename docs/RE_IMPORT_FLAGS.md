# EDGEdb · Why two missing references can be packaged differently

All 26,185 targets and their controls (`planning/re-import-flags.json`) · [Offline verifier](../tools/re_import_flags.py) · [Scene events](TRACE_SCENES.md) · [Vendor references](TRACE_DONOR.md)

## What the encoding tells us

**In 2.51 the field type predicts whether the package lists a separate archive dependency.** If any field using an external import is a synchronous resource reference (`rRef`), that header slot has flag 0 and a corresponding RDAR dependency. If all its fields are asynchronous (`raRef`), it has flag 4 and no such entry. This holds across all 3,498,492 external import slots, including the ones with supplied files.

This explains why some references appear twice in a graph built from both formats. Counting the header record and the archive entry as two independent warnings would double count 6,264 missing uses. A Soft import can point to supplied data. A Default import can point to a missing file. The flags alone cannot decide whether a request runs, whether a resource is optional or whether a fallback exists.

## All physical positions in the selected 2.51 archives

| CR2W import | Supplied | Missing | Total | Missing share | RDAR dependency |
|---|---:|---:|---:|---:|---|
| Default · 0 | 850,648 | 6,264 | 856,912 | 0.731% | One per position |
| Soft · 4 | 2,606,143 | 35,437 | 2,641,580 | 1.342% | None |
| External total | 3,456,791 | 41,701 | 3,498,492 | 1.192% | 856,912 |

The verifier reads the flag names from the local SHA-256-pinned WolvenKit.RED4 library's `WolvenKit.RED4.Types.InternalEnums.EImportFlags` metadata. The external rows use only 0 and 4. The 615,104 embedded imports use 8, are local to their host and are excluded from external counts. One embedded slot has no decoded field binding. Every external position has at least one. The scan examines 9,664,484 field bindings across both categories. The names in the library are tooling evidence. The actual counts and field relationships come from the indexed game data.

## Where a single label would be misleading

| Reference pattern across external uses of the same ID | Supplied IDs | Missing IDs |
|---|---:|---:|
| Only Default | 25,107 | 1,955 |
| Only Soft | 356,453 | 24,194 |
| Both, depending on requester | 4,397 | 36 |

Thirty-five of the 36 mixed missing targets are animation sets. The last is `sparks_burst_constant.particle`. The field `particleSystem` uses `raRef:CParticleSystem` from a streaming sector twice and `rRef:CParticleSystem` from a world effect once for this target.

The same position can also have **two types of field**. That happens in 51,002 supplied Default slots and 31 missing Default slots. All 31 missing positions belong to workspots and cover 16 animation IDs. An animation field and a synchronous `finalAnimsets[].loadingHandles[]` entry point at the same import. The loading handle explains why checking just the first field of the pair can misclassify the slot. No automatic replacement was observed.

## Compare like fields

A control is a supplied reference with the same root class, field type, import flag and property path after replacing numeric array indexes with `[]`. For example, an animation in an unrelated property cannot count as a control for a scene lip-sync field. A control can establish that the field sometimes points to shipped content. It cannot establish that its particular target is interchangeable.

- 167 of 180 field patterns with missing uses have a supplied control elsewhere.
- Of 66,884 field uses of missing positions, 65,984 have such a control, including 35,287 with a control in the same physical requester.
- 26,091 missing IDs have at least one comparable supplied use. For 6,993 IDs the requester itself contains the comparison.
- The other 94 IDs have no supplied comparison under this definition. The 13 field patterns without a control account for 900 missing fields, including 805 `gsmGameDefinition.world` fields and 77 `worldEffect.particleSystem` fields.

| Field | Missing fields | Supplied fields | Missing fields with a same-file control |
|---|---:|---:|---:|
| Scene lip-sync animation set | 23,342 | 1 | 1 |
| Appearance resolved dependency | 21,037 | 699,535 | 21,022 |
| JSON subtitle file | 5,415 | 77,349 | 5,415 |
| Entity resolved dependency | 2,788 | 250,413 | 2,659 |
| Workspot loading handle | 35 | 80,121 | 22 |

The sole supplied direct scene lip-sync control is `pac_cvi_techstore_01.scene` in archive 10, row 56,069. At byte 12,015, array item 0 selects `civ_low_f_51_afam_40.anims`, ID `13760608060793465122`, supplied in archive 8, row 4,251. At byte 12,028 the next item selects `v.anims`, ID `6659711749663736072`, which lacks a physical provider. Both entries have flag 4. The extreme imbalance merits checking language maps and exact actor and event links before diagnosing a playback failure.

Both missing [vendor facial sets](TRACE_DONOR.md) use Soft exclusively in their 2,085 external positions. Their 21,854 typed field uses include 21,851 with a supplied control in the same physical requester. The cover CSV and nine dodge effects have no external CR2W import positions in this comparison. Their other references need separate evidence.

## Reproduce offline

```powershell
python.exe -B tools/re_import_flags.py --check
```

The verifier scans the pinned `stock251` SQLite catalog, the published structure pages and the missing-reference ledger. It joins by archive, physical ordinal, target and multiplicity. Each Default position consumes one matching dependency. The verifier rejects duplicates, leftover dependency rows, a Soft occurrence sharing a dependency in the same physical file, and incorrect typed-field totals. It uses only local metadata and stored data, without opening an installed game. This analysis is tied to the published 2.51 snapshot. The installation comparison establishes when the same bytes are available in a separate location.

In the JSON, each `targets` entry carries the numeric key as a string, the requested path, both import totals, the number of positions with both types and the indexes of comparable `roles`. Each role includes a supplied example where available. The `sameFileFields` count uses the actual physical file and the normalized role. Physical duplicates remain separate. A matching root class is a grouping criterion, with no assumption about the identity of a nested object's class.
