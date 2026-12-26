# EDGEdb · World identities and physical evidence

Machine report (`planning/close-world.json`) · [Original placement evidence](QUEST_IDENTITIES.md) · [World exceptions](WORLD-RESOLUTION.md) · [Workspot searches](REPAIR_WORLD.md)

## 659 prefab names recovered per build

All 659 inferred paths reproduce a stored unsigned 64-bit placement ID exactly. These are path candidates derived from stock naming patterns. They provide human-readable source provenance. None has a direct archived provider under that ID. The original number and all its occurrences are preserved.

| Original placement evidence | IDs in each build | Exact path candidates | Still unnamed |
|---|---:|---:|---:|
| Typed hash on a placement's own node | 626 | 384 | 242 |
| Typed hash on another node | 81 | 58 | 23 |
| Cooked records only | 319 | 217 | 102 |
| **Total** | **1,026** | **659** | **367** |

The new names cover 28,622 placement occurrences in 2.5 and 28,602 in 2.51. Of 76 IDs previously lacking both a cooked companion and a linked import, 46 now have a path candidate, accounting for 2,097 uses. Another check finds 139 IDs whose candidate basename occurs in a local placement NodeRef. A NodeRef can repeat across physical copies or include multiple nested prefabs.

The search reads both stock name catalogs and 92,944 distinct sector layouts. Candidate directories include observed parent directories, sibling prefab folders, stripped proxy-helper folders and numbered model families. Candidate stems include node aliases, mesh and proxy names, owner debug names and quest resources. The largest vocabulary checked contains 141,686 directories and 275,266 names. The scanner tests directory and leaf combinations against exact placement values using the existing depot path matcher. Every reported spelling passes a separate full-path FNV-1a calculation. An exact match cannot rule out an unobserved alternative spelling.

Thirteen other placement IDs already have serialized EP1 paths. All thirteen have an embedded, named resource in the base candidate that agrees with the earlier sector evidence. The report retains the embedding archive, ordinal, chunk, import slot and source offset. Three have cross-build content agreement. These candidates remain distinct from the missing EP1 keys.

## The twelve apparent contradictions

All twelve cases preserve a reference to a tent nested beneath a truck. Each physical placement carries the parent value while the proxy node carries the child value. Both paths agree with their own field and the adjacent segments of the same NodeRef.

| Source | Stored number | Inferred path below base\prefabs\environment\architecture\badlands |
|---|---|---|
| Placement at +104 | 11264773723790133237 | nomad_trucks\nomad_truck_a_01\nomad_truck_a_01_arch.prefab |
| Building proxy sourcePrefabHash | 13058289573785970755 | nomad_tents\nomad_tent_c_01.prefab |

The inspector keeps both identities, both source offsets and the original instance suffixes. The 12 observations include two archive copies.

## Where missing meshes have proxies

The mesh census covers all 50 absent IDs, their 1,329 slots and 1,454 aligned placements in each build. Fifteen IDs still lack names. The scanner checks the global ID column of every indexed placement buffer, 30,716,105 records across both catalogs before physical expansion. Each hit is then reread from that sector and matched to an imported mesh field or a cooked proxy slot.

- Eight of the 50 IDs have at least one placement with a nonzero proxy ID. Of 155 such placements, four have an exact same-sector counterpart and 151 have counterparts elsewhere. Each has a counterpart in the same archive.
- All 77 distinct proxy IDs resolve to one mesh each. The 152 physical proxy nodes include 143 cooked generic proxies, seven building proxies and two road proxies. The nine distinct proxy mesh IDs all have stock providers. One brick-box test mesh accounts for 138 of the 155 placements.
- A stored isVisibleInGame value of false occurs on owners of 38 slots across eight missing mesh IDs. For four IDs every recorded slot has this evidence. The reader preserves an omitted boolean separately. Neither a visibility field nor a proxy establishes what renders.
- The four Kabuki balcony identifiers still lack global-ID placements. No nearby placement or animation has been substituted.

## Drone jump

For every one of 133 compiled nodes per build the scan independently checks the position bits, navigation archive and quaternion. Fifteen orientations agree after reversing all four quaternion signs, which preserves rotation. The tolerance is 0.00001 in four-component Euclidean distance. There are two navigation owner matches for 130 nodes and four for three nodes. Duplicate records remain visible.

All 133 compiled patterns contain startup and recovery clips for Wyvern, Griffin and Octant. The latter two agree with the authored set IDs. The authored Wyvern field still names the absent drone_base.anims. The compiled Wyvern properties explicitly name the installed av_militech_wyvern.anims. This narrows the static difference to one of the three body assignments.

Subtracting the final startup sample's translation from the final recovery sample yields approximately (0, 1.5, −2) for Wyvern and Griffin on every pattern. This vector agrees with 74 of the 133 navigation destinations within 1 mm. The Octant difference of approximately (0, 1.4, −1.867) agrees with none. These measurements leave room for transformations outside the recorded samples. The report makes no assertion about a fallback, motion warping or playback.

## Inspect and reproduce

Run from EDGEdb with the original structural, sector, animation, traffic and placement evidence available. The path matcher uses NumPy. The local caches have the close-world prefix in .local/structures. The original evidence remains unchanged.

~~~powershell
python.exe tools/close_world.py --key 11264773723790133237 --cat stock251
python.exe tools/close_world.py --key 421203924168632886
python.exe tools/close_world.py --check
python.exe tools/close_world.py --refresh --check
python.exe -m unittest discover -s tests -p test_close_world.py
~~~

The default build regenerates missing caches. The check revalidates all path IDs and regenerates the report from the current stock, private caches and reference indexes. Adding --refresh repeats the full vocabulary and placement scans. Omit --check to publish a new report.

The report separates placements, conflicts, meshes, proxyLinks, drone and kabuki by catalog. Mesh slot offsets refer to decoded first segments. Placement offsets refer to the decoded 144-byte records. The companion mesh and proxy fields are independent. Navigation positions use signed fixed-point integers. All full-width resource identifiers remain strings.
