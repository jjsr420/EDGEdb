# EDGEdb | Animation priority

Open the EDGE reader (`artifacts/AnimationSelection.html`) · Catalog summaries (`planning/selection-animation.json`) · Local evidence (`artifacts/selection-animation.json`)

**A single priority per animation set would give misleading results.** In both stock builds 32 of 487 comparable package and workspot assignments disagree on the range of priorities stored. The Oda jump definitions provide an independent test against actual compiled world data.

## Oda’s jumps

Open the main Oda entity (`artifacts/AnimationSelection.html#catalog=stock251&tab=oda&index=1`) and compare the photo and quest entities. All three packages bind the animation setup extension to a unique local `root` component that references `man_base.rig`. The main and photo entities contain these assignments.

| Set | Priority | Stored variables | Exact jump gate names |
| --- | ---: | --- | ---: |
| `ma_oda_mantisblades_action_combat.anims` | 20 | `Cyb_MantisBlades` | 0 of 9 |
| `ma_oda_smg_exploration.anims` | 100 | Omitted | 9 of 9 |
| `ma_gang_unarmed_exploration_relaxed.anims` | 90 | `OdaCybMalfunctionWrapper` | 9 of 9 |

Only the first of these three assignments occurs in the inspected quest entity list. Across every animation set on the same rig, each of the nine names occurs in exactly two distinct sets. Five authored jump definitions reference the mantis set. Their startup, loop and recovery names are absent from that set.

The 155 previously unmatched jump positions (`artifacts/AnimationSemantics.html#catalog=stock251&tab=nav`) all have compiled same-rig motion evidence from the relaxed set. Choosing the largest number from the entity would predict the SMG set. This rules out that shortcut as an explanation of those stored world choices. The compiled table and the entity setup serve distinct contexts. None of the 533 animation graphs or 259 AI behavior resources per build contains the exact wrapper name in the decoded scalar fields. Its activation, any fallback and the motion played at runtime remain open.

## Whole-game census

| Physical coverage or distinct group | Stock 2.5 | Stock 2.51 |
| --- | ---: | ---: |
| Animation sets including empty copies | 14,028 | 14,036 |
| Animation entries | 146,928 | 146,982 |
| Exact animation names | 102,067 | 102,104 |
| Exact name and rig groups | 122,577 | 122,618 |
| Groups with at least two distinct sets | 5,722 | 5,735 |
| Groups with rivals together on a list with that exact rig | 3,600 | 3,600 |
| Physical compiled entity and appearance packages | 72,988 | 73,233 |
| Package assignments, including direct references | 974,847 | 974,851 |
| Explicit numeric package priorities | 384,219 | 384,078 |
| Gameplay and cinematic workspot assignments | 80,226 | 80,226 |
| Explicit numeric workspot priorities | 35,717 | 35,717 |

The motion browser (`artifacts/AnimationSelection.html#tab=names&scope=rivals`) groups exact names by source rig. It retains the providers separately. Twelve set IDs have multiple providers in each catalog. Eight have different stored layouts. Each provider for a given ID has the same rig and ordered name list. Repeated entries within one set never count as another set. The largest group has 74 distinct set IDs.

## Test the priority assumptions

- **Can the slot order stand in for priority?** On exact-rig lists with a shared motion name and identical variable fields, the higher number occurs first in 2,677 physical slot pairs in each build. It occurs later in 3,902 pairs in 2.5 and 3,899 in 2.51. A slot pair counts once regardless of how many motion names it shares.
- **Does a pair of sets always have the same numeric ranking?** Twelve of 83 strictly ranked combinations of set pair, channel and variable fields show both directions (`artifacts/AnimationSelection.html#tab=order`). In every case a repeated set appears at different slot priorities within at least one list.
- **Do packages and workspots store the same numbers?** Of 487 cases with explicit values in both contexts, 455 have identical sets of values and 29 partially overlap. The three with no common value (`artifacts/AnimationSelection.html#tab=tests&scope=disjoint`) are Sasquatch’s hammer reaction (126 versus 127), rifle low cover (200 versus 129) and the sportbike set (200 versus 1). Package values are listed first.
- **Can a variable name prove activation?** Thirty-eight variables from assignments with matching rig IDs appear in explicit graph wrapper transition checks. The reader links to each test and distinguishes an omitted Boolean from a stored false value. No graph transition was executed.

The comparison key includes set ID, matching host rig ID, gameplay or cinematic channel and ordered variable names. An absent variable list remains distinct from an explicit empty list. A missing priority remains unknown. Component control bindings must identify a unique local target. A workspot group supplies its own rig. Scopes with unknown or different IDs stay outside the exact-rig comparisons.

## Different rig IDs

The rig comparison (`artifacts/AnimationSelection.html#tab=rigs`) checks all 5,157 distinct host and source rig pairs with different IDs in each catalog. Of 608,462 affected assignments in 2.5 and 608,486 in 2.51, respectively 594,508 and 594,532 have identical ordered bone names and direct parent names. Another 945 per catalog contain every source bone and parent pair in the host tree. For 12,950 assignments some pairs differ. For 59 a unique comparison was unavailable. Matching tree names alone leave poses, retargeting, weighting and playback unverified.

## Reproduction and schema

Run from EDGEdb with the pinned structure, package, component, geometry and animation indexes present. The offline pass reuses the verified animation set layout index and the [placement analysis](ANIMATION_SEMANTICS.md). Use `--refresh` to reread the package and workspot evidence from the stock archives and local indexes. The script checks package SHA-256 digests before decoding numeric priorities and variable arrays. All 69,990 distinct package records are inspected. Shared package layouts retain physical ownership by build.

```powershell
python.exe -B tools/selection_animation.py
python.exe -B -m unittest tests.test_selection_animation
node.exe tools/check-selection-animation.cjs
```

The reader runs from disk. **Export matches** writes the filtered records with snapshot and generation IDs. Source jumps use the local explorer on port 8765. The browser check runs against a temporary loopback server and verifies actual source rows, the shared EDGE fonts and colors, both builds, navigation, JSON export and narrow screens.

The public summary records the digest of the private JSON. In the private file, `catalogs[build].sets` maps IDs to physical providers. Each provider SHA indexes `shapes`, whose first element lists name, animation chunk, chunk start, entry chunk, animation handle offset and root handle offset. The second element records the rig import slot and offset when present. `profiles` retains ordered rows as [slot, set ID, priority, variable list]. `origins[build]` maps profile numbers to all physical sources. Workspot offsets are embedded there. For packages use `packageOffsets` keyed by package ID, component and channel. Offset triples give set reference, priority and variable list locations. `choices` joins a rig and name to list IDs. `comparisons`, `reversals`, `checks`, `rigComparisons` and `oda` preserve the supporting tests.
