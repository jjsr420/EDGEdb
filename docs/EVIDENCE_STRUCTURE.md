# Structural evidence for stock 2.51

Open the machine-readable results (`planning/evidence-structure.json`) · Inspect the field index (`planning/classify-imports.json`) · Inspect the physical references (`planning/classify-physical.json`)

**All 27,530 distinct absent depot IDs remain absent in this stock snapshot.** Structural comparisons show where the game data puts a supplied ID in a comparable field. The comparison alone cannot establish which entry the engine chooses, whether it requests the missing ID, or how it reacts if a load fails. No replacements were made or recommended.

The union covers 26,185 external import IDs and 1,412 physical IDs. The 67 IDs present in both sets have both results on one row. Each ID counts once in the union. Field counts below include repeated uses in different files and array positions.

## What a matching field tells us

The pass checked 66,884 typed bindings across 41,701 missing import slots. It read the reference layouts and import flags on the pinned index and reconciled every missing field and the supplied count per role against the existing import audit.

| Comparison | Missing bindings with a match | IDs where this is the first qualifying comparison |
| --- | ---: | ---: |
| Same array on the same object | 31,058 | 6,024 |
| Same file, field role, object class and target extension | 34,968 | 903 |
| Another source ID with matching reference layout and literal field position | 12,360 | 1,617 |
| Another source ID with matching reference layout | 39,830 | 106 |
| Another source ID with matching role, class and extension | 65,818 | 17,412 |
| Another source ID with matching role alone | 65,894 | 29 |
| No qualifying supplied peer | — | 94 |

The middle column overlaps. The right column gives the first successful comparison in table order for any binding on an ID. The order favors evidence from the exact file. It does not score the chance of a successful load. The 94 without a peer comprise 50 world IDs, 36 particle IDs, six XBM textures and two AI assets.

- A role requires the root resource class, reference type, field path with numeric array indices removed and header flag. Requiring the concrete object class and target extension reduces the original same-file comparison from 35,287 to 34,968 fields.
- A sibling keeps the containing object and every outer index fixed. Only the innermost array index may change. The example uses the nearest supplied entry with a lower-index tie break. For 49,564 bindings, another missing ID also occurs in that array.
- A reference layout includes every decoded reference path and type on the object, including embedded references and repetitions. It ignores order, numeric indices and actual target values. The position test additionally requires the missing and supplied field paths to match literally. Scalar contents, object graphs, offsets, behavior and file bytes can differ. Another source ID can share underlying bytes.

### Two examples

The Japanese Kirk holocall subtitle ID `depot:10000329536482660540` occupies `entries[3141].subtitleFile` in archive 22, ordinal 865, object 1. Its nearest supplied sibling occupies `entries[3117].subtitleFile` on that object. Those are two entries in one table. Nothing in this comparison says they contain interchangeable dialogue.

The scene lip-sync field has 23,342 missing bindings across 17,319 IDs. The single supplied binding targets `depot:13760608060793465122` in archive 10, ordinal 56069. One missing binding shares that array. Across other source IDs, 23,341 bindings match the broad role, 152 match the reference layout and only 76 also match the literal position. Treating the one supplied asset as a universal fallback would overstate the evidence.

## Physical contexts

| Context | Measured result | Limit |
| --- | --- | --- |
| Placement origins | For 22,109 of 38,173 placements, another missing origin shares the node type and complete nonempty collection of supplied direct links and cooked asset roles. This covers 689 of 1,026 origins. | Different origins can point to common visual assets. No same-type placement in the same sector supplied a peer origin ID for these cases. |
| In-place sectors | The 28 placements across 13 EP1 IDs each have a comparison to a supplied base sector under another key. | A different key cannot satisfy an exact-ID lookup on its own. |
| Cooked meshes | 1,196 of 1,329 slots share a chunk and role with a supplied mesh. Of those, 1,191 share a nonzero appearance hash too. | A shared appearance name hash cannot establish identical geometry or visibility. |
| Drone animation | All 133 compiled jump nodes contain both body-zero gate names. The supplied compiled set and authored set have distinct keys. | The gate comparison covers that jump context only. |
| Material parents | 280 of 477 child materials share a file and storage kind with a child whose parent is supplied. Only eight also match a nonempty multiset of override and link property names. | Values and inherited defaults may differ. Embedded parents are excluded from the external controls. |
| Gameplay caches | 277 of 553 cache entries have a supplied value in another record with the same owner kind, field and scalar or array form within that edition. Two have a supplied value at the exact flat and index in the other edition. | An edition difference does not establish runtime fallback. |
| Donor references | 41,350 fields compared across indexed packages. Another 40 world fields are recorded separately, bringing the field total to 41,390. | Package membership proves co-occurrence. It cannot establish event order, gate activation or asset selection. |

The two edition differences both occur on scalar `entityTemplatePath` fields. The base values have stock providers.

| Record | Flat | Missing EP1 target | Supplied base target |
| --- | --- | --- | --- |
| `Character.NightlifeMaleBig` | `193648633665` | `depot:16106537288591666266` | `depot:10294899567758826108` |
| `Character.ServiceSpecialistMale` | `215944212048` | `depot:3421534579524472270` | `depot:234906242191726464` |

All nine Kerenzikov effects appear together in each of 1,949 affected indexed packages. Both facial sets appear in 10,888 packages. A further 47 list the Mantis set without the blunt set. One package uses the Mantis ID twice. Of 1,985 packages containing `cover_action.csv`, 1,945 contain at least one of the other 11 missing donor IDs. These counts use physical owner, archive ordinal, object and package. The 40 world fields are outside these intersections.

## Inspect or replay

Look up `byID["depot:…"]`. The top-level `state` and `summary` describe the preferred comparison. For overlaps the import result takes this position and `physical` retains its independent result. Missing coverage keys mean zero. An omitted peer means the comparison found none.

For an import, use the first two `example` integers to index the same ID’s `slots` and that slot’s `bindings` in classify-imports.json (`planning/classify-imports.json`). The remaining integers identify the role and the number of reference fields on the object. Use `control` as a zero-based index into the 3,667 shared `controls` entries. Index zero is valid. The `columns` map describes each array. In physical results, choose the column name using `kind` and the field name, such as `cache.peer`. Sector hosts use `archive/ordinal`. IDs remain decimal strings.

From the EDGEdb directory, run the following offline commands.

```powershell
python.exe -B -m unittest discover -s tests -p test_evidence_structure.py -v
python.exe -B tools/evidence_structure.py --check
```

The tests exercise the published data and comparison rules. Full replay requires the private stock 2.51 catalog, its matching structures and study databases, and the existing local receipts. It reads the local indexes and compares the complete UTF-8 output byte for byte. Omitting `--check` regenerates only the structural receipt. No game launch, mod directories, saves or online resources are involved.
