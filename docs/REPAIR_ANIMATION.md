# EDGEdb | Animation weights, motion groups and player states

Machine-readable report (`planning/repair-animation.json`) · [Animation selection](SELECTION_ANIMATION.md) · [Player graph](P4_OWNERSHIP.md) · [Caliburn slots](P4_LOOT.md)

## Oda's wrapper has a script route

The previous graph scan found no exact OdaCybMalfunctionWrapper scalar. Both TweakDB builds give the name directly to three Oda AI actions. The expansion adds five actions under Ribakov, Kurt Krauser and Wagner Bodyguard. The same name is attached to the relaxed animation set on the main and photo entities.

| AI action present in all four caches | TweakDB ID |
| --- | ---: |
| OdaBoss.SprintToTargetLos | 109029112172 |
| OdaBoss.SprintToTargetMelee | 119040768852 |
| OdaBoss.SprintToMovementDestinationNoSandevistan | 206420087052 |

Character.main_boss_oda and Character.Cyberninja_Oda both point to the main entity and OdaBoss.Map. The map name alone does not connect an individual actor to an executed sprint action. The report preserves each action's activation condition, its direct sequence and selector callers, and the entities separately.

When a TweakAIActionAbstract with a defined action reaches Activate or Deactivate, its wrapper helper checks the count and passes a literal weight of 1 or 0 to SetAnimationWrapperOverrides. That method reads the exact AIAction_Record override array. AnimationControllerComponent.SetAnimWrapperWeight checks the key, builds an AnimWrapperWeightSetter and queues the event. The 2.51 getter instruction starts at script byte 14,799,817. This establishes a possible request for the named wrapper. Event delivery, a particular jump, set selection and playback remain unobserved.

**Weapon items have a distinct indexing risk.** The helper appends defined right and left weapon items in that order. The outer loop uses wrappers[i] for the owner. The inner loop uses items[j] and wrappers[j] for the item request. With one override and two defined items, the second requested wrapper index is 1 while the list has length 1. The test stops at that index. It assumes no outcome for an out-of-range engine read. With two overrides and one defined item, each outer iteration requests the first wrapper for that item.

| Per build | Base | EP1 |
| --- | ---: | ---: |
| AI actions checked | 5,311 | 5,712 |
| Actions with overrides | 139 | 149 |
| Actions with one override | 136 | 146 |
| Distinct override names across actions and gameplay logic packages | 68 | 70 |
| Names also present in exact-rig assignment lists | 58 | 60 |

The scan also reads every GameplayLogicPackage in each edition. The separate package readers in RPGManager and ScriptedPuppet are included under methods.glpReaders. Their logic must be inspected independently of the AI action loop.

## Numeric priority across all groups

A rival group consists of a source rig and motion name provided by multiple distinct animation set IDs. Each list preserves repeated entries, ordered variables and omitted values. The test accepts a strict numeric leader only when the lowest priority of that set exceeds the highest priority of every other set on the same list, every priority is present and every variable list agrees. The same set must lead every exact-rig contest in its group.

| Coverage | 2.5 | 2.51 |
| --- | ---: | ---: |
| Rival groups | 5,722 | 5,735 |
| Groups with exact-rig contests | 3,600 | 3,600 |
| Additional groups with identical ordered bone names and parent names on another rig | 18 | 18 |
| Remaining groups without either contest | 2,104 | 2,117 |
| Strict numeric leaders across all exact-rig contests | 50 | 50 |

All 50 strict groups include at least one list with every known rival together. Each build has 40,358 exact-rig motion and list comparisons. Different variables account for 27,401. Missing priorities account for 4,256. A tie at the maximum accounts for 8,320. The other 381 show a strict lead on that list. An independent 2,021 comparisons on different rig IDs with identical ordered trees yield no strict lead. No runtime priority rule or retargeting behavior is assumed.

For Oda's jump_sprint_loop the two assignments carry different variable lists. The relaxed set has priority 90 with the Oda wrapper. The SMG set has priority 100 with omitted variables. The earlier compiled navigation evidence at 155 positions therefore remains a separate observation.

## Player graph

Each edition retains 12 listed states without data groups, 15 lifecycle flags lacking expected methods, 17 transition tokens without their expected methods and three unlisted destinations. The new audit tests possible method names separately from exact bindings.

* Both knockdown states store explicit empty decision and event class names. Testing conventional class names and compiled inheritance finds bodies for nine lifecycle and eight transition expectations. Native class binding is unknown.
* The lowercase toRegularFall resembles ToRegularFall on StatusEffectDecisions. DriverCombatDecisions.ToDriveCondition and ValentinosFrenzyDecisions.SmartExitCondition are distinct names. These three leads plus the knockdown answers give ten candidates per category. Five lifecycle and seven transition expectations have no candidate in the tested class chains.
* All three HeavyWeapon reload tokens share their arrays with WeaponLeft and WeaponRight. Both sibling machines list the target. The noAmmo token has a candidate ToReload method, unlike the empty condition tokens from safe and quickMelee.
* The script compares elapsed time strictly against the stored 0.30000001192092896 seconds. With the supplied weapon, ammo and movement inputs, equality fails and 0.31 passes. A quick melee request blocks a simultaneous ranged attack. These are isolated method outcomes. HeavyWeapon still lacks the destination.

## Caliburn and its peers

Twenty-nine vehicle templates list the same nine slot IDs, including 25 with the same order. Twenty-eight have a unique physical match for every slot. Caliburn supplies only the two A power weapon slots. Its 12 base and 14 expansion records request only those two. Each of its seven unmatched IDs is selected by 109 base and 135 expansion records on other templates with a physical match. The report gives a package offset and example record for each. These are valid slot IDs with evidence for other vehicles. No slot is copied to Caliburn.

## Reproduction

~~~powershell
python.exe tools/repair_animation.py
python.exe tools/repair_animation.py --check
python.exe tools/repair_animation.py --catalog stock251 --motion jump_sprint_loop
python.exe -m unittest discover -s tests -p test_repair_animation.py
~~~

The lookup emits JSON for an exact rival motion name, including source set providers, list IDs, all competing slots, the priority test and example source coordinates. It checks the prior selection digest and current stock snapshot. The full check replays the build and compares the report across both catalogs and all four caches. The catalog-level summary uses EP1. Each edition stores its own exact comparisons and witnesses.
