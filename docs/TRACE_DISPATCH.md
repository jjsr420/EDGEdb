# EDGEdb · Which receiver can reach this call?

Inspect the complete receiver report (`planning/trace-dispatch.json`) · Earlier assignment evidence (`planning/resolve-writes.json`)

Each build has **31 calls with one possible declaration in the compiled class hierarchy**. Another 71 lose at least one alternative. These findings assume that the call executes on an instance represented by the indexed bundle. Native-only subclasses, runtime registrations and live branch choices remain outside this proof.

## Count the calls once

| Result per build | 2.5 | 2.51 |
| --- | ---: | ---: |
| Original review set | 1,205 | 1,205 |
| One declaration left | 31 | 31 |
| Several left after narrowing | 71 | 71 |
| Same set as before | 1,103 | 1,103 |
| Still ambiguous | 1,174 | 1,174 |
| Site and target pairs excluded | 108 | 108 |

The review includes both parts of the earlier write report. Its 104 leads showed that a narrower assignment or argument exists. Six of those sites now have a smaller set across the whole proof, including five with one target. The other 96 reductions concern sites with no earlier write lead. Of these, 26 reach a single target. There are 1,005 sites with neither kind of evidence.

## Four examples in 2.51

| Call byte | What the compiled evidence shows |
| --- | --- |
| `13783211` | `ScriptableDeviceComponentPS.ActionDeviceStatus` allocates `BaseDeviceStatus` at byte `13783162`. The only handle assignment creates exactly that class. Editing its clearance field leaves the handle intact. Of six `SetProperties` declarations, only `BaseDeviceStatus` remains. |
| `18437934` and `18437986` | `Speaker.OnChangeMusicAction` tests its local music settings with two different casts. The first `GetSoundName` call requires `PlayRadio`, the second `PlaySoundEvent`. The abstract parent alone cannot be the receiver. |
| `10350743` | `UIInventoryItemStat.GetProperties` calls `Get` through `IUIInventoryItemStatsProvider`. Only `DefaultUIInventoryItemStatsProvider` can supply this method on a concrete class in the bundle. |
| `11846805` | `SenseComponent.OnTargetAssessmentRequest` returns early if the same receiver reports `IsDevice`. Reaching `GetTargetTrackerComponent` requires the false path. `ScriptedPuppet` and `GameObject` both remain eligible. |

Byte offsets are specific to each script bundle. The examples in each catalog give the local offsets. Identical names across builds do not imply matching symbol numbers.

## How a declaration is excluded

1. Decode the actual receiver at every site and enumerate all descendants of its known type or types. Find the nearest declaration for each class along its base chain. Keep every declaration at that level. The union must reproduce the earlier candidate set.
2. Remove abstract receivers only when the class has a single matching SDK declaration marked `abstract`, its compiled class flags agree and its class ID is absent from all direct allocations. The source check covered 2,110 GOG-listed SDK files per build with filenames present in the corresponding script bundle. It matched 9,173 declaration lines in 2.5 and 9,172 in 2.51, with zero disagreements. Both builds have 551 verified abstract classes and 2,467 distinct allocated classes. A method inherited from an abstract parent stays whenever a concrete child still selects it.
3. For local handles, include every assignment in the enclosing function, even writes after the call that a loop could revisit. Exact construction contributes its own class. Other typed values contribute all compatible descendants. An unclassified use, an unknown assignment or a possible reference escape blocks this rule.
4. For branch tests, require the same receiver symbol and a control-flow interval without a bypass, re-entry or unsupported switch. The check handles early returns, mandatory fall-through branches and short-circuit operands. It accepts checked casts and constant Boolean methods with a complete three-byte body. If a method is opaque or competing methods disagree, the Boolean test cannot eliminate that receiver class.
5. Remove a declaration only after its last possible receiver disappears. Reject empty results. Each retained declaration receives an example of a surviving receiver.

The abstract-class check reduces 95 sites, local assignments reduce three and guards reduce six. The two speaker calls use both abstract-class and guard evidence, giving 102 distinct reductions.

## Follow a proof

Choose `catalogs.stock25` or `catalogs.stock251`. Find a call by its physical byte `at`. The `calls` array contains the 102 reduced sites. The `residual` array retains the remaining 1,103 with their earlier reason and candidate IDs. Every entry preserves `prior`, `targets` and whether a previous write lead existed.

* `rules[].removed` lists the class IDs ruled out at that step. `affects` names the declarations that lost their final eligible receiver there.
* `excluded[].classes` includes every originally eligible class for an eliminated declaration. `retained[].example` gives one eligible class for each remaining declaration.
* `methods` resolves method IDs to owners and body offsets. `classes` includes the base chains, flags and SDK declaration locations needed to inspect these proofs.
* `branchAt` is a physical script byte. `pc` and `exit` refer to loaded instruction positions, which have different widths from the file encoding.

## Verify offline

```powershell
python.exe -B tools/trace_dispatch.py --check
python.exe -B -m unittest tests.test_trace_dispatch
```

The first command recomputes the evidence using the pinned local script bundles, SDK inventories, indexes and earlier reports. Omitting `--check` regenerates the JSON. The tests use synthetic bytecode and the published report, with no game launch or installation changes.
