# EDGEdb · Gameplay resource spellings and comparison records

Offline report (`planning/close-resources.json`) · [Earlier provider checks](P4_PROVIDERS.md) · [Additional loot checks](REPAIR_RECORDS.md)

Each column below applies independently to both stock builds. The starting population contains the previously unspelled IDs. All still lack a provider for the requested key.

| Evidence | Base | EP1 |
| --- | ---: | ---: |
| Prior unspelled IDs / uses | 121 / 198 | 132 / 217 |
| New complete proposals / uses | 29 / 33 | 29 / 33 |
| Still without a complete path | 92 | 103 |
| Of these, shared ending evidence | 15 | 15 |
| IDs with a supplied comparison within one other field | 73 | 78 |
| IDs with agreement on every other assigned field | 49 | 51 |
| Uses with exactly one full field match | 3 | 4 |

## What the name search recovered

The new candidates cover twelve multiplayer objects, seven crowd templates, five weakspots, three Scavenger templates, the SQ018 gloves and the SQ024 Trauma Team AV. For example, `base\quest\side_quests\sq024\entities\sq024_tt_av.ent` reproduces ID `10771841526839636374`. The missing vehicle reference and its visual configuration remain unresolved.

The search combines stock paths, WolvenKit’s local path dictionary, record names and explicit role variants. It checks 96,732 directories against 393,674 distinct stems for the field’s expected extension. A second pass checks 844 key and ending hypotheses with 118,965 prefixes and 86,601 middle segments. The index compares the ordinary depot naming function at path segment boundaries to avoid materializing every combination. Every complete proposal must reproduce the exact stored decimal ID through the independent whole-path reader. An exact spelling candidate does not guarantee uniqueness or supply the file.

Four groups of still-unspelled IDs fit the same prefix state when their lowercased record names and expected extensions are separated out. One group covers all four Q114 Militech gun wagon variants. The other three cover seven test characters, two marketing shots and two light crowd tests. The shared state is conditional on those endings and cannot identify the directory. These fifteen IDs remain open.

## Reading supplied records

The comparison requires the same class, target field, array index when present, and a supplied target on the peer. The entire target field is excluded. All other indexed field names and pool types must agree. Pool entry identity is tested within the same cache, including supplemental assignments. The reader retains all ties at zero differences, or all ties at one difference when no full agreement exists and at least two fields remain. Early or absent records labelled `Character.*` can enter only as dictionary-prefix comparisons. Their class is a hypothesis.

The four unique full comparisons on EP1 illustrate why matching metadata cannot authorize a substitute.

| Requested owner | Supplied comparison | Other fields equal |
| --- | --- | ---: |
| Character.mws_wbr_02_supercop_mb | Character.ncpd_police_shotgun3_crusher_mb_elite | 92 |
| Character.sts_ep1_02_follower | Character.sts_ep1_02_mercenary | 92 |
| Character.q003_inhaler | Character.q003_royce_rid_cable | 92 |
| ComputersUI.Screen_3x4 | ComputersUI.SmartWindowScreen_3x4 | 2 |

The inhaler and cable can share all 92 other assigned fields despite serving different purposes. Unrecorded native defaults and runtime selection remain outside this evidence.

## Inspect and reproduce

```python
from edgedb.close_resources import search, inspect

page = search("stock251", "ep1", "sq024_tt_av.ent")
record = inspect("stock251", "ep1", page["rows"][0]["key"], limit=20)
```

Search returns candidate paths separately from endings. Inspection pages the supplied peer links. Each link’s zero-based `use` identifies an original comparison. The JSON stores shared evidence once in each edition’s `bindings`, referenced by `peers[].ref`. Each binding identifies the supplied archive, ordinal, flat and value address. Requested IDs and peer IDs remain separate.

Run `python.exe tools/close_resources.py --scan` to refresh the private NumPy matching stages, then `python.exe tools/close_resources.py` to build the report. Run `python.exe tools/close_resources.py --check` to verify the pinned matching inputs, complete proposals, cache digests, record comparisons and publication. No cache or catalog assignments change.
