# EDGEdb · Donor animation evidence

Read the animation evidence (`planning/repair-pilot.json`) · [Stock field trace](TRACE_DONOR.md) · Stock gameplay audit (`planning/p4-pilot.json`) · [Prior alternatives](P4_FALLBACKS.md)

**All twelve original depot IDs remain absent in both stock snapshots.** The strongest selectable inspection candidates are the two supplied facial animation sets. Both have authored entries alongside the missing paths. No file redirects, substitutes or project edits were made.

## Finisher choices

| Supplied file | Same component and channel in 2.5 | Same component and channel in 2.51 |
| --- | ---: | ---: |
| `face_ma_mantisblade_finisher.anims` | 10,918 / 10,935 | 10,919 / 10,936 |
| `face_ma_finisher_one_handed_blunt.anims` | 10,888 / 10,888 | 10,888 / 10,888 |

The denominator counts physical setup entries in the indexed entity and appearance files. The [stock field trace](TRACE_DONOR.md) separately identifies 41 and 40 additional fields in cooked world prefabs. The numerator requires a slot for the supplied ID in that exact package, component and channel. In one Mantis Blades example the absent slot 7 has priority 200 and supplied slot 30 has no serialized priority. Seventeen Mantis Blades entries per build lack that pairing. One is the cinematic setup in `gang__animals_mm.app`, appearance `tank__lvl4_01`, slot 8. Priority, conditional variables and actual selection remain separate questions.

The supplied sets pair with body clips through nine named sync slots in five stock finisher scenarios. In all nine pairs, the duration and frame count agree and both animation data ranges decode within bounds. These sets are appropriate for inspecting the documented finisher slots. The missing sets could have contained other clips or served different rigs.

## Cover actions

All 114 indexed cover rows point to 80 distinct names. Those names occur in 490 addressed clips. The stock SMG comparison rig accounts for 162 entries in 31 sets and covers all 80 names across those sets. One set covers at most 34 names. Among gameplay setups in packages with the cover CSV reference and the action database, one setup reaches 56 names in `main_boss_nachtigall_entity.ent`. That figure unions its slots before evaluating priorities and variables. A set of named clips cannot restore a missing database’s selection rules.

## Kerenzikov dodge effects

There are 114 same-name, same-rig comparisons with the nine event-linked SMG clips. None matches its source animation’s addressed byte range. None carries a named effect along the checked event chain. For example, the source `kerenzikov_dodge_back_01` has 49 frames and occupies 15,232 bytes starting at byte 183,830 of decoded buffer 0. Its event uses the distinct label `kerenzikov_dodge_dodge_back_01`. Different encoding can yield different bytes for similar motion. Neither name matching nor a digest comparison can establish playback equivalence or restore an effect resource.

## Reproduce

Run `python.exe tools/repair_pilot.py` from EDGEdb or use `python.exe tools/repair_pilot.py --check` to recompute and compare without writes. Inputs are the stock field trace, gameplay report, prior fallback evidence, selection and structure indexes, and the two stock archive roots. The report pins both predecessor reports by SHA-256. The tool verifies archive stamps, header digests, segment sizes and the animation address range. For each build it reads 856 animation ranges across 135 physical providers. It retains digests and metadata only.

The arrays `providerIndex` and `clipIndex` use zero-based indices. Each clip points to one provider and preserves the buffer number, archive segment, decoded offset, length, SHA-256 and address field locations. `cover`, `finishers` and `dodges` link to clip indices. `aliases` groups physical uses by setup sequence, component type, name and channel with a representative host and offsets. A null priority or variable list means the field was absent. `bestCoverSetup` gives one witness to the maximum. Results concern the stock archive population. No game execution or donor-specific runtime selection was tested.
