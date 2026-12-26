# EDGEdb | Remaining handlers and cooldown start fields

Browse the machine evidence (`planning/resolve-handlers.json`) · [Previous condition review](CLOSE_CONDITIONS.md)

The earlier 11 predicates still have no complete offline rule. Three have direct callers in the indexed TweakDB fields. Their callers can answer narrower questions. In particular, the game tier, vision mode and device control state rule out 30 of 40 combinations across the two visualizer groups. A separate trace identifies when a timer can be requested, including four cases where the duration on the check differs from the duration on the start.

## Visibility and focus

The stock gameplay tier enum has five defined gameplay tiers plus Undefined. The study uses the five defined tiers, both `gameVisionModeType` members and both device control states. Each row below covers 20 scenarios in each edition.

| Parent | Independent grounds to fail | Fails | Still needs native visibility |
| --- | --- | ---: | ---: |
| Loot visualizer | Tier 3 or above, Focus vision, or controlling a device | 18 | 2 |
| Device visualizer | Tier 3 or above | 12 | 8 |

Both groups store AND. Both visibility children have inversion enabled. An unknown input stays unknown under inversion. The script controller uses an active-visualizer ID and contacts state for button visibility. Root visibility separately depends on active data and pending requests. Neither method establishes the native dialog visualizer predicate. Equating the widget state with that predicate would invent a binding.

## A target effect with a missing sensor binding

The minigame action `MinigameAction.NetworkAutoLocomotionHack` places `BaseStatusEffect.AutoLocomotion` on its completion effect with recipient Target. The status package leads through `ApplyObjectActionEffector` to the missing handler `DeviceDetectingPlayerPrereqState`. The table counts Character definitions listing the minigame action in their objectActions array. The action's presence on a record gives no guarantee of use.

| Stock build | Base | With EP1 |
| --- | ---: | ---: |
| 2.5 | 4,184 | 5,772 |
| 2.51 | 4,191 | 5,779 |
| Additional flats without a bound owner in each build | 423 | 427 |

The similarly named NPC script listens to the puppet blackboard DetectionPercentage and uses a strict threshold. Its typed listener takes `NPCDetectingPlayerPrereqState`. The stored device class has no matching declaration in either script bundle. The NPC threshold cannot safely supply that missing device rule.

If the downstream callback executes, the script creates a PuppetAction, assigns the player as executor, and sets `DeviceAction.ToggleStateClassHack`. The action has one Memory component with four combined modifiers and a constant of 4. The actual cost also depends on the executor and stat calculation. The following examples supply the final cost and assume a valid, stable executor, a successfully initialized action and unchanged pool readings within that call.

| Final cost | Memory | Overclock buff | Health at 10 health per missing Memory unit | Can pay |
| ---: | ---: | --- | ---: | --- |
| 4 | 4 | Unneeded | Unneeded | Yes |
| 4 | 3.5 | Absent | Unneeded | No |
| 4 | 3.5 | Present | 5 | No |
| 4 | 3.5 | Present | 5.25 | Yes |

The first check floors Memory. The overclock helper uses the fractional shortage and requires positive remaining health. The report tests both sides and equality using 32-bit float operations. Payment leaves the upstream sensor and downstream action execution unresolved.

## Cooldown starts and selectors

The prior count included any positive duration with a matching name. This pass separately checks whether an AI action or start subaction actually references that definition. A script registration identified in the earlier review also qualifies as a potential source for a check.

| Across either build | Base | With EP1 |
| --- | ---: | ---: |
| Positive same-name definitions | 155 | 161 |
| With at least one action or subaction start field | 143 | 149 |
| Positive definitions lacking a start field | 12 | 12 |
| Conditional definitions with a start field | 34 of 44 | 34 of 44 |
| Checks with a linked start or a confirmed script source | 83 of 87 | 85 of 87 |
| Native selector polarity still unknown | 87 | 87 |

The tool replays positive, negative and absent scenarios for all 12 distinct activation gates used by those 44 conditional definitions. With the stock operands, a zero subaction delay starts on activation, a positive delay starts at the qualifying update, and a negative delay starts on deactivation after the minimum action duration. The separate duration on the cooldown definition controls the request itself. A negative duration skips registration and a zero duration requests removal. Native subaction dispatch, condition evaluation, acceptance and replacement of timers are outside this proof.

* Four line-of-sight ring checks hold three seconds and a path failure condition. The linked start records use 1.5 seconds and a line-of-sight failure condition.
* The standard Netrunner hack has a 12-second tier 2 path and an 8-second tier 3 path. The MaxTac example has only the 8-second path. Oda hack locomotion adds a separate 15-second tier 2 action entry. The two tier gates each exclude the opposite tier. Both fail when both abilities are present or neither is present. The evidence gives no winner between Oda's two eligible tier 2 durations.
* `DashBackCooldown` has a positive 1.5-second entry on a check with no identified start field. `WaitForItemSpawnCooldown` has a negative duration and no identified positive registration. The two Cerberus checks have a source only in the expansion cache.

## Six archived behavior clients

Six typed `TweakAIActionCondition.record` fields point to `ItemHandling.CombatCanEquipWeapon` in each build. Four are base resources for police retreat, alerted, background combat and combat root. Cerberus and Ribakov are expansion resources. The report keeps the build's archive inventory separate from the two TweakDB editions. Runtime override lookup can change the chosen record.

The stored activation chain leads through a five-input AND group to `WaitForItemSpawnCooldown`. A crippled arm, dismembered arm, low-cover entry or an off-mesh ladder transition can each fail the group with the timer still unknown. The script reaches a native activation check. No selector result follows from the negative duration alone.

## Inspect and reproduce

Each catalog contains script method signatures, bytecode offsets and body hashes. Each edition contains the remaining ID ledger, visualizer cases, target action trail, behavior clients, timer definitions, start fields, and tier combinations. The tool checks all 11 open IDs against TweakDB reference fields, supplemental fields, query memberships and the archived typed and compiled ID indexes. The eight without a direct reference remain listed individually under `handlers`. Native code, dynamic construction and opaque payloads remain outside those indexes.

Run from the EDGEdb directory. The first command regenerates only this study. The second verifies the report against the stock sources and pinned local indexes.

~~~powershell
python.exe tools/resolve_handlers.py
python.exe tools/resolve_handlers.py --check
python.exe -m unittest discover -s tests -p test_resolve_handlers.py
~~~
