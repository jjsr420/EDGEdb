# EDGEdb | Motion selection

Open the offline EDGE reader (`artifacts/AnimationSemantics.html`) · Summary and snapshots (`planning/animation-semantics.json`) · Local evidence (`artifacts/animation-semantics.json`)

A compiled motion is a candidate. The strongest static link here connects a navigation definition, an exact location, a gate name, a skeleton rig and an animation set on the same node. The files expose several possible choices at many locations. Only the game could establish which one actually played.

## Follow a motion

1. In Authored override (`artifacts/AnimationSemantics.html#catalog=stock251&scope=override`), inspect a Smasher charged jump. Two definitions, for 400 cm and 800 cm drops, store `Wea_HeavyMachineGun` beside the wounded set. Four startup and recovery motions match at 62 distinct positions. Each also has a relaxed alternative. **View pair** opens that alternative.
2. In Navigation gaps (`artifacts/AnimationSemantics.html#catalog=stock251&tab=nav`), inspect Oda’s jumps. Low, mid and high jumps account for 57, 40 and 58 positions. All 155 positions contain the requested name on the same rig in `ma_gang_unarmed_exploration_relaxed.anims`. The three authored resources point to `ma_oda_mantisblades_action_combat.anims`. None of its 22 animations has the required gate name. Two additional 4 m definitions use the same set. A game fallback remains a hypothesis.
3. The unlisted climbs (`artifacts/AnimationSemantics.html#catalog=stock251&scope=missing`) are all 14 motions from `ma_gang_rifle_exploration.anims`. Each has an authored match for the same gate and rig with another set. Three authored combat vaults list the rifle set but use different motion names.
4. In Variables (`artifacts/AnimationSemantics.html#catalog=stock251&tab=wrappers&q=combatLocomotion`), expand exact name matches or follow a wrapper test to its graph and parent condition. An omitted flag stays unknown. The varying priorities (`artifacts/AnimationSemantics.html#catalog=stock251&scope=work`) filter shows why a single priority per override would be misleading.

The reader opens directly from disk. Select either stock build and use **Export matches** to save a JSON subset with its snapshot. Source links need the local EDGEdb explorer on port 8765. Each source link includes the physical provider, ordinal, snapshot and either the object chunk or world table row.

## Whole-game coverage

Counts include physical copies in each stock catalog. Identical layouts are decoded once. Providers, roles and point counts are evaluated separately. The two columns are independent observations.

| Evidence | Stock 2.5 | Stock 2.51 |
| --- | ---: | ---: |
| Compiled smart object files | 1,595 | 1,597 |
| Compiled clips | 549,215 | 550,176 |
| Body override rows | 112,989 | 113,163 |
| Point references, including externally stored points | 112,088,701 | 112,493,029 |
| Point references sharing a node with another choice on that rig | 111,374,094 | 111,776,379 |
| Distinct animation name and set pairs | 622 | 622 |
| Distinct animation name and rig groups | 373 | 373 |
| Groups with more than one choice | 182 | 182 |
| Groups where the same choices appear in different orders | 168 | 168 |

Each of the 622 pairs has one verified source entry. Of the 373 name and rig groups, 191 have one choice, 115 have two and 67 have three. Each of the 431 pairs with a rival coexists with a rival on at least one node. The six populations of rig overrides, compared by exact set and ordered variable lists, each have one observed order. That stability provides no proof of engine precedence. Source animation entry handles also expose 3,952 linked event records across 581 pairs.

### Authored placements

Both catalogs have 49 physical authored smart object resources, 243 entry, exit and loop gates, and 17 distinct assigned set targets. Sixteen targets have decoded providers. Drone jump down (`artifacts/AnimationSemantics.html#tab=authored&q=drone_base.anims`) references `drone_base.anims` without a decoded provider. Two other body assignments in the same definition have exact gate matches.

The scan follows every direct header import of these definitions through 673 streaming sectors. The 24,134 reference fields have 98,355 off-mesh owners at 26,886 distinct XYZ positions. It compares all three signed fixed-point integers exactly. All 26,886 have a compiled location, and 26,731 also match a gate name, set and rig. File copies and duplicate coordinates cannot inflate this last tally. Position alone cannot establish identity, direction, active layers or runtime selection.

Of 42 pairs never listed on their rig in a local compiled body table, 28 have independent authored and spatial evidence. The fourteen rifle climbs above remain open. A gate joined by name and rig alone appears only as a different-set candidate.

### Graphs, conditions and priority

Per catalog the exact scalar scan covers 533 animation graphs, 259 AI behavior resources, six action databases, two generic databases, one setup resource and 7,016 workspots. No exact label hit was found in the scanned AI behavior fields. A name match can also identify a bone, so the report retains typed fields and separates wrapper checks. Only 68 of 121 distinct motion names appear as `animAnimNode_SkAnim.animation`.

All 19 override names occur in workspot gameplay assignments, 17 occur in wrapper value nodes and three in 52 wrapper transition tests. The graph stores `checkIfWrapperIsSet` as follows.

| Name | Explicit false | Omitted |
| --- | ---: | ---: |
| combatLocomotion | 22 | 16 |
| WeaponRight | 0 | 8 |
| RangedWeapon | 6 | 0 |

Among 49,867 workspot gameplay assignments, 414 reference a smart motion source set. Matching both the set and rig links 408 pairs to workspots. All 225 pairs with compiled override variables have a numeric workspot priority for the same ordered variable list. For 60 pairs those priorities vary across assignments. Workspots are a separate context and establish no universal override ranking.

### Rig gaps

The source inventory covered 14,028 and 14,036 animation sets respectively. All 16 sets without a rig assignment in each build are empty. Of 17 sets pointing to 14 unresolved targets, ten are empty and seven contain 21 animations. Only `q110_netwatch_badge.anims` among those seven has inbound header references, with four occurrences. Header references cannot establish use.

## Rebuild and inspect

Run from EDGEdb after the matching structures, smart object index and animation analysis have been generated.

```powershell
python.exe tools/animation_semantics.py
python.exe -m unittest tests.test_animation_semantics
node.exe tools/check-animation-semantics.cjs
```

The Python command verifies the earlier detailed evidence digest, current snapshots, generation, smart index version, motion digests and per-pair totals. Add `--refresh` to rebuild local caches. Browser QA uses the project Playwright setup and headless Chrome. It checks the shared HUD fonts and colors, filter and export counts, navigation on both builds, narrow screens and eleven source jumps via a temporary loopback server.

The summary includes the SHA-256 of the local JSON. In each `catalogs` entry, `rows[pair]` holds source links, alternatives, counts, placement examples, gate records, timing and grouped workspot evidence. `clipOrders` records permutations with physical frequencies. `overrideOrderGroups` holds rig list comparisons. `fields` gives hit counts by field and one example per category. `transitions` retains each matching check and its direct parent handles. `authored` lists the assigned sets and exact gate hits. `unsupportedNavigationLinks` and `rigGaps` preserve the unresolved cases. Position examples and grouped counts keep the reader portable. Individual point references remain in the local world index.
