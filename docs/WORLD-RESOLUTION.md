# World resource resolution

Investigations (`artifacts/Investigations.html`) · Inspect individual IDs (`artifacts/Exceptions.html#tab=world&catalog=stock251`) · Summary JSON (`planning/world-resolution.json`) · Detailed JSON (`artifacts/world-resolution.json`)

Each build has **1,090 target IDs without a direct stock provider** in the three investigated groups. The stock catalogs remain unchanged. All source locations and the evidence behind each classification are preserved. A matching path, an embedded resource, identical content under another key or a plausible animation cannot establish how the game handles an absent ID.

## Placement IDs

The external in-place field is separate from a cooked mesh or decal slot. An unresolved value here does not establish a missing visible object.

| Scope | 2.5 | 2.51 |
|---|---:|---:|
| Distinct placement IDs without providers | 1,039 | 1,039 |
| Placement occurrences | 38,226 | 38,201 |
| Quest sector occurrences | 35,427 | 35,407 |
| Always-loaded occurrences | 2,766 | 2,766 |
| Exterior occurrences | 33 | 28 |
| Aligned nonzero cooked slots with stock providers | 30,270 | 30,259 |
| Aligned empty slots | 2 | 2 |

All 1,026 IDs without a spelling occur in quest or always-loaded sectors. Of these IDs, 928 occur only in quests, 64 only in always-loaded sectors and 34 in both. Where a cooked record exists, the join uses the same sector copy, owner object and placement instance index. Every nonzero aligned slot had a provider. Unaligned node types do not contribute to that count.

The 13 remaining IDs each have a serialized EP1 path with a same-filename base candidate. The source sector refers to a resource embedded in the candidate in every case, through a header spelling or an aligned cooked slot. For three IDs per build, the original EP1 key has a provider in the other build. The candidate and that provider have equal recorded archive digests and matching decoded first-segment digests. These are the strongest candidates. The ten remaining paths lack this content comparison. The reader retains separate IDs throughout.

## Cooked mesh IDs

| Evidence for the spelling | IDs per build | Stored uses per build |
|---|---:|---:|
| Direct import | 16 | 1,087 |
| Only an embedded import | 4 | 26 |
| Inferred from related paths and verified against the stored numeric ID | 15 | 115 |
| Unknown | 15 | 101 |

The 20 observed names are test resources. A single test floor 6 m on each side accounts for 500 uses. Ten IDs have matching embedded names, including six also named directly. An embedded path belongs to its own file. The 15 inferred spellings follow neighboring box, wall and floor names in the level design kit. Recomputing the depot ID checks the proposed spelling but cannot demonstrate that a missing provider exists.

## Drone jump

The authored definition in **drone_jump_down.smartobject** points to **drone_base.anims** at byte 1,277. It pairs that missing set with the Militech Wyvern rig and names **walk_down_startup** and **walk_down_recover** as gates. Each catalog has one authored field and six compiled references to the missing animation set.

The object table scan covers 14,028 animation sets in 2.5 and 14,036 in 2.51. Five providers per build own both animation names through the root animation entries. Only **av_militech_wyvern.anims** also has the matching rig. Its depot key is **8239717494808580561**. Two compiled rig lists contain both this installed set and the missing set.

In each build, 200 definition fields in 18 navigation sector copies lead to 286 off-mesh connection owners. Some definitions have multiple parents. Their 84 distinct stored XYZ positions equal the set of positions from 133 compiled nodes with both Wyvern gates. The comparison uses integer fixed-point coordinates without rounding. Duplicate positions can represent multiple records. A coordinate match does not identify a particular copy or prove animation playback.

## Reproduction

Run **python tools/resolve_world.py** from EDGEdb after publishing the stock and world indexes. The tool checks the pinned local dictionary, both catalogs, embedded names, original positions, cooked records, root animation entries, navigation handles and point properties. The private audit cache is under **.local/structures**. **--reuse-audit** reuses the dictionary, embedded path and animation checks for the same generation and snapshots. Run the full command after changing those checks. **python -m unittest tests.test_world_resolution -q** runs the portable fixtures.

The detailed JSON uses **catalogs → build → rows**. Each example gives the source key, archive ID, ordinal, record group, zero-based index, owner object and byte offset. A placement offset points to its external field at byte 104 within the 144-byte record. Cooked mesh and rig offsets are in the decoded first segment. Use the [world API](WORLD.md) to inspect those records. The animation row also includes **positions** with the navigation and compiled evidence for each location. All IDs remain decimal strings where integer precision would be unsafe in JavaScript.
