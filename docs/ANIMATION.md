# EDGEdb · How a smart object points to an animation

Browse the vehicle properties (`artifacts/Exceptions.html#tab=animation`) · [Open the world guide](WORLD.md) · Inspect the scan totals (`planning/animation-analysis.json`)

The stock builds use 121 animation names across 622 distinct combinations of name and source set in compiled smart objects. **119 names occur in more than one set.** A lookup by the animation name alone would leave all but 136 point occurrences in each build ambiguous across the catalog. The stored name and set together identify one animation entry for every combination.

## From a vehicle to a source animation

Choose 2.51 and the first vehicle property in the evidence reader (`artifacts/Exceptions.html`). The property is reused by 953 cover nodes in the base vehicle file. It names `idle_stand_to_idle_low` and stores the set ID `9667721814935683264`. Nine sets carry this animation name.

The stored ID picks `mb_gang_unarmed_locomotion_stealth.anims`. Archive 3, row 2274 contains a root handle at byte 23,385 to entry 13. Its animation handle at byte 25,118 leads to object 14, which begins at byte 25,136. The same root points to `man_big.rig` at byte 24,288.

The 1,301 matching compiled clips all contain the same 27 motion samples, gate position and bone offset. The two Night City `all.smartobjects` copies put this clip at different indices, 399 and 407. The source set appears in both the direct and override lists with the variable `stealthLocomotion`. The stored links establish the source and the consistent motion. An engine lookup, the order of the overrides and the active database remain unobserved.

Start **Open EDGEcore.cmd** before following the reader's local links. The HTML search, filters, text export and JSON export work offline. **Save matches as JSON** includes every filtered record across all pages.

## Whole-game checks

The scan covered every physical stock `animAnimSet`, `animRig` and `gameSmartObjectsCompiledResource` in the two pinned catalogs. The counts include archive duplicates. Source checks follow the animation set's actual handles from the root through its entries, then resolve the direct rig import against that physical file's header. Rig availability here means a matching stock rig resource. Rig bone compatibility and retargeting require separate evidence.

| Result | 2.5 | 2.51 |
|---|---:|---:|
| Physical animation sets | 14,028 | 14,036 |
| Animation entries reached from set roots | 146,928 | 146,982 |
| Sets with a direct import to an available rig | 13,995 | 14,003 |
| Sets naming a rig without a stock rig provider | 17 | 17 |
| Sets without a direct rig import | 16 | 16 |
| Physical rig files | 1,587 | 1,587 |
| Smart resources | 1,595 | 1,597 |
| Smart motion entries with one source animation | 549,215 | 550,176 |
| Local property rows with one clip | 1,760,236 | 1,764,792 |
| Point occurrences with a local clip | 111,684,856 | 112,089,184 |
| Point occurrences relying on external motion candidates | 403,845 | 403,845 |
| Override entries checked | 112,989 | 113,163 |
| Explicitly recorded point types disagreeing with the matched local clip | 0 | 0 |

Among all stock animation sets, 14 distinct rig IDs account for the 17 unresolved imports. The 16 omitted imports remain separate. Both builds include 500 animation sets with no root animation entries and one with duplicate names. These exceptions are outside the 622 unique smart name-and-set resolutions.

For each pair, EDGEdb compares the serialized 32-bit float values in their original order. One digest covers all motion samples. Another also includes the gate and bone poses. All 622 pairs have a single value for each digest across matching databases and both builds. This compares compiled motion evidence. The scan does not decompress or compare full skeletal animation streams.

## Vehicle cover selection

The base and expansion vehicle files each store 418 properties and an empty animation database. Their combined 1,635 nodes each use all 247 name-and-set combinations once in the same order. Each of the 247 combinations is present in both Night City world-level animation databases. None of the 836 properties requires selecting among different stored motion payloads.

The point vectors differ in the presence of `overObstacle` on 171 properties. The vector used on 1,580 nodes with raw tag 10 stores true. The vector used on 55 nodes with tag 6 omits that field. All other decoded property values agree by position. No meaning is assigned to the tag byte, and omitted fields remain distinct from explicit false values.

| Vehicle rig | Distinct pairs | Physical properties | Point occurrences |
|---|---:|---:|---:|
| `man_base.rig` | 84 | 282 | 137,340 |
| `woman_base.rig` | 82 | 278 | 134,070 |
| `man_big.rig` | 81 | 276 | 132,435 |

Every vehicle pair has one consistent body-table role across all matching clips. There are 105 pairs in direct lists alone, 106 in overrides alone and 36 in both. Of the 142 pairs with overrides, 104 specify `Corpo`, 36 specify `stealthLocomotion` and two list `Sandevistan`, `Corpo` and `RangedWeapon` together. A variable list alone makes no statement about Boolean semantics or execution order.

The compiled matching types split into 76 entry, 81 exit and 90 action pairs. The 684 properties with explicit types agree with their clips. The 152 with an omitted type all match entry clips. Their stored type remains null.

## Limits of local body tables

For each local clip, EDGEdb finds the rig import on the matched animation set. It then checks the set ID in the direct and override lists for that rig within the same smart database.

| Local body-table membership | 2.5 point occurrences | 2.51 point occurrences |
|---|---:|---:|
| Direct list only | 46,484,458 | 46,652,542 |
| Overrides only | 48,116,574 | 48,290,724 |
| Both | 16,500,006 | 16,560,648 |
| Neither | 583,818 | 585,270 |

The last group still has a uniquely matched animation source. The body table alone would miss these points. Six direct body-list entries per build separately reference `drone_base.anims` with no stock provider. The drone investigation (`artifacts/Exceptions.html#tab=world&q=drone_base.anims`) shows the candidate and aligned positions. No substitution has been made.

## Machine-readable records and reproduction

The independent readback (`planning/animation-checks.json`) reopens every matched source animation object and checks its actual name field, both handle locations and its rig import. It also checks all 836 vehicle properties, their populations, a point per property and the 494 world database clip candidates in each build.

The summary (`planning/animation-analysis.json`) records snapshot identities, totals, body-table roles, vector comparisons and a digest of the private detail file (`artifacts/animation-analysis.json`). In each catalog, `rows` contains the 836 vehicle property exceptions and `pairs` covers all 622 pairs. `rigGaps` retains each omitted or unresolved animation set rig field. `sourceEntries` contains physical archive positions, animation object number, entry handle and rig import. `examplesInCityDatabase` contains candidate clip positions. Offsets are relative to the decoded first segment. All depot IDs remain strings.

Run from EDGEdb after the [world scan](WORLD.md), with both local catalogs published. The first command refreshes the private source layouts and all 2,042 distinct smart payloads. Omit `--refresh` for a repeat analysis using the current generation's cache. Build both the animation and [world resolution](WORLD-RESOLUTION.md) results before rendering the reader. `check_animation_analysis.py --check` recomputes and compares without writing; omit `--check` only to regenerate its receipt.

```powershell
python tools/animation_analysis.py --refresh
python tools/check_animation_analysis.py --check
python -m unittest tests.test_animation_analysis -q
python tools/exceptions.py
node tools/check-exceptions.cjs
```

The browser check uses local Chrome and Playwright. It opens the reader offline, checks the EDGE HUD and exports, then follows links into a temporary loopback explorer using an isolated port.
