# EDGEdb · Additional prefab and mesh names

Machine report (`planning/resolve-world.json`) · [Prior world pass](CLOSE_WORLD.md) · [Original source fields](QUEST_IDENTITIES.md)

The additional search identifies **51 prefab paths and 6 level-design mesh paths** in each stock build. The complete path for each candidate reproduces the stored depot ID. None has a direct archived provider under that ID. The inferred source name, physical placement host and any cooked companion remain separate.

| Evidence per build | Investigated | New exact path candidates | Still unnamed |
|---|---:|---:|---:|
| Placement IDs | 367 | 51 | 316 |
| Placement occurrences | 9,571 | 743 | 8,828 |
| Mesh IDs | 15 | 6 | 9 |
| Cooked mesh slots | 101 | 37 | 64 |

## Placement examples

The source number 4073798432682179836 matches the path **base\prefabs\devices\tv_sets\tv_1.prefab**. All 106 occurrences also have the corresponding basename in their own NodeRef. The other five TV numbers, the speaker, jukebox and arcade machine have separate candidates. A different path, **base\prefabs\environment\decoration\_decoration_set\medical\decoset_ripper_freezer_a.prefab**, reproduces the value for 93 placements. Those occurrences have no matching NodeRef basename.

Of the 51 new IDs, 45 have a typed source hash on their own owner, three have only another node as a typed witness and three have only cooked placement evidence. Fourteen have a matching NodeRef token. Thirteen had no cooked companion or linked import. These last two checks can overlap with each other and with the owner classes.

Combined with the previous pass, **710 of the original 1,026 unnamed placement IDs** have exact candidates. They cover 29,365 occurrences in 2.5 and 29,345 in 2.51. The subset previously seen only in cooked placements now has candidates for 220 of 319 IDs. The separate 13 IDs with serialized EP1 names retain their earlier status.

## Stairs and ramp

Each path below starts with test\level_design\ld_kit\meshes\. The counts preserve physical copies.

| Candidate path below that folder | Stored ID | Slots |
|---|---|---:|
| stairs\ld_kit_stairs_regular_2m_w1m_a.mesh | 9224120296293298378 | 18 |
| stairs\ld_kit_stairs_regular_1m_w2m_a.mesh | 12674945369642327446 | 7 |
| ramps\ld_kit_ramp_steep_2m_w3m_a.mesh | 10931331290487946454 | 6 |
| stairs\ld_kit_stairs_regular_1m_w1m_a.mesh | 2577353783355632127 | 3 |
| stairs\ld_kit_stairs_regular_4m_w2m_a.mesh | 11925658087327504325 | 2 |
| stairs\ld_kit_stairs_regular_2m_w3m_a.mesh | 16372361167016483340 | 1 |

Two slots have an owner with a stored false visibility value. The name dimensions are part of the candidate spellings. They do not establish actual geometry, visibility or a runtime replacement.

## Reproduce and inspect

Run in EDGEdb after the structural, quest identity and prior world indexes are available. The original tools/resolve_world.py still builds the earlier baseline.

~~~powershell
python.exe tools/resolve_world_names.py
python.exe tools/resolve_world_names.py --check
~~~

The tool uses the pinned sector source fields and NodeRefs, names from cooked companion resources, the existing vocabulary from both builds, and sibling paths derived from those names. It uses 2.51 as the placement and companion vocabulary sample after requiring both builds to have the same unresolved target IDs. It tests numbered, lettered and versioned variants and alternate device and decoration folders. The kit search combines observed height and width naming patterns with stairs, ramp and related family names.

The final search uses 178,616 directory candidates and 58,105 prefab stems. The kit pass uses nine folders and 42,240 mesh stems. The existing NumPy path matcher compares directory and leaf components without materializing every combined path. Each selected spelling is checked again with a complete UTF-8 FNV-1a calculation. Each build independently checks its snapshot, physical occurrence totals and provider absence. Other spellings outside the tested vocabulary remain possible.

The machine report covers every incoming target, including nonmatches with a null path. Each placement retains its prior evidence class, an example physical location and any matching node token. Each mesh retains its slot counts and a physical example. Join by the full depot key to the previous report for all mesh slots or to the quest identity ledger for all placement occurrences.
