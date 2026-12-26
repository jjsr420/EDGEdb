# EDGEdb · Lane topology and workspot evidence

Machine report (`planning/repair-world.json`) · [Traffic exceptions](TRAFFIC_EXCEPTIONS.md) · [Appendix records](REPAIR_STRUCTURES.md)

## Single directions explained

Each build has 574 one-direction traffic entries for 327 IDs. They all belong to 82 lanes whose road reference has exactly one lane in the same archive. All have parent flag zero. No opposite lane on those road references needs inventing. The 114 single directions where the parent length differs by over 1 mm retain their two separate lengths.

The pass joins every one of 123,654 directions to its physical lane by road, width, distance and position. It verifies both anchors by interpolation at the stored distance and 3 m farther on, capped at the end. The 61,540 recorded pairs pass the reciprocal chunk, ID, opposite parent flag and reversed lane tests. These directions use 11,056 lanes in total.

## Independent lane evidence

Across all 65,671 lane rows per build, 35,396 have bit 0x0002 set and a unique same-road lane in that archive with exactly reversed XYZ endpoints. The other 30,275 have neither. This correlation describes this stock population. It does not establish the engine's flag name or driving rules.

Three of the 17,698 pairs have different intermediate geometry. Two have 28 points each and deviate by at most 0.532 mm. Road 6864759501722341262 has a 32-point 49.579 m lane opposite a 28-point 41.329 m lane. Checking endpoints alone would miss this difference. All 124,507 outgoing connections agree with the incoming indices, preserving exact source, destination, archive and multiplicity.

## Workspot searches

The scanner follows the root workspot tree and reads 69,402 animation name fields across 7,016 physical workspots per build. It checks exact clip names in animation sets imported by the same tree. Broad terms find 126 different workspot IDs in 236 physical copies. A copy can appear in more than one search. Narrower terms exclude explicit transition names and require additional activity or pose tokens.

| Missing activity | IDs matching broad terms | IDs matching narrower terms |
|---|---:|---:|
| Cigarette | 78 | 31 |
| Standing with coffee | 5 | 0 |
| Leaning back on a rail | 48 | 0 |
| Standing to urinate | 3 | 3 |
| Scavenging drone parts | 2 | 2 |

A seated coffee clip cannot establish a standing pose. A rail clip with a backward glance cannot establish a backward lean. Even the narrow matches are leads for an author. No evidence supplies a redirect, a compatible rig, or a replacement for the five missing resources and their 39 field uses. All four Kabuki names reproduce their global IDs using the stored node reference rules. No placement was found for any of those IDs.

## Reproduce

Run from EDGEdb after completing the structural repairs and the original traffic and animation indexes.

```powershell
python.exe tools/repair_world.py
python.exe tools/repair_world.py --check
```

The check recomputes both catalogs and compares the full report. Each catalog retains the lane connection sources, grouped singles with offsets and incoming and outgoing lanes, all geometry exceptions, search terms, and physical workspot and animation examples with field offsets. IDs stay in decimal strings. Distances are metres.
