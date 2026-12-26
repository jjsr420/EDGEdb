# Phase 4 · Physical resource evidence

The machine-readable report (`planning/p4-providers.json`) covers 1,412 distinct IDs per stock build. The 175 EP1 gameplay targets include the entire 160-ID base set. Physical coverage adds the original 12 donor paths, 135 missing material parents and 1,090 world exceptions. These totals describe the exception population. The underlying scans use the full stock archive indexes for 2.5 and 2.51.

## What the audit establishes

| Per stock build | Base | EP1 |
| --- | ---: | ---: |
| Missing gameplay resource IDs | 160 | 175 |
| Typed cache uses | 264 | 289 |
| Paths already in the asset catalog | 3 | 3 |
| Earlier generated spellings | 26 | 28 |
| Additional spellings / uses | 10 / 36 | 12 / 39 |
| Unspelled IDs | 121 | 132 |
| Separate supplied peers | 7 | 8 |
| Direct provider, matching embedded name or compiled import | 0 | 0 |

All stock archives are checked separately from gameplay cache edition. No missing resource was promoted to supplied. A matched spelling only establishes that the exact UTF-8 bytes reproduce the stored depot ID. A generated candidate can be wrong. Distinct candidates and stock dictionary matches remain inspectable.

The two spelling passes performed 22,542,958 candidate checks. This counts attempts, including repeated strings across rules. Inputs include the observed stock directories, owning record labels, field types, UI layouts, body and weapon variants, material slots, case-preserving path roots and neighboring filenames. The separate local dictionary pass reads all 1,735,646 entries from the pinned WolvenKit resource.

**The Q302 phone is the strongest gameplay case.** The absent value of `Props.q302_caliente_phone_prop.entityTemplatePath` matches `ep1\quest\main_quests\q302\entities\q302_old_phone_handle.ent`. The full dictionary independently contains this path. An archive supplies the same path under `base`, where `Props.holofixer_handle` uses it. Thirteen of the 15 stored fields agree across the two prop records. The other two fields are `friendlyName` and `entityTemplatePath`. No stored fallback rule was demonstrated.

Other new spellings include `archer_nomad.inkstyle` for 16 vehicle records, all three Jailbreak crosshair widgets, four animated vending widgets, two street story entities and the EP1 NightlifeMaleBig template. Generated spellings remain marked as candidates.

## Local objects and compiled imports

The embedded audit covers all 614,647 owner rows on 2.5 and 615,104 on 2.51. Stored path hashes are zero in these rows. Matches use the exact imported name, preserving its owning archive, ordinal, local object and import slot. The compiled audit covers 69,990 distinct package layouts and 1,690,565 import slots across both builds, including unused slots. Reverse counts for typed fields are checked independently against the package index.

Ten world IDs match embedded meshes. Of 39 compiled import slots across their physical owners, 21 have a matching local mesh inside the same file. Those 21 slots account for 23 of 92 typed references. A local match provides a candidate within its own container. It gives no automatic resolution to an independent sector placement. The reader exposes matching local chunks per physical owner.

## Materials and original donor paths

* The material pass compares all 135 missing parents against stored material data. Fifteen distinct nonempty resource binding signatures were available within the affected parent groups. Three parent IDs have supplied peers sharing their complete ordered parameter names and resource bindings. For `depot:11750675309532538483`, the supplied `base\fx\shaders\device_diode.mt` branch shares 31 parameter names and five bound resources. Shader behavior, scalar values and visual equivalence remain open.
* A material slot and stock directory reproduce the missing parent ID for `ml_int_nkt_jp_apartment_a_01_pebbles.mi`. The spelling is a proposal.
* The stock unnumbered `ch_kerenzikov_dodge_right.effect` has a particle at local chunk 9. Its decoded representation and the independently supplied particle agree across 14 object types and 89 fields after normalizing internal handles and import ordinals. No byte-for-byte equality of buffers or automatic use by `ch_kerenzikov_dodge_right_01.effect` is claimed. The other eight effects, two facial animation sets and cover table also retain their exact unresolved IDs.
* The scan checks alternative resource types and observed stock roots independently. A different extension, package or platform is never treated as a provider for the original ID. No console or development depot is available in this PC archive scope.

## Reproduce

Run in EDGEdb with the existing read-only indexes. `--refresh` rebuilds the private scan inputs. Omit it to reuse matching local stages.

```powershell
python.exe tools/p4_providers.py --refresh
python.exe tools/p4_providers.py --check
python.exe -m unittest discover -s tests -p test_p4_providers.py
```

The detailed local index is `.local/structures/p4-providers.sqlite`. The reader keeps depot IDs as strings and pages occurrences by package ID and import slot.

```python
from edgedb.p4_providers import search, inspect, physical

new = search("stock251", "ep1", "new candidate")
phone = inspect("stock251", "ep1", "5823571450585029912")
mesh = physical("stock251", "421203924168632886", limit=10)
material = physical("stock251", "11750675309532538483")
effect = physical("stock251", "13950490190573542999")
```

`providers` is reserved for the requested ID. `alternatives`, `parameters`, `control` and `localObjects` carry separate evidence. `physical().rows` preserves the package digest, physical hosts, import entry, typed uses and local links when present. No files are installed or modified in the game.
